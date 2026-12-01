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
from app.services.image_quality import image_quality_analyzer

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
    """Loads ocr_ground_truth_checklist.csv and returns verified row metadata (including 'visible')."""
    verified_rows: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if not os.path.exists(checklist_path):
        return verified_rows, 0

    with open(checklist_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pid = (row.get("product_id") or "").strip()
            field = (row.get("statutory_field") or "").strip()
            v_status = (row.get("verification_status") or "").strip().upper()
            visible_raw = (row.get("visible") or "").strip().upper()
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
                is_applicable = not gt_target.upper().startswith("N/A")
                # Only count toward visible recall denominator if user marked visible in ('Y', 'YES', 'TRUE', '1')
                is_visible = visible_raw in ("Y", "YES", "TRUE", "1")
                verified_rows[(pid, field)] = {
                    "target_value": gt_target,
                    "is_applicable": is_applicable,
                    "is_visible": is_visible,
                    "visible_raw": visible_raw,
                    "verification_status": v_status or "VERIFIED",
                }
    return verified_rows, len(verified_rows)


def _norm_tokens(val: str) -> str:
    return re.sub(r"[^a-z0-9.]+", " ", (val or "").lower()).strip()


def _values_match(extracted_decl: Dict[str, Any], expected_val: str, field: str) -> bool:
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
    max_dim_limit: Optional[int] = 1800,
    enable_rotation_fallback: bool = True,
    enable_inkjet_roi: bool = True,
    mode: Optional[str] = None,
    use_quality_gate: bool = False,
) -> Dict[str, Any]:
    latencies_ms: List[float] = []
    field_stats_product = {f: {"tp": 0, "fp": 0, "fn": 0} for f in STATUTORY_EVAL_FIELDS}
    product_decls: Dict[str, List[List[Dict[str, Any]]]] = {pid: [] for pid in products_dict.keys()}
    product_images_meta: Dict[str, List[Dict[str, Any]]] = {pid: [] for pid in products_dict.keys()}
    product_merged_map: Dict[str, Dict[str, Dict[str, Any]]] = {}
    per_image_results: List[Dict[str, Any]] = []
    retake_flagged: List[Dict[str, Any]] = []
    inkjet_ran_count = 0

    evaluated_products = set()
    raw_spans_by_img: Dict[str, List[Dict[str, Any]]] = {}
    for idx, img_path in enumerate(eval_images):
        fname = os.path.basename(img_path)
        t0 = time.perf_counter()
        retake_skipped = False
        q_meta: Dict[str, Any] = {}
        if use_quality_gate:
            q_meta = image_quality_analyzer.analyze(img_path)
            if q_meta.get("retake_required"):
                retake_skipped = True
                spans = []
                retake_flagged.append({
                    "image": fname,
                    "product_id": img_to_prod.get(fname, ""),
                    "quality_score": q_meta.get("quality_score"),
                    "sharpness_score": q_meta.get("sharpness_score"),
                    "issues": q_meta.get("issues", []),
                })
            else:
                spans = ocr_service.extract_text(
                    img_path,
                    image_id=fname,
                    max_dim_limit=max_dim_limit,
                    enable_rotation_fallback=enable_rotation_fallback,
                    enable_inkjet_roi=enable_inkjet_roi,
                    mode=mode,
                )
        else:
            spans = ocr_service.extract_text(
                img_path,
                image_id=fname,
                max_dim_limit=max_dim_limit,
                enable_rotation_fallback=enable_rotation_fallback,
                enable_inkjet_roi=enable_inkjet_roi,
                mode=mode,
            )
        if not retake_skipped and getattr(ocr_service, "last_inkjet_ran", False):
            inkjet_ran_count += 1
        raw_spans_by_img[fname] = spans
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(elapsed_ms)

        decls = declaration_extractor.extract_from_spans(spans)
        decl_map = {d["field_name"]: d for d in decls}

        pid = img_to_prod.get(fname, "")
        if pid in products_dict:
            evaluated_products.add(pid)
            product_decls[pid].append(decls)
            product_images_meta[pid].append({
                "image_id": fname,
                "surface_type": "UNKNOWN",
                "retake_required": retake_skipped,
            })

        per_image_results.append({
            "image": fname,
            "product_id": pid,
            "retake_skipped": retake_skipped,
            "inkjet_ran": False if retake_skipped else bool(getattr(ocr_service, "last_inkjet_ran", False)),
            "spans_count": len(spans),
            "scan_time_ms": round(elapsed_ms, 1),
            "rotation_angle": 0 if retake_skipped else getattr(ocr_service, "last_best_angle", 0),
            "declarations_detected": list(decl_map.keys()),
        })
        tag = " [RETAKE_SKIPPED]" if retake_skipped else (" [inkjet]" if getattr(ocr_service, "last_inkjet_ran", False) else "")
        print(
            f"  [{idx+1:02d}/{len(eval_images)}] {fname} rot={0 if retake_skipped else getattr(ocr_service, 'last_best_angle', 0):>3}° "
            f"({elapsed_ms:.0f} ms) spans={len(spans)}{tag} fields={list(decl_map.keys())}",
            flush=True,
        )

    # Product-level merged Precision and Recall (draft denominator = applicable products in GT)
    for pid in sorted(evaluated_products):
        merged = declaration_extractor.merge_multi_view_declarations(
            product_decls[pid], product_images_meta[pid]
        )
        merged_map = {d["field_name"]: d for d in merged}
        product_merged_map[pid] = merged_map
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

    # Verified visible-only scoring when user populates checklist CSV
    verified_field_stats = {f: {"tp": 0, "fp": 0, "fn": 0} for f in CORE_REPORT_FIELDS}
    verified_products = sorted({pid for (pid, _) in verified_rows.keys() if pid in evaluated_products})
    for pid in verified_products:
        merged_map = product_merged_map.get(pid, {})
        for f in CORE_REPORT_FIELDS:
            v_info = verified_rows.get((pid, f))
            if not v_info:
                continue
            # Recall denominator restricted strictly to fields marked visible='Y' and applicable
            visible_applicable = v_info["is_applicable"] and v_info["is_visible"]
            if f in merged_map:
                if visible_applicable and _values_match(merged_map[f], v_info["target_value"], f):
                    verified_field_stats[f]["tp"] += 1
                elif v_info["is_visible"] or not v_info["is_applicable"]:
                    verified_field_stats[f]["fp"] += 1
            elif visible_applicable:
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
                "denominator": tp + fn,
            }
        return out

    arr = np.array(latencies_ms, dtype=float) if latencies_ms else np.array([0.0])
    return {
        "images_evaluated": len(eval_images),
        "products_evaluated": len(evaluated_products),
        "verified_products_count": len(verified_products),
        "use_quality_gate": use_quality_gate,
        "retake_flagged": retake_flagged,
        "inkjet_ran_images": inkjet_ran_count,
        "latency_ms": {
            "total_ms": round(float(np.sum(arr)), 1),
            "mean_ms": round(float(np.mean(arr)), 1),
            "p50_ms": round(float(np.percentile(arr, 50)), 1),
            "p95_ms": round(float(np.percentile(arr, 95)), 1),
        },
        "field_summary_product": _summarize(field_stats_product),
        "verified_visible_field_summary": _summarize(verified_field_stats),
        "product_extracted_fields": {
            pid: {fn: d.get("normalized_value") for fn, d in fmap.items()}
            for pid, fmap in product_merged_map.items()
        },
        "raw_spans_by_img": raw_spans_by_img,
        "per_image": per_image_results,
    }


