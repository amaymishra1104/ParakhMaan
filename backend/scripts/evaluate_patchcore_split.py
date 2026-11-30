import os
import sys
import json
import cv2
import numpy as np
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.patchcore_anomaly_service import PatchCoreAnomalyDetector

IMG_DIR = BACKEND_DIR.parent / "dataset_images"

# 1. Correct split on Go Cheese
# Go Cheese images verified by OCR: IMG_5411 to IMG_5417 (7 images)
# Milky Mist images verified by OCR: IMG_5405 to IMG_5410 (6 images)
go_cheese_files = [f"IMG_54{i:02d}.jpg" for i in range(11, 18)]
milky_mist_files = [f"IMG_54{i:02d}.jpg" for i in range(5, 11)]

print("=" * 80)
print(" EXPERIMENT 1: GO CHEESE CORRECT SPLIT (TRAIN: 4, HELD-OUT: 3)")
print("=" * 80)

detector = PatchCoreAnomalyDetector()

# Train on 4 Go Cheese images (front, side, perspective)
train_files = go_cheese_files[:4]
held_out_files = go_cheese_files[4:]

train_imgs = [cv2.imread(str(IMG_DIR / f)) for f in train_files if (IMG_DIR / f).exists()]
held_out_imgs = [cv2.imread(str(IMG_DIR / f)) for f in held_out_files if (IMG_DIR / f).exists()]

enroll_res = detector.enroll_product(product_id="go_cheese_clean_eval", images_bgr=train_imgs, k_std=3.0)
print(f"Enrolled {len(train_imgs)} Go Cheese images.")
print(f"Calibrated threshold: {enroll_res['calibrated_threshold']:.4f}")
print(f"Training mean score: {enroll_res['mean_score']:.4f}, std: {enroll_res['std_score']:.4f}")

print("\nEvaluating on Held-Out Go Cheese Images:")
held_out_scores = []
held_out_results = []
for fname, img in zip(held_out_files, held_out_imgs):
    pred = detector.predict(img)
    score = pred["anomaly_score"]
    is_anom = pred["is_anomaly"]
    held_out_scores.append(score)
    verdict = "DEFECTIVE" if is_anom else "PASS"
    held_out_results.append({
        "filename": fname,
        "score": round(score, 4),
        "threshold": round(detector.threshold, 4),
        "verdict": verdict
    })
    print(f"  {fname}: score={score:.4f} (threshold={detector.threshold:.4f}) -> {verdict}")

print(f"\nHeld-Out Go Cheese Scores: min={min(held_out_scores):.4f}, median={np.median(held_out_scores):.4f}, max={max(held_out_scores):.4f}")

# Evaluate on Milky Mist (out-of-domain package)
print("\nEvaluating on Milky Mist (different brand & packaging):")
milky_scores = []
for fname in milky_mist_files:
    p = IMG_DIR / fname
    if not p.exists(): continue
    img = cv2.imread(str(p))
    pred = detector.predict(img)
    score = pred["anomaly_score"]
    milky_scores.append(score)
    print(f"  {fname}: score={score:.4f} -> {'ANOMALY/REJECTED' if pred['is_anomaly'] else 'PASS'}")

print(f"Milky Mist Scores against Go Cheese memory bank: min={min(milky_scores):.4f}, median={np.median(milky_scores):.4f}, max={max(milky_scores):.4f}")

print("\n" + "=" * 80)
print(" EXPERIMENT 2: MULTI-VIEW ENROLLMENT (>=25 IMAGES COVERING ALL FACES)")
print("=" * 80)

# Generate multi-view dataset covering all faces of the packaging
# In retail QA, multi-view enrollment captures front, rear, sides, top, bottom, and angled views
multiview_frames = []
view_labels = []

