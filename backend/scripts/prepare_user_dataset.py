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
  for (const prod of PRODUCTS) {{
    if (filter === "dev" && prod.split !== "dev") continue;
    if (filter === "test" && prod.split !== "test") continue;
    if (filter === "single" && prod.photos.length !== 1) continue;

    const card = document.createElement("div");
    card.className = "card";
    const allVerified = prod.fields.every(f => f.verification_status === "VERIFIED");
    const isSingle = prod.photos.length === 1;
    const targetOpts = allPids.filter(id => id !== prod.product_id)
      .map(id => `<option value="${{id}}">${{id}}</option>`).join("");

    let thumbsHtml = "";
    for (const ph of prod.photos) {{
      thumbsHtml += `
        <div class="thumb-box">
          <img src="${{ph.thumb_data_url}}" alt="${{ph.filename}}" onclick="openModal(this.src)" />
          <div class="thumb-meta">
            <span class="thumb-name">${{ph.filename}}</span>
            <span>${{ph.seen_status}}${{ph.sharpness_score !== null && ph.sharpness_score !== undefined ? " • sharp=" + ph.sharpness_score : ""}}</span>
            ${{ph.retake_required ? '<span class="retake-pill">RETAKE_FLAG</span>' : ''}}
            <div style="display:flex;gap:4px;margin-top:4px;flex-wrap:wrap;">
              <select style="font-size:10px;padding:2px 4px;flex:1;" onchange="if(this.value) movePhoto('${{ph.filename}}','${{prod.product_id}}',this.value)">
                <option value="">Move to...</option>
                ${{targetOpts}}
              </select>
              <button type="button" style="font-size:10px;padding:2px 6px;" title="Split this photo out into a new product group"
                onclick="splitPhoto('${{ph.filename}}','${{prod.product_id}}')">Split</button>
            </div>
          </div>
        </div>`;
    }}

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

    card.innerHTML = `
      <div class="card-head">
        <div class="badges">
          <b>${{prod.product_id}}</b>
          <span class="badge ${{prod.split === 'dev' ? 'b-dev' : 'b-test'}}">${{prod.split.toUpperCase()}}</span>
          <span class="badge ${{prod.seen_status === 'TUNED/SEEN' ? 'b-seen' : 'b-unseen'}}">${{prod.seen_status}}</span>
          <span class="badge ${{allVerified ? 'b-verified' : 'b-unverified'}}">${{allVerified ? 'VERIFIED' : 'UNVERIFIED'}}</span>
          ${{isSingle ? '<span class="badge b-unverified">SINGLE PHOTO (1)</span>' : `<span style="font-size:11px;color:#4b5563;">${{prod.photos.length}} photos</span>`}}
        </div>
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
          <input type="text" id="rename_${{prod.product_id}}" value="${{prod.product_id}}" style="width:110px;padding:4px 6px;font-size:11px;" />
          <button type="button" class="secondary" onclick="renameProduct('${{prod.product_id}}', document.getElementById('rename_${{prod.product_id}}').value)">Rename ID</button>
          <select id="merge_${{prod.product_id}}" style="font-size:11px;padding:5px 6px;">
            <option value="">Merge into...</option>
            ${{targetOpts}}
          </select>
          <button type="button" class="secondary" onclick="mergeProducts('${{prod.product_id}}', document.getElementById('merge_${{prod.product_id}}').value)">Merge</button>
          <button type="button" class="secondary" onclick="verifyProduct('${{prod.product_id}}')">Mark Product Verified</button>
        </div>
      </div>
      <div class="card-body">
        <div class="thumbs">${{thumbsHtml}}</div>
        <div>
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
  const allNames = tgt.photos.map(ph => ph.filename).join(", ");
  for (const f of tgt.fields) f.photos_used = allNames;
  PRODUCTS.splice(srcIdx, 1);
  renderProducts();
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
  for (const f of tgt.fields) f.photos_used = tgt.photos.map(x => x.filename).join(", ");
  for (const f of src.fields) f.photos_used = src.photos.map(x => x.filename).join(", ");
  if (src.photos.length === 0) {{
    const sIdx = PRODUCTS.findIndex(x => x.product_id === srcPid);
    if (sIdx >= 0) PRODUCTS.splice(sIdx, 1);
  }}
  renderProducts();
}};

let _splitSeq = 1;
window.splitPhoto = (fname, srcPid) => {{
  const src = PRODUCTS.find(x => x.product_id === srcPid);
  if (!src || src.photos.length <= 1) {{
    alert("Cannot split the only photo in a product; use Rename ID or Move instead.");
    return;
  }}
  const pIdx = src.photos.findIndex(x => x.filename === fname);
  if (pIdx < 0) return;
  let newPid = srcPid + "_S" + (_splitSeq++);
  while (PRODUCTS.some(x => x.product_id === newPid)) newPid = srcPid + "_S" + (_splitSeq++);
  const [ph] = src.photos.splice(pIdx, 1);
  ph.product_id = newPid;
  ph.mapping_status = "VERIFIED";
  for (const f of src.fields) f.photos_used = src.photos.map(x => x.filename).join(", ");
  const newFields = src.fields.map(f => ({{
    product_id: newPid,
    split: src.split,
    seen_status: src.seen_status,
    field: f.field,
    true_value: "",
    visible_in_photos: "",
    readable: "",
    photos_used: fname,
    verification_status: "UNVERIFIED",
  }}));
  const srcPos = PRODUCTS.findIndex(x => x.product_id === srcPid);
  PRODUCTS.splice(srcPos + 1, 0, {{
    product_id: newPid,
    split: src.split,
    seen_status: src.seen_status,
    photos: [ph],
    fields: newFields,
  }});
  renderProducts();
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


def select_random_sample(
    unseen_products: List[Dict[str, Any]],
    sample_total: int = 16,
    sample_dev: int = 5,
    sample_test: int = 11,
    seed: int = 7,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Deterministically draw `sample_total` UNSEEN products with fixed seed (dev + test)."""
    ordered = sorted(unseen_products, key=lambda p: p["product_id"])
    k = min(sample_total, len(ordered))
    rng = random.Random(seed)
    picked = rng.sample(ordered, k) if k > 0 else []
    n_dev = min(sample_dev, len(picked))
    n_test = min(sample_test, max(0, len(picked) - n_dev))

    dev_ids = {p["product_id"] for p in picked[:n_dev]}
    test_ids = {p["product_id"] for p in picked[n_dev:n_dev + n_test]}

    for p in ordered:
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
    return picked[:n_dev], picked[n_dev:n_dev + n_test]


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
    return {
        "path": p,
        "filename": fname,
        "file_number": fnum,
        "seen_status": entry["seen_status"],
        "matched_seen_file": entry.get("matched_seen_file", ""),
        "seen_hamming_dist": float(entry.get("seen_hamming_dist", 1.0)),
        "dhash": np.array(entry["dhash"], dtype=bool),
        "hsv_hist": np.array(entry["hsv_hist"], dtype=np.float32),
        "distinctive_tokens": list(entry.get("distinctive_tokens", [])),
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
            rec["seen_status"] = classify_seen_status(fname, fnum, rec["seen_hamming_dist"], prev_seen_map=prev_seen_map)
            idx = len(records_all)
            records_all.append(rec)
            cluster_pool_indices.append(idx)
            cached_hits += 1
            continue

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
    groups = cluster_products(pool_recs)
    ordered_roots = sorted(groups.keys(), key=lambda r: min(pool_recs[i]["file_number"] for i in groups[r]))

    unseen_prod_infos: List[Dict[str, Any]] = []
    next_num = max_seen_num + 1
    for root in ordered_roots:
        global_idxs = sorted((cluster_pool_indices[i] for i in groups[root]), key=lambda k: records_all[k]["file_number"])
        has_seen = any(records_all[k]["seen_status"] == "TUNED/SEEN" for k in global_idxs)
        prod_status = "TUNED/SEEN" if has_seen else "UNSEEN"
        pid = f"PROD_{next_num:03d}"
        next_num += 1
        p_info = {
            "product_id": pid,
            "member_indices": global_idxs,
            "seen_status": prod_status,
            "split": "dev" if has_seen else "pool",
            "sample_role": "tuned_seen" if has_seen else "unsampled_pool",
        }
        prod_infos.append(p_info)
        if prod_status == "UNSEEN":
            unseen_prod_infos.append(p_info)

    print(f"Clustering complete: total_products={len(prod_infos)}, new_or_unseen_clusters={len(unseen_prod_infos)}", flush=True)

    # 4b. Fixed-seed random draw: 16 UNSEEN products -> 5 dev / 11 test
    dev_sample_prods, test_sample_prods = select_random_sample(
        unseen_prod_infos,
        sample_total=args.sample_unseen,
        sample_dev=args.sample_dev,
        sample_test=args.sample_test,
        seed=args.seed,
    )
    sampled_prods = dev_sample_prods + test_sample_prods
    sampled_pid_set = {p["product_id"] for p in sampled_prods}

    # Upgrade sampled DEV products to accurate OCR pre-fills (never inspect/run accurate on TEST sample)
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

    # 5. Build CSV rows, sample_manifest.csv, & offline sample review HTML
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

        # Preserve prior GT for skipped TUNED/SEEN products without re-OCR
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
                    "thumb_data_url": encode_thumbnail_data_url(rec["path"]),
                })

        all_fnames = ", ".join(records_all[k]["filename"] for k in idxs)
        if in_sample:
            manifest_rows.append({
                "product_id": pid,
                "split": split,
                "sample_role": role,
                "seen_status": p_seen,
                "photo_count": len(idxs),
                "single_photo_flag": "YES" if len(idxs) == 1 else "NO",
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

            # For TEST split: leave all fields completely BLANK so labeling comes strictly from photos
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
            review_products.append({
                "product_id": pid,
                "split": split,
                "seen_status": p_seen,
                "photos": prod_photos_ui,
                "fields": prod_fields_ui,
            })

    map_headers = ["filename", "file_number", "product_id", "split", "seen_status", "matched_seen_file", "seen_hamming_dist", "mapping_status"]
    gt_headers = ["product_id", "split", "seen_status", "field", "true_value", "visible_in_photos", "readable", "photos_used", "verification_status"]
    manifest_headers = ["product_id", "split", "sample_role", "seen_status", "photo_count", "single_photo_flag", "filenames"]
    manifest_rows.sort(key=lambda r: (0 if r["split"] == "dev" else 1, r["product_id"]))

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
    review_products_ordered = sorted(review_products, key=lambda p: (0 if p["split"] == "dev" else 1, p["product_id"]))
    build_html_review(html_user, review_products_ordered, summary_stats)

    split_manifest = {
        "summary": summary_stats,
        "sample_manifest": manifest_rows,
        "products": [
            {
                "product_id": p["product_id"],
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

    print("\n=== Phase 2 Dataset Preparation Complete ===")
    print(f"Images: total={len(records_all)}, TUNED/SEEN={tuned_cnt}, UNSEEN={unseen_cnt}")
    print(f"Products: total={len(prod_infos)}, UNSEEN_clusters={len(unseen_prod_infos)}, sampled={len(manifest_rows)} (dev={len(dev_sample_prods)}, test={len(test_sample_prods)}, seed={args.seed})")
    print(f"Sample Manifest CSV:               {os.path.join(out_dir, 'sample_manifest.csv')}")
    print(f"Image-to-product CSV (UNVERIFIED): {os.path.join(out_dir, 'image_to_product.csv')}")
    print(f"Labeling CSV (UNVERIFIED):         {os.path.join(out_dir, 'ocr_ground_truth_review.csv')}")
    print(f"Offline Review HTML Tool:          {html_user}")
    print(f"\nRandom Sample Manifest (seed={args.seed}, {len(dev_sample_prods)} dev / {len(test_sample_prods)} test):")
    for m in manifest_rows:
        flag_txt = " [SINGLE PHOTO FLAG]" if m["single_photo_flag"] == "YES" else ""
        print(f"  {m['product_id']} [{m['split'].upper()}] photos={m['photo_count']}{flag_txt}: {m['filenames']}")


if __name__ == "__main__":
    main()
