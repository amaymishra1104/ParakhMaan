import os
import sys
import json
import urllib.request
import cv2
import numpy as np
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFECT_TEST_DIR = BACKEND_DIR / "storage" / "defect_test"
MASKS_DIR = DEFECT_TEST_DIR / "masks"
MASKS_DIR.mkdir(parents=True, exist_ok=True)
OVERLAYS_DIR = BACKEND_DIR / "storage" / "benchmarks" / "gt_overlays"
OVERLAYS_DIR.mkdir(parents=True, exist_ok=True)

BASE_API = "https://api.github.com/repos/Charmve/Surface-Defect-Detection/contents/Magnetic-Tile-Defect"

# Explicit class mapping:
# MT_Blowhole -> DENT
# MT_Break    -> DIMENSIONAL_ANOMALY
# MT_Crack    -> CRACK
# MT_Fray     -> SCRATCH
# MT_Uneven   -> DISCOLOURATION
MAPPING = {
    "MT_Crack": [("crack_01.jpg", 0, "CRACK"), ("crack_02.jpg", 2, "CRACK")],
    "MT_Fray": [("scratch_01.jpg", 0, "SCRATCH"), ("scratch_02.jpg", 2, "SCRATCH")],
    "MT_Blowhole": [("dent_01.jpg", 0, "DENT"), ("dent_02.jpg", 2, "DENT")],
    "MT_Uneven": [("discolouration_01.jpg", 0, "DISCOLOURATION"), ("discolouration_02.jpg", 2, "DISCOLOURATION")],
    "MT_Break": [("dimensional_01.jpg", 0, "DIMENSIONAL_ANOMALY"), ("dimensional_02.jpg", 2, "DIMENSIONAL_ANOMALY")],
}

headers = {'User-Agent': 'Mozilla/5.0'}

def fetch_masks_and_convert():
    print("=== Fetching Real Magnetic Tile Dataset Ground-Truth Masks ===")
    gt_boxes = {
        "dataset_description": "Magnetic Tile Surface Defect Benchmark Ground Truth Annotations (Converted from Real Binary Masks)",
        "source": "Charmve/Surface-Defect-Detection (Magnetic-Tile-Defect)",
        "class_mapping": {
            "MT_Blowhole": "DENT",
            "MT_Break": "DIMENSIONAL_ANOMALY",
            "MT_Crack": "CRACK",
            "MT_Fray": "SCRATCH",
            "MT_Uneven": "DISCOLOURATION"
        },
        "split": {
            "tune": ["crack_01.jpg", "dent_01.jpg", "discolouration_01.jpg", "scratch_01.jpg"],
            "test": ["crack_02.jpg", "dent_02.jpg", "dimensional_01.jpg", "dimensional_02.jpg", "discolouration_02.jpg", "scratch_02.jpg"]
        },
        "images": {}
    }

    for folder, file_info in MAPPING.items():
        api_url = f"{BASE_API}/{folder}/Imgs"
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            items = json.loads(resp.read().decode())
            jpg_items = [it for it in items if it['name'].lower().endswith('.jpg')]
            
            for out_name, idx, defect_type in file_info:
                jpg_item = jpg_items[idx]
                base_name = jpg_item['name'][:-4]
                mask_name = f"{base_name}.png"
                
                # Find mask item
                mask_item = next((it for it in items if it['name'] == mask_name), None)
                if not mask_item:
                    print(f"Warning: Mask {mask_name} not found in {folder}!")
                    continue
                    
                mask_path = MASKS_DIR / f"{out_name[:-4]}_mask.png"
                if not mask_path.exists():
                    print(f"Downloading mask {folder}/{mask_name} -> {mask_path.name}...")
                    urllib.request.urlretrieve(mask_item['download_url'], str(mask_path))
                
                # Read mask and extract real bounding box from non-zero pixels
                mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
                h, w = mask.shape[:2]
                
                # Threshold to binary (ground truth masks in MT are 255 on defect, 0 on background)
                _, thresh = cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)
                contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                
                defects_list = []
                for c in contours:
                    bx, by, bw, bh = cv2.boundingRect(c)
                    if bw * bh >= 9:  # Filter single-pixel noise
                        defects_list.append({
                            "type": defect_type,
                            "bbox": [float(bx), float(by), float(bx + bw), float(by + bh)],
                            "area_px": int(cv2.contourArea(c))
                        })
                
                # If no contour found above threshold, check any non-zero pixels
                if not defects_list:
                    pts = np.column_stack(np.where(thresh > 0)) # [y, x]
                    if len(pts) > 0:
                        min_y, min_x = np.min(pts, axis=0)
                        max_y, max_x = np.max(pts, axis=0)
                        defects_list.append({
                            "type": defect_type,
                            "bbox": [float(min_x), float(min_y), float(max_x + 1), float(max_y + 1)],
                            "area_px": len(pts)
                        })

                split_name = "tune" if out_name in gt_boxes["split"]["tune"] else "test"
                gt_boxes["images"][out_name] = {
                    "image_size": [int(h), int(w)],
                    "split": split_name,
                    "magnetic_tile_source_file": jpg_item['name'],
                    "magnetic_tile_class": folder,
                    "defects": defects_list
                }
                print(f"  {out_name} ({folder}): {len(defects_list)} real mask bbox(es) -> {[d['bbox'] for d in defects_list]}")

                # Draw ground truth overlay
                img_path = DEFECT_TEST_DIR / out_name
                img = cv2.imread(str(img_path))
                if img is not None:
                    overlay = img.copy()
                    for d in defects_list:
                        rx1, ry1, rx2, ry2 = [int(v) for v in d["bbox"]]
                        cv2.rectangle(overlay, (rx1, ry1), (rx2, ry2), (0, 0, 255), 2)
                        cv2.putText(overlay, f"GT: {d['type']}", (rx1, max(15, ry1 - 5)),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1, cv2.LINE_AA)
                    out_ov = OVERLAYS_DIR / f"gt_overlay_{out_name}"
                    cv2.imwrite(str(out_ov), overlay)

    gt_file = DEFECT_TEST_DIR / "ground_truth_boxes.json"
    with open(gt_file, "w", encoding="utf-8") as f:
        json.dump(gt_boxes, f, indent=2)
    print(f"\nSaved updated ground_truth_boxes.json to {gt_file}")

if __name__ == "__main__":
    fetch_masks_and_convert()
