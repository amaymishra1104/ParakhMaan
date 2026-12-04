import csv
import os
import numpy as np
import cv2

from scripts.prepare_user_dataset import (
    build_html_review,
    cluster_products,
    compute_dhash,
    compute_hsv_hist,
    extract_file_number,
    hamming_dist,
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
