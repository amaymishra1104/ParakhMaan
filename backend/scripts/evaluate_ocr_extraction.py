import os
import sys
import csv
import json
import glob
import time
import argparse
import re
import numpy as np
from typing import Dict, Any, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.ocr_service import ocr_service
from app.services.declaration_service import declaration_extractor

STATUTORY_EVAL_FIELDS = [
    "mrp",
    "net_quantity",
    "manufacturing_date",
    "expiry_date",
    "manufacturer",
    "consumer_care",
    "fssai_license",
    "unit_sale_price",
    "batch_number",
    "pin_code",
    "veg_status",
]

CORE_REPORT_FIELDS = [
    "mrp",
    "net_quantity",
    "manufacturing_date",
    "expiry_date",
    "manufacturer",
    "consumer_care",
    "fssai_license",
]


def _load_checklist(checklist_path: str) -> Tuple[Dict[Tuple[str, str], Dict[str, Any]], int]:
    """Loads ocr_ground_truth_checklist.csv and returns verified row metadata + count."""
    verified_rows: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if not os.path.exists(checklist_path):
        return verified_rows, 0

    with open(checklist_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pid = (row.get("product_id") or "").strip()
            field = (row.get("statutory_field") or "").strip()
            v_status = (row.get("verification_status") or "").strip().upper()
            is_corr = (row.get("is_correct (Y/N)") or "").strip().upper()
            v_val = (row.get("verified_value") or "").strip()
            draft_val = (row.get("draft_ground_truth_value") or "").strip()

            is_verified = (
                v_status in ("VERIFIED", "CONFIRMED", "CORRECTED")
                or is_corr in ("Y", "YES", "N", "NO")
                or bool(v_val)
            )
            if is_verified and pid and field:
                gt_target = v_val if v_val else (draft_val if is_corr in ("Y", "YES") or v_status in ("VERIFIED", "CONFIRMED") else "")
                verified_rows[(pid, field)] = {
                    "target_value": gt_target,
                    "is_applicable": not gt_target.upper().startswith("N/A"),
                    "verification_status": v_status or "VERIFIED",
                }
    return verified_rows, len(verified_rows)


def _norm_tokens(val: str) -> str:
    return re.sub(r"[^a-z0-9.]+", " ", (val or "").lower()).strip()


def _values_match(extracted_decl: Dict[str, Any], expected_val: str, field: str) -> bool:
    """Checks whether extracted declaration matches expected value for verified scoring."""
    if not expected_val or expected_val.upper().startswith("N/A"):
        return False
    det = str(extracted_decl.get("detected_value") or "")
    norm = str(extracted_decl.get("normalized_value") or "")
    combined = f"{det} {norm}".lower()
    exp_low = expected_val.lower()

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
        digits_exp = re.sub(r"\D", "", exp_low)
        digits_det = re.sub(r"\D", "", combined)
        return bool(digits_exp) and digits_exp in digits_det
    if field == "pin_code":
        return exp_low.strip() in combined
    # Token overlap for text/date/address/care
    exp_toks = [t for t in _norm_tokens(exp_low).split() if len(t) >= 2]
    if not exp_toks:
        return True
    hits = sum(1 for t in exp_toks if t in _norm_tokens(combined))
    return (hits / float(len(exp_toks))) >= 0.4


def _run_pass(
    eval_images: List[str],
    products_dict: Dict[str, Any],
    img_to_prod: Dict[str, str],
    verified_rows: Dict[Tuple[str, str], Dict[str, Any]],
    max_dim_limit: Optional[int] = 1280,
    enable_rotation_fallback: bool = True,
) -> Dict[str, Any]:
    latencies_ms: List[float] = []
    field_stats_image = {f: {"tp": 0, "fp": 0, "fn": 0} for f in STATUTORY_EVAL_FIELDS}
    field_stats_product = {f: {"tp": 0, "fp": 0, "fn": 0} for f in STATUTORY_EVAL_FIELDS}
    product_decls: Dict[str, List[List[Dict[str, Any]]]] = {pid: [] for pid in products_dict.keys()}
    product_images_meta: Dict[str, List[Dict[str, Any]]] = {pid: [] for pid in products_dict.keys()}
    per_image_results: List[Dict[str, Any]] = []

    evaluated_products = set()
    for idx, img_path in enumerate(eval_images):
        fname = os.path.basename(img_path)
        t0 = time.perf_counter()
        spans = ocr_service.extract_text(
            img_path,
            image_id=fname,
            max_dim_limit=max_dim_limit,
            enable_rotation_fallback=enable_rotation_fallback,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(elapsed_ms)

        decls = declaration_extractor.extract_from_spans(spans)
        decl_map = {d["field_name"]: d for d in decls}

        pid = img_to_prod.get(fname, "")
        if pid in products_dict:
            evaluated_products.add(pid)
            product_decls[pid].append(decls)
            product_images_meta[pid].append({"image_id": fname, "surface_type": "UNKNOWN"})

        prod_gt = products_dict.get(pid, {}).get("fields", {})
        for f in STATUTORY_EVAL_FIELDS:
            expected_val = str(prod_gt.get(f, ""))
            applicable = bool(expected_val) and not expected_val.upper().startswith("N/A")
            if f in decl_map:
                if applicable:
                    field_stats_image[f]["tp"] += 1
                else:
                    field_stats_image[f]["fp"] += 1
            elif applicable:
                field_stats_image[f]["fn"] += 1

        per_image_results.append({
            "image": fname,
            "product_id": pid,
            "spans_count": len(spans),
            "scan_time_ms": round(elapsed_ms, 1),
            "rotation_angle": getattr(ocr_service, "last_best_angle", 0),
            "declarations_detected": list(decl_map.keys()),
        })
        print(
            f"  [{idx+1:02d}/{len(eval_images)}] {fname} rot={getattr(ocr_service, 'last_best_angle', 0):>3}° "
            f"({elapsed_ms:.0f} ms) spans={len(spans)} fields={list(decl_map.keys())}",
            flush=True,
        )

    # Product-level merged Precision and Recall using product denominator
    for pid in sorted(evaluated_products):
        merged = declaration_extractor.merge_multi_view_declarations(
            product_decls[pid], product_images_meta[pid]
        )
        merged_map = {d["field_name"]: d for d in merged}
        prod_gt = products_dict.get(pid, {}).get("fields", {})
        for f in STATUTORY_EVAL_FIELDS:
            expected_val = str(prod_gt.get(f, ""))
            applicable = bool(expected_val) and not expected_val.upper().startswith("N/A")
            detected = f in merged_map
            if detected and applicable:
                field_stats_product[f]["tp"] += 1
            elif detected and not applicable:
                field_stats_product[f]["fp"] += 1
            elif (not detected) and applicable:
                field_stats_product[f]["fn"] += 1

    # Verified-only scoring if user verified rows in CSV
    verified_field_stats = {f: {"tp": 0, "fp": 0, "fn": 0} for f in CORE_REPORT_FIELDS}
    verified_products = sorted({pid for (pid, _) in verified_rows.keys() if pid in evaluated_products})
    for pid in verified_products:
        merged = declaration_extractor.merge_multi_view_declarations(
            product_decls[pid], product_images_meta[pid]
        )
        merged_map = {d["field_name"]: d for d in merged}
        for f in CORE_REPORT_FIELDS:
            v_info = verified_rows.get((pid, f))
            if not v_info:
                continue
            applicable = v_info["is_applicable"]
            if f in merged_map:
                if applicable and _values_match(merged_map[f], v_info["target_value"], f):
                    verified_field_stats[f]["tp"] += 1
                else:
                    verified_field_stats[f]["fp"] += 1
            elif applicable:
                verified_field_stats[f]["fn"] += 1

    def _summarize(stats_dict: Dict[str, Dict[str, int]]) -> Dict[str, Any]:
        out = {}
        for f, s in stats_dict.items():
            tp, fp, fn = s["tp"], s["fp"], s["fn"]
            prec = round(tp / (tp + fp), 3) if (tp + fp) > 0 else 0.0
            rec = round(tp / (tp + fn), 3) if (tp + fn) > 0 else 0.0
            out[f] = {
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "precision": prec,
                "recall": rec,
                "expected_count": tp + fn,
            }
        return out

    arr = np.array(latencies_ms, dtype=float) if latencies_ms else np.array([0.0])
    return {
        "images_evaluated": len(eval_images),
        "products_evaluated": len(evaluated_products),
        "verified_products_count": len(verified_products),
        "latency_ms": {
            "total_ms": round(float(np.sum(arr)), 1),
            "mean_ms": round(float(np.mean(arr)), 1),
            "p50_ms": round(float(np.percentile(arr, 50)), 1),
            "p95_ms": round(float(np.percentile(arr, 95)), 1),
        },
        "field_summary_image": _summarize(field_stats_image),
        "field_summary_product": _summarize(field_stats_product),
        "verified_field_summary": _summarize(verified_field_stats),
        "per_image": per_image_results,
    }


def evaluate_dataset(max_images: int = 41, run_ablation: bool = False):
    print("=" * 78)
    print(" LEGAL METROLOGY OCR EXTRACTION BENCHMARK")
    print("=" * 78)

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    gt_path = os.path.join(base_dir, "tests", "data", "ground_truth_dataset_images.json")
    checklist_path = os.path.join(base_dir, "storage", "benchmarks", "ocr_ground_truth_checklist.csv")

    if not os.path.exists(gt_path):
        print(f"Error: Ground truth file not found at {gt_path}")
        return

    with open(gt_path, "r", encoding="utf-8") as f:
        gt_data = json.load(f)

    verified_rows, verified_row_count = _load_checklist(checklist_path)
    print(f"Verification status: {verified_row_count} confirmed rows in ocr_ground_truth_checklist.csv")
    if verified_row_count == 0:
        print("NOTICE: All rows are currently UNVERIFIED; baseline scores below are UNVERIFIED_DRAFT.")

    dataset_dir = os.path.join(os.path.dirname(base_dir), "dataset_images")
    if not os.path.exists(dataset_dir):
        dataset_dir = os.path.join(base_dir, "dataset_images")

    all_images = sorted(glob.glob(os.path.join(dataset_dir, "*.jpg")))
    if not all_images:
        print(f"No images found in {dataset_dir}")
        return

    eval_images = all_images[:max_images]
    products_dict = gt_data.get("products", {})
    img_to_prod = {
        im: pid
        for pid, pdata in products_dict.items()
        for im in pdata.get("images", [])
    }

    print(f"\nRunning default config (1280px max side + rotation fallback) on {len(eval_images)} images...")
    baseline = _run_pass(
        eval_images, products_dict, img_to_prod, verified_rows,
        max_dim_limit=1280, enable_rotation_fallback=True,
    )

    print("\n--- Unverified Draft Multi-View Product Precision & Recall (per field) ---")
    print(f"{'Field':<20} | {'TP':<3} | {'FP':<3} | {'FN':<3} | {'Denom':<5} | {'Precision':<9} | {'Recall'}")
    print("-" * 70)
    for f in CORE_REPORT_FIELDS:
        s = baseline["field_summary_product"][f]
        print(f"{f:<20} | {s['tp']:<3} | {s['fp']:<3} | {s['fn']:<3} | {s['expected_count']:<5} | {s['precision']:<9.3f} | {s['recall']:.3f}")

    print("\n--- Unverified Draft Per-Image Precision & Recall (per field) ---")
    print(f"{'Field':<20} | {'TP':<3} | {'FP':<3} | {'FN':<3} | {'Denom':<5} | {'Precision':<9} | {'Recall'}")
    print("-" * 70)
    for f in CORE_REPORT_FIELDS:
        s = baseline["field_summary_image"][f]
        print(f"{f:<20} | {s['tp']:<3} | {s['fp']:<3} | {s['fn']:<3} | {s['expected_count']:<5} | {s['precision']:<9.3f} | {s['recall']:.3f}")

    print(
        f"\nScan time (1280px + rotation): total={baseline['latency_ms']['total_ms']} ms, "
        f"mean={baseline['latency_ms']['mean_ms']} ms, "
        f"p50={baseline['latency_ms']['p50_ms']} ms, p95={baseline['latency_ms']['p95_ms']} ms"
    )

    ablation_summary = {}
    if run_ablation:
        configs = [
            ("1280px_rot_on", 1280, True),
            ("1280px_rot_off", 1280, False),
            ("fullres_rot_on", None, True),
            ("fullres_rot_off", None, False),
        ]
        print("\n" + "=" * 78)
        print(" OCR ABLATION: RESOLUTION (1280px vs FULL) x ROTATION FALLBACK (ON vs OFF)")
        print("=" * 78)
        for label, dim_lim, rot_flag in configs:
            if label == "1280px_rot_on":
                res = baseline
            else:
                res = _run_pass(
                    eval_images, products_dict, img_to_prod, verified_rows,
                    max_dim_limit=dim_lim, enable_rotation_fallback=rot_flag,
                )
            total_spans = sum(r["spans_count"] for r in res["per_image"])
            total_decls = sum(len(r["declarations_detected"]) for r in res["per_image"])
            mrp_rec = res["field_summary_product"]["mrp"]["recall"]
            qty_rec = res["field_summary_product"]["net_quantity"]["recall"]
            ablation_summary[label] = {
                "latency_ms": res["latency_ms"],
                "total_spans": total_spans,
                "total_field_hits_across_images": total_decls,
                "product_summary": {k: res["field_summary_product"][k] for k in CORE_REPORT_FIELDS},
                "image_summary": {k: res["field_summary_image"][k] for k in CORE_REPORT_FIELDS},
            }
            print(
                f"{label:<16} | mean={res['latency_ms']['mean_ms']:>7.1f} ms | "
                f"p50={res['latency_ms']['p50_ms']:>7.1f} ms | p95={res['latency_ms']['p95_ms']:>7.1f} ms | "
                f"spans={total_spans:<4} | field_hits={total_decls:<3} | "
                f"MRP_prod_rec={mrp_rec:.3f} | NetQty_prod_rec={qty_rec:.3f}"
            )

    out_data = {
        "verification_status": "VERIFIED" if verified_row_count > 0 else "UNVERIFIED_DRAFT",
        "verified_rows_count": verified_row_count,
        "verified_products_count": baseline["verified_products_count"],
        "ocr_engine": ocr_service.engine_name,
        "baseline_1280px_rot_on": baseline,
        "ablation": ablation_summary,
    }
    out_path = os.path.join(base_dir, "storage", "benchmarks", "ocr_eval.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_data, f, indent=2)
    print(f"\nSaved benchmark results to {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("max_images", nargs="?", type=int, default=41)
    parser.add_argument("--ablation", action="store_true")
    args = parser.parse_args()
    evaluate_dataset(args.max_images, run_ablation=args.ablation)
