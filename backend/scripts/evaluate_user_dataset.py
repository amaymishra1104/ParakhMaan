"""Phase 2/3 Evaluator: Product-level precision and recall on dev (or final test once).

Strict Rules:
  - Uses ONLY rows marked verification_status=VERIFIED AND visible_in_photos=yes
    AND readable=yes for the TP/FP/FN denominator.
  - Never treats pre-filled UNVERIFIED OCR rows as ground truth; always counts
    and reports unverified_rows explicitly.
  - Refuses to touch `test` split unless `--run-final-test-once` is passed.
  - Reports INCONCLUSIVE with exact counts instead of a percentage whenever the
    test pool has fewer than 10 products OR fewer than 40 verified visible+readable fields.
  - Saves visual crops for every verified visible+readable failure when requested.
"""

import argparse
import csv
import json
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

from app.services.declaration_service import declaration_extractor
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


def _norm_tokens(val: str) -> str:
    return re.sub(r"[^a-z0-9.]+", " ", (val or "").lower()).strip()


def values_match(extracted_decl: Dict[str, Any], expected_val: str, field: str) -> bool:
    if not expected_val or expected_val.strip().upper().startswith("N/A"):
        return False
    det = str(extracted_decl.get("detected_value") or "")
    norm = str(extracted_decl.get("normalized_value") or "")
    combined = f"{det} {norm}".lower()
    exp_low = expected_val.strip().lower()

    if field == "mrp":
        m_exp = re.findall(r"[0-9]+(?:\.[0-9]+)?", exp_low)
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
    if field in ("manufacturing_date", "expiry_date"):
        toks_exp = re.findall(r"[a-z0-9]+", exp_low)
        toks_det = re.findall(r"[a-z0-9]+", combined)
        if toks_exp and all(t in toks_det for t in toks_exp):
            return True
    exp_toks = [t for t in _norm_tokens(exp_low).split() if len(t) >= 2]
    if not exp_toks:
        return True
    hits = sum(1 for t in exp_toks if t in _norm_tokens(combined))
    return (hits / float(len(exp_toks))) >= 0.45


