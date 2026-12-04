from app.services.ocr_service import OCRService, OCRSpan


def test_resolve_ocr_modes():
    assert OCRService.resolve_mode_params("quick", 1800, True, True) == ("quick", 1280, True, False)
    assert OCRService.resolve_mode_params("accurate", 1280, True, False) == ("accurate", 1800, True, True)


def test_inkjet_roi_skips_when_anchor_values_already_present():
    svc = OCRService()
    complete_spans = [
        OCRSpan("MRP Rs. 170.00 (Incl. of all taxes)", 0.95, [10, 10, 260, 40]),
        OCRSpan("PKD: 06/AUG/26", 0.95, [10, 50, 180, 80]),
        OCRSpan("EXP: 06/AUG/27", 0.95, [10, 90, 180, 120]),
        OCRSpan("Batch No: INF2181", 0.95, [10, 130, 200, 160]),
    ]
    assert svc._find_missing_inkjet_anchors(complete_spans) == []


def test_inkjet_roi_triggers_only_for_anchors_with_missing_values():
    svc = OCRService()
    partial_spans = [
        OCRSpan("MRP Rs. 165.00 (Incl. of all taxes)", 0.95, [10, 10, 260, 40]),
        OCRSpan("Date of Packaging:", 0.90, [10, 50, 160, 80]),
        OCRSpan("USE BY:", 0.90, [10, 90, 110, 120]),
    ]
    anchors = svc._find_missing_inkjet_anchors(partial_spans)
    anchor_texts = [a.text for a in anchors]
    assert "MRP Rs. 165.00 (Incl. of all taxes)" not in anchor_texts
    assert "Date of Packaging:" in anchor_texts
    assert "USE BY:" in anchor_texts


def test_vertical_box_sideways_rotation_fallback(tmp_path, monkeypatch):
    """If upright OCR returns >=4 mostly-vertical boxes, _determine_best_orientation(force_check=True) must run."""
    import cv2
    import numpy as np

    img = np.full((600, 900, 3), 245, dtype=np.uint8)
    for idx, txt in enumerate([
        "PARAG MILK FOODS",
        "Net Weight: 200 g",
        "MRP Rs. 165.00",
        "PKD: 06/AUG/26",
        "EXP: 06/AUG/27",
    ]):
        cv2.putText(img, txt, (80, 120 + idx * 80), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
    # Rotate upright text 90 deg clockwise so upright scan sees 5 tall/vertical boxes
    rotated = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    p = str(tmp_path / "sideways.jpg")
    cv2.imwrite(p, rotated)

    svc = OCRService()
    calls = []
    orig_det = svc._determine_best_orientation

    def spy_det(arr, force_check=False):
        calls.append(force_check)
        return 270

    monkeypatch.setattr(svc, "_determine_best_orientation", spy_det)
    spans = svc.extract_text(p, mode="quick")
    assert calls == [True]
    assert svc.last_best_angle == 270
    assert len(spans) >= 5
    assert callable(orig_det)


def test_score_horizontal_spans_prefers_upright_over_vertical():
    vertical = [([[10, 10], [30, 10], [30, 120], [10, 120]], "SIDEWAYS", 0.95) for _ in range(30)]
    horizontal = [([[10, 10], [160, 10], [160, 32], [10, 32]], "UPRIGHT LINE", 0.90) for _ in range(8)]
    assert OCRService._score_horizontal_spans(vertical) == (0.0, 0)
    h_score, h_cnt = OCRService._score_horizontal_spans(horizontal)
    assert h_cnt == 8
    assert h_score > 7.0


def test_quick_mode_skips_rotation_when_upright_spans_present(tmp_path, monkeypatch):
    import cv2
    import numpy as np

    img = np.full((600, 900, 3), 245, dtype=np.uint8)
    for idx, txt in enumerate([
        "PARAG MILK FOODS LTD",
        "Net Weight: 200 g",
        "MRP Rs. 165.00",
        "PKD: 06/AUG/26",
        "FSSAI: 10012022001320",
    ]):
        cv2.putText(img, txt, (60, 110 + idx * 80), cv2.FONT_HERSHEY_SIMPLEX, 0.95, (20, 20, 20), 2)
    p = str(tmp_path / "upright.jpg")
    cv2.imwrite(p, img)

    svc = OCRService()
    called = []
    monkeypatch.setattr(svc, "_determine_best_orientation", lambda *a, **k: called.append(True) or 0)
    spans = svc.extract_text(p, mode="quick")
    assert called == []
    assert len(spans) >= 4


def test_pack_region_crop_trims_uniform_borders():
    import numpy as np
    import cv2

    # 1000x1000 plain background with a centered 560x560 textured pack
    canvas = np.full((1000, 1000, 3), 235, dtype=np.uint8)
    cv2.rectangle(canvas, (220, 220), (780, 780), (30, 30, 30), 4)
    cv2.putText(canvas, "NET QTY 200g", (280, 480), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
    cv2.putText(canvas, "MRP Rs. 165.00", (280, 560), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)

    svc = OCRService()
    cropped, (ox, oy) = svc._crop_pack_region(canvas)
    assert ox > 100 and oy > 100
    assert cropped.shape[0] < 750 and cropped.shape[1] < 750


def test_inkjet_box_reuse_overlap_helper():
    assert OCRService._box_overlap_ratio([10, 10, 110, 50], [12, 12, 108, 48]) > 0.85
    assert OCRService._box_overlap_ratio([10, 10, 50, 50], [200, 200, 250, 250]) == 0.0


def test_linux_non_winocr_320px_orientation_fallback(tmp_path, monkeypatch):
    """When winocr is unavailable (Linux/Docker), 320px RapidOCR fallback selects upright angle."""
    import time
    import cv2
    import numpy as np

    img = np.full((600, 900, 3), 245, dtype=np.uint8)
    for idx, txt in enumerate([
        "PARAG MILK FOODS LTD",
        "Net Weight: 200 g",
        "MRP Rs. 165.00",
        "PKD: 06/AUG/26",
        "FSSAI: 10012022001320",
    ]):
        cv2.putText(img, txt, (60, 120 + idx * 80), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)

    rotated = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    p = str(tmp_path / "linux_sideways.jpg")
    cv2.imwrite(p, rotated)

    svc = OCRService()
    # Force non-winocr path (simulating Linux/Docker)
    monkeypatch.setattr(svc, "_winocr_best_orientation", lambda *a, **k: None)
    t0 = time.perf_counter()
    spans = svc.extract_text(p, mode="accurate")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert svc.last_best_angle in (90, 270)
    assert len(spans) >= 4
    joined = " ".join(s.get("text", "") for s in spans)
    assert "MRP" in joined or "165" in joined
    assert elapsed_ms < 25000.0



