"""Phase 2: Import flat user photos, detect TUNED/SEEN overlap, cluster into products,
split dev vs test by product, pre-fill UNVERIFIED CSVs, and build a local-only HTML review tool.

Usage:
    python scripts/prepare_user_dataset.py [--user-dir ../dataset_user] [--seen-dir ../dataset_images]

Security & Benchmark Hygiene:
    - All processing runs 100% locally (nothing uploaded).
    - Any photo matching dataset_images/ (or file number <= 5445) is marked TUNED/SEEN and pinned to `dev`.
    - Purely UNSEEN products (>= IMG_5446) form the `test` pool (and `dev_unseen` if >= 5 unseen products exist).
    - Pre-filled values are marked UNVERIFIED until edited/confirmed in review_tool.html.
    - Never prints raw OCR text or predicted field values for the `test` split to stdout.
"""

import argparse
import base64
import csv
import glob
import hashlib
import html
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

from app.services.declaration_service import declaration_extractor
from app.services.image_io import decode_heif_to_pil, is_heif_data, load_image_bgr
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


def tokenize_distinctive(text: str) -> List[str]:
    raw_toks = re.findall(r"[a-z0-9]{3,}", (text or "").lower())
    out = []
    for t in raw_toks:
        if t in _GENERIC_TOKENS:
            continue
        if t.isdigit() and len(t) < 5:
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


def encode_thumbnail_data_url(image_path: str, max_side: int = 380, quality: int = 78) -> str:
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


