#!/usr/bin/env python3
"""
Live Endpoint Evaluation Script (/api/v1/defects/analyze-frame)
---------------------------------------------------------------
Runs POST /api/v1/defects/analyze-frame via FastAPI TestClient across:
  1. dataset_images/ (41 retail pack photos)
  2. storage/negatives/ (6 synthetic control negatives)
  3. storage/negatives_user/ (30 real user webcam negatives)
  4. storage/nonproduct_user/ (4 non-product objects)

Resets the live SceneGate cache before each independent image so unrelated
static images never inherit another image's cached gate state, and uses a
fresh session_id per image.

Saves raw measured results to storage/benchmarks/live_endpoint_eval.json.
"""

import base64
import glob
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np
import onnxruntime as ort
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
from app.services.scene_gate import scene_gate
from app.services.defect_detection_service import defect_detector

IMG_DIR = BACKEND_DIR.parent / "dataset_images"
NEG_CONTROL_DIR = BACKEND_DIR / "storage" / "negatives"
NEG_USER_DIR = BACKEND_DIR / "storage" / "negatives_user"
NONPROD_USER_DIR = BACKEND_DIR / "storage" / "nonproduct_user"
POS_CONTROL_DIR = BACKEND_DIR / "storage" / "pos_control" / "images"
POS_CONTROL_LABELS_DIR = BACKEND_DIR / "storage" / "pos_control" / "labels"
BENCHMARK_DIR = BACKEND_DIR / "storage" / "benchmarks"
BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)


