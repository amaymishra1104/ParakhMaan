"""Phase 2/3 Evaluator: Product-level precision and recall on dev (or final test once).

Evaluates strictly over fields marked visible_in_photos=yes AND readable=yes,
while separately reporting counts of not_visible, unreadable, and unverified fields.
By default refuses to touch the `test` split unless `--run-final-test-once` is explicitly passed.
"""

import argparse
import csv
import json
import os
import re
import sys
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SCRIPT_DIR)
REPO_ROOT = os.path.dirname(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)

from app.services.declaration_service import declaration_extractor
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


def evaluate_split(
    user_dir: str,
    target_split: str = "dev",
    ocr_mode: str = "accurate",
    use_quality_gate: bool = True,
    max_products: Optional[int] = None,
) -> Dict[str, Any]:
    prod_images, gt_rows = load_mapping_and_gt(user_dir)
    selected_pids = sorted(
        pid for pid, imgs in prod_images.items()
        if any((im.get("split") or "dev").strip().lower() == target_split for im in imgs)
    )
    if max_products is not None:
        selected_pids = selected_pids[:max_products]

    gt_index: Dict[Tuple[str, str], Dict[str, str]] = {
        (r["product_id"].strip(), r["field"].strip()): r
        for r in gt_rows
        if r["product_id"].strip() in selected_pids
    }

    latencies_ms: List[float] = []
    retake_count = 0
    total_images = 0
    product_merged: Dict[str, Dict[str, Dict[str, Any]]] = {}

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
        merged = declaration_extractor.merge_multi_view_declarations(per_img_decls, per_img_meta)
        product_merged[pid] = {d["field_name"]: d for d in merged}

    # Score metrics
    counts = {
        "verified_rows": 0,
        "unverified_rows": 0,
        "not_visible_rows": 0,
        "unreadable_rows": 0,
        "visible_readable_rows": 0,
    }
    stats_per_field: Dict[str, Dict[str, int]] = {
        f: {"tp": 0, "fp": 0, "fn": 0, "not_visible": 0, "unreadable": 0}
        for f in EVAL_FIELDS
    }

    for (pid, field), gt in gt_index.items():
        if field not in stats_per_field:
            continue
        v_status = (gt.get("verification_status") or "UNVERIFIED").strip().upper()
        if v_status == "VERIFIED":
            counts["verified_rows"] += 1
        else:
            counts["unverified_rows"] += 1

        vis = (gt.get("visible_in_photos") or "").strip().lower() in ("yes", "y", "true", "1")
        readable = (gt.get("readable") or "").strip().lower() in ("yes", "y", "true", "1")
        true_val = (gt.get("true_value") or "").strip()

        if not vis:
            counts["not_visible_rows"] += 1
            stats_per_field[field]["not_visible"] += 1
        elif not readable:
            counts["unreadable_rows"] += 1
            stats_per_field[field]["unreadable"] += 1
        else:
            counts["visible_readable_rows"] += 1

        det = product_merged.get(pid, {}).get(field)
        if vis and readable and true_val:
            if det and values_match(det, true_val, field):
                stats_per_field[field]["tp"] += 1
            elif det:
                stats_per_field[field]["fp"] += 1
                stats_per_field[field]["fn"] += 1
            else:
                stats_per_field[field]["fn"] += 1
        elif det is not None and not vis:
            # Extracted a value when field isn't visible in photos -> false positive
            stats_per_field[field]["fp"] += 1

    summary_fields = {}
    for f, s in stats_per_field.items():
        tp, fp, fn = s["tp"], s["fp"], s["fn"]
        prec = round(tp / (tp + fp), 3) if (tp + fp) > 0 else 0.0
        rec = round(tp / (tp + fn), 3) if (tp + fn) > 0 else 0.0
        summary_fields[f] = {
            **s,
            "denom": tp + fn,
            "precision": prec,
            "recall": rec,
        }

    arr = np.array(latencies_ms, dtype=float) if latencies_ms else np.array([0.0])
    return {
        "split": target_split,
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

    res = evaluate_split(
        user_dir=os.path.abspath(args.user_dir),
        target_split=args.split,
        ocr_mode=args.mode,
        use_quality_gate=args.quality_gate,
        max_products=args.max_products,
    )
    print(f"=== {res['split'].upper()} Evaluation (products={res['products_evaluated']}, images={res['images_evaluated']}, retake={res['retake_flagged']}) ===")
    print(f"Labels: {res['label_counts']}")
    print(f"Latency: mean={res['latency_ms']['mean_ms']}ms, p95={res['latency_ms']['p95_ms']}ms")
    print(f"{'Field':<20} | {'TP':<3} | {'FP':<3} | {'FN':<3} | {'Denom':<5} | {'NotVis':<6} | {'Prec':<6} | {'Rec'}")
    print("-" * 74)
    for f, s in res["per_field"].items():
        print(f"{f:<20} | {s['tp']:<3} | {s['fp']:<3} | {s['fn']:<3} | {s['denom']:<5} | {s['not_visible']:<6} | {s['precision']:<6.3f} | {s['recall']:.3f}")

    out_path = os.path.join(BACKEND_DIR, "storage", "benchmarks", f"user_eval_{res['split']}.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=2)
    print(f"Saved report to {out_path}")


if __name__ == "__main__":
    main()