def load_mapping_and_gt(user_dir: str) -> Tuple[Dict[str, List[Dict[str, str]]], List[Dict[str, str]]]:
    corr_map = os.path.join(user_dir, "image_to_product_corrected.csv")
    map_path = corr_map if os.path.exists(corr_map) else os.path.join(user_dir, "image_to_product.csv")

    corr_gt = os.path.join(user_dir, "ocr_ground_truth_corrected.csv")
    gt_path = corr_gt if os.path.exists(corr_gt) else os.path.join(user_dir, "ocr_ground_truth_review.csv")

    prod_images: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    with open(map_path, "r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            prod_images[row["product_id"].strip()].append(row)

    gt_rows: List[Dict[str, str]] = []
    with open(gt_path, "r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            gt_rows.append(row)

    return prod_images, gt_rows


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
        # Save resized overview crop when no bounding box was localized
        scale = min(1.0, 900.0 / float(max(h, w)))
        crop = cv2.resize(bgr, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cv2.imwrite(out_path, crop)
    return out_path


def evaluate_split(
    user_dir: str,
    target_split: str = "dev",
    ocr_mode: str = "accurate",
    use_quality_gate: bool = True,
    max_products: Optional[int] = None,
    save_failure_crops_dir: Optional[str] = None,
) -> Dict[str, Any]:
    prod_images, gt_rows = load_mapping_and_gt(user_dir)
    selected_pids = sorted(
        pid for pid, imgs in prod_images.items()
        if any((im.get("split") or "dev").strip().lower() == target_split for im in imgs)
    )
    if max_products is not None:
        selected_pids = selected_pids[:max_products]

    # Guard: test split must never include TUNED/SEEN photos
    if target_split == "test":
        leaked = [
            (pid, im.get("filename"))
            for pid in selected_pids
            for im in prod_images[pid]
            if (im.get("seen_status") or "").strip().upper() == "TUNED/SEEN"
        ]
        if leaked:
            raise ValueError(f"Refusing test evaluation: TUNED/SEEN photo(s) present in test split: {leaked}")

    gt_index: Dict[Tuple[str, str], Dict[str, str]] = {
        (r["product_id"].strip(), r["field"].strip()): r
        for r in gt_rows
        if r["product_id"].strip() in selected_pids
    }

    latencies_ms: List[float] = []
    retake_count = 0
    total_images = 0
    product_merged: Dict[str, Dict[str, Dict[str, Any]]] = {}
    per_image_records: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for pid in selected_pids:
        per_img_decls: List[List[Dict[str, Any]]] = []
        per_img_meta: List[Dict[str, Any]] = []
        for im_row in prod_images[pid]:
            fname = im_row["filename"].strip()
            img_path = os.path.join(user_dir, fname)
            if not os.path.exists(img_path):
                continue
            total_images += 1
            res = run_image_ocr_pipeline(
                file_path=img_path,
                image_id=fname,
                surface_type="UNKNOWN",
                ocr_mode=ocr_mode,
                use_quality_gate=use_quality_gate,
            )
            latencies_ms.append(float(res["scan_time_ms"]))
            if res["retake_required"]:
                retake_count += 1
            per_img_decls.append(res["declarations"])
            per_img_meta.append({
                "image_id": fname,
                "surface_type": "UNKNOWN",
                "retake_required": res["retake_required"],
                "quality_score": res["quality_meta"].get("quality_score"),
            })
            per_image_records[pid].append({
                "filename": fname,
                "path": img_path,
                "retake_required": res["retake_required"],
                "scan_time_ms": res["scan_time_ms"],
                "spans_count": len(res["ocr_spans"]),
                "declarations": res["declarations"],
            })
        merged = declaration_extractor.merge_multi_view_declarations(per_img_decls, per_img_meta)
        product_merged[pid] = {d["field_name"]: d for d in merged}

    counts = {
        "total_gt_rows": len(gt_index),
        "verified_rows": 0,
        "unverified_rows": 0,
        "verified_visible_readable": 0,
        "verified_not_visible": 0,
        "verified_unreadable": 0,
    }
    stats_per_field: Dict[str, Dict[str, int]] = {
        f: {"tp": 0, "fp": 0, "fn": 0, "not_visible": 0, "unreadable": 0, "unverified": 0}
        for f in EVAL_FIELDS
    }
    failures: List[Dict[str, Any]] = []

    for (pid, field), gt in sorted(gt_index.items()):
        if field not in stats_per_field:
            continue
        v_status = (gt.get("verification_status") or "UNVERIFIED").strip().upper()
        if v_status != "VERIFIED":
            counts["unverified_rows"] += 1
            stats_per_field[field]["unverified"] += 1
            continue

        counts["verified_rows"] += 1
        vis = (gt.get("visible_in_photos") or "").strip().lower() in ("yes", "y", "true", "1")
        readable = (gt.get("readable") or "").strip().lower() in ("yes", "y", "true", "1")
        true_val = (gt.get("true_value") or "").strip()

        if not vis:
            counts["verified_not_visible"] += 1
            stats_per_field[field]["not_visible"] += 1
        elif not readable:
            counts["verified_unreadable"] += 1
            stats_per_field[field]["unreadable"] += 1
        elif true_val and not true_val.upper().startswith("N/A"):
            counts["verified_visible_readable"] += 1

        det = product_merged.get(pid, {}).get(field)
        if vis and readable and true_val and not true_val.upper().startswith("N/A"):
            if det and values_match(det, true_val, field):
                stats_per_field[field]["tp"] += 1
            else:
                reason = "WRONG_VALUE" if det else "MISSED_EXTRACTION"
                if det:
                    stats_per_field[field]["fp"] += 1
                stats_per_field[field]["fn"] += 1
                crop_path = ""
                if save_failure_crops_dir and per_image_records.get(pid):
                    target_img = (det.get("image_id") if det else None) or per_image_records[pid][0]["filename"]
                    src_rec = next((r for r in per_image_records[pid] if r["filename"] == target_img), per_image_records[pid][0])
                    crop_file = os.path.join(save_failure_crops_dir, f"{pid}_{field}_{reason}.jpg")
                    crop_path = _save_failure_crop(src_rec["path"], det.get("bbox") if det else None, crop_file)
                failures.append({
                    "product_id": pid,
                    "field": field,
                    "reason": reason,
                    "expected": true_val,
                    "predicted": (det.get("normalized_value") or det.get("detected_value")) if det else None,
                    "crop_path": crop_path,
                })
        elif det is not None and not vis:
            stats_per_field[field]["fp"] += 1

    # Rule 1: test pool with < 10 products or < 40 verified visible+readable fields is INCONCLUSIVE
    conclusive = True
    inconclusive_reasons: List[str] = []
    if len(selected_pids) < 10:
        conclusive = False
        inconclusive_reasons.append(f"products={len(selected_pids)} < 10")
    if counts["verified_visible_readable"] < 40:
        conclusive = False
        inconclusive_reasons.append(f"verified_visible_readable_fields={counts['verified_visible_readable']} < 40")

    summary_fields = {}
    for f, s in stats_per_field.items():
        tp, fp, fn = s["tp"], s["fp"], s["fn"]
        denom = tp + fn
        prec = round(tp / (tp + fp), 3) if (conclusive and (tp + fp) > 0) else None
        rec = round(tp / denom, 3) if (conclusive and denom > 0) else None
        summary_fields[f] = {
            **s,
            "denom": denom,
            "precision": prec,
            "recall": rec,
        }

    arr = np.array(latencies_ms, dtype=float) if latencies_ms else np.array([0.0])
    return {
        "split": target_split,
        "status": "CONCLUSIVE" if conclusive else "INCONCLUSIVE",
        "inconclusive_reasons": inconclusive_reasons,
        "ocr_mode": ocr_mode,
        "use_quality_gate": use_quality_gate,
        "products_evaluated": len(selected_pids),
        "images_evaluated": total_images,
        "retake_flagged": retake_count,
        "label_counts": counts,
        "latency_ms": {
            "mean_ms": round(float(np.mean(arr)), 1),
            "p50_ms": round(float(np.percentile(arr, 50)), 1),
            "p95_ms": round(float(np.percentile(arr, 95)), 1),
        },
        "per_field": summary_fields,
        "failures": failures,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-dir", default=os.path.join(REPO_ROOT, "dataset_user"))
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--run-final-test-once", action="store_true")
    parser.add_argument("--mode", choices=["quick", "accurate"], default="accurate")
    parser.add_argument("--no-quality-gate", dest="quality_gate", action="store_false", default=True)
    parser.add_argument("--max-products", type=int, default=None)
    args = parser.parse_args()

    if args.split == "test" and not args.run_final_test_once:
        raise SystemExit("Refusing to touch 'test' split without --run-final-test-once (Phase 3 final run only).")

    crops_dir = os.path.join(BACKEND_DIR, "storage", "benchmarks", f"user_failure_crops_{args.split}")
    res = evaluate_split(
        user_dir=os.path.abspath(args.user_dir),
        target_split=args.split,
        ocr_mode=args.mode,
        use_quality_gate=args.quality_gate,
        max_products=args.max_products,
        save_failure_crops_dir=crops_dir,
    )
    print(f"=== {res['split'].upper()} Evaluation [{res['status']}] (products={res['products_evaluated']}, images={res['images_evaluated']}, retake={res['retake_flagged']}) ===")
    if res["inconclusive_reasons"]:
        print(f"Inconclusive reasons: {', '.join(res['inconclusive_reasons'])}")
    print(f"Labels: {res['label_counts']}")
    print(f"Latency ({res['ocr_mode']}): mean={res['latency_ms']['mean_ms']}ms, p95={res['latency_ms']['p95_ms']}ms")
    print(f"{'Field':<20} | {'TP':<3} | {'FP':<3} | {'FN':<3} | {'Denom':<5} | {'Unver':<5} | {'Prec':<12} | {'Rec'}")
    print("-" * 82)
    for f, s in res["per_field"].items():
        p_str = f"{s['precision']:.3f}" if s["precision"] is not None else "INCONCLUSIVE"
        r_str = f"{s['recall']:.3f}" if s["recall"] is not None else "INCONCLUSIVE"
        print(f"{f:<20} | {s['tp']:<3} | {s['fp']:<3} | {s['fn']:<3} | {s['denom']:<5} | {s['unverified']:<5} | {p_str:<12} | {r_str}")

    out_path = os.path.join(BACKEND_DIR, "storage", "benchmarks", f"user_eval_{res['split']}_{res['ocr_mode']}.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=2)
    print(f"Saved report to {out_path}")


if __name__ == "__main__":
    main()
