#!/usr/bin/env python
"""Merge teammate-exported per-photo label CSVs and build a spotcheck HTML page.

Keeps only VERIFIED rows, detects and reports conflicts when multiple labelers
disagree on the same (filename, field), writes dataset_user/ocr_ground_truth_corrected.csv,
and builds dataset_user/spotcheck.html showing 10 random verified photos with labels.
"""

from __future__ import annotations

import argparse
import csv
import glob
import html
import os
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
REPO_ROOT = BACKEND_DIR.parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from prepare_user_dataset import (  # noqa: E402
    FIELD_LABELS,
    REVIEW_FIELDS,
    encode_thumbnail_data_url,
)

MERGED_CSV_COLUMNS = [
    "filename",
    "split",
    "seen_status",
    "field",
    "true_value",
    "visible_in_photos",
    "readable",
    "visible_and_readable",
    "verification_status",
    "photo_confirmed_status",
    "labeler_name",
    "source_csv",
    "conflict_flag",
]


def _normalize_yes_no(value: Optional[str]) -> str:
    raw = (value or "").strip().lower()
    if raw in {"yes", "y", "true", "1"}:
        return "yes"
    if raw in {"no", "n", "false", "0"}:
        return "no"
    return ""


def _resolve_visibility(row: Dict[str, str]) -> Tuple[str, str, str]:
    vr = _normalize_yes_no(row.get("visible_and_readable"))
    vis = _normalize_yes_no(row.get("visible_in_photos"))
    read = _normalize_yes_no(row.get("readable"))
    if not vr:
        vr = "yes" if (vis == "yes" and read == "yes") else "no"
    if not vis:
        vis = vr
    if not read:
        read = vr
    return vis, read, vr


