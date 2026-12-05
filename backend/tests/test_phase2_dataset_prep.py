import csv
from datetime import datetime, timedelta
import numpy as np
import pytest

from scripts.evaluate_user_dataset import (
    EVAL_FIELDS,
    MATCHING_RULES,
    _split_gt_alternatives,
    build_failure_gallery_html,
    evaluate_split,
    is_scoreable_gt,
    load_sensitivity_exclusions,
    main as evaluate_cli_main,
    score_verified_photo,
    values_match,
    wilson_ci,
)
from scripts.sanity_check_labels import (
    build_zero_field_contact_sheet,
    generate_sanity_report,
    inspect_label_row,
)
from scripts.merge_label_csvs import (
    build_spotcheck_html,
    merge_verified_label_csvs,
)
from scripts.prepare_user_dataset import (
    assign_splits_by_runs_and_neighbors,
    build_per_photo_html_review,
    classify_seen_status,
    compute_dhash,
    compute_hsv_hist,
    discover_user_image_paths,
    export_fullres_test_jpgs,
    extract_file_number,
    hamming_dist,
    sample_per_photo_splits,
    segment_sequence_runs,
)


def test_file_number_extraction_and_dhash():
    assert extract_file_number("IMG_5446.HEIC") == 5446
    assert extract_file_number("photo.jpg") == -1

    img = np.zeros((120, 120, 3), dtype=np.uint8)
    import cv2
    cv2.rectangle(img, (20, 20), (100, 100), (255, 255, 255), -1)
    h1 = compute_dhash(img)
    h2 = compute_dhash(img.copy())
    assert hamming_dist(h1, h2) == 0.0


def test_classify_seen_status_keeps_tuned_range_and_visual_matches():
    assert classify_seen_status("IMG_5415.HEIC", 5415, 0.5) == "TUNED/SEEN"
    assert classify_seen_status("IMG_0010.JPG", 10, 0.45) == "UNSEEN"
    assert classify_seen_status("IMG_5501.HEIC", 5501, 0.45) == "UNSEEN"
    assert classify_seen_status("IMG_5502.HEIC", 5502, 0.04) == "TUNED/SEEN"


def test_internal_run_split_and_per_photo_sample_no_leak():
    base_t = datetime(2026, 9, 8, 21, 30, 0)
    green = np.full((100, 100, 3), (40, 180, 40), dtype=np.uint8)
    blue = np.full((100, 100, 3), (180, 40, 40), dtype=np.uint8)
    h_green = compute_hsv_hist(green)
    h_blue = compute_hsv_hist(blue)
    dh1 = compute_dhash(green)
    dh2 = compute_dhash(blue)

    # Create 120 unseen photos across ~45 runs (including single-photo runs & shared-brand neighbor runs)
    recs = []
    fnum = 5450
    sec = 0
    for r_i in range(45):
        n_shots = 1 if (r_i % 4 == 0) else 3
        brand_tok = f"uniquebrand{r_i // 2}"  # every adjacent pair of runs shares brand!
        for _ in range(n_shots):
            recs.append({
                "filename": f"IMG_{fnum}.HEIC",
                "file_number": fnum,
                "exif_dt": base_t + timedelta(seconds=sec),
                "hsv_hist": h_green if (r_i % 2 == 0) else h_blue,
                "dhash": dh1 if (r_i % 2 == 0) else dh2,
                "distinctive_tokens": [brand_tok],
                "fssai_set": set(),
                "contact_anchors": set(),
                "seen_status": "UNSEEN",
            })
            fnum += 1
            sec += 2
        sec += 35

    runs, idf = segment_sequence_runs(recs)
    assign_splits_by_runs_and_neighbors(runs, idf, target_test_ratio=0.60, seed=7)
    s_dev, s_test = sample_per_photo_splits(recs, sample_dev=40, sample_test=60, seed=7)
    assert len(s_dev) == 40
    assert len(s_test) == 60

    # Every run must belong to strictly one split, AND matching-brand neighbors stay in one split
    run_split_map = {}
    for r in runs:
        sp_set = {m["assigned_split"] for m in r["members"]}
        assert len(sp_set) == 1
        run_split_map[r["run_id"]] = next(iter(sp_set))

    dev_names = {r["filename"] for r in s_dev}
    test_names = {r["filename"] for r in s_test}
    assert dev_names.isdisjoint(test_names)
    dev_runs = {r["run_id"] for r in s_dev}
    test_runs = {r["run_id"] for r in s_test}
    assert dev_runs.isdisjoint(test_runs)


