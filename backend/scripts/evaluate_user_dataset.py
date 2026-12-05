"""Per-photo Legal Metrology OCR evaluator with Wilson 95% confidence intervals.

Strict Rules:
  - Evaluates strictly PER PHOTO (no multi-view product grouping).
  - Counts a photo only when its ground-truth rows have verification_status=VERIFIED.
  - On each verified photo:
      * A field enters the recall denominator ONLY if marked visible+readable.
      * A match on a visible+readable field counts as TP.
      * A wrong value on a visible+readable field counts as BOTH FP and FN.
      * A missed visible+readable field counts as FN.
      * Any extracted value on a photo where that field is NOT marked visible+readable counts as FP.
  - Reports per-field and overall micro-averaged precision and recall with Wilson 95% CIs,
    plus exact photo and field counts behind every metric.
  - Final-test guard: refuses --split test without --run-final-test-once, blocks if any
    TUNED/SEEN photo is in test, and returns INCONCLUSIVE unless >= 40 verified test photos
    AND >= 60 verified visible+readable fields exist.
"""

import argparse
import csv
import json
import math
import os
import re
import sys
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SCRIPT_DIR)
REPO_ROOT = os.path.dirname(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)

from app.services.image_io import load_image_bgr
from app.services.inspection_pipeline import run_image_ocr_pipeline

EVAL_FIELDS = [
    "mrp",
    "net_quantity",
    "manufacturing_date",
    "expiry_date",
    "manufacturer",
    "consumer_care",
    "fssai_license",
]


