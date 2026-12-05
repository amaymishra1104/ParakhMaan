import pytest
from app.services.declaration_service import DeclarationExtractor

def test_declaration_mrp_extraction():
    extractor = DeclarationExtractor()
    spans = [
        {"text": "MRP Rs. 149.00 (Incl. of all taxes)", "confidence": 0.98, "bbox": [10, 10, 50, 20], "image_id": "img_1"},
        {"text": "Net Qty: 1 kg", "confidence": 0.97, "bbox": [10, 30, 50, 40], "image_id": "img_1"},
        {"text": "Unit Sale Price: Rs. 0.15 / g", "confidence": 0.94, "bbox": [10, 50, 50, 60], "image_id": "img_1"},
        {"text": "Mfg Date: 08/2026", "confidence": 0.95, "bbox": [10, 70, 50, 80], "image_id": "img_1"},
        {"text": "Manufactured by: Pure Foods India Ltd", "confidence": 0.93, "bbox": [10, 90, 50, 100], "image_id": "img_1"}
    ]

    decls = extractor.extract_from_spans(spans)
    decl_map = {d["field_name"]: d for d in decls}

    assert "mrp" in decl_map
    assert decl_map["mrp"]["numeric_value"] == 149.0
    assert decl_map["mrp"]["has_tax_inclusive"] is True

    assert "net_quantity" in decl_map
    assert decl_map["net_quantity"]["quantity"] == 1.0
    assert decl_map["net_quantity"]["unit"] == "kg"

    assert "unit_sale_price" in decl_map
    assert "manufacturing_date" in decl_map
    assert "manufacturer" in decl_map


def test_declaration_standalone_rupee_and_mrp():
    """
    Tests standalone Rs 20, ₹ 20, 20/-, and multi-line MRP lookahead.
    """
    extractor = DeclarationExtractor()
    
    # Case 1: Standalone Rs 20
    spans_rs = [{"text": "Rs 20", "confidence": 0.95, "bbox": [10, 10, 50, 20], "image_id": "img_1"}]
    decls_rs = extractor.extract_from_spans(spans_rs)
    decl_map_rs = {d["field_name"]: d for d in decls_rs}
    assert "mrp" in decl_map_rs
    assert decl_map_rs["mrp"]["numeric_value"] == 20.0
    assert "20.00" in decl_map_rs["mrp"]["normalized_value"]

    # Case 2: Standalone ₹ 20
    spans_rupee = [{"text": "₹ 20", "confidence": 0.95, "bbox": [10, 10, 50, 20], "image_id": "img_1"}]
    decls_rupee = extractor.extract_from_spans(spans_rupee)
    decl_map_rupee = {d["field_name"]: d for d in decls_rupee}
    assert "mrp" in decl_map_rupee
    assert decl_map_rupee["mrp"]["numeric_value"] == 20.0

    # Case 3: Standalone 20/-
    spans_slash = [{"text": "20/-", "confidence": 0.95, "bbox": [10, 10, 50, 20], "image_id": "img_1"}]
    decls_slash = extractor.extract_from_spans(spans_slash)
    decl_map_slash = {d["field_name"]: d for d in decls_slash}
    assert "mrp" in decl_map_slash
    assert decl_map_slash["mrp"]["numeric_value"] == 20.0

    # Case 4: Multiline MRP lookahead
    spans_multi = [
        {"text": "MRP Rs. (incl. of all taxes)", "confidence": 0.92, "bbox": [10, 10, 50, 20], "image_id": "img_1"},
        {"text": "20", "confidence": 0.95, "bbox": [10, 25, 50, 35], "image_id": "img_1"}
    ]
    decls_multi = extractor.extract_from_spans(spans_multi)
    decl_map_multi = {d["field_name"]: d for d in decls_multi}
    assert "mrp" in decl_map_multi
    assert decl_map_multi["mrp"]["numeric_value"] == 20.0
    assert decl_map_multi["mrp"]["has_tax_inclusive"] is True


