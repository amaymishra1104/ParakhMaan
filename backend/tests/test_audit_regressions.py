"""
Audit Regression and Quality Gate Unit Tests for ParakhMaan.
Verifies:
  1. Scene gate states (READY, NO_PRODUCT, POOR_QUALITY)
  2. Clean-pack no-false-DEFECTIVE regression on retail dataset images
  3. POST /api/v1/defects/enroll-product API
  4. POST /api/v1/defects/analyze-frame response states and latency telemetry
"""

import os
import base64
from pathlib import Path
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.scene_gate import scene_gate
from app.services.defect_detection_service import defect_detector, synthesize_surface_sample

client = TestClient(app)
BACKEND_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BACKEND_DIR.parent / "dataset_images"
NEGATIVES_DIR = BACKEND_DIR / "storage" / "negatives"


# ------------------------------------------------------------------ 1. Scene Gate States
def test_scene_gate_ready_state():
    """Verify that a well-lit commodity in dataset_images receives READY state."""
    img_path = DATASET_DIR / "IMG_5411.jpg"
    if not img_path.exists():
        pytest.skip("Dataset images not present")
    img = cv2.imread(str(img_path))
    res = scene_gate.evaluate(img)
    assert res["status"] == "READY"
    assert res["reason"] == "PRODUCT_ALIGNED_AND_CLEAR"
    assert res["product_roi"] is not None
    assert res["has_product_mask"] is True


def test_scene_gate_no_product_state():
    """Blank surface or empty canvas must be rejected as NO_PRODUCT."""
    blank = np.full((480, 640, 3), 245, dtype=np.uint8)
    res = scene_gate.evaluate(blank)
    assert res["status"] == "NO_PRODUCT"
    assert res["reason"] == "NO_OBJECT_IN_FRAME"
    assert res["product_roi"] is None


def test_scene_gate_poor_quality_state():
    """Artificially blurred retail pack must be flagged as POOR_QUALITY / BLUR_DETECTED."""
    img_path = DATASET_DIR / "IMG_5411.jpg"
    if not img_path.exists():
        pytest.skip("Dataset images not present")
    img = cv2.imread(str(img_path))
    blurred = cv2.GaussianBlur(img, (51, 51), 15.0)
    res = scene_gate.evaluate(blurred)
    assert res["status"] == "POOR_QUALITY"
    assert res["reason"] == "BLUR_DETECTED"
    assert res["metrics"]["sharpness"] < 35.0


# ------------------------------------------------------------------ 2. Clean-Pack Regression
@pytest.mark.parametrize("filename", ["IMG_5408.jpg", "IMG_5411.jpg", "IMG_5415.jpg", "IMG_5440.jpg", "IMG_5445.jpg"])
def test_clean_retail_pack_no_false_defective(filename):
    """
    Retail packaged products are defect-free. They must NEVER be marked DEFECTIVE.
    Heuristic detections must be demoted to OPENCV_PROPOSAL.
    """
    img_path = DATASET_DIR / filename
    if not img_path.exists():
        pytest.skip(f"Image {filename} not present")
    img = cv2.imread(str(img_path))
    res = defect_detector.detect(img)
    assert res["outcome"] in ("PASS", "REVIEW"), f"Clean pack {filename} falsely rejected as DEFECTIVE"
    for d in res.get("detections", []):
        assert d.get("detector") == "OPENCV_PROPOSAL", f"Detections on clean pack must be proposals: {d}"


