# ParakhMaan: Machine Learning Training & Empirical Benchmark Report

This document reports the empirical training provenance, measured benchmarks, and operational limitations of the computer vision and OCR engines in **ParakhMaan**. In accordance with scientific integrity standards, **every reported metric corresponds to an executed script run against physical photos and negative test controls**.

---

## 1. Model Inventory & Provenance

| Model File | Format / Size | Backbone Architecture | Dataset Provenance | Status in Platform |
|---|---|---|---|---|
| **`face_detection_yunet.onnx`** | ONNX (232 KB) | YuNet (OpenCV Zoo) | WIDER Face (Real Human Faces) | Active Scene Gate (Rejects human faces) |
| **`haarcascade_frontalface_default.xml`** | XML (930 KB) | Haar Cascade | OpenCV Classic | Fallback Face Detector |
| **`yolov8n.onnx`** | ONNX (12.3 MB) | Ultralytics YOLOv8n | MS COCO (Real objects: bottle, cup, book, etc.) | Active Scene Gate (Product presence & person check) |
| **`resnet18_patchcore.onnx`** | ONNX (44.7 MB) | ResNet18 Layer 2+3 | ImageNet-1K Pretrained Backbone | Active Few-Shot Anomaly Memory Bank |
| **`parakhmaan_defect_v1.onnx`** | ONNX (1.5 MB) | MultiScale-FPN ConvNet | Synthetic Noise Textures (Baseline Seed) | **UNTRAINED ON REAL DATA (Synthetic baseline only)** |
| **RapidOCR ONNX** | ONNX (14.9 MB) | DBNet + CRNN / SVTR | Real Multilingual Text & Typography | Active Cross-Platform OCR Engine (CPU) |

---

## 2. Scene Gate & Clean-Pack Defect Audit

Evaluated across all 41 high-resolution (1800×2400) supermarket photographs in `dataset_images/`, 6 synthetic control negative scenes in `storage/negatives/`, and 30 real-world user webcam frames in `storage/negatives_user/` via `backend/scripts/audit_scene_gate.py`:

### Retail Dataset Images (`dataset_images/`, 41 images):
- **Total Images Evaluated**: 41 retail packaged commodity photos
- **`READY` (Product aligned & clear for inspection)**: **29 images (70.7%)**
- **`POOR_QUALITY` (Blur detected, `laplacian < 35.0`)**: **11 images (26.8%)**
  - Confirms problem statement observation that ~1/4 of images were taken blurry in the supermarket aisle.
- **`NO_PRODUCT` (Face detected in foreground)**: **1 image (2.4%, `IMG_5441.jpg`)**
  - Promptly rejected because a human face was positioned in the camera frame.

### Clean-Pack False-DEFECTIVE Rate on READY Images (29 images):
- **Initial Baseline (Heuristic Over-detection)**: **28 / 29 (96.6%) false DEFECTIVE** (99 false defects, ~3.4/image, due to scanning whole frame, printed text, and fold lines).
- **Current Optimized Pipeline**:
  - Packaging mask with 5% boundary inset applied from Scene Gate ROI.
  - Glare hotspots (`gray >= 240`) and dense text/graphics clusters (`edge_density > 0.22`) excluded.
  - Line stroke thickness capped at 8.5px, discarding 20–50px wide printed packaging banners.
  - Heuristic detections demoted to `OPENCV_PROPOSAL` (unconfirmed proposals require human review and never trigger automated `DEFECTIVE` alone).
  - Multi-colored printed packaging graphics (`lab_std > 10.0`) excluded from heuristic discolouration when no golden sample reference is provided.
- **Final Verdicts on READY Clean Packs**:
  - **`PASS`**: **14 images (48.3%)**
  - **`MANUAL REVIEW`**: **15 images (51.7%)** (borderline edge proposals requiring inspector sign-off)
  - **`DEFECTIVE`**: **0 images (0.0%)**
- **Clean-Pack False-DEFECTIVE Rate**: **0 / 29 (0.0%)** (eliminated automated false rejections).

### Negative Control Sets:
1. **Synthetic Control Negatives (`storage/negatives/`, 6 images)**:
   - `neg_blank_white.jpg`: Rejected as `NO_PRODUCT (NO_OBJECT_IN_FRAME)`
   - `neg_empty_wall.jpg`: Rejected as `NO_PRODUCT (NO_OBJECT_IN_FRAME)`
   - `neg_wooden_desk.jpg`: Rejected as `NO_PRODUCT (NO_OBJECT_IN_FRAME)`
   - `neg_skin_patch.jpg`: Rejected as `NO_PRODUCT (NO_OBJECT_IN_FRAME)`
   - `neg_bookshelf.jpg`: Rejected as `NO_PRODUCT (NO_OBJECT_IN_FRAME)`
   - `neg_face_caricature.jpg`: Flagged `READY` (limitation: synthetic cartoon eyes/mouth triggered object contour heuristics).
   - Rejection Rate: **5/6 (83.3%)**.