def _eval_folder(client: TestClient, folder_name: str, folder_path: Path) -> Dict[str, Any]:
    paths = sorted([
        p for p in glob.glob(str(folder_path / "*.*"))
        if p.lower().endswith((".jpg", ".jpeg", ".png"))
    ])
    rows: List[Dict[str, Any]] = []
    decision_counts: Dict[str, int] = {}
    gate_counts: Dict[str, int] = {}
    detector_counts: Dict[str, int] = {}
    type_counts: Dict[str, int] = {}
    total_detections = 0
    total_onnx = 0
    e2e_latencies: List[float] = []
    reported_latencies: List[float] = []

    print(f"\n=== {folder_name} ({len(paths)} images) ===")
    print(f"{'Filename':26s} | {'Gate':12s} | {'Decision':12s} | {'Dets':4s} | {'ONNX':4s} | {'Lat(ms)':8s} | {'Detectors / Types'}")
    print("-" * 116)

    for p in paths:
        fname = Path(p).name
        with open(p, "rb") as f:
            b64 = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("ascii")

        # Prevent cross-image gate caching on independent static images
        scene_gate._last_result = None
        scene_gate._frame_count = 0

        t_req = time.perf_counter()
        resp = client.post(
            "/api/v1/defects/analyze-frame",
            json={
                "image_base64": b64,
                "session_id": f"eval_{folder_name}_{fname}",
                "enrolled_only": False,
                "max_side": 512,
            },
        )
        e2e_ms = round((time.perf_counter() - t_req) * 1000.0, 2)
        if resp.status_code != 200:
            rows.append({"filename": fname, "error": resp.status_code, "detail": resp.text})
            print(f"{fname:26s} | ERROR {resp.status_code}")
            continue

        data = resp.json()
        gate_st = data.get("scene_gate", {}).get("status", "UNKNOWN")
        decision = data.get("decision", "UNKNOWN")
        dets = data.get("detections", [])
        n_det = len(dets)
        n_onnx = sum(1 for d in dets if d.get("detector") == "ONNX")
        rep_ms = float(data.get("latency_ms") or e2e_ms)
        e2e_latencies.append(e2e_ms)
        reported_latencies.append(rep_ms)

        gate_counts[gate_st] = gate_counts.get(gate_st, 0) + 1
        decision_counts[decision] = decision_counts.get(decision, 0) + 1
        total_detections += n_det
        total_onnx += n_onnx

        det_labels = []
        for d in dets:
            det_src = d.get("detector", "UNKNOWN")
            dtype = d.get("defect_type", "UNKNOWN")
            conf = d.get("confidence", 0.0)
            detector_counts[det_src] = detector_counts.get(det_src, 0) + 1
            type_counts[dtype] = type_counts.get(dtype, 0) + 1
            det_labels.append(f"{dtype}({det_src}:{conf:.2f})")

        rows.append({
            "filename": fname,
            "scene_gate_status": gate_st,
            "scene_gate_reason": data.get("scene_gate", {}).get("reason"),
            "decision": decision,
            "decision_code": data.get("decision_code"),
            "warnings": data.get("warnings", []),
            "low_image_quality": data.get("low_image_quality", False),
            "detections_count": n_det,
            "onnx_detections_count": n_onnx,
            "detections": [
                {
                    "defect_type": d.get("defect_type"),
                    "detector": d.get("detector"),
                    "confidence": d.get("confidence"),
                    "severity": d.get("severity"),
                    "bbox": d.get("bbox"),
                }
                for d in dets
            ],
            "reported_latency_ms": rep_ms,
            "e2e_latency_ms": e2e_ms,
        })
        label_str = ", ".join(det_labels) if det_labels else "none"
        print(f"{fname:26s} | {gate_st:12s} | {decision:12s} | {n_det:4d} | {n_onnx:4d} | {e2e_ms:8.1f} | {label_str}")

    n_img = len(rows)
    return {
        "image_count": n_img,
        "gate_counts": gate_counts,
        "decision_counts": decision_counts,
        "total_detections": total_detections,
        "total_onnx_detections": total_onnx,
        "detections_per_image": round(total_detections / max(1, n_img), 3),
        "onnx_detections_per_image": round(total_onnx / max(1, n_img), 3),
        "e2e_latency_p50_ms": round(float(np.percentile(e2e_latencies, 50)), 2) if e2e_latencies else 0.0,
        "e2e_latency_p95_ms": round(float(np.percentile(e2e_latencies, 95)), 2) if e2e_latencies else 0.0,
        "reported_latency_p50_ms": round(float(np.percentile(reported_latencies, 50)), 2) if reported_latencies else 0.0,
        "reported_latency_p95_ms": round(float(np.percentile(reported_latencies, 95)), 2) if reported_latencies else 0.0,
        "by_detector": detector_counts,
        "by_type": type_counts,
        "images": rows,
    }


def main():
    client = TestClient(app)
    model_path = defect_detector._active_model_path
    onnx_outputs = []
    if model_path and os.path.exists(model_path):
        sess = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
        onnx_outputs = [(o.name, o.shape) for o in sess.get_outputs()]

    model_info = {
        "model_path": model_path,
        "model_size_bytes": os.path.getsize(model_path) if model_path and os.path.exists(model_path) else 0,
        "onnx_outputs": onnx_outputs,
        "loaded_classes": defect_detector._classes,
        "status": defect_detector.status(),
    }
    print("Loaded ONNX info:", json.dumps(model_info, indent=2))

    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "endpoint": "POST /api/v1/defects/analyze-frame",
        "model_on_disk": model_info,
        "datasets": {
            "dataset_images": _eval_folder(client, "dataset_images", IMG_DIR),
            "negatives_control": _eval_folder(client, "negatives", NEG_CONTROL_DIR),
            "negatives_user": _eval_folder(client, "negatives_user", NEG_USER_DIR),
            "nonproduct_user": _eval_folder(client, "nonproduct_user", NONPROD_USER_DIR),
            "pos_control": _eval_folder(client, "pos_control", POS_CONTROL_DIR),
        },
    }

    out_path = BENCHMARK_DIR / "live_endpoint_eval.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"\nSaved live endpoint report to: {out_path}")


if __name__ == "__main__":
    main()