def test_per_photo_review_html_has_no_product_or_run_ui(tmp_path):
    html_path = tmp_path / "review_per_photo.html"
    photos = [
        {
            "filename": "IMG_5450.HEIC",
            "file_number": 5450,
            "split": "test",
            "seen_status": "UNSEEN",
            "exif_time": "2026-09-08 21:33:13",
            "verification_status": "UNVERIFIED",
            "thumb_data_url": "data:image/jpeg;base64,/9j/4AAQ",
            "fields": [
                {
                    "filename": "IMG_5450.HEIC",
                    "split": "test",
                    "seen_status": "UNSEEN",
                    "field": f,
                    "true_value": "",
                    "visible_in_photos": "",
                    "readable": "",
                    "visible_and_readable": "",
                    "verification_status": "UNVERIFIED",
                }
                for f in EVAL_FIELDS
            ],
        }
    ]
    build_per_photo_html_review(str(html_path), photos, {"sample_signature": "test"})
    text = html_path.read_text(encoding="utf-8")
    assert "No fields visible" in text
    assert "Export Per-Photo CSV" in text
    assert "localStorage" in text
    assert "Visible &amp; readable in THIS photo" in text
    # Zero product grouping, run IDs, or merge/split controls in UI
    assert "Merge" not in text
    assert "Split here" not in text
    assert "PROD_" not in text
    assert "RUN_" not in text
    assert "http://" not in text and "https://" not in text


def test_per_photo_scorer_fp_fn_and_wilson_ci():
    preds = {
        "mrp": {"numeric_value": 165.0, "detected_value": "Rs. 165.00", "normalized_value": "Rs. 165.00"},
        "net_quantity": {"quantity": 999.0, "detected_value": "999 g", "normalized_value": "999 g"},  # WRONG VALUE -> FP + FN
        "consumer_care": {"detected_value": "care@example.com", "normalized_value": "care@example.com"},  # NOT VISIBLE -> FP only
    }
    gt = {
        "mrp": {"true_value": "Rs. 165.00", "visible_and_readable": "yes"},
        "net_quantity": {"true_value": "200 g", "visible_and_readable": "yes"},
        "manufacturing_date": {"true_value": "2026-08-01", "visible_and_readable": "yes"},  # MISSED -> FN only
        "expiry_date": {"true_value": "", "visible_and_readable": "no"},
        "manufacturer": {"true_value": "", "visible_and_readable": "no"},
        "consumer_care": {"true_value": "", "visible_and_readable": "no"},
        "fssai_license": {"true_value": "", "visible_and_readable": "no"},
    }
    deltas, fails, vis_cnt, not_vis_cnt = score_verified_photo(preds, gt)
    assert vis_cnt == 3 and not_vis_cnt == 4
    assert deltas["mrp"]["tp"] == 1 and deltas["mrp"]["fp"] == 0 and deltas["mrp"]["fn"] == 0
    assert deltas["net_quantity"]["tp"] == 0 and deltas["net_quantity"]["fp"] == 1 and deltas["net_quantity"]["fn"] == 1
    assert deltas["manufacturing_date"]["tp"] == 0 and deltas["manufacturing_date"]["fp"] == 0 and deltas["manufacturing_date"]["fn"] == 1
    assert deltas["consumer_care"]["tp"] == 0 and deltas["consumer_care"]["fp"] == 1 and deltas["consumer_care"]["fn"] == 0
    assert len(fails) == 3

    p, lo, hi = wilson_ci(8, 10)
    assert p == 0.8 and 0.4 < lo < 0.8 < hi <= 1.0


