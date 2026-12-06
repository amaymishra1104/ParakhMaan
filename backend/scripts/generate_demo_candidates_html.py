"""Generate dataset_user/demo_candidates.html for visual demo inspection.

Uses ONLY saved offline OCR spans and saved before-fix baselines:
  - Tuning photos (IMG_5415, 5434, 5408, 5420, 5423):
      spans in `backend/storage/benchmarks/raw_ocr_dump_41.json`
      before-fix baseline in `backend/storage/benchmarks/user_seen_before_extractions.json`
  - Test photos (IMG_5470, 5465, 5477, 5577):
      spans & before-fix `baseline_declarations` in `backend/storage/benchmarks/user_test_accurate_spans.json`

Runs `declaration_extractor.extract_from_spans(spans)` offline (zero OCR calls),
highlights every field whose extracted value changed vs before the fixes,
and embeds large photo previews beside the extracted declarations.
"""

import base64
import html as html_mod
import json
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

import cv2

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SCRIPT_DIR)
REPO_ROOT = os.path.dirname(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)
sys.path.insert(0, SCRIPT_DIR)

from app.services.declaration_service import declaration_extractor
from app.services.image_io import load_image_bgr
import evaluate_user_dataset as ev


CANDIDATES: List[Tuple[str, str]] = [
    ("IMG_5415", "TUNING"),
    ("IMG_5434", "TUNING"),
    ("IMG_5408", "TUNING"),
    ("IMG_5420", "TUNING"),
    ("IMG_5423", "TUNING"),
    ("IMG_5470", "TEST"),
    ("IMG_5465", "TEST"),
    ("IMG_5477", "TEST"),
    ("IMG_5577", "TEST"),
]


