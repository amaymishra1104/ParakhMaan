import csv
import os
import numpy as np
import cv2

from scripts.evaluate_user_dataset import evaluate_split
from scripts.prepare_user_dataset import (
    build_html_review,
    classify_seen_status,
    cluster_products,
    compute_dhash,
    compute_hsv_hist,
    extract_file_number,
    hamming_dist,
    sort_review_products_unseen_first,
)


def test_file_number_extraction_and_dhash():
    assert extract_file_number("IMG_5446.HEIC") == 5446
    assert extract_file_number("photo.jpg") == -1

    img = np.zeros((120, 120, 3), dtype=np.uint8)
    cv2.rectangle(img, (20, 20), (100, 100), (255, 255, 255), -1)
    h1 = compute_dhash(img)
    h2 = compute_dhash(img.copy())
    assert hamming_dist(h1, h2) == 0.0


def test_cluster_never_crosses_tuned_and_unseen_without_id():
    img1 = np.full((120, 120, 3), 180, dtype=np.uint8)
    img2 = np.full((120, 120, 3), 180, dtype=np.uint8)
    h1 = compute_dhash(img1)
    hsv1 = compute_hsv_hist(img1)
    recs = [
        {
            "filename": "IMG_5445.HEIC",
            "file_number": 5445,
            "seen_status": "TUNED/SEEN",
            "dhash": h1,
            "hsv_hist": hsv1,
            "distinctive_tokens": ["parakhmaan", "widget"],
            "contact_anchors": set(),
            "fssai_set": set(),
            "sparsely_read": False,
        },
        {
            "filename": "IMG_5446.HEIC",
            "file_number": 5446,
            "seen_status": "UNSEEN",
            "dhash": h1,
            "hsv_hist": hsv1,
            "distinctive_tokens": ["parakhmaan", "widget"],
            "contact_anchors": set(),
            "fssai_set": set(),
            "sparsely_read": False,
        },
    ]
    groups = cluster_products(recs)
    assert len(groups) == 2


def test_build_html_review_offline_self_contained(tmp_path):
    html_path = tmp_path / "review.html"
    products = [
        {
            "product_id": "PROD_001",
            "split": "dev",
            "seen_status": "UNSEEN",
            "photos": [
                {
                    "filename": "IMG_5446.HEIC",
                    "file_number": 5446,
                    "product_id": "PROD_001",
                    "seen_status": "UNSEEN",
                    "matched_seen_file": "",
                    "seen_hamming_dist": 0.45,
                    "sharpness_score": 120.5,
                    "retake_required": False,
                    "mapping_status": "UNVERIFIED",
                    "thumb_data_url": "data:image/jpeg;base64,/9j/4AAQ",
                }
            ],
            "fields": [
                {
                    "product_id": "PROD_001",
                    "split": "dev",
                    "seen_status": "UNSEEN",
                    "field": "mrp",
                    "true_value": "165.00",
                    "visible_in_photos": "yes",
                    "readable": "yes",
                    "photos_used": "IMG_5446.HEIC",
                    "verification_status": "UNVERIFIED",
                }
            ],
        }
    ]
    summary = {
        "total_images": 1,
        "tuned_seen_images": 0,
        "unseen_images": 1,
        "total_products": 1,
        "dev_products": 1,
        "test_products": 0,
    }
    build_html_review(str(html_path), products, summary)
    text = html_path.read_text(encoding="utf-8")
    assert "Export Ground Truth CSV" in text
    assert "Export image_to_product CSV" in text
    assert "http://" not in text and "https://" not in text
    assert "PROD_001" in text


