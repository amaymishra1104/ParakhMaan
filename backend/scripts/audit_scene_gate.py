#!/usr/bin/env python3
"""
Intelligent Scene Gate Audit Script for ParakhMaan
--------------------------------------------------
Audits:
  1. All 41 retail packaged commodity images in `dataset_images/`
  2. 6 synthetic control negative images in `storage/negatives/`
  3. 30 real user webcam negative images in `storage/negatives_user/`

Outputs:
  - Table: filename | status (READY / NO_PRODUCT / POOR_QUALITY) | reason | defects | outcome (PASS / DEFECTIVE / REVIEW) | proposals vs model
  - Summary of clean-pack false-DEFECTIVE rate
  - Overwrites `storage/benchmarks/scene_gate_audit.json`
"""

import os
import sys
import glob
import json
import time
from pathlib import Path
import cv2

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.scene_gate import scene_gate
from app.services.defect_detection_service import defect_detector

IMG_DIR = BACKEND_DIR.parent / "dataset_images"
NEG_CONTROL_DIR = BACKEND_DIR / "storage" / "negatives"
NEG_USER_DIR = BACKEND_DIR / "storage" / "negatives_user"
BENCHMARK_DIR = BACKEND_DIR / "storage" / "benchmarks"
BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)


def run_scene_gate_audit():
    img_paths = sorted([
        p for p in glob.glob(str(IMG_DIR / "*.*"))
        if p.lower().endswith(('.jpg', '.jpeg', '.png'))
    ])
    print("=" * 80)
    print(f"       PARAKHMAAN SCENE GATE & CLEAN PACK DEFECT AUDIT ({len(img_paths)} IMAGES)")
    print("=" * 80)

    results = []
    status_counts = {"READY": 0, "NO_PRODUCT": 0, "POOR_QUALITY": 0}
    verdict_counts = {"PASS": 0, "REVIEW": 0, "DEFECTIVE": 0}
    total_defects = 0
    ready_count = 0

    print(f"{'Filename':15s} | {'Gate Status':12s} | {'Reason':25s} | {'Defects':7s} | {'Outcome':10s} | {'Proposals / Det'}")
    print("-" * 95)

    for p in img_paths:
        fname = Path(p).name
        img = cv2.imread(p)
        if img is None:
            continue

        gate_res = scene_gate.evaluate(img)
        st = gate_res["status"]
        status_counts[st] = status_counts.get(st, 0) + 1
        reason = gate_res.get("reason", "N/A")

        defects = []
        outcome = "N/A"
        proposals_info = []

        if st == "READY":
            ready_count += 1
            det_res = defect_detector.detect(img)
            defects = det_res.get("detections", [])
            outcome = det_res.get("outcome", "PASS")
            verdict_counts[outcome] = verdict_counts.get(outcome, 0) + 1
            total_defects += len(defects)
            for d in defects:
                proposals_info.append(f"{d.get('defect_type')}({d.get('detector')})")

        results.append({
            "filename": fname,
            "scene_gate_status": st,
            "reason": reason,
            "metrics": gate_res.get("metrics", {}),
            "defect_count": len(defects),
            "outcome": outcome,
            "proposals": proposals_info
        })
        props_str = ", ".join(proposals_info) if proposals_info else "none"
        print(f"{fname:15s} | {st:12s} | {reason:25s} | {len(defects):7d} | {outcome:10s} | {props_str}")

    print("\n" + "=" * 80)
    print(" SUMMARY FOR RETAIL DATASET IMAGES")
    print("=" * 80)
    print(f"Total dataset images evaluated: {len(img_paths)}")
    print(f"Gate states: {status_counts}")
    print(f"READY images: {ready_count} / {len(img_paths)}")
    print(f"Total defects on READY clean packs: {total_defects} ({total_defects / max(1, ready_count):.2f}/image)")
    print(f"Final verdicts on READY clean packs: {verdict_counts}")
    false_defective_rate = verdict_counts.get("DEFECTIVE", 0) / max(1, ready_count)
    print(f"Clean-pack false-DEFECTIVE rate: {verdict_counts.get('DEFECTIVE', 0)} / {ready_count} ({false_defective_rate * 100:.1f}%)")

    # 2. Synthetic Control Negatives
    print("\n" + "=" * 80)
    print(" SYNTHETIC CONTROL NEGATIVES AUDIT (6 IMAGES)")
    print("=" * 80)
    neg_control_results = {}
    neg_control_paths = sorted(glob.glob(str(NEG_CONTROL_DIR / "*.jpg")))
    for np_path in neg_control_paths:
        fn = Path(np_path).name
        img = cv2.imread(np_path)
        if img is None:
            continue
        gr = scene_gate.evaluate(img)
        print(f"  {fn:25s} -> {gr['status']:12s} (reason: {gr.get('reason')})")
        neg_control_results[fn] = {
            "type": "synthetic_control_negative",
            "status": gr["status"],
            "reason": gr.get("reason"),
            "metrics": gr.get("metrics")
        }

    # 3. User Webcam Negatives
    print("\n" + "=" * 80)
    print(" REAL-WORLD USER WEBCAM NEGATIVES AUDIT (30 IMAGES)")
    print("=" * 80)
    neg_user_results = {}
    neg_user_paths = sorted(glob.glob(str(NEG_USER_DIR / "*.jpg")))
    user_gate_counts = {}
    for up_path in neg_user_paths:
        fn = Path(up_path).name
        img = cv2.imread(up_path)
        if img is None:
            continue
        gr = scene_gate.evaluate(img)
        st = gr["status"]
        user_gate_counts[st] = user_gate_counts.get(st, 0) + 1
        neg_user_results[fn] = {
            "type": "real_user_webcam_negative",
            "status": gr["status"],
            "reason": gr.get("reason"),
            "metrics": gr.get("metrics")
        }
    print(f"User webcam negative frames evaluated: {len(neg_user_paths)}")
    print(f"Gate states on user negatives: {user_gate_counts}")
    user_rejection_rate = (len(neg_user_paths) - user_gate_counts.get("READY", 0)) / max(1, len(neg_user_paths))
    print(f"User negative rejection rate: {user_rejection_rate * 100:.1f}%")

    out_path = BENCHMARK_DIR / "scene_gate_audit.json"
    audit_data = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "summary": {
            "total_dataset_images": len(img_paths),
            "gate_status_counts": status_counts,
            "ready_count": ready_count,
            "total_defects_on_clean_packs": total_defects,
            "defects_per_image": round(total_defects / max(1, ready_count), 2),
            "verdicts_on_ready_packs": verdict_counts,
            "false_defective_rate": round(false_defective_rate, 4),
            "user_negatives_evaluated": len(neg_user_paths),
            "user_negatives_rejection_rate": round(user_rejection_rate, 4)
        },
        "dataset_images_details": results,
        "synthetic_control_negatives": neg_control_results,
        "user_webcam_negatives": neg_user_results
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(audit_data, f, indent=2)
    print(f"\nSaved complete Scene Gate audit report to: {out_path}")
    return audit_data


if __name__ == "__main__":
    run_scene_gate_audit()