def evaluate_dataset(
    max_images: int = 41,
    max_dim: Optional[int] = 1800,
    compare_inkjet: bool = False,
    mode: str = "accurate",
    use_quality_gate: bool = False,
    compare_modes: bool = False,
    compare_quality_gate: bool = False,
):
    print("=" * 78)
    print(" LEGAL METROLOGY OCR EXTRACTION BENCHMARK (PRODUCT-LEVEL)")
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
        print("NOTICE: 0 verified rows yet; product-level table below uses UNVERIFIED_DRAFT ground truth (denominator = applicable products out of 12).")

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

    eff_mode = None if max_dim != 1800 else mode
    dim_desc = "quick (1280px, no inkjet)" if eff_mode == "quick" else (
        "accurate (1800px, gated inkjet)" if eff_mode == "accurate" else ("fullres" if max_dim is None else f"{max_dim}px")
    )
    print(f"\nRunning primary config ({dim_desc}, quality_gate={use_quality_gate}) on {len(eval_images)} images...")
    main_res = _run_pass(
        eval_images, products_dict, img_to_prod, verified_rows,
        max_dim_limit=max_dim, enable_rotation_fallback=True, enable_inkjet_roi=True,
        mode=eff_mode, use_quality_gate=use_quality_gate,
    )

    if verified_row_count > 0:
        print("\n--- Verified Visible Product-Level Precision & Recall (denom = verified visible products) ---")
        table = main_res["verified_visible_field_summary"]
    else:
        print("\n--- UNVERIFIED DRAFT Product-Level Precision & Recall (denom = applicable draft products / 12) ---")
        table = main_res["field_summary_product"]

    print(f"{'Field':<20} | {'TP':<3} | {'FP':<3} | {'FN':<3} | {'Denom':<5} | {'Precision':<9} | {'Recall'}")
    print("-" * 70)
    for f in CORE_REPORT_FIELDS:
        s = table[f]
        print(f"{f:<20} | {s['tp']:<3} | {s['fp']:<3} | {s['fn']:<3} | {s['denominator']:<5} | {s['precision']:<9.3f} | {s['recall']:.3f}")

    total_tp_core = sum(table[f]["tp"] for f in CORE_REPORT_FIELDS)
    print(
        f"\nCore product-field hits: {total_tp_core}/{sum(table[f]['denominator'] for f in CORE_REPORT_FIELDS)} | "
        f"Scan time ({dim_desc}, rot+inkjet): total={main_res['latency_ms']['total_ms']} ms, "
        f"mean={main_res['latency_ms']['mean_ms']} ms, p50={main_res['latency_ms']['p50_ms']} ms, p95={main_res['latency_ms']['p95_ms']} ms"
    )

    inkjet_cmp = {}
    if compare_inkjet:
        print(f"\nRunning comparison without inkjet ROI ({dim_desc}, rot_fallback=ON, inkjet_roi=OFF) on {len(eval_images)} images...")
        no_inkjet = _run_pass(
            eval_images, products_dict, img_to_prod, verified_rows,
            max_dim_limit=max_dim, enable_rotation_fallback=True, enable_inkjet_roi=False,
            use_quality_gate=use_quality_gate,
        )
        t_no = no_inkjet["verified_visible_field_summary"] if verified_row_count > 0 else no_inkjet["field_summary_product"]
        no_hits = sum(t_no[f]["tp"] for f in CORE_REPORT_FIELDS)
        print("\n--- Inkjet ROI Preprocessing Delta (7 Core Fields, Product-Level across all 41 images) ---")
        for f in CORE_REPORT_FIELDS:
            b = t_no[f]["tp"]
            a = table[f]["tp"]
            diff = a - b
            print(f"  {f:<20}: without_inkjet={b}/{t_no[f]['denominator']} -> with_inkjet={a}/{table[f]['denominator']} (delta {diff:+d})")
        print(f"Total core hits: {no_hits} -> {total_tp_core} (delta {total_tp_core - no_hits:+d})")
        inkjet_cmp = {
            "without_inkjet_roi": no_inkjet,
            "delta_tp_core": total_tp_core - no_hits,
            "per_field_delta_tp": {f: table[f]["tp"] - t_no[f]["tp"] for f in CORE_REPORT_FIELDS},
        }

    modes_cmp = {}
    if compare_modes:
        other_mode = "quick" if (eff_mode or "accurate") == "accurate" else "accurate"
        print(f"\nRunning mode comparison ({other_mode}, quality_gate={use_quality_gate}) on {len(eval_images)} images...")
        other_res = _run_pass(
            eval_images, products_dict, img_to_prod, verified_rows,
            mode=other_mode, use_quality_gate=use_quality_gate,
        )
        other_res.pop("raw_spans_by_img", None)
        t_other = other_res["verified_visible_field_summary"] if verified_row_count > 0 else other_res["field_summary_product"]
        other_hits = sum(t_other[f]["tp"] for f in CORE_REPORT_FIELDS)
        modes_cmp = {
            "primary_mode": eff_mode or "accurate",
            "other_mode": other_mode,
            "other_run": other_res,
            "other_core_hits": other_hits,
        }
        print(
            f"Mode comparison: {(eff_mode or 'accurate')} hits={total_tp_core} (mean={main_res['latency_ms']['mean_ms']}ms, p95={main_res['latency_ms']['p95_ms']}ms) | "
            f"{other_mode} hits={other_hits} (mean={other_res['latency_ms']['mean_ms']}ms, p95={other_res['latency_ms']['p95_ms']}ms)"
        )

    qgate_cmp = {}
    if compare_quality_gate:
        alt_qg = not use_quality_gate
        print(f"\nRunning quality-gate comparison (use_quality_gate={alt_qg}) on {len(eval_images)} images...")
        qg_res = _run_pass(
            eval_images, products_dict, img_to_prod, verified_rows,
            max_dim_limit=max_dim, enable_rotation_fallback=True, enable_inkjet_roi=True,
            mode=eff_mode, use_quality_gate=alt_qg,
        )
        qg_res.pop("raw_spans_by_img", None)
        t_qg = qg_res["verified_visible_field_summary"] if verified_row_count > 0 else qg_res["field_summary_product"]
        qg_hits = sum(t_qg[f]["tp"] for f in CORE_REPORT_FIELDS)
        qgate_cmp = {
            "primary_use_quality_gate": use_quality_gate,
            "alt_use_quality_gate": alt_qg,
            "alt_run": qg_res,
            "alt_core_hits": qg_hits,
        }
        print(
            f"Quality-gate comparison: qg={use_quality_gate} hits={total_tp_core} | qg={alt_qg} hits={qg_hits} "
            f"(retake_flagged={qg_res['retake_flagged'] if alt_qg else main_res['retake_flagged']})"
        )

    raw_spans = main_res.pop("raw_spans_by_img", {})
    raw_spans_path = os.path.join(base_dir, "storage", "benchmarks", "raw_ocr_spans_latest.json")
    with open(raw_spans_path, "w", encoding="utf-8") as sf:
        json.dump(raw_spans, sf, indent=2)

    out_data = {
        "verification_status": "VERIFIED" if verified_row_count > 0 else "UNVERIFIED_DRAFT",
        "verified_rows_count": verified_row_count,
        "verified_products_count": main_res["verified_products_count"],
        "ocr_engine": ocr_service.engine_name,
        "mode": eff_mode or "custom",
        "use_quality_gate": use_quality_gate,
        "default_max_dim": max_dim,
        "evaluation_note": "Per-image all-40 denominator dropped as unfair to single-face photos; product-level recall uses applicable (or verified visible='Y') products.",
        "main_run": main_res,
        "inkjet_comparison": inkjet_cmp,
        "modes_comparison": modes_cmp,
        "quality_gate_comparison": qgate_cmp,
    }
    out_path = os.path.join(base_dir, "storage", "benchmarks", "ocr_eval.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_data, f, indent=2)
    print(f"\nSaved benchmark results to {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("max_images", nargs="?", type=int, default=41)
    parser.add_argument("--max-dim", type=int, default=1800, help="Max dimension (0 for full resolution)")
    parser.add_argument("--mode", choices=["quick", "accurate"], default="accurate")
    parser.add_argument("--use-quality-gate", action="store_true", help="Enable image_quality_analyzer retake gate matching app upload path")
    parser.add_argument("--compare-inkjet", action="store_true", help="Compare with vs without inkjet 2x adaptive ROI")
    parser.add_argument("--compare-modes", action="store_true", help="Compare quick vs accurate modes on the dataset")
    parser.add_argument("--compare-quality-gate", action="store_true", help="Compare recall without vs with quality retake gate")
    args = parser.parse_args()
    dim_val = None if args.max_dim <= 0 else args.max_dim
    evaluate_dataset(
        args.max_images,
        max_dim=dim_val,
        compare_inkjet=args.compare_inkjet,
        mode=args.mode,
        use_quality_gate=args.use_quality_gate,
        compare_modes=args.compare_modes,
        compare_quality_gate=args.compare_quality_gate,
    )