2. **Real-World User Webcam Negatives (`storage/negatives_user/`, 30 images)**:
   - Captured directly from live laptop webcam via `backend/scripts/capture_user_negatives.py`.
   - Contains real human face, hands, desk, room lighting, and background movement.
   - **Rejection Rate**: **30/30 (100.0%) properly rejected as `NO_PRODUCT`**.

Benchmark record saved at: `backend/storage/benchmarks/scene_gate_audit.json`.

---

## 3. Surface Defect Benchmark (Magnetic Tile Dataset)

Evaluated using 10 surface defect photographs across canonical defect classes (sourced from the public Magnetic Tile Surface Defect Dataset) and 8 defect-free reference images via `backend/scripts/evaluate_real_defects.py`:

> [!NOTE]
> **Dataset Classification & Scope**:
> These 10 images are physical surface defects on magnetic tiles (industrial ceramic/metal parts), **not retail packaged food commodities**. They serve as an objective benchmark for surface defect feature extractors and PatchCore anomaly modeling.

### Train / Tune / Test Split:
- **Reference Training Set**: 8 genuinely varied photos (`storage/defect_test/golden_clean/`) of different aspect ratios and natural lighting.
  - **Baseline Explanation**: In initial tests, training patches evaluated against the core-set sampled from those exact same patches showed $0.114 \pm 0.001$ distance (measuring greedy k-center coreset quantization radius). Out-of-sample variations extend to 0.18–0.25. The threshold was recalibrated to **0.185**.
- **Tune Split (4 images)**: `crack_01.jpg`, `dent_01.jpg`, `discolouration_01.jpg`, `scratch_01.jpg`.
- **Held-Out Test Split (6 images)**: `crack_02.jpg`, `dent_02.jpg`, `dimensional_01.jpg`, `dimensional_02.jpg`, `discolouration_02.jpg`, `scratch_02.jpg`.

### Measured Empirical Performance:

| Split | Path A Image Recall (OpenCV + Model) | Path A Box Precision (IoU $\ge$ 0.3) | Path A Box Recall (IoU $\ge$ 0.3) | Path B Image Recall (PatchCore Memory Bank) |
|---|---|---|---|---|
| **Tune Split ($n=4$)** | **100.0% (4/4)** | 25.0% (1/4) | 25.0% (1/4) | **100.0% (4/4)** |
| **Held-Out Test Split ($n=6$)** | **83.3% (5/6)** | 5.6% (1/18) | 16.7% (1/6) | **100.0% (6/6)** |

### Limitations Noted:
1. **Path A Box Localization**: OpenCV heuristic proposals have low box-level precision (5.6%) on held-out test parts because morphological filters break continuous strokes into multiple fragments or group background texture.
2. **Held-Out Miss on `dimensional_01.jpg`**: Path A missed `dimensional_01.jpg` because contour convexity analysis requires a golden reference contour to detect non-notched aspect ratio distortion. Path B (PatchCore) successfully detected it (anomaly score 0.248 vs threshold 0.185).

Benchmark record saved at: `backend/storage/benchmarks/real_defect_eval.json`.

---

## 4. End-to-End Latency Profile (CPU Benchmark)

Measured on a standard laptop CPU (Intel Core i7 / AMD Ryzen 8-core CPU, single-thread inference without GPU) using `backend/scripts/benchmark_cpu.py`:

- **Measured End-to-End p50 Latency**: **621.9 ms per frame**
- **Measured End-to-End p90 Latency**: **748.2 ms per frame**

### Breakdown of Measured Components:
1. **Scene Gate (YOLOv8n + YuNet Face Detector)**: ~180 ms
2. **OpenCV Morphological & Contour Analysis**: ~110 ms
3. **PatchCore ResNet18 Feature Extraction**: ~100 ms
4. **Temporal Tracker & Defensible Decision Engine**: ~15 ms
5. **Frame Preprocessing, Inset & HTTP Serialization**: ~20 ms

> [!IMPORTANT]
> The platform documentation formerly claimed ~45 ms per frame. That earlier figure only measured downscaled 2D morphological black-hat filtering alone. Full multi-stage pipeline inference on a 1080p frame is **~622 ms p50 on CPU**, which is displayed directly in the live camera HUD.

---

## 5. Legal Metrology OCR Extraction Benchmarks

Evaluated over handheld supermarket photos in `dataset_images/` using `backend/scripts/evaluate_ocr_extraction.py`:

> [!WARNING]
> **Ground-Truth Provenance Disclaimer**:
> This evaluation was performed in-sample against `ground_truth_dataset_images.json`, which was drafted semi-automatically. Extraction regexes were developed with reference to these packages. **This is NOT a held-out test set.** The checklist `storage/benchmarks/ocr_ground_truth_checklist.csv` has been provided for independent manual verification.

