# ParakhMaan System Architecture

**ParakhMaan** is an enterprise AI platform combining statutory **Legal Metrology (Packaged Commodities) Rules, 2011 compliance inspection** (SIH 2026 Problem SIH26034) with an industrial **Defect Inspection & Anomaly Detection module** (Indux 5.0 Finalist).

---

## 1. High-Level Architecture Block Diagram

```mermaid
graph TD
    User["Inspector / Factory Line (Webcam / Upload / Mobile)"] --> Frontend["Next.js Frontend (Port 3000)"]
    Frontend --> REST["FastAPI Backend (Port 8000)"]

    subgraph "Legal Metrology Pipeline (SIH26034)"
        REST --> Preproc["Image Preprocessing (LAB-CLAHE, Glare/Shadow Filter)"]
        Preproc --> Orient["Orientation Detector (0° / 90° / 180° / 270°)"]
        Orient --> RapidOCR["RapidOCR Engine (ONNX Runtime CPU)"]
        RapidOCR --> DeclExtract["Statutory Declaration Extraction (Regex & Multiline)"]
        DeclExtract --> Multiview["Multi-View Product Merging (Front + Back + Sides)"]
        Multiview --> RuleEngine["Deterministic Rule Engine (PCR 2011)"]
        RuleEngine --> PDP["Rule 7 PDP & Font-Height Calculator"]
        RuleEngine --> MPE["Schedule III & IV MPE Calculator"]
        RuleEngine --> Sched2["Schedule II Standard Packs Checker"]
        RuleEngine --> ReportGen["Report Exporter (PDF / DOCX / XLSX / CSV)"]
    end

    subgraph "Industrial Defect Inspection (Indux 5.0)"
        REST --> SceneGate["Pre-Inspection Scene Gate"]
        SceneGate --> FaceFilter["YuNet / Haar Face Rejection"]
        SceneGate --> SkinFilter["YCrCb + HSV Hand/Skin Rejection"]
        SceneGate --> YOLOObj["YOLOv8n Product ROI Segmentation"]
        
        SceneGate --> DefectEngine["Defect Detection Engine"]
        DefectEngine --> YOLOv8["YOLOv8n ONNX Defect Detector"]
        DefectEngine --> PatchCore["PatchCore Few-Shot Anomaly (ResNet18 ONNX)"]
        DefectEngine --> OpenCV["OpenCV Proposal Heuristics"]
        
        DefectEngine --> Temporal["Session Temporal Tracker (IoU Match & Smoothing)"]
        Temporal --> PLC["Industrial PLC Actuation Signal"]
    end
```

---

## 2. Legal Metrology Data Flow

```
Camera / Upload -> Preprocessing -> Orientation Detection -> RapidOCR (ONNX)
   -> Declaration Extraction (MRP, USP, Net Qty, Dates, Mfg Address, FSSAI, Veg Mark)
   -> Multi-View Product Merging (stitches multiple photos of the same item)
   -> Deterministic Rule Engine
      -> Rule 6 Statutory Mandates
      -> Rule 7 PDP Area & Min Font Size
      -> Schedule II Standard Quantity Check
      -> Schedule III/IV MPE Error Tolerance
   -> Statutory Inspection Report (PDF / DOCX / XLSX / CSV)
```

---

## 3. Industrial Defect Inspection Data Flow

```
Live Video Frame -> Scene Gate (rejects faces, loose hands, empty background)
   -> Product Packaging ROI Clamped
   -> Parallel Inference:
      1. Supervised YOLOv8n ONNX (Scratch, Crack, Dent, Discolouration, Dimensional)
      2. PatchCore Unsupervised Anomaly Engine (ResNet18 Layer 2+3 + Coreset Memory Bank)
      3. Morphological Line & Shading Proposals (Demoted, requires confirmation)
   -> Session Temporal Tracker (eliminates 1-frame transient flicker)
   -> Industrial Verdict (PASS / REVIEW / DEFECTIVE)
   -> Industrial PLC Actuation Signal
```

---

## 4. Key Subsystem Responsibilities

1. **`app/services/scene_gate.py`**:
   Ensures that only inspectable product surfaces reach the defect detector. Rejects human faces, arms/hands entering the frame, or empty room backgrounds. Returns `READY`, `NO_PRODUCT`, or `POOR_QUALITY`.

2. **`app/services/patchcore_anomaly_service.py`**:
   Extracts mid-level perceptual features using an exported ResNet18 ONNX model, projects to 64 dims, and maintains an enrolled memory bank per product. Detects novel manufacturing defects without requiring defect training labels.

3. **`app/services/ocr_service.py`**:
   RapidOCR running on ONNX Runtime CPU. Emits zero fake spans and dynamically rotates sideways packaging labels.

4. **`app/services/declaration_service.py`**:
   Deterministic extractor for MRP, USP, Net Quantity, Dates, Manufacturer address with 6-digit PIN code, FSSAI 14-digit license, and Veg status. Stitches multiple product photos using `merge_multi_view_declarations`.

5. **`app/services/rule_engine.py` & `pdp_calculator.py`**:
   Sole statutory source of truth. Checks Rule 6 declarations, Rule 7 PDP area bands and minimum numeral height, Schedule II standard pack quantities, and Schedule III/IV MPE tolerances.
