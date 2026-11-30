# SIH 2026 Problem SIH26034: Full Statutory & Technical Coverage Matrix

**Problem Statement Title**: *Software System to check compliance of Packaged Commodities under Legal Metrology (Packaged Commodities) Rules, 2011 by scanning products, images and labels.*  
**Platform**: ParakhMaan AI Legal Metrology & Industrial Compliance Platform  
**Target Architecture**: Normal CPU-only Laptop (Windows / Linux) & Containerized Docker Runtime  

---

## 1. Statutory Rule Coverage Matrix (Legal Metrology Rules, 2011)

| Statutory Rule | Requirement Description | Engine Implementation | Service / Code File | Verification Test |
|---|---|---|---|---|
| **Rule 6(1)(a)** | Name and complete address of the manufacturer, packer, or importer with 6-digit Indian PIN code. | `DeclarationExtractor.MFG_PATTERNS`, `PIN_CODE_PATTERN`, `RuleEngine` | `app/services/declaration_service.py`, `app/services/rule_engine.py` | `test_declaration_service.py`, `test_rule_engine.py` |
| **Rule 6(1)(b)** | Generic or common name of the commodity contained in the package. | `DeclarationExtractor.GENERIC_NAME_PATTERNS` | `app/services/declaration_service.py` | `test_declaration_service.py` |
| **Rule 6(1)(c)** | Net quantity in terms of standard units of weight, measure, or number (g, kg, ml, L, N). | `DeclarationExtractor.NET_QTY_PATTERNS`, `_normalize_unit` | `app/services/declaration_service.py`, `app/services/pdp_calculator.py` | `test_declaration_service.py`, `test_mpe_and_schedules.py` |
| **Rule 6(1)(d)** | Month and year in which commodity is manufactured, packed, or imported. | `DeclarationExtractor.DATE_LABELLED_PATTERNS`, `STANDALONE_DATE_PATTERNS` | `app/services/declaration_service.py` | `test_declaration_service.py` |
| **Rule 6(1)(e)** | Maximum Retail Price (MRP) in Indian Rupees (₹ / Rs.), inclusive of all taxes. | `EXPLICIT_MRP_PATTERN`, `CURRENCY_MRP_PATTERNS`, `COMPOSITE_MRP_USP_PATTERN` | `app/services/declaration_service.py` | `test_declaration_service.py` |
| **Rule 6(11)** | Unit Sale Price (USP) declared in Rs. per g/kg/ml/L/number alongside MRP. | `UNIT_SALE_PRICE_PATTERN`, `COMPOSITE_MRP_USP_PATTERN` | `app/services/declaration_service.py` | `test_declaration_service.py` |
| **Rule 6(1)(f)** | Name, address, telephone number, and email of consumer care cell. | `DeclarationExtractor.CONSUMER_CARE_PATTERNS` | `app/services/declaration_service.py` | `test_declaration_service.py` |
| **Rule 7(1)** | Principal Display Panel (PDP) dimensions and area computation for rectangular, cylindrical, and 3D packs. | `PDPCalculator.calculate_pdp_area_and_font_standards` | `app/services/pdp_calculator.py` | `test_rule_engine.py` |
| **Rule 7 Table 1** | Minimum numeral height standards based on net quantity area bands (1.0 mm to 6.0 mm). | `DeclarationExtractor.evaluate_font_size_compliance`, `pdp_calculator.py` | `app/services/declaration_service.py`, `app/services/pdp_calculator.py` | `test_declaration_service.py` |
| **Rule 8** | Font readability, lettering contrast against package background. | `ImageQualityService`, `PDPCalculator` | `app/services/image_quality.py`, `app/services/pdp_calculator.py` | `test_image_quality.py` |
| **Schedule II** | Standard quantities for specified commodities (prescribed packaging sizes). | `ScheduleChecker.check_schedule_ii` | `app/services/schedule_checker.py` | `test_mpe_and_schedules.py` |
| **Schedule III & IV** | Maximum Permissible Error (MPE) tolerances for net weight/volume declarations. | `MPECalculator.calculate_mpe` | `app/services/mpe_calculator.py` | `test_mpe_and_schedules.py` |
| **FSSAI Act 2006** | 14-digit statutory FSSAI food business operator license number. | `DeclarationExtractor.FSSAI_PATTERNS` | `app/services/declaration_service.py` | `test_declaration_service.py` |
| **Veg / Non-Veg Mark** | Mandatory green dot in green square (veg) or brown mark (non-veg). | `DeclarationExtractor.VEG_STATUS_PATTERNS` | `app/services/declaration_service.py` | `test_declaration_service.py` |

