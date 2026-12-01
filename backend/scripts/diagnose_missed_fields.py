"""
Product-level False-Negative (FN) Diagnosis Script for Legal Metrology OCR Evaluation.
Classifies every missed (product, field) pair as:
  - NOT_IN_ANY_PHOTO
  - OCR_MISSED
  - REGEX_MISSED
  - WRONG_VALUE
Saves raw OCR text snippets + image crops to storage/benchmarks/fn_crops/ and
writes storage/benchmarks/fn_diagnosis.json & fn_diagnosis.md.
Uses verified rows in ocr_ground_truth_checklist.csv when available; otherwise marks DRAFT.
"""
import os
import sys
import csv
import json
import re
import cv2
from typing import Dict, Any, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.services.ocr_service import ocr_service
from app.services.declaration_service import declaration_extractor

CORE_FIELDS = [
    "mrp",
    "net_quantity",
    "manufacturing_date",
    "expiry_date",
    "manufacturer",
    "consumer_care",
    "fssai_license",
]

ANCHOR_HINTS = {
    "mrp": re.compile(r"\bm\.?r\.?p\b|retail\s*price|inclusive\s*of\s*all\s*taxes|rs\.?|₹", re.I),
    "net_quantity": re.compile(r"\bnet\s*(?:qty|wt|weight|quantity)\b|\b[0-9]+\s*(?:g|kg|ml|l)\b", re.I),
    "manufacturing_date": re.compile(r"\b(?:mfd|mfg|pkd|packed|pkg|date\s*of\s*(?:mfg|pkg|packaging|manufacture))\b", re.I),
    "expiry_date": re.compile(r"\b(?:use\s*by|useby|best\s*before|exp(?:iry)?|date\s*of\s*expiry|bb)\b", re.I),
    "manufacturer": re.compile(r"\b(?:mfd|manufactured|packed|marketed)\b.*\bby\b|address|ltd|pvt", re.I),
    "consumer_care": re.compile(r"consumer\s*care|customer\s*care|toll|1800|@|feedback", re.I),
    "fssai_license": re.compile(r"fssai|lic\.?\s*no|\b1[0-9]{7,13}\b", re.I),
}

# Draft panel-type knowledge for raw-image absence until user marks 'visible' in CSV
DRAFT_NO_BACK_PANEL_PRODUCTS = {"sri_murugan_idli_batter", "mother_dairy_safal_corn"}


def _save_crop(image_path: str, bbox: List[float] | None, out_path: str) -> str:
    img = cv2.imread(image_path)
    if img is None:
        return ""
    H, W = img.shape[:2]
    if bbox and len(bbox) == 4:
        x1 = max(0, int(bbox[0] - 180))
        y1 = max(0, int(bbox[1] - 140))
        x2 = min(W, int(bbox[2] + 380))
        y2 = min(H, int(bbox[3] + 220))
        crop = img[y1:y2, x1:x2]
    else:
        # Lower/declaration half fallback crop resized cleanly for visual verification
        crop = cv2.resize(img, (min(900, W), int(H * min(900, W) / W)), interpolation=cv2.INTER_AREA)
    cv2.imwrite(out_path, crop)
    return out_path


