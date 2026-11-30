import os
import sys
import glob
import json
import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.services.scene_gate import SceneGate

def main():
    sg = SceneGate()
    dataset_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "dataset_images")
    output_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "storage", "benchmarks", "roi_overlays")
    os.makedirs(output_dir, exist_ok=True)

    img_paths = sorted(glob.glob(os.path.join(dataset_dir, "*.jpg")))
    print(f"Generating ROI overlays for {len(img_paths)} images in {output_dir}...")

    results = []
    for p in img_paths:
        fn = os.path.basename(p)
        img = cv2.imread(p)
        if img is None:
            continue
        h, w = img.shape[:2]
        eval_res = sg.evaluate(img)
        status = eval_res.get("status")
        reason = eval_res.get("reason")
        roi = eval_res.get("product_roi")
        sharpness = eval_res.get("metrics", {}).get("sharpness")

        overlay = img.copy()
        if roi:
            rx1, ry1, rx2, ry2 = roi
            # Draw green box for product ROI
            cv2.rectangle(overlay, (rx1, ry1), (rx2, ry2), (0, 255, 0), 4)
            # Label
            label = f"{status}: {reason} (sharp={sharpness})"
            cv2.putText(overlay, label, (max(10, rx1), max(35, ry1 - 10)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2, cv2.LINE_AA)
        else:
            label = f"{status}: {reason}"
            cv2.putText(overlay, label, (30, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 2, cv2.LINE_AA)

        out_path = os.path.join(output_dir, f"roi_{fn}")
        cv2.imwrite(out_path, overlay)

        results.append({
            "filename": fn,
            "status": status,
            "reason": reason,
            "sharpness": sharpness,
            "product_roi": roi,
            "width": w,
            "height": h
        })

    summary_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "storage", "benchmarks", "roi_overlays_summary.json")
    with open(summary_path, "w") as f:
        json.dump(results, f, indent=2)

    ready_cnt = sum(1 for r in results if r["status"] == "READY")
    pq_cnt = sum(1 for r in results if r["status"] == "POOR_QUALITY")
    np_cnt = sum(1 for r in results if r["status"] == "NO_PRODUCT")
    print(f"Summary: READY={ready_cnt}, POOR_QUALITY={pq_cnt}, NO_PRODUCT={np_cnt}")
    for r in results:
        print(f"{r['filename']:12s} | status={r['status']:12s} | sharp={str(r['sharpness']):6s} | ROI={str(r['product_roi']):24s} | reason={r['reason']}")

if __name__ == "__main__":
    main()
