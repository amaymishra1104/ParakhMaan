import csv
import os
import numpy as np
import cv2

from scripts.evaluate_user_dataset import evaluate_split, main as evaluate_cli_main
from scripts.prepare_user_dataset import (
    build_html_review,
    classify_seen_status,
    cluster_products,
    compute_dhash,
    compute_hsv_hist,
    extract_file_number,
    hamming_dist,
    segment_sequence_runs,
    select_random_sample,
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


def test_random_sample_seed7_and_html_merge_split_controls(tmp_path):
    def _mk_unseen():
        return [
            {
                "product_id": f"PROD_{i:03d}",
                "run_idx": i,
                "seen_status": "UNSEEN",
                "member_indices": [i * 3, i * 3 + 1, i * 3 + 2],
            }
            for i in range(19, 46)
        ]

    dev_pick, test_pick = select_random_sample(_mk_unseen(), sample_total=16, sample_dev=5, sample_test=11, seed=7)
    dev_pick2, test_pick2 = select_random_sample(_mk_unseen(), sample_total=16, sample_dev=5, sample_test=11, seed=7)
    assert len(dev_pick) == 5 and len(test_pick) == 11
    assert [p["product_id"] for p in dev_pick] == [p["product_id"] for p in dev_pick2]
    assert [p["product_id"] for p in test_pick] == [p["product_id"] for p in test_pick2]
    assert {p["split"] for p in dev_pick} == {"dev"}
    assert {p["split"] for p in test_pick} == {"test"}
    for d in dev_pick:
        for t in test_pick:
            assert d["run_idx"] != t["run_idx"]
            assert abs(d["run_idx"] - t["run_idx"]) > 1

    html_path = tmp_path / "sample_review.html"
    build_html_review(
        str(html_path),
        [
            {
                "product_id": "PROD_020",
                "run_id": "RUN_002",
                "split": "test",
                "seen_status": "UNSEEN",
                "photos": [
                    {"filename": "IMG_5450.HEIC", "file_number": 5450, "exif_time": "21:33:13", "product_id": "PROD_020", "seen_status": "UNSEEN", "matched_seen_file": "", "seen_hamming_dist": 0.5, "sharpness_score": 100.0, "retake_required": False, "mapping_status": "UNVERIFIED", "thumb_data_url": "data:image/jpeg;base64,/9j/4AAQ"},
                    {"filename": "IMG_5451.HEIC", "file_number": 5451, "exif_time": "21:33:16", "dt_prev_sec": 3.0, "vis_prev": 0.77, "product_id": "PROD_020", "seen_status": "UNSEEN", "matched_seen_file": "", "seen_hamming_dist": 0.5, "sharpness_score": 100.0, "retake_required": False, "mapping_status": "UNVERIFIED", "thumb_data_url": "data:image/jpeg;base64,/9j/4AAQ"},
                ],
                "fields": [{"product_id": "PROD_020", "split": "test", "seen_status": "UNSEEN", "field": "mrp", "true_value": "", "visible_in_photos": "", "readable": "", "photos_used": "IMG_5450.HEIC, IMG_5451.HEIC", "verification_status": "UNVERIFIED"}],
            }
        ],
        {"total_images": 2, "tuned_seen_images": 0, "unseen_images": 2},
    )
    html_txt = html_path.read_text(encoding="utf-8")
    assert "mergeWithNext(" in html_txt
    assert "splitAtIndex(" in html_txt
    assert "mergeProducts(" in html_txt
    assert "renameProduct(" in html_txt
    assert "Split here" in html_txt


def test_sequence_run_grouping_and_same_product_never_split():
    from datetime import datetime, timedelta

    base_t = datetime(2026, 9, 8, 21, 30, 0)
    green = np.full((120, 120, 3), (40, 180, 40), dtype=np.uint8)
    blue = np.full((120, 120, 3), (180, 40, 40), dtype=np.uint8)
    h_green = compute_hsv_hist(green)
    h_blue = compute_hsv_hist(blue)
    dh1 = compute_dhash(green)
    dh2 = compute_dhash(blue)

    def _rec(fn, fnum, sec, hsv, dh, toks):
        return {
            "filename": fn,
            "file_number": fnum,
            "exif_dt": base_t + timedelta(seconds=sec),
            "hsv_hist": hsv,
            "dhash": dh,
            "distinctive_tokens": toks,
            "fssai_set": set(),
            "contact_anchors": set(),
            "seen_status": "UNSEEN",
        }

    recs = [
        # Run 1 (green pack, 3 photos, dt=2s,3s)
        _rec("IMG_5450.HEIC", 5450, 0, h_green, dh1, ["alpha", "brandx"]),
        _rec("IMG_5451.HEIC", 5451, 2, h_green, dh1, ["alpha"]),
        _rec("IMG_5452.HEIC", 5452, 5, h_green, dh1, ["brandx"]),
        # Big 35s time gap -> Run 2 (blue pack, 2 photos)
        _rec("IMG_5453.HEIC", 5453, 40, h_blue, dh2, ["betay"]),
        _rec("IMG_5454.HEIC", 5454, 43, h_blue, dh2, ["betay"]),
        # File number jump -> isolated single photo (Run 3)
        _rec("IMG_5460.HEIC", 5460, 100, h_green, dh1, ["solo"]),
    ]
    runs, boundaries, idf = segment_sequence_runs(recs)
    assert [len(r["members"]) for r in runs] == [3, 2, 1]
    assert len(boundaries) == 2
    assert boundaries[0]["confidence"] == "HIGH"
    assert "TIME_GAP" in boundaries[0]["reason"]
    assert "FILE_JUMP" in boundaries[1]["reason"]
    assert runs[2]["isolated_reason"]

    # Build 30 multi-photo + 5 single-photo runs and verify same run & adjacent runs never cross splits
    multi_runs = []
    for i in range(30):
        multi_runs.append({
            "product_id": f"PROD_{i + 1:03d}",
            "run_idx": i,
            "seen_status": "UNSEEN",
            "members": [_rec(f"IMG_{6000 + i*3 + k}.HEIC", 6000 + i*3 + k, i*100 + k*2, h_green, dh1, [f"uniqbrand{i}"]) for k in range(3)],
        })
    # Also include 5 single-photo runs that MUST NOT be sampled
    for i in range(30, 35):
        multi_runs.append({
            "product_id": f"PROD_{i + 1:03d}",
            "run_idx": i,
            "seen_status": "UNSEEN",
            "members": [_rec(f"IMG_{7000 + i}.HEIC", 7000 + i, 5000 + i*100, h_blue, dh2, [f"single{i}"])],
        })

    dev_p, test_p = select_random_sample(multi_runs, sample_total=16, sample_dev=5, sample_test=11, seed=7, idf=idf, min_photos=2)
    assert len(dev_p) == 5 and len(test_p) == 11
    assert all(len(p["members"]) >= 2 for p in dev_p + test_p)
    dev_files = {m["filename"] for p in dev_p for m in p["members"]}
    test_files = {m["filename"] for p in test_p for m in p["members"]}
    assert dev_files.isdisjoint(test_files)
    for d in dev_p:
        for t in test_p:
            assert abs(d["run_idx"] - t["run_idx"]) > 1


def test_final_test_inconclusive_guard_threshold(tmp_path, monkeypatch):
    import sys
    import pytest

    # Case A: 9 test products (< 10) even with >= 40 verified visible+readable fields -> INCONCLUSIVE
    def _write_case(n_prods: int, verified_fields: int):
        with open(tmp_path / "image_to_product.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["filename", "file_number", "product_id", "split", "seen_status", "matched_seen_file", "seen_hamming_dist", "mapping_status"])
            w.writeheader()
            for i in range(n_prods):
                w.writerow({"filename": f"missing_{i}.jpg", "file_number": str(5500 + i), "product_id": f"PROD_{i:03d}", "split": "test", "seen_status": "UNSEEN", "matched_seen_file": "", "seen_hamming_dist": "0.5", "mapping_status": "VERIFIED"})
        fields_cycle = ["mrp", "net_quantity", "manufacturing_date", "expiry_date", "manufacturer", "consumer_care", "fssai_license"]
        written = 0
        with open(tmp_path / "ocr_ground_truth_review.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["product_id", "split", "seen_status", "field", "true_value", "visible_in_photos", "readable", "photos_used", "verification_status"])
            w.writeheader()
            for i in range(n_prods):
                for f in fields_cycle:
                    is_ver = written < verified_fields
                    if is_ver:
                        written += 1
                    w.writerow({
                        "product_id": f"PROD_{i:03d}",
                        "split": "test",
                        "seen_status": "UNSEEN",
                        "field": f,
                        "true_value": "100" if is_ver else "",
                        "visible_in_photos": "yes" if is_ver else "",
                        "readable": "yes" if is_ver else "",
                        "photos_used": f"missing_{i}.jpg",
                        "verification_status": "VERIFIED" if is_ver else "UNVERIFIED",
                    })

    _write_case(9, 45)
    res_a = evaluate_split(str(tmp_path), target_split="test", use_quality_gate=False)
    assert res_a["status"] == "INCONCLUSIVE"
    assert any("< 10" in r for r in res_a["inconclusive_reasons"])

    # Case B: 11 test products (>= 10) with 39 verified visible+readable fields (< 40) -> INCONCLUSIVE
    _write_case(11, 39)
    res_b = evaluate_split(str(tmp_path), target_split="test", use_quality_gate=False)
    assert res_b["status"] == "INCONCLUSIVE"
    assert any("< 40" in r for r in res_b["inconclusive_reasons"])

    # Case C: CLI guard blocks --split test without --run-final-test-once
    monkeypatch.setattr(sys, "argv", ["evaluate_user_dataset.py", "--user-dir", str(tmp_path), "--split", "test"])
    with pytest.raises(SystemExit, match="Refusing to touch 'test' split"):
        evaluate_cli_main()

