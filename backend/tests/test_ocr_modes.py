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