def wilson_ci(successes: int, total: int, z: float = 1.959963984540054) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Compute proportion and 95% Wilson score confidence interval (lo, hi)."""
    if total <= 0:
        return None, None, None
    p = float(successes) / float(total)
    z2 = z * z
    denom = 1.0 + z2 / float(total)
    center = (p + z2 / (2.0 * float(total))) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * float(total))) / float(total))) / denom
    lo = max(0.0, center - half)
    hi = min(1.0, center + half)
    return round(p, 4), round(lo, 4), round(hi, 4)


MATCHING_RULES: Dict[str, str] = {
    "case_sensitivity": "Case-insensitive comparison on both expected label and extracted detected_value/normalized_value.",
    "phone_and_licence_normalization": "Ignore spaces, dashes, and punctuation (digits-only substring match) for fssai_license and phone-like consumer_care alternatives (>= 7 digits, no '@').",
    "currency_symbols": "Ignore currency symbols (₹, Rs., Rs, INR, $) in MRP and text token normalization.",
    "slash_alternatives": "Split label cells on ' / ' (whitespace-padded slash so dates like DD/MM/YY remain intact); matches if the extracted declaration matches ANY alternative.",
    "existing_evaluator_fuzzy_matching": (
        "Preserved verbatim from original evaluate_user_dataset.py (no new fuzzy matching added): "
        "(1) mrp numeric_value float match within < 0.01; "
        "(2) net_quantity float quantity match within < 0.01 when unit regex matches and quantity is present; "
        "(3) fssai_license digits-only substring containment; "
        "(4) manufacturing_date/expiry_date all alphanumeric tokens present in extracted tokens, else falls through to (5); "
        "(5) general fallback over >=2-char alphanumeric+dot tokens requiring token recall >= 0.45 (which can match partial dates/strings >= 0.45 overlap)."
    ),
}

_CURRENCY_RE = re.compile(r"(?:₹|\$|rs\.?|inr)", re.IGNORECASE)


def _strip_currency_symbols(val: str) -> str:
    return _CURRENCY_RE.sub(" ", val or "")


def _norm_tokens(val: str) -> str:
    cleaned = _strip_currency_symbols(val)
    return re.sub(r"[^a-z0-9.]+", " ", cleaned.lower()).strip()


def _split_gt_alternatives(expected_val: str) -> List[str]:
    if " / " not in (expected_val or ""):
        return [expected_val.strip()] if (expected_val or "").strip() else []
    return [part.strip() for part in expected_val.split(" / ") if part.strip()]


def _match_single_value(extracted_decl: Dict[str, Any], expected_alt: str, field: str) -> bool:
    if not expected_alt or expected_alt.strip().upper().startswith("N/A"):
        return False
    det = str(extracted_decl.get("detected_value") or "")
    norm = str(extracted_decl.get("normalized_value") or "")
    combined = f"{det} {norm}".lower()
    exp_low = expected_alt.strip().lower()
    exp_no_curr = _strip_currency_symbols(exp_low).strip()

    if field == "mrp":
        m_exp = re.findall(r"[0-9]+(?:\.[0-9]+)?", exp_no_curr)
        m_det = extracted_decl.get("numeric_value")
        if m_exp and m_det is not None:
            return abs(float(m_exp[0]) - float(m_det)) < 0.01
    if field == "net_quantity":
        m_exp = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([a-zA-Z]+)", exp_low)
        if m_exp and extracted_decl.get("quantity") is not None:
            return abs(float(m_exp.group(1)) - float(extracted_decl["quantity"])) < 0.01
    if field == "fssai_license":
        d_exp = re.sub(r"\D", "", exp_low)
        d_det = re.sub(r"\D", "", combined)
        return bool(d_exp) and d_exp in d_det
    if field == "consumer_care" and "@" not in exp_low:
        d_exp = re.sub(r"\D", "", exp_low)
        if len(d_exp) >= 7:
            d_det = re.sub(r"\D", "", combined)
            if d_exp in d_det:
                return True
    if field in ("manufacturing_date", "expiry_date"):
        toks_exp = re.findall(r"[a-z0-9]+", exp_low)
        toks_det = re.findall(r"[a-z0-9]+", combined)
        if toks_exp and all(t in toks_det for t in toks_exp):
            return True
    exp_toks = [t for t in _norm_tokens(exp_no_curr).split() if len(t) >= 2]
    if not exp_toks:
        return True
    hits = sum(1 for t in exp_toks if t in _norm_tokens(combined))
    return (hits / float(len(exp_toks))) >= 0.45


def values_match(extracted_decl: Dict[str, Any], expected_val: str, field: str) -> bool:
    if not expected_val or expected_val.strip().upper().startswith("N/A"):
        return False
    alternatives = _split_gt_alternatives(expected_val)
    return any(_match_single_value(extracted_decl, alt, field) for alt in alternatives)


def _row_photo_key(row: Dict[str, str]) -> str:
    fn = (row.get("filename") or "").strip()
    if fn:
        return fn
    # Backward compatibility if legacy product CSV is passed
    pu = (row.get("photos_used") or "").strip()
    if pu:
        return pu.split(",")[0].strip()
    return (row.get("product_id") or "").strip()


def _is_visible_and_readable(row: Dict[str, str]) -> bool:
    vr = (row.get("visible_and_readable") or "").strip().lower()
    if vr in ("yes", "y", "true", "1"):
        return True
    if vr in ("no", "n", "false", "0"):
        return False
    vis = (row.get("visible_in_photos") or "").strip().lower() in ("yes", "y", "true", "1")
    read = (row.get("readable") or "").strip().lower() in ("yes", "y", "true", "1")
    return vis and read


def load_per_photo_gt(user_dir: str) -> Tuple[Dict[str, Dict[str, str]], List[Dict[str, str]]]:
    meta_by_file: Dict[str, Dict[str, str]] = {}
    for meta_name in ("sample_manifest.csv", "image_to_product_corrected.csv", "image_to_product.csv"):
        mp = os.path.join(user_dir, meta_name)
        if not os.path.exists(mp):
            continue
        with open(mp, "r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                fn = (row.get("filename") or "").strip()
                if fn and fn not in meta_by_file:
                    meta_by_file[fn] = row

    corr_gt = os.path.join(user_dir, "ocr_ground_truth_corrected.csv")
    gt_path = corr_gt if os.path.exists(corr_gt) else os.path.join(user_dir, "ocr_ground_truth_review.csv")
    gt_rows: List[Dict[str, str]] = []
    if os.path.exists(gt_path):
        with open(gt_path, "r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                gt_rows.append(row)
    return meta_by_file, gt_rows


def _save_failure_crop(img_path: str, bbox: Optional[List[float]], out_path: str) -> str:
    bgr = load_image_bgr(img_path)
    if bgr is None:
        return ""
    h, w = bgr.shape[:2]
    if bbox and len(bbox) == 4:
        x1 = max(0, int(bbox[0] - 40))
        y1 = max(0, int(bbox[1] - 40))
        x2 = min(w, int(bbox[2] + 40))
        y2 = min(h, int(bbox[3] + 40))
        crop = bgr[y1:y2, x1:x2] if (x2 - x1 > 20 and y2 - y1 > 20) else bgr
    else:
        scale = min(1.0, 900.0 / float(max(h, w)))
        crop = cv2.resize(bgr, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cv2.imwrite(out_path, crop)
    return out_path


def score_verified_photo(
    predictions: Dict[str, Dict[str, Any]],
    photo_gt_rows: Dict[str, Dict[str, str]],
) -> Tuple[Dict[str, Dict[str, int]], List[Dict[str, Any]], int, int]:
    """
    Score one verified photo across EVAL_FIELDS.
    Returns (field_deltas, failures, visible_readable_count, not_visible_count).
    """
    deltas: Dict[str, Dict[str, int]] = {
        f: {"tp": 0, "fp": 0, "fn": 0, "visible_readable": 0, "not_visible": 0}
        for f in EVAL_FIELDS
    }
    failures: List[Dict[str, Any]] = []
    vis_cnt = 0
    not_vis_cnt = 0

    for f in EVAL_FIELDS:
        gt = photo_gt_rows.get(f)
        if not gt:
            continue
        vis_read = _is_visible_and_readable(gt)
        true_val = (gt.get("true_value") or "").strip()
        det = predictions.get(f)

        if vis_read and true_val and not true_val.upper().startswith("N/A"):
            vis_cnt += 1
            deltas[f]["visible_readable"] += 1
            if det and values_match(det, true_val, f):
                deltas[f]["tp"] += 1
            elif det:
                deltas[f]["fp"] += 1
                deltas[f]["fn"] += 1
                failures.append({
                    "field": f,
                    "reason": "WRONG_VALUE",
                    "expected": true_val,
                    "predicted": det.get("normalized_value") or det.get("detected_value"),
                    "bbox": det.get("bbox"),
                })
            else:
                deltas[f]["fn"] += 1
                failures.append({
                    "field": f,
                    "reason": "MISSED_EXTRACTION",
                    "expected": true_val,
                    "predicted": None,
                    "bbox": None,
                })
        else:
            not_vis_cnt += 1
            deltas[f]["not_visible"] += 1
            if det is not None:
                deltas[f]["fp"] += 1
                failures.append({
                    "field": f,
                    "reason": "FALSE_POSITIVE_NOT_VISIBLE",
                    "expected": "",
                    "predicted": det.get("normalized_value") or det.get("detected_value"),
                    "bbox": det.get("bbox"),
                })

    return deltas, failures, vis_cnt, not_vis_cnt


def evaluate_split(
    user_dir: str,
    target_split: str = "dev",
    ocr_mode: str = "accurate",
    use_quality_gate: bool = True,
    max_photos: Optional[int] = None,
    save_failure_crops_dir: Optional[str] = None,
) -> Dict[str, Any]:
    meta_by_file, gt_rows = load_per_photo_gt(user_dir)

    rows_by_photo: Dict[str, Dict[str, Dict[str, str]]] = defaultdict(dict)
    split_by_photo: Dict[str, str] = {}
    seen_by_photo: Dict[str, str] = {}

    for row in gt_rows:
        fn = _row_photo_key(row)
        fld = (row.get("field") or "").strip()
        if not fn or fld not in EVAL_FIELDS:
            continue
        rows_by_photo[fn][fld] = row
        split_by_photo[fn] = (row.get("split") or meta_by_file.get(fn, {}).get("split") or "dev").strip().lower()
        seen_by_photo[fn] = (row.get("seen_status") or meta_by_file.get(fn, {}).get("seen_status") or "UNSEEN").strip().upper()

    # Check meta_by_file as well for any TUNED/SEEN assigned to test
    if target_split == "test":
        leaked = [
            fn for fn, meta in meta_by_file.items()
            if (meta.get("split") or "").strip().lower() == "test"
            and (meta.get("seen_status") or "").strip().upper() == "TUNED/SEEN"
        ]
        leaked.extend(
            fn for fn, sp in split_by_photo.items()
            if sp == "test" and seen_by_photo.get(fn) == "TUNED/SEEN" and fn not in leaked
        )
        if leaked:
            raise ValueError(f"Refusing test evaluation: TUNED/SEEN photo(s) present in test split: {sorted(leaked)}")

    selected_photos = sorted(fn for fn, sp in split_by_photo.items() if sp == target_split)
    if max_photos is not None:
        selected_photos = selected_photos[:max_photos]

    verified_photos: List[str] = []
    unverified_photos: List[str] = []
    for fn in selected_photos:
        fmap = rows_by_photo[fn]
        if fmap and all((r.get("verification_status") or "UNVERIFIED").strip().upper() == "VERIFIED" for r in fmap.values()):
            verified_photos.append(fn)
        else:
            unverified_photos.append(fn)

    # Guard for final test before wasting OCR scans when unready
    if target_split == "test" and len(verified_photos) < 40:
        pass  # Count visible fields below too so exact counts are always reported

    counts = {
        "total_photos_in_split": len(selected_photos),
        "verified_photos": len(verified_photos),
        "unverified_photos": len(unverified_photos),
        "verified_visible_readable_fields": 0,
        "verified_not_visible_or_unreadable_fields": 0,
    }
    stats_per_field: Dict[str, Dict[str, int]] = {
        f: {"tp": 0, "fp": 0, "fn": 0, "visible_readable": 0, "not_visible": 0, "photos_with_tp_or_fn": 0}
        for f in EVAL_FIELDS
    }

    latencies_ms: List[float] = []
    retake_count = 0
    failures: List[Dict[str, Any]] = []

    for fn in verified_photos:
        img_path = os.path.join(user_dir, fn)
        if os.path.exists(img_path):
            res = run_image_ocr_pipeline(
                file_path=img_path,
                image_id=fn,
                surface_type="UNKNOWN",
                ocr_mode=ocr_mode,
                use_quality_gate=use_quality_gate,
            )
            latencies_ms.append(float(res["scan_time_ms"]))
            if res["retake_required"]:
                retake_count += 1
            pred_map: Dict[str, Dict[str, Any]] = {}
            for d in res["declarations"]:
                fld = d.get("field_name")
                if fld not in EVAL_FIELDS:
                    continue
                if fld not in pred_map or float(d.get("confidence", 0.0)) > float(pred_map[fld].get("confidence", 0.0)):
                    pred_map[fld] = d
        else:
            pred_map = {}

        deltas, ph_fails, vc, nvc = score_verified_photo(pred_map, rows_by_photo[fn])
        counts["verified_visible_readable_fields"] += vc
        counts["verified_not_visible_or_unreadable_fields"] += nvc
        for f in EVAL_FIELDS:
            for k in ("tp", "fp", "fn", "visible_readable", "not_visible"):
                stats_per_field[f][k] += deltas[f][k]
            if deltas[f]["tp"] + deltas[f]["fn"] > 0:
                stats_per_field[f]["photos_with_tp_or_fn"] += 1

        for fail in ph_fails:
            crop_path = ""
            if save_failure_crops_dir and os.path.exists(img_path):
                crop_file = os.path.join(save_failure_crops_dir, f"{os.path.splitext(fn)[0]}_{fail['field']}_{fail['reason']}.jpg")
                crop_path = _save_failure_crop(img_path, fail.get("bbox"), crop_file)
            failures.append({
                "filename": fn,
                "field": fail["field"],
                "reason": fail["reason"],
                "expected": fail["expected"],
                "predicted": fail["predicted"],
                "crop_path": crop_path,
            })

    conclusive = True
    inconclusive_reasons: List[str] = []
    if len(verified_photos) < 40:
        conclusive = False
        inconclusive_reasons.append(f"verified_photos={len(verified_photos)} < 40")
    if counts["verified_visible_readable_fields"] < 60:
        conclusive = False
        inconclusive_reasons.append(f"verified_visible_readable_fields={counts['verified_visible_readable_fields']} < 60")

    summary_fields: Dict[str, Any] = {}
    tot_tp = 0
    tot_fp = 0
    tot_fn = 0
    for f, s in stats_per_field.items():
        tp, fp, fn_cnt = s["tp"], s["fp"], s["fn"]
        tot_tp += tp
        tot_fp += fp
        tot_fn += fn_cnt
        p_den = tp + fp
        r_den = tp + fn_cnt
        if conclusive:
            prec, p_lo, p_hi = wilson_ci(tp, p_den)
            rec, r_lo, r_hi = wilson_ci(tp, r_den)
        else:
            prec, p_lo, p_hi = None, None, None
            rec, r_lo, r_hi = None, None, None
        summary_fields[f] = {
            **s,
            "verified_photos": len(verified_photos),
            "precision_denom": p_den,
            "recall_denom": r_den,
            "precision": prec,
            "precision_ci95": [p_lo, p_hi] if p_lo is not None else None,
            "recall": rec,
            "recall_ci95": [r_lo, r_hi] if r_lo is not None else None,
        }

    if conclusive:
        ov_p, ov_p_lo, ov_p_hi = wilson_ci(tot_tp, tot_tp + tot_fp)
        ov_r, ov_r_lo, ov_r_hi = wilson_ci(tot_tp, tot_tp + tot_fn)
    else:
        ov_p, ov_p_lo, ov_p_hi = None, None, None
        ov_r, ov_r_lo, ov_r_hi = None, None, None

    overall = {
        "verified_photos": len(verified_photos),
        "tp": tot_tp,
        "fp": tot_fp,
        "fn": tot_fn,
        "precision_denom": tot_tp + tot_fp,
        "recall_denom": tot_tp + tot_fn,
        "precision": ov_p,
        "precision_ci95": [ov_p_lo, ov_p_hi] if ov_p_lo is not None else None,
        "recall": ov_r,
        "recall_ci95": [ov_r_lo, ov_r_hi] if ov_r_lo is not None else None,
    }

    arr = np.array(latencies_ms, dtype=float) if latencies_ms else np.array([0.0])
    return {
        "split": target_split,
        "unit": "per_photo",
        "status": "CONCLUSIVE" if conclusive else "INCONCLUSIVE",
        "inconclusive_reasons": inconclusive_reasons,
        "ocr_mode": ocr_mode,
        "use_quality_gate": use_quality_gate,
        "photos_evaluated": len(verified_photos),
        "retake_flagged": retake_count,
        "label_counts": counts,
        "latency_ms": {
            "mean_ms": round(float(np.mean(arr)), 1),
            "p50_ms": round(float(np.percentile(arr, 50)), 1),
            "p95_ms": round(float(np.percentile(arr, 95)), 1),
        },
        "overall": overall,
        "per_field": summary_fields,
        "failures": failures,
    }


def _fmt_ci(val: Optional[float], ci: Optional[List[float]], k: int, n: int) -> str:
    if val is None or ci is None:
        return f"INCONCLUSIVE ({k}/{n})"
    return f"{val:.3f} [{ci[0]:.3f}, {ci[1]:.3f}] ({k}/{n})"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-dir", default=os.path.join(REPO_ROOT, "dataset_user"))
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--run-final-test-once", action="store_true")
    parser.add_argument("--mode", choices=["quick", "accurate"], default="accurate")
    parser.add_argument("--no-quality-gate", dest="quality_gate", action="store_false", default=True)
    parser.add_argument("--max-photos", type=int, default=None)
    args = parser.parse_args()

    if args.split == "test" and not args.run_final_test_once:
        raise SystemExit("Refusing to touch 'test' split without --run-final-test-once (final evaluation only).")

    crops_dir = os.path.join(BACKEND_DIR, "storage", "benchmarks", f"user_failure_crops_{args.split}")
    res = evaluate_split(
        user_dir=os.path.abspath(args.user_dir),
        target_split=args.split,
        ocr_mode=args.mode,
        use_quality_gate=args.quality_gate,
        max_photos=args.max_photos,
        save_failure_crops_dir=crops_dir,
    )
    print(f"=== PER-PHOTO {res['split'].upper()} Evaluation [{res['status']}] (verified_photos={res['photos_evaluated']}, retake={res['retake_flagged']}) ===")
    if res["inconclusive_reasons"]:
        print(f"Inconclusive reasons: {', '.join(res['inconclusive_reasons'])}")
    print(f"Counts: {res['label_counts']}")
    print(f"Latency ({res['ocr_mode']}): mean={res['latency_ms']['mean_ms']}ms, p95={res['latency_ms']['p95_ms']}ms")
    ov = res["overall"]
    print(
        f"OVERALL (photos={ov['verified_photos']}, fields={ov['recall_denom']}): "
        f"Precision={_fmt_ci(ov['precision'], ov['precision_ci95'], ov['tp'], ov['precision_denom'])} | "
        f"Recall={_fmt_ci(ov['recall'], ov['recall_ci95'], ov['tp'], ov['recall_denom'])}"
    )
    print(f"{'Field':<20} | {'Photos':<6} | {'Fields':<6} | {'Precision [95% Wilson CI]':<34} | {'Recall [95% Wilson CI]'}")
    print("-" * 108)
    for f, s in res["per_field"].items():
        p_str = _fmt_ci(s["precision"], s["precision_ci95"], s["tp"], s["precision_denom"])
        r_str = _fmt_ci(s["recall"], s["recall_ci95"], s["tp"], s["recall_denom"])
        print(f"{f:<20} | {s['verified_photos']:<6} | {s['visible_readable']:<6} | {p_str:<34} | {r_str}")

    out_path = os.path.join(BACKEND_DIR, "storage", "benchmarks", f"user_eval_{res['split']}_{res['ocr_mode']}.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=2)
    print(f"Saved report to {out_path}")


if __name__ == "__main__":
    main()
