import os
import sys
import json
import cv2
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.services.ocr_service import ocr_service

img_dir = Path(__file__).resolve().parent.parent.parent / "dataset_images"
all_images = sorted(list(img_dir.glob("*.*")))

results = []

for p in all_images:
    img = cv2.imread(str(p))
    if img is None:
        continue
    
    # Run rapid ocr directly
    ocr_res, _ = ocr_service._rapid_ocr(img)
    texts = [r[1] for r in ocr_res] if ocr_res else []
    full_text = " ".join(texts).upper()
    
    # Classification logic based on factual brand declarations
    is_milky = any(k in full_text for k in ["MILKY", "MIST", "PERUNDURAI", "ERODE", "10017042003191"])
    is_go = any(k in full_text for k in ["GO CHEESE", "PARAG", "MANCHAR", "AMBEGAON", "PUNE", "10012022001320", "PARAGMILKFOODS"])
    
    # Also check visual cues if text is sparse (e.g. rear vs front)
    # Go Cheese front has "GO" in bold circle and chef with pizza
    # Milky Mist front has green banner "Milky Mist" with cheese cubes/pizza
    if is_milky and not is_go:
        product = "Milky Mist"
        confidence = "HIGH (OCR)"
        evidence = [t for t in texts if any(k in t.upper() for k in ["MILKY", "MIST", "PERUNDURAI", "ERODE", "10017042003191"])][:3]
    elif is_go and not is_milky:
        product = "Go Cheese"
        confidence = "HIGH (OCR)"
        evidence = [t for t in texts if any(k in t.upper() for k in ["GO", "PARAG", "MANCHAR", "AMBEGAON", "PUNE", "10012022001320"])][:3]
    elif is_go and is_milky:
        product = "DISPUTED/MIXED"
        confidence = "CHECK"
        evidence = ["Both markers found"]
    else:
        # Check text spans for partial hints
        hints = [t for t in texts if any(k in t.upper() for k in ["CHEESE", "PIZZA", "INGREDIENTS", "NUTRITIONAL", "NET QUANTITY", "MRP"])]
        product = "UNCLASSIFIED_BY_BRAND_NAME"
        confidence = "LOW"
        evidence = hints[:3] if hints else ["No textual brand markers"]

    results.append({
        "filename": p.name,
        "product": product,
        "confidence": confidence,
        "evidence": evidence,
        "text_span_count": len(texts),
        "sample_text": full_text[:120]
    })

out_path = Path(__file__).resolve().parent.parent / "storage" / "benchmarks" / "product_split_audit.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
with open(out_path, "w") as f:
    json.dump(results, f, indent=2)

print(f"Audited {len(results)} images. Saved to {out_path}")
for r in results:
    ev_str = "; ".join(r['evidence']) if isinstance(r['evidence'], list) else str(r['evidence'])
    print(f"{r['filename']:15s} | {r['product']:25s} | {r['confidence']:10s} | {ev_str[:50]}")