def test_declaration_barrier_lookahead_no_wrong_mrp():
    """
    Tests that MRP lookahead does not jump over a Batch header to grab a batch code as MRP,
    and that non-date batch codes (like N Ei 245) are saved as batch_number, NOT manufacturing_date.
    """
    extractor = DeclarationExtractor()
    spans = [
        {"text": "MRP Rs. (incl. of all", "confidence": 0.92, "bbox": [10, 10, 50, 20], "image_id": "img_1"},
        {"text": "Batch No., Mfd. & use by date:", "confidence": 0.94, "bbox": [10, 25, 50, 35], "image_id": "img_1"},
        {"text": "N Ei 245", "confidence": 0.90, "bbox": [10, 40, 50, 50], "image_id": "img_1"},
        {"text": "Net Quantity: 30 g", "confidence": 0.96, "bbox": [10, 60, 50, 70], "image_id": "img_1"}
    ]
    decls = extractor.extract_from_spans(spans)
    decl_map = {d["field_name"]: d for d in decls}

    # 245 is a batch code, must NOT be extracted as MRP!
    assert "mrp" not in decl_map or decl_map.get("mrp", {}).get("numeric_value") != 245.0
    # N Ei 245 is a batch number, NOT a manufacturing date
    assert "batch_number" in decl_map
    assert "N Ei 245" in decl_map["batch_number"]["normalized_value"]
    assert "manufacturing_date" not in decl_map


def test_declaration_manufacturing_date_proximity_and_lookahead():
    """
    Tests manufacturing date extraction when printed near MRP/Rupee or multi-line batch headers.
    """
    extractor = DeclarationExtractor()

    # Case 1: Date printed near Rs 20
    spans_near_mrp = [
        {"text": "Rs 20 (incl. of all taxes)", "confidence": 0.95, "bbox": [10, 10, 50, 20], "image_id": "img_1"},
        {"text": "08/2026", "confidence": 0.92, "bbox": [10, 30, 50, 40], "image_id": "img_1"}
    ]
    decls_near = extractor.extract_from_spans(spans_near_mrp)
    decl_map_near = {d["field_name"]: d for d in decls_near}
    assert "mrp" in decl_map_near
    assert "manufacturing_date" in decl_map_near
    assert decl_map_near["manufacturing_date"]["normalized_value"] == "08/2026"

    # Case 2: Multi-line Batch & Mfd header lookahead with valid date
    spans_batch = [
        {"text": "Batch No., Mfd. & use by date:", "confidence": 0.94, "bbox": [10, 10, 50, 20], "image_id": "img_1"},
        {"text": "24/05/2026", "confidence": 0.93, "bbox": [10, 25, 50, 35], "image_id": "img_1"}
    ]
    decls_batch = extractor.extract_from_spans(spans_batch)
    decl_map_batch = {d["field_name"]: d for d in decls_batch}
    assert "manufacturing_date" in decl_map_batch
    assert decl_map_batch["manufacturing_date"]["normalized_value"] == "24/05/2026"

    # Case 3: Standalone Month Year e.g. JAN 2026
    spans_month = [
        {"text": "Net Qty: 50 g", "confidence": 0.95, "bbox": [10, 10, 50, 20], "image_id": "img_1"},
        {"text": "JAN 2026", "confidence": 0.91, "bbox": [10, 30, 50, 40], "image_id": "img_1"}
    ]
    decls_month = extractor.extract_from_spans(spans_month)
    decl_map_month = {d["field_name"]: d for d in decls_month}
    assert "manufacturing_date" in decl_map_month
    assert decl_map_month["manufacturing_date"]["normalized_value"] == "JAN 2026"


def test_composite_mrp_usp_and_fssai_and_pincode():
    extractor = DeclarationExtractor()
    spans = [
        {"text": "170.00(Rs.0.85/g)", "confidence": 0.95, "bbox": [10, 10, 50, 20], "image_id": "img_front"},
        {"text": "[inclusive of all taxes]", "confidence": 0.94, "bbox": [10, 22, 50, 30], "image_id": "img_front"},
        {"text": "fssai Lic. No. 10017042003191", "confidence": 0.96, "bbox": [10, 40, 50, 50], "image_id": "img_back"},
        {"text": "Perundurai, Erode - 638052, Tamil Nadu", "confidence": 0.93, "bbox": [10, 60, 50, 70], "image_id": "img_back"},
        {"text": "100% Vegetarian Product", "confidence": 0.97, "bbox": [10, 80, 50, 90], "image_id": "img_front"}
    ]
    decls = extractor.extract_from_spans(spans)
    decl_map = {d["field_name"]: d for d in decls}

    assert "mrp" in decl_map
    assert decl_map["mrp"]["numeric_value"] == 170.0
    assert decl_map["mrp"]["has_tax_inclusive"] is True

    assert "unit_sale_price" in decl_map
    assert decl_map["unit_sale_price"]["price"] == 0.85
    assert decl_map["unit_sale_price"]["unit"] == "g"

    assert "fssai_license" in decl_map
    assert decl_map["fssai_license"]["license_number"] == "10017042003191"

    assert "pin_code" in decl_map
    assert decl_map["pin_code"]["normalized_value"] == "638052"

    assert "veg_status" in decl_map
    assert decl_map["veg_status"]["normalized_value"] == "VEGETARIAN"