def cluster_products(records: List[Dict[str, Any]]) -> Dict[int, List[int]]:
    n = len(records)
    if n == 0:
        return {}

    # Compute document frequency of distinctive OCR tokens across all user images
    df: Counter = Counter()
    for rec in records:
        df.update(set(rec["distinctive_tokens"]))

    idf: Dict[str, float] = {
        tok: math.log((n + 1.0) / (cnt + 1.0)) + 1.0
        for tok, cnt in df.items()
    }

    tfidf_vecs: List[Dict[str, float]] = []
    tfidf_norms: List[float] = []
    for rec in records:
        tf = Counter(rec["distinctive_tokens"])
        vec = {tok: float(cnt) * idf.get(tok, 1.0) for tok, cnt in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        tfidf_vecs.append(vec)
        tfidf_norms.append(norm)

    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            # Never merge a TUNED/SEEN cluster into an UNSEEN photo cluster
            # unless we track seen_status carefully downstream; here disallow
            # merging TUNED/SEEN with UNSEEN (>= 5446) unless strong statutory ID matches.
            parent[max(ra, rb)] = min(ra, rb)

    for i in range(n):
        for j in range(i + 1, n):
            ri, rj = records[i], records[j]
            strong_id_match = False

            # 1. Exact FSSAI / Pin+Manufacturer / Domain / Helpline overlap
            if ri["fssai_set"] and rj["fssai_set"] and (ri["fssai_set"] & rj["fssai_set"]):
                strong_id_match = True
            if ri["contact_anchors"] and rj["contact_anchors"] and (ri["contact_anchors"] & rj["contact_anchors"]):
                strong_id_match = True

            # Prevent accidental cross-leakage across the 5445/5446 boundary without strong statutory ID
            if (ri["seen_status"] != rj["seen_status"]) and not strong_id_match:
                continue

            if strong_id_match:
                union(i, j)
                continue

            # 2. OCR TF-IDF cosine similarity over distinctive tokens
            shared_toks = set(tfidf_vecs[i]) & set(tfidf_vecs[j])
            dot = sum(tfidf_vecs[i][t] * tfidf_vecs[j][t] for t in shared_toks)
            text_sim = dot / (tfidf_norms[i] * tfidf_norms[j])

            # 3. Visual similarity (HSV palette correlation + dHash)
            vis_corr = float(cv2.compareHist(ri["hsv_hist"], rj["hsv_hist"], cv2.HISTCMP_CORREL))
            d_dist = hamming_dist(ri["dhash"], rj["dhash"])
            num_gap = abs(ri["file_number"] - rj["file_number"]) if (ri["file_number"] > 0 and rj["file_number"] > 0) else 999

            link = False
            if len(shared_toks) >= 3 and text_sim >= 0.35 and (vis_corr >= 0.35 or num_gap <= 5):
                link = True
            elif len(shared_toks) >= 2 and text_sim >= 0.30 and vis_corr >= 0.55:
                link = True
            elif len(shared_toks) >= 1 and text_sim >= 0.25 and vis_corr >= 0.72 and num_gap <= 3:
                link = True
            elif d_dist <= 0.14:
                link = True
            elif num_gap <= 2 and vis_corr >= 0.85 and (ri["sparsely_read"] or rj["sparsely_read"]):
                link = True

            if link:
                union(i, j)

    groups: Dict[int, List[int]] = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(i)
    return groups


def build_html_review(
    output_html_path: str,
    products_payload: List[Dict[str, Any]],
    summary_stats: Dict[str, Any],
) -> None:
    payload_json = json.dumps(products_payload, ensure_ascii=False)
    stats_json = json.dumps(summary_stats, ensure_ascii=False)

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>ParakhMaan Local Dataset Review Tool (Offline / No Upload)</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; background: #f5f6f8; color: #1f2937; }}
  header {{ position: sticky; top: 0; z-index: 20; background: #ffffff; border-bottom: 1px solid #e5e7eb; padding: 14px 24px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }}
  h1 {{ font-size: 16px; margin: 0; font-weight: 700; color: #111827; }}
  .sub {{ font-size: 12px; color: #4b5563; margin-top: 2px; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  button, select {{ font-size: 12px; padding: 7px 12px; border-radius: 6px; border: 1px solid #d1d5db; background: #fff; cursor: pointer; font-weight: 600; }}
  button.primary {{ background: #0075de; color: #fff; border-color: #0075de; }}
  button.primary:hover {{ background: #005bab; }}
  button.secondary:hover {{ background: #f3f4f6; }}
  main {{ max-width: 1280px; margin: 20px auto; padding: 0 20px 60px; display: flex; flex-direction: column; gap: 18px; }}
  .stats {{ background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 10px; padding: 12px 16px; font-size: 12px; color: #1e3a8a; display: flex; flex-wrap: wrap; gap: 18px; }}
  .card {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; overflow: hidden; box-shadow: 0 1px 2px rgba(0,0,0,0.03); }}
  .card-head {{ background: #f9fafb; border-bottom: 1px solid #e5e7eb; padding: 10px 16px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }}
  .badges {{ display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }}
  .badge {{ font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 999px; }}
  .b-dev {{ background: #dbeafe; color: #1d4ed8; }}
  .b-test {{ background: #fef3c7; color: #92400e; }}
  .b-seen {{ background: #f3e8ff; color: #6b21a8; }}
  .b-unseen {{ background: #dcfce7; color: #166534; }}
  .b-unverified {{ background: #fee2e2; color: #991b1b; }}
  .b-verified {{ background: #d1fae5; color: #065f46; }}
    /* Contact-sheet sequential strip */
    .contact-sheet {{ display: flex; flex-wrap: nowrap; overflow-x: auto; gap: 10px; padding: 12px 16px; background: #f8fafc; border-bottom: 1px solid #e5e7eb; align-items: stretch; }}
    .thumb-box {{ min-width: 155px; max-width: 175px; flex: 0 0 auto; border: 1px solid #d1d5db; border-radius: 8px; overflow: hidden; background: #ffffff; font-size: 11px; display: flex; flex-direction: column; }}
    .thumb-box img {{ width: 100%; height: 135px; object-fit: cover; display: block; cursor: zoom-in; background: #111827; }}
    .seq-divider {{ flex: 0 0 auto; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; padding: 4px; min-width: 68px; border-radius: 6px; background: #f1f5f9; border: 1px dashed #cbd5e1; font-size: 10px; text-align: center; }}
    .seq-divider.ambig {{ background: #fef3c7; border-color: #f59e0b; }}
    .card-body-fields {{ padding: 14px 16px; }}
    .b-ambig {{ background: #fef3c7; color: #92400e; }}
  .thumb-meta {{ padding: 4px 6px; display: flex; flex-direction: column; gap: 2px; }}
  .thumb-name {{ font-weight: 700; font-family: monospace; font-size: 11px; }}
  .retake-pill {{ color: #b45309; font-weight: 700; font-size: 10px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th {{ text-align: left; font-size: 11px; text-transform: uppercase; color: #6b7280; padding: 6px 8px; border-bottom: 1px solid #e5e7eb; }}
  td {{ padding: 6px 8px; border-bottom: 1px solid #f3f4f6; vertical-align: middle; }}
  input[type="text"] {{ width: 100%; box-sizing: border-box; padding: 6px 8px; font-size: 12px; border: 1px solid #d1d5db; border-radius: 5px; }}
  input[type="text"]:focus {{ outline: none; border-color: #0075de; }}
  .chk-cell {{ text-align: center; white-space: nowrap; }}
  .modal {{ position: fixed; inset: 0; background: rgba(0,0,0,0.85); display: none; align-items: center; justify-content: center; z-index: 50; padding: 20px; }}
  .modal.open {{ display: flex; }}
  .modal img {{ max-width: 95vw; max-height: 92vh; border-radius: 8px; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>ParakhMaan Local Ground Truth Review (100% Offline — Photos Stay On This Machine)</h1>
    <div class="sub">Review grouped photos, check visible &amp; readable ticks, edit OCR pre-fills, and export corrected CSV.</div>
  </div>
  <div class="controls">
    <select id="splitFilter">
      <option value="ALL">Show All Sample (Dev + Test)</option>
      <option value="dev">DEV Sample Only</option>
      <option value="test">TEST Sample Only</option>
      <option value="single">Single-Photo Flagged Only</option>
    </select>
    <button class="secondary" id="markPageVerifiedBtn">Mark Visible Cards Verified</button>
    <button class="primary" id="exportGtBtn">Export Ground Truth CSV</button>
    <button class="secondary" id="exportMapBtn">Export image_to_product CSV</button>
  </div>
</header>
<main>
  <div class="stats" id="statsBar"></div>
  <div id="productContainer"></div>
</main>
<div class="modal" id="imgModal" onclick="this.classList.remove('open')">
  <img id="modalImg" src="" alt="Full preview" />
</div>
<script>
const SUMMARY = {stats_json};
const PRODUCTS = {payload_json};

function csvEscape(v) {{
  const s = (v === null || v === undefined) ? "" : String(v);
  return /[",\\r\\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}}

function downloadCsv(filename, headers, rows) {{
  const lines = [headers.map(csvEscape).join(",")];
  for (const r of rows) lines.push(headers.map(h => csvEscape(r[h])).join(","));
  const blob = new Blob([lines.join("\\r\\n") + "\\r\\n"], {{ type: "text/csv;charset=utf-8" }});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}}

function renderStats() {{
  const bar = document.getElementById("statsBar");
  const verCount = PRODUCTS.reduce((acc, p) => acc + p.fields.filter(f => f.verification_status === "VERIFIED").length, 0);
  const totFields = PRODUCTS.reduce((acc, p) => acc + p.fields.length, 0);
  const singleCnt = PRODUCTS.filter(p => p.photos.length === 1).length;
  const devCnt = PRODUCTS.filter(p => p.split === "dev").length;
  const testCnt = PRODUCTS.filter(p => p.split === "test").length;
  bar.innerHTML =
    `<span><b>Sampled Products:</b> ${{PRODUCTS.length}} (${{devCnt}} dev / ${{testCnt}} test)</span>` +
    `<span><b>Single-Photo Flagged:</b> ${{singleCnt}}</span>` +
    `<span><b>Dataset Pool:</b> ${{SUMMARY.total_images}} photos (${{SUMMARY.tuned_seen_images}} TUNED/SEEN, ${{SUMMARY.unseen_images}} UNSEEN)</span>` +
    `<span><b>Verified Rows:</b> ${{verCount}} / ${{totFields}}</span>`;
}}

function renderProducts() {{
  const filter = document.getElementById("splitFilter").value;
  const root = document.getElementById("productContainer");
  root.innerHTML = "";
  const allPids = PRODUCTS.map(x => x.product_id);
  for (let pPos = 0; pPos < PRODUCTS.length; pPos++) {{
    const prod = PRODUCTS[pPos];
    if (filter === "dev" && prod.split !== "dev") continue;
    if (filter === "test" && prod.split !== "test") continue;
    if (filter === "single" && prod.photos.length !== 1) continue;

    const card = document.createElement("div");
    card.className = "card";
    const allVerified = prod.fields.every(f => f.verification_status === "VERIFIED");
    const isSingle = prod.photos.length === 1;
    const hasNext = pPos + 1 < PRODUCTS.length;
    const nextProd = hasNext ? PRODUCTS[pPos + 1] : null;
    const targetOpts = allPids.filter(id => id !== prod.product_id)
      .map(id => `<option value="${{id}}">${{id}}</option>`).join("");

    let thumbsHtml = "";
    prod.photos.forEach((ph, phIdx) => {{
      if (phIdx > 0) {{
        const ambClass = ph.ambiguous_before ? " ambig" : "";
        const dtLbl = (ph.dt_prev_sec !== null && ph.dt_prev_sec !== undefined) ? `+${{ph.dt_prev_sec}}s` : "";
        const visLbl = (ph.vis_prev !== null && ph.vis_prev !== undefined) ? `v=${{ph.vis_prev}}` : "";
        thumbsHtml += `
          <div class="seq-divider${{ambClass}}" title="${{ph.boundary_reason || 'Sequence transition'}}">
            <span><b>${{dtLbl || 'seq'}}</b></span>
            <span>${{visLbl}}</span>
            ${{ph.ambiguous_before ? '<span style="color:#b45309;font-weight:700;">AMBIG</span>' : ''}}
            <button type="button" style="font-size:10px;padding:3px 6px;" title="Split here: start a new product at ${{ph.filename}}"
              onclick="splitAtIndex('${{prod.product_id}}', ${{phIdx}})">Split here</button>
          </div>`;
      }}
      thumbsHtml += `
        <div class="thumb-box">
          <img src="${{ph.thumb_data_url}}" alt="${{ph.filename}}" onclick="openModal(this.src)" />
          <div class="thumb-meta">
            <span class="thumb-name">#${{phIdx + 1}} ${{ph.filename}}</span>
            <span style="color:#4b5563;">${{ph.exif_time || 'no-exif'}}${{ph.sharpness_score !== null && ph.sharpness_score !== undefined ? " • s=" + ph.sharpness_score : ""}}</span>
            ${{ph.retake_required ? '<span class="retake-pill">RETAKE_FLAG</span>' : ''}}
            <div style="display:flex;gap:4px;margin-top:4px;flex-wrap:wrap;">
              <select style="font-size:10px;padding:2px 4px;flex:1;" onchange="if(this.value) movePhoto('${{ph.filename}}','${{prod.product_id}}',this.value)">
                <option value="">Move to...</option>
                ${{targetOpts}}
              </select>
            </div>
          </div>
        </div>`;
    }});

    let rowsHtml = "";
    prod.fields.forEach((f, idx) => {{
      const visYes = f.visible_in_photos === "yes";
      const readYes = f.readable === "yes";
      const isVer = f.verification_status === "VERIFIED";
      rowsHtml += `
        <tr>
          <td><b>${{f.field}}</b></td>
          <td><input type="text" placeholder="${{prod.split === 'test' ? 'Label from photos only' : ''}}" value="${{String(f.true_value || '').replace(/"/g, '&quot;')}}"
            oninput="updateField('${{prod.product_id}}', ${{idx}}, 'true_value', this.value)" /></td>
          <td class="chk-cell"><input type="checkbox" ${{visYes ? "checked" : ""}}
            onchange="updateField('${{prod.product_id}}', ${{idx}}, 'visible_in_photos', this.checked ? 'yes' : 'no')" /></td>
          <td class="chk-cell"><input type="checkbox" ${{readYes ? "checked" : ""}}
            onchange="updateField('${{prod.product_id}}', ${{idx}}, 'readable', this.checked ? 'yes' : 'no')" /></td>
          <td><input type="text" value="${{String(f.photos_used || '').replace(/"/g, '&quot;')}}"
            oninput="updateField('${{prod.product_id}}', ${{idx}}, 'photos_used', this.value)" /></td>
          <td class="chk-cell">
            <input type="checkbox" ${{isVer ? "checked" : ""}} title="Verified?"
              onchange="toggleFieldVerified('${{prod.product_id}}', ${{idx}}, this.checked)" />
            <span class="badge ${{isVer ? 'b-verified' : 'b-unverified'}}">${{f.verification_status}}</span>
          </td>
        </tr>`;
    }});

    const runMeta = prod.run_id ? `<span style="font-size:11px;color:#4b5563;">${{prod.run_id}}</span>` : "";
    const ambigBadge = prod.has_ambiguous_boundary ? `<span class="badge b-ambig">AMBIG BOUNDARY</span>` : "";
    const mergeNextBtn = nextProd
      ? `<button type="button" class="secondary" title="Merge this product into ${{nextProd.product_id}} (${{nextProd.split.toUpperCase()}})"
           onclick="mergeWithNext('${{prod.product_id}}')">Merge with next (${{nextProd.product_id}})</button>`
      : "";

    card.innerHTML = `
      <div class="card-head">
        <div class="badges">
          <b>${{prod.product_id}}</b>
          ${{runMeta}}
          <span class="badge ${{prod.split === 'dev' ? 'b-dev' : 'b-test'}}">${{prod.split.toUpperCase()}}</span>
          <span class="badge ${{prod.seen_status === 'TUNED/SEEN' ? 'b-seen' : 'b-unseen'}}">${{prod.seen_status}}</span>
          <span class="badge ${{allVerified ? 'b-verified' : 'b-unverified'}}">${{allVerified ? 'VERIFIED' : 'UNVERIFIED'}}</span>
          ${{isSingle ? '<span class="badge b-unverified">SINGLE PHOTO (1)</span>' : `<span style="font-size:11px;color:#4b5563;">${{prod.photos.length}} photos</span>`}}
          ${{ambigBadge}}
        </div>
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
          <input type="text" id="rename_${{prod.product_id}}" value="${{prod.product_id}}" style="width:105px;padding:4px 6px;font-size:11px;" />
          <button type="button" class="secondary" onclick="renameProduct('${{prod.product_id}}', document.getElementById('rename_${{prod.product_id}}').value)">Rename ID</button>
          ${{mergeNextBtn}}
          <select id="merge_${{prod.product_id}}" style="font-size:11px;padding:5px 6px;">
            <option value="">Merge into...</option>
            ${{targetOpts}}
          </select>
          <button type="button" class="secondary" onclick="mergeProducts('${{prod.product_id}}', document.getElementById('merge_${{prod.product_id}}').value)">Merge</button>
          <button type="button" class="secondary" onclick="verifyProduct('${{prod.product_id}}')">Mark Product Verified</button>
        </div>
      </div>
      <div class="contact-sheet">${{thumbsHtml}}</div>
      <div class="card-body-fields">
        <table>
          <thead>
            <tr>
              <th>Field</th>
              <th style="width:36%;">${{prod.split === 'test' ? 'True Value (Blank — Photo Labeling Only)' : 'True Value (Pre-filled OCR)'}}</th>
              <th>Visible?</th>
              <th>Readable?</th>
              <th>Photos Used</th>
              <th>Verified</th>
            </tr>
          </thead>
          <tbody>${{rowsHtml}}</tbody>
        </table>
      </div>`;
    root.appendChild(card);
  }}
  renderStats();
}}

window.openModal = (src) => {{
  document.getElementById("modalImg").src = src;
  document.getElementById("imgModal").classList.add("open");
}};

window.updateField = (pid, idx, key, val) => {{
  const p = PRODUCTS.find(x => x.product_id === pid);
  if (!p) return;
  p.fields[idx][key] = val;
  p.fields[idx].verification_status = "VERIFIED";
  renderStats();
}};

window.toggleFieldVerified = (pid, idx, checked) => {{
  const p = PRODUCTS.find(x => x.product_id === pid);
  if (!p) return;
  p.fields[idx].verification_status = checked ? "VERIFIED" : "UNVERIFIED";
  renderProducts();
}};

window.renameProduct = (oldPid, rawNewPid) => {{
  const newPid = (rawNewPid || "").trim();
  if (!newPid || newPid === oldPid) return;
  if (PRODUCTS.some(x => x.product_id === newPid)) {{
    alert("Product ID " + newPid + " already exists. Use Merge instead.");
    return;
  }}
  const p = PRODUCTS.find(x => x.product_id === oldPid);
  if (!p) return;
  p.product_id = newPid;
  for (const ph of p.photos) {{ ph.product_id = newPid; ph.mapping_status = "VERIFIED"; }}
  for (const f of p.fields) f.product_id = newPid;
  renderProducts();
}};

window.mergeProducts = (srcPid, tgtPid) => {{
  if (!tgtPid || srcPid === tgtPid) return;
  const srcIdx = PRODUCTS.findIndex(x => x.product_id === srcPid);
  const tgt = PRODUCTS.find(x => x.product_id === tgtPid);
  if (srcIdx < 0 || !tgt) return;
  const src = PRODUCTS[srcIdx];
  for (const ph of src.photos) {{
    ph.product_id = tgt.product_id;
    ph.mapping_status = "VERIFIED";
    tgt.photos.push(ph);
  }}
  tgt.photos.sort((a, b) => (a.file_number || 0) - (b.file_number || 0));
  const allNames = tgt.photos.map(ph => ph.filename).join(", ");
  for (const f of tgt.fields) f.photos_used = allNames;
  PRODUCTS.splice(srcIdx, 1);
  renderProducts();
}};

window.mergeWithNext = (srcPid) => {{
  const idx = PRODUCTS.findIndex(x => x.product_id === srcPid);
  if (idx < 0 || idx + 1 >= PRODUCTS.length) return;
  const nextPid = PRODUCTS[idx + 1].product_id;
  if (PRODUCTS[idx].split !== PRODUCTS[idx + 1].split) {{
    if (!confirm(`Warning: ${{srcPid}} (${{PRODUCTS[idx].split}}) and ${{nextPid}} (${{PRODUCTS[idx + 1].split}}) are in different splits. Still merge into ${{nextPid}}?`)) return;
  }}
  window.mergeProducts(srcPid, nextPid);
}};

window.movePhoto = (fname, srcPid, tgtPid) => {{
  if (!tgtPid || srcPid === tgtPid) return;
  const src = PRODUCTS.find(x => x.product_id === srcPid);
  const tgt = PRODUCTS.find(x => x.product_id === tgtPid);
  if (!src || !tgt) return;
  const pIdx = src.photos.findIndex(x => x.filename === fname);
  if (pIdx < 0) return;
  const [ph] = src.photos.splice(pIdx, 1);
  ph.product_id = tgt.product_id;
  ph.mapping_status = "VERIFIED";
  tgt.photos.push(ph);
  tgt.photos.sort((a, b) => (a.file_number || 0) - (b.file_number || 0));
  for (const f of tgt.fields) f.photos_used = tgt.photos.map(x => x.filename).join(", ");
  for (const f of src.fields) f.photos_used = src.photos.map(x => x.filename).join(", ");
  if (src.photos.length === 0) {{
    const sIdx = PRODUCTS.findIndex(x => x.product_id === srcPid);
    if (sIdx >= 0) PRODUCTS.splice(sIdx, 1);
  }}
  renderProducts();
}};

let _splitSeq = 1;
window.splitAtIndex = (srcPid, cutIdx) => {{
  const src = PRODUCTS.find(x => x.product_id === srcPid);
  if (!src || cutIdx <= 0 || cutIdx >= src.photos.length) return;
  let newPid = srcPid + "_S" + (_splitSeq++);
  while (PRODUCTS.some(x => x.product_id === newPid)) newPid = srcPid + "_S" + (_splitSeq++);
  const movedPhotos = src.photos.splice(cutIdx);
  for (const ph of movedPhotos) {{
    ph.product_id = newPid;
    ph.mapping_status = "VERIFIED";
  }}
  movedPhotos[0].ambiguous_before = false;
  const srcNames = src.photos.map(x => x.filename).join(", ");
  for (const f of src.fields) f.photos_used = srcNames;
  const newNames = movedPhotos.map(x => x.filename).join(", ");
  const newFields = src.fields.map(f => ({{
    product_id: newPid,
    split: src.split,
    seen_status: src.seen_status,
    field: f.field,
    true_value: "",
    visible_in_photos: "",
    readable: "",
    photos_used: newNames,
    verification_status: "UNVERIFIED",
  }}));
  const srcPos = PRODUCTS.findIndex(x => x.product_id === srcPid);
  PRODUCTS.splice(srcPos + 1, 0, {{
    product_id: newPid,
    run_id: (src.run_id || "") + "_S",
    split: src.split,
    seen_status: src.seen_status,
    photos: movedPhotos,
    fields: newFields,
  }});
  renderProducts();
}};

window.splitPhoto = (fname, srcPid) => {{
  const src = PRODUCTS.find(x => x.product_id === srcPid);
  if (!src) return;
  const idx = src.photos.findIndex(x => x.filename === fname);
  if (idx > 0) window.splitAtIndex(srcPid, idx);
  else alert("To split out the first photo, use Split here on photo #2.");
}};

window.verifyProduct = (pid) => {{
  const p = PRODUCTS.find(x => x.product_id === pid);
  if (!p) return;
  for (const f of p.fields) f.verification_status = "VERIFIED";
  renderProducts();
}};

document.getElementById("splitFilter").addEventListener("change", renderProducts);

document.getElementById("markPageVerifiedBtn").addEventListener("click", () => {{
  const filter = document.getElementById("splitFilter").value;
  for (const p of PRODUCTS) {{
    if (filter === "dev" && p.split !== "dev") continue;
    if (filter === "test" && p.split !== "test") continue;
    if (filter === "single" && p.photos.length !== 1) continue;
    for (const f of p.fields) f.verification_status = "VERIFIED";
  }}
  renderProducts();
}});

document.getElementById("exportGtBtn").addEventListener("click", () => {{
  const rows = [];
  for (const p of PRODUCTS) {{
    for (const f of p.fields) {{
      rows.push({{
        product_id: p.product_id,
        split: p.split,
        seen_status: p.seen_status,
        field: f.field,
        true_value: f.true_value,
        visible_in_photos: f.visible_in_photos,
        readable: f.readable,
        photos_used: f.photos_used,
        verification_status: f.verification_status,
      }});
    }}
  }}
  downloadCsv("ocr_ground_truth_corrected.csv",
    ["product_id","split","seen_status","field","true_value","visible_in_photos","readable","photos_used","verification_status"],
    rows);
}});

document.getElementById("exportMapBtn").addEventListener("click", () => {{
  const rows = [];
  for (const p of PRODUCTS) {{
    for (const ph of p.photos) {{
      rows.push({{
        filename: ph.filename,
        file_number: ph.file_number,
        product_id: ph.product_id,
        split: p.split,
        seen_status: ph.seen_status,
        matched_seen_file: ph.matched_seen_file || "",
        seen_hamming_dist: ph.seen_hamming_dist,
        mapping_status: ph.mapping_status || "UNVERIFIED",
      }});
    }}
  }}
  downloadCsv("image_to_product_corrected.csv",
    ["filename","file_number","product_id","split","seen_status","matched_seen_file","seen_hamming_dist","mapping_status"],
    rows);
}});

renderProducts();
</script>
</body>
</html>
"""
    with open(output_html_path, "w", encoding="utf-8") as fh:
        fh.write(doc)


def classify_seen_status(
    filename: str,
    fnum: int,
    best_dist: float,
    prev_seen_map: Optional[Dict[str, str]] = None,
    visual_threshold: float = 0.08,
) -> str:
    """
    Preserve earlier TUNED/SEEN flags, mark IMG_5405-5445 or visual matches to
    dataset_images/ as TUNED/SEEN, and treat other non-matching photos as UNSEEN.
    """
    if prev_seen_map and prev_seen_map.get(filename) == "TUNED/SEEN":
        return "TUNED/SEEN"
    if best_dist <= visual_threshold or (5405 <= fnum <= 5445):
        return "TUNED/SEEN"
    return "UNSEEN"


def sort_review_products_unseen_first(products: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Order products in review_tool.html so UNSEEN products appear before TUNED/SEEN."""
    return sorted(products, key=lambda p: (0 if p.get("seen_status") == "UNSEEN" else 1, p.get("product_id", "")))


def _load_previous_state(out_dir: str) -> Tuple[Dict[str, Dict[str, str]], Dict[Tuple[str, str], Dict[str, str]]]:
    prev_map: Dict[str, Dict[str, str]] = {}
    map_csv = os.path.join(out_dir, "image_to_product.csv")
    if os.path.exists(map_csv):
        with open(map_csv, "r", newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                fname = (row.get("filename") or "").strip()
                if fname:
                    prev_map[fname] = row

    prev_gt: Dict[Tuple[str, str], Dict[str, str]] = {}
    gt_csv = os.path.join(out_dir, "ocr_ground_truth_review.csv")
    if os.path.exists(gt_csv):
        with open(gt_csv, "r", newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                pid = (row.get("product_id") or "").strip()
                field = (row.get("field") or "").strip()
                if pid and field:
                    prev_gt[(pid, field)] = row
    return prev_map, prev_gt


def _compute_tfidf_vectors(records: List[Dict[str, Any]]) -> Tuple[Dict[str, float], List[Dict[str, float]], List[float]]:
    n = max(1, len(records))
    df: Counter = Counter()
    for rec in records:
        cleaned = [t for t in rec.get("distinctive_tokens", []) if t not in _GENERIC_TOKENS and not (t.isdigit() and len(t) <= 6)]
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
) -> Dict[str, Any]:
    dt_sec: Optional[float] = None
    if a.get("exif_dt") is not None and b.get("exif_dt") is not None:
        dt_sec = float((b["exif_dt"] - a["exif_dt"]).total_seconds())
    fnum_a = a.get("file_number", -1)
    fnum_b = b.get("file_number", -1)
    df_num = (fnum_b - fnum_a) if (fnum_a > 0 and fnum_b > 0) else 1

    # Fallback to synthetic time heuristic based on file number jump when EXIF is absent
    eff_dt = dt_sec if dt_sec is not None else (5.0 if df_num <= 1 else 30.0 * df_num)

    shared = set(vec_a) & set(vec_b)
    tsim = sum(vec_a[t] * vec_b[t] for t in shared) / (norm_a * norm_b)
    vis = float(cv2.compareHist(a["hsv_hist"], b["hsv_hist"], cv2.HISTCMP_CORREL))
    dh = hamming_dist(a["dhash"], b["dhash"])
    id_hit = bool((a.get("fssai_set", set()) & b.get("fssai_set", set())) or (a.get("contact_anchors", set()) & b.get("contact_anchors", set())))
    high_sim = bool(id_hit or vis >= 0.78 or (tsim >= 0.12 and vis >= 0.55) or dh <= 0.16)
    sharp_drop = bool(vis < 0.35 and not id_hit and tsim < 0.08)

    split = False
    conf = "HIGH"
    ambig = False
    reason = "SEQ_CONTIGUOUS"

    if df_num > 1:
        split, conf, reason = True, "HIGH", f"FILE_JUMP(df={df_num},dt={eff_dt:.0f}s)"
    elif eff_dt >= 25.0:
        if id_hit and vis >= 0.70:
            split, conf, ambig, reason = False, "MEDIUM", True, f"ID_BRIDGE(dt={eff_dt:.0f}s,vis={vis:.2f})"
        else:
            split, conf, reason = True, "HIGH", f"TIME_GAP(dt={eff_dt:.0f}s)"
    elif eff_dt >= 14.0:
        if id_hit or vis >= 0.75 or (tsim >= 0.15 and vis >= 0.55):
            split, conf, ambig, reason = False, "LOW", True, f"SIM_ACROSS_GAP(dt={eff_dt:.0f}s,vis={vis:.2f})"
        else:
            split = True
            ambig = bool(eff_dt <= 16.0 or vis >= 0.65)
            conf = "MEDIUM" if ambig else "HIGH"
            reason = f"GAP_SPLIT(dt={eff_dt:.0f}s,vis={vis:.2f})"
    elif eff_dt >= 9.0:
        if high_sim:
            split, conf, reason = False, "MEDIUM", f"SHORT_GAP_KEEP(dt={eff_dt:.0f}s,vis={vis:.2f})"
        else:
            split, conf, ambig, reason = True, "MEDIUM", True, f"GAP_SIM_DROP(dt={eff_dt:.0f}s,vis={vis:.2f})"
    elif eff_dt >= 5.0 and sharp_drop:
        split, conf, ambig, reason = True, "MEDIUM", True, f"COLOUR_DROP(dt={eff_dt:.0f}s,vis={vis:.2f})"
    elif vis < 0.20 and not id_hit and tsim == 0.0 and dh > 0.45:
        split, conf, ambig, reason = True, "LOW", True, f"EXTREME_DROP(dt={eff_dt:.0f}s,vis={vis:.2f})"
    else:
        if vis < 0.52 and tsim == 0.0 and not id_hit:
            ambig, conf, reason = True, "LOW", f"LOW_INTERNAL_SIM(dt={eff_dt:.0f}s,vis={vis:.2f})"

    return {
        "split": split,
        "confidence": conf,
        "ambiguous": ambig,
        "reason": reason,
        "dt_sec": round(eff_dt, 1),
        "raw_dt_sec": None if dt_sec is None else round(dt_sec, 1),
        "df_num": df_num,
        "vis_corr": round(vis, 3),
        "dhash_dist": round(dh, 3),
        "text_sim": round(tsim, 3),
        "id_hit": id_hit,
    }


def segment_sequence_runs(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, float]]:
    """
    Order records chronologically (EXIF DateTimeOriginal else file_number) and segment
    into sequential product runs using time gaps, file jumps, and colour/text similarity.
    Returns (runs, boundaries, idf).
    """
    if not records:
        return [], [], {}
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
    # Track transition metadata onto each record inside its run
    ordered[0]["_transition_prev"] = None
    split_boundaries: List[Dict[str, Any]] = []

    for i in range(1, len(ordered)):
        t_info = _evaluate_adjacent_pair(ordered[i - 1], ordered[i], vecs[i - 1], norms[i - 1], vecs[i], norms[i])
        if t_info["split"]:
            split_boundaries.append({
                "left_run_idx": len(runs) - 1,
                "right_run_idx": len(runs),
                "left_file": ordered[i - 1]["filename"],
                "right_file": ordered[i]["filename"],
                **t_info,
            })
            ordered[i]["_transition_prev"] = None
            runs.append([ordered[i]])
        else:
            ordered[i]["_transition_prev"] = t_info
            runs[-1].append(ordered[i])

    run_dicts: List[Dict[str, Any]] = []
    for r_idx, members in enumerate(runs):
        prev_b = split_boundaries[r_idx - 1] if r_idx > 0 else None
        next_b = split_boundaries[r_idx] if r_idx < len(split_boundaries) else None
        ambig_internal = [
            m["filename"] for m in members[1:]
            if m.get("_transition_prev") and m["_transition_prev"].get("ambiguous")
        ]
        iso_reason = ""
        if len(members) == 1:
            p_r = prev_b["reason"] if prev_b else "START_OF_SEQUENCE"
            n_r = next_b["reason"] if next_b else "END_OF_SEQUENCE"
            iso_reason = f"prev={p_r}; next={n_r}"
        run_dicts.append({
            "run_idx": r_idx,
            "run_id": f"RUN_{r_idx + 1:03d}",
            "members": members,
            "prev_boundary": prev_b,
            "next_boundary": next_b,
            "ambiguous_internal": ambig_internal,
            "isolated_reason": iso_reason,
        })
    return run_dicts, split_boundaries, idf


def _runs_share_brand_or_id(
    run_a: Dict[str, Any],
    run_b: Dict[str, Any],
    idf: Dict[str, float],
) -> bool:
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
    rare = [t for t in (ta & tb) if idf.get(t, 0.0) >= 3.5 and len(t) >= 5 and t.isalpha()]
    return len(rare) >= 2


def select_random_sample(
    unseen_products: List[Dict[str, Any]],
    sample_total: int = 16,
    sample_dev: int = 5,
    sample_test: int = 11,
    seed: int = 7,
    idf: Optional[Dict[str, float]] = None,
    min_photos: int = 2,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Deterministically draw `sample_total` UNSEEN products with fixed seed (dev + test).
    Requires `min_photos` per product (preferring >=3 photos), assigns splits strictly at
    product level, and prevents adjacent sequence runs or same-brand products across splits.
    """
    idf = idf or {}
    c_3plus = sorted([p for p in unseen_products if len(p.get("members", p.get("member_indices", []))) >= 3], key=lambda p: p["product_id"])
    c_2 = sorted([p for p in unseen_products if len(p.get("members", p.get("member_indices", []))) == 2], key=lambda p: p["product_id"])
    c_fallback = sorted([p for p in unseen_products if len(p.get("members", p.get("member_indices", []))) < 2], key=lambda p: p["product_id"])

    rng = random.Random(seed)
    rng.shuffle(c_3plus)
    rng.shuffle(c_2)
    rng.shuffle(c_fallback)
    ordered_pool = c_3plus + c_2 + (c_fallback if min_photos < 2 else [])

    dev_pick: List[Dict[str, Any]] = []
    test_pick: List[Dict[str, Any]] = []

    def _ridx(p: Dict[str, Any]) -> Optional[int]:
        return p.get("run_idx")

    def _clashes_with(cand: Dict[str, Any], other_list: List[Dict[str, Any]], check_brand: bool = True) -> bool:
        cr = _ridx(cand)
        for o in other_list:
            orx = _ridx(o)
            if cr is not None and orx is not None and abs(cr - orx) <= 1:
                return True
            if check_brand and "members" in cand and "members" in o and _runs_share_brand_or_id(cand, o, idf):
                return True
        return False

    for p in ordered_pool:
        if len(dev_pick) >= sample_dev:
            break
        if _clashes_with(p, dev_pick, check_brand=False):
            continue
        dev_pick.append(p)
    # Fallback fill if strict spacing left dev short
    if len(dev_pick) < sample_dev:
        for p in ordered_pool:
            if len(dev_pick) >= sample_dev:
                break
            if p not in dev_pick:
                dev_pick.append(p)

    for p in ordered_pool:
        if p in dev_pick or len(test_pick) >= sample_test:
            continue
        if _clashes_with(p, dev_pick, check_brand=True):
            continue
        test_pick.append(p)
    # Relax brand clash only if pool exhausted (never relax same/adjacent run isolation)
    if len(test_pick) < sample_test:
        for p in ordered_pool:
            if p in dev_pick or p in test_pick or len(test_pick) >= sample_test:
                continue
            if _clashes_with(p, dev_pick, check_brand=False):
                continue
            test_pick.append(p)

    dev_ids = {p["product_id"] for p in dev_pick}
    test_ids = {p["product_id"] for p in test_pick}
    for p in unseen_products:
        pid = p["product_id"]
        if pid in dev_ids:
            p["split"] = "dev"
            p["sample_role"] = "dev_sample"
        elif pid in test_ids:
            p["split"] = "test"
            p["sample_role"] = "test_sample"
        else:
            p["split"] = "pool"
            p["sample_role"] = "unsampled_pool"
    return dev_pick, test_pick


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


def _rec_from_cache(p: str, fname: str, fnum: int, entry: Dict[str, Any]) -> Dict[str, Any]:
    raw_exif = entry.get("exif_dt")
    exif_dt = datetime.fromisoformat(raw_exif) if raw_exif else extract_exif_datetime(p)
    cleaned_toks = [t for t in entry.get("distinctive_tokens", []) if t not in _GENERIC_TOKENS and not (t.isdigit() and len(t) <= 6)]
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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-dir", default=os.path.join(REPO_ROOT, "dataset_user"))
    parser.add_argument("--seen-dir", default=os.path.join(REPO_ROOT, "dataset_images"))
    parser.add_argument("--out-dir", default=None, help="Output folder for CSVs and review HTML (default: user-dir)")
    parser.add_argument("--ocr-mode", choices=["quick", "accurate"], default="quick")
    parser.add_argument("--sample-unseen", type=int, default=16)
    parser.add_argument("--sample-dev", type=int, default=5)
    parser.add_argument("--sample-test", type=int, default=11)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--upgrade-dev-ocr", action="store_true", help="Re-run accurate OCR on sampled dev products (default: reuse cached OCR)")
    parser.add_argument("--all-products-in-html", action="store_true")
    args = parser.parse_args()

    user_dir = os.path.abspath(args.user_dir)
    seen_dir = os.path.abspath(args.seen_dir)
    out_dir = os.path.abspath(args.out_dir or user_dir)
    bench_dir = os.path.join(BACKEND_DIR, "storage", "benchmarks")
    cache_path = os.path.join(bench_dir, "user_ocr_cache.json")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(bench_dir, exist_ok=True)

    prev_map_rows, prev_gt_rows = _load_previous_state(out_dir)
    prev_seen_map = {k: (v.get("seen_status") or "") for k, v in prev_map_rows.items()}
    ocr_cache = _load_ocr_cache(cache_path)

    # 1. Index TUNED/SEEN images in dataset_images/
    seen_hashes: List[Tuple[str, np.ndarray]] = []
    for p in sorted(glob.glob(os.path.join(seen_dir, "*.*"))):
        if os.path.splitext(p)[1].lower() in (".jpg", ".jpeg", ".png", ".heic", ".heif"):
            im = load_image_bgr(p)
            if im is not None:
                seen_hashes.append((os.path.basename(p), compute_dhash(im)))

    # 2. Discover all dataset_user/ photos
    user_paths = sorted(
        p for p in glob.glob(os.path.join(user_dir, "**", "*.*"), recursive=True)
        if os.path.isfile(p)
        and ".review_thumbs" not in p
        and os.path.splitext(p)[1].lower() in (".heic", ".heif", ".jpg", ".jpeg", ".png")
    )
    user_paths.sort(key=lambda p: (extract_file_number(os.path.basename(p)), os.path.basename(p)))
    if not user_paths:
        print(f"No images found in {user_dir}")
        return

    file_numbers = [extract_file_number(os.path.basename(p)) for p in user_paths]
    print(f"Discovered {len(user_paths)} images in {user_dir} (min={min(file_numbers)}, max={max(file_numbers)})", flush=True)

    # 3. Preserve earlier TUNED/SEEN groups without re-OCR; incrementally OCR/cache new files
    records_all: List[Dict[str, Any]] = []
    preserved_seen_groups: Dict[str, List[int]] = defaultdict(list)
    cluster_pool_indices: List[int] = []
    skipped_prev = 0
    cached_hits = 0
    newly_ocrd = 0

    to_process_count = sum(
        1 for p in user_paths
        if not (
            prev_map_rows.get(os.path.basename(p), {}).get("seen_status") == "TUNED/SEEN"
            and (5405 <= extract_file_number(os.path.basename(p)) <= 5445 or prev_map_rows.get(os.path.basename(p), {}).get("product_id"))
        )
    )

    for p in user_paths:
        fname = os.path.basename(p)
        fnum = extract_file_number(fname)
        st = os.stat(p)
        prev_m = prev_map_rows.get(fname)

        # Preserve already-processed TUNED/SEEN assignments directly (skip OCR & re-clustering)
        if prev_m and prev_m.get("seen_status") == "TUNED/SEEN" and (prev_m.get("product_id") or "").strip():
            rec = {
                "path": p,
                "filename": fname,
                "file_number": fnum,
                "seen_status": "TUNED/SEEN",
                "matched_seen_file": prev_m.get("matched_seen_file", ""),
                "seen_hamming_dist": float(prev_m.get("seen_hamming_dist") or 0.0),
                "dhash": np.zeros(256, dtype=bool),
                "hsv_hist": np.zeros(288, dtype=np.float32),
                "distinctive_tokens": [],
                "contact_anchors": set(),
                "fssai_set": set(),
                "sparsely_read": False,
                "quality_meta": {},
                "retake_required": False,
                "declarations": [],
                "ocr_mode": "cached_seen",
                "preserved_pid": prev_m["product_id"].strip(),
            }
            idx = len(records_all)
            records_all.append(rec)
            preserved_seen_groups[rec["preserved_pid"]].append(idx)
            skipped_prev += 1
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
            rec["seen_status"] = classify_seen_status(fname, fnum, rec["seen_hamming_dist"], prev_seen_map=prev_seen_map)
            idx = len(records_all)
            records_all.append(rec)
            cluster_pool_indices.append(idx)
            cached_hits += 1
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

        seen_status = classify_seen_status(fname, fnum, best_dist, prev_seen_map=prev_seen_map)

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
        idx = len(records_all)
        records_all.append(rec)
        cluster_pool_indices.append(idx)
        ocr_cache[fname] = _to_cache_entry(st, rec)
        newly_ocrd += 1
        print(
            f"[OCR {cached_hits + newly_ocrd}/{to_process_count} | skipped_seen={skipped_prev}] "
            f"{fname}: {dt_img:.1f}s spans={len(spans)} ({seen_status})",
            flush=True,
        )
        if newly_ocrd % 10 == 0:
            _save_ocr_cache(cache_path, ocr_cache)

    _save_ocr_cache(cache_path, ocr_cache)
    print(f"Image processing summary: skipped_tuned_seen={skipped_prev}, cache_hits={cached_hits}, newly_ocrd={newly_ocrd}", flush=True)

    # 4. Build product groups: keep preserved TUNED/SEEN groups + cluster remaining UNSEEN/new pool
    prod_infos: List[Dict[str, Any]] = []
    max_seen_num = 0
    for pid in sorted(preserved_seen_groups.keys()):
        idxs = sorted(preserved_seen_groups[pid], key=lambda k: records_all[k]["file_number"])
        prod_infos.append({
            "product_id": pid,
            "member_indices": idxs,
            "seen_status": "TUNED/SEEN",
            "split": "dev",
            "sample_role": "tuned_seen",
        })
        m_num = re.search(r"(\d+)$", pid)
        if m_num:
            max_seen_num = max(max_seen_num, int(m_num.group(1)))

    pool_recs = [records_all[i] for i in cluster_pool_indices]
    rec_global_index = {id(records_all[i]): i for i in cluster_pool_indices}
    seq_runs, seq_boundaries, idf_map = segment_sequence_runs(pool_recs)

    # Report EXIF gap distribution over pool_recs sorted sequentially
    pool_ordered = sorted(
        pool_recs,
        key=lambda r: (
            r.get("exif_dt") or datetime(1970, 1, 1),
            r.get("file_number") if r.get("file_number", -1) > 0 else 10**9,
            r.get("filename", ""),
        ),
    )
    seq_dts = [
        (pool_ordered[i]["exif_dt"] - pool_ordered[i - 1]["exif_dt"]).total_seconds()
        for i in range(1, len(pool_ordered))
        if pool_ordered[i].get("exif_dt") and pool_ordered[i - 1].get("exif_dt")
    ]
    dt_buckets = {"<=5s": 0, "6-15s": 0, "16-30s": 0, "31-60s": 0, "61-120s": 0, ">120s": 0}
    for g in seq_dts:
        if g <= 5: dt_buckets["<=5s"] += 1
        elif g <= 15: dt_buckets["6-15s"] += 1
        elif g <= 30: dt_buckets["16-30s"] += 1
        elif g <= 60: dt_buckets["31-60s"] += 1
        elif g <= 120: dt_buckets["61-120s"] += 1
        else: dt_buckets[">120s"] += 1

    unseen_prod_infos: List[Dict[str, Any]] = []
    next_num = max_seen_num + 1
    for run in seq_runs:
        global_idxs = [rec_global_index[id(m)] for m in run["members"]]
        has_seen = any(m["seen_status"] == "TUNED/SEEN" for m in run["members"])
        prod_status = "TUNED/SEEN" if has_seen else "UNSEEN"
        pid = f"PROD_{next_num:03d}"
        next_num += 1
        p_info = {
            "product_id": pid,
            "run_id": run["run_id"],
            "run_idx": run["run_idx"],
            "members": run["members"],
            "member_indices": global_idxs,
            "seen_status": prod_status,
            "split": "dev" if has_seen else "pool",
            "sample_role": "tuned_seen" if has_seen else "unsampled_pool",
            "prev_boundary": run["prev_boundary"],
            "next_boundary": run["next_boundary"],
            "ambiguous_internal": run["ambiguous_internal"],
            "isolated_reason": run["isolated_reason"],
        }
        prod_infos.append(p_info)
        if prod_status == "UNSEEN":
            unseen_prod_infos.append(p_info)

    run_lens = [len(p["member_indices"]) for p in unseen_prod_infos]
    run_hist = dict(sorted(Counter(run_lens).items()))
    ambig_bounds_cnt = sum(1 for b in seq_boundaries if b["ambiguous"])
    print(
        f"Sequence grouping complete: total_products={len(prod_infos)}, unseen_runs={len(unseen_prod_infos)}, "
        f"boundaries={len(seq_boundaries)} (ambiguous={ambig_bounds_cnt})",
        flush=True,
    )
    if seq_dts:
        print(
            f"EXIF gap distribution (n={len(seq_dts)}): buckets={dt_buckets}, "
            f"p50={np.percentile(seq_dts, 50):.1f}s, p75={np.percentile(seq_dts, 75):.1f}s, "
            f"p90={np.percentile(seq_dts, 90):.1f}s, max={max(seq_dts):.1f}s",
            flush=True,
        )
    if run_lens:
        print(
            f"UNSEEN run length: mean={np.mean(run_lens):.2f}, median={np.median(run_lens):.1f}, histogram={run_hist}",
            flush=True,
        )

    # 4b. Fixed-seed random draw (min 2 photos, prefer >=3): 16 UNSEEN products -> 5 dev / 11 test
    dev_sample_prods, test_sample_prods = select_random_sample(
        unseen_prod_infos,
        sample_total=args.sample_unseen,
        sample_dev=args.sample_dev,
        sample_test=args.sample_test,
        seed=args.seed,
        idf=idf_map,
        min_photos=2,
    )
    sampled_prods = dev_sample_prods + test_sample_prods
    sampled_pid_set = {p["product_id"] for p in sampled_prods}

    # Verify zero same-run or adjacent-run leakage between dev and test samples
    for d in dev_sample_prods:
        for t in test_sample_prods:
            assert d["run_id"] != t["run_id"], f"Same run in dev and test: {d['run_id']}"
            assert abs(d["run_idx"] - t["run_idx"]) > 1, f"Adjacent runs across splits: {d['run_id']} vs {t['run_id']}"

    if args.upgrade_dev_ocr:
        for prod in dev_sample_prods:
            for k in prod["member_indices"]:
                rec = records_all[k]
                if rec.get("ocr_mode") != "accurate":
                    pipe = run_image_ocr_pipeline(rec["path"], image_id=rec["filename"], surface_type="UNKNOWN", ocr_mode="accurate", use_quality_gate=True)
                    rec["declarations"] = pipe["declarations"]
                    rec["quality_meta"] = pipe["quality_meta"]
                    rec["retake_required"] = pipe["retake_required"]
                    rec["ocr_mode"] = "accurate"
                    st = os.stat(rec["path"])
                    ocr_cache[rec["filename"]] = _to_cache_entry(st, rec)
        _save_ocr_cache(cache_path, ocr_cache)

    # 5. Build CSV rows, sample_manifest.csv, & offline sample contact-sheet review HTML
    map_rows: List[Dict[str, Any]] = []
    gt_rows: List[Dict[str, Any]] = []
    review_products: List[Dict[str, Any]] = []
    manifest_rows: List[Dict[str, Any]] = []

    for prod in prod_infos:
        pid = prod["product_id"]
        split = prod["split"]
        p_seen = prod["seen_status"]
        role = prod["sample_role"]
        idxs = prod["member_indices"]
        in_sample = pid in sampled_pid_set
        run_id = prod.get("run_id", "")

        use_prev_seen_gt = (role == "tuned_seen" and not records_all[idxs[0]].get("declarations"))
        if not use_prev_seen_gt:
            per_img_decls = [records_all[k]["declarations"] for k in idxs]
            per_img_meta = [
                {"image_id": records_all[k]["filename"], "surface_type": "UNKNOWN", "retake_required": records_all[k]["retake_required"]}
                for k in idxs
            ]
            merged = declaration_extractor.merge_multi_view_declarations(per_img_decls, per_img_meta)
            merged_map = {d["field_name"]: d for d in merged}
        else:
            merged_map = {}

        prod_photos_ui = []
        for k in idxs:
            rec = records_all[k]
            prev_m_status = (prev_map_rows.get(rec["filename"], {}).get("mapping_status") or "UNVERIFIED")
            map_rows.append({
                "filename": rec["filename"],
                "file_number": rec["file_number"],
                "product_id": pid,
                "split": split,
                "seen_status": rec["seen_status"],
                "matched_seen_file": rec["matched_seen_file"],
                "seen_hamming_dist": rec["seen_hamming_dist"],
                "mapping_status": prev_m_status,
            })
            if args.all_products_in_html or in_sample:
                t_prev = rec.get("_transition_prev") or {}
                ex_dt = rec.get("exif_dt")
                prod_photos_ui.append({
                    "filename": rec["filename"],
                    "file_number": rec["file_number"],
                    "product_id": pid,
                    "seen_status": rec["seen_status"],
                    "matched_seen_file": rec["matched_seen_file"],
                    "seen_hamming_dist": rec["seen_hamming_dist"],
                    "sharpness_score": rec["quality_meta"].get("sharpness_score"),
                    "retake_required": rec["retake_required"],
                    "mapping_status": prev_m_status,
                    "exif_time": ex_dt.strftime("%H:%M:%S") if ex_dt else "",
                    "dt_prev_sec": t_prev.get("dt_sec"),
                    "vis_prev": t_prev.get("vis_corr"),
                    "ambiguous_before": bool(t_prev.get("ambiguous")),
                    "boundary_reason": t_prev.get("reason", ""),
                    "thumb_data_url": encode_thumbnail_data_url(rec["path"]),
                })

        all_fnames = ", ".join(records_all[k]["filename"] for k in idxs)
        if in_sample:
            ex_times = [records_all[k].get("exif_dt") for k in idxs if records_all[k].get("exif_dt")]
            ex_start = min(ex_times).isoformat() if ex_times else ""
            ex_end = max(ex_times).isoformat() if ex_times else ""
            dur_s = round((max(ex_times) - min(ex_times)).total_seconds(), 1) if len(ex_times) >= 2 else 0.0
            pb = prod.get("prev_boundary") or {}
            nb = prod.get("next_boundary") or {}
            manifest_rows.append({
                "product_id": pid,
                "run_id": run_id,
                "split": split,
                "sample_role": role,
                "seen_status": p_seen,
                "photo_count": len(idxs),
                "single_photo_flag": "YES" if len(idxs) == 1 else "NO",
                "exif_start": ex_start,
                "exif_end": ex_end,
                "duration_sec": dur_s,
                "boundary_prev_confidence": pb.get("confidence", "START"),
                "boundary_next_confidence": nb.get("confidence", "END"),
                "ambiguous_boundaries": ", ".join(prod.get("ambiguous_internal", [])) or "NONE",
                "filenames": all_fnames,
            })

        prod_files_set = {records_all[k]["filename"] for k in idxs}
        prod_fields_ui = []
        for fname_field in REVIEW_FIELDS:
            prev_gt = prev_gt_rows.get((pid, fname_field))
            if prev_gt and (prev_gt.get("verification_status") == "VERIFIED" or use_prev_seen_gt):
                prev_photos = {s.strip() for s in (prev_gt.get("photos_used") or "").split(",") if s.strip()}
                if prev_photos & prod_files_set or use_prev_seen_gt:
                    row = dict(prev_gt)
                    row["split"] = split
                    row["seen_status"] = p_seen
                    gt_rows.append(row)
                    prod_fields_ui.append(dict(row))
                    continue

            if split == "test":
                row = {
                    "product_id": pid,
                    "split": split,
                    "seen_status": p_seen,
                    "field": fname_field,
                    "true_value": "",
                    "visible_in_photos": "",
                    "readable": "",
                    "photos_used": all_fnames,
                    "verification_status": "UNVERIFIED",
                }
            else:
                decl = merged_map.get(fname_field)
                prefill = str(decl.get("normalized_value") or decl.get("detected_value") or "") if decl else ""
                src_img = str(decl.get("image_id") or "") if decl else all_fnames
                vis_default = "yes" if prefill else ""
                read_default = "yes" if prefill else ""
                row = {
                    "product_id": pid,
                    "split": split,
                    "seen_status": p_seen,
                    "field": fname_field,
                    "true_value": prefill,
                    "visible_in_photos": vis_default,
                    "readable": read_default,
                    "photos_used": src_img or all_fnames,
                    "verification_status": "UNVERIFIED",
                }
            gt_rows.append(row)
            prod_fields_ui.append(dict(row))

        if args.all_products_in_html or in_sample:
            pb = prod.get("prev_boundary") or {}
            nb = prod.get("next_boundary") or {}
            review_products.append({
                "product_id": pid,
                "run_id": run_id,
                "run_idx": prod.get("run_idx", 0),
                "split": split,
                "seen_status": p_seen,
                "has_ambiguous_boundary": bool(pb.get("ambiguous") or nb.get("ambiguous") or prod.get("ambiguous_internal")),
                "photos": prod_photos_ui,
                "fields": prod_fields_ui,
            })

    map_headers = ["filename", "file_number", "product_id", "split", "seen_status", "matched_seen_file", "seen_hamming_dist", "mapping_status"]
    gt_headers = ["product_id", "split", "seen_status", "field", "true_value", "visible_in_photos", "readable", "photos_used", "verification_status"]
    manifest_headers = [
        "product_id", "run_id", "split", "sample_role", "seen_status", "photo_count",
        "single_photo_flag", "exif_start", "exif_end", "duration_sec",
        "boundary_prev_confidence", "boundary_next_confidence", "ambiguous_boundaries", "filenames",
    ]
    manifest_rows.sort(key=lambda r: (0 if r["split"] == "dev" else 1, r["run_id"], r["product_id"]))

    for target_dir, prefix in [(out_dir, ""), (bench_dir, "user_")]:
        with open(os.path.join(target_dir, f"{prefix}image_to_product.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=map_headers)
            w.writeheader()
            w.writerows(map_rows)
        with open(os.path.join(target_dir, f"{prefix}ocr_ground_truth_review.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=gt_headers)
            w.writeheader()
            w.writerows(gt_rows)
        with open(os.path.join(target_dir, f"{prefix}sample_manifest.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=manifest_headers)
            w.writeheader()
            w.writerows(manifest_rows)

    tuned_cnt = sum(1 for r in records_all if r["seen_status"] == "TUNED/SEEN")
    unseen_cnt = sum(1 for r in records_all if r["seen_status"] == "UNSEEN")
    dev_prod_cnt = sum(1 for p in prod_infos if p["split"] == "dev")
    test_prod_cnt = sum(1 for p in prod_infos if p["split"] == "test")

    summary_stats = {
        "total_images": len(records_all),
        "tuned_seen_images": tuned_cnt,
        "unseen_images": unseen_cnt,
        "total_products": len(prod_infos),
        "unseen_products": len(unseen_prod_infos),
        "dev_products": dev_prod_cnt,
        "test_products": test_prod_cnt,
        "sample_seed": args.seed,
        "sampled_products": len(manifest_rows),
        "file_numbers": file_numbers,
    }
    html_user = os.path.join(out_dir, "review_tool.html")
    review_products_ordered = sorted(review_products, key=lambda p: (p.get("run_idx", 0), p["product_id"]))
    build_html_review(html_user, review_products_ordered, summary_stats)

    split_manifest = {
        "summary": summary_stats,
        "sample_manifest": manifest_rows,
        "products": [
            {
                "product_id": p["product_id"],
                "run_id": p.get("run_id", ""),
                "split": p["split"],
                "sample_role": p["sample_role"],
                "seen_status": p["seen_status"],
                "files": [records_all[k]["filename"] for k in p["member_indices"]],
            }
            for p in prod_infos
        ],
    }
    with open(os.path.join(bench_dir, "user_dataset_split.json"), "w", encoding="utf-8") as mf:
        json.dump(split_manifest, mf, indent=2)

    single_unseen = [p for p in unseen_prod_infos if len(p["member_indices"]) == 1]
    print("\n=== Phase 2 Sequence Grouping & Random Sample Complete ===")
    print(f"Images: total={len(records_all)}, TUNED/SEEN={tuned_cnt}, UNSEEN={unseen_cnt}")
    print(f"Products: total={len(prod_infos)} (18 preserved TUNED/SEEN + {len(unseen_prod_infos)} UNSEEN runs)")
    print(f"UNSEEN photos-per-product histogram: {run_hist}")
    print(f"Single-photo UNSEEN products: {len(single_unseen)}")
    for sp in single_unseen:
        fn = records_all[sp["member_indices"][0]]["filename"]
        print(f"  SINGLE {sp['product_id']} ({sp['run_id']}) {fn}: {sp['isolated_reason']}")
    print(f"\nRandom Sample Manifest (seed={args.seed}, {len(dev_sample_prods)} dev / {len(test_sample_prods)} test, sequence-isolated):")
    for m in manifest_rows:
        print(
            f"  {m['product_id']} ({m['run_id']}) [{m['split'].upper()}] photos={m['photo_count']} "
            f"[{m['exif_start']}..{m['exif_end'][-8:]}]: {m['filenames']}"
        )


if __name__ == "__main__":
    main()
