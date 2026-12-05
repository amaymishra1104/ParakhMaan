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

from evaluate_user_dataset import _split_gt_alternatives, is_scoreable_gt  # noqa: E402
from prepare_user_dataset import FIELD_LABELS, encode_thumbnail_data_url  # noqa: E402

_VALID_QTY_UNITS = {
    "g", "gm", "gms", "gram", "grams",
    "kg", "kgs", "kilogram", "kilograms",
    "ml", "milliliter", "millilitre", "milliliters", "millilitres",
    "l", "ltr", "ltrs", "liter", "litre", "liters", "litres",
    "mg", "mcg", "oz", "ounce", "ounces", "lb", "lbs", "pound", "pounds",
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

    alts = _split_gt_alternatives(val)
    if len(alts) >= 2:
        reasons.append(f"contains {len(alts)} alternatives")

    if vr == "yes" and not is_scoreable_gt(val, field, mode="strict"):
        reasons.append("no usable STRICT tokens (unscoreable)")

    # Multiple dates inside a date field
    if field in ("manufacturing_date", "expiry_date"):
        date_matches = _DATE_TOKEN_RE.findall(val)
        if len(date_matches) >= 2:
            reasons.append(f"contains {len(date_matches)} date values")

    # FSSAI must be 14 digits
    if field == "fssai_license":
        bad_parts = []
        for p in alts:
            digits = re.sub(r"\D", "", p)
            if len(digits) != 14:
                bad_parts.append(f"{len(digits)} digits ({digits or p})")
        if bad_parts:
            reasons.append("FSSAI not 14 digits: " + ", ".join(bad_parts))

    # Net quantity unitless / count ("500", "1N") / implausible magnitude
    if field == "net_quantity":
        for p in alts:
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
        for p in alts:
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
    alternative_cells = 0
    alternative_cells_by_field: Dict[str, int] = {}
    unscoreable_cells = 0
    for row in rows:
        val = (row.get("true_value") or "").strip()
        fld = (row.get("field") or "").strip()
        vr = (row.get("visible_and_readable") or "").strip().lower()
        if val and len(_split_gt_alternatives(val)) >= 2:
            alternative_cells += 1
            alternative_cells_by_field[fld] = alternative_cells_by_field.get(fld, 0) + 1
        if vr == "yes" and not is_scoreable_gt(val, fld, mode="strict"):
            unscoreable_cells += 1
        reasons = inspect_label_row(row)
        if reasons:
            flagged.append(
                {
                    "filename": (row.get("filename") or "").strip(),
                    "field": fld,
                    "visible_and_readable": (row.get("visible_and_readable") or "").strip(),
                    "typed_value": val,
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
        "alternative_cells": alternative_cells,
        "alternative_cells_by_field": alternative_cells_by_field,
        "unscoreable_cells": unscoreable_cells,
        "flagged_cells": len(flagged),
        "flagged_photos": len(by_photo),
        "out_csv": os.path.abspath(out_csv_path),
        "out_html": os.path.abspath(out_html_path),
        "flagged": flagged,
    }


def build_zero_field_contact_sheet(
    gt_csv_path: str,
    user_dir: str,
    out_html_path: str,
    max_side: int = 1800,
) -> Dict[str, Any]:
    """Build offline contact sheet HTML showing every verified photo with 0 visible fields."""
    with open(gt_csv_path, "r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    vis_count: Dict[str, int] = {}
    ver_photos = set()
    for row in rows:
        fn = (row.get("filename") or "").strip()
        if not fn:
            continue
        if (row.get("verification_status") or "").strip().upper() == "VERIFIED":
            ver_photos.add(fn)
        vis_count.setdefault(fn, 0)
        if (row.get("visible_and_readable") or "").strip().lower() == "yes":
            vis_count[fn] += 1

    zero_photos = sorted(fn for fn in ver_photos if vis_count.get(fn, 0) == 0)
    cards: List[str] = []
    for idx, fname in enumerate(zero_photos, start=1):
        stem = os.path.splitext(fname)[0]
        jpg_cand = os.path.join(user_dir, "jpg_for_labeling", f"{stem}.jpg")
        img_src = jpg_cand if os.path.isfile(jpg_cand) else os.path.join(user_dir, fname)
        orig_href = f"./jpg_for_labeling/{stem}.jpg" if os.path.isfile(jpg_cand) else f"./{fname}"
        data_url = encode_thumbnail_data_url(img_src, max_side=max_side, quality=85) if os.path.isfile(img_src) else ""
        img_tag = (
            f'<img src="{data_url}" alt="{html.escape(fname)}" />'
            if data_url
            else f'<div class="missing">Missing file: {html.escape(fname)}</div>'
        )
        cards.append(
            f"""
            <figure class="card">
              <figcaption class="card-head">
                <strong>#{idx} &middot; {html.escape(fname)}</strong>
                <a class="orig-link" href="{html.escape(orig_href)}" target="_blank" rel="noopener">Open original</a>
              </figcaption>
              <div class="photo-box">{img_tag}</div>
            </figure>
            """
        )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>ParakhMaan Zero-Field Photos Contact Sheet ({len(zero_photos)} photos)</title>
<style>
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; }}
  header {{ padding: 16px 24px; background: #1e293b; border-bottom: 1px solid #334155; }}
  h1 {{ margin: 0; font-size: 18px; }}
  .summary {{ font-size: 13px; color: #94a3b8; margin-top: 4px; }}
  main {{ max-width: 1480px; margin: 20px auto; padding: 0 20px 40px; display: grid; grid-template-columns: repeat(auto-fit, minmax(560px, 1fr)); gap: 20px; }}
  .card {{ margin: 0; background: #1e293b; border: 1px solid #334155; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }}
  .card-head {{ padding: 10px 14px; background: #172033; border-bottom: 1px solid #334155; display: flex; justify-content: space-between; align-items: center; gap: 10px; }}
  .orig-link {{ color: #93c5fd; font-size: 12px; text-decoration: none; border: 1px solid #3b82f6; padding: 4px 10px; border-radius: 6px; }}
  .photo-box {{ background: #020617; padding: 10px; text-align: center; flex: 1; display: flex; align-items: center; justify-content: center; }}
  .photo-box img {{ max-width: 100%; max-height: 760px; object-fit: contain; display: block; margin: 0 auto; }}
  .missing {{ padding: 40px 16px; color: #fca5a5; }}
</style>
</head>
<body>
  <header>
    <h1>Photos Marked &ldquo;No Fields Visible&rdquo; ({len(zero_photos)} photos)</h1>
    <div class="summary">Confirm none of these {len(zero_photos)} photos clearly shows MRP, Net Quantity, Dates, Manufacturer, Consumer Care, or FSSAI. Click &ldquo;Open original&rdquo; for full native resolution.</div>
  </header>
  <main>{''.join(cards) or '<p>No zero-field photos found.</p>'}</main>
</body>
</html>
"""
    os.makedirs(os.path.dirname(os.path.abspath(out_html_path)), exist_ok=True)
    with open(out_html_path, "w", encoding="utf-8") as fh:
        fh.write(doc)

    return {
        "zero_field_count": len(zero_photos),
        "zero_field_photos": zero_photos,
        "out_html": os.path.abspath(out_html_path),
    }


def main(argv: Optional[List[str]] = None) -> int:
    default_user_dir = str(REPO_ROOT / "dataset_user")
    parser = argparse.ArgumentParser(description="Build label_review_list.csv and offline HTML sanity + zero-field reports")
    parser.add_argument("--gt-csv", default=os.path.join(default_user_dir, "ocr_ground_truth_corrected.csv"))
    parser.add_argument("--user-dir", default=default_user_dir)
    parser.add_argument("--out-csv", default=os.path.join(default_user_dir, "label_review_list.csv"))
    parser.add_argument("--out-html", default=os.path.join(default_user_dir, "label_review_list.html"))
    parser.add_argument("--zero-field-html", default=os.path.join(default_user_dir, "zero_field_photos.html"))
    args = parser.parse_args(argv)

    res = generate_sanity_report(
        gt_csv_path=args.gt_csv,
        user_dir=args.user_dir,
        out_csv_path=args.out_csv,
        out_html_path=args.out_html,
    )
    zf = build_zero_field_contact_sheet(
        gt_csv_path=args.gt_csv,
        user_dir=args.user_dir,
        out_html_path=args.zero_field_html,
    )
    print(
        f"Scanned {res['total_rows']} rows -> flagged {res['flagged_cells']} cell(s) across {res['flagged_photos']} photo(s); "
        f"alternative_cells={res['alternative_cells']} ({res['alternative_cells_by_field']}); "
        f"unscoreable_cells={res['unscoreable_cells']}"
    )
    print(f"CSV:  {res['out_csv']}")
    print(f"HTML: {res['out_html']}")
    print(f"Zero-field sheet: {zf['out_html']} ({zf['zero_field_count']} photos: {zf['zero_field_photos']})")
    for it in res["flagged"]:
        print(f"  {it['filename']} | {it['field']} | {it['typed_value']!r} | {it['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