def test_merge_multi_view_declarations():
    extractor = DeclarationExtractor()
    # Front view declarations
    front_decls = [
        {"field_name": "net_quantity", "normalized_value": "200 g", "confidence": 0.98, "image_id": "img_1"},
        {"field_name": "generic_name", "normalized_value": "Pizza Cheese", "confidence": 0.91, "image_id": "img_1"}
    ]
    # Back view declarations
    back_decls = [
        {"field_name": "mrp", "normalized_value": "₹ 170.00", "confidence": 0.95, "image_id": "img_2"},
        {"field_name": "fssai_license", "normalized_value": "FSSAI Lic. No. 10017042003191", "confidence": 0.96, "image_id": "img_2"},
        {"field_name": "net_quantity", "normalized_value": "200 g", "confidence": 0.90, "image_id": "img_2"}  # Lower confidence duplicate
    ]

    images_meta = [
        {"id": "img_1", "surface_type": "FRONT"},
        {"id": "img_2", "surface_type": "BACK"}
    ]

    merged = extractor.merge_multi_view_declarations([front_decls, back_decls], images_meta)
    merged_map = {d["field_name"]: d for d in merged}

    assert len(merged) == 4
    assert merged_map["net_quantity"]["image_id"] == "img_1"  # Picked higher confidence front view
    assert merged_map["net_quantity"]["confidence"] == 0.98
    assert len(merged_map["net_quantity"]["all_sources"]) == 2
    assert merged_map["mrp"]["image_id"] == "img_2"
    assert merged_map["fssai_license"]["image_id"] == "img_2"


def test_font_size_compliance_rule7():
    extractor = DeclarationExtractor()
    # 200g pack -> minimum numeral height is 2.0 mm
    comp_ok = extractor.evaluate_font_size_compliance(
        net_quantity_g=200.0,
        numeral_height_px=40.0,
        img_height_px=2400,
        pack_height_mm=180.0
    )
    # 40 * (180 / 2400) = 3.0 mm >= 2.0 mm -> Compliant
    assert comp_ok["is_compliant"] is True
    assert comp_ok["statutory_min_height_mm"] == 2.0
    assert comp_ok["approx_numeral_height_mm"] == 3.0

    # Small 10px height -> 0.75 mm < 2.0 mm -> Non-compliant
    comp_violation = extractor.evaluate_font_size_compliance(
        net_quantity_g=200.0,
        numeral_height_px=10.0,
        img_height_px=2400,
        pack_height_mm=180.0
    )
    assert comp_violation["is_compliant"] is False
    assert comp_violation["approx_numeral_height_mm"] == 0.75