---

## 2. Technical Capabilities & Pipeline Architecture

### A. OCR & Computer Vision Subsystem
- **Cross-Platform ONNX OCR**: Powered by RapidOCR (`rapidocr-onnxruntime`) executing on ONNX Runtime without PyTorch.
- **Orientation Auto-Detection**: Fast 4-way evaluation (0°, 90°, 180°, 270°) using thumbnail scoring and unrotating bounding boxes back to the original image canvas.
- **Zero Pseudo-Text Guarantee**: Completely eliminated MSER fallback fake text (`"[Detected Text Region]"`). If no text is readable, returns clean empty spans.
- **Sidecar Shortcut Neutralized**: Pre-annotated ground-truth `.json` bypass is turned OFF by default (`ENABLE_OCR_SIDECAR=false`). Real OCR runs on every image.
- **Multi-View Product-Level Merging**: Combines front, back, side, and barcode panels into one unified statutory declaration record with complete provenance tracking.

### B. Industrial Defect Inspection Subsystem (Indux 5.0 Finalist)
- **Intelligent Scene Gate (`scene_gate.py`)**: Filters out human faces (YuNet ONNX / Haar cascade), hands and skin regions (YCrCb + HSV connected components), and validates product packaging ROI via YOLOv8n ONNX.
- **Proposal Demotion**: Demoted raw OpenCV edge/texture heuristics so they never trigger DEFECTIVE without neural model confirmation.
- **PatchCore Few-Shot Anomaly Detection (`patchcore_anomaly_service.py`)**: Pretrained ResNet18 layer 2+3 ONNX backbone, random projection (384 -> 64), greedy coreset selection, and per-product memory bank enrollment (`storage/anomaly_models/<product_id>.npz`).
- **Temporal Live Tracking (`temporal_tracker.py`)**: Session tracker with IoU matching across frames to stabilize real-time video feeds and eliminate flicker.
- **Off-Laptop Training Package**: Complete dataset download script (`download_datasets.py`), Kaggle/Colab notebook (`ParakhMaan_Defect_Training_Colab_Kaggle.ipynb`), and YOLO training script with ≥ 30% hard negatives.

### C. Statutory Reporting Subsystem
- **Formal PDF Report**: Generated using ReportLab with statutory headers and legal references.
- **Editable Word Report (DOCX)**: Generated using `python-docx` for editable official notices.
- **Editable Excel Spreadsheet (XLSX)**: Generated using `openpyxl` with color-coded compliance status styling.
- **Standard Tabular Data (CSV)**: Exported for automated regulatory database ingest.

---

## 3. SIH Deliverables Checklist

- [x] Real Legal Metrology OCR running on normal CPU without PyTorch
- [x] Deterministic Rule Engine enforcing PCR 2011 with statutory citations
- [x] Handheld camera photo orientation auto-detection (0° / 90° / 180° / 270°)
- [x] Font-size readability and PDP area calculator under Rule 7
- [x] Multi-view product-level declaration merging
- [x] Industrial Defect Detection with Scene Gate and PatchCore few-shot anomaly enrollment
- [x] Export to Editable Formats (DOCX, XLSX, CSV) and PDF
- [x] CPU-only lightweight Docker containerization with ONNX Runtime
- [x] Offline training package with real industrial datasets and hard negatives
- [x] Measured, honest benchmark reports (`fp_baseline.json`, `ocr_eval.json`)
