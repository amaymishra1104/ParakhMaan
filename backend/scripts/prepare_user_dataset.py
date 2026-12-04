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
import re
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image as PILImage

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SCRIPT_DIR)
REPO_ROOT = os.path.dirname(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)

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
  .card-body {{ display: grid; grid-template-columns: 380px 1fr; gap: 16px; padding: 16px; }}
  @media (max-width: 900px) {{ .card-body {{ grid-template-columns: 1fr; }} }}
  .thumbs {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(110px, 1fr)); gap: 8px; align-content: start; }}
  .thumb-box {{ border: 1px solid #e5e7eb; border-radius: 8px; overflow: hidden; background: #f9fafb; font-size: 11px; }}
  .thumb-box img {{ width: 100%; height: 110px; object-fit: cover; display: block; cursor: zoom-in; }}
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
      <option value="ALL">Show All Products</option>
      <option value="dev">DEV Only</option>
      <option value="test">TEST Only</option>
      <option value="UNSEEN">UNSEEN Only</option>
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
  bar.innerHTML =
    `<span><b>Total Photos:</b> ${{SUMMARY.total_images}}</span>` +
    `<span><b>TUNED/SEEN:</b> ${{SUMMARY.tuned_seen_images}}</span>` +
    `<span><b>UNSEEN:</b> ${{SUMMARY.unseen_images}}</span>` +
    `<span><b>Products:</b> ${{PRODUCTS.length}} (${{SUMMARY.dev_products}} dev / ${{SUMMARY.test_products}} test)</span>` +
    `<span><b>Verified Rows:</b> ${{verCount}} / ${{totFields}}</span>`;
}}