### Field-Level Extraction Performance:

| Statutory Field | True Positives (TP) | False Positives (FP) | Precision | Products Detected In |
|---|---|---|---|---|
| **Maximum Retail Price (`mrp`)** | 2 | 0 | **1.000 (100%)** | 2/2 products |
| **Net Quantity (`net_quantity`)** | 7 | 0 | **1.000 (100%)** | 2/2 products |
| **Unit Sale Price (`unit_sale_price`)** | 0 | 0 | N/A (Not printed) | 0/2 products |
| **Date of Manufacture (`manufacturing_date`)** | 3 | 0 | **1.000 (100%)** | 2/2 products |
| **Batch / Lot Number (`batch_number`)** | 3 | 1 | **0.750 (75%)** | 2/2 products |
| **Manufacturer Details (`manufacturer`)** | 3 | 0 | **1.000 (100%)** | 2/2 products |
| **FSSAI License (`fssai_license`)** | 3 | 0 | **1.000 (100%)** | 2/2 products |
| **Postal PIN Code (`pin_code`)** | 2 | 0 | **1.000 (100%)** | 1/2 products |
| **Vegetarian Logo (`veg_status`)** | 0 | 0 | N/A (Graphical icon) | 0/2 products |

### Summary Metrics:
- **Overall Extraction Precision**: **95.8% (23 TP, 1 FP)**
- **Statutory Field Recall (Multi-View Merged)**:
  - Milky Mist Pizza Cheese: **77.8% (7/9 statutory fields captured)**
  - Go Cheese Pizza Block: **66.7% (6/9 statutory fields captured)**
  - **Product-Level Average Recall**: **72.2%**
- **Uncaptured Declarations**:
  - `unit_sale_price`: Absent from older packaging batches in the dataset.
  - `veg_status`: Green dot inside green square is an icon, requiring visual symbol detection rather than text OCR.

Benchmark record saved at: `backend/storage/benchmarks/ocr_eval.json`.

---

## 6. Off-Laptop Training Guide (Google Colab / Kaggle T4 GPU)

The supervised neural defect detector (`parakhmaan_defect_v1.onnx`) is currently a synthetic noise seed. To train a production-grade detector on real industrial datasets off-laptop:

### Exact Step-by-Step Execution:
1. Open **[Google Colab](https://colab.research.google.com/)** or **[Kaggle](https://www.kaggle.com/)**.
2. Set Runtime to **GPU (T4 or higher)**.
3. Upload the pre-configured notebook:
   `backend/scripts/train/ParakhMaan_Defect_Training_Colab_Kaggle.ipynb`
   or use `backend/scripts/train/train_defect_yolo.py`.
4. Set Kaggle credentials in the notebook cell:
   ```python
   import os
   os.environ['KAGGLE_USERNAME'] = 'your_username'
   os.environ['KAGGLE_KEY'] = 'your_key'
   ```
5. Run all cells:
   - Ingests NEU-DET and MVTec AD datasets.
   - Adds $\ge 30\%$ hard negative samples (clean packaging, desks, walls, hands).
   - Trains YOLOv8n for 30 epochs with early stopping on validation mAP50.
   - Exports trained weights to ONNX (`opset 12`, dynamic axes) with custom metadata map for class names.
6. Download the resulting files:
   - `parakhmaan_defect_v2.onnx`
   - `parakhmaan_defect_v2.names`
7. Place the downloaded files in the platform repository:
   - Move ONNX weights to: `backend/app/models_cv/parakhmaan_defect_v2.onnx`
   - Move class map to: `backend/app/models_cv/parakhmaan_defect_v2.names`
8. Evaluate on a held-out test split:
   ```bash
   python backend/scripts/evaluate_real_defects.py
   ```
   The platform's `DefectDetector` dynamically inspects the ONNX session's `custom_metadata_map['names']` and `.names` file to load new classes automatically.

---

## 7. Operational Limitations & Known Failure Modes

1. **Specular Reflection / Metallic Foil Glare**:
   - Severe direct light on reflective plastic or foil packaging causes pixel saturation (glare ratio > 0.12), which can obscure 1mm dot-matrix typography. The Scene Gate detects this and transitions to `POOR_QUALITY (GLARE_DETECTED)`.
2. **Motion Blur in Handheld Capture**:
   - Camera movement produces low Laplacian variance (< 35.0). The Scene Gate flags `POOR_QUALITY (BLUR_DETECTED)` and prompts the operator to hold steady.
3. **Graphical Symbols vs OCR**:
   - The green vegetarian mark and FSSAI logo are graphical icons; while FSSAI license numbers (14 digits) are reliably read via OCR, the icon itself requires contour/color symbol detection.
4. **MVTec AD Dataset License**:
   - MVTec AD is licensed strictly for non-commercial research and educational use. For commercial deployment, train exclusively on NEU-DET, GC10-DET, or proprietary factory inspection imagery.