def test_expiry_date_formats_from_real_ocr_spans():
    """Tests expiry_date and mfg_date extraction on real raw OCR spans observed in dataset_images."""
    extractor = DeclarationExtractor()

    # Case 1: Amul Ice Cream (IMG_5434.jpg) - DD/MON/YY with slash + OCR '7' for rupee symbol
    spans_amul = [
        {"text": "MRP7 215.00 PKd:06/AUG/26", "confidence": 0.90, "bbox": [368.6, 1463.7, 1245.9, 1564.1], "image_id": "IMG_5434.jpg"},
        {"text": "EXP:06/AUG/27 BN:INF2181", "confidence": 0.93, "bbox": [355.5, 1525.4, 1198.0, 1608.9], "image_id": "IMG_5434.jpg"},
    ]
    m_amul = {d["field_name"]: d for d in extractor.extract_from_spans(spans_amul)}
    assert m_amul["mrp"]["numeric_value"] == 215.0
    assert m_amul["manufacturing_date"]["normalized_value"] == "06/AUG/26"
    assert m_amul["expiry_date"]["normalized_value"] == "06/AUG/27"

    # Case 1b: Dotted '7.' for rupee symbol ('MRP7. 215.00. Pkd:06/AUG/26')
    spans_amul_dotted = [
        {"text": "MRP7. 215.00. Pkd:06/AUG/26", "confidence": 0.90, "bbox": [368.6, 1463.7, 1245.9, 1564.1], "image_id": "IMG_5434.HEIC"},
    ]
    m_amul_dotted = {d["field_name"]: d for d in extractor.extract_from_spans(spans_amul_dotted)}
    assert m_amul_dotted["mrp"]["numeric_value"] == 215.0
    assert m_amul_dotted["manufacturing_date"]["normalized_value"] == "06/AUG/26"

    # Case 2: Milky Mist Paneer (IMG_5421.jpg) - separate anchor & inkjet spans + dot-matrix 'AU3'
    spans_mm = [
        {"text": "1 Mfg.On", "confidence": 0.88, "bbox": [604.4, 1350.0, 690.6, 1391.1], "image_id": "IMG_5421.jpg"},
        {"text": "31AU32026", "confidence": 0.91, "bbox": [804.3, 1339.1, 987.4, 1387.5], "image_id": "IMG_5421.jpg"},
        {"text": "14 SEP2026", "confidence": 0.95, "bbox": [804.3, 1370.6, 988.6, 1416.5], "image_id": "IMG_5421.jpg"},
        {"text": "USEBY", "confidence": 0.99, "bbox": [618.8, 1385.1, 687.0, 1422.6], "image_id": "IMG_5421.jpg"},
    ]
    m_mm = {d["field_name"]: d for d in extractor.extract_from_spans(spans_mm)}
    assert m_mm["manufacturing_date"]["normalized_value"] == "31AUG2026"
    assert m_mm["expiry_date"]["normalized_value"] == "14 SEP2026"

    # Case 3: Hungritos Fries (IMG_5428.jpg + ROI) & Britannia (IMG_5439.jpg + ROI)
    spans_hung = [
        {"text": "Date of Pkg.:", "confidence": 0.98, "bbox": [937.1, 1808.5, 1113.0, 1864.1], "image_id": "IMG_5428.jpg"},
        {"text": "23/07/2026", "confidence": 0.93, "bbox": [1150.0, 1810.0, 1340.0, 1860.0], "image_id": "IMG_5428.jpg"},
        {"text": "Use By Date:", "confidence": 0.94, "bbox": [939.5, 1894.4, 1114.2, 1939.1], "image_id": "IMG_5428.jpg"},
        {"text": "22/07/2027 H15", "confidence": 0.82, "bbox": [1150.0, 1895.0, 1380.0, 1940.0], "image_id": "IMG_5428.jpg"},
    ]
    m_hung = {d["field_name"]: d for d in extractor.extract_from_spans(spans_hung)}
    assert m_hung["manufacturing_date"]["normalized_value"] == "23/07/2026"
    assert m_hung["expiry_date"]["normalized_value"] == "22/07/2027"

    spans_brit = [
        {"text": "PKD.", "confidence": 0.93, "bbox": [969.0, 1922.0, 1018.0, 2008.0], "image_id": "IMG_5439.jpg"},
        {"text": "22/08/26", "confidence": 1.00, "bbox": [980.0, 2089.0, 1016.0, 2196.0], "image_id": "IMG_5439.jpg"},
        {"text": "USEBY", "confidence": 0.99, "bbox": [910.0, 1895.0, 974.0, 2016.0], "image_id": "IMG_5439.jpg"},
        {"text": "21/05/27", "confidence": 1.00, "bbox": [912.0, 2089.0, 960.0, 2196.0], "image_id": "IMG_5439.jpg"},
    ]
    m_brit = {d["field_name"]: d for d in extractor.extract_from_spans(spans_brit)}
    assert m_brit["manufacturing_date"]["normalized_value"] == "22/08/26"
    assert m_brit["expiry_date"]["normalized_value"] == "21/05/27"