def _load_manifest_lookup(manifest_csv_path: Optional[str]) -> Dict[str, Dict[str, str]]:
    if not manifest_csv_path or not os.path.isfile(manifest_csv_path):
        return {}
    lookup: Dict[str, Dict[str, str]] = {}
    with open(manifest_csv_path, "r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            fname = (row.get("filename") or "").strip()
            if fname:
                lookup[fname] = {
                    "split": (row.get("split") or "").strip(),
                    "seen_status": (row.get("seen_status") or "").strip(),
                }
    return lookup


def _resolve_input_csvs(csv_paths: List[str]) -> List[str]:
    resolved: List[str] = []
    seen = set()
    for raw in csv_paths:
        matches = sorted(glob.glob(raw)) if any(ch in raw for ch in "*?[") else [raw]
        for item in matches:
            abspath = os.path.abspath(item)
            if abspath not in seen:
                seen.add(abspath)
                resolved.append(abspath)
    return resolved


def merge_verified_label_csvs(
    csv_paths: List[str],
    out_csv_path: str,
    manifest_csv_path: Optional[str] = None,
    on_conflict: str = "keep_first",
) -> Dict[str, Any]:
    """Merge multiple exported label CSVs keeping only VERIFIED rows.

    Args:
        csv_paths: Paths or globs of teammate-exported CSV files.
        out_csv_path: Output CSV path (e.g. dataset_user/ocr_ground_truth_corrected.csv).
        manifest_csv_path: Optional sample_manifest.csv to fill missing split/seen_status.
        on_conflict: Strategy on differing values: keep_first, keep_last, or unverify.
    """
    if on_conflict not in {"keep_first", "keep_last", "unverify"}:
        raise ValueError(f"Unsupported on_conflict strategy: {on_conflict}")

    resolved_inputs = _resolve_input_csvs(csv_paths)
    manifest_lookup = _load_manifest_lookup(manifest_csv_path)

    total_rows_read = 0
    skipped_unverified = 0
    kept_entries_by_key: Dict[Tuple[str, str], List[Dict[str, str]]] = defaultdict(list)

    for csv_path in resolved_inputs:
        if not os.path.isfile(csv_path):
            raise FileNotFoundError(f"Label CSV not found: {csv_path}")
        source_name = os.path.basename(csv_path)
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                total_rows_read += 1
                status = (row.get("verification_status") or "").strip().upper()
                confirmed_raw = (row.get("photo_confirmed_status") or "").strip().lower()
                if status != "VERIFIED" or confirmed_raw == "unconfirmed":
                    skipped_unverified += 1
                    continue

                filename = (row.get("filename") or "").strip()
                field = (row.get("field") or "").strip()
                if not filename or not field:
                    continue

                vis, read, vr = _resolve_visibility(row)
                true_val = (row.get("true_value") or "").strip()
                if vr == "no":
                    true_val = ""

                manifest_meta = manifest_lookup.get(filename, {})
                split = (row.get("split") or manifest_meta.get("split") or "").strip()
                seen_status = (row.get("seen_status") or manifest_meta.get("seen_status") or "UNSEEN").strip()
                labeler_name = (row.get("labeler_name") or "").strip()

                kept_entries_by_key[(filename, field)].append(
                    {
                        "filename": filename,
                        "split": split,
                        "seen_status": seen_status,
                        "field": field,
                        "true_value": true_val,
                        "visible_in_photos": vis,
                        "readable": read,
                        "visible_and_readable": vr,
                        "verification_status": "VERIFIED",
                        "photo_confirmed_status": "confirmed",
                        "labeler_name": labeler_name,
                        "source_csv": source_name,
                    }
                )

    merged_rows: List[Dict[str, str]] = []
    conflicts: List[Dict[str, Any]] = []
    agreements = 0
    field_order = {name: idx for idx, name in enumerate(REVIEW_FIELDS)}

    sorted_keys = sorted(
        kept_entries_by_key.keys(),
        key=lambda k: (k[0], field_order.get(k[1], 999), k[1]),
    )

    for key in sorted_keys:
        entries = kept_entries_by_key[key]
        signatures = {(e["visible_and_readable"], e["true_value"]) for e in entries}
        has_conflict = len(signatures) > 1

        if len(entries) > 1 and not has_conflict:
            agreements += 1

        if has_conflict:
            conflicts.append(
                {
                    "filename": key[0],
                    "field": key[1],
                    "entries": [
                        {
                            "source_csv": e["source_csv"],
                            "labeler_name": e["labeler_name"],
                            "visible_and_readable": e["visible_and_readable"],
                            "true_value": e["true_value"],
                        }
                        for e in entries
                    ],
                }
            )

        if has_conflict and on_conflict == "keep_last":
            chosen = dict(entries[-1])
        else:
            chosen = dict(entries[0])

        if has_conflict and on_conflict == "unverify":
            chosen["verification_status"] = "UNVERIFIED"
            chosen["photo_confirmed_status"] = "unconfirmed"

        distinct_sources = []
        for e in entries:
            if e["source_csv"] not in distinct_sources:
                distinct_sources.append(e["source_csv"])
        distinct_labelers = []
        for e in entries:
            lbl = e["labeler_name"]
            if lbl and lbl not in distinct_labelers:
                distinct_labelers.append(lbl)

        chosen["source_csv"] = "; ".join(distinct_sources)
        if distinct_labelers and not chosen["labeler_name"]:
            chosen["labeler_name"] = "; ".join(distinct_labelers)
        chosen["conflict_flag"] = "CONFLICT" if has_conflict else ""
        merged_rows.append(chosen)

    os.makedirs(os.path.dirname(os.path.abspath(out_csv_path)), exist_ok=True)
    with open(out_csv_path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MERGED_CSV_COLUMNS)
        writer.writeheader()
        for row in merged_rows:
            writer.writerow({col: row.get(col, "") for col in MERGED_CSV_COLUMNS})

    verified_photos = sorted(
        {r["filename"] for r in merged_rows if r["verification_status"] == "VERIFIED"}
    )
    return {
        "input_files": resolved_inputs,
        "output_csv": os.path.abspath(out_csv_path),
        "total_rows_read": total_rows_read,
        "skipped_unverified": skipped_unverified,
        "merged_rows": len(merged_rows),
        "verified_photos": len(verified_photos),
        "agreements": agreements,
        "conflicts": conflicts,
        "on_conflict": on_conflict,
    }


def build_spotcheck_html(
    gt_csv_path: str,
    user_dir: str,
    out_html_path: str,
    n: int = 10,
    seed: int = 7,
    max_side: int = 1400,
) -> Dict[str, Any]:
    """Generate an offline HTML spotcheck sheet of up to n random verified photos."""
    rows_by_photo: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    if os.path.isfile(gt_csv_path):
        with open(gt_csv_path, "r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                status = (row.get("verification_status") or "").strip().upper()
                fname = (row.get("filename") or "").strip()
                if status == "VERIFIED" and fname:
                    rows_by_photo[fname].append(row)

    verified_photos = sorted(rows_by_photo.keys())
    rng = random.Random(seed)
    sample_count = min(max(0, int(n)), len(verified_photos))
    sampled = rng.sample(verified_photos, sample_count) if sample_count > 0 else []

    cards_html: List[str] = []
    field_order = {name: idx for idx, name in enumerate(REVIEW_FIELDS)}

    for idx, fname in enumerate(sampled, start=1):
        img_path = os.path.join(user_dir, fname)
        data_url = encode_thumbnail_data_url(img_path, max_side=max_side, quality=84) if os.path.isfile(img_path) else ""
        photo_rows = sorted(
            rows_by_photo[fname],
            key=lambda r: field_order.get((r.get("field") or "").strip(), 999),
        )
        labelers = sorted({(r.get("labeler_name") or "").strip() for r in photo_rows if (r.get("labeler_name") or "").strip()})
        splits = sorted({(r.get("split") or "").strip() for r in photo_rows if (r.get("split") or "").strip()})
        has_conflict = any((r.get("conflict_flag") or "").strip() == "CONFLICT" for r in photo_rows)

        table_rows: List[str] = []
        for row in photo_rows:
            field_name = (row.get("field") or "").strip()
            label = FIELD_LABELS.get(field_name, field_name)
            _, _, vr = _resolve_visibility(row)
            val = (row.get("true_value") or "").strip()
            conflict_tag = ' <span class="badge conflict">CONFLICT</span>' if (row.get("conflict_flag") or "").strip() == "CONFLICT" else ""
            vr_badge = '<span class="badge vis">Visible &amp; readable</span>' if vr == "yes" else '<span class="badge hidden">Not visible / unreadable</span>'
            val_html = f"<code>{html.escape(val)}</code>" if val else '<span class="muted">(empty)</span>'
            table_rows.append(
                f"<tr><td>{html.escape(label)}{conflict_tag}</td><td>{vr_badge}</td><td>{val_html}</td></tr>"
            )

        meta_bits = [f"Labeler: {html.escape(', '.join(labelers) or '(unspecified)')}"]
        if splits:
            meta_bits.append(f"Split: {html.escape(', '.join(splits))}")
        if has_conflict:
            meta_bits.append("Has conflict flag")

        img_block = (
            f'<img src="{data_url}" alt="{html.escape(fname)}" />'
            if data_url
            else f'<div class="missing">Missing image file: {html.escape(fname)}</div>'
        )
        cards_html.append(
            f"""
            <article class="card">
              <div class="card-head">
                <div>
                  <strong>#{idx} &middot; {html.escape(fname)}</strong>
                  <span class="meta"> &mdash; {' | '.join(meta_bits)}</span>
                </div>
                <a class="orig-link" href="./{html.escape(fname)}" target="_blank" rel="noopener">Open original</a>
              </div>
              <div class="card-body">
                <div class="photo-box">{img_block}</div>
                <div class="table-box">
                  <table>
                    <thead><tr><th>Field</th><th>Status</th><th>Verified Value</th></tr></thead>
                    <tbody>{''.join(table_rows)}</tbody>
                  </table>
                </div>
              </div>
            </article>
            """
        )

    if not cards_html:
        cards_html.append(
            f"""
            <div class="empty-state">
              <h2>No verified photos found yet</h2>
              <p>Checked: <code>{html.escape(os.path.basename(gt_csv_path))}</code> (0 VERIFIED rows).</p>
              <p>Once teammates export their CSVs from <code>review_tool.html</code>, run:</p>
              <pre>python backend/scripts/merge_label_csvs.py partA.csv partB.csv</pre>
            </div>
            """
        )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>ParakhMaan Label Spotcheck ({sample_count} of {len(verified_photos)} verified photos)</title>
<style>
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; }}
  header {{ padding: 16px 24px; background: #1e293b; border-bottom: 1px solid #334155; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }}
  h1 {{ margin: 0; font-size: 18px; }}
  .summary {{ font-size: 13px; color: #94a3b8; }}
  main {{ max-width: 1360px; margin: 20px auto; padding: 0 20px 40px; display: flex; flex-direction: column; gap: 18px; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; overflow: hidden; }}
  .card-head {{ padding: 10px 16px; background: #172033; border-bottom: 1px solid #334155; display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }}
  .meta {{ font-size: 12px; color: #94a3b8; }}
  .orig-link {{ color: #93c5fd; font-size: 12px; text-decoration: none; border: 1px solid #3b82f6; padding: 4px 10px; border-radius: 6px; }}
  .card-body {{ display: grid; grid-template-columns: minmax(280px, 1.1fr) 1fr; gap: 16px; padding: 14px 16px; align-items: start; }}
  @media (max-width: 860px) {{ .card-body {{ grid-template-columns: 1fr; }} }}
  .photo-box {{ background: #020617; border: 1px solid #334155; border-radius: 8px; padding: 8px; text-align: center; }}
  .photo-box img {{ max-width: 100%; max-height: 520px; object-fit: contain; display: block; margin: 0 auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 7px 10px; border-bottom: 1px solid #334155; vertical-align: top; }}
  th {{ color: #94a3b8; font-weight: 600; font-size: 12px; text-transform: uppercase; }}
  .badge {{ display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 11px; font-weight: 600; }}
  .badge.vis {{ background: #064e3b; color: #6ee7b7; }}
  .badge.hidden {{ background: #334155; color: #cbd5e1; }}
  .badge.conflict {{ background: #7f1d1d; color: #fecaca; margin-left: 6px; }}
  .muted {{ color: #64748b; font-style: italic; }}
  code {{ background: #0f172a; padding: 2px 6px; border-radius: 4px; font-family: ui-monospace, monospace; color: #f8fafc; }}
  .empty-state {{ background: #1e293b; border: 1px dashed #475569; border-radius: 10px; padding: 28px; text-align: center; color: #cbd5e1; }}
  .empty-state pre {{ background: #020617; padding: 10px 14px; border-radius: 6px; display: inline-block; color: #93c5fd; }}
  .missing {{ padding: 40px 16px; color: #fca5a5; }}
</style>
</head>
<body>
  <header>
    <div>
      <h1>ParakhMaan Verified Label Spotcheck</h1>
      <div class="summary">Source: {html.escape(os.path.basename(gt_csv_path))} &middot; Verified photos available: {len(verified_photos)} &middot; Showing: {sample_count} (seed={seed})</div>
    </div>
  </header>
  <main>
    {''.join(cards_html)}
  </main>
</body>
</html>
"""
    os.makedirs(os.path.dirname(os.path.abspath(out_html_path)), exist_ok=True)
    with open(out_html_path, "w", encoding="utf-8") as handle:
        handle.write(doc)

    return {
        "output_html": os.path.abspath(out_html_path),
        "verified_photos": len(verified_photos),
        "sampled_photos": sampled,
        "seed": seed,
    }


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    default_user_dir = str(REPO_ROOT / "dataset_user")
    parser = argparse.ArgumentParser(
        description="Merge teammate-exported VERIFIED label CSVs and generate spotcheck.html"
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        help="Input CSV files or globs exported from review_tool.html",
    )
    parser.add_argument(
        "--out",
        default=os.path.join(default_user_dir, "ocr_ground_truth_corrected.csv"),
        help="Output merged CSV path",
    )
    parser.add_argument(
        "--manifest",
        default=os.path.join(default_user_dir, "sample_manifest.csv"),
        help="Optional sample_manifest.csv path",
    )
    parser.add_argument(
        "--user-dir",
        default=default_user_dir,
        help="Directory containing source images and GT CSV",
    )
    parser.add_argument(
        "--spotcheck-html",
        default=os.path.join(default_user_dir, "spotcheck.html"),
        help="Output HTML path for 10 random verified photo spotcheck",
    )
    parser.add_argument(
        "--spotcheck-only",
        action="store_true",
        help="Skip CSV merging and build spotcheck.html from --out (or ocr_ground_truth_review.csv fallback)",
    )
    parser.add_argument("--n", type=int, default=10, help="Number of random verified photos in spotcheck.html")
    parser.add_argument("--seed", type=int, default=7, help="Random seed for spotcheck sampling")
    parser.add_argument(
        "--on-conflict",
        choices=["keep_first", "keep_last", "unverify"],
        default="keep_first",
        help="How to resolve differing VERIFIED entries for the same (filename, field)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    if not args.spotcheck_only:
        if not args.inputs:
            print("ERROR: Provide one or more exported CSV paths (or pass --spotcheck-only).", file=sys.stderr)
            return 2
        summary = merge_verified_label_csvs(
            csv_paths=args.inputs,
            out_csv_path=args.out,
            manifest_csv_path=args.manifest,
            on_conflict=args.on_conflict,
        )
        print(
            f"Merged {len(summary['input_files'])} CSV(s): "
            f"read={summary['total_rows_read']} skipped_unverified={summary['skipped_unverified']} "
            f"merged_rows={summary['merged_rows']} verified_photos={summary['verified_photos']} "
            f"agreements={summary['agreements']} conflicts={len(summary['conflicts'])}"
        )
        for conflict in summary["conflicts"]:
            print(f"  CONFLICT {conflict['filename']} :: {conflict['field']}")
            for entry in conflict["entries"]:
                print(
                    f"    - [{entry['source_csv']}] labeler={entry['labeler_name'] or '(none)'} "
                    f"vis={entry['visible_and_readable']} val={entry['true_value']!r}"
                )
        gt_for_spotcheck = args.out
    else:
        gt_for_spotcheck = args.out
        if not os.path.isfile(gt_for_spotcheck):
            fallback = os.path.join(args.user_dir, "ocr_ground_truth_review.csv")
            if os.path.isfile(fallback):
                gt_for_spotcheck = fallback

    spot = build_spotcheck_html(
        gt_csv_path=gt_for_spotcheck,
        user_dir=args.user_dir,
        out_html_path=args.spotcheck_html,
        n=args.n,
        seed=args.seed,
    )
    print(
        f"Wrote {spot['output_html']} "
        f"(showing {len(spot['sampled_photos'])} of {spot['verified_photos']} verified photos)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
