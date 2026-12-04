"""Unified image quality + OCR + statutory declaration extraction pipeline.

Shared by both FastAPI upload/capture/reprocess endpoints and offline evaluation
scripts (`evaluate_ocr_extraction.py`) so live UI uploads and benchmarks run the
exact same code path, including the image quality retake gate.
"""

import time
from typing import Any, Dict, List, Optional

from app.services.declaration_service import declaration_extractor
from app.services.image_io import convert_file_to_jpeg_if_heif
from app.services.image_quality import image_quality_analyzer
from app.services.ocr_service import ocr_service


def run_image_ocr_pipeline(
    file_path: str,
    image_id: Optional[str] = None,
    surface_type: str = "FRONT",
    ocr_mode: Optional[str] = "accurate",
    use_quality_gate: bool = True,
    convert_heif: bool = False,
    max_dim_limit: Optional[int] = 1800,
    enable_rotation_fallback: bool = True,
    enable_inkjet_roi: bool = True,
) -> Dict[str, Any]:
    """Run quality gate, OCR, and statutory declaration extraction for one image.

    Returns a dictionary with keys:
      - file_path: effective path after optional HEIF->JPEG conversion
      - quality_meta: dict from ImageQualityAnalyzer.analyze
      - retake_required: bool
      - retake_reasons: list[str]
      - ocr_spans: list[dict] (empty when suppressed by retake gate)
      - declarations: list[dict]
      - scan_time_ms: float
      - inkjet_ran: bool
      - rotation_angle: int
    """
    t0 = time.perf_counter()

    effective_path = convert_file_to_jpeg_if_heif(file_path) if convert_heif else file_path
    quality_meta = image_quality_analyzer.analyze(effective_path)
    retake_required = bool(
        quality_meta.get("retake_required")
        or quality_meta.get("is_empty")
        or (quality_meta.get("quality_score") == 0.0)
        or quality_meta.get("blur", False)
        or not quality_meta.get("resolution_ok", True)
    )
    if retake_required and not quality_meta.get("retake_required"):
        quality_meta["retake_required"] = True

    if use_quality_gate and retake_required:
        ocr_spans: List[Dict[str, Any]] = []
        inkjet_ran = False
        rotation_angle = 0
    else:
        ocr_spans = ocr_service.extract_text(
            effective_path,
            image_id=image_id,
            surface_type=surface_type,
            max_dim_limit=max_dim_limit,
            enable_rotation_fallback=enable_rotation_fallback,
            enable_inkjet_roi=enable_inkjet_roi,
            mode=ocr_mode,
        )
        inkjet_ran = bool(getattr(ocr_service, "last_inkjet_ran", False))
        rotation_angle = int(getattr(ocr_service, "last_best_angle", 0) or 0)

    declarations = declaration_extractor.extract_from_spans(ocr_spans) if ocr_spans else []
    scan_time_ms = (time.perf_counter() - t0) * 1000.0

    return {
        "file_path": effective_path,
        "quality_meta": quality_meta,
        "retake_required": retake_required,
        "retake_reasons": list(quality_meta.get("issues") or []),
        "ocr_spans": ocr_spans,
        "declarations": declarations,
        "scan_time_ms": round(scan_time_ms, 1),
        "inkjet_ran": inkjet_ran,
        "rotation_angle": rotation_angle,
    }
