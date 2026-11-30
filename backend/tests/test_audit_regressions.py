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
