"""Startup warm-up for OCR engines and SceneGate ONNX/CV detectors.

Runs dummy inference once per backend process so the first live scan avoids cold
ONNX Runtime / WinRT initialization overhead without altering extraction logic.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict

import cv2
import numpy as np

logger = logging.getLogger(__name__)

_WARMUP_STATE: Dict[str, Any] = {
    "warmed_up": False,
    "warmup_ms": 0.0,
    "ocr_engine": None,
    "rapid_ocr_warmed": False,
    "winocr_warmed": False,
    "scene_gate_face_warmed": False,
    "scene_gate_yolo_warmed": False,
    "scene_gate_eval_warmed": False,
}


def get_warmup_status() -> Dict[str, Any]:
    return dict(_WARMUP_STATE)


def _build_dummy_pack_image() -> np.ndarray:
    img = np.full((160, 320, 3), 245, dtype=np.uint8)
    cv2.rectangle(img, (12, 12), (308, 148), (40, 40, 40), 2)
    cv2.putText(img, "MRP Rs. 50.00", (28, 68), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (15, 15, 15), 2)
    cv2.putText(img, "NET QTY 100 g", (28, 112), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (15, 15, 15), 2)
    return img


def warmup_ocr_and_scene_gate(force: bool = False) -> Dict[str, Any]:
    """Load OCR engines and SceneGate models and execute dummy inference once."""
    if _WARMUP_STATE["warmed_up"] and not force:
        return dict(_WARMUP_STATE)

    t0 = time.perf_counter()
    dummy = _build_dummy_pack_image()

    rapid_ok = False
    winocr_ok = False
    ocr_engine_name = "UNAVAILABLE"
    try:
        from app.services.ocr_service import ocr_service

        ocr_engine_name = getattr(ocr_service, "engine_name", "UNKNOWN")
        if getattr(ocr_service, "_rapid_ocr", None) is not None:
            ocr_service._rapid_ocr(dummy, use_cls=False)
            rapid_ok = True
        if hasattr(ocr_service, "_winocr_horiz_words_0deg"):
            wcount = ocr_service._winocr_horiz_words_0deg(dummy)
            winocr_ok = wcount is not None
    except Exception as exc:
        logger.warning("OCR warm-up warning: %s", exc)

    face_ok = False
    yolo_ok = False
    eval_ok = False
    try:
        from app.services.scene_gate import scene_gate

        scene_gate.detect_faces(dummy)
        face_ok = (scene_gate._yunet_detector is not None) or (
            scene_gate._haar_detector is not None and not scene_gate._haar_detector.empty()
        )
        yolo_res = scene_gate.detect_objects_yolo(dummy)
        yolo_ok = bool(yolo_res.get("has_yolo", False))
        scene_gate.evaluate(dummy)
        eval_ok = True
    except Exception as exc:
        logger.warning("SceneGate warm-up warning: %s", exc)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    _WARMUP_STATE.update(
        {
            "warmed_up": bool((rapid_ok or winocr_ok) and eval_ok),
            "warmup_ms": elapsed_ms,
            "ocr_engine": ocr_engine_name,
            "rapid_ocr_warmed": rapid_ok,
            "winocr_warmed": winocr_ok,
            "scene_gate_face_warmed": face_ok,
            "scene_gate_yolo_warmed": yolo_ok,
            "scene_gate_eval_warmed": eval_ok,
        }
    )
    logger.info("Startup warm-up finished in %.1f ms: %s", elapsed_ms, _WARMUP_STATE)
    return dict(_WARMUP_STATE)
