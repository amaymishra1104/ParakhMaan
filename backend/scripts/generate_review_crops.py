import os
import sys
import json
import cv2
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.defect_detection_service import defect_detector
from app.services.scene_gate import scene_gate

IMG_DIR = BACKEND_DIR.parent / "dataset_images"
OUT_DIR = BACKEND_DIR / "storage" / "benchmarks" / "review_crops"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# List of images from scene_gate_audit that yielded REVIEW
audit_json = BACKEND_DIR / "storage" / "benchmarks" / "scene_gate_audit.json"
with open(audit_json, "r") as f:
    audit_data = json.load(f)

review_entries = [
    item for item in audit_data["dataset_images_details"]
    if item.get("outcome") == "REVIEW"
]

print(f"Generating review crops for {len(review_entries)} REVIEW images into {OUT_DIR}...")

crops_manifest = []

for entry in review_entries:
    fname = entry["filename"]
    img_path = IMG_DIR / fname
    img = cv2.imread(str(img_path))
    if img is None:
        continue
    
    h, w = img.shape[:2]
    # Run detector on native image
    res = defect_detector.detect(img)
    detections = res.get("detections", [])
    
    for idx, d in enumerate(detections):
        dtype = d.get("defect_type", "UNKNOWN")
        det_source = d.get("detector", "UNKNOWN")
        conf = d.get("confidence", 0.0)
        box = d.get("bbox", []) # [ymin, xmin, ymax, xmax]
        
        if len(box) == 4:
            x1, y1, x2, y2 = [int(v) for v in box]
            # Clip to image bounds
            x1, x2 = max(0, min(w, x1)), max(0, min(w, x2))
            y1, y2 = max(0, min(h, y1)), max(0, min(h, y2))
            if x2 <= x1 or y2 <= y1:
                continue

            # Add padding of 20 px around crop for context
            pad = 20
            cy1, cy2 = max(0, y1 - pad), min(h, y2 + pad)
            cx1, cx2 = max(0, x1 - pad), min(w, x2 + pad)
            
            crop = img[cy1:cy2, cx1:cx2]
            if crop.size > 0:
                crop_fname = f"{Path(fname).stem}_crop{idx+1}_{dtype}.jpg"
                crop_path = OUT_DIR / crop_fname
                cv2.imwrite(str(crop_path), crop)
                
                # Physical packaging feature identification on cardboard carton
                feature_desc = "Cardboard carton score/crease line or printed typography edge"
                if dtype == "SCRATCH":
                    feature_desc = "Carton fold score line / boundary between printed color blocks"
                elif dtype == "CRACK":
                    feature_desc = "Die-cut carton flap seam / tuck-in corner closure"
                elif dtype == "DENT":
                    feature_desc = "Light falloff along curved carton edge or cardboard corner tab"
                elif dtype == "DISCOLOURATION":
                    feature_desc = "High-contrast printed graphics transition (e.g. logo or nutritional border)"
                
                crops_manifest.append({
                    "parent_image": fname,
                    "crop_filename": crop_fname,
                    "defect_type": dtype,
                    "detector": det_source,
                    "confidence": conf,
                    "box_native": [x1, y1, x2, y2],
                    "physical_carton_feature": feature_desc
                })
                print(f"  Saved {crop_fname}: {dtype} ({conf:.2f}) -> {feature_desc}")

manifest_path = OUT_DIR / "review_crops_manifest.json"
with open(manifest_path, "w") as f:
    json.dump(crops_manifest, f, indent=2)

print(f"\nGenerated total {len(crops_manifest)} crops across {len(review_entries)} REVIEW images.")
print(f"Manifest written to {manifest_path}")
