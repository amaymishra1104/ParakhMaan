import pytest
import numpy as np
import cv2
from app.services.scene_gate import scene_gate
from app.services.defect_detection_service import defect_detector
from app.services.patchcore_anomaly_service import patchcore_service


def _synthesize_phone_mock_image():
    """Generates an image of a black rectangle with glass screen (phone)."""
    img = np.full((640, 640, 3), 200, dtype=np.uint8)
    cv2.rectangle(img, (220, 100), (420, 540), (20, 20, 20), -1)
    cv2.rectangle(img, (230, 130), (410, 500), (45, 45, 45), -1)
    cv2.line(img, (290, 115), (350, 115), (80, 80, 80), 3)
    return img


def _synthesize_laptop_mock_image():
    """Generates an image of a laptop with open keyboard and display."""
    img = np.full((640, 640, 3), 210, dtype=np.uint8)
    cv2.rectangle(img, (160, 120), (480, 360), (30, 30, 30), -1)
    cv2.rectangle(img, (175, 135), (465, 345), (70, 70, 80), -1)
    pts = np.array([[120, 480], [520, 480], [480, 360], [160, 360]], np.int32)
    cv2.fillPoly(img, [pts], (180, 180, 185))
    return img


def _synthesize_book_mock_image():
    """Generates an image of a hardcover book."""
    img = np.full((640, 640, 3), 220, dtype=np.uint8)
    cv2.rectangle(img, (180, 150), (460, 500), (30, 50, 150), -1)
    cv2.rectangle(img, (170, 150), (185, 500), (20, 30, 100), -1)
    cv2.putText(img, "NOVEL", (240, 300), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
    return img


def _synthesize_clean_ceramic_mug():
    """Generates a clean white ceramic coffee mug."""
    img = np.full((640, 640, 3), 190, dtype=np.uint8)
    cv2.ellipse(img, (320, 260), (90, 30), 0, 0, 360, (245, 245, 245), -1)
    cv2.rectangle(img, (230, 260), (410, 440), (240, 240, 240), -1)
    cv2.ellipse(img, (320, 440), (90, 30), 0, 0, 180, (230, 230, 230), -1)
    cv2.ellipse(img, (430, 340), (25, 45), 0, -90, 90, (235, 235, 235), 14)
    return img


@pytest.mark.parametrize("obj_name,builder", [
    ("phone", _synthesize_phone_mock_image),
    ("laptop", _synthesize_laptop_mock_image),
    ("book", _synthesize_book_mock_image),
    ("mug", _synthesize_clean_ceramic_mug),
])
def test_non_product_objects_in_enrolled_only_mode(obj_name, builder, monkeypatch):
    """In 'enrolled product only' mode, non-enrolled objects (phone, mug, book, laptop) must be rejected."""
    img = builder()
    monkeypatch.setattr(patchcore_service, "active_product_id", "go_cheese_eval")
    monkeypatch.setattr(patchcore_service, "memory_bank", np.zeros((100, 64), dtype=np.float32))
    monkeypatch.setattr(patchcore_service, "threshold", 0.25)
    # PatchCore correctly reports anomaly for out-of-domain objects
    monkeypatch.setattr(patchcore_service, "predict", lambda *args, **kwargs: {"is_anomaly": True, "anomaly_score": 0.44})

    res = scene_gate.evaluate(img, enrolled_only=True, active_product_id="go_cheese_eval")
    assert res["status"] == "NO_PRODUCT", f"Object '{obj_name}' was not rejected in enrolled-only mode!"
    assert res["reason"] == "NOT_ENROLLED_PRODUCT"


@pytest.mark.parametrize("obj_name,builder", [
    ("phone", _synthesize_phone_mock_image),
    ("laptop", _synthesize_laptop_mock_image),
    ("book", _synthesize_book_mock_image),
    ("mug", _synthesize_clean_ceramic_mug),
])
def test_non_product_objects_never_return_defective(obj_name, builder):
    """Even if an object is presented in standard mode, the gate + detector must NEVER return DEFECTIVE."""
    img = builder()
    gate_res = scene_gate.evaluate(img)
    # If gate allows it through (status READY), the defect detector must not report DEFECTIVE
    if gate_res["status"] == "READY":
        det_res = defect_detector.detect(img)
        assert det_res["outcome"] != "DEFECTIVE", f"Object '{obj_name}' falsely marked DEFECTIVE!"
    else:
        assert gate_res["status"] in ("NO_PRODUCT", "POOR_QUALITY")


def test_user_nonproduct_directory_images(monkeypatch):
    """Verifies that actual user images in storage/nonproduct_user/ are rejected in enrolled-only mode."""
    import os
    import glob
    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    user_dir = os.path.join(backend_dir, "storage", "nonproduct_user")
    imgs = glob.glob(os.path.join(user_dir, "*.jpg"))
    if not imgs:
        pytest.skip("No images in storage/nonproduct_user/")

    monkeypatch.setattr(patchcore_service, "active_product_id", "go_cheese_eval")
    monkeypatch.setattr(patchcore_service, "memory_bank", np.zeros((100, 64), dtype=np.float32))
    monkeypatch.setattr(patchcore_service, "threshold", 0.25)
    monkeypatch.setattr(patchcore_service, "predict", lambda *args, **kwargs: {"is_anomaly": True, "anomaly_score": 0.45})

    for p in imgs:
        fn = os.path.basename(p)
        img = cv2.imread(p)
        res = scene_gate.evaluate(img, enrolled_only=True, active_product_id="go_cheese_eval")
        assert res["status"] == "NO_PRODUCT", f"User non-product '{fn}' was not rejected in enrolled-only mode!"
        assert res["reason"] == "NOT_ENROLLED_PRODUCT"
