#!/usr/bin/env python
"""Generate label sanity report CSV and offline HTML review page (never modifies labels)."""

from __future__ import annotations

import argparse
import csv
import html
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
REPO_ROOT = BACKEND_DIR.parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from prepare_user_dataset import FIELD_LABELS, encode_thumbnail_data_url  # noqa: E402

_VALID_QTY_UNITS = {
    "g", "gm", "gms", "gram", "grams",
    "kg", "kgs", "kilogram", "kilograms",
    "ml", "milliliter", "millilitre", "milliliters", "millilitres",
    "l", "ltr", "ltrs", "liter", "litre", "liters", "litres",
    "mg", "mcg", "oz",
}

_DATE_TOKEN_RE = re.compile(
    r"(?:\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b\d{1,2}[/-]\d{4}\b|\b\d{1,2}[a-z]{3}\d{2,4}\b|\b[a-z]{3}\s*\d{2,4}\b)",
    re.IGNORECASE,
)


def inspect_label_row(row: Dict[str, str]) -> List[str]:
    """Return a list of sanity warning reasons for one GT row (empty list if clean)."""
    reasons: List[str] = []
    field = (row.get("field") or "").strip()
    val = (row.get("true_value") or "").strip()
    vr = (row.get("visible_and_readable") or "").strip().lower()

    if vr == "yes" and not val:
        reasons.append("visible=yes but typed value is empty")
    if vr == "no" and val:
        reasons.append("visible=no but typed value is non-empty")

    if not val:
        return reasons

    # Multi-value / slash-separated alternatives (or manufacturer joined with '/')
    if " / " in val:
        reasons.append('contains multiple values joined by " / "')
    elif field == "manufacturer" and "/" in val:
        reasons.append('contains "/" separator (possible multiple entities)')

    # Multiple dates inside a date field
    if field in ("manufacturing_date", "expiry_date"):
        date_matches = _DATE_TOKEN_RE.findall(val)
        if len(date_matches) >= 2:
            reasons.append(f"contains {len(date_matches)} date values")

    # FSSAI must be 14 digits
    if field == "fssai_license":
        parts = [p.strip() for p in val.split(" / ")] if " / " in val else [val]
        bad_parts = []
        for p in parts:
            digits = re.sub(r"\D", "", p)
            if len(digits) != 14:
                bad_parts.append(f"{len(digits)} digits ({digits or p})")
        if bad_parts:
            reasons.append("FSSAI not 14 digits: " + ", ".join(bad_parts))

    # Net quantity unitless / count ("500", "1N") / implausible magnitude
    if field == "net_quantity":
        parts = [p.strip() for p in val.split(" / ")] if " / " in val else [val]
        for p in parts:
            m = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([a-zA-Z]*)\s*$", p)
            if not m:
                if not re.search(r"[0-9]", p):
                    reasons.append(f"net_quantity missing numeric value: {p!r}")
                continue
            num = float(m.group(1))
            unit = (m.group(2) or "").lower()
            if not unit:
                reasons.append(f"net_quantity missing unit ({p!r})")
            elif unit == "n" or unit not in _VALID_QTY_UNITS:
                reasons.append(f"net_quantity uses count/non-mass/vol unit ({p!r})")
            if num <= 0 or num > 25000:
                reasons.append(f"net_quantity magnitude looks implausible ({p!r})")

    # MRP plausibility
    if field == "mrp":
        parts = [p.strip() for p in val.split(" / ")] if " / " in val else [val]
        for p in parts:
            cleaned = re.sub(r"(?:rs\.?|inr|₹|\$)", "", p, flags=re.IGNORECASE).strip()
            nums = re.findall(r"[0-9]+(?:\.[0-9]+)?", cleaned)
            if not nums:
                reasons.append(f"MRP missing numeric value: {p!r}")
            else:
                num = float(nums[0])
                if num <= 0 or num > 20000:
                    reasons.append(f"MRP looks implausible ({p!r})")

    return reasons