def test_best_before_relative_and_bb_and_iso_guard():
    """Tests relative 'Best before X months', 'BB' prefix, and ISO 14001-2015 false-positive guard."""
    extractor = DeclarationExtractor()
    spans_bb = [
        {"text": "PKD: 08/26", "confidence": 0.95, "bbox": [10, 10, 100, 30]},
        {"text": "Best before 6 months from packaging", "confidence": 0.96, "bbox": [10, 40, 240, 60]},
    ]
    m_bb = {d["field_name"]: d for d in extractor.extract_from_spans(spans_bb)}
    assert m_bb["expiry_date"]["normalized_value"].lower() == "6 months from packaging"

    spans_short = [{"text": "BB: 12/27", "confidence": 0.94, "bbox": [10, 10, 100, 30]}]
    m_short = {d["field_name"]: d for d in extractor.extract_from_spans(spans_short)}
    assert m_short["expiry_date"]["normalized_value"] == "12/27"

    spans_iso = [
        {"text": "Net Qty: 200 g", "confidence": 0.96, "bbox": [10, 10, 100, 30]},
        {"text": "14001-2015", "confidence": 0.95, "bbox": [10, 40, 100, 60]},
    ]
    m_iso = {d["field_name"]: d for d in extractor.extract_from_spans(spans_iso)}
    assert "manufacturing_date" not in m_iso


def test_cue_header_lookahead_and_payload_validation():
    """Fix 2a: Bare manufacturer / consumer-care cue lines collect payload lines until stop and reject empty headers."""
    extractor = DeclarationExtractor()

    # Multi-line cue headers followed by payload lines and stopped by Net Weight / MRP
    spans = [
        {"text": "Manufactured & Packed by:", "confidence": 0.95, "bbox": [10, 10, 200, 30], "image_id": "syn_1"},
        {"text": "Sunrise Grain Mills Pvt. Ltd.", "confidence": 0.94, "bbox": [10, 32, 220, 50], "image_id": "syn_1"},
        {"text": "Plot 42, Industrial Estate", "confidence": 0.92, "bbox": [10, 52, 220, 70], "image_id": "syn_1"},
        {"text": "Net Weight: 500 g", "confidence": 0.97, "bbox": [10, 75, 160, 95], "image_id": "syn_1"},
        {"text": "For Consumer Complaints contact:", "confidence": 0.96, "bbox": [10, 100, 240, 120], "image_id": "syn_1"},
        {"text": "Customer Care Cell, PO Box 99", "confidence": 0.91, "bbox": [10, 122, 240, 140], "image_id": "syn_1"},
        {"text": "Call: 1800-111-2233", "confidence": 0.95, "bbox": [10, 142, 200, 160], "image_id": "syn_1"},
        {"text": "care@sunrisegrain.example.com", "confidence": 0.94, "bbox": [10, 162, 240, 180], "image_id": "syn_1"},
    ]
    decl_map = {d["field_name"]: d for d in extractor.extract_from_spans(spans)}
    assert "manufacturer" in decl_map
    assert "Sunrise Grain Mills Pvt. Ltd." in decl_map["manufacturer"]["normalized_value"]
    assert "Net Weight" not in decl_map["manufacturer"]["normalized_value"]

    assert "consumer_care" in decl_map
    assert "1800-111-2233" in decl_map["consumer_care"]["normalized_value"]
    assert "care@sunrisegrain.example.com" in decl_map["consumer_care"]["normalized_value"]

    # Bare headers without payload must NOT emit empty cue boilerplate
    spans_empty = [
        {"text": "MFD: 05/2026", "confidence": 0.95, "bbox": [10, 10, 140, 30], "image_id": "syn_2"},
        {"text": "Manufactured by:", "confidence": 0.95, "bbox": [10, 35, 140, 55], "image_id": "syn_2"},
        {"text": "Net Qty: 250 g", "confidence": 0.96, "bbox": [10, 60, 140, 80], "image_id": "syn_2"},
        {"text": "For Customer Complaints Contact:", "confidence": 0.95, "bbox": [10, 85, 220, 105], "image_id": "syn_2"},
        {"text": "MRP Rs. 60.00", "confidence": 0.97, "bbox": [10, 110, 140, 130], "image_id": "syn_2"},
    ]
    empty_map = {d["field_name"]: d for d in extractor.extract_from_spans(spans_empty)}
    assert "manufacturer" not in empty_map
    assert "consumer_care" not in empty_map


