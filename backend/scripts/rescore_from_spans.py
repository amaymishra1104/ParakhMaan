"""Offline declaration re-scoring from saved accurate-mode OCR spans.

Keeps the frozen STRICT / LENIENT matching rules in `evaluate_user_dataset.py`
untouched. All test-set numbers produced after `final-test-result` are
explicitly labeled `POST-HOC, IN-SAMPLE`.
"""

import argparse
import json
import os
import sys
from collections import defaultdict
from typing import Any, Dict, List

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SCRIPT_DIR)
REPO_ROOT = os.path.dirname(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)
sys.path.insert(0, SCRIPT_DIR)

from app.services.declaration_service import declaration_extractor
from app.services.inspection_pipeline import run_image_ocr_pipeline
import evaluate_user_dataset as ev


DEFAULT_USER_DIR = os.path.join(REPO_ROOT, "dataset_user")
DEFAULT_TEST_SPANS = os.path.join(BACKEND_DIR, "storage", "benchmarks", "user_test_accurate_spans.json")
DEFAULT_BASELINE_EVAL = os.path.join(BACKEND_DIR, "storage", "benchmarks", "user_eval_test_accurate.json")
DEFAULT_SEEN_SPANS = os.path.join(BACKEND_DIR, "storage", "benchmarks", "raw_ocr_dump_41.json")
DEFAULT_SEEN_BEFORE = os.path.join(BACKEND_DIR, "storage", "benchmarks", "user_seen_before_extractions.json")


def _declarations_to_pred_map(declarations: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    pred_map: Dict[str, Dict[str, Any]] = {}
    for d in declarations or []:
        fld = d.get("field_name")
        if fld not in ev.EVAL_FIELDS:
            continue
        if fld not in pred_map or float(d.get("confidence", 0.0)) > float(pred_map[fld].get("confidence", 0.0)):
            pred_map[fld] = d
    return pred_map


def dump_test_spans_once(user_dir: str, out_path: str, force: bool = False) -> None:
    if os.path.exists(out_path) and not force:
        raise FileExistsError(f"{out_path} already exists; refusing to re-run test OCR without --force")

    meta_by_file, gt_rows = ev.load_per_photo_gt(user_dir)
    rows_by_photo: Dict[str, Dict[str, Dict[str, str]]] = defaultdict(dict)
    split_by_photo: Dict[str, str] = {}
    for row in gt_rows:
        fn = ev._row_photo_key(row)
        fld = (row.get("field") or "").strip()
        if not fn or fld not in ev.EVAL_FIELDS:
            continue
        rows_by_photo[fn][fld] = row
        split_by_photo[fn] = (row.get("split") or meta_by_file.get(fn, {}).get("split") or "dev").strip().lower()

    test_photos = sorted(fn for fn, sp in split_by_photo.items() if sp == "test")
    records: Dict[str, Any] = {}
    for i, fn in enumerate(test_photos, 1):
        img_path = os.path.join(user_dir, fn)
        res = run_image_ocr_pipeline(
            file_path=img_path,
            image_id=fn,
            surface_type="UNKNOWN",
            ocr_mode="accurate",
            use_quality_gate=True,
        )
        records[fn] = {
            "retake_required": bool(res["retake_required"]),
            "retake_reasons": list(res["retake_reasons"]),
            "scan_time_ms": float(res["scan_time_ms"]),
            "rot_angle": int(res["rotation_angle"]),
            "inkjet_ran": bool(res["inkjet_ran"]),
            "ocr_spans": res["ocr_spans"],
            "baseline_declarations": res["declarations"],
        }
        print(f"[{i}/{len(test_photos)}] {fn}: spans={len(res['ocr_spans'])}, decls={len(res['declarations'])}, retake={res['retake_required']}", flush=True)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "split": "test",
                "ocr_mode": "accurate",
                "use_quality_gate": True,
                "photo_count": len(records),
                "photos": records,
            },
            f,
            indent=2,
            ensure_ascii=False,
        )
    print(f"Saved {len(records)} accurate test OCR span records to {out_path}")


def dump_seen_before(seen_spans_path: str, out_path: str) -> None:
    with open(seen_spans_path, "r", encoding="utf-8") as f:
        seen_data = json.load(f)

    out: Dict[str, Dict[str, Any]] = {}
    for fn in sorted(seen_data.keys()):
        spans = seen_data[fn].get("spans", [])
        decls = declaration_extractor.extract_from_spans(spans)
        pred_map = _declarations_to_pred_map(decls)
        out[fn] = {
            fld: {
                "normalized_value": pred_map[fld].get("normalized_value"),
                "detected_value": pred_map[fld].get("detected_value"),
                "extraction_method": pred_map[fld].get("extraction_method"),
            }
            for fld in ev.EVAL_FIELDS
            if fld in pred_map
        }

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"Saved baseline 41-seen extractions to {out_path}")