def test_final_test_guard_thresholds_and_conclusive(tmp_path, monkeypatch):
    import sys

    def _write_case(n_photos: int, verified_vis_fields: int, seen_status: str = "UNSEEN"):
        rows = []
        vis_written = 0
        for i in range(n_photos):
            fn = f"missing_{i}.jpg"
            for fld in EVAL_FIELDS:
                is_vis = vis_written < verified_vis_fields
                if is_vis:
                    vis_written += 1
                rows.append({
                    "filename": fn,
                    "split": "test",
                    "seen_status": seen_status,
                    "field": fld,
                    "true_value": "100" if is_vis else "",
                    "visible_in_photos": "yes" if is_vis else "no",
                    "readable": "yes" if is_vis else "no",
                    "visible_and_readable": "yes" if is_vis else "no",
                    "verification_status": "VERIFIED",
                })
        with open(tmp_path / "ocr_ground_truth_review.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    # Case A: 39 verified photos (< 40) even with 65 visible+readable fields -> INCONCLUSIVE
    _write_case(39, 65)
    res_a = evaluate_split(str(tmp_path), target_split="test", use_quality_gate=False)
    assert res_a["status"] == "INCONCLUSIVE"
    assert res_a["overall"]["precision"] is None
    assert any("verified_photos=39 < 40" in r for r in res_a["inconclusive_reasons"])

    # Case B: 40 verified photos with 59 visible+readable fields (< 60) -> INCONCLUSIVE
    _write_case(40, 59)
    res_b = evaluate_split(str(tmp_path), target_split="test", use_quality_gate=False)
    assert res_b["status"] == "INCONCLUSIVE"
    assert res_b["overall"]["recall"] is None
    assert any("verified_visible_readable_fields=59 < 60" in r for r in res_b["inconclusive_reasons"])

    # Case C: 40 verified photos with 60 visible+readable fields -> CONCLUSIVE with Wilson 95% CIs
    _write_case(40, 60)
    res_c = evaluate_split(str(tmp_path), target_split="test", use_quality_gate=False)
    assert res_c["status"] == "CONCLUSIVE"
    assert res_c["overall"]["recall"] == 0.0
    assert res_c["overall"]["recall_ci95"] is not None

    # Case D: TUNED/SEEN in test -> ValueError
    _write_case(40, 60, seen_status="TUNED/SEEN")
    with pytest.raises(ValueError, match="TUNED/SEEN"):
        evaluate_split(str(tmp_path), target_split="test")

    # Case E: CLI blocks --split test without --run-final-test-once
    monkeypatch.setattr(sys, "argv", ["evaluate_user_dataset.py", "--user-dir", str(tmp_path), "--split", "test"])
    with pytest.raises(SystemExit, match="Refusing to touch 'test' split"):
        evaluate_cli_main()


def test_team_ready_review_html_controls_and_rules(tmp_path):
    html_path = tmp_path / "review.html"
    photos = []
    for i in range(4):
        split = "test" if i < 2 else "dev"
        photos.append(
            {
                "filename": f"IMG_{5450 + i}.HEIC",
                "file_number": 5450 + i,
                "split": split,
                "seen_status": "UNSEEN",
                "data_url": "data:image/jpeg;base64,abc",
                "fields": [
                    {
                        "field": f,
                        "label": f,
                        "true_value": "" if split == "test" else "100",
                        "visible_and_readable": "no" if split == "test" else "yes",
                        "verification_status": "UNVERIFIED",
                    }
                    for f in EVAL_FIELDS
                ],
            }
        )
    build_per_photo_html_review(str(html_path), photos, {"sample_signature": "team_test"})
    text = html_path.read_text(encoding="utf-8")
    assert '<option value="test_all" selected>' in text
    assert 'value="test_a"' in text
    assert 'value="test_b"' in text
    assert 'id="gotoInput"' in text
    assert 'id="labelerNameInput"' in text
    assert 'id="openOriginalLink"' in text
    assert "Export CSV every 20 confirmed photos." in text
    assert "Label from the photo only; never from memory, other photos or any AI/OCR tool." in text
    assert 'Tick &quot;visible and readable in THIS photo&quot; only if the whole value can be read without guessing; then type it as printed.' in text
    assert "Unreadable, cut off, blurry or not in the photo: leave unticked and empty." in text
    assert 'Photos with none of the 7 fields: press &quot;No fields visible&quot;.' in text
    assert "http://" not in text and "https://" not in text


def test_merge_verified_label_csvs_filters_unverified_and_detects_conflicts(tmp_path):
    csv_a = tmp_path / "alice_partA.csv"
    csv_b = tmp_path / "bob_partB.csv"
    out_csv = tmp_path / "ocr_ground_truth_corrected.csv"

    fieldnames = [
        "filename",
        "split",
        "seen_status",
        "field",
        "true_value",
        "visible_in_photos",
        "readable",
        "visible_and_readable",
        "verification_status",
        "labeler_name",
    ]

    rows_a = [
        {
            "filename": "IMG_5450.HEIC",
            "split": "test",
            "seen_status": "UNSEEN",
            "field": "mrp",
            "true_value": "Rs. 50.00",
            "visible_in_photos": "yes",
            "readable": "yes",
            "visible_and_readable": "yes",
            "verification_status": "VERIFIED",
            "labeler_name": "Alice",
        },
        {
            "filename": "IMG_5450.HEIC",
            "split": "test",
            "seen_status": "UNSEEN",
            "field": "net_quantity",
            "true_value": "200 g",
            "visible_in_photos": "yes",
            "readable": "yes",
            "visible_and_readable": "yes",
            "verification_status": "VERIFIED",
            "labeler_name": "Alice",
        },
        {
            "filename": "IMG_5451.HEIC",
            "split": "test",
            "seen_status": "UNSEEN",
            "field": "mrp",
            "true_value": "Rs. 99.00",
            "visible_in_photos": "yes",
            "readable": "yes",
            "visible_and_readable": "yes",
            "verification_status": "UNVERIFIED",
            "labeler_name": "Alice",
        },
    ]

    rows_b = [
        {
            "filename": "IMG_5450.HEIC",
            "split": "test",
            "seen_status": "UNSEEN",
            "field": "mrp",
            "true_value": "Rs. 50.00",
            "visible_in_photos": "yes",
            "readable": "yes",
            "visible_and_readable": "yes",
            "verification_status": "VERIFIED",
            "labeler_name": "Bob",
        },
        {
            "filename": "IMG_5450.HEIC",
            "split": "test",
            "seen_status": "UNSEEN",
            "field": "net_quantity",
            "true_value": "250 g",  # Conflict with Alice's 200 g
            "visible_in_photos": "yes",
            "readable": "yes",
            "visible_and_readable": "yes",
            "verification_status": "VERIFIED",
            "labeler_name": "Bob",
        },
        {
            "filename": "IMG_5452.HEIC",
            "split": "test",
            "seen_status": "UNSEEN",
            "field": "fssai_license",
            "true_value": "10012011000123",
            "visible_in_photos": "yes",
            "readable": "yes",
            "visible_and_readable": "yes",
            "verification_status": "VERIFIED",
            "labeler_name": "Bob",
        },
    ]

    for p, rows in [(csv_a, rows_a), (csv_b, rows_b)]:
        with open(p, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)

    res = merge_verified_label_csvs([str(csv_a), str(csv_b)], str(out_csv))
    assert res["total_rows_read"] == 6
    assert res["skipped_unverified"] == 1
    assert res["merged_rows"] == 3
    assert res["verified_photos"] == 2
    assert res["agreements"] == 1
    assert len(res["conflicts"]) == 1
    assert res["conflicts"][0]["filename"] == "IMG_5450.HEIC"
    assert res["conflicts"][0]["field"] == "net_quantity"

    with open(out_csv, "r", encoding="utf-8", newline="") as fh:
        merged = list(csv.DictReader(fh))
    assert all(r["verification_status"] == "VERIFIED" for r in merged)
    conflict_row = [r for r in merged if r["field"] == "net_quantity"][0]
    assert conflict_row["conflict_flag"] == "CONFLICT"
    assert conflict_row["true_value"] == "200 g"


def test_build_spotcheck_html_samples_10_and_handles_empty(tmp_path):
    import cv2

    gt_csv = tmp_path / "ocr_ground_truth_corrected.csv"
    spot_empty = tmp_path / "spot_empty.html"
    res_empty = build_spotcheck_html(str(gt_csv), str(tmp_path), str(spot_empty), n=10, seed=7)
    assert res_empty["verified_photos"] == 0
    assert "No verified photos found yet" in spot_empty.read_text(encoding="utf-8")

    # Create 12 dummy verified photos and images
    rows = []
    for i in range(12):
        fname = f"IMG_{5500 + i}.jpg"
        img = np.full((80, 80, 3), 180, dtype=np.uint8)
        cv2.imwrite(str(tmp_path / fname), img)
        rows.append(
            {
                "filename": fname,
                "split": "test",
                "seen_status": "UNSEEN",
                "field": "mrp",
                "true_value": f"Rs. {10 + i}.00",
                "visible_in_photos": "yes",
                "readable": "yes",
                "visible_and_readable": "yes",
                "verification_status": "VERIFIED",
                "labeler_name": "Tester",
                "conflict_flag": "",
            }
        )
    with open(gt_csv, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    spot_full = tmp_path / "spotcheck.html"
    res_full = build_spotcheck_html(str(gt_csv), str(tmp_path), str(spot_full), n=10, seed=7)
    assert res_full["verified_photos"] == 12
    assert len(res_full["sampled_photos"]) == 10
    html_text = spot_full.read_text(encoding="utf-8")
    assert "ParakhMaan Verified Label Spotcheck" in html_text
    assert "Open original" in html_text
    assert "Tester" in html_text
    assert "http://" not in html_text and "https://" not in html_text


def test_review_test_only_strips_dev_and_ocr_and_includes_summary(tmp_path):
    import json
    import re

    test_only_html = tmp_path / "review_tool_test_only.html"
    photos = [
        {
            "filename": "IMG_5450.HEIC",
            "file_number": 5450,
            "split": "test",
            "seen_status": "UNSEEN",
            "open_original_href": "./jpg_for_labeling/IMG_5450.jpg",
            "thumb_data_url": "data:image/jpeg;base64,testpic",
            "fields": [
                {
                    "field": f,
                    "label": f,
                    "true_value": "SECRET_OCR_LEAK" if f == "mrp" else "",
                    "visible_and_readable": "yes" if f == "mrp" else "no",
                    "verification_status": "UNVERIFIED",
                }
                for f in EVAL_FIELDS
            ],
        },
        {
            "filename": "IMG_5482.HEIC",
            "file_number": 5482,
            "split": "dev",
            "seen_status": "UNSEEN",
            "open_original_href": "./IMG_5482.HEIC",
            "thumb_data_url": "data:image/jpeg;base64,devpic",
            "fields": [
                {
                    "field": f,
                    "label": f,
                    "true_value": "DEV_ONLY_VALUE",
                    "visible_and_readable": "yes",
                    "verification_status": "UNVERIFIED",
                }
                for f in EVAL_FIELDS
            ],
        },
    ]
    build_per_photo_html_review(
        str(test_only_html),
        photos,
        {"sample_signature": "s7", "sampled_dev": 40, "sampled_test": 60},
        test_only=True,
    )
    text = test_only_html.read_text(encoding="utf-8")
    assert "SECRET_OCR_LEAK" not in text
    assert "DEV_ONLY_VALUE" not in text
    assert "IMG_5482.HEIC" not in text
    assert 'value="dev"' not in text
    assert "photo_confirmed_status" in text
    assert 'id="unconfirmedSummaryPanel"' in text
    assert "./jpg_for_labeling/IMG_5450.jpg" in text
    m = re.search(r"const INITIAL_PHOTOS = (\[.*?\]);", text, re.DOTALL)
    assert m is not None
    parsed = json.loads(m.group(1))
    assert len(parsed) == 1
    assert parsed[0]["filename"] == "IMG_5450.HEIC"
    assert all(f["true_value"] == "" for f in parsed[0]["fields"])


def test_export_fullres_test_jpgs_applies_exif_orientation(tmp_path):
    from PIL import Image as PILImage

    # Create a 60x30 wide image with EXIF Orientation=6 (rotate 270/90 -> becomes 30x60 portrait)
    src = tmp_path / "IMG_9001.jpg"
    im = PILImage.new("RGB", (60, 30), color=(200, 50, 50))
    ex = im.getexif()
    ex[0x0112] = 6
    im.save(src, "JPEG", exif=ex.tobytes(), quality=95)

    jpg_dir = tmp_path / "jpg_for_labeling"
    rel_map = export_fullres_test_jpgs(
        [{"filename": "IMG_9001.HEIC", "path": str(src)}],
        str(jpg_dir),
        quality=90,
    )
    assert rel_map == {"IMG_9001.HEIC": "./jpg_for_labeling/IMG_9001.jpg"}
    out_jpg = jpg_dir / "IMG_9001.jpg"
    assert out_jpg.exists()
    with PILImage.open(out_jpg) as exported:
        assert exported.size == (30, 60)


def test_discover_user_image_paths_excludes_jpg_for_labeling_and_review_thumbs(tmp_path):
    (tmp_path / "IMG_5451.HEIC").write_bytes(b"a")
    (tmp_path / "jpg_for_labeling").mkdir()
    (tmp_path / "jpg_for_labeling" / "IMG_5451.jpg").write_bytes(b"b")
    (tmp_path / ".review_thumbs").mkdir()
    (tmp_path / ".review_thumbs" / "IMG_5451.jpg").write_bytes(b"c")
    found = discover_user_image_paths(str(tmp_path))
    assert [p.split("\\")[-1].split("/")[-1] for p in found] == ["IMG_5451.HEIC"]
    assert len(found) == 1


def test_matching_rules_pre_registered_and_non_leaky():
    assert "alternatives" in MATCHING_RULES["strict"]
    assert "lenient" in MATCHING_RULES

    # Case-insensitive & slash alternatives (" / ")
    assert values_match(
        {"detected_value": "pepsico india holdings pvt. ltd.", "normalized_value": "PepsiCo India Holdings Pvt. Ltd."},
        "VARUN BEVERAGES LTD. / PEPSICO INDIA HOLDINGS PVT. LTD.",
        "manufacturer",
    )
    assert values_match(
        {"detected_value": "21/07/26", "normalized_value": "21/07/26"},
        "14/07/26 / 21/07/26",
        "manufacturing_date",
    )
    # Date slashes without surrounding spaces must NOT split
    assert values_match(
        {"detected_value": "23/08/26", "normalized_value": "23/08/26"},
        "23/08/26",
        "manufacturing_date",
    )
    assert not values_match(
        {"detected_value": "15/11/27", "normalized_value": "15/11/27"},
        "23/08/26",
        "manufacturing_date",
    )

    # Ignore spaces, dashes, and punctuation in phone numbers & licence numbers
    assert values_match(
        {"detected_value": "1800 1022 221", "normalized_value": "1800 1022 221"},
        "1800-10-22-221 / LEVER.CARE@UNILEVER.COM",
        "consumer_care",
    )
    assert values_match(
        {"detected_value": "02271230555", "normalized_value": "02271230555"},
        "022-71230555 / suggestion@dmartindia.com",
        "consumer_care",
    )
    assert values_match(
        {"detected_value": "Lic No. 100-14064-000435", "normalized_value": "10014064000435"},
        "100 14064 000435",
        "fssai_license",
    )

    # Ignore currency symbols
    assert values_match(
        {"detected_value": "₹ 249.00", "normalized_value": "249", "numeric_value": 249.0},
        "Rs. 249.00",
        "mrp",
    )
    assert values_match(
        {"detected_value": "Rs 627.00", "normalized_value": "627.00"},
        "₹627.00",
        "mrp",
    )


def test_strict_vs_lenient_matching_modes_and_unscoreable(tmp_path):
    import cv2

    assert MATCHING_RULES["primary_mode"] == "STRICT"
    assert MATCHING_RULES["secondary_mode"] == "LENIENT"

    # 1. Wrong-year date fails in STRICT, passes in LENIENT
    decl_wrong_year = {"detected_value": "23/08/25", "normalized_value": "23/08/25"}
    assert not values_match(decl_wrong_year, "23/08/26", "manufacturing_date", mode="strict")
    assert values_match(decl_wrong_year, "23/08/26", "manufacturing_date", mode="lenient")

    # Date normalisations (month name, 2-digit year, different separators, partial MM/YYYY, relative)
    assert values_match({"detected_value": "01SEP2026", "normalized_value": "2026-09-01"}, "1 Sep 26", "manufacturing_date", mode="strict")
    assert values_match({"detected_value": "15 Jan 2026", "normalized_value": "15/01/2026"}, "01/2026", "manufacturing_date", mode="strict")
    assert values_match({"detected_value": "BEST BEFORE 6 MONTHS", "normalized_value": "6 months"}, "best before 6 months from packing", "expiry_date", mode="strict")
    assert not values_match({"detected_value": "BEST BEFORE 12 MONTHS", "normalized_value": "12 months"}, "best before 6 months from packing", "expiry_date", mode="strict")

    # 2. Manufacturer generic words & PIN removal: "india pvt ltd" alone never matches
    assert not values_match(
        {"detected_value": "Tata India Pvt Ltd", "normalized_value": "Tata India Pvt Ltd"},
        "india pvt ltd",
        "manufacturer",
        mode="strict",
    )
    assert not values_match(
        {"detected_value": "Acme Foods India Pvt Ltd 400093", "normalized_value": "Acme Foods India Pvt Ltd"},
        "Beta Foods India Pvt Ltd 400013",
        "manufacturer",
        mode="strict",
    )
    assert values_match(
        {"detected_value": "Acme India Pvt Ltd 400093", "normalized_value": "Acme India Pvt Ltd"},
        "Beta Foods India Pvt Ltd",
        "manufacturer",
        mode="lenient",
    )

    # 3. Splitting rules: " / " and "/" followed by space split, never digits/URLs/emails
    assert _split_gt_alternatives("ALIGN RETAIL TRADES PVT. LTD./ Avenue Supermarts Ltd. (ASL)") == [
        "ALIGN RETAIL TRADES PVT. LTD.",
        "Avenue Supermarts Ltd. (ASL)",
    ]
    assert _split_gt_alternatives("14/07/26 / 21/07/26") == ["14/07/26", "21/07/26"]
    assert _split_gt_alternatives("https://dmart.in/support/info / care@dmart.in") == [
        "https://dmart.in/support/info",
        "care@dmart.in",
    ]
    assert values_match(
        {"detected_value": "Avenue Supermarts Ltd.", "normalized_value": "Avenue Supermarts Ltd."},
        "ALIGN RETAIL TRADES PVT. LTD./ Avenue Supermarts Ltd. (ASL)",
        "manufacturer",
        mode="strict",
    )

    # 4. Net quantity units conversion + unitless + count family
    assert values_match({"quantity": 0.5, "unit": "kg"}, "500 g", "net_quantity", mode="strict")
    assert values_match({"quantity": 1000.0, "unit": "ml"}, "1 L", "net_quantity", mode="strict")
    assert values_match({"quantity": 1.0, "unit": "pcs"}, "1N", "net_quantity", mode="strict")
    assert values_match({"quantity": 5.0, "unit": "unit"}, "5 nos", "net_quantity", mode="strict")
    assert values_match({"quantity": 500.0, "unit": "g"}, "500", "net_quantity", mode="strict")
    assert not values_match({"quantity": 500.0, "unit": "ml"}, "500 g", "net_quantity", mode="strict")
    # Parenthetical multi-quantity & oz/lb parsing-only improvements
    assert values_match({"quantity": 910.0, "unit": "g"}, "1L (910G)", "net_quantity", mode="strict")
    assert values_match({"quantity": 1.0, "unit": "L"}, "1L (910G)", "net_quantity", mode="strict")
    assert values_match({"quantity": 453.59, "unit": "g"}, "16 oz", "net_quantity", mode="strict")
    assert values_match({"quantity": 453.59, "unit": "g"}, "1 lb", "net_quantity", mode="strict")
    assert not is_scoreable_gt("2.00 per g", "net_quantity", mode="strict")
    assert not is_scoreable_gt("24/03/207", "expiry_date", mode="strict")
    assert not values_match({"detected_value": "24/03/2024", "normalized_value": "2024-03-24"}, "24/03/207", "expiry_date", mode="strict")

    # 5. FSSAI digits-only strict equality vs lenient substring
    assert not values_match({"detected_value": "10014022000123", "normalized_value": "10014022000123"}, "10014022000", "fssai_license", mode="strict")
    assert values_match({"detected_value": "10014022000123", "normalized_value": "10014022000123"}, "10014022000", "fssai_license", mode="lenient")

    # 6. Consumer care: phone (+91 & leading 0 ignored), email, website host
    assert values_match({"detected_value": "0731-2531369"}, "+91 731 2531369", "consumer_care", mode="strict")
    assert values_match({"detected_value": "https://www.dmart.in/help"}, "dmart.in", "consumer_care", mode="strict")
    assert not values_match({"detected_value": "other@dmart.in"}, "care@dmart.in", "consumer_care", mode="strict")

    # 7. Empty / unusable tokens never auto-match and count in unscoreable tally
    assert not is_scoreable_gt("---", "mrp", mode="strict")
    assert not is_scoreable_gt("India Pvt Ltd", "manufacturer", mode="strict")
    assert not values_match({"detected_value": "Rs. 50"}, "---", "mrp", mode="strict")
    gt_rows = {f: {"true_value": "", "visible_and_readable": "no"} for f in EVAL_FIELDS}
    gt_rows["mrp"] = {"true_value": "---", "visible_and_readable": "yes"}
    gt_rows["manufacturer"] = {"true_value": "India Pvt Ltd", "visible_and_readable": "yes"}
    deltas, fails, vis_cnt, _ = score_verified_photo(
        {"mrp": {"detected_value": "Rs. 50", "numeric_value": 50.0}},
        gt_rows,
        mode="strict",
    )
    assert vis_cnt == 2
    assert deltas["mrp"]["unscoreable"] == 1 and deltas["mrp"]["tp"] == 0 and deltas["mrp"]["fp"] == 0 and deltas["mrp"]["fn"] == 0
    assert deltas["manufacturer"]["unscoreable"] == 1 and deltas["manufacturer"]["tp"] == 0 and deltas["manufacturer"]["fn"] == 0
    assert all(f["reason"] == "UNSCOREABLE_LABEL" for f in fails)

    # 8. Zero-field contact sheet
    gt_csv = tmp_path / "gt.csv"
    img = np.full((60, 60, 3), 120, dtype=np.uint8)
    cv2.imwrite(str(tmp_path / "IMG_10.jpg"), img)
    with open(gt_csv, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["filename", "field", "visible_and_readable", "verification_status"])
        w.writeheader()
        for f in EVAL_FIELDS:
            w.writerow({"filename": "IMG_10.jpg", "field": f, "visible_and_readable": "no", "verification_status": "VERIFIED"})
    zf = build_zero_field_contact_sheet(str(gt_csv), str(tmp_path), str(tmp_path / "zf.html"))
    assert zf["zero_field_count"] == 1
    assert "IMG_10.jpg" in (tmp_path / "zf.html").read_text(encoding="utf-8")
    assert "http://" not in (tmp_path / "zf.html").read_text(encoding="utf-8")


def test_label_sanity_report_flags_expected_issues(tmp_path):
    assert any("11 digits" in r for r in inspect_label_row({"field": "fssai_license", "visible_and_readable": "yes", "true_value": "10014022000"}))
    assert any("missing unit" in r for r in inspect_label_row({"field": "net_quantity", "visible_and_readable": "yes", "true_value": "500"}))
    assert any("count/non-mass/vol" in r for r in inspect_label_row({"field": "net_quantity", "visible_and_readable": "yes", "true_value": "1N"}))
    assert any("contains 2 alternatives" in r for r in inspect_label_row({"field": "manufacturing_date", "visible_and_readable": "yes", "true_value": "14/07/26 / 21/07/26"}))
    assert any("contains 2 alternatives" in r for r in inspect_label_row({"field": "manufacturer", "visible_and_readable": "yes", "true_value": "ALIGN RETAIL TRADES PVT. LTD./ Avenue Supermarts Ltd. (ASL)"}))
    assert any("empty" in r for r in inspect_label_row({"field": "mrp", "visible_and_readable": "yes", "true_value": ""}))

    gt_csv = tmp_path / "gt.csv"
    rows = [
        {"filename": "IMG_1.HEIC", "field": "mrp", "visible_and_readable": "yes", "true_value": "50"},
        {"filename": "IMG_2.HEIC", "field": "fssai_license", "visible_and_readable": "yes", "true_value": "10014022000"},
    ]
    with open(gt_csv, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    res = generate_sanity_report(str(gt_csv), str(tmp_path), str(tmp_path / "rev.csv"), str(tmp_path / "rev.html"))
    assert res["flagged_cells"] == 1
    assert (tmp_path / "rev.csv").exists()
    assert "http://" not in (tmp_path / "rev.html").read_text(encoding="utf-8")


def test_sensitivity_exclusions_and_failure_gallery(tmp_path):
    pre_reg = load_sensitivity_exclusions()
    assert len(pre_reg) == 6
    assert any(x["filename"] == "IMG_5516.HEIC" and x["field"] == "fssai_license" for x in pre_reg)
    assert any(x["filename"] == "IMG_5646.HEIC" and x["field"] == "expiry_date" for x in pre_reg)

    rows = []
    for i in range(40):
        fn = f"IMG_{8000 + i}.HEIC" if i > 0 else "IMG_5516.HEIC"
        for f in EVAL_FIELDS:
            is_vis = (f in ("mrp", "fssai_license"))
            tv = "10014022000" if (fn == "IMG_5516.HEIC" and f == "fssai_license") else ("50" if is_vis else "")
            rows.append({
                "filename": fn,
                "split": "test",
                "seen_status": "UNSEEN",
                "field": f,
                "true_value": tv,
                "visible_in_photos": "yes" if is_vis else "no",
                "readable": "yes" if is_vis else "no",
                "visible_and_readable": "yes" if is_vis else "no",
                "verification_status": "VERIFIED",
            })
    with open(tmp_path / "ocr_ground_truth_corrected.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(tmp_path / "label_review_list.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["filename", "field", "visible_and_readable", "typed_value", "reason"])
        w.writeheader()
        w.writerow({"filename": "IMG_5516.HEIC", "field": "fssai_license", "visible_and_readable": "yes", "typed_value": "10014022000", "reason": "11 digits"})

    res = evaluate_split(str(tmp_path), target_split="test", use_quality_gate=False)
    assert res["overall"]["fn"] == 80
    assert res["sensitivity_overall"]["fn"] == 79
    assert len(res["sensitivity_excluded_cells"]) == 1
    flagged_fails = [f for f in res["failures"] if f["flagged_in_review_list"]]
    assert len(flagged_fails) == 1 and flagged_fails[0]["filename"] == "IMG_5516.HEIC"
    gal = build_failure_gallery_html(res, str(tmp_path / "gallery.html"))
    gal_text = open(gal, "r", encoding="utf-8").read()
    assert "FLAGGED CELL" in gal_text
    assert "http://" not in gal_text