def diagnose(run_live_ocr: bool = False):
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    gt_path = os.path.join(base_dir, "tests", "data", "ground_truth_dataset_images.json")
    csv_path = os.path.join(base_dir, "storage", "benchmarks", "ocr_ground_truth_checklist.csv")
    eval_path = os.path.join(base_dir, "storage", "benchmarks", "ocr_eval.json")
    crop_dir = os.path.join(base_dir, "storage", "benchmarks", "fn_crops")
    os.makedirs(crop_dir, exist_ok=True)
    dataset_dir = os.path.join(os.path.dirname(base_dir), "dataset_images")

    gt_data = json.load(open(gt_path, encoding="utf-8"))["products"]

    # Check if user verified checklist CSV
    verified_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if os.path.exists(csv_path):
        for row in csv.DictReader(open(csv_path, encoding="utf-8")):
            pid = (row.get("product_id") or "").strip()
            field = (row.get("statutory_field") or "").strip()
            v_status = (row.get("verification_status") or "").strip().upper()
            is_corr = (row.get("is_correct (Y/N)") or "").strip().upper()
            v_val = (row.get("verified_value") or "").strip()
            vis = (row.get("visible") or "").strip().upper()
            if v_status in ("VERIFIED", "CONFIRMED", "CORRECTED") or is_corr in ("Y", "YES", "N", "NO") or v_val:
                verified_map[(pid, field)] = {
                    "target_value": v_val or row.get("draft_ground_truth_value", ""),
                    "visible": vis in ("Y", "YES", "TRUE", "1"),
                    "visible_raw": vis,
                }

    is_draft = (len(verified_map) == 0)

    # Reuse saved full-res raw OCR dump to avoid re-running OCR
    cached_path = os.path.join(base_dir, "storage", "benchmarks", "raw_ocr_dump_41.json")
    raw_dump = json.load(open(cached_path, encoding="utf-8")) if os.path.exists(cached_path) else {}
    spans_by_img: Dict[str, List[Dict[str, Any]]] = {}
    decls_by_img: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for pid, pdata in gt_data.items():
        for im in pdata["images"]:
            if im in spans_by_img:
                continue
            p = os.path.join(dataset_dir, im)
            if not run_live_ocr and im in raw_dump:
                spans = raw_dump[im].get("spans", [])
            else:
                spans = ocr_service.extract_text(p, image_id=im)
            spans_by_img[im] = spans
            decls_by_img[im] = {d["field_name"]: d for d in declaration_extractor.extract_from_spans(spans)}

    diagnoses: List[Dict[str, Any]] = []
    counts = {"NOT_IN_ANY_PHOTO": 0, "OCR_MISSED": 0, "REGEX_MISSED": 0, "WRONG_VALUE": 0}

    for pid, pdata in gt_data.items():
        imgs = pdata["images"]
        per_img_decls = [list(decls_by_img[im].values()) for im in imgs]
        merged = declaration_extractor.merge_multi_view_declarations(
            per_img_decls, [{"image_id": im, "surface_type": "UNKNOWN"} for im in imgs]
        )
        merged_map = {d["field_name"]: d for d in merged}

        for f in CORE_FIELDS:
            if not is_draft:
                v_info = verified_map.get((pid, f))
                if not v_info or (v_info["visible_raw"] and not v_info["visible"]) or str(v_info["target_value"]).upper().startswith("N/A"):
                    continue
                target_val = v_info["target_value"]
            else:
                target_val = str(pdata["fields"].get(f, ""))
                if not target_val or target_val.upper().startswith("N/A"):
                    continue

            detected = merged_map.get(f)
            # When verified CSV rows exist, also check WRONG_VALUE via token/numeric match
            is_fn = detected is None
            if not is_fn and not is_draft:
                from scripts.evaluate_ocr_extraction import _values_match
                if not _values_match(detected, target_val, f):
                    counts["WRONG_VALUE"] += 1
                    best_img = str(detected.get("image_id") or max(imgs, key=lambda m: len(spans_by_img[m])))
                    crop_name = f"{pid}__{f}.jpg"
                    crop_rel = f"backend/storage/benchmarks/fn_crops/{crop_name}"
                    _save_crop(os.path.join(dataset_dir, best_img), detected.get("bbox"), os.path.join(crop_dir, crop_name))
                    diagnoses.append({
                        "product_id": pid,
                        "field": f,
                        "status": "VERIFIED",
                        "classification": "WRONG_VALUE",
                        "expected_draft_or_verified": target_val,
                        "image": best_img,
                        "raw_ocr_snippet": f"Extracted={detected.get('normalized_value')} | Raw={detected.get('detected_value')}",
                        "crop_path": crop_rel,
                    })
                    continue
            if not is_fn:
                continue

            # Classify FN
            hint_re = ANCHOR_HINTS[f]
            matching_spans = []
            for im in imgs:
                for s in spans_by_img[im]:
                    if hint_re.search(s["text"]):
                        matching_spans.append((im, s))

            # Pick most informative photo & bbox for crop
            best_img = max(imgs, key=lambda m: len(spans_by_img[m]))
            best_bbox = None
            raw_snippet = ""

            if not is_draft and not verified_map[(pid, f)]["visible"]:
                cls = "NOT_IN_ANY_PHOTO"
            elif is_draft and pid in DRAFT_NO_BACK_PANEL_PRODUCTS and not matching_spans:
                cls = "NOT_IN_ANY_PHOTO"
                raw_snippet = "Draft inspection: only front/shelf photo present for product (" + ", ".join(s["text"] for s in spans_by_img[best_img][:6]) + ")"
            elif matching_spans:
                best_img, best_span = matching_spans[0]
                best_bbox = best_span["bbox"]
                # Grab neighborhood raw OCR snippet (up to 6 spans from best_img)
                all_best = spans_by_img[best_img]
                b_idx = all_best.index(best_span)
                neigh = all_best[max(0, b_idx - 2): min(len(all_best), b_idx + 5)]
                raw_snippet = " | ".join(s["text"] for s in neigh)
                # Distinguish REGEX_MISSED vs OCR_MISSED:
                # If value pattern appears in matching spans -> REGEX_MISSED; else anchor label read but printed value missed -> OCR_MISSED
                joined = " ".join(s["text"] for _, s in matching_spans)
                if f == "fssai_license" and re.search(r"1[0-9]{7,12}", joined):
                    cls = "OCR_MISSED"  # truncated digits read by OCR
                elif f == "expiry_date" and re.search(r"(?:0[1-9]|[12][0-9]|3[01])[/-](?:0[1-9]|1[0-2]|aug|sep|oct|nov|dec|jan|feb|mar|apr|may|jun|jul)", joined, re.I):
                    cls = "REGEX_MISSED"
                elif f == "mrp" and re.search(r"\b[0-9]{2,4}(?:\.[0-9]{2})?\b", raw_snippet):
                    cls = "REGEX_MISSED"
                else:
                    cls = "OCR_MISSED"
            else:
                # No anchor even read -> OCR_MISSED (or printed elsewhere)
                cls = "OCR_MISSED"
                raw_snippet = " | ".join(s["text"] for s in spans_by_img[best_img][:8]) or "(0 spans)"

            counts[cls] += 1
            crop_name = f"{pid}__{f}.jpg"
            crop_rel = f"backend/storage/benchmarks/fn_crops/{crop_name}"
            _save_crop(os.path.join(dataset_dir, best_img), best_bbox, os.path.join(crop_dir, crop_name))

            diagnoses.append({
                "product_id": pid,
                "field": f,
                "status": "VERIFIED" if not is_draft else "DRAFT_UNVERIFIED",
                "classification": cls,
                "expected_draft_or_verified": target_val,
                "image": best_img,
                "raw_ocr_snippet": raw_snippet[:300],
                "crop_path": crop_rel,
            })

    out_json = os.path.join(base_dir, "storage", "benchmarks", "fn_diagnosis.json")
    json.dump({"draft_mode": is_draft, "counts": counts, "total_fn": len(diagnoses), "items": diagnoses}, open(out_json, "w", encoding="utf-8"), indent=2)

    out_md = os.path.join(base_dir, "storage", "benchmarks", "fn_diagnosis.md")
    with open(out_md, "w", encoding="utf-8") as mf:
        mf.write(f"# Product-Level False Negative Diagnosis ({'UNVERIFIED DRAFT' if is_draft else 'VERIFIED'})\n\n")
        mf.write(f"Summary counts: {counts} (Total FN: {len(diagnoses)})\n\n")
        mf.write("| Product | Field | Classification | Image | Raw OCR Snippet | Crop |\n")
        mf.write("| :--- | :--- | :--- | :--- | :--- | :--- |\n")
        for it in diagnoses:
            snip = it["raw_ocr_snippet"].replace("|", "/").replace("\n", " ")[:120]
            mf.write(f"| `{it['product_id']}` | `{it['field']}` | `{it['classification']}` | `{it['image']}` | `{snip}` | `{it['crop_path']}` |\n")

    print(f"FN Diagnosis ({'UNVERIFIED DRAFT' if is_draft else 'VERIFIED'}): total={len(diagnoses)}, counts={counts}")
    for it in diagnoses:
        print(f"  [{it['classification']:<16}] {it['product_id']} :: {it['field']} ({it['image']}) -> {it['raw_ocr_snippet'][:90]}")


if __name__ == "__main__":
    diagnose(run_live_ocr=False)