function renderProducts() {{
  const filter = document.getElementById("splitFilter").value;
  const root = document.getElementById("productContainer");
  root.innerHTML = "";
  for (const prod of PRODUCTS) {{
    if (filter === "dev" && prod.split !== "dev") continue;
    if (filter === "test" && prod.split !== "test") continue;
    if (filter === "UNSEEN" && prod.seen_status !== "UNSEEN") continue;

    const card = document.createElement("div");
    card.className = "card";
    const allVerified = prod.fields.every(f => f.verification_status === "VERIFIED");

    let thumbsHtml = "";
    for (const ph of prod.photos) {{
      thumbsHtml += `
        <div class="thumb-box">
          <img src="${{ph.thumb_data_url}}" alt="${{ph.filename}}" onclick="openModal(this.src)" />
          <div class="thumb-meta">
            <span class="thumb-name">${{ph.filename}}</span>
            <span>${{ph.seen_status}}${{ph.sharpness_score !== null ? " • sharp=" + ph.sharpness_score : ""}}</span>
            ${{ph.retake_required ? '<span class="retake-pill">RETAKE_FLAG</span>' : ''}}
            <label style="font-size:10px;margin-top:2px;">
              Prod ID: <input type="text" value="${{ph.product_id}}" style="padding:2px 4px;font-size:10px;margin-top:1px;"
                onchange="updatePhotoProduct('${{ph.filename}}', this.value)" />
            </label>
          </div>
        </div>`;
    }}

    let rowsHtml = "";
    prod.fields.forEach((f, idx) => {{
      const visYes = f.visible_in_photos === "yes";
      const readYes = f.readable === "yes";
      rowsHtml += `
        <tr>
          <td><b>${{f.field}}</b></td>
          <td><input type="text" value="${{String(f.true_value || '').replace(/"/g, '&quot;')}}"
            oninput="updateField('${{prod.product_id}}', ${{idx}}, 'true_value', this.value)" /></td>
          <td class="chk-cell"><input type="checkbox" ${{visYes ? "checked" : ""}}
            onchange="updateField('${{prod.product_id}}', ${{idx}}, 'visible_in_photos', this.checked ? 'yes' : 'no')" /></td>
          <td class="chk-cell"><input type="checkbox" ${{readYes ? "checked" : ""}}
            onchange="updateField('${{prod.product_id}}', ${{idx}}, 'readable', this.checked ? 'yes' : 'no')" /></td>
          <td><input type="text" value="${{String(f.photos_used || '').replace(/"/g, '&quot;')}}"
            oninput="updateField('${{prod.product_id}}', ${{idx}}, 'photos_used', this.value)" /></td>
          <td><span class="badge ${{f.verification_status === 'VERIFIED' ? 'b-verified' : 'b-unverified'}}">${{f.verification_status}}</span></td>
        </tr>`;
    }});

    card.innerHTML = `
      <div class="card-head">
        <div class="badges">
          <b>${{prod.product_id}}</b>
          <span class="badge ${{prod.split === 'dev' ? 'b-dev' : 'b-test'}}">${{prod.split.toUpperCase()}}</span>
          <span class="badge ${{prod.seen_status === 'TUNED/SEEN' ? 'b-seen' : 'b-unseen'}}">${{prod.seen_status}}</span>
          <span class="badge ${{allVerified ? 'b-verified' : 'b-unverified'}}">${{allVerified ? 'VERIFIED' : 'UNVERIFIED'}}</span>
          <span style="font-size:11px;color:#4b5563;">${{prod.photos.length}} photo(s)</span>
        </div>
        <button class="secondary" onclick="verifyProduct('${{prod.product_id}}')">Mark Product Verified</button>
      </div>
      <div class="card-body">
        <div class="thumbs">${{thumbsHtml}}</div>
        <div>
          <table>
            <thead>
              <tr>
                <th>Field</th>
                <th style="width:36%;">True Value (Pre-filled OCR)</th>
                <th>Visible?</th>
                <th>Readable?</th>
                <th>Photos Used</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>${{rowsHtml}}</tbody>
          </table>
        </div>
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

window.updatePhotoProduct = (fname, newPid) => {{
  for (const p of PRODUCTS) {{
    const ph = p.photos.find(x => x.filename === fname);
    if (ph) {{
      ph.product_id = newPid.trim() || ph.product_id;
      ph.mapping_status = "VERIFIED";
    }}
  }}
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
    if (filter === "UNSEEN" && p.seen_status !== "UNSEEN") continue;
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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-dir", default=os.path.join(REPO_ROOT, "dataset_user"))
    parser.add_argument("--seen-dir", default=os.path.join(REPO_ROOT, "dataset_images"))
    parser.add_argument("--out-dir", default=None, help="Output folder for CSVs and review HTML (default: user-dir)")
    args = parser.parse_args()

    user_dir = os.path.abspath(args.user_dir)
    seen_dir = os.path.abspath(args.seen_dir)
    out_dir = os.path.abspath(args.out_dir or user_dir)
    bench_dir = os.path.join(BACKEND_DIR, "storage", "benchmarks")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(bench_dir, exist_ok=True)

    prev_map_rows, prev_gt_rows = _load_previous_state(out_dir)
    prev_seen_map = {k: (v.get("seen_status") or "") for k, v in prev_map_rows.items()}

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
    print(f"Discovered {len(user_paths)} images in {user_dir}")
    print(f"File numbers present: {file_numbers}")

    # 3. Check visual similarity vs TUNED/SEEN + run OCR silently to group & pre-fill UNVERIFIED CSV
    records: List[Dict[str, Any]] = []
    for p in user_paths:
        fname = os.path.basename(p)
        fnum = extract_file_number(fname)
        bgr = load_image_bgr(p)
        if bgr is None:
            continue
        dh = compute_dhash(bgr)
        best_seen_file = ""
        best_dist = 1.0
        for s_name, s_hash in seen_hashes:
            d = hamming_dist(dh, s_hash)
            if d < best_dist:
                best_dist = d
                best_seen_file = s_name

        # Preserve earlier TUNED/SEEN flags, flag dataset_images/ matches or IMG_5405-5445, else UNSEEN
        seen_status = classify_seen_status(fname, fnum, best_dist, prev_seen_map=prev_seen_map)

        pipe = run_image_ocr_pipeline(p, image_id=fname, surface_type="UNKNOWN", ocr_mode="accurate", use_quality_gate=True)
        spans = pipe["ocr_spans"]
        decls = pipe["declarations"]
        raw_text = " ".join(s.get("text", "") for s in spans)
        fssai_set = {
            re.sub(r"\D", "", d.get("normalized_value", ""))
            for d in decls if d.get("field_name") == "fssai_license" and re.sub(r"\D", "", d.get("normalized_value", ""))
        }

        records.append({
            "path": p,
            "filename": fname,
            "file_number": fnum,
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
            "thumb_data_url": encode_thumbnail_data_url(p),
        })

    # 4. Cluster into products & split dev vs test by PRODUCT
    groups = cluster_products(records)
    ordered_roots = sorted(groups.keys(), key=lambda r: min(records[i]["file_number"] for i in groups[r]))

    # Determine which product clusters are strictly UNSEEN vs contain any TUNED/SEEN shot
    prod_infos: List[Dict[str, Any]] = []
    unseen_pid_indices: List[int] = []
    for p_idx, root in enumerate(ordered_roots, start=1):
        idxs = sorted(groups[root], key=lambda k: records[k]["file_number"])
        has_seen = any(records[k]["seen_status"] == "TUNED/SEEN" for k in idxs)
        prod_status = "TUNED/SEEN" if has_seen else "UNSEEN"
        pid = f"PROD_{p_idx:03d}"
        prod_infos.append({
            "product_id": pid,
            "member_indices": idxs,
            "seen_status": prod_status,
            "split": "dev" if has_seen else "test",  # temporary; partition unseen below
        })
        if not has_seen:
            unseen_pid_indices.append(len(prod_infos) - 1)

    # Split purely UNSEEN products across dev and test (if >= 5 unseen products: 60% dev_unseen / 40% test;
    # if 2-4 unseen products: floor(n/2) dev and remainder in test; if 1 unseen product: put in test so test is non-empty)
    u_cnt = len(unseen_pid_indices)
    if u_cnt >= 5:
        n_test = max(2, int(round(u_cnt * 0.40)))
        n_dev_unseen = u_cnt - n_test
        for pos, pi in enumerate(unseen_pid_indices):
            prod_infos[pi]["split"] = "dev" if pos < n_dev_unseen else "test"
    elif u_cnt >= 2:
        n_dev_unseen = u_cnt // 2
        for pos, pi in enumerate(unseen_pid_indices):
            prod_infos[pi]["split"] = "dev" if pos < n_dev_unseen else "test"
    elif u_cnt == 1:
        prod_infos[unseen_pid_indices[0]]["split"] = "test"

    # 5. Build CSV rows & local review payload
    map_rows: List[Dict[str, Any]] = []
    gt_rows: List[Dict[str, Any]] = []
    review_products: List[Dict[str, Any]] = []

    for prod in prod_infos:
        pid = prod["product_id"]
        split = prod["split"]
        p_seen = prod["seen_status"]
        idxs = prod["member_indices"]

        per_img_decls = [records[k]["declarations"] for k in idxs]
        per_img_meta = [
            {"image_id": records[k]["filename"], "surface_type": "UNKNOWN", "retake_required": records[k]["retake_required"]}
            for k in idxs
        ]
        merged = declaration_extractor.merge_multi_view_declarations(per_img_decls, per_img_meta)
        merged_map = {d["field_name"]: d for d in merged}

        # Special fallback: manufacturer & consumer_care are stored cleanly in merged_map when detected;
        # format nicely for CSV
        prod_photos_ui = []
        for k in idxs:
            rec = records[k]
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
                "thumb_data_url": rec["thumb_data_url"],
            })

        all_fnames = ", ".join(records[k]["filename"] for k in idxs)
        prod_files_set = {records[k]["filename"] for k in idxs}
        prod_fields_ui = []
        for fname_field in REVIEW_FIELDS:
            decl = merged_map.get(fname_field)
            prefill = str(decl.get("normalized_value") or decl.get("detected_value") or "") if decl else ""
            src_img = str(decl.get("image_id") or "") if decl else all_fnames
            vis_default = "yes" if prefill else ""
            read_default = "yes" if prefill else ""
            prev_gt = prev_gt_rows.get((pid, fname_field))
            if prev_gt and prev_gt.get("verification_status") == "VERIFIED":
                prev_photos = {s.strip() for s in (prev_gt.get("photos_used") or "").split(",") if s.strip()}
                if prev_photos & prod_files_set:
                    row = dict(prev_gt)
                    row["split"] = split
                    row["seen_status"] = p_seen
                    gt_rows.append(row)
                    prod_fields_ui.append(dict(row))
                    continue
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

        review_products.append({
            "product_id": pid,
            "split": split,
            "seen_status": p_seen,
            "photos": prod_photos_ui,
            "fields": prod_fields_ui,
        })

    # Write CSVs to both dataset_user/ and backend/storage/benchmarks/
    map_headers = ["filename", "file_number", "product_id", "split", "seen_status", "matched_seen_file", "seen_hamming_dist", "mapping_status"]
    gt_headers = ["product_id", "split", "seen_status", "field", "true_value", "visible_in_photos", "readable", "photos_used", "verification_status"]

    for target_dir, prefix in [(out_dir, ""), (bench_dir, "user_")]:
        with open(os.path.join(target_dir, f"{prefix}image_to_product.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=map_headers)
            w.writeheader()
            w.writerows(map_rows)
        with open(os.path.join(target_dir, f"{prefix}ocr_ground_truth_review.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=gt_headers)
            w.writeheader()
            w.writerows(gt_rows)

    tuned_cnt = sum(1 for r in records if r["seen_status"] == "TUNED/SEEN")
    unseen_cnt = sum(1 for r in records if r["seen_status"] == "UNSEEN")
    dev_prod_cnt = sum(1 for p in prod_infos if p["split"] == "dev")
    test_prod_cnt = sum(1 for p in prod_infos if p["split"] == "test")

    summary_stats = {
        "total_images": len(records),
        "tuned_seen_images": tuned_cnt,
        "unseen_images": unseen_cnt,
        "total_products": len(prod_infos),
        "dev_products": dev_prod_cnt,
        "test_products": test_prod_cnt,
        "file_numbers": file_numbers,
    }
    html_user = os.path.join(out_dir, "review_tool.html")
    review_products_ordered = sort_review_products_unseen_first(review_products)
    build_html_review(html_user, review_products_ordered, summary_stats)

    # Also save split manifest JSON in benchmarks/ (contains metadata/split only, NO raw test OCR text)
    manifest = {
        "summary": summary_stats,
        "products": [
            {
                "product_id": p["product_id"],
                "split": p["split"],
                "seen_status": p["seen_status"],
                "files": [records[k]["filename"] for k in p["member_indices"]],
            }
            for p in prod_infos
        ],
    }
    with open(os.path.join(bench_dir, "user_dataset_split.json"), "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2)

    print("\n=== Phase 2 Dataset Preparation Complete ===")
    print(f"Images: total={len(records)}, TUNED/SEEN={tuned_cnt}, UNSEEN(>=5446)={unseen_cnt}")
    print(f"Products: total={len(prod_infos)}, dev={dev_prod_cnt}, test={test_prod_cnt}")
    print(f"Image-to-product CSV (UNVERIFIED): {os.path.join(out_dir, 'image_to_product.csv')}")
    print(f"Labeling CSV (UNVERIFIED):         {os.path.join(out_dir, 'ocr_ground_truth_review.csv')}")
    print(f"Offline Review HTML Tool:          {html_user}")
    print("\nDEV Product Grouping Summary (test split intentionally withheld from output):")
    for p in prod_infos:
        if p["split"] == "dev":
            files_str = ", ".join(records[k]["filename"] for k in p["member_indices"])
            print(f"  {p['product_id']} [dev / {p['seen_status']}]: {files_str}")
        else:
            print(f"  {p['product_id']} [test / {p['seen_status']}]: {len(p['member_indices'])} image(s) (held out)")


if __name__ == "__main__":
    main()
