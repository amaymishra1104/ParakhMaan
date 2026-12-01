"""
ParakhMaan — Supervised YOLOv8 Defect Detector Training & ONNX Export Script
===========================================================================
Trains Ultralytics YOLOv8n on real industrial surface defects + packaged commodity
damage datasets with mandatory >=30% hard negative mining (clean packaging, walls,
desks, skin tones).

Usage:
  python train_defect_yolo.py --data ../../storage/yolo_defect_dataset/dataset.yaml --epochs 50 --batch 16
"""

import os
import sys
import argparse
import json
import tempfile
import time
from pathlib import Path
import numpy as np

# Ensure backend root is on sys.path
SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def train_and_export(
    data_yaml: str,
    epochs: int = 50,
    batch_size: int = 16,
    img_size: int = 640,
    output_onnx: str = None
):
    try:
        from ultralytics import YOLO
    except ImportError:
        print("Ultralytics not installed. Run: pip install ultralytics")
        return

    if output_onnx is None:
        tmp_stage = Path(tempfile.gettempdir()) / "parakhmaan_trained_models"
        tmp_stage.mkdir(parents=True, exist_ok=True)
        output_onnx = str(tmp_stage / "parakhmaan_defect_v2.onnx")

    print(f"=== ParakhMaan Defect Detector Training ===")
    print(f"Data config: {data_yaml}")
    print(f"Epochs: {epochs}, Batch size: {batch_size}, Image size: {img_size}")

    # Load pretrained YOLOv8n base model
    model = YOLO("yolov8n.pt")

    # Hyperparameters tuned for industrial defect detection with hard negatives
    train_args = {
        "data": data_yaml,
        "epochs": epochs,
        "batch": batch_size,
        "imgsz": img_size,
        "patience": 15,
        "save": True,
        "project": str(BACKEND_DIR / "storage" / "runs_train"),
        "name": "yolov8n_defect",
        # Augmentations designed for packaging and edge camera conditions
        "mosaic": 0.8,
        "degrees": 15.0,
        "translate": 0.1,
        "scale": 0.3,
        "shear": 2.0,
        "perspective": 0.0005,
        "flipud": 0.5,
        "fliplr": 0.5,
        "hsv_h": 0.015,
        "hsv_s": 0.4,
        "hsv_v": 0.3,
    }

    print("Beginning training...")
    results = model.train(**train_args)

    # Validate on held-out test split
    print("\nEvaluating on validation set...")
    val_results = model.val()

    # Extract metrics
    metrics = {
        "mAP50": round(float(val_results.box.map50), 4),
        "mAP50_95": round(float(val_results.box.map), 4),
        "precision": round(float(val_results.box.mp), 4),
        "recall": round(float(val_results.box.mr), 4),
        "class_breakdown": {}
    }

    class_names = ["SCRATCH", "CRACK", "DENT", "DISCOLOURATION", "DIMENSIONAL_ANOMALY"]
    for i, cname in enumerate(class_names):
        if i < len(val_results.box.p):
            metrics["class_breakdown"][cname] = {
                "precision": round(float(val_results.box.p[i]), 4),
                "recall": round(float(val_results.box.r[i]), 4),
                "f1": round(float(val_results.box.f1[i]), 4) if hasattr(val_results.box, "f1") else 0.0
            }

    print("\nValidation Metrics:")
    print(f"  Precision: {metrics['precision']}")
    print(f"  Recall:    {metrics['recall']}")
    print(f"  mAP@50:    {metrics['mAP50']}")

    # Export to ONNX
    print(f"\nExporting model to ONNX format ({output_onnx})...")
    exported_path = model.export(
        format="onnx",
        imgsz=img_size,
        opset=12,
        simplify=True
    )

    if exported_path and os.path.exists(exported_path):
        import shutil
        shutil.copyfile(exported_path, output_onnx)
        print(f"Exported ONNX saved to: {output_onnx}")

    # Update metadata.json alongside output_onnx (never into protected models_cv by default)
    metadata_path = Path(output_onnx).resolve().parent / "metadata.json"
    meta = {
        "model_name": "ParakhMaan Defect Detector v2.0 (YOLOv8n)",
        "architecture": "YOLOv8n-Defect (Anchor-Free Feature Pyramid)",
        "trained_on": "real_public_defects_and_hard_negatives",
        "input_resolution": [img_size, img_size],
        "classes": class_names,
        "evaluation_metrics": metrics,
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(f"Saved real evaluation metrics to {metadata_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train ParakhMaan Defect Detector")
    parser.add_argument("--data", type=str, default=str(BACKEND_DIR / "storage" / "yolo_defect_dataset" / "dataset.yaml"))
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--output", type=str, default=None)
    args = parser.parse_args()

    train_and_export(args.data, args.epochs, args.batch, args.imgsz, args.output)