def test_evaluate_split_ignores_unverified_and_flags_inconclusive(tmp_path):
    img = np.full((600, 600, 3), 240, dtype=np.uint8)
    cv2.putText(img, "MRP Rs. 100.00", (60, 200), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
    cv2.imwrite(str(tmp_path / "IMG_5446.jpg"), img)

    with open(tmp_path / "image_to_product.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["filename", "file_number", "product_id", "split", "seen_status", "matched_seen_file", "seen_hamming_dist", "mapping_status"])
        w.writeheader()
        w.writerow({"filename": "IMG_5446.jpg", "file_number": "5446", "product_id": "PROD_1", "split": "test", "seen_status": "UNSEEN", "matched_seen_file": "", "seen_hamming_dist": "0.5", "mapping_status": "UNVERIFIED"})

    with open(tmp_path / "ocr_ground_truth_review.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["product_id", "split", "seen_status", "field", "true_value", "visible_in_photos", "readable", "photos_used", "verification_status"])
        w.writeheader()
        w.writerow({"product_id": "PROD_1", "split": "test", "seen_status": "UNSEEN", "field": "mrp", "true_value": "100.00", "visible_in_photos": "yes", "readable": "yes", "photos_used": "IMG_5446.jpg", "verification_status": "UNVERIFIED"})

    res = evaluate_split(str(tmp_path), target_split="test", ocr_mode="quick", use_quality_gate=False)
    assert res["status"] == "INCONCLUSIVE"
    assert res["label_counts"]["unverified_rows"] == 1
    assert res["label_counts"]["verified_rows"] == 0
    assert res["per_field"]["mrp"]["denom"] == 0
    assert res["per_field"]["mrp"]["precision"] is None
    assert res["per_field"]["mrp"]["recall"] is None


def test_evaluate_split_blocks_tuned_seen_in_test(tmp_path):
    with open(tmp_path / "image_to_product.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["filename", "file_number", "product_id", "split", "seen_status", "matched_seen_file", "seen_hamming_dist", "mapping_status"])
        w.writeheader()
        w.writerow({"filename": "IMG_5405.jpg", "file_number": "5405", "product_id": "PROD_1", "split": "test", "seen_status": "TUNED/SEEN", "matched_seen_file": "IMG_5405.jpg", "seen_hamming_dist": "0.0", "mapping_status": "UNVERIFIED"})

    with open(tmp_path / "ocr_ground_truth_review.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["product_id", "split", "seen_status", "field", "true_value", "visible_in_photos", "readable", "photos_used", "verification_status"])
        w.writeheader()

    import pytest
    with pytest.raises(ValueError, match="TUNED/SEEN"):
        evaluate_split(str(tmp_path), target_split="test")


def test_keep_tuned_seen_flags_and_unseen_first_sort():
    prev_seen = {"IMG_5448.HEIC": "TUNED/SEEN"}
    # Range 5405-5445 -> TUNED/SEEN
    assert classify_seen_status("IMG_5415.HEIC", 5415, 0.5, prev_seen) == "TUNED/SEEN"
    # Earlier TUNED/SEEN flag preserved
    assert classify_seen_status("IMG_5448.HEIC", 5448, 0.5, prev_seen) == "TUNED/SEEN"
    # Outside 5405-5445 (including smaller numbers like IMG_0010.JPG) without visual match -> UNSEEN
    assert classify_seen_status("IMG_0010.JPG", 10, 0.45, prev_seen) == "UNSEEN"
    assert classify_seen_status("IMG_5501.HEIC", 5501, 0.45, prev_seen) == "UNSEEN"
    # Visual similarity match to dataset_images -> TUNED/SEEN
    assert classify_seen_status("IMG_5502.HEIC", 5502, 0.04, prev_seen) == "TUNED/SEEN"

    ordered = sort_review_products_unseen_first([
        {"product_id": "PROD_001", "seen_status": "TUNED/SEEN"},
        {"product_id": "PROD_002", "seen_status": "UNSEEN"},
        {"product_id": "PROD_003", "seen_status": "TUNED/SEEN"},
        {"product_id": "PROD_004", "seen_status": "UNSEEN"},
    ])
    assert [p["product_id"] for p in ordered] == ["PROD_002", "PROD_004", "PROD_001", "PROD_003"]

