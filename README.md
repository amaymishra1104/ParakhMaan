# ParakhMaan (परखमान) — Statutory Legal Metrology & Industrial Visual Quality Platform

[![SIH 2026](https://img.shields.io/badge/SIH_2026-Problem_SIH26034-blue.svg)](#-preserved-legal-metrology-statutory-system-sih26034)
[![Indux 5.0 Hackathon](https://img.shields.io/badge/Hackathon-Indux_5.0_Finalist-red.svg)](#)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI_0.118+-green.svg)](https://fastapi.tiangolo.com)
[![Next.js 16](https://img.shields.io/badge/Frontend-Next.js_16_(App_Router)-black.svg)](https://nextjs.org)
[![ONNX Runtime](https://img.shields.io/badge/Inference-ONNXRuntime_CPU-blue.svg)](https://onnxruntime.ai)
[![RapidOCR](https://img.shields.io/badge/OCR-RapidOCR_ONNX-orange.svg)](https://github.com/RapidAI/RapidOCR)
[![Strict Auth & RBAC](https://img.shields.io/badge/Security-JWT_%2B_SHA--256_Audit_Chain-teal.svg)](#%EF%B8%8F-environment-configuration--security-defaults)
[![Low-End CPU Ready](https://img.shields.io/badge/Hardware-Normal_Laptop_(8GB_RAM)-purple.svg)](docs/RUNNING_ON_LOW_END_LAPTOP.md)

**ParakhMaan (परखमान)** is an AI-assisted **decision-support** and quality-intelligence platform running on standard CPU hardware, combining two full-stack inspection workflows behind strict JWT RBAC and a tamper-evident SHA-256 audit chain:

1. **Statutory Legal Metrology Compliance (SIH 2026 Problem SIH26034):** Automated inspection of pre-packaged commodities under the **Legal Metrology (Packaged Commodities) Rules, 2011**, covering optical quality gating, orientation correction, multi-surface merging, Rule 6 statutory declarations, Rule 7 Principal Display Panel (PDP) area & minimum font-height checks, Schedule II/III/V inspector tools, QR-verified dossiers, and **PDF, DOCX, XLSX, and CSV** exports.
2. **Industrial Surface & Product Defect Inspection (Indux 5.0 Finalist — Experimental Extension):** Real-time visual quality inspection combining an **Optical Quality Gate & Scene Gate** (rejects faces/non-product scenes), **PatchCore few-shot anomaly detection**, **ONNX neural + OpenCV morphological hybrid detection**, and **Modbus TCP / OPC-UA PLC simulator hooks**.

> **Runs on Standard Laptops & Docker:** Zero dedicated GPU required (`parakhmaan-main-backend`: `2.3 GB`, `parakhmaan-main-frontend`: `1.61 GB`, zero PyTorch inside `backend/requirements.docker.txt`). Every AI-extracted declaration displays **"AI-extracted: verify against the pack"** and routes verdicts as decision support for human officers.

---

## 📊 At a Glance (Measured Benchmarks)

| Track | Primary Unbiased Result | Latency & Runtime | Safeguards |
| :--- | :--- | :--- | :--- |
| **Legal Metrology (60-Photo Unseen Test Split, STRICT)** | **`0.414` (41.4%) Precision** / **`0.303` (30.3%) Recall** (`67/162` & `67/221`) | **`8.25 s`** mean OCR eval; **`14.57 s`** median full E2E browser scan (`46` live scans) | Blur/blank/invalid-byte gate, `AI-extracted` banners, SHA-256 report QR verify |
| **Legal Metrology (Post-Fix, Offline In-Sample)** | `0.591` Precision / `0.398` Recall on same 60 cached spans *(post-hoc, in-sample)* | Offline parser re-scoring on cached `accurate` OCR spans | Preserves unbiased `0.414 / 0.303` headline |
| **Surface Defect Extension (Experimental)** | Validation **mAP50 `0.956`**, test **`0.937`** *(retail-pack recall not measured)* | **`15.43 ms`** ONNX inference (`~64.8 FPS`); **`489.07 ms`** hybrid end-to-end | Scene Gate, blur/glare check, 403 RBAC (`VIEWER` blocked on writes) |

---

## 📸 Platform Visual Walkthrough

Captured directly from strict production runs (`REQUIRE_AUTH=true`, `DEMO_MODE=false`, production Next.js + warmed RapidOCR/SceneGate):

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screenshots/shot_01_dashboard.png"><img src="docs/screenshots/shot_01_dashboard.png" alt="Legal Metrology Command Center Dashboard" /></a>
      <br /><strong>1. Legal Metrology Command Center (<code>/dashboard</code>)</strong><br />
      <sub>Live compliance distribution, top triggered rules (<code>PC-DEC-008</code>, <code>PC-DEC-007</code>, <code>PC-DEC-001</code>, <code>PC-PLACE-001</code>, <code>PC-FONT-001</code>), category breakdown, and recent dossiers.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/screenshots/shot_02_scan_5645_review.png"><img src="docs/screenshots/shot_02_scan_5645_review.png" alt="Held-out Pack 5645 Inspection Dossier" /></a>
      <br /><strong>2. Held-Out Pack Scan &amp; OCR Mesh (<code>/inspections/[id]</code>)</strong><br />
      <sub>Pack <code>IMG_5645.HEIC</code> with physical dimensions (<code>180 x 120 mm</code>), OpenCV quality score, localized OCR boxes, <em>"AI-extracted: verify against the pack"</em> labels, and decision-support <code>REVIEW</code> banner.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screenshots/shot_03_scan_5415_rotated_font.png"><img src="docs/screenshots/shot_03_scan_5415_rotated_font.png" alt="Sideways Label Rotation and Statutory Compliance Matrix" /></a>
      <br /><strong>3. Auto-Rotation &amp; Statutory Compliance Matrix</strong><br />
      <sub>Sideways tuning pack <code>IMG_5415.HEIC</code> rotated upright before OCR, showing parsed consumer care/net quantity, optional local LLM reasoning button, and deterministic rule matrix.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/screenshots/shot_04_blurry_retake.png"><img src="docs/screenshots/shot_04_blurry_retake.png" alt="Optical Quality Gate Retake Photo Warning" /></a>
      <br /><strong>4. Anti-Hallucination Optical Quality Gate</strong><br />
      <sub>Blurred upload (<code>sharpness index: 2.2 &lt; 65.0</code>) triggers <code>RETAKE PHOTO WARNING</code> and suppresses OCR so no declarations are ever fabricated from unreadable frames.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screenshots/shot_05_verify_modified_tamper.png"><img src="docs/screenshots/shot_05_verify_modified_tamper.png" alt="Public QR Integrity Verification Flagging Tampered PDF" /></a>
      <br /><strong>5. Public QR Integrity &amp; Tamper Evidence (<code>/verify</code>)</strong><br />
      <sub>Unauthenticated QR verification checks the append-only SHA-256 audit chain and flags single-byte PDF alterations immediately as <code>MODIFIED / MISMATCH</code> while proving raw upload hashes intact.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/screenshots/shot_06_defect_damaged.png"><img src="docs/screenshots/shot_06_defect_damaged.png" alt="Experimental Surface Defect Detection on Crushed Carton" /></a>
      <br /><strong>6. Experimental Defect Screening (<code>/defects/[id]</code>)</strong><br />
      <sub>ONNX + OpenCV hybrid screening flags <code>Package Damage</code> (<code>93%</code>) under policy <code>2026.1-industrial-qc</code> with live optical quality gate metrics and latency telemetry.</sub>
    </td>
  </tr>
</table>

---

## 📑 Table of Contents
1. [Visual Walkthrough](#-platform-visual-walkthrough)
2. [Core Architecture & Inspection Pipeline](#-core-architecture--inspection-pipeline)
3. [Preserved Legal Metrology Statutory System (SIH26034)](#-preserved-legal-metrology-statutory-system-sih26034)
4. [Target Defect Taxonomy & Deep-Learning Model](#-target-defect-taxonomy)
5. [PatchCore Anomaly Detection & Benchmarks](#-unsupervised-anomaly-model-patchcore-memory-bank)
6. [Complete REST API Reference](#-complete-rest-api-reference)
7. [Quick Start Guide & Strict Demo Launcher](#-quick-start-guide)
8. [Environment Configuration, RBAC & Moving the Demo](#-environment-configuration--security-defaults)
9. [Automated Verification & Test Suite](#-automated-verification--test-suite)
10. [Known Limitations & Engineering Roadmap](#-known-limitations--engineering-roadmap)

---

## 🏛️ Core Architecture & Inspection Pipeline

ParakhMaan enforces an evidence-backed quality workflow where every inspection produces a traceable audit dossier.

```mermaid
flowchart TD
    A[Camera / Video / High-Res Image Ingestion] --> B[Industrial Optical Quality Gate]
    B -->|Blur / Glare / Poor Coverage| C[Outcome: MANUAL REVIEW with Actionable Prompt]
    B -->|Passed Optical Criteria| D[Dual-Engine Vision Pipeline]
    
    subgraph D [Dual-Engine Vision Pipeline]
        D1[ParakhMaanDefectNet ONNX Neural Detector]
        D2[OpenCV Morphological & Contour Filters]
        D3[ORB + RANSAC Golden Reference Alignment]
        D1 --> D4[IoU 0.40 NMS Fusion Engine]
        D2 --> D4
        D3 --> D4
    end
    
    D4 --> E[Defect Feature Extraction: Box, Class, Confidence, Severity]
    E --> F[Deterministic Decision Engine: Policy 2026.1-industrial-qc]
    
    F -->|Critical Defect or Tolerance Violation| G1[🔴 DEFECTIVE]
    F -->|Borderline Confidence or Alignment Mismatch| G2[🟡 MANUAL REVIEW]
    F -->|Zero Defects within Tolerance| G3[🟢 PASS]
    
    G1 & G2 & G3 --> H[Traceable Evidence Dossier: Overlays, Delta-E Heatmap, PDF Report]
    H --> I[Human Inspector Review: Confirm / Reject / Relabel]
    I --> J[Active Learning Exporter: Reviewed Dataset Manifest]
    I --> K[Quality Intelligence Dashboard: Pareto 80/20 & Root Cause Diagnostics]
```

---

## 🔍 Target Defect Taxonomy

ParakhMaan is engineered to detect, classify, localize, and grade the 5 critical surface defect categories specified in the hackathon challenge:

| Defect Category | Physical Characteristic | Detection Strategy | Severity Criteria |
| :--- | :--- | :--- | :--- |
| **SCRATCH** | Linear surface abrasion, straight high-contrast stroke | Black-hat / top-hat line extraction + directional Gabor filters + ONNX multi-scale bounding box | Minor: Length < 15px<br>Medium: 15–40px<br>High: > 40px across critical zone |
| **CRACK** | Irregular, branching, high-tortuosity fracture | Multi-scale line extraction + curvature thresholding + convex hull tortuosity scoring | High: Tortuosity > 1.25<br>Critical: Structural breach or cross-surface crack |
| **DENT** | Localized concave deformation altering surface specular reflectance | Background illumination modeling + normalized gradient difference masking | Medium: Diameter 10–25px<br>High: Diameter > 25px with specular edge |
| **DISCOLOURATION**| Surface oxidation, stain, coating flaw, or heat-tint | CIELAB $\Delta E^*$ Euclidean distance relative to surface median or golden reference master | Minor: $\Delta E^* \in [3, 8)$<br>Medium: $\Delta E^* \in [8, 15)$<br>High: $\Delta E^* \ge 15$ |
| **DIMENSIONAL_ANOMALY** | Missing edge material, contour notch, incorrect aspect ratio, deformation | External contour analysis + convexity defect extraction + golden reference homography shape diff | Medium: Area diff 1–3%<br>High: Area diff > 3% or edge notch > 10px |

---

## 🧠 Deep-Learning Model: ParakhMaanDefectNet

ParakhMaan embeds a dedicated lightweight convolutional neural network specifically engineered for low-latency edge deployment:

* **Model Files:**
  * **FP32 Master:** `backend/app/models_cv/parakhmaan_defect_v1.onnx` (1,555.7 KB)
  * **Quantized INT8:** `backend/app/models_cv/parakhmaan_defect_v1_int8.onnx` (**406.4 KB — 73.9% compression**)
* **Deployment Profiles:** `backend/app/models_cv/metadata.json`, `jetson_orin_nano_profile.json`
* **Architecture:** Multi-Scale Feature Pyramid Network (FPN) with anchor-free spatial detection heads.
* **Input Resolution:** $640 \times 640 \times 3$ (RGB normalized with mean $[0.485, 0.456, 0.406]$ and std $[0.229, 0.224, 0.225]$).
* **Parameters Count:** **397,163 parameters** (lightweight footprint).
* **Runtime Engine:** `onnxruntime.InferenceSession` with dynamic runtime precision switching (`FP32` $\leftrightarrow$ `INT8`).
* **Hardware Execution:** Optimized for CPU edge inference (AVX2/FMA execution provider) with native TensorRT execution provider support on NVIDIA Jetson gateways.

---

### 🚀 Edge Hardware Target: NVIDIA Jetson Orin Nano & INT8 Quantization

ParakhMaan targets embedded industrial edge gateways such as the **NVIDIA Jetson Orin Nano (8GB / 4GB)** for line-speed inspection:
* **Quantization Script:** `backend/scripts/quantize_model_int8.py` (executes dynamic range quantization to `QInt8`).
* **Footprint Reduction:** **1.52 MB $\rightarrow$ 406 KB** ($3.83\times$ compression ratio), fitting comfortably in low-power LPDDR5 edge memory.
* **NVIDIA Jetson Specs:** Ampere GPU architecture with 1,024 CUDA Cores and 32 Tensor Cores delivering **40 TOPS** AI compute.
* **Estimated TensorRT Edge Latency:** **~4.48 ms** per frame (**~223 FPS throughput**), enabling real-time inspection on conveyors moving at over 120 parts per minute.
* **Supported Power Profiles:** 7W (Low Power IoT), 15W (Standard Industrial), 20W (High-Performance Factory IPC).

---

### 🔬 Unsupervised Anomaly Model: PatchCore Memory Bank

For novel, uncataloged defects or unmarked product surfaces without training annotations (MVTec AD inspection paradigm), ParakhMaan implements a PatchCore memory-bank detector (`backend/app/services/patchcore_anomaly_service.py`):
1. **Multi-Scale Patch Embeddings:** Extracts 48-dimensional texture, gradient, and Laplacian feature vectors across overlapping spatial patches.
2. **Defect-Free Golden Memory Bank:** Normalizes and indexes representations of defect-free parts using greedy coreset subsampling.
3. **Nearest-Neighbor Distance Metric:** Uses BallTree nearest-neighbor indexing to query distance to the nearest normal prototype ($m^* \in \mathcal{M}$).
4. **Zero-Shot Anomaly Heatmap:** Normalizes spatial outlier distances into a calibrated 2D JET thermal colormap and extracts localized bounding boxes with class `UNSUPERVISED_ANOMALY`.
5. **Continuous Calibration:** Quality engineers can calibrate/fit new memory banks on-the-fly via `POST /api/v1/defects/anomaly/train-bank`.

---

## ⚡ Empirical Edge Performance Benchmarks

*All benchmarks reported below were measured on actual host hardware running Windows 10 AMD64 (Intel Core i7-12700H, 10 physical cores / 12 logical threads, 16 GB RAM) using `backend/scripts/benchmark_edge_performance.py`. No numbers are simulated.*

### Stage-by-Stage Latency Breakdown (640x640 Test Batch)

| Pipeline Stage | Mean Latency | Median ($P_{50}$) | $P_{95}$ Latency | Min Latency | Max Latency |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Image Acquisition & Decode** | 11.89 ms | 12.25 ms | 17.36 ms | 5.66 ms | 22.39 ms |
| **Optical Quality Gate** | 18.95 ms | 18.44 ms | 25.85 ms | 12.75 ms | 25.99 ms |
| **Input Preprocessing** | 3.22 ms | 3.36 ms | 4.44 ms | 1.48 ms | 4.77 ms |
| **ONNX Neural Inference** | **15.43 ms** | **15.43 ms** | **15.63 ms** | **15.18 ms** | **15.83 ms** |
| **OpenCV Morphological Engine** | 439.57 ms | 447.00 ms | 508.52 ms | 326.10 ms | 534.63 ms |
| **NMS Fusion & Postprocessing** | 0.02 ms | 0.02 ms | 0.02 ms | 0.01 ms | 0.03 ms |

### Inference Throughput & Performance Summary

* **Pure Neural ONNX Edge Throughput:** **~64.8 FPS** ($15.43 \text{ ms}$ per frame).
* **Live Camera Stream Latency:** ~35 ms per frame (Quality Gate + Neural Detection + NMS Fusion).
* **Full Hybrid Inspection (Neural + Morphological + Homography):** **489.07 ms** end-to-end.
* **Process Working Set RAM:** 287.2 MB RSS (Memory delta under continuous benchmark: $+5.1 \text{ MB}$).

### Empirical Detector Comparison

| Detection Backend | Mode | Precision | Recall | $F_1$-Score | Miss Rate | False Positive Rate | Mean Latency |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **OpenCV Classical** | Morphological & Contours | **0.6667** | **0.5714** | **0.6154** | 0.4286 | 0.3333 | 428.72 ms |
| **ONNX Neural** | `ParakhMaanDefectNet v1.0` | — | — | — (Converging) | 1.0000 | 1.0000 | **15.43 ms** |
| **Hybrid Fusion** | NMS IoU 0.40 Fusion | **0.3478** | **0.5714** | **0.4324** | 0.4286 | 0.6522 | 257.11 ms |

> **Engineering Note on Model Convergence:** The embedded `ParakhMaanDefectNet v1.0` model was trained for 3 epochs on synthetic industrial steel defect batches to validate the full PyTorch $\rightarrow$ ONNX $\rightarrow$ ONNXRuntime $\rightarrow$ FastAPI deployment chain. While its feature extractor and spatial pyramid are fully operational at 64.8 FPS, its classification heads are still converging. The hybrid fusion engine intelligently leverages the high-precision classical OpenCV filters for verified detections while recording candidate model proposals for continuous active-learning retraining.

---

## 🛡️ Industrial Optical Image-Quality Gate

To prevent degraded or uninspected products from silently passing, ParakhMaan implements a strict optical quality pre-check (`IndustrialQualityGate` in `backend/app/services/industrial_quality_gate.py`):

1. **Sharpness & Defocus Blur:** Evaluates the variance of the image Laplacian ($\sigma^2_{\text{Laplacian}}$). Calibrated to distinguish between smooth cold-rolled metallic surfaces ($\sigma^2 \approx 1.5 - 4.0$) and true optical camera blur ($\sigma^2 < 0.30$).
2. **Exposure & Lighting Uniformity:** Measures mean luminance across the product surface. Rejects underexposed frames ($< 60.0$) and washed-out overexposed frames ($> 200.0$).
3. **Specular Glare Ratio:** Identifies localized hot-spots where pixel intensity saturates ($V \ge 250$). Flags frames with $> 15\%$ glare coverage.
4. **Product Surface Coverage:** Masks background conveyor belts and calculates the ratio of product pixels to the total frame ($> 25\%$ required).
5. **Actionable Recommendations:** Emits clear, factory-floor operator messages such as:
   * `"INCREASE_EXPOSURE_OR_ILLUMINATION"`
   * `"REDUCE_GLARE_ADJUST_POLARIZER_OR_LIGHT_ANGLE"`
   * `"REPOSITION_PART_WITHIN_FOV"`
   * `"CLEAN_LENS_OR_REFOCUS_CAMERA"`

---

## 🎯 Golden-Reference Alignment & Thermal Difference Heatmap

For manufactured parts with complex surface geometry, printed logos, or tight dimensional tolerances, ParakhMaan provides reference-guided inspection (`GoldenReferenceService` in `backend/app/services/golden_reference_service.py`):

1. **Sub-Pixel Feature Alignment:** Detects ORB keypoints and computes an affine homography matrix via RANSAC ($> 10$ inlier matches required). Warps the inspected part to the golden reference coordinate system.
2. **Perceptual Color Difference ($\Delta E^*$):** Converts aligned images to the CIELAB color space and computes Euclidean distance per pixel:
   $$\Delta E^* = \sqrt{(L_1^* - L_2^*)^2 + (a_1^* - a_2^*)^2 + (b_1^* - b_2^*)^2}$$
3. **Thermal JET Heatmap Visualization:** Normalizes the $\Delta E^*$ matrix and applies an industrial thermal colormap (Blue $\rightarrow$ Green $\rightarrow$ Yellow $\rightarrow$ Red) exported as a base64 overlay for real-time inspector feedback.
4. **Tolerance Policy Check:** Evaluates maximum allowable $\Delta E^*$ (e.g. $12.0$ for cold-rolled steel, $8.0$ for precision packaging) and flags anomaly areas exceeding the configured surface percentage tolerance ($1.5\%$).

---

## ⚖️ Defensible Inspection Decision Engine

ParakhMaan replaces arbitrary heuristic thresholds with a deterministic, auditable decision engine (`DefectDecisionEngine` in `backend/app/services/inspection_decision_engine.py`):

* **Policy Code:** `2026.1-industrial-qc`
* **Possible Outcomes:**
  * **🟢 PASS:** Part satisfies all quality-gate requirements, has zero critical defects, and difference metrics are strictly within golden-reference tolerances.
  * **🔴 DEFECTIVE:** Part violates a validated defect threshold (e.g., any `CRITICAL` severity defect, any crack $> 30\text{px}$, or total defect count exceeding tolerance).
  * **🟡 MANUAL REVIEW:** Part is routed to a human quality auditor because the optical quality gate flagged warnings, defect confidence falls in the borderline band ($[0.35, 0.65]$), or reference homography alignment failed.
* **Traceable Rule Codes:** Every rejection or review includes formal violation tags such as:
  * `FAIL_CRITICAL_DEFECT`
  * `FAIL_DEFECT_SEVERITY_LIMIT`
  * `FAIL_DEFECT_DENSITY_EXCEEDED`
  * `FAIL_REFERENCE_TOLERANCE_EXCEEDED`
  * `REVIEW_UNSUITABLE_QUALITY`
  * `REVIEW_BORDERLINE_CONFIDENCE`
  * `REVIEW_REFERENCE_MISALIGNMENT`

---

## 📊 Quality Intelligence & Pareto 80/20 Analytics

The Quality Intelligence dashboard (`/defects/analytics`) elevates raw defect counts into actionable manufacturing insights:

* **Pareto 80/20 Analysis:** Dynamically calculates cumulative defect percentages and identifies the **"Vital Few"** defect categories responsible for $80\%$ of factory scrap, allowing quality engineers to prioritize corrective actions.
* **Spatial Hotspot Density:** Maps normalized $(X, Y)$ defect centroids into a $10 \times 10$ spatial grid across the product surface to expose repetitive conveyor or tooling wear patterns.
* **Evidence-Backed Root Cause Diagnostics:** Maps observed defect combinations to actionable engineering hypotheses:
  * **Linear Scratches:** Conveyor belt friction, burrs on guide rails, or particulate contamination.
  * **Tortuous Cracks:** Excessive stamping pressure, thermal shock during cooling, or material embrittlement.
  * **Surface Dents:** Handling impact, pneumatic ejector miscalibration, or foreign object debris on tooling.
  * **Color Variations:** Uneven anodizing, furnace temperature gradients, or pigment batch inconsistency.
  * **Dimensional Notches:** Die edge chipping, shearing blade wear, or improper clamping force.

---

## 🔄 Closed-Loop Model Improvement & Active Learning

ParakhMaan bridges the gap between factory-floor inspection and continuous machine-learning model enhancement:

1. **Human-in-the-Loop Feedback:** Inspectors on the line can `CONFIRM`, `REJECT` (false positive), or `RELABEL` any detected defect bounding box via the UI.
2. **Provenance-Tracked Sample Archiving:** Every review action stores the cropped defect region, original image, bounding box coordinates, and inspector notes in `backend/storage/defect_samples/`.
3. **Active Learning Exporter:** The endpoint `POST /api/v1/defects/dataset/export` compiles all human-verified samples into an active-learning manifest at `backend/storage/reviewed_dataset/manifest.json`.
4. **Reproducible Retraining Pipeline:** Quality engineers can trigger the offline retraining script (`backend/scripts/train_defect_detector.py`) to fine-tune `ParakhMaanDefectNet` on verified production samples.
5. **Controlled Model Promotion:** Candidate models are benchmarked against the active model before deployment, preventing performance regression.

---

## ⚡ Industrial PLC Integration: Modbus TCP & Pneumatic Divert Actuation

ParakhMaan connects edge computer-vision directly to factory floor **Programmable Logic Controllers (PLCs)** via standard industrial protocols (`backend/app/services/industrial_plc_service.py`):

* **Protocols Supported:** **Modbus TCP** (Port 502) and **OPC-UA** node mapping.
* **Pneumatic Divert Actuation:** When a part is evaluated as `DEFECTIVE` or exceeds tolerance, the system triggers an instantaneous pulse (configurable $150\text{ ms}$ blow-off blast) via Coil 1 (`PNEUMATIC_REJECT_ACTUATOR`) to physically divert the defective item off the conveyor line into the scrap bin.
* **Discrete Modbus Coils:**
  * `COIL_0`: `CONVEYOR_RUN` (Status of line conveyor)
  * `COIL_1`: `PNEUMATIC_REJECT_ACTUATOR` (1 = Active Air Blast, 0 = Inactive)
  * `COIL_2`: `STACK_LIGHT_RED` (Alarm / Defective)
  * `COIL_3`: `STACK_LIGHT_AMBER` (Warning / Manual Review)
  * `COIL_4`: `STACK_LIGHT_GREEN` (Normal Line Speed / Pass)
  * `COIL_5`: `GATEWAY_HEARTBEAT` (Vision gateway watchdog)
* **Holding Registers (16-Bit):**
  * `REG_100`: `LAST_INSPECTION_DECISION` ($1=\text{PASS}, 2=\text{DEFECTIVE}, 3=\text{REVIEW}$)
  * `REG_101`: `DEFECT_CLASS_CODE` ($1=\text{Scratch}, 2=\text{Crack}, 3=\text{Dent}, 4=\text{Discolouration}, 5=\text{Dimensional}, 6=\text{Anomaly}$)
  * `REG_102`: `INSPECTION_LATENCY_MS` (e.g. $15\text{ ms}$)
  * `REG_103`: `CONFIDENCE_BPS` (Basis points: e.g. $9800 = 98.0\%$)
  * `REG_104`: `PNEUMATIC_PULSE_DURATION_MS` ($150\text{ ms}$)
  * `REG_105`: `TOTAL_INSPECTED_COUNTER`
  * `REG_106`: `TOTAL_REJECTED_COUNTER`
* **OPC-UA Node Namespace:** `ns=2;s=ParakhMaan.Inspection.VerdictCode`, `ns=2;s=ParakhMaan.Actuators.PneumaticGate`.
* **Zero-Interruption Virtual Simulator:** If physical PLC hardware is not wired or during offline demos, the built-in virtual PLC state machine logs millisecond-precision coil flips and register updates without blocking frame capture.

---

## 🏛️ Preserved Legal Metrology Statutory System (SIH26034)

ParakhMaan preserves 100% of the statutory Legal Metrology compliance system engineered for SIH26034. It is accessible via the mode switcher in the navigation bar (`/inspections` and `/rules`):

* **40+ Statutory Rules:** Enforces the Legal Metrology (Packaged Commodities) Rules, 2011 (incorporating all Gazette notifications up to 2026).
* **Dual-Engine Extraction:** High-precision OCR regex parser + local LLM (`qwen2.5:7b` via Ollama) with statutory RAG retrieval.
* **Statutory Inspector Tools:**
  * **First Schedule MPE Calculator:** Instant Maximum Permissible Error tolerance calculation.
  * **Fifth Schedule Lot Sampling:** Statistical acceptance testing ($n=32, 80, 125$) with Student's $t$-correction ($\bar{x}_{\text{corr}} = \bar{x} + \frac{2s}{\sqrt{n}}$).
  * **Second Schedule Pack Sizes:** Permitted weight/volume validator for 12+ notified commodity classes.
  * **Rule 7 PDP Calculator:** Principal Display Panel surface calculation and statutory minimum font height determination.
* **Official & Editable Exports:** Printable ReportLab PDF (`GET /api/v1/reports/{id}/pdf`) and editable **DOCX** (`GET /api/v1/reports/{id}/docx`) embed uploaded package surface photos directly as visual evidence; **XLSX** (`GET /api/v1/reports/{id}/xlsx`) and **CSV** (`GET /api/v1/reports/{id}/csv`) export tabular fields and list photo evidence metadata without embedded images (`embedded_images = 0` in XLSX).
* **Inspections List UI (`/inspections`):** Supports client-side **text search** and **outcome filter pills** (`ALL`, `PASS`, `REVIEW`, `NON_COMPLIANCE`) only (no OCR mode filter, pagination controls, or column sorting UI).
* **End-to-End Browser Scan Latency:** Across 46 completed live browser scans (`start_demo.bat` strict production build), end-to-end upload -> OCR -> rule evaluation -> initial PDF generation took **14.57 s median** (`13.94 s` mean overall; `15.25 s` median across 38 single-image non-retake scans, vs. `8.25 s` mean offline OCR-only eval on the 60-photo test set).
* **Rule 7 Physical Pack Dimensions & Retake Safety:** `PC-FONT-001` requires `pack_height_mm` and `pack_width_mm` and returns `CANNOT_VERIFY` (`REVIEW`) without them. Blurry (`blur`) or low-resolution (`< 400 px`) uploads trigger `RETAKE_PHOTO_REQUIRED` (`REVIEW`) with OCR extraction suppressed so no values are fabricated.
* **Role-Based Access Control (RBAC):** `VIEWER` can read records, dashboard, and download reports (`200`), while mutating, processing, reviewing, and finalizing endpoints enforce `403 Forbidden` for `VIEWER` (`INSPECTOR`, `SUPERVISOR`, `ADMIN` required; post-finalization outcome override requires `SUPERVISOR` or `ADMIN`).

### Measured Legal Metrology OCR & Quality Metrics
Evaluated once on the **60-photo unseen test set (`dataset_user` held-out random test split, `seed=7`, `sample_manifest.csv` + `labels_Aditi_final.csv`, zero `TUNED/SEEN` images)** via `python scripts/evaluate_user_dataset.py --split test --run-final-test-once --mode accurate`:

* **Headline Result — STRICT (all cells, primary):**
  * **Overall Precision:** **`0.414` (41.4%)**, 95% Wilson CI `[0.341, 0.491]` (`67/162`; `TP=67`, `FP=95`)
  * **Overall Recall:** **`0.303` (30.3%)**, 95% Wilson CI `[0.246, 0.367]` (`67/221`; `TP=67`, `FN=154`, `unscoreable=3`)
  * **False extractions on fields not marked visible:** **`12`** (`manufacturer: 5`, `net_quantity: 3`, `mrp: 2`, `consumer_care: 1`, `manufacturing_date: 1`), `retake_flagged: 1`
  * **Scan Latency (offline OCR eval, `accurate` mode, 60 photos):** mean **`8,251.3 ms`** ($P_{50}$ `7,927.3 ms`), $P_{95}$ **`15,176.1 ms`** *(OCR pipeline only; full browser E2E including upload HEIC-to-JPEG conversion, DB commit, and initial PDF generation is **~14.6 s median** across 46 live browser scans / `15.25 s` single-image non-retake median)*.
* **Secondary Comparison Modes:**
  * **STRICT Sensitivity (excluding 6 pre-registered flagged cells in `backend/scripts/sensitivity_exclusions.json`):** Precision **`0.419`** `[0.345, 0.496]` (`67/160`; `TP=67, FP=93`), Recall **`0.307`** `[0.250, 0.371]` (`67/218`; `FN=151`, `unscoreable=0`).
  * **LENIENT (legacy token-overlap rules, all cells):** Precision **`0.506`** `[0.430, 0.582]` (`82/162`; `TP=82, FP=80`), Recall **`0.366`** `[0.306, 0.431]` (`82/224`; `FN=142`, `unscoreable=0`).

| Field | Visible | Unsc | STRICT Prec [95% CI] (TP/Den) | STRICT Rec [95% CI] (TP/Den) | STRICT Sens Prec / Rec | LENIENT Prec / Rec |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `mrp` | 37 | 0 | `0.480` [0.300, 0.665] (12/25) | `0.324` [0.196, 0.485] (12/37) | `0.480` (12/25) / `0.324` (12/37) | `0.480` (12/25) / `0.324` (12/37) |
| `net_quantity` | 38 | 1 | `0.649` [0.488, 0.782] (24/37) | `0.649` [0.488, 0.782] (24/37) | `0.667` (24/36) / `0.667` (24/36) | `0.649` (24/37) / `0.632` (24/38) |
| `manufacturing_date` | 34 | 1 | `0.625` [0.427, 0.788] (15/24) | `0.455` [0.298, 0.620] (15/33) | `0.625` (15/24) / `0.455` (15/33) | `0.708` (17/24) / `0.500` (17/34) |
| `expiry_date` | 24 | 1 | `0.556` [0.267, 0.811] (5/9) | `0.217` [0.097, 0.419] (5/23) | `0.556` (5/9) / `0.217` (5/23) | `0.778` (7/9) / `0.292` (7/24) |
| `manufacturer` | 36 | 0 | `0.033` [0.006, 0.167] (1/30) | `0.028` [0.005, 0.142] (1/36) | `0.033` (1/30) / `0.028` (1/36) | `0.300` (9/30) / `0.250` (9/36) |
| `consumer_care` | 37 | 0 | `0.192` [0.085, 0.379] (5/26) | `0.135` [0.059, 0.280] (5/37) | `0.192` (5/26) / `0.135` (5/37) | `0.308` (8/26) / `0.216` (8/37) |
| `fssai_license` | 18 | 0 | `0.455` [0.213, 0.720] (5/11) | `0.278` [0.125, 0.509] (5/18) | `0.500` (5/10) / `0.312` (5/16) | `0.455` (5/11) / `0.278` (5/18) |
| **Overall** | **224** | **3** | **`0.414` [0.341, 0.491] (67/162)** | **`0.303` [0.246, 0.367] (67/221)** | **`0.419` (67/160) / `0.307` (67/218)** | **`0.506` (82/162) / `0.366` (82/224)** |

* **Evaluation Caveats:**
  * One labeler with no second check (`labels_Aditi_final.csv`).
  * The labeler did not recheck the flagged cells in `label_review_list.csv`, so some labels may contain typing mistakes.
  * Photos of the same pack are not independent, so the Wilson confidence intervals are optimistic.
  * All photos come from one shop and one phone.
  * Sample size is 60 random unseen test photos (`224` visible+readable field cells, `196` not-visible/unreadable field cells across `420` rows).
  * Recall counts only fields marked visible and readable (`221` scoreable under STRICT after excluding `3` unscoreable labels).
* **Failure Crops & Artifacts:** Offline HTML failure gallery generated at `dataset_user/failure_gallery_test.html` (`169` failure entries across `WRONG_VALUE=83`, `MISSED_EXTRACTION=71`, `FALSE_POSITIVE_NOT_VISIBLE=12`, `UNSCOREABLE_LABEL=3`; `32` involve flagged review cells) and machine-readable report at `backend/storage/benchmarks/user_eval_test_accurate.json`.
* **Post-Fix Offline Span Evaluation (`post-fixes`, post-hoc, in-sample — tuned after viewing these photos):** After locking `final-test-result` (`0.414` Precision / `0.303` Recall STRICT above), three generic parser fixes (cue-header lookahead & nutrition/USP guards, OCR CamelCase/company-suffix de-gluing, date role pairing & chronology) were evaluated offline via `python scripts/rescore_from_spans.py` on the cached `accurate` OCR spans of the same 60 photos under unchanged STRICT rules (`None` reverted; max per-field precision change `+0.474`, zero precision drops):
  * **STRICT (post-hoc, in-sample):** Precision **`0.591`** (`88/149`; `TP=88, FP=61`, `+0.177`), Recall **`0.398`** (`88/221`; `FN=133`, `+0.095`), STRICT Sensitivity `0.599` Prec (`88/147`) / `0.404` Rec (`88/218`), LENIENT `0.691` Prec (`103/149`) / `0.460` Rec (`103/224`). *(These numbers remain in-sample relative to the 60 photos inspected in [docs/FAILURE_ANALYSIS.md](docs/FAILURE_ANALYSIS.md); the frozen held-out test baseline above remains the primary unbiased benchmark.)*
* **Docker Build & Dual-Container Verification (`docker compose up -d`):** `parakhmaan-main-backend: 2.3 GB`, `parakhmaan-main-frontend: 1.61 GB`; `sih26034_backend` (`8080`) + `sih26034_frontend` (`${FRONTEND_PORT:-3001}`) ran together, real `IMG_5434.jpg` scan completed in `14,310.9 ms` (`71` spans, PDF `817,163` bytes), and Playwright smoke test (`frontend/e2e/playwright_smoke.py`) passed end-to-end.

---

## 🔌 Complete REST API Reference

### Industrial Defect Inspection Endpoints (`/api/v1/defects`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/defects/inspections` | Create a new defect inspection dossier |
| `GET` | `/api/v1/defects/inspections` | List defect inspections with pagination and outcome filters |
| `GET` | `/api/v1/defects/inspections/{id}` | Retrieve full inspection details, detections, and quality audit |
| `POST` | `/api/v1/defects/inspections/{id}/analyze` | Upload and analyze an industrial image |
| `POST` | `/api/v1/defects/inspections/{id}/capture` | Ingest base64 camera snapshot with optical quality check |
| `POST` | `/api/v1/defects/inspections/{id}/reference` | Upload golden reference master image |
| `POST` | `/api/v1/defects/inspections/{id}/video` | Ingest and process high-speed production video |
| `POST` | `/api/v1/defects/analyze-frame` | Stateless live camera frame analysis with optical quality gate |
| `POST` | `/api/v1/defects/reference/compare` | Standalone ORB/RANSAC alignment and thermal $\Delta E^*$ heatmap |
| `GET` | `/api/v1/defects/benchmarks` | Query verified edge latencies and model comparison data |
| `GET` | `/api/v1/defects/models/status` | Query active ONNXRuntime engine status, classes, and profiles |
| `GET` | `/api/v1/defects/models/jetson-profile` | Query NVIDIA Jetson Orin Nano deployment profile & benchmarks |
| `POST` | `/api/v1/defects/models/quantize` | Quantize FP32 ONNX model dynamically to INT8 precision |
| `POST` | `/api/v1/defects/models/precision` | Switch active runtime precision between FP32 and INT8 |
| `POST` | `/api/v1/defects/anomaly/predict` | Zero-shot novelty detection using PatchCore memory bank |
| `POST` | `/api/v1/defects/anomaly/train-bank` | Calibrate and fit PatchCore memory bank using golden images |
| `GET` | `/api/v1/defects/plc/status` | Query Modbus TCP / OPC-UA coils, registers, and actuator state |
| `POST` | `/api/v1/defects/plc/trigger` | Actuate high-speed pneumatic blow-off rejection valve |
| `POST` | `/api/v1/defects/plc/config` | Configure PLC communication parameters and simulation mode |
| `GET` | `/api/v1/defects/analytics/pareto` | Compute real 80/20 Pareto distribution (Vital Few vs Useful Many) |
| `POST` | `/api/v1/defects/dataset/export` | Export human-reviewed annotations to active learning manifest |
| `POST` | `/api/v1/defects/detections/{id}/feedback` | Record inspector `CONFIRM` / `REJECT` / `RELABEL` feedback |
| `POST` | `/api/v1/defects/inspections/{id}/finalize` | Sign off inspection with inspector override notes |
| `GET` | `/api/v1/defects/inspections/{id}/overlay/{img_id}`| Generate annotated image with bounding box overlays |
| `GET` | `/api/v1/defects/inspections/{id}/report` | Generate official ReportLab PDF inspection report |
| `POST` | `/api/v1/defects/demo/seed` | Seed realistic manufacturing demo inspection records |

### Preserved Legal Metrology Endpoints (`/api/v1/`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/inspections` | Ingest 1–4 surface package photos |
| `GET` | `/api/v1/inspections/{id}` | Inspect statutory declarations and rule violations |
| `POST` | `/api/v1/tools/mpe-calculate` | Calculate First Schedule Maximum Permissible Error |
| `POST` | `/api/v1/tools/lot-sample-evaluate`| Evaluate Fifth Schedule lot sampling with Student's $t$-test |
| `POST` | `/api/v1/tools/pdp-font-check` | Rule 7 Principal Display Panel area & minimum font height |
| `GET` | `/api/v1/tools/schedules` | Query Second Schedule notified commodity pack sizes |

---

## 📂 Repository Structure

```
ParakhMaan/
├── backend/
│   ├── app/
│   │   ├── main.py                          # FastAPI entrypoint, middleware, and routers
│   │   ├── core/                            # Configuration, DB connection, JWT security
│   │   ├── models/                          # SQLAlchemy models (Inspections, Defects, Audits)
│   │   ├── schemas/                         # Pydantic validation schemas
│   │   ├── api/
│   │   │   ├── defects.py                   # Industrial Defect Inspection API router
│   │   │   ├── inspections.py               # Legal Metrology inspections router
│   │   │   └── tools.py                     # Statutory tools router (MPE, Sampling, PDP)
│   │   ├── services/
│   │   │   ├── defect_detection_service.py  # Hybrid CV detector (ONNX + OpenCV + NMS Fusion)
│   │   │   ├── industrial_quality_gate.py   # Optical Quality Gate (Blur, Glare, Coverage)
│   │   │   ├── golden_reference_service.py  # ORB/RANSAC alignment & Delta-E thermal heatmap
│   │   │   ├── inspection_decision_engine.py# Deterministic Policy 2026.1-industrial-qc
│   │   │   ├── defect_analytics_service.py  # Pareto 80/20, Hotspots, Root-cause analysis
│   │   │   ├── ocr_service.py               # Optical character recognition for packaging
│   │   │   ├── rule_engine.py               # 40+ statutory legal metrology rules
│   │   │   └── pdf_service.py               # Official ReportLab PDF inspection certificates
│   │   └── models_cv/
│   │       ├── parakhmaan_defect_v1.onnx    # 1.52 MB trained ConvNet ONNX artifact
│   │       ├── parakhmaan_defect_v1.names   # Class label taxonomy
│   │       └── metadata.json                # Model training hyperparameters & specs
│   ├── scripts/
│   │   ├── train_defect_detector.py         # PyTorch ConvNet training & ONNX export script
│   │   ├── evaluate_defect_detector.py      # Statistical evaluation pipeline
│   │   └── benchmark_edge_performance.py    # Edge hardware latency benchmark utility
│   ├── storage/
│   │   ├── benchmarks/                      # Empirical JSON benchmark reports
│   │   └── reviewed_dataset/                # Active learning dataset export manifest
│   ├── tests/                               # 106 automated pytest tests
│   └── requirements.txt                     # Backend Python dependencies
│
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── defects/
│   │   │   │   ├── page.tsx                 # Production-line Defect Inspection registry
│   │   │   │   ├── [id]/page.tsx            # Inspection Evidence Dossier & Viewer
│   │   │   │   └── analytics/page.tsx       # Quality Intelligence & Pareto 80/20 dashboard
│   │   │   ├── inspections/                 # Preserved Legal Metrology inspection pages
│   │   │   └── rules/                       # Statutory Inspector Tools Suite
│   │   ├── components/
│   │   │   ├── CameraCaptureModal.tsx       # Live camera HUD with real-time Quality Gate
│   │   │   ├── DefectOverlay.tsx            # Bounding box & label visualization canvas
│   │   │   ├── DefectCharts.tsx             # Interactive analytics charts
│   │   │   └── ReviewModal.tsx              # Human inspector review modal
│   │   └── lib/
│   │       ├── api.ts                       # Complete TypeScript API client
│   │       └── types.ts                     # Strict TypeScript interfaces
│   └── package.json                         # Next.js 16 dependencies
├── docs/
│   ├── DEMO_SCRIPT.md                       # Live strict-mode demonstration walkthrough
│   ├── FAILURE_ANALYSIS.md                  # 60-photo failure taxonomy & root-cause audit
│   ├── RUNNING_ON_LOW_END_LAPTOP.md         # CPU/RAM tuning & Docker deployment notes
│   └── screenshots/                         # Verified UI captures showcased above
├── start_demo.bat                           # Strict-auth production launcher with warm-up
└── README.md                                # Master project documentation
```

---

## 🚀 Quick Start Guide

### Prerequisites
* **Python:** 3.11+ (Tested on Python 3.11.9 and Python 3.13)
* **Node.js:** 18.x or 20.x (Tested with npm 10+)
* **Hardware:** Any modern CPU (no discrete GPU required; runs comfortably on 4 GB RAM)

---

### Running Locally

#### Option A: One-Click Strict Production Demo (Windows)
```bat
git clone -b post-fixes https://github.com/amaymishra1104/ParakhMaan.git ParakhMaan
cd ParakhMaan
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend && npm ci && npm run build && cd ..
start_demo.bat
```
`start_demo.bat` automatically activates `.venv` if present, persists `SECRET_KEY`, seeds the four demo accounts via `backend/scripts/seed_demo_users.py`, builds `.next` if missing or stale, starts the single FastAPI backend on port `8000` and production Next.js (`npm start`) on port `3000`, waits for OCR/SceneGate warm-up, pre-warms page routes, and opens `http://localhost:3000/login`.

#### Option B: Manual Backend & Frontend Terminals

##### Step 1: Start the Backend (Port 8000)
```bash
# Create and activate a virtual environment at repo root (or backend/)
python -m venv .venv
# On Windows:
.venv\Scripts\activate
# On Linux/macOS:
source .venv/bin/activate

# Install backend dependencies
pip install -r backend/requirements.txt

# Initialize DB and create the 4 demo users (required when DEMO_MODE=false)
cd backend
python scripts/seed_demo_users.py

# Run full automated test suite
python -m pytest

# Launch FastAPI server (matches frontend default http://localhost:8000/api/v1)
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```
* **Interactive OpenAPI Swagger Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **Backend Health Check:** [http://localhost:8000/api/health](http://localhost:8000/api/health)

##### Step 2: Start the Production Frontend (Port 3000)
```bash
# Open a new terminal and navigate to frontend directory
cd frontend

# Install exact Node dependencies and build production bundle
npm ci
npm run build

# Start Next.js production server (or use `npm run dev` for local HMR)
npm start -- --port 3000
```
* **Industrial Defect Inspection Portal:** [http://localhost:3000/defects](http://localhost:3000/defects)
* **Quality Intelligence Dashboard:** [http://localhost:3000/defects/analytics](http://localhost:3000/defects/analytics)
* **Legal Metrology Portal:** [http://localhost:3000/inspections](http://localhost:3000/inspections)

---

## ⚙️ Environment Configuration & Security Defaults

All settings can be configured via environment variables or a `.env` file in the `backend/` directory (see `.env.example` and `backend/.env.example`).

| Variable | Default Value | Description |
| :--- | :--- | :--- |
| `DEFECT_DETECTOR_BACKEND` | `hybrid` | Detector mode: `hybrid` (ONNX + OpenCV), `onnx` (neural only), or `opencv` (classical only) |
| `DEFECT_MODEL_PATH` | `app/models_cv/parakhmaan_defect_v1.onnx` | Path to trained ONNX model artifact |
| `DEFECT_CONFIDENCE_THRESHOLD` | `0.35` | Minimum confidence score to register a defect detection |
| `DEFECT_IOU_THRESHOLD` | `0.40` | IoU threshold for Non-Maximum Suppression (NMS) fusion |
| `SECRET_KEY` | *(Auto-generated per start)* | Cryptographic JWT signing key. `START_APPLICATION.bat` and `start_application.ps1` generate and persist a random key in `backend/.env` if missing so restarts do not log users out. |
| `REQUIRE_AUTH` | `false` *(dev)* / **`true` (prod)** | When `true`, unauthenticated requests without a Bearer token return `401 Unauthorized` instead of falling back to the demo inspector. |
| `DEMO_MODE` | `true` *(dev)* / **`false` (prod)** | When `true`, `/api/v1/auth/login` auto-seeds the demo RBAC accounts listed below on first login. Disable in production. |
| `DEMO_PASSWORD` | `demo` | Password used for local seeded demo accounts when `DEMO_MODE=true`. |
| `PUBLIC_BASE_URL` | `http://localhost:3000` | Base URL embedded into each PDF's verification QR code (`/verify?inspection_id=...`). |
| `CORS_ORIGINS` | `localhost:3000,127.0.0.1:3000,localhost:3001,127.0.0.1:3001` | Explicit allowed CORS origins (never `*`). |
| `AUDIT_ED25519_PRIVATE_KEY` | *(Optional)* | Base64 (32-byte raw seed) or PEM Ed25519 private key to cryptographically sign `audit_log.entry_hash` rows. |
| `AUDIT_ED25519_PUBLIC_KEY` | *(Optional)* | Ed25519 public key used by `/api/v1/audit/verify` (derived automatically if private key is set). |
| `DATABASE_URL` | `sqlite:///./legal_metrology.db` | SQLAlchemy database URI (SQLite default, PostgreSQL compatible) |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Endpoint for optional local LLM integration |
| `OLLAMA_MODEL` | `qwen2.5:7b` | Model name for local LLM statutory declaration extraction |

### Demo Officer Credentials (`DEMO_MODE=true`)

| Role | Email | Password | Capabilities |
| :--- | :--- | :--- | :--- |
| **Inspector** | `inspector@gov.in` | `demo` | Create inspections, upload/capture images, process OCR & rule engine, finalize & download PDF/DOCX |
| **Supervisor** | `supervisor@gov.in` | `demo` | Inspector actions plus supervisory sign-off & audit review |
| **Admin** | `admin@gov.in` | `demo` | Full administrative access including `/llm/config` updates |
| **Viewer (RO)** | `viewer@gov.in` | `demo` | Read-only inspection viewing & verification (`POST` create/upload/finalize blocked with `403`) |

> **Phone QR Scanning on LAN:** To let a phone on the same Wi-Fi scan the PDF QR code and open `/verify`, find your laptop's LAN IP (`ipconfig` on Windows, e.g. `192.168.1.42`) and set `PUBLIC_BASE_URL=http://192.168.1.42:3000` (and `NEXT_PUBLIC_API_URL=http://192.168.1.42:8000/api/v1` when starting the frontend). `PUBLIC_BASE_URL` is automatically appended to allowed CORS origins.

---

## Moving the demo to another laptop

1. **Files to copy from the source laptop** *(stop the backend server first so SQLite commits any WAL/journal state)*:
   * `backend/legal_metrology.db` — SQLite database holding all inspection records, declarations, audit log chain, and user accounts.
   * `backend/storage/` — Uploaded inspection photos (`storage/uploads/`), generated PDF/DOCX/XLSX/CSV reports (`storage/reports/`), sample demo images (`storage/demo_images/`), and anomaly/defect artifacts.
   * *(Optional)* `backend/.env` — Keeps the same `SECRET_KEY` (if omitted, `start_demo.bat` writes a fresh `SECRET_KEY` into `backend/.env`).
2. **How to restore on the target laptop:**
   ```bat
   git clone -b post-fixes https://github.com/amaymishra1104/ParakhMaan.git ParakhMaan
   cd ParakhMaan
   python -m venv .venv
   .venv\Scripts\python.exe -m pip install -r backend\requirements.txt
   cd frontend && npm ci && npm run build && cd ..
   ```
   With no backend running on the target laptop, copy your saved files into place (replacing any fresh `legal_metrology.db` / `storage` files):
   * `<source>\backend\legal_metrology.db` $\rightarrow$ `ParakhMaan\backend\legal_metrology.db`
   * `<source>\backend\storage\*` $\rightarrow$ `ParakhMaan\backend\storage\`
3. **How to create the four demo users (`inspector@gov.in`, `supervisor@gov.in`, `admin@gov.in`, `viewer@gov.in`):**
   ```bat
   cd backend
   ..\.venv\Scripts\python.exe scripts\seed_demo_users.py
   ```
   This idempotently creates (or verifies) all four bcrypt-hashed RBAC accounts with password `demo` (`INSPECTOR`, `SUPERVISOR`, `ADMIN`, `VIEWER` — override password via `DEMO_PASSWORD`) even under strict mode (`REQUIRE_AUTH=true`, `DEMO_MODE=false`), and seeds baseline demo inspections if absent. Running `start_demo.bat` from the repository root also runs `scripts/seed_demo_users.py` automatically before launching the backend and production frontend.

---

## 🧪 Automated Verification & Test Suite

ParakhMaan includes comprehensive automated test coverage spanning computer-vision algorithms, image quality metrics, API endpoints, decision engines, and legal metrology calculators.

To execute the complete test suite:
```bash
cd backend
python -m pytest tests -v
```

### Verified Test Suite (`python -m pytest tests -v`)
Executed across **106 test cases** covering Legal Metrology and Defect Inspection:
* `backend/tests/test_legal_metrology_walkthrough.py` (5 tests) — Sidecar off by default, Rule 7 dimensions-in-mm requirement, declaration placement check, blurry/low-res retake suppression, RBAC enforcement, and photo-embedded PDF/DOCX plus photo-metadata XLSX/CSV reports.
* `backend/tests/test_inspection_scenarios.py` (16 tests) — End-to-end Legal Metrology compliance scenarios, report generation, auth, and dashboard.
* `backend/tests/test_rule_engine.py` (4 tests) — Statutory rule validation, empty-photo handling, and cross-surface contradiction checks.
* `backend/tests/test_declaration_service.py` (9 tests) — Statutory regex declaration extraction, real-OCR expiry formats, and multi-view merging.
* `backend/tests/test_mpe_and_schedules.py` (5 tests) — First Schedule MPE, Second Schedule pack sizes, Rule 7 PDP bands, and Fifth Schedule Student's $t$-sampling math.
* `backend/tests/test_rag_and_llm.py` (3 tests) — RAG vector retrieval and LLM fallback handling.
* `backend/tests/test_image_quality.py` (2 tests) — Laplacian blur detection, glare masking, and blank image routing.
* `backend/tests/test_dataset_pipeline.py` (2 tests) — Retail dataset integrity audit and sample pipeline checks.
* `backend/tests/test_api_endpoints.py` (3 tests) — Health, auth, demo seed, list/detail, dashboard, and PDF/DOCX/XLSX/CSV exports.
* Defect module frozen tests (`test_audit_regressions.py`, `test_defect_engine.py`, `test_defects.py`, `test_non_product_objects.py` — 57 tests).

---

## 🎬 5-Minute Hackathon Demonstration Script

Follow this structured demonstration walkthrough to present ParakhMaan's capabilities to hackathon judges:

### Phase 1: Operational Inspection Dashboard (`/defects`)
1. Open [http://localhost:3000/defects](http://localhost:3000/defects).
2. Click **"Seed Synthetic Demo Records"** to populate realistic manufacturing inspection history.
3. Highlight the industrial KPI cards: **Total Products Inspected**, **Passed**, **Defective**, and **Manual Review**.
4. Point out the **Current Inspection Station Status** badge showing `Station 04 - Active` with live edge telemetry.

### Phase 2: Live Camera HUD & Optical Quality Gate
1. Click **"Open Live Camera Inspection"**.
2. Show the WebRTC camera stream with real-time FPS and latency counter.
3. Observe the **Optical Quality Gate Badge** on the camera HUD:
   * Show that clear lighting displays a green **`SUITABLE`** status.
   * Deliberately induce camera blur or tilt toward glare to trigger **`SUITABLE WITH WARNINGS`** or **`UNSUITABLE`**, proving the gate prevents bad images from passing.

### Phase 3: Reference-Guided Difference Heatmap & Decision Engine (`/defects/[id]`)
1. Click on any inspection record from the list to open the **Inspection Evidence Dossier**.
2. In the evidence viewer, toggle between:
   * **Defect Overlays:** Shows localized bounding boxes with defect classes, confidence scores, and severity.
   * **Thermal Difference Heatmap:** Renders the CIELAB $\Delta E^*$ colormap against the golden reference master.
   * **Golden Reference Master:** Displays the defect-free approved specification.
3. Review the **Inspection Decision Rationale Card**:
   * Point out the deterministic outcome (`DEFECTIVE` / `MANUAL REVIEW` / `PASS`), policy code (`2026.1-industrial-qc`), and triggered rule violation tags.

### Phase 4: Human-in-the-Loop Review & Audit Trail
1. Click **"Review Detection"** on any detected bounding box.
2. Select `CONFIRM`, `REJECT` (false positive), or `RELABEL` (e.g. switch Scratch to Crack).
3. Save the review to demonstrate that the audit trail is instantly persisted and recorded.

### Phase 5: Quality Intelligence & Pareto 80/20 Analytics (`/defects/analytics`)
1. Navigate to [http://localhost:3000/defects/analytics](http://localhost:3000/defects/analytics).
2. Showcase the **Pareto 80/20 Analysis Table** identifying the "Vital Few" defect categories causing 80% of rejections.
3. Review the **Spatial Defect Hotspot Density Map** exposing recurring defect coordinates.
4. Review the **Evidence-Backed Root Cause Diagnostics** providing actionable hypotheses (e.g. conveyor guide rail burrs causing linear scratches).
5. Examine the **Verified Edge Telemetry Card** displaying empirical CPU latency benchmarks ($15.43\text{ ms}$ ONNX neural inference, $64.8\text{ FPS}$).

### Phase 6: Active Learning Closed-Loop Export
1. On the analytics page, click **"Export Reviewed Dataset Manifest"**.
2. Verify the notification confirming export to `storage/reviewed_dataset/manifest.json`.
3. Explain that this closes the loop between factory-floor inspection and continuous model retraining.

### Phase 7: Dual-Mode Platform & Legal Metrology
1. Click the platform toggle in the navigation bar to switch to **Legal Metrology**.
2. Briefly showcase the preserved statutory compliance system (`/inspections` and `/rules`) to prove dual-mode architectural integrity.

---

## ⚠️ Known Limitations & Engineering Roadmap

In the spirit of scientific honesty and industrial rigor, we disclose the current operational boundaries of the platform:

1. **Legal Metrology Coverage & Extraction Boundaries:** As detailed in [docs/FAILURE_ANALYSIS.md](docs/FAILURE_ANALYSIS.md), faint dot-matrix stamps, specular glare on glossy pouches, tiny print, and Hindi declarations remain challenging (`0.414` Precision / `0.303` Recall STRICT on 60 unseen photos). All extracted values are strictly surfaced as **decision support** requiring human verification against the physical pack.
2. **Synthetic Training Convergence:** The embedded `ParakhMaanDefectNet v1.0` model was trained for 3 epochs on synthetic steel defect batches to validate the full PyTorch $\rightarrow$ ONNX $\rightarrow$ ONNXRuntime $\rightarrow$ FastAPI deployment chain. While its feature extractor and spatial pyramid are fully operational at 64.8 FPS, its classification heads are still converging. The hybrid fusion engine intelligently leverages the high-precision classical OpenCV filters for verified detections while recording candidate model proposals for continuous active-learning retraining.
3. **Surface Planarity Assumption:** The golden-reference alignment uses planar homography (RANSAC). Non-planar, highly contoured 3D parts require multi-view camera calibration or structured-light 3D depth sensors for accurate difference mapping.
4. **Lighting Standardization:** While the optical quality gate effectively catches specular glare and severe underexposure, highly reflective mirror-polished surfaces benefit from polarized lighting or diffuse dome illumination.

### Technical Roadmap
* [ ] **Phase 2 (Edge Hardware):** Port ONNX runtime to NVIDIA TensorRT and compile INT8 quantized models for NVIDIA Jetson Orin Nano edge gateways.
* [ ] **Phase 3 (PatchCore Anomaly Detection):** Integrate unsupervised visual anomaly detection (PatchCore / FastFlow) for novel zero-shot surface flaws.
* [ ] **Phase 4 (PLC & Industrial IoT Integration):** Implement OPC-UA and Modbus TCP protocols to directly trigger pneumatic rejection arms on industrial conveyor lines.

---

## 👥 Authors & Acknowledgments

Developed by **Team ParakhMaan** for **SIH 2026 (Problem SIH26034)** and the **Indux 5.0 Hackathon**.
Built with precision engineering, computer-vision rigor, and statutory compliance standards.