def test_nutrition_table_and_usp_guards():
    """Fix 2a: Nutrition-table numerals and USP per-unit rates do not override MRP or Net Quantity."""
    extractor = DeclarationExtractor()
    spans = [
        {"text": "Nutrition Facts per 100g", "confidence": 0.98, "bbox": [10, 10, 200, 30], "image_id": "syn_3"},
        {"text": "Protein", "confidence": 0.99, "bbox": [10, 35, 100, 55], "image_id": "syn_3"},
        {"text": "12.50 g", "confidence": 0.99, "bbox": [140, 35, 210, 55], "image_id": "syn_3"},
        {"text": "Total Fat", "confidence": 0.99, "bbox": [10, 60, 100, 80], "image_id": "syn_3"},
        {"text": "Rs. 0.40 per g", "confidence": 0.96, "bbox": [10, 90, 150, 110], "image_id": "syn_3"},
        {"text": "MRP Rs. 80.00", "confidence": 0.93, "bbox": [10, 120, 150, 140], "image_id": "syn_3"},
        {"text": "Net Weight: 200 g", "confidence": 0.92, "bbox": [10, 150, 160, 170], "image_id": "syn_3"},
    ]
    decl_map = {d["field_name"]: d for d in extractor.extract_from_spans(spans)}
    assert decl_map["mrp"]["numeric_value"] == 80.0
    assert decl_map["net_quantity"]["quantity"] == 200.0
    assert decl_map["net_quantity"]["unit"] == "g"


def test_ocr_degluing_camelcase_and_suffixes():
    """Fix 2b: De-gluing separates CamelCase, PVT/LTD/LIMITED, and relative expiry tokens while preserving emails."""
    extractor = DeclarationExtractor()
    spans = [
        {"text": "ManufacturedBy:HorizonFoodsPvt.Ltd.", "confidence": 0.95, "bbox": [10, 10, 300, 30], "image_id": "syn_4"},
        {"text": "NORTHERNSPICESLIMITED", "confidence": 0.92, "bbox": [10, 35, 250, 55], "image_id": "syn_4"},
        {"text": "CustomerCare:support@horizonfoods.example.com", "confidence": 0.96, "bbox": [10, 60, 340, 80], "image_id": "syn_4"},
        {"text": "BestBefore9MONTHSFROMMANUFACTURED", "confidence": 0.94, "bbox": [10, 85, 320, 105], "image_id": "syn_4"},
    ]
    decl_map = {d["field_name"]: d for d in extractor.extract_from_spans(spans)}
    assert "Horizon Foods Pvt. Ltd." in decl_map["manufacturer"]["normalized_value"]
    assert "NORTHERNSPICES LIMITED" in decl_map["manufacturer"]["normalized_value"]
    assert "support@horizonfoods.example.com" in decl_map["consumer_care"]["normalized_value"]
    assert "expiry_date" in decl_map
    assert "9 MONTHS FROM MANUFACTURE" in decl_map["expiry_date"]["normalized_value"]


def test_date_role_pairing_and_chronology_guard():
    """Fix 2c: Date pairing enforces proximity and chronological order (manufacturing_date <= expiry_date)."""
    extractor = DeclarationExtractor()
    # Stacked headers where chronological order disambiguates two calendar dates
    spans_chrono = [
        {"text": "Mfd. Date", "confidence": 0.95, "bbox": [10, 10, 90, 30], "image_id": "syn_5"},
        {"text": "Use by", "confidence": 0.95, "bbox": [10, 35, 90, 55], "image_id": "syn_5"},
        {"text": "15/06/2027", "confidence": 0.95, "bbox": [120, 36, 220, 56], "image_id": "syn_5"},
        {"text": "16/06/2026", "confidence": 0.95, "bbox": [120, 11, 220, 31], "image_id": "syn_5"},
    ]
    m_chrono = {d["field_name"]: d for d in extractor.extract_from_spans(spans_chrono)}
    assert m_chrono["manufacturing_date"]["normalized_value"] == "16/06/2026"
    assert m_chrono["expiry_date"]["normalized_value"] == "15/06/2027"

    # Reversed inline dates caught by chronological consistency guard
    spans_reversed = [
        {"text": "Mfg: 10/11/2027", "confidence": 0.94, "bbox": [10, 10, 160, 30], "image_id": "syn_6"},
        {"text": "Exp: 10/11/2026", "confidence": 0.94, "bbox": [10, 40, 160, 60], "image_id": "syn_6"},
    ]
    m_rev = {d["field_name"]: d for d in extractor.extract_from_spans(spans_reversed)}
    assert m_rev["manufacturing_date"]["normalized_value"] == "10/11/2026"
    assert m_rev["expiry_date"]["normalized_value"] == "10/11/2027"