def score_saved_test_spans(
    spans_path: str,
    user_dir: str,
    baseline_path: str,
    use_baseline_declarations: bool = False,
    out_json: str = "",
) -> Dict[str, Any]:
    with open(spans_path, "r", encoding="utf-8") as f:
        saved = json.load(f)
    photos_map = saved["photos"]

    meta_by_file, gt_rows = ev.load_per_photo_gt(user_dir)
    sensitivity_exclusions = ev.load_sensitivity_exclusions()
    excl_keys = {
        ((item.get("filename") or "").strip(), (item.get("field") or "").strip())
        for item in sensitivity_exclusions
        if item.get("filename") and item.get("field")
    }

    rows_by_photo: Dict[str, Dict[str, Dict[str, str]]] = defaultdict(dict)
    for row in gt_rows:
        fn = ev._row_photo_key(row)
        fld = (row.get("field") or "").strip()
        if fn and fld in ev.EVAL_FIELDS:
            rows_by_photo[fn][fld] = row

    stats_strict = {f: {"tp": 0, "fp": 0, "fn": 0, "visible_readable": 0, "not_visible": 0, "unscoreable": 0, "photos_with_tp_or_fn": 0} for f in ev.EVAL_FIELDS}
    stats_sens = {f: {"tp": 0, "fp": 0, "fn": 0, "visible_readable": 0, "not_visible": 0, "unscoreable": 0, "photos_with_tp_or_fn": 0} for f in ev.EVAL_FIELDS}
    stats_lenient = {f: {"tp": 0, "fp": 0, "fn": 0, "visible_readable": 0, "not_visible": 0, "unscoreable": 0, "photos_with_tp_or_fn": 0} for f in ev.EVAL_FIELDS}

    failures: List[Dict[str, Any]] = []
    verified_photos = sorted(photos_map.keys())
    for fn in verified_photos:
        rec = photos_map[fn]
        if use_baseline_declarations:
            decls = rec.get("baseline_declarations", [])
        else:
            spans = rec.get("ocr_spans", [])
            decls = declaration_extractor.extract_from_spans(spans) if spans else []
        pred_map = _declarations_to_pred_map(decls)

        rows_sens = {fld: rv for fld, rv in rows_by_photo[fn].items() if (fn, fld) not in excl_keys}
        deltas_s, ph_fails_s, _, _ = ev.score_verified_photo(pred_map, rows_by_photo[fn], mode="strict")
        deltas_sv, _, _, _ = ev.score_verified_photo(pred_map, rows_sens, mode="strict")
        deltas_l, _, _, _ = ev.score_verified_photo(pred_map, rows_by_photo[fn], mode="lenient")

        for f in ev.EVAL_FIELDS:
            for k in ("tp", "fp", "fn", "visible_readable", "not_visible", "unscoreable"):
                stats_strict[f][k] += deltas_s[f][k]
                stats_sens[f][k] += deltas_sv[f][k]
                stats_lenient[f][k] += deltas_l[f][k]
            if deltas_s[f]["tp"] + deltas_s[f]["fn"] > 0:
                stats_strict[f]["photos_with_tp_or_fn"] += 1
            if deltas_sv[f]["tp"] + deltas_sv[f]["fn"] > 0:
                stats_sens[f]["photos_with_tp_or_fn"] += 1
            if deltas_l[f]["tp"] + deltas_l[f]["fn"] > 0:
                stats_lenient[f]["photos_with_tp_or_fn"] += 1

        for fail in ph_fails_s:
            failures.append({"filename": fn, **fail})

    strict_overall, strict_fields = ev._aggregate_mode_metrics(stats_strict, len(verified_photos), True)
    sens_overall, sens_fields = ev._aggregate_mode_metrics(stats_sens, len(verified_photos), True)
    lenient_overall, lenient_fields = ev._aggregate_mode_metrics(stats_lenient, len(verified_photos), True)

    with open(baseline_path, "r", encoding="utf-8") as f:
        baseline = json.load(f)

    label = "SAVED BASELINE CHECK" if use_baseline_declarations else "POST-HOC, IN-SAMPLE"
    print(f"\n=== {label} (60 Test Photos, Frozen STRICT Rules) ===")
    print(f"{'Field':<20} | {'Before Prec (TP/Den)':<20} | {'After Prec (TP/Den)':<20} | {'Before Rec':<12} | {'After Rec':<12} | {'dPrec':>7} | {'dRec':>7}")
    print("-" * 114)
    revert_triggers = []
    for f in ev.EVAL_FIELDS:
        b = baseline["per_field"][f]
        a = strict_fields[f]
        bp = b["precision"] if b["precision"] is not None else 0.0
        ap = a["precision"] if a["precision"] is not None else 0.0
        br = b["recall"] if b["recall"] is not None else 0.0
        ar = a["recall"] if a["recall"] is not None else 0.0
        dp = ap - bp
        dr = ar - br
        flag = "  <-- REVERT (>3pt drop!)" if dp < -0.030 else ""
        if dp < -0.030:
            revert_triggers.append((f, dp))
        b_str = f"{bp:.3f} ({b['tp']}/{b['precision_denom']})"
        a_str = f"{ap:.3f} ({a['tp']}/{a['precision_denom']})"
        print(f"{f:<20} | {b_str:<20} | {a_str:<20} | {br:.3f} ({b['tp']}/{b['recall_denom']}) | {ar:.3f} ({a['tp']}/{a['recall_denom']}) | {dp:+7.3f} | {dr:+7.3f}{flag}")

    bo = baseline["overall"]
    ao = strict_overall
    dp_o = ao["precision"] - bo["precision"]
    dr_o = ao["recall"] - bo["recall"]
    print("-" * 114)
    b_ostr = f"{bo['precision']:.3f} ({bo['tp']}/{bo['precision_denom']})"
    a_ostr = f"{ao['precision']:.3f} ({ao['tp']}/{ao['precision_denom']})"
    print(f"{'OVERALL':<20} | {b_ostr:<20} | {a_ostr:<20} | {bo['recall']:.3f} ({bo['tp']}/{bo['recall_denom']})| {ao['recall']:.3f} ({ao['tp']}/{ao['recall_denom']})| {dp_o:+7.3f} | {dr_o:+7.3f}")
    print(f"STRICT counts after: TP={ao['tp']}, FP={ao['fp']}, FN={ao['fn']}, unscoreable={ao['unscoreable']}")
    print(f"STRICT Sensitivity:  Prec={sens_overall['precision']:.3f} ({sens_overall['tp']}/{sens_overall['precision_denom']}), Rec={sens_overall['recall']:.3f} ({sens_overall['tp']}/{sens_overall['recall_denom']})")
    print(f"LENIENT (secondary): Prec={lenient_overall['precision']:.3f} ({lenient_overall['tp']}/{lenient_overall['precision_denom']}), Rec={lenient_overall['recall']:.3f} ({lenient_overall['tp']}/{lenient_overall['recall_denom']})")
    if revert_triggers:
        print(f"PRE-REGISTERED REVERT TRIGGERED FOR: {revert_triggers}")

    result = {
        "evaluation_type": label,
        "photos_evaluated": len(verified_photos),
        "strict_overall": strict_overall,
        "strict_per_field": strict_fields,
        "sensitivity_overall": sens_overall,
        "sensitivity_per_field": sens_fields,
        "lenient_overall": lenient_overall,
        "lenient_per_field": lenient_fields,
        "revert_triggers": revert_triggers,
        "failures": failures,
    }
    if out_json:
        os.makedirs(os.path.dirname(out_json), exist_ok=True)
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
    return result


