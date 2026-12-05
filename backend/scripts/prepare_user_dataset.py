"""Per-photo dataset preparation, internal sequence split assignment, and offline labeling tool.

Rules enforced:
  - No product grouping in evaluation or in the review UI: labeling and evaluation
    are strictly per PHOTO.
  - EXIF capture runs (DateTimeOriginal fallback file number) + matching-brand
    neighboring runs are used internally ONLY to keep whole runs and brand-matched
    neighbors in the same split (never shown in review_tool.html).
  - Keeps TUNED/SEEN flags on IMG_5405-5445 and visual matches to dataset_images/.
  - Random draw (seed 7) over ALL UNSEEN photos (single-photo runs included):
    40 dev photos + 60 test photos, written to dataset_user/sample_manifest.csv.
  - Uses cached OCR (user_ocr_cache.json) when available so no redundant re-OCR runs.
  - Test photos start completely blank; dev photos pre-fill single-photo OCR guesses
    marked UNVERIFIED.
"""

import argparse
import base64
import csv
import glob
import json
import math
import os
import random
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image as PILImage

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SCRIPT_DIR)
REPO_ROOT = os.path.dirname(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:
    pass

from app.services.image_io import load_image_bgr
from app.services.inspection_pipeline import run_image_ocr_pipeline

REVIEW_FIELDS = [
    "mrp",
    "net_quantity",
    "manufacturing_date",
    "expiry_date",
    "manufacturer",
    "consumer_care",
    "fssai_license",
]

FIELD_LABELS = {
    "mrp": "MRP (Maximum Retail Price)",
    "net_quantity": "Net Quantity",
    "manufacturing_date": "Date of Manufacture / Pkg",
    "expiry_date": "Expiry / Best Before / Use By",
    "manufacturer": "Manufacturer / Packer / Marketer",
    "consumer_care": "Consumer Care (Phone / Email)",
    "fssai_license": "FSSAI License (14 digits)",
}

_GENERIC_TOKENS = {
    "cheese", "milk", "india", "foods", "food", "limited", "ltd", "private", "pvt",
    "weight", "net", "quantity", "qty", "mrp", "incl", "inclusive", "all", "taxes",
    "tax", "pkd", "mfd", "mfg", "exp", "expiry", "use", "date", "best", "before",
    "packaging", "batch", "lot", "fssai", "lic", "license", "ingredients", "nutrition",
    "nutritional", "information", "facts", "energy", "protein", "carbohydrate", "sugar",
    "sugars", "added", "saturated", "trans", "fat", "total", "sodium", "calcium",
    "contains", "store", "cool", "dry", "place", "refrigerated", "manufactured",
    "packed", "marketed", "customer", "consumer", "care", "contact", "email", "visit",
    "website", "complaint", "complaints", "feedback", "suggestions", "vegetarian",
    "serving", "servings", "serve", "pack", "per", "daily", "value", "illustrative",
    "purpose", "only", "product", "made", "from", "with", "and", "the", "for", "of",
    "gram", "grams", "kcal", "approx", "keep", "away", "see", "bottom", "back", "side",
    "mozzarella", "cheddar", "pizza", "processed", "butter", "paneer", "fries",
    "pocket", "corn", "ice", "cream", "biscuit", "fresh", "blend",
    "address", "marketedby", "manufacturedby", "saturatedfat", "transfat", "carbohydrates",
    "netweight", "netquantity", "mrprs", "alltaxes", "storeinacool", "countryoforigin",
    "allergen", "cholesterol", "nutritionalinformation", "fssat", "fssal", "maharashtra",
    "gujarat", "haryana", "karnataka", "delhi", "mumbai", "children", "caution", "recommended",
    "perserve", "distt", "plotno", "based", "values", "after", "below", "content", "avoid",
    "clean", "given", "usage", "expirydate", "customercare", "madeinindia", "keepoutofreachof",
    "donotfreeze", "forexternaluseonly", "price", "above", "tehsil", "packedby", "packagedby",
    "proprietaryfood", "proprietary", "added", "natural", "directions", "bestbefore",
    "useby", "dateofpackaging", "manufacturing", "manufacture", "container", "approximate",
    "chloride", "baddi", "173205", "400013", "400025", "400093", "110001",
}


def compute_dhash(bgr: np.ndarray, size: int = 16) -> np.ndarray:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (size + 1, size), interpolation=cv2.INTER_AREA)
    return (resized[:, 1:] > resized[:, :-1]).flatten()


def hamming_dist(h1: np.ndarray, h2: np.ndarray) -> float:
    return float(np.mean(h1 != h2))


def compute_hsv_hist(bgr: np.ndarray) -> np.ndarray:
    small = cv2.resize(bgr, (256, 256), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1, 2], None, [12, 6, 4], [0, 180, 0, 256, 0, 256])
    cv2.normalize(hist, hist)
    return hist.flatten()


def extract_file_number(filename: str) -> int:
    m = re.search(r"(\d+)", filename)
    return int(m.group(1)) if m else -1


def extract_exif_datetime(image_path: str) -> Optional[datetime]:
    """Read EXIF DateTimeOriginal (0x9003 in main IFD or Exif sub-IFD 0x8769) else DateTime."""
    try:
        with PILImage.open(image_path) as im:
            ex = im.getexif()
            sub = ex.get_ifd(0x8769) if hasattr(ex, "get_ifd") else {}
            raw = (sub.get(0x9003) if sub else None) or ex.get(0x9003) or ex.get(0x0132)
            if not raw:
                return None
            return datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S")
    except Exception:
        return None


def tokenize_distinctive(text: str) -> List[str]:
    raw_toks = re.findall(r"[a-z0-9]{3,}", (text or "").lower())
    out = []
    for t in raw_toks:
        if t in _GENERIC_TOKENS:
            continue
        if t.isdigit() and len(t) <= 6:
            continue
        out.append(t)
    return out


def extract_domains_and_phones(text: str) -> set:
    anchors = set()
    low = (text or "").lower()
    for m in re.findall(r"@[a-z0-9.-]+\.[a-z]{2,}|www\.[a-z0-9.-]+\.[a-z]{2,}", low):
        dom = m.lstrip("@").replace("www.", "")
        anchors.add(f"dom:{dom}")
    for m in re.findall(r"\b1800[\s-]?\d{3,4}[\s-]?\d{3,4}\b|\b\d{10}\b", low):
        digits = re.sub(r"\D", "", m)
        if len(digits) >= 9:
            anchors.add(f"tel:{digits[-9:]}")
    return anchors