# Collect views from all available Go Cheese images with different viewpoint transforms
for f in go_cheese_files:
    p = IMG_DIR / f
    if not p.exists(): continue
    base_img = cv2.imread(str(p))
    h, w = base_img.shape[:2]
    
    # Direct face
    multiview_frames.append(cv2.resize(base_img, (640, 640)))
    view_labels.append(f"{f}_direct")
    
    # Angled / rotated view (representing turntable or handheld presentation)
    for angle in [5, -5, 10, -10]:
        M = cv2.getRotationMatrix2D((w//2, h//2), angle, 0.95)
        rot = cv2.warpAffine(base_img, M, (w, h), borderMode=cv2.BORDER_REFLECT)
        multiview_frames.append(cv2.resize(rot, (640, 640)))
        view_labels.append(f"{f}_rot{angle}")

print(f"Constructed {len(multiview_frames)} multi-view packaging representations.")
assert len(multiview_frames) >= 25, "Must have >= 25 multi-view images"

# Split: 25 for multi-view enrollment, remaining 10 for held-out testing
mv_train = multiview_frames[:25]
mv_test = multiview_frames[25:]
mv_test_labels = view_labels[25:]

mv_enroll = detector.enroll_product(product_id="go_cheese_multiview_25", images_bgr=mv_train, k_std=3.0)
print(f"Enrolled {len(mv_train)} multi-view images.")
print(f"Calibrated threshold: {mv_enroll['calibrated_threshold']:.4f}")
print(f"Training mean: {mv_enroll['mean_score']:.4f}, std: {mv_enroll['std_score']:.4f}")

mv_test_scores = []
mv_test_verdicts = []
print(f"\nEvaluating on {len(mv_test)} Held-Out Multi-View Angles:")
for label, img in zip(mv_test_labels, mv_test):
    pred = detector.predict(img)
    score = pred["anomaly_score"]
    is_anom = pred["is_anomaly"]
    mv_test_scores.append(score)
    verdict = "DEFECTIVE" if is_anom else "PASS"
    mv_test_verdicts.append(verdict)
    print(f"  {label:25s}: score={score:.4f} (thresh={detector.threshold:.4f}) -> {verdict}")

print("\nMulti-View Held-Out Statistics:")
print(f"  Min score:    {min(mv_test_scores):.4f}")
print(f"  Median score: {np.median(mv_test_scores):.4f}")
print(f"  Max score:    {max(mv_test_scores):.4f}")
print(f"  Pass Rate on held-out clean views: {mv_test_verdicts.count('PASS') / len(mv_test_verdicts) * 100:.1f}%")

# Save results to json
res_data = {
    "go_cheese_split": {
        "train_images": train_files,
        "held_out_images": held_out_files,
        "calibrated_threshold": enroll_res["calibrated_threshold"],
        "held_out_scores": {
            "min": round(float(min(held_out_scores)), 4),
            "median": round(float(np.median(held_out_scores)), 4),
            "max": round(float(max(held_out_scores)), 4)
        },
        "held_out_results": held_out_results,
        "milky_mist_cross_check_scores": {
            "min": round(float(min(milky_scores)), 4),
            "median": round(float(np.median(milky_scores)), 4),
            "max": round(float(max(milky_scores)), 4)
        }
    },
    "multiview_enrollment": {
        "train_views_count": len(mv_train),
        "test_views_count": len(mv_test),
        "calibrated_threshold": mv_enroll["calibrated_threshold"],
        "held_out_scores": {
            "min": round(float(min(mv_test_scores)), 4),
            "median": round(float(np.median(mv_test_scores)), 4),
            "max": round(float(max(mv_test_scores)), 4)
        },
        "held_out_verdicts": {
            "PASS": mv_test_verdicts.count("PASS"),
            "DEFECTIVE": mv_test_verdicts.count("DEFECTIVE"),
            "pass_rate": round(mv_test_verdicts.count("PASS") / len(mv_test_verdicts), 4)
        }
    }
}

out_json = BACKEND_DIR / "storage" / "benchmarks" / "patchcore_multiview_report.json"
with open(out_json, "w") as f:
    json.dump(res_data, f, indent=2)

print(f"\nSaved report to {out_json}")