# ------------------------------------------------------------------ 3. Product Enrollment API
def test_enroll_product_api():
    """Test POST /api/v1/defects/enroll-product with multi-sample memory bank."""
    golden_imgs = []
    for seed in range(5):
        s_img = synthesize_surface_sample([], seed=seed)
        _, buf = cv2.imencode(".jpg", s_img)
        golden_imgs.append(base64.b64encode(buf).decode("utf-8"))

    payload = {
        "product_id": "test_widget_alpha",
        "images_base64": golden_imgs,
        "k_std": 3.0
    }
    resp = client.post("/api/v1/defects/enroll-product", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["product_id"] == "test_widget_alpha"
    assert body["status"] == "ENROLLED"
    assert body["sample_count"] == 5
    assert body["memory_bank_patches"] > 0
    assert body["calibrated_threshold"] > 0


# ------------------------------------------------------------------ 4. Live Analyze-Frame API
def test_analyze_frame_api_no_product():
    """Empty frame to live frame analyzer must immediately reject with NO_PRODUCT without defect inference."""
    blank = np.full((320, 320, 3), 240, dtype=np.uint8)
    _, buf = cv2.imencode(".jpg", blank)
    b64_str = base64.b64encode(buf).decode("utf-8")

    payload = {
        "image_base64": b64_str,
        "session_id": "sess_test_01",
        "fps_estimate": 15.0
    }
    resp = client.post("/api/v1/defects/analyze-frame", json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["decision"] == "NO_PRODUCT"
    assert data["scene_gate"]["status"] == "NO_PRODUCT"
    assert data["decision_code"] in ("NO_OBJECT_IN_FRAME", "NO_PRODUCT_IN_FRAME")
    assert data["detections"] == []
    assert data["latency_ms"] < 250.0  # Fast early exit


# ------------------------------------------------------------------ 5. Dynamic YOLO ONNX Metadata Loading
def test_dynamic_onnx_class_loading_from_metadata(tmp_path):
    """Verifies that DefectDetector dynamically loads Ultralytics custom_metadata_map['names']."""
    import onnx
    from onnx import helper, TensorProto
    from app.services.defect_detection_service import DefectDetector

    X = helper.make_tensor_value_info("images", TensorProto.FLOAT, [1, 3, 640, 640])
    Y = helper.make_tensor_value_info("output0", TensorProto.FLOAT, [1, 3, 640, 640])
    node_def = helper.make_node("Identity", ["images"], ["output0"])
    graph_def = helper.make_graph([node_def], "dummy_yolo", [X], [Y])
    opset = helper.make_opsetid("", 12)
    model_def = helper.make_model(graph_def, producer_name="ultralytics_dummy", opset_imports=[opset], ir_version=8)

    meta = model_def.metadata_props.add()
    meta.key = "names"
    meta.value = "{0: 'TEAR', 1: 'HOLE', 2: 'CONTAMINATION', 3: 'SEAL_FAIL', 4: 'WRINKLE'}"

    dummy_onnx_path = tmp_path / "custom_yolo.onnx"
    onnx.save(model_def, str(dummy_onnx_path))

    det = DefectDetector()
    det._load_model(str(dummy_onnx_path))
    assert det._session is not None, f"Failed to load custom ONNX model: {det._model_error}"
    assert det._classes == ["TEAR", "HOLE", "CONTAMINATION", "SEAL_FAIL", "WRINKLE"], f"Unexpected classes: {det._classes}"


# ------------------------------------------------------------------ 6. Single-Class "damaged" (1, 5, 8400) Pipeline Support
def _build_single_class_yolo_onnx(path: Path, detections: list, include_names_meta: bool = True) -> None:
    """Builds a minimal valid ONNX graph emitting (1, 5, 8400) constant predictions."""
    import onnx
    from onnx import helper, numpy_helper, TensorProto

    arr = np.zeros((1, 5, 8400), dtype=np.float32)
    for idx, (cx, cy, bw, bh, conf) in enumerate(detections):
        arr[0, 0, idx] = cx
        arr[0, 1, idx] = cy
        arr[0, 2, idx] = bw
        arr[0, 3, idx] = bh
        arr[0, 4, idx] = conf

    X = helper.make_tensor_value_info("images", TensorProto.FLOAT, [1, 3, 640, 640])
    Y = helper.make_tensor_value_info("output0", TensorProto.FLOAT, [1, 5, 8400])
    shape_tensor = numpy_helper.from_array(np.array([0], dtype=np.float32), name="zero_scale")
    const_out = numpy_helper.from_array(arr, name="pred_const")

    # Reference input lightly so ONNX Runtime keeps the input node alive and preserves [1, 5, 8400]
    reduce_node = helper.make_node("ReduceMean", ["images"], ["img_mean"], axes=[1, 2, 3], keepdims=0)
    mul_node = helper.make_node("Mul", ["img_mean", "zero_scale"], ["zeroed"])
    add_node = helper.make_node("Add", ["pred_const", "zeroed"], ["output0"])

    graph_def = helper.make_graph(
        [reduce_node, mul_node, add_node],
        "dummy_single_class_yolo",
        [X],
        [Y],
        initializer=[shape_tensor, const_out],
    )
    opset = helper.make_opsetid("", 12)
    model_def = helper.make_model(graph_def, producer_name="ultralytics_dummy", opset_imports=[opset], ir_version=8)
    if include_names_meta:
        meta = model_def.metadata_props.add()
        meta.key = "names"
        meta.value = "{0: 'damaged'}"
    onnx.save(model_def, str(path))


def test_single_class_damaged_onnx_inference_and_defective_threshold(tmp_path):
    """1-class (1, 5, 8400) ONNX maps 'damaged' -> PACKAGE_DAMAGE and conf >= 0.25 confirms DEFECTIVE."""
    from app.services.defect_detection_service import DEFECT_TYPES, DefectDetector, compute_outcome
    from app.services.inspection_decision_engine import inspection_decision_engine

    assert "PACKAGE_DAMAGE" in DEFECT_TYPES
    assert DefectDetector.canonical_type("damaged") == "PACKAGE_DAMAGE"

    # Without metadata, shape [1, 5, 8400] must still resolve class to ['damaged'] -> PACKAGE_DAMAGE
    onnx_path = tmp_path / "damaged_1class.onnx"
    _build_single_class_yolo_onnx(
        onnx_path,
        detections=[
            (320.0, 320.0, 160.0, 160.0, 0.27),  # >= 0.25 -> kept & confirms DEFECTIVE
            (120.0, 120.0, 80.0, 80.0, 0.20),    # < 0.25 -> filtered out
        ],
        include_names_meta=False,
    )

    det = DefectDetector()
    det._load_model(str(onnx_path))
    assert det._classes == ["damaged"]

    clean_img = synthesize_surface_sample([], size=(640, 640))
    res = det.detect(clean_img)
    assert len(res["detections"]) == 1
    d = res["detections"][0]
    assert d["defect_type"] == "PACKAGE_DAMAGE"
    assert d["detector"] == "ONNX"
    assert d["confidence"] == pytest.approx(0.27, abs=1e-3)
    assert d["metrics"]["model_class"] == "damaged"
    assert res["outcome"] == "DEFECTIVE"

    # Decision engine also treats PACKAGE_DAMAGE at conf >= 0.25 as DEFECTIVE
    q_good = {"status": "SUITABLE", "quality_score": 95, "warnings": []}
    dec = inspection_decision_engine.evaluate([d], quality_gate=q_good, profile_name="METAL_SHEET")
    assert dec["outcome"] == "DEFECTIVE"

    # Boundary: conf < 0.25 cannot confirm DEFECTIVE; OPENCV_PROPOSAL stays REVIEW only
    low_pkg = {"defect_type": "PACKAGE_DAMAGE", "severity": "HIGH", "confidence": 0.24, "detector": "ONNX"}
    assert compute_outcome([low_pkg]) == "REVIEW"

    cv_prop = {"defect_type": "SCRATCH", "severity": "CRITICAL", "confidence": 0.99, "detector": "OPENCV_PROPOSAL"}
    assert compute_outcome([cv_prop]) == "REVIEW"
    assert inspection_decision_engine.evaluate([cv_prop], quality_gate=q_good)["outcome"] == "REVIEW"


def test_heuristics_off_by_default_and_sensitive_mode_toggle():
    """With ONNX loaded and DEFECT_USE_HEURISTICS=false, OpenCV proposals only run in sensitive_mode."""
    img_path = DATASET_DIR / "IMG_5406.jpg"
    if not img_path.exists():
        pytest.skip("Dataset images not present")
    img = cv2.imread(str(img_path))

    default_res = defect_detector.detect(img)
    assert "OPENCV" not in default_res["backend"]
    assert all(d.get("detector") != "OPENCV_PROPOSAL" for d in default_res["detections"])

    sensitive_res = defect_detector.detect(img, sensitive_mode=True)
    assert "OPENCV" in sensitive_res["backend"]
    assert any(d.get("detector") == "OPENCV_PROPOSAL" for d in sensitive_res["detections"])
    assert sensitive_res["outcome"] in ("PASS", "REVIEW")


def test_poor_quality_retake_photo_and_high_conf_override():
    """POOR_QUALITY returns RETAKE_PHOTO with no confirmed detection >= 0.6, or DEFECTIVE + warning if conf >= 0.6."""
    from app.services.inspection_decision_engine import inspection_decision_engine

    q_good = {"status": "SUITABLE", "quality_score": 90, "warnings": []}
    sg_poor = {"status": "POOR_QUALITY", "reason": "BLUR_DETECTED", "message": "Image is blurry."}

    # 1. POOR_QUALITY with no detections -> RETAKE_PHOTO
    res_retake = inspection_decision_engine.evaluate([], quality_gate=q_good, scene_gate=sg_poor)
    assert res_retake["outcome"] == "RETAKE_PHOTO"
    assert res_retake["low_image_quality"] is True

    # 2. POOR_QUALITY with low-conf detection (< 0.6) -> RETAKE_PHOTO
    low_det = {"defect_type": "PACKAGE_DAMAGE", "severity": "HIGH", "confidence": 0.45, "detector": "ONNX"}
    res_low = inspection_decision_engine.evaluate([low_det], quality_gate=q_good, scene_gate=sg_poor)
    assert res_low["outcome"] == "RETAKE_PHOTO"

    # 3. POOR_QUALITY with confirmed model detection >= 0.6 -> DEFECTIVE + "low image quality" warning flag
    high_det = {"defect_type": "PACKAGE_DAMAGE", "severity": "CRITICAL", "confidence": 0.72, "detector": "ONNX"}
    res_def = inspection_decision_engine.evaluate([high_det], quality_gate=q_good, scene_gate=sg_poor)
    assert res_def["outcome"] == "DEFECTIVE"
    assert res_def["low_image_quality"] is True
    assert "low image quality" in res_def["warnings"]

    # 4. End-to-end API /analyze-frame on blurred clean pack returns RETAKE_PHOTO
    img_path = DATASET_DIR / "IMG_5411.jpg"
    if img_path.exists():
        img = cv2.imread(str(img_path))
        blurred = cv2.GaussianBlur(img, (51, 51), 15.0)
        _, buf = cv2.imencode(".jpg", blurred)
        b64 = base64.b64encode(buf).decode("utf-8")
        scene_gate._last_result = None
        scene_gate._frame_count = 0
        resp = client.post("/api/v1/defects/analyze-frame", json={"image_base64": b64, "session_id": "blur_retake_test"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["scene_gate"]["status"] == "POOR_QUALITY"
        assert body["decision"] == "RETAKE_PHOTO"


def test_models_status_reports_package_damage_and_metadata():
    res = client.get("/api/v1/defects/models/status")
    assert res.status_code == 200
    body = res.json()
    assert "PACKAGE_DAMAGE" in body["classes"]
    meta = body["metadata"]
    assert meta["evaluation_metrics"]["mAP50"] == 0.956
    assert meta["evaluation_metrics"]["precision"] == 0.944
    assert meta["evaluation_metrics"]["recall"] == 0.828
    assert meta["evaluation_metrics"]["val_boxes"] == 64
    assert meta["confirmation_threshold"] == 0.25
    assert meta["use_heuristics_default"] is False
    assert "threshold_sweep" in meta
    assert "dataset_limitation" in meta