def encode_thumbnail_data_url(image_path: str, max_side: int = 2000, quality: int = 85) -> str:
    bgr = load_image_bgr(image_path)
    if bgr is None:
        return ""
    h, w = bgr.shape[:2]
    scale = min(1.0, float(max_side) / float(max(h, w)))
    if scale < 1.0:
        bgr = cv2.resize(bgr, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


def export_fullres_test_jpgs(
    test_records: List[Dict[str, Any]],
    jpg_dir: str,
    quality: int = 90,
) -> Dict[str, str]:
    """Export full-resolution EXIF-oriented JPG copies of TEST photos into jpg_dir.

    Returns a mapping {original_filename: relative_href} e.g. './jpg_for_labeling/IMG_5451.jpg'.
    """
    os.makedirs(jpg_dir, exist_ok=True)
    rel_dir_name = os.path.basename(os.path.normpath(jpg_dir))
    expected_jpgs = set()
    rel_map: Dict[str, str] = {}

    for r in test_records:
        fn = r["filename"]
        stem = os.path.splitext(fn)[0]
        jpg_name = f"{stem}.jpg"
        out_path = os.path.join(jpg_dir, jpg_name)
        expected_jpgs.add(jpg_name)
        bgr = load_image_bgr(r["path"])
        if bgr is not None:
            cv2.imwrite(out_path, bgr, [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
        rel_map[fn] = f"./{rel_dir_name}/{jpg_name}"

    # Remove stale JPGs inside jpg_for_labeling/ that are not in the current TEST set
    for existing in os.listdir(jpg_dir):
        if existing.lower().endswith(".jpg") and existing not in expected_jpgs:
            try:
                os.remove(os.path.join(jpg_dir, existing))
            except OSError:
                pass
    return rel_map


def classify_seen_status(
    filename: str,
    fnum: int,
    best_dist: float,
    prev_seen_map: Optional[Dict[str, str]] = None,
    visual_threshold: float = 0.08,
) -> str:
    if prev_seen_map and prev_seen_map.get(filename) == "TUNED/SEEN":
        return "TUNED/SEEN"
    if best_dist <= visual_threshold or (5405 <= fnum <= 5445):
        return "TUNED/SEEN"
    return "UNSEEN"


def _compute_tfidf_vectors(records: List[Dict[str, Any]]) -> Tuple[Dict[str, float], List[Dict[str, float]], List[float]]:
    n = max(1, len(records))
    df: Counter = Counter()
    for rec in records:
        cleaned = [
            t for t in rec.get("distinctive_tokens", [])
            if t not in _GENERIC_TOKENS and not (t.isdigit() and len(t) <= 6)
        ]
        rec["distinctive_tokens"] = cleaned
        df.update(set(cleaned))
    idf = {tok: math.log((n + 1.0) / (cnt + 1.0)) + 1.0 for tok, cnt in df.items()}
    vecs, norms = [], []
    for rec in records:
        tf = Counter(rec["distinctive_tokens"])
        vec = {tok: float(cnt) * idf.get(tok, 1.0) for tok, cnt in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vecs.append(vec)
        norms.append(norm)
    return idf, vecs, norms


def _evaluate_adjacent_pair(
    a: Dict[str, Any],
    b: Dict[str, Any],
    vec_a: Dict[str, float],
    norm_a: float,
    vec_b: Dict[str, float],
    norm_b: float,
) -> bool:
    """Return True when consecutive chronological photos should start a new capture run."""
    dt_sec: Optional[float] = None
    if a.get("exif_dt") is not None and b.get("exif_dt") is not None:
        dt_sec = float((b["exif_dt"] - a["exif_dt"]).total_seconds())
    fnum_a = a.get("file_number", -1)
    fnum_b = b.get("file_number", -1)
    df_num = (fnum_b - fnum_a) if (fnum_a > 0 and fnum_b > 0) else 1
    eff_dt = dt_sec if dt_sec is not None else (5.0 if df_num <= 1 else 30.0 * df_num)

    shared = set(vec_a) & set(vec_b)
    tsim = sum(vec_a[t] * vec_b[t] for t in shared) / (norm_a * norm_b)
    vis = float(cv2.compareHist(a["hsv_hist"], b["hsv_hist"], cv2.HISTCMP_CORREL))
    dh = hamming_dist(a["dhash"], b["dhash"])
    id_hit = bool((a.get("fssai_set", set()) & b.get("fssai_set", set())) or (a.get("contact_anchors", set()) & b.get("contact_anchors", set())))
    high_sim = bool(id_hit or vis >= 0.78 or (tsim >= 0.12 and vis >= 0.55) or dh <= 0.16)
    sharp_drop = bool(vis < 0.35 and not id_hit and tsim < 0.08)

    if df_num > 1:
        return True
    if eff_dt >= 25.0:
        return not (id_hit and vis >= 0.70)
    if eff_dt >= 14.0:
        return not (id_hit or vis >= 0.75 or (tsim >= 0.15 and vis >= 0.55))
    if eff_dt >= 9.0:
        return not high_sim
    if eff_dt >= 5.0 and sharp_drop:
        return True
    if vis < 0.20 and not id_hit and tsim == 0.0 and dh > 0.45:
        return True
    return False


def segment_sequence_runs(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, float]]:
    """Segment chronological UNSEEN photos into internal EXIF capture runs."""
    if not records:
        return [], {}
    ordered = sorted(
        records,
        key=lambda r: (
            r.get("exif_dt") or datetime(1970, 1, 1),
            r.get("file_number") if r.get("file_number", -1) > 0 else 10**9,
            r.get("filename", ""),
        ),
    )
    idf, vecs, norms = _compute_tfidf_vectors(ordered)
    runs: List[List[Dict[str, Any]]] = [[ordered[0]]]
    for i in range(1, len(ordered)):
        if _evaluate_adjacent_pair(ordered[i - 1], ordered[i], vecs[i - 1], norms[i - 1], vecs[i], norms[i]):
            runs.append([ordered[i]])
        else:
            runs[-1].append(ordered[i])

    out_runs = []
    for idx, members in enumerate(runs):
        rid = f"RUN_{idx + 1:03d}"
        for m in members:
            m["run_id"] = rid
            m["run_idx"] = idx
        out_runs.append({"run_idx": idx, "run_id": rid, "members": members})
    return out_runs, idf


def _runs_match_brand(run_a: Dict[str, Any], run_b: Dict[str, Any], idf: Dict[str, float]) -> bool:
    """True if two runs share FSSAI, contact domain/helpline, or distinctive brand words."""
    fa = set().union(*(m.get("fssai_set", set()) for m in run_a["members"]))
    fb = set().union(*(m.get("fssai_set", set()) for m in run_b["members"]))
    if fa & fb:
        return True
    aa = set().union(*(m.get("contact_anchors", set()) for m in run_a["members"]))
    ab = set().union(*(m.get("contact_anchors", set()) for m in run_b["members"]))
    if aa & ab:
        return True
    ta = set().union(*(m.get("distinctive_tokens", []) for m in run_a["members"]))
    tb = set().union(*(m.get("distinctive_tokens", []) for m in run_b["members"]))
    rare = [t for t in (ta & tb) if idf.get(t, 0.0) >= 3.2 and len(t) >= 4 and t.isalpha()]
    return len(rare) >= 1


def assign_splits_by_runs_and_neighbors(
    runs: List[Dict[str, Any]],
    idf: Dict[str, float],
    target_test_ratio: float = 0.60,
    seed: int = 7,
) -> List[List[Dict[str, Any]]]:
    """
    Assign dev vs test split strictly at whole-run + brand-matched-neighbor component level.
    Returns list of components (each component is a list of runs sharing one split).
    """
    n = len(runs)
    if n == 0:
        return []
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    # Link neighboring runs (distance <= 2) when brand text / statutory ID matches
    for i in range(n):
        for j in range(i + 1, min(n, i + 3)):
            if _runs_match_brand(runs[i], runs[j], idf):
                union(i, j)

    comp_map: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for i in range(n):
        comp_map[find(i)].append(runs[i])

    components = [comp_map[k] for k in sorted(comp_map.keys())]
    rng = random.Random(seed)
    indices = list(range(len(components)))
    rng.shuffle(indices)

    total_photos = sum(len(m["members"]) for r in runs for m in [r])
    desired_test = max(60 if total_photos >= 100 else int(round(total_photos * target_test_ratio)), int(round(total_photos * target_test_ratio)))

    # Sort or assign shuffled components into test until target ratio reached, ensuring dev keeps >= 40 if possible
    test_count = 0
    for idx in indices:
        comp = components[idx]
        c_photos = sum(len(r["members"]) for r in comp)
        remaining_after = total_photos - (test_count + c_photos)
        assign_test = False
        if test_count < desired_test and (total_photos < 100 or remaining_after >= 40 or test_count < 60):
            assign_test = True
        split_val = "test" if assign_test else "dev"
        if assign_test:
            test_count += c_photos
        for r in comp:
            r["assigned_split"] = split_val
            for m in r["members"]:
                m["assigned_split"] = split_val
    return components


def sample_per_photo_splits(
    unseen_records: List[Dict[str, Any]],
    sample_dev: int = 40,
    sample_test: int = 60,
    seed: int = 7,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Randomly sample exact dev and test photos (including single-photo runs) from their split pools."""
    dev_pool = sorted([r for r in unseen_records if r.get("assigned_split") == "dev"], key=lambda r: r["filename"])
    test_pool = sorted([r for r in unseen_records if r.get("assigned_split") == "test"], key=lambda r: r["filename"])

    rng = random.Random(seed)
    picked_dev = rng.sample(dev_pool, min(sample_dev, len(dev_pool)))
    picked_test = rng.sample(test_pool, min(sample_test, len(test_pool)))

    dev_names = {r["filename"] for r in picked_dev}
    test_names = {r["filename"] for r in picked_test}
    for r in unseen_records:
        if r["filename"] in dev_names:
            r["split"] = "dev"
            r["sample_role"] = "dev_sample"
        elif r["filename"] in test_names:
            r["split"] = "test"
            r["sample_role"] = "test_sample"
        else:
            r["split"] = "pool"
            r["sample_role"] = f"unsampled_{r.get('assigned_split', 'pool')}"

    picked_dev.sort(key=lambda r: r["filename"])
    picked_test.sort(key=lambda r: r["filename"])
    return picked_dev, picked_test


def build_per_photo_html_review(
    output_html_path: str,
    photos_payload: List[Dict[str, Any]],
    summary_stats: Dict[str, Any],
    test_only: bool = False,
) -> None:
    """Generate 100% offline, single-photo-per-screen zoomable labeling tool (zero product/run UI).

    When test_only=True, strictly filters to split=='test' photos, blanks every OCR/field value,
    and omits DEV filter options and DEV metadata from the generated HTML source.
    """
    if test_only:
        sanitized_payload: List[Dict[str, Any]] = []
        for p in photos_payload:
            if p.get("split") != "test":
                continue
            fn = p["filename"]
            stem = os.path.splitext(fn)[0]
            sanitized_fields = []
            for f in p.get("fields", []):
                ver = (f.get("verification_status") or "").strip().upper() == "VERIFIED"
                sanitized_fields.append({
                    "filename": fn,
                    "split": "test",
                    "seen_status": p.get("seen_status", "UNSEEN"),
                    "field": f.get("field", ""),
                    "label": f.get("label", ""),
                    "true_value": f.get("true_value", "") if ver else "",
                    "visible_in_photos": f.get("visible_in_photos", "") if ver else "",
                    "readable": f.get("readable", "") if ver else "",
                    "visible_and_readable": f.get("visible_and_readable", "") if ver else "",
                    "verification_status": "VERIFIED" if ver else "UNVERIFIED",
                })
            sanitized_payload.append({
                "filename": fn,
                "file_number": p.get("file_number", extract_file_number(fn)),
                "split": "test",
                "seen_status": p.get("seen_status", "UNSEEN"),
                "exif_time": p.get("exif_time", ""),
                "verification_status": "VERIFIED" if p.get("verification_status") == "VERIFIED" else "UNVERIFIED",
                "open_original_href": p.get("open_original_href") or f"./jpg_for_labeling/{stem}.jpg",
                "thumb_data_url": p.get("thumb_data_url", ""),
                "fields": sanitized_fields,
            })
        payload_for_html = sanitized_payload
        stats_for_html = {
            k: v for k, v in summary_stats.items() if k not in {"sampled_dev", "tuned_seen_images"}
        }
        stats_for_html["sample_signature"] = (
            f"test_only_s{summary_stats.get('seed', 7)}_t{len(sanitized_payload)}_"
            f"{sanitized_payload[0]['filename'] if sanitized_payload else ''}"
        )
        filter_options_html = """      <option value="test_all" selected>All Photos (60)</option>
      <option value="test_a">Part A (First 30)</option>
      <option value="test_b">Part B (Last 30)</option>
      <option value="unverified">Unconfirmed only</option>"""
        storage_prefix = "parakhmaan_per_photo_test_only_v1_"
        page_title = "ParakhMaan Per-Photo Labeling Tool (Test Set Only - Offline)"
    else:
        payload_for_html = photos_payload
        stats_for_html = summary_stats
        filter_options_html = """      <option value="test_all" selected>TEST photos only (All 60)</option>
      <option value="test_a">TEST photos — Part A (First 30)</option>
      <option value="test_b">TEST photos — Part B (Last 30)</option>
      <option value="unverified">Unverified TEST photos</option>
      <option value="dev">DEV photos only</option>
      <option value="ALL">All Sampled Photos</option>"""
        storage_prefix = "parakhmaan_per_photo_review_v2_"
        page_title = "ParakhMaan Per-Photo Ground Truth Labeling Tool (Offline)"

    payload_json = json.dumps(payload_for_html, ensure_ascii=False)
    stats_json = json.dumps(stats_for_html, ensure_ascii=False)
    labels_json = json.dumps(FIELD_LABELS, ensure_ascii=False)

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{page_title}</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; background: #f3f4f6; color: #111827; height: 100vh; display: flex; flex-direction: column; }}
  header {{ background: #ffffff; border-bottom: 1px solid #e5e7eb; padding: 10px 18px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }}
  h1 {{ font-size: 15px; margin: 0; font-weight: 700; }}
  .sub {{ font-size: 11px; color: #4b5563; margin-top: 2px; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  button, select {{ font-size: 12px; padding: 6px 11px; border-radius: 6px; border: 1px solid #d1d5db; background: #fff; cursor: pointer; font-weight: 600; }}
  button.primary {{ background: #0075de; color: #fff; border-color: #0075de; }}
  button.primary:hover {{ background: #005bab; }}
  button.success {{ background: #166534; color: #fff; border-color: #166534; }}
  button.warn {{ background: #b45309; color: #fff; border-color: #b45309; }}
  button.secondary:hover {{ background: #f9fafb; }}
  .progress-bar {{ background: #eff6ff; border-bottom: 1px solid #bfdbfe; padding: 7px 18px; font-size: 12px; color: #1e3a8a; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }}
  .reminder-banner {{ background: #fef3c7; border-bottom: 1px solid #f59e0b; color: #92400e; padding: 7px 18px; font-size: 12px; font-weight: 700; display: none; align-items: center; justify-content: space-between; gap: 12px; }}
  .reminder-banner.show {{ display: flex; }}
  .help-panel {{ background: #f8fafc; border-bottom: 1px solid #e2e8f0; padding: 8px 18px; font-size: 12px; color: #1f2937; }}
  .help-panel ul {{ margin: 4px 0 0 18px; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 3px 18px; }}
  .help-panel.collapsed ul {{ display: none; }}
  .workspace {{ flex: 1; display: grid; grid-template-columns: 1.35fr 1fr; gap: 14px; padding: 14px 18px; overflow: hidden; min-height: 0; }}
  @media (max-width: 960px) {{ .workspace {{ grid-template-columns: 1fr; overflow-y: auto; }} }}
  .viewer-pane {{ background: #111827; border-radius: 10px; display: flex; flex-direction: column; overflow: hidden; position: relative; min-height: 420px; }}
  .viewer-toolbar {{ background: #1f2937; color: #f9fafb; padding: 8px 12px; display: flex; align-items: center; justify-content: space-between; font-size: 12px; gap: 8px; flex-wrap: wrap; }}
  .viewer-toolbar button {{ background: #374151; color: #f9fafb; border-color: #4b5563; font-size: 11px; padding: 4px 9px; }}
  .img-scroll {{ flex: 1; overflow: auto; display: flex; align-items: center; justify-content: center; padding: 12px; cursor: zoom-in; }}
  .img-scroll.zoomed {{ align-items: flex-start; justify-content: flex-start; cursor: zoom-out; }}
  #photoImg {{ max-width: 100%; max-height: 100%; object-fit: contain; transform-origin: top left; transition: transform 0.12s ease-out; user-select: none; }}
  .form-pane {{ background: #ffffff; border: 1px solid #e5e7eb; border-radius: 10px; display: flex; flex-direction: column; overflow: hidden; min-height: 0; }}
  .form-head {{ padding: 12px 14px; border-bottom: 1px solid #e5e7eb; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; background: #f9fafb; }}
  .badge {{ font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; }}
  .b-dev {{ background: #dbeafe; color: #1d4ed8; }}
  .b-test {{ background: #fef3c7; color: #92400e; }}
  .b-verified {{ background: #d1fae5; color: #065f46; }}
  .b-unverified {{ background: #fee2e2; color: #991b1b; }}
  .form-scroll {{ flex: 1; overflow-y: auto; padding: 12px 14px; display: flex; flex-direction: column; gap: 10px; }}
  .field-card {{ border: 1px solid #e5e7eb; border-radius: 8px; padding: 9px 11px; background: #ffffff; }}
  .field-card.checked {{ border-color: #93c5fd; background: #f8fbff; }}
  .field-top {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; }}
  .field-name {{ font-size: 12px; font-weight: 700; color: #1f2937; }}
  .chk-lbl {{ display: inline-flex; align-items: center; gap: 6px; font-size: 11px; font-weight: 600; color: #374151; cursor: pointer; }}
  input[type="text"] {{ width: 100%; padding: 7px 9px; font-size: 13px; border: 1px solid #d1d5db; border-radius: 6px; }}
  input[type="text"]:focus {{ outline: none; border-color: #0075de; box-shadow: 0 0 0 2px rgba(0,117,222,0.12); }}
  .form-foot {{ padding: 10px 14px; border-top: 1px solid #e5e7eb; background: #f9fafb; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }}
  .kbd {{ font-family: monospace; background: #e5e7eb; padding: 1px 5px; border-radius: 4px; font-size: 10px; color: #374151; }}
  .unconfirmed-bar {{ background: #ffffff; border-top: 1px solid #e5e7eb; padding: 8px 18px; font-size: 12px; display: flex; flex-direction: column; gap: 6px; max-height: 125px; overflow-y: auto; }}
  .unconfirmed-bar.all-done {{ background: #ecfdf5; border-top-color: #6ee7b7; color: #065f46; }}
  .unconfirmed-head {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; font-weight: 700; }}
  .unconfirmed-chips {{ display: flex; flex-wrap: wrap; gap: 5px; }}
  .unconfirmed-chip {{ font-size: 11px; padding: 2px 8px; border-radius: 999px; border: 1px solid #fca5a5; background: #fef2f2; color: #991b1b; cursor: pointer; font-weight: 600; }}
  .unconfirmed-chip:hover {{ background: #fee2e2; }}
  .export-banner {{ background: #ecfdf5; border-bottom: 1px solid #6ee7b7; color: #065f46; padding: 7px 18px; font-size: 12px; font-weight: 600; display: none; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }}
  .export-banner.warn {{ background: #fff7ed; border-bottom-color: #fdba74; color: #9a3412; }}
  .export-banner.show {{ display: flex; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>ParakhMaan Per-Photo Labeling Tool (100% Offline)</h1>
    <div class="sub">One photo per screen &bull; Tip: Export CSV every 20 confirmed photos.</div>
  </div>
  <div class="controls">
    <input type="text" id="labelerNameInput" placeholder="Labeler name" style="width:130px;padding:5px 8px;font-size:12px;" />
    <select id="filterSelect">
{filter_options_html}
    </select>
    <div style="display:inline-flex;gap:4px;align-items:center;">
      <input type="number" id="gotoInput" min="1" placeholder="#" style="width:62px;padding:5px 7px;font-size:12px;border:1px solid #d1d5db;border-radius:6px;" />
      <button type="button" class="secondary" id="gotoBtn">Go</button>
    </div>
    <select id="jumpSelect"></select>
    <button type="button" class="secondary" id="toggleHelpBtn">Hide Rules</button>
    <button type="button" class="secondary" id="resetDraftBtn" title="Clear browser autosave">Reset Draft</button>
    <button type="button" class="primary" id="exportCsvBtn">Export Per-Photo CSV</button>
  </div>
</header>

<div class="help-panel" id="helpPanel">
  <b>Labeling Rules (read before labeling):</b>
  <ul>
    <li>Label from the photo only; never from memory, other photos or any AI/OCR tool.</li>
    <li>Tick &quot;visible and readable in THIS photo&quot; only if the whole value can be read without guessing; then type it as printed.</li>
    <li>Unreadable, cut off, blurry or not in the photo: leave unticked and empty.</li>
    <li>Photos with none of the 7 fields: press &quot;No fields visible&quot;.</li>
  </ul>
</div>

<div class="reminder-banner" id="exportReminderBanner">
  <span id="exportReminderText">Export checkpoint reached — please export a CSV backup every 20 confirmed photos.</span>
  <button type="button" class="primary" onclick="document.getElementById('exportCsvBtn').click()">Export Now</button>
</div>

<div class="progress-bar" id="progressBar"></div>
<div class="export-banner" id="exportSummaryBanner"></div>

<div class="workspace">
  <div class="viewer-pane">
    <div class="viewer-toolbar">
      <div id="photoMetaLabel" style="font-weight:700;"></div>
      <div style="display:flex;gap:6px;align-items:center;">
        <a id="openOriginalLink" href="#" target="_blank" rel="noopener noreferrer" style="background:#2563eb;color:#fff;padding:4px 9px;border-radius:5px;text-decoration:none;font-size:11px;font-weight:600;">Open original</a>
        <button type="button" id="zoomOutBtn">-</button>
        <span id="zoomLabel">100%</span>
        <button type="button" id="zoomInBtn">+</button>
        <button type="button" id="zoomResetBtn">Fit (Z)</button>
      </div>
    </div>
    <div class="img-scroll" id="imgScroll">
      <img id="photoImg" src="" alt="Package photo" />
    </div>
  </div>

  <div class="form-pane">
    <div class="form-head">
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;" id="badgeGroup"></div>
      <div style="display:flex;gap:6px;">
        <button type="button" class="warn" id="noFieldsBtn" title="Shortcut: Alt+N">No fields visible</button>
      </div>
    </div>
    <div class="form-scroll" id="fieldsContainer"></div>
    <div class="form-foot">
      <div style="display:flex;gap:6px;">
        <button type="button" class="secondary" id="prevBtn" title="Shortcut: Alt+Left">&larr; Previous</button>
        <button type="button" class="secondary" id="nextBtn" title="Shortcut: Alt+Right">Next &rarr;</button>
      </div>
      <div style="font-size:11px;color:#6b7280;" id="autosaveStatus">Autosave ready</div>
      <button type="button" class="success" id="confirmNextBtn" title="Shortcut: Ctrl+Enter">Confirm &amp; Next &rarr;</button>
    </div>
  </div>
</div>

<section class="unconfirmed-bar" id="unconfirmedSummaryPanel" aria-label="Unconfirmed photos summary"></section>

<script>
const SUMMARY = {stats_json};
const FIELD_LABELS = {labels_json};
const INITIAL_PHOTOS = {payload_json};
const STORAGE_KEY = "{storage_prefix}" + (SUMMARY.sample_signature || "s7");
const LABELER_KEY = "parakhmaan_labeler_name_v1";

let PHOTOS = INITIAL_PHOTOS;
// Partition TEST photos by sorted file_number into Part A (first 30) and Part B (last 30)
const _testSorted = INITIAL_PHOTOS.filter(p => p.split === "test")
  .slice()
  .sort((a, b) => (a.file_number - b.file_number) || a.filename.localeCompare(b.filename));
const _halfIdx = Math.ceil(_testSorted.length / 2);
const _testPartA = new Set(_testSorted.slice(0, _halfIdx).map(p => p.filename));
const _testPartB = new Set(_testSorted.slice(_halfIdx).map(p => p.filename));

try {{
  const savedName = localStorage.getItem(LABELER_KEY);
  if (savedName) document.getElementById("labelerNameInput").value = savedName;
  const saved = localStorage.getItem(STORAGE_KEY);
  if (saved) {{
    const parsed = JSON.parse(saved);
    if (Array.isArray(parsed) && parsed.length === INITIAL_PHOTOS.length) {{
      const byName = Object.fromEntries(parsed.map(x => [x.filename, x]));
      PHOTOS = INITIAL_PHOTOS.map(orig => {{
        const s = byName[orig.filename];
        return s ? {{ ...orig, fields: s.fields, verification_status: s.verification_status }} : orig;
      }});
    }}
  }}
}} catch (e) {{}}

let currentFiltered = [];
let currentIdx = 0;
let zoomLevel = 1.0;

document.getElementById("labelerNameInput").addEventListener("input", (e) => {{
  try {{ localStorage.setItem(LABELER_KEY, e.target.value); }} catch (err) {{}}
}});

function saveDraft() {{
  try {{
    const slim = PHOTOS.map(p => ({{
      filename: p.filename,
      verification_status: p.verification_status,
      fields: p.fields,
    }}));
    localStorage.setItem(STORAGE_KEY, JSON.stringify(slim));
    const now = new Date().toLocaleTimeString();
    document.getElementById("autosaveStatus").textContent = "Autosaved " + now;
  }} catch (e) {{}}
}}

function applyZoom() {{
  const img = document.getElementById("photoImg");
  const scroller = document.getElementById("imgScroll");
  if (zoomLevel <= 1.01) {{
    zoomLevel = 1.0;
    img.style.width = "";
    img.style.maxWidth = "100%";
    img.style.maxHeight = "100%";
    scroller.classList.remove("zoomed");
  }} else {{
    img.style.maxWidth = "none";
    img.style.maxHeight = "none";
    img.style.width = Math.round(zoomLevel * 100) + "%";
    scroller.classList.add("zoomed");
  }}
  document.getElementById("zoomLabel").textContent = Math.round(zoomLevel * 100) + "%";
}}

function getFiltered() {{
  const f = document.getElementById("filterSelect").value;
  return PHOTOS.filter(p => {{
    if (f === "test_all" || f === "test") return p.split === "test";
    if (f === "test_a") return _testPartA.has(p.filename);
    if (f === "test_b") return _testPartB.has(p.filename);
    if (f === "unverified") return p.split === "test" && p.verification_status !== "VERIFIED";
    if (f === "dev") return p.split === "dev";
    return true;
  }});
}}

function renderProgress() {{
  const fMode = document.getElementById("filterSelect").value;
  const shownVer = currentFiltered.filter(p => p.verification_status === "VERIFIED").length;
  const totVer = PHOTOS.filter(p => p.verification_status === "VERIFIED").length;
  const visFields = currentFiltered.reduce((acc, p) => acc + (p.verification_status === "VERIFIED" ? p.fields.filter(f => f.visible_and_readable === "yes").length : 0), 0);

  document.getElementById("progressBar").innerHTML =
    `<span><b>Photo:</b> ${{currentFiltered.length ? currentIdx + 1 : 0}} / ${{currentFiltered.length}} shown &bull; ` +
    `<b>Verified in view:</b> ${{shownVer}} / ${{currentFiltered.length}} &bull; ` +
    `<b>Visible+Readable fields:</b> ${{visFields}} &bull; ` +
    `<span style="color:#92400e;font-weight:700;">Remember: export CSV every 20 confirmed photos</span></span>` +
    `<span><span class="kbd">Ctrl+Enter</span> Confirm &amp; Next &bull; <span class="kbd">Alt+N</span> No fields visible &bull; <span class="kbd">Alt+&larr;/&rarr;</span> Nav &bull; <span class="kbd">Z</span> Zoom</span>`;

  const remBanner = document.getElementById("exportReminderBanner");
  if (totVer > 0 && totVer % 20 === 0) {{
    document.getElementById("exportReminderText").textContent =
      `Checkpoint: You have confirmed ${{totVer}} photos! Please click Export Per-Photo CSV now to back up your labels.`;
    remBanner.classList.add("show");
  }} else {{
    remBanner.classList.remove("show");
  }}

  const jump = document.getElementById("jumpSelect");
  jump.innerHTML = currentFiltered.map((p, idx) => {{
    // Never reveal split info on TEST photos
    const splitTag = (fMode === "ALL" || fMode === "dev") && p.split === "dev" ? " [DEV]" : "";
    return `<option value="${{idx}}" ${{idx === currentIdx ? "selected" : ""}}>${{idx + 1}}. ${{p.filename}}${{splitTag}} ${{p.verification_status === "VERIFIED" ? "✓" : "•"}}</option>`;
  }}).join("");

  renderUnconfirmedSummary();
}}

function renderUnconfirmedSummary() {{
  const box = document.getElementById("unconfirmedSummaryPanel");
  if (!box) return;
  const fMode = document.getElementById("filterSelect").value;
  // Scope the summary to the active half/set when Part A or Part B is selected
  let scope = PHOTOS;
  let scopeName = "active set";
  if (fMode === "test_a") {{
    scope = PHOTOS.filter(p => _testPartA.has(p.filename));
    scopeName = "Part A";
  }} else if (fMode === "test_b") {{
    scope = PHOTOS.filter(p => _testPartB.has(p.filename));
    scopeName = "Part B";
  }} else if (fMode === "test_all" || fMode === "test" || fMode === "unverified") {{
    scope = PHOTOS.filter(p => p.split === "test");
    scopeName = "all 60 photos";
  }}
  const unconfirmed = [];
  scope.forEach((p, idx) => {{
    if (p.verification_status !== "VERIFIED") {{
      unconfirmed.push({{ idx: idx + 1, filename: p.filename }});
    }}
  }});
  if (unconfirmed.length === 0) {{
    box.className = "unconfirmed-bar all-done";
    box.innerHTML = `<div class="unconfirmed-head"><span>Summary (${{scopeName}}): All ${{scope.length}} photos confirmed &mdash; 0 remaining.</span></div>`;
  }} else {{
    box.className = "unconfirmed-bar";
    const chips = unconfirmed.map(item =>
      `<button type="button" class="unconfirmed-chip" onclick="jumpToFilename('${{item.filename.replace(/'/g, "\\\\'")}}')">#${{item.idx}} ${{item.filename}}</button>`
    ).join("");
    box.innerHTML =
      `<div class="unconfirmed-head"><span>Not yet confirmed in ${{scopeName}} (${{unconfirmed.length}} / ${{scope.length}} remaining &mdash; click any to jump):</span></div>` +
      `<div class="unconfirmed-chips">${{chips}}</div>`;
  }}
}}

window.jumpToFilename = (fname) => {{
  let targetIdx = currentFiltered.findIndex(p => p.filename === fname);
  if (targetIdx === -1) {{
    document.getElementById("filterSelect").value = "test_all";
    currentFiltered = getFiltered();
    targetIdx = currentFiltered.findIndex(p => p.filename === fname);
  }}
  if (targetIdx >= 0) {{
    currentIdx = targetIdx;
    renderCurrent();
  }}
}};

function renderCurrent() {{
  currentFiltered = getFiltered();
  if (currentIdx >= currentFiltered.length) currentIdx = Math.max(0, currentFiltered.length - 1);
  renderProgress();

  const photo = currentFiltered[currentIdx];
  const fieldsDiv = document.getElementById("fieldsContainer");
  if (!photo) {{
    document.getElementById("photoImg").src = "";
    document.getElementById("openOriginalLink").href = "#";
    document.getElementById("photoMetaLabel").textContent = "No photos match current filter";
    document.getElementById("badgeGroup").innerHTML = "";
    fieldsDiv.innerHTML = "<div style='padding:16px;color:#6b7280;'>All photos in this filter are verified or none matched.</div>";
    return;
  }}

  document.getElementById("photoImg").src = photo.thumb_data_url;
  document.getElementById("openOriginalLink").href = photo.open_original_href || ("./" + encodeURIComponent(photo.filename));
  document.getElementById("photoMetaLabel").textContent = `${{photo.filename}}${{photo.exif_time ? " • " + photo.exif_time : ""}}`;
  zoomLevel = 1.0;
  applyZoom();

  const isVer = photo.verification_status === "VERIFIED";
  // Hide split badge on TEST photos so the labeler sees only the photo
  const splitBadge = photo.split === "dev"
    ? `<span class="badge b-dev">DEV (prefilled draft)</span>`
    : "";
  document.getElementById("badgeGroup").innerHTML =
    `<b>${{photo.filename}}</b>` +
    splitBadge +
    `<span class="badge ${{isVer ? 'b-verified' : 'b-unverified'}}">${{photo.verification_status}}</span>`;

  fieldsDiv.innerHTML = photo.fields.map((f, fIdx) => {{
    const checked = f.visible_and_readable === "yes";
    const safeVal = String(f.true_value || "").replace(/"/g, "&quot;");
    const pholder = photo.split === "test"
      ? "Type exact value if fully readable..."
      : "Pre-filled guess (verify or clear if not readable)";
    return `
      <div class="field-card ${{checked ? 'checked' : ''}}" id="fcard_${{fIdx}}">
        <div class="field-top">
          <span class="field-name">${{FIELD_LABELS[f.field] || f.field}}</span>
          <label class="chk-lbl">
            <input type="checkbox" ${{checked ? "checked" : ""}}
              onchange="onCheckChange(${{fIdx}}, this.checked)" />
            Visible &amp; readable in THIS photo
          </label>
        </div>
        <input type="text" value="${{safeVal}}" placeholder="${{pholder}}"
          oninput="onValInput(${{fIdx}}, this.value)" />
      </div>`;
  }}).join("");
}}

window.onCheckChange = (fIdx, checked) => {{
  const photo = currentFiltered[currentIdx];
  if (!photo) return;
  const f = photo.fields[fIdx];
  f.visible_and_readable = checked ? "yes" : "no";
  f.visible_in_photos = f.visible_and_readable;
  f.readable = f.visible_and_readable;
  if (!checked && f.true_value) {{
    f.true_value = "";
  }}
  photo.verification_status = "VERIFIED";
  f.verification_status = "VERIFIED";
  saveDraft();
  renderCurrent();
}};

window.onValInput = (fIdx, val) => {{
  const photo = currentFiltered[currentIdx];
  if (!photo) return;
  const f = photo.fields[fIdx];
  f.true_value = val;
  if (val.trim().length > 0) {{
    f.visible_and_readable = "yes";
    f.visible_in_photos = "yes";
    f.readable = "yes";
  }} else {{
    f.visible_and_readable = "no";
    f.visible_in_photos = "no";
    f.readable = "no";
  }}
  photo.verification_status = "VERIFIED";
  f.verification_status = "VERIFIED";
  const card = document.getElementById("fcard_" + fIdx);
  if (card) {{
    const chk = card.querySelector("input[type='checkbox']");
    if (chk) chk.checked = f.visible_and_readable === "yes";
    card.classList.toggle("checked", f.visible_and_readable === "yes");
  }}
  saveDraft();
  renderProgress();
}};

function confirmCurrentAndAdvance(markAllNoFields = false) {{
  const photo = currentFiltered[currentIdx];
  if (!photo) return;
  for (const f of photo.fields) {{
    if (markAllNoFields) {{
      f.true_value = "";
      f.visible_and_readable = "no";
      f.visible_in_photos = "no";
      f.readable = "no";
    }} else {{
      const vr = (f.visible_and_readable === "yes" && String(f.true_value || "").trim() !== "") ? "yes" : "no";
      f.visible_and_readable = vr;
      f.visible_in_photos = vr;
      f.readable = vr;
    }}
    f.verification_status = "VERIFIED";
  }}
  photo.verification_status = "VERIFIED";
  saveDraft();
  if (currentIdx + 1 < currentFiltered.length) currentIdx++;
  renderCurrent();
}}

document.getElementById("filterSelect").addEventListener("change", () => {{ currentIdx = 0; renderCurrent(); }});
document.getElementById("jumpSelect").addEventListener("change", (e) => {{ currentIdx = parseInt(e.target.value, 10) || 0; renderCurrent(); }});
function goToPhotoNumber() {{
  const raw = parseInt(document.getElementById("gotoInput").value, 10);
  if (!isNaN(raw) && currentFiltered.length > 0) {{
    currentIdx = Math.max(0, Math.min(currentFiltered.length - 1, raw - 1));
    renderCurrent();
  }}
}}
document.getElementById("gotoBtn").addEventListener("click", goToPhotoNumber);
document.getElementById("gotoInput").addEventListener("keydown", (e) => {{
  if (e.key === "Enter") {{ e.preventDefault(); goToPhotoNumber(); }}
}});
document.getElementById("toggleHelpBtn").addEventListener("click", (e) => {{
  const hp = document.getElementById("helpPanel");
  hp.classList.toggle("collapsed");
  e.target.textContent = hp.classList.contains("collapsed") ? "Show Rules" : "Hide Rules";
}});
document.getElementById("prevBtn").addEventListener("click", () => {{ if (currentIdx > 0) {{ currentIdx--; renderCurrent(); }} }});
document.getElementById("nextBtn").addEventListener("click", () => {{ if (currentIdx + 1 < currentFiltered.length) {{ currentIdx++; renderCurrent(); }} }});
document.getElementById("confirmNextBtn").addEventListener("click", () => confirmCurrentAndAdvance(false));
document.getElementById("noFieldsBtn").addEventListener("click", () => confirmCurrentAndAdvance(true));

document.getElementById("zoomInBtn").addEventListener("click", () => {{ zoomLevel = Math.min(3.5, zoomLevel + 0.4); applyZoom(); }});
document.getElementById("zoomOutBtn").addEventListener("click", () => {{ zoomLevel = Math.max(1.0, zoomLevel - 0.4); applyZoom(); }});
document.getElementById("zoomResetBtn").addEventListener("click", () => {{ zoomLevel = 1.0; applyZoom(); }});
document.getElementById("imgScroll").addEventListener("click", () => {{ zoomLevel = (zoomLevel > 1.1) ? 1.0 : 2.2; applyZoom(); }});

document.getElementById("resetDraftBtn").addEventListener("click", () => {{
  if (confirm("Clear saved browser edits and reload initial CSV state?")) {{
    localStorage.removeItem(STORAGE_KEY);
    location.reload();
  }}
}});

function csvEsc(v) {{
  const s = (v === null || v === undefined) ? "" : String(v);
  return /[",\\r\\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}}

document.getElementById("exportCsvBtn").addEventListener("click", () => {{
  const labeler = (document.getElementById("labelerNameInput").value || "").trim();
  const headers = [
    "filename", "split", "seen_status", "field", "true_value",
    "visible_in_photos", "readable", "visible_and_readable",
    "verification_status", "photo_confirmed_status", "labeler_name",
  ];
  const lines = [headers.join(",")];
  let confirmedPhotos = 0;
  const unconfirmedNames = [];
  for (const p of PHOTOS) {{
    const isConfirmed = p.verification_status === "VERIFIED";
    const confirmedLabel = isConfirmed ? "confirmed" : "unconfirmed";
    if (isConfirmed) confirmedPhotos++;
    else unconfirmedNames.push(p.filename);
    for (const f of p.fields) {{
      const row = {{
        filename: p.filename,
        split: p.split,
        seen_status: p.seen_status,
        field: f.field,
        true_value: f.true_value || "",
        visible_in_photos: f.visible_in_photos || "",
        readable: f.readable || "",
        visible_and_readable: f.visible_and_readable || "",
        verification_status: isConfirmed ? "VERIFIED" : (f.verification_status || "UNVERIFIED"),
        photo_confirmed_status: confirmedLabel,
        labeler_name: labeler,
      }};
      lines.push(headers.map(h => csvEsc(row[h])).join(","));
    }}
  }}
  const blob = new Blob([lines.join("\\r\\n") + "\\r\\n"], {{ type: "text/csv;charset=utf-8" }});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = labeler ? ("ocr_ground_truth_" + labeler.replace(/[^a-zA-Z0-9_-]/g, "_") + ".csv") : "ocr_ground_truth_corrected.csv";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);

  const banner = document.getElementById("exportSummaryBanner");
  if (banner) {{
    const preview = unconfirmedNames.slice(0, 12).join(", ") + (unconfirmedNames.length > 12 ? ` ... (+${{unconfirmedNames.length - 12}} more)` : "");
    banner.className = unconfirmedNames.length > 0 ? "export-banner warn show" : "export-banner show";
    banner.innerHTML = unconfirmedNames.length > 0
      ? `<span>Exported ${{a.download}}: <b>${{confirmedPhotos}}</b> confirmed, <b>${{unconfirmedNames.length}}</b> unconfirmed (${{preview}}). See bottom list before finishing!</span>`
      : `<span>Exported ${{a.download}}: All <b>${{confirmedPhotos}}</b> photos confirmed (0 unconfirmed)!</span>`;
  }}
  renderUnconfirmedSummary();
}});

document.addEventListener("keydown", (e) => {{
  const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName || "");
  if (e.ctrlKey && e.key === "Enter") {{
    e.preventDefault();
    confirmCurrentAndAdvance(false);
  }} else if (e.altKey && (e.key === "n" || e.key === "N")) {{
    e.preventDefault();
    confirmCurrentAndAdvance(true);
  }} else if ((e.altKey && e.key === "ArrowRight") || (!inInput && e.key === "ArrowRight")) {{
    e.preventDefault();
    if (currentIdx + 1 < currentFiltered.length) {{ currentIdx++; renderCurrent(); }}
  }} else if ((e.altKey && e.key === "ArrowLeft") || (!inInput && e.key === "ArrowLeft")) {{
    e.preventDefault();
    if (currentIdx > 0) {{ currentIdx--; renderCurrent(); }}
  }} else if (!inInput && (e.key === "z" || e.key === "Z")) {{
    e.preventDefault();
    zoomLevel = (zoomLevel > 1.1) ? 1.0 : 2.2;
    applyZoom();
  }}
}});

renderCurrent();
</script>
</body>
</html>
"""
    with open(output_html_path, "w", encoding="utf-8") as fh:
        fh.write(doc)


def _load_ocr_cache(cache_path: str) -> Dict[str, Dict[str, Any]]:
    if not os.path.exists(cache_path):
        return {}
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_ocr_cache(cache_path: str, cache: Dict[str, Dict[str, Any]]) -> None:
    tmp = cache_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cache, fh)
    os.replace(tmp, cache_path)


def _load_previous_gt(out_dir: str) -> Dict[Tuple[str, str], Dict[str, str]]:
    prev_gt: Dict[Tuple[str, str], Dict[str, str]] = {}
    for name in ("ocr_ground_truth_corrected.csv", "ocr_ground_truth_review.csv"):
        p = os.path.join(out_dir, name)
        if not os.path.exists(p):
            continue
        with open(p, "r", newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                fn = (row.get("filename") or "").strip()
                fld = (row.get("field") or "").strip()
                if fn and fld and (fn, fld) not in prev_gt:
                    prev_gt[(fn, fld)] = row
        if prev_gt:
            break
    return prev_gt


def _rec_from_cache(p: str, fname: str, fnum: int, entry: Dict[str, Any]) -> Dict[str, Any]:
    raw_exif = entry.get("exif_dt")
    exif_dt = datetime.fromisoformat(raw_exif) if raw_exif else extract_exif_datetime(p)
    cleaned_toks = [
        t for t in entry.get("distinctive_tokens", [])
        if t not in _GENERIC_TOKENS and not (t.isdigit() and len(t) <= 6)
    ]
    return {
        "path": p,
        "filename": fname,
        "file_number": fnum,
        "exif_dt": exif_dt,
        "seen_status": entry["seen_status"],
        "matched_seen_file": entry.get("matched_seen_file", ""),
        "seen_hamming_dist": float(entry.get("seen_hamming_dist", 1.0)),
        "dhash": np.array(entry["dhash"], dtype=bool),
        "hsv_hist": np.array(entry["hsv_hist"], dtype=np.float32),
        "distinctive_tokens": cleaned_toks,
        "contact_anchors": set(entry.get("contact_anchors", [])),
        "fssai_set": set(entry.get("fssai_set", [])),
        "sparsely_read": bool(entry.get("sparsely_read", False)),
        "quality_meta": dict(entry.get("quality_meta", {})),
        "retake_required": bool(entry.get("retake_required", False)),
        "declarations": list(entry.get("declarations", [])),
        "ocr_mode": entry.get("ocr_mode", "quick"),
    }


def _to_cache_entry(st: os.stat_result, rec: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "size": int(st.st_size),
        "mtime_ns": int(st.st_mtime_ns),
        "exif_dt": rec["exif_dt"].isoformat() if rec.get("exif_dt") else None,
        "seen_status": rec["seen_status"],
        "matched_seen_file": rec["matched_seen_file"],
        "seen_hamming_dist": rec["seen_hamming_dist"],
        "dhash": rec["dhash"].astype(int).tolist(),
        "hsv_hist": [round(float(x), 6) for x in rec["hsv_hist"].tolist()],
        "distinctive_tokens": rec["distinctive_tokens"],
        "contact_anchors": sorted(rec["contact_anchors"]),
        "fssai_set": sorted(rec["fssai_set"]),
        "sparsely_read": rec["sparsely_read"],
        "quality_meta": rec["quality_meta"],
        "retake_required": rec["retake_required"],
        "declarations": rec["declarations"],
        "ocr_mode": rec.get("ocr_mode", "quick"),
    }


def discover_user_image_paths(user_dir: str) -> List[str]:
    """Return sorted source image paths under user_dir, excluding helper export subfolders."""
    excluded_dirs = {".review_thumbs", "jpg_for_labeling"}
    paths: List[str] = []
    for p in glob.glob(os.path.join(user_dir, "**", "*.*"), recursive=True):
        if not os.path.isfile(p):
            continue
        rel_parts = set(os.path.relpath(p, user_dir).split(os.sep)[:-1])
        if rel_parts & excluded_dirs:
            continue
        if os.path.splitext(p)[1].lower() in (".heic", ".heif", ".jpg", ".jpeg", ".png"):
            paths.append(p)
    paths.sort(key=lambda p: (extract_file_number(os.path.basename(p)), os.path.basename(p)))
    return paths


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-dir", default=os.path.join(REPO_ROOT, "dataset_user"))
    parser.add_argument("--seen-dir", default=os.path.join(REPO_ROOT, "dataset_images"))
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--ocr-mode", choices=["quick", "accurate"], default="quick")
    parser.add_argument("--sample-dev", type=int, default=40)
    parser.add_argument("--sample-test", type=int, default=60)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--fold-test-into-dev", action="store_true", help="Only after final test: fold test photos into dev")
    args = parser.parse_args()

    user_dir = os.path.abspath(args.user_dir)
    seen_dir = os.path.abspath(args.seen_dir)
    out_dir = os.path.abspath(args.out_dir or user_dir)
    bench_dir = os.path.join(BACKEND_DIR, "storage", "benchmarks")
    cache_path = os.path.join(bench_dir, "user_ocr_cache.json")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(bench_dir, exist_ok=True)

    ocr_cache = _load_ocr_cache(cache_path)
    prev_gt = _load_previous_gt(out_dir)

    seen_hashes: List[Tuple[str, np.ndarray]] = []
    for p in sorted(glob.glob(os.path.join(seen_dir, "*.*"))):
        if os.path.splitext(p)[1].lower() in (".jpg", ".jpeg", ".png", ".heic", ".heif"):
            im = load_image_bgr(p)
            if im is not None:
                seen_hashes.append((os.path.basename(p), compute_dhash(im)))

    user_paths = discover_user_image_paths(user_dir)
    if not user_paths:
        print(f"No images found in {user_dir}")
        return

    seen_records: List[Dict[str, Any]] = []
    unseen_records: List[Dict[str, Any]] = []
    cache_hits = 0
    newly_ocrd = 0

    for p in user_paths:
        fname = os.path.basename(p)
        fnum = extract_file_number(fname)
        st = os.stat(p)

        # Keep IMG_5405-5445 as TUNED/SEEN without re-OCR
        if 5405 <= fnum <= 5445:
            exif_dt = extract_exif_datetime(p)
            seen_records.append({
                "path": p,
                "filename": fname,
                "file_number": fnum,
                "exif_dt": exif_dt,
                "seen_status": "TUNED/SEEN",
                "matched_seen_file": fname,
                "seen_hamming_dist": 0.0,
                "run_id": "TUNED_SEEN",
                "split": "dev",
                "sample_role": "tuned_seen",
                "declarations": [],
            })
            continue

        c_entry = ocr_cache.get(fname)
        if (
            c_entry
            and c_entry.get("size") == int(st.st_size)
            and c_entry.get("mtime_ns") == int(st.st_mtime_ns)
            and "dhash" in c_entry
            and "hsv_hist" in c_entry
        ):
            rec = _rec_from_cache(p, fname, fnum, c_entry)
            if rec.get("exif_dt") and not c_entry.get("exif_dt"):
                c_entry["exif_dt"] = rec["exif_dt"].isoformat()
            rec["seen_status"] = classify_seen_status(fname, fnum, rec["seen_hamming_dist"])
            if rec["seen_status"] == "TUNED/SEEN":
                rec["run_id"] = "TUNED_SEEN"
                rec["split"] = "dev"
                rec["sample_role"] = "tuned_seen"
                seen_records.append(rec)
            else:
                unseen_records.append(rec)
            cache_hits += 1
            continue

        bgr = load_image_bgr(p)
        if bgr is None:
            continue
        exif_dt = extract_exif_datetime(p)
        dh = compute_dhash(bgr)
        best_seen_file = ""
        best_dist = 1.0
        for s_name, s_hash in seen_hashes:
            d = hamming_dist(dh, s_hash)
            if d < best_dist:
                best_dist = d
                best_seen_file = s_name

        seen_status = classify_seen_status(fname, fnum, best_dist)
        t_img = time.perf_counter()
        pipe = run_image_ocr_pipeline(p, image_id=fname, surface_type="UNKNOWN", ocr_mode=args.ocr_mode, use_quality_gate=True)
        dt_img = time.perf_counter() - t_img
        spans = pipe["ocr_spans"]
        decls = pipe["declarations"]
        raw_text = " ".join(s.get("text", "") for s in spans)
        fssai_set = {
            re.sub(r"\D", "", d.get("normalized_value", ""))
            for d in decls if d.get("field_name") == "fssai_license" and re.sub(r"\D", "", d.get("normalized_value", ""))
        }
        rec = {
            "path": p,
            "filename": fname,
            "file_number": fnum,
            "exif_dt": exif_dt,
            "seen_status": seen_status,
            "matched_seen_file": best_seen_file if best_dist <= 0.08 else "",
            "seen_hamming_dist": round(best_dist, 4),
            "dhash": dh,
            "hsv_hist": compute_hsv_hist(bgr),
            "distinctive_tokens": tokenize_distinctive(raw_text),
            "contact_anchors": extract_domains_and_phones(raw_text),
            "fssai_set": fssai_set,
            "sparsely_read": len(spans) <= 5,
            "quality_meta": pipe["quality_meta"],
            "retake_required": pipe["retake_required"],
            "declarations": decls,
            "ocr_mode": args.ocr_mode,
        }
        ocr_cache[fname] = _to_cache_entry(st, rec)
        newly_ocrd += 1
        print(f"[OCR new {newly_ocrd}] {fname}: {dt_img:.1f}s spans={len(spans)} ({seen_status})", flush=True)
        if newly_ocrd % 10 == 0:
            _save_ocr_cache(cache_path, ocr_cache)
        if seen_status == "TUNED/SEEN":
            rec["run_id"] = "TUNED_SEEN"
            rec["split"] = "dev"
            rec["sample_role"] = "tuned_seen"
            seen_records.append(rec)
        else:
            unseen_records.append(rec)

    _save_ocr_cache(cache_path, ocr_cache)

    # 1. Internal run segmentation + neighbor-brand split assignment (whole run -> one split)
    runs, idf = segment_sequence_runs(unseen_records)
    if args.fold_test_into_dev:
        for r in runs:
            r["assigned_split"] = "dev"
            for m in r["members"]:
                m["assigned_split"] = "dev"
                m["split"] = "dev"
                m["sample_role"] = "folded_dev"
        sampled_dev = list(unseen_records)
        sampled_test = []
    else:
        assign_splits_by_runs_and_neighbors(runs, idf, target_test_ratio=0.60, seed=args.seed)
        sampled_dev, sampled_test = sample_per_photo_splits(
            unseen_records, sample_dev=args.sample_dev, sample_test=args.sample_test, seed=args.seed
        )

    sampled_photos = sampled_dev + sampled_test
    sampled_photos.sort(key=lambda r: (0 if r["split"] == "dev" else 1, r["filename"]))

    # Verify zero same-run leakage across splits
    run_splits = defaultdict(set)
    for r in unseen_records:
        if r["split"] in ("dev", "test"):
            run_splits[r["run_id"]].add(r["split"])
    for rid, sset in run_splits.items():
        assert len(sset) == 1, f"Split leak in {rid}: {sset}"

    # 2. Write sample_manifest.csv (per-photo with run_id & EXIF time), image_to_product.csv, & per-photo GT CSV
    manifest_headers = ["filename", "file_number", "split", "seen_status", "run_id", "exif_time"]
    manifest_rows = [
        {
            "filename": r["filename"],
            "file_number": r["file_number"],
            "split": r["split"],
            "seen_status": r["seen_status"],
            "run_id": r.get("run_id", ""),
            "exif_time": r["exif_dt"].isoformat() if r.get("exif_dt") else "",
        }
        for r in sampled_photos
    ]

    map_headers = ["filename", "file_number", "split", "seen_status", "matched_seen_file", "seen_hamming_dist", "run_id", "exif_time", "mapping_status"]
    map_rows = [
        {
            "filename": r["filename"],
            "file_number": r["file_number"],
            "split": r["split"],
            "seen_status": r["seen_status"],
            "matched_seen_file": r.get("matched_seen_file", ""),
            "seen_hamming_dist": r.get("seen_hamming_dist", 0.0),
            "run_id": r.get("run_id", ""),
            "exif_time": r["exif_dt"].isoformat() if r.get("exif_dt") else "",
            "mapping_status": "PER_PHOTO",
        }
        for r in (seen_records + sorted(unseen_records, key=lambda x: x["file_number"]))
    ]

    gt_headers = [
        "filename", "split", "seen_status", "field", "true_value",
        "visible_in_photos", "readable", "visible_and_readable", "verification_status",
    ]
    gt_rows: List[Dict[str, Any]] = []
    ui_photos_payload: List[Dict[str, Any]] = []

    for r in sampled_photos:
        fn = r["filename"]
        sp = r["split"]
        # Pick highest-confidence declaration per field for THIS single photo only
        best_decl: Dict[str, Dict[str, Any]] = {}
        for d in r.get("declarations", []):
            fld = d.get("field_name")
            if fld not in REVIEW_FIELDS:
                continue
            if fld not in best_decl or float(d.get("confidence", 0.0)) > float(best_decl[fld].get("confidence", 0.0)):
                best_decl[fld] = d

        fields_list: List[Dict[str, Any]] = []
        photo_ver_status = "VERIFIED"
        for fld in REVIEW_FIELDS:
            old = prev_gt.get((fn, fld))
            if old and (old.get("verification_status") or "").strip().upper() == "VERIFIED":
                vr = (old.get("visible_and_readable") or (
                    "yes" if (old.get("visible_in_photos") == "yes" and old.get("readable") == "yes") else "no"
                ))
                row = {
                    "filename": fn,
                    "split": sp,
                    "seen_status": r["seen_status"],
                    "field": fld,
                    "true_value": old.get("true_value", ""),
                    "visible_in_photos": vr,
                    "readable": vr,
                    "visible_and_readable": vr,
                    "verification_status": "VERIFIED",
                }
            elif sp == "test":
                photo_ver_status = "UNVERIFIED"
                row = {
                    "filename": fn,
                    "split": sp,
                    "seen_status": r["seen_status"],
                    "field": fld,
                    "true_value": "",
                    "visible_in_photos": "",
                    "readable": "",
                    "visible_and_readable": "",
                    "verification_status": "UNVERIFIED",
                }
            else:
                photo_ver_status = "UNVERIFIED"
                d = best_decl.get(fld)
                guess = str(d.get("normalized_value") or d.get("detected_value") or "") if d else ""
                vr = "yes" if guess else ""
                row = {
                    "filename": fn,
                    "split": sp,
                    "seen_status": r["seen_status"],
                    "field": fld,
                    "true_value": guess,
                    "visible_in_photos": vr,
                    "readable": vr,
                    "visible_and_readable": vr,
                    "verification_status": "UNVERIFIED",
                }
            gt_rows.append(row)
            fields_list.append(row)

        ex_dt = r.get("exif_dt")
        ui_photos_payload.append({
            "filename": fn,
            "file_number": r["file_number"],
            "split": sp,
            "seen_status": r["seen_status"],
            "exif_time": ex_dt.strftime("%Y-%m-%d %H:%M:%S") if ex_dt else "",
            "verification_status": photo_ver_status,
            "thumb_data_url": encode_thumbnail_data_url(r["path"], max_side=2000, quality=85),
            "fields": fields_list,
        })

    test_jpg_dir = os.path.join(out_dir, "jpg_for_labeling")
    test_jpg_rel_map = export_fullres_test_jpgs(sampled_test, test_jpg_dir, quality=90)

    for item in ui_photos_payload:
        fn = item["filename"]
        item["open_original_href"] = test_jpg_rel_map.get(fn, f"./{fn}")

    for target_dir, prefix in [(out_dir, ""), (bench_dir, "user_")]:
        with open(os.path.join(target_dir, f"{prefix}sample_manifest.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=manifest_headers)
            w.writeheader()
            w.writerows(manifest_rows)
        with open(os.path.join(target_dir, f"{prefix}image_to_product.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=map_headers)
            w.writeheader()
            w.writerows(map_rows)
        with open(os.path.join(target_dir, f"{prefix}ocr_ground_truth_review.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=gt_headers)
            w.writeheader()
            w.writerows(gt_rows)

    html_path = os.path.join(out_dir, "review_tool.html")
    test_only_html_path = os.path.join(out_dir, "review_tool_test_only.html")
    sig = f"s{args.seed}_d{len(sampled_dev)}_t{len(sampled_test)}_{sampled_photos[0]['filename'] if sampled_photos else ''}"
    summary_stats = {
        "total_images": len(seen_records) + len(unseen_records),
        "tuned_seen_images": len(seen_records),
        "unseen_images": len(unseen_records),
        "sampled_dev": len(sampled_dev),
        "sampled_test": len(sampled_test),
        "seed": args.seed,
        "sample_signature": sig,
    }
    build_per_photo_html_review(html_path, ui_photos_payload, summary_stats, test_only=False)
    build_per_photo_html_review(test_only_html_path, ui_photos_payload, summary_stats, test_only=True)

    # Verify zero OCR values and zero DEV photos leak into review_tool_test_only.html
    test_html_bytes = os.path.getsize(test_only_html_path)
    with open(test_only_html_path, "r", encoding="utf-8") as fh:
        test_html_text = fh.read()
    m_payload = re.search(r"const INITIAL_PHOTOS = (\[.*?\]);", test_html_text, re.DOTALL)
    parsed_test_payload = json.loads(m_payload.group(1)) if m_payload else []
    leaked_nonempty = [
        (p.get("filename"), f.get("field"), f.get("true_value"))
        for p in parsed_test_payload
        for f in p.get("fields", [])
        if str(f.get("true_value") or "").strip() and f.get("verification_status") != "VERIFIED"
    ]
    leaked_dev = [p.get("filename") for p in parsed_test_payload if p.get("split") != "test"]
    leaked_dev_text = [r["filename"] for r in sampled_dev if r["filename"] in test_html_text]
    if leaked_nonempty or leaked_dev or leaked_dev_text:
        raise RuntimeError(
            f"TEST-only HTML leak detected! non_empty={leaked_nonempty}, dev={leaked_dev}, dev_text={leaked_dev_text}"
        )

    split_meta = {
        "summary": summary_stats,
        "sample_manifest": manifest_rows,
    }
    with open(os.path.join(bench_dir, "user_dataset_split.json"), "w", encoding="utf-8") as mf:
        json.dump(split_meta, mf, indent=2)

    dev_runs = sorted({r["run_id"] for r in unseen_records if r.get("assigned_split") == "dev"})
    test_runs = sorted({r["run_id"] for r in unseen_records if r.get("assigned_split") == "test"})
    print("\n=== Per-Photo Dataset & Random Sample Ready ===")
    print(f"Total images: {summary_stats['total_images']} (TUNED/SEEN={len(seen_records)}, UNSEEN={len(unseen_records)})")
    print(f"Cache: hits={cache_hits}, new_ocr={newly_ocrd}")
    print(f"Internal EXIF runs: total={len(runs)} (dev_pool_runs={len(dev_runs)}, test_pool_runs={len(test_runs)})")
    print(f"Random Sample (seed={args.seed}): DEV={len(sampled_dev)} photos, TEST={len(sampled_test)} photos")
    print(f"Full-res TEST JPGs exported: {len(test_jpg_rel_map)} files in {test_jpg_dir}")
    print(f"Sample Manifest CSV: {os.path.join(out_dir, 'sample_manifest.csv')}")
    print(f"Per-Photo Review CSV: {os.path.join(out_dir, 'ocr_ground_truth_review.csv')}")
    print(f"Per-Photo Labeling HTML: {html_path}")
    print(
        f"Test-Only Teammate HTML: {test_only_html_path} "
        f"({test_html_bytes / (1024 * 1024):.2f} MB, {test_html_bytes} bytes; "
        f"photos={len(parsed_test_payload)}, leaked_ocr=0, leaked_dev=0)"
    )


if __name__ == "__main__":
    main()