def diff_seen_41(seen_spans_path: str, before_path: str) -> None:
    with open(seen_spans_path, "r", encoding="utf-8") as f:
        seen_data = json.load(f)
    with open(before_path, "r", encoding="utf-8") as f:
        before_data = json.load(f)

    diffs: List[Dict[str, str]] = []
    for fn in sorted(seen_data.keys()):
        spans = seen_data[fn].get("spans", [])
        decls = declaration_extractor.extract_from_spans(spans)
        after_map = _declarations_to_pred_map(decls)
        before_map = before_data.get(fn, {})
        for fld in ev.EVAL_FIELDS:
            b_val = (before_map.get(fld) or {}).get("normalized_value")
            a_val = (after_map.get(fld) or {}).get("normalized_value")
            if b_val != a_val:
                diffs.append({
                    "filename": fn,
                    "field": fld,
                    "before": str(b_val) if b_val is not None else "None",
                    "after": str(a_val) if a_val is not None else "None",
                })

    print(f"\n=== 41-SEEN REGRESSION DIFF ({len(diffs)} changed field values across {len({d['filename'] for d in diffs})} photos) ===")
    for d in diffs:
        print(f"- {d['filename']} | {d['field']}: `{d['before']}` -> `{d['after']}`")


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline re-scoring from saved OCR spans.")
    parser.add_argument("--dump-once", action="store_true", help="Run accurate OCR on 60 test photos once and save spans")
    parser.add_argument("--force", action="store_true", help="Allow overwriting saved test spans")
    parser.add_argument("--dump-seen-before", action="store_true", help="Save baseline extractions for 41 seen photos")
    parser.add_argument("--verify-baseline", action="store_true", help="Score saved baseline_declarations to confirm exact match")
    parser.add_argument("--seen-diff", action="store_true", help="Print before vs after extraction diff on 41 seen photos")
    parser.add_argument("--out-json", default="", help="Optional JSON output path")
    args = parser.parse_args()

    if args.dump_seen_before:
        dump_seen_before(DEFAULT_SEEN_SPANS, DEFAULT_SEEN_BEFORE)
    if args.dump_once:
        dump_test_spans_once(DEFAULT_USER_DIR, DEFAULT_TEST_SPANS, force=args.force)
    if args.verify_baseline:
        score_saved_test_spans(DEFAULT_TEST_SPANS, DEFAULT_USER_DIR, DEFAULT_BASELINE_EVAL, use_baseline_declarations=True)
    if not (args.dump_seen_before or args.dump_once or args.verify_baseline or args.seen_diff):
        score_saved_test_spans(DEFAULT_TEST_SPANS, DEFAULT_USER_DIR, DEFAULT_BASELINE_EVAL, out_json=args.out_json)
    elif args.seen_diff:
        diff_seen_41(DEFAULT_SEEN_SPANS, DEFAULT_SEEN_BEFORE)


if __name__ == "__main__":
    main()