def _to_pred_map(declarations: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    pred_map: Dict[str, Dict[str, Any]] = {}
    for d in declarations or []:
        fld = d.get("field_name")
        if fld not in ev.EVAL_FIELDS:
            continue
        if fld not in pred_map or float(d.get("confidence", 0.0)) > float(pred_map[fld].get("confidence", 0.0)):
            pred_map[fld] = d
    return pred_map


def _encode_large_preview(img_path: str, max_dim: int = 1000) -> str:
    img = load_image_bgr(img_path)
    if img is None:
        return ""
    h, w = img.shape[:2]
    scale = min(1.0, float(max_dim) / float(max(h, w, 1)))
    if scale < 1.0:
        img = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    if not ok:
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


def main() -> int:
    dump41_path = os.path.join(BACKEND_DIR, "storage", "benchmarks", "raw_ocr_dump_41.json")
    seen_before_path = os.path.join(BACKEND_DIR, "storage", "benchmarks", "user_seen_before_extractions.json")
    test_spans_path = os.path.join(BACKEND_DIR, "storage", "benchmarks", "user_test_accurate_spans.json")
    out_html = os.path.join(REPO_ROOT, "dataset_user", "demo_candidates.html")

    with open(dump41_path, "r", encoding="utf-8") as f:
        dump41 = json.load(f)
    with open(seen_before_path, "r", encoding="utf-8") as f:
        seen_before = json.load(f)
    with open(test_spans_path, "r", encoding="utf-8") as f:
        test_spans = json.load(f)["photos"]

    cards_html: List[str] = []
    total_changed = 0

    for stem, split_kind in CANDIDATES:
        if split_kind == "TUNING":
            key = f"{stem}.jpg"
            spans = dump41[key].get("spans", [])
            before_map = seen_before.get(key, {})
            img_candidates = [
                os.path.join(REPO_ROOT, "dataset_images", f"{stem}.jpg"),
                os.path.join(REPO_ROOT, "dataset_user", f"{stem}.HEIC"),
            ]
            split_badge = '<span class="badge badge-tuning">TUNING / SEEN PHOTO</span>'
            span_source_note = "Saved tuning OCR spans (raw_ocr_dump_41.json)"
        else:
            key = f"{stem}.HEIC"
            rec = test_spans[key]
            spans = rec.get("ocr_spans", [])
            before_map = {
                fld: {"normalized_value": d.get("normalized_value")}
                for fld, d in _to_pred_map(rec.get("baseline_declarations", [])).items()
            }
            img_candidates = [
                os.path.join(REPO_ROOT, "dataset_user", f"{stem}.HEIC"),
            ]
            split_badge = '<span class="badge badge-test">TEST PHOTO (Post-Hoc After Fixes)</span>'
            span_source_note = "Saved test accurate OCR spans (user_test_accurate_spans.json)"

        img_path = next((p for p in img_candidates if os.path.exists(p)), "")
        data_uri = _encode_large_preview(img_path) if img_path else ""

        after_decls = declaration_extractor.extract_from_spans(spans) if spans else []
        after_map = _to_pred_map(after_decls)

        rows_html: List[str] = []
        card_changed = 0
        for fld in ev.EVAL_FIELDS:
            b_val: Optional[str] = (before_map.get(fld) or {}).get("normalized_value")
            a_decl = after_map.get(fld)
            a_val: Optional[str] = a_decl.get("normalized_value") if a_decl else None
            conf = f"{float(a_decl.get('confidence', 0.0)):.2f}" if a_decl else "—"
            changed = b_val != a_val
            if changed:
                card_changed += 1
                total_changed += 1

            before_str = html_mod.escape(str(b_val)) if b_val is not None else "<em>None</em>"
            after_str = html_mod.escape(str(a_val)) if a_val is not None else "<em>None</em>"
            status_cell = (
                f'<span class="badge badge-changed">CHANGED</span>'
                f'<div class="before-note">Before: {before_str}</div>'
                if changed
                else '<span class="badge badge-same">Unchanged</span>'
            )
            row_cls = ' class="row-changed"' if changed else ""
            rows_html.append(
                f"<tr{row_cls}>"
                f"<td><code>{html_mod.escape(fld)}</code></td>"
                f"<td class='val-cell'>{after_str}</td>"
                f"<td class='conf-cell'>{conf}</td>"
                f"<td>{status_cell}</td>"
                f"</tr>"
            )

        img_block = (
            f'<img src="{data_uri}" alt="{html_mod.escape(stem)}" class="pack-photo" />'
            if data_uri
            else '<div class="missing-img">Image unavailable</div>'
        )
        cards_html.append(
            f"""
            <section class="card" id="{html_mod.escape(stem)}">
              <div class="card-header">
                <div>
                  <h2>{html_mod.escape(stem)}</h2>
                  <div class="submeta">{html_mod.escape(span_source_note)} · {len(spans)} OCR spans · <strong>{card_changed}</strong> field(s) changed</div>
                </div>
                <div class="header-badges">{split_badge}</div>
              </div>
              <div class="card-body">
                <div class="photo-col">{img_block}</div>
                <div class="fields-col">
                  <table>
                    <thead>
                      <tr>
                        <th>Statutory Field</th>
                        <th>Extracted Value (After Fixes)</th>
                        <th>OCR Conf</th>
                        <th>Diff vs Baseline</th>
                      </tr>
                    </thead>
                    <tbody>
                      {''.join(rows_html)}
                    </tbody>
                  </table>
                </div>
              </div>
            </section>
            """
        )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>ParakhMaan Demo Candidates — Before vs After Generic Fixes</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; padding: 24px; background: #f4f5f7; color: #1a1d21; }}
    header.top {{ max-width: 1400px; margin: 0 auto 24px auto; background: #fff; padding: 20px 24px; border-radius: 12px; border: 1px solid #dfe3e8; }}
    header.top h1 {{ margin: 0 0 8px 0; font-size: 22px; }}
    header.top p {{ margin: 4px 0; font-size: 14px; color: #4a5568; }}
    .summary-pills {{ display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; }}
    .card {{ max-width: 1400px; margin: 0 auto 24px auto; background: #fff; border-radius: 12px; border: 1px solid #dfe3e8; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.04); }}
    .card-header {{ display: flex; justify-content: space-between; align-items: center; padding: 14px 20px; background: #fafbfc; border-bottom: 1px solid #dfe3e8; flex-wrap: wrap; gap: 10px; }}
    .card-header h2 {{ margin: 0; font-size: 18px; }}
    .submeta {{ font-size: 12px; color: #5f6b7a; margin-top: 2px; }}
    .card-body {{ display: grid; grid-template-columns: minmax(360px, 520px) 1fr; gap: 20px; padding: 20px; align-items: start; }}
    @media (max-width: 980px) {{ .card-body {{ grid-template-columns: 1fr; }} }}
    .pack-photo {{ width: 100%; max-height: 680px; object-fit: contain; border-radius: 8px; border: 1px solid #e2e8f0; background: #111; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid #edf0f3; vertical-align: top; }}
    th {{ background: #f7f9fb; font-weight: 600; color: #39424e; font-size: 12px; text-transform: uppercase; letter-spacing: 0.03em; }}
    .val-cell {{ font-weight: 500; word-break: break-word; max-width: 420px; }}
    .conf-cell {{ white-space: nowrap; color: #52606d; }}
    tr.row-changed {{ background: #fffbeb; }}
    .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 700; letter-spacing: 0.02em; }}
    .badge-tuning {{ background: #fef3c7; color: #92400e; border: 1px solid #f59e0b; }}
    .badge-test {{ background: #dbeafe; color: #1e40af; border: 1px solid #60a5fa; }}
    .badge-changed {{ background: #fde68a; color: #92400e; border: 1px solid #d97706; }}
    .badge-same {{ background: #eef2f6; color: #64748b; }}
    .before-note {{ margin-top: 4px; font-size: 11px; color: #78350f; word-break: break-word; }}
    .toc {{ display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; }}
    .toc a {{ text-decoration: none; font-size: 12px; padding: 4px 10px; border-radius: 6px; border: 1px solid #cbd5e1; color: #1e293b; background: #f8fafc; }}
    .toc a:hover {{ background: #e2e8f0; }}
  </style>
</head>
<body>
  <header class="top">
    <h1>ParakhMaan Demo Candidate Review (9 Photos — After Generic Fixes vs Saved Baseline)</h1>
    <p>Shows large photo previews beside all 7 statutory fields extracted offline on saved OCR spans. Values that differ from the pre-fix saved baseline are highlighted in amber.</p>
    <p><strong>Split Notice:</strong> 5 Tuning/Seen photos (<code>IMG_5415, 5434, 5408, 5420, 5423</code>) were used during OCR tuning; 4 Test photos (<code>IMG_5470, 5465, 5477, 5577</code>) belong to the 60-photo test split (post-hoc after fixes; held-out baseline remains frozen at <code>final-test-result</code>).</p>
    <div class="summary-pills">
      <span class="badge badge-tuning">5 Tuning/Seen Photos</span>
      <span class="badge badge-test">4 Test Photos (Post-Hoc)</span>
      <span class="badge badge-changed">{total_changed} Total Changed Field Values</span>
    </div>
    <nav class="toc">
      {''.join(f'<a href="#{stem}">{stem} ({kind})</a>' for stem, kind in CANDIDATES)}
    </nav>
  </header>
  {''.join(cards_html)}
</body>
</html>
"""
    os.makedirs(os.path.dirname(out_html), exist_ok=True)
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(doc)
    print(f"Generated {out_html} ({os.path.getsize(out_html)} bytes, {len(CANDIDATES)} cards, {total_changed} changed fields)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