def generate_sanity_report(
    gt_csv_path: str,
    user_dir: str,
    out_csv_path: str,
    out_html_path: str,
    max_side: int = 1400,
) -> Dict[str, Any]:
    """Read GT CSV without modifying it; write label_review_list.csv and offline HTML."""
    with open(gt_csv_path, "r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    flagged: List[Dict[str, str]] = []
    for row in rows:
        reasons = inspect_label_row(row)
        if reasons:
            flagged.append(
                {
                    "filename": (row.get("filename") or "").strip(),
                    "field": (row.get("field") or "").strip(),
                    "visible_and_readable": (row.get("visible_and_readable") or "").strip(),
                    "typed_value": (row.get("true_value") or "").strip(),
                    "reason": "; ".join(reasons),
                }
            )

    os.makedirs(os.path.dirname(os.path.abspath(out_csv_path)), exist_ok=True)
    cols = ["filename", "field", "visible_and_readable", "typed_value", "reason"]
    with open(out_csv_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=cols)
        writer.writeheader()
        writer.writerows(flagged)

    # Group cards by photo so each photo appears once with all its flagged rows
    by_photo: Dict[str, List[Dict[str, str]]] = {}
    for item in flagged:
        by_photo.setdefault(item["filename"], []).append(item)

    cards_html: List[str] = []
    for idx, fname in enumerate(sorted(by_photo.keys()), start=1):
        items = by_photo[fname]
        stem = os.path.splitext(fname)[0]
        jpg_cand = os.path.join(user_dir, "jpg_for_labeling", f"{stem}.jpg")
        img_src_path = jpg_cand if os.path.isfile(jpg_cand) else os.path.join(user_dir, fname)
        orig_href = f"./jpg_for_labeling/{stem}.jpg" if os.path.isfile(jpg_cand) else f"./{fname}"
        data_url = encode_thumbnail_data_url(img_src_path, max_side=max_side, quality=84) if os.path.isfile(img_src_path) else ""

        rows_html = "".join(
            f"<tr>"
            f"<td><b>{html.escape(FIELD_LABELS.get(it['field'], it['field']))}</b><br><span class='muted'>{html.escape(it['field'])}</span></td>"
            f"<td><code>{html.escape(it['typed_value']) or '(empty)'}</code></td>"
            f"<td class='reason'>{html.escape(it['reason'])}</td>"
            f"</tr>"
            for it in items
        )
        img_tag = (
            f'<img src="{data_url}" alt="{html.escape(fname)}" />'
            if data_url
            else f'<div class="missing">Missing image: {html.escape(fname)}</div>'
        )
        cards_html.append(
            f"""
            <article class="card">
              <div class="card-head">
                <strong>#{idx} &middot; {html.escape(fname)} ({len(items)} flagged cell(s))</strong>
                <a class="orig-link" href="{html.escape(orig_href)}" target="_blank" rel="noopener">Open original</a>
              </div>
              <div class="card-body">
                <div class="photo-box">{img_tag}</div>
                <div class="table-box">
                  <table>
                    <thead><tr><th>Field</th><th>Typed Value</th><th>Reason to Recheck</th></tr></thead>
                    <tbody>{rows_html}</tbody>
                  </table>
                </div>
              </div>
            </article>
            """
        )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>ParakhMaan Label Sanity Review ({len(flagged)} cells across {len(by_photo)} photos)</title>
<style>
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; }}
  header {{ padding: 16px 24px; background: #1e293b; border-bottom: 1px solid #334155; }}
  h1 {{ margin: 0; font-size: 18px; }}
  .summary {{ font-size: 13px; color: #94a3b8; margin-top: 4px; }}
  main {{ max-width: 1380px; margin: 20px auto; padding: 0 20px 40px; display: flex; flex-direction: column; gap: 18px; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; overflow: hidden; }}
  .card-head {{ padding: 10px 16px; background: #172033; border-bottom: 1px solid #334155; display: flex; justify-content: space-between; align-items: center; gap: 10px; }}
  .orig-link {{ color: #93c5fd; font-size: 12px; text-decoration: none; border: 1px solid #3b82f6; padding: 4px 10px; border-radius: 6px; }}
  .card-body {{ display: grid; grid-template-columns: minmax(280px, 1.05fr) 1.1fr; gap: 16px; padding: 14px 16px; align-items: start; }}
  @media (max-width: 860px) {{ .card-body {{ grid-template-columns: 1fr; }} }}
  .photo-box {{ background: #020617; border: 1px solid #334155; border-radius: 8px; padding: 8px; text-align: center; }}
  .photo-box img {{ max-width: 100%; max-height: 520px; object-fit: contain; display: block; margin: 0 auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #334155; vertical-align: top; }}
  th {{ color: #94a3b8; font-weight: 600; font-size: 12px; text-transform: uppercase; }}
  code {{ background: #0f172a; padding: 2px 6px; border-radius: 4px; color: #f8fafc; word-break: break-word; }}
  .reason {{ color: #fcd34d; }}
  .muted {{ color: #94a3b8; font-size: 11px; }}
  .missing {{ padding: 40px 16px; color: #fca5a5; }}
</style>
</head>
<body>
  <header>
    <h1>ParakhMaan Label Sanity Review List (No labels modified)</h1>
    <div class="summary">Source: {html.escape(os.path.basename(gt_csv_path))} &middot; Flagged cells: {len(flagged)} across {len(by_photo)} photo(s)</div>
  </header>
  <main>{''.join(cards_html) or '<p>No suspicious rows detected.</p>'}</main>
</body>
</html>
"""
    os.makedirs(os.path.dirname(os.path.abspath(out_html_path)), exist_ok=True)
    with open(out_html_path, "w", encoding="utf-8") as fh:
        fh.write(doc)

    return {
        "total_rows": len(rows),
        "flagged_cells": len(flagged),
        "flagged_photos": len(by_photo),
        "out_csv": os.path.abspath(out_csv_path),
        "out_html": os.path.abspath(out_html_path),
        "flagged": flagged,
    }


def main(argv: Optional[List[str]] = None) -> int:
    default_user_dir = str(REPO_ROOT / "dataset_user")
    parser = argparse.ArgumentParser(description="Build label_review_list.csv and offline HTML sanity report")
    parser.add_argument("--gt-csv", default=os.path.join(default_user_dir, "ocr_ground_truth_corrected.csv"))
    parser.add_argument("--user-dir", default=default_user_dir)
    parser.add_argument("--out-csv", default=os.path.join(default_user_dir, "label_review_list.csv"))
    parser.add_argument("--out-html", default=os.path.join(default_user_dir, "label_review_list.html"))
    args = parser.parse_args(argv)

    res = generate_sanity_report(
        gt_csv_path=args.gt_csv,
        user_dir=args.user_dir,
        out_csv_path=args.out_csv,
        out_html_path=args.out_html,
    )
    print(f"Scanned {res['total_rows']} rows -> flagged {res['flagged_cells']} cell(s) across {res['flagged_photos']} photo(s)")
    print(f"CSV:  {res['out_csv']}")
    print(f"HTML: {res['out_html']}")
    for it in res["flagged"]:
        print(f"  {it['filename']} | {it['field']} | {it['typed_value']!r} | {it['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
