#!/usr/bin/env python3
"""
False Positive Baseline Audit for ParakhMaan Defect Detection
-------------------------------------------------------------
Measures false-alarm and false-defective rates on:
  1. 29 READY retail packaged commodities (dataset_images)
  2. 6 synthetic control negatives (storage/negatives)
  3. 30 real-world user webcam negatives (storage/negatives_user)

Overwrites `storage/benchmarks/fp_baseline.json`.
"""

import os
import sys
import json
import glob
import time
from pathlib import Path
from typing import Dict, List, Any
import cv2

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.defect_detection_service import defect_detector
from app.services.scene_gate import scene_gate

IMG_DIR = BACKEND_DIR.parent / "dataset_images"
NEG_CONTROL_DIR = BACKEND_DIR / "storage" / "negatives"
NEG_USER_DIR = BACKEND_DIR / "storage" / "negatives_user"
BENCHMARK_DIR = BACKEND_DIR / "storage" / "benchmarks"
BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)


def run_fp_audit():
    print("=" * 75)
    print("       PARAKHMAAN FALSE POSITIVE & VERDICT BASELINE AUDIT")
    print("=" * 75)

    # 1. Gather READY retail packs
    all_dataset_paths = sorted(glob.glob(str(IMG_DIR / "*.[jJ][pP][gG]")))
    ready_dataset_paths = []
    for p in all_dataset_paths:
        img = cv2.imread(p)
        if img is not None and scene_gate.evaluate(img)["status"] == "READY":
            ready_dataset_paths.append(p)

    sources = {
        "ready_retail_packs": ready_dataset_paths,
        "synthetic_control_negatives": sorted(glob.glob(str(NEG_CONTROL_DIR / "*.jpg"))),
        "user_webcam_negatives": sorted(glob.glob(str(NEG_USER_DIR / "*.jpg")))
    }

    results: Dict[str, Any] = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "detector_backend": defect_detector.backend,
        "precision": defect_detector.precision,
        "sources": {}
    }

    for src_name, paths in sources.items():
        print(f"\nEvaluating {src_name} ({len(paths)} images)...")
        src_defects = 0
        src_by_class: Dict[str, int] = {}
        src_by_detector: Dict[str, int] = {}
        src_verdicts = {"PASS": 0, "REVIEW": 0, "DEFECTIVE": 0}
        details = []

        for p in paths:
            img = cv2.imread(p)
            if img is None:
                continue
            
            t0 = time.time()
            res = defect_detector.detect(img)
            lat_ms = (time.time() - t0) * 1000.0

            dets = res.get("detections", [])
            outcome = res.get("outcome", "PASS")
            src_verdicts[outcome] = src_verdicts.get(outcome, 0) + 1
            src_defects += len(dets)

            for d in dets:
                c = d.get("defect_type", "UNKNOWN")
                det = d.get("detector", "UNKNOWN")
                src_by_class[c] = src_by_class.get(c, 0) + 1
                src_by_detector[det] = src_by_detector.get(det, 0) + 1

            details.append({
                "file": Path(p).name,
                "num_defects": len(dets),
                "outcome": outcome,
                "latency_ms": round(lat_ms, 2),
                "defects": [
                    {"type": d.get("defect_type"), "conf": round(d.get("confidence", 0), 3), "det": d.get("detector")}
                    for d in dets
                ]
            })

        avg_dp_img = round(src_defects / max(1, len(paths)), 2)
        false_defective_rate = round(src_verdicts.get("DEFECTIVE", 0) / max(1, len(paths)), 4)
        results["sources"][src_name] = {
            "image_count": len(paths),
            "total_defects": src_defects,
            "defects_per_image": avg_dp_img,
            "verdicts": src_verdicts,
            "false_defective_rate": false_defective_rate,
            "by_class": src_by_class,
            "by_detector": src_by_detector,
            "details": details
        }
        print(f"  -> {src_name}: {len(paths)} images, {src_defects} defects ({avg_dp_img}/image)")
        print(f"     Verdicts: {src_verdicts} (False DEFECTIVE rate: {false_defective_rate*100:.1f}%)")
        print(f"     By detector: {src_by_detector}")
        print(f"     By class: {src_by_class}")

    out_path = BENCHMARK_DIR / "fp_baseline.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved FP baseline audit to: {out_path}")
    return results


if __name__ == "__main__":
    run_fp_audit()
