import os
import json
from pathlib import Path
import cv2

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFECT_TEST_DIR = BACKEND_DIR / "storage" / "defect_test"
GT_JSON = DEFECT_TEST_DIR / "ground_truth_boxes.json"
OUT_DIR = BACKEND_DIR / "storage" / "benchmarks" / "gt_overlays"
OUT_DIR.mkdir(parents=True, exist_ok=True)

with open(GT_JSON, "r") as f:
    gt_data = json.load(f)

images_info = gt_data.get("images", {})

print(f"Generating Ground Truth Overlays for {len(images_info)} images into {OUT_DIR}...")

for fname, meta in images_info.items():
    img_path = DEFECT_TEST_DIR / fname
    if not img_path.exists():
        print(f"Warning: Image {fname} not found at {img_path}")
        continue

    img = cv2.imread(str(img_path))
    h, w = img.shape[:2]
    overlay = img.copy()

    split = meta.get("split", "test")
    defects = meta.get("defects", [])

    for d in defects:
        dtype = d.get("type", "DEFECT")
        bbox = d.get("bbox", [])
        if len(bbox) == 4:
            # bbox is [ymin, xmin, ymax, xmax]
            ymin, xmin, ymax, xmax = [int(v) for v in bbox]
            
            # Color: Cyan for tune split, Magenta/Red for test split
            color = (255, 200, 0) if split == "tune" else (0, 0, 255) # BGR
            cv2.rectangle(overlay, (xmin, ymin), (xmax, ymax), color, 2)
            
            label = f"GT: {dtype} ({split})"
            cv2.putText(overlay, label, (xmin, max(15, ymin - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)

    out_file = OUT_DIR / f"gt_overlay_{fname}"
    cv2.imwrite(str(out_file), overlay)
    print(f"Saved overlay: {out_file.name} ({len(defects)} boxes)")

print("Completed generating ground truth overlays.")
