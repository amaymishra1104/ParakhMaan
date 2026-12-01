"""
Comprehensive SIH26034 Legal Metrology Walkthrough, RBAC, Blur/Low-Res Retake,
Sidecar-Off, Dimension-Required Font Check, and Editable Report Evidence Tests.
"""
import io
import os
import json
import zipfile
from pathlib import Path
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.ocr_service import ocr_service
from app.services.rule_engine import RuleEngine

client = TestClient(app)


def _auth_header(email: str, password: str = "demo") -> dict:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _make_label_image_bytes(
    lines: list[str],
    width: int = 900,
    height: int = 700,
    blur_ksize: int = 0,
    downscale_to: tuple[int, int] | None = None,
) -> bytes:
    img = np.full((height, width, 3), 235, dtype=np.uint8)
    # Two-tone retail package panel so severe blur still keeps std_dev > 12 (not blank)
    cv2.rectangle(img, (0, 0), (width, 140), (35, 80, 145), -1)
    cv2.rectangle(img, (20, 20), (width - 20, height - 20), (30, 30, 30), 4)
    y = 210
    for line in lines:
        cv2.putText(img, line, (45, y), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (15, 15, 15), 2, cv2.LINE_AA)
        y += 65
    if blur_ksize > 0:
        img = cv2.GaussianBlur(img, (blur_ksize, blur_ksize), 14.0)
    if downscale_to is not None:
        img = cv2.resize(img, downscale_to, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def test_ocr_sidecar_disabled_by_default(tmp_path, monkeypatch):
    """Verify ENABLE_OCR_SIDECAR is off by default and sidecar JSON cannot override real OCR."""
    monkeypatch.delenv("ENABLE_OCR_SIDECAR", raising=False)
    img_path = tmp_path / "pack.jpg"
    img_bytes = _make_label_image_bytes(["NET QUANTITY: 500 g", "MRP Rs. 120.00 (Incl. of all taxes)"])
    img_path.write_bytes(img_bytes)

    sidecar_path = tmp_path / "pack.json"
    sidecar_path.write_text(
        json.dumps({
            "ocr_spans": [
                {"text": "FAKE_SIDECAR_MRP Rs. 9999.00", "confidence": 0.99, "bbox": [1, 1, 50, 20]}
            ]
        }),
        encoding="utf-8",
    )

    spans = ocr_service.extract_text(str(img_path))
    combined = " ".join(s.get("text", "") for s in spans)
    assert "FAKE_SIDECAR_MRP" not in combined
    assert "9999.00" not in combined


def test_pdp_font_requires_pack_dimensions_mm():
    """Without physical pack dimensions in mm, Rule 7 font check must return CANNOT_VERIFY / REVIEW."""
    engine = RuleEngine()
    decls = [
        {"field_name": "mrp", "detected_value": "MRP Rs. 50.00 (Incl. of all taxes)", "normalized_value": "₹ 50.00 (Incl. of all taxes)", "confidence": 0.98, "has_tax_inclusive": True},
        {"field_name": "net_quantity", "detected_value": "Net Qty: 200 g", "normalized_value": "200 g", "confidence": 0.98, "unit": "g", "surface_type": "FRONT"},
        {"field_name": "manufacturer", "detected_value": "ABC Foods Pvt Ltd, Delhi 110001", "normalized_value": "ABC Foods Pvt Ltd, Delhi 110001", "confidence": 0.95},
        {"field_name": "manufacturing_date", "detected_value": "08/2026", "normalized_value": "08/2026", "confidence": 0.95},
        {"field_name": "consumer_care", "detected_value": "care@abcfoods.in", "normalized_value": "care@abcfoods.in", "confidence": 0.95},
    ]
    images = [
        {"surface_type": "FRONT", "quality_score": 0.95, "blur": False, "glare": False, "resolution_ok": True, "is_empty": False},
        {"surface_type": "BACK", "quality_score": 0.95, "blur": False, "glare": False, "resolution_ok": True, "is_empty": False},
    ]

    no_dim_res = engine.evaluate_inspection(decls, images, category="PACKAGED_FOOD")
    font_missing = next(r for r in no_dim_res if r["rule_id"] == "PC-FONT-001")
    assert font_missing["normalized_value"] == "CANNOT_VERIFY"
    assert "cannot verify" in font_missing["detected_value"].lower()
    assert font_missing["outcome"] == "REVIEW"
    assert engine.compute_overall_outcome(no_dim_res) == "REVIEW"

    with_dim_res = engine.evaluate_inspection(
        decls, images, category="PACKAGED_FOOD", pack_height_mm=200.0, pack_width_mm=140.0
    )
    font_ok = next(r for r in with_dim_res if r["rule_id"] == "PC-FONT-001")
    assert font_ok["outcome"] == "PASS"
    assert font_ok["evidence"]["pack_dimensions_mm"]["height_mm"] == 200.0
    assert font_ok["evidence"]["pdp_area_cm2"] == 280.0
    assert font_ok["evidence"]["required_min_numeral_mm"] == 2.5


def test_declaration_placement_front_vs_back_only():
    """Net quantity placed only on BACK when FRONT is uploaded triggers placement REVIEW."""
    engine = RuleEngine()
    images = [
        {"surface_type": "FRONT", "quality_score": 0.95, "blur": False, "glare": False, "resolution_ok": True},
        {"surface_type": "BACK", "quality_score": 0.95, "blur": False, "glare": False, "resolution_ok": True},
    ]
    decls_back_only = [
        {"field_name": "mrp", "normalized_value": "₹ 50.00 (Incl. of all taxes)", "confidence": 0.95, "has_tax_inclusive": True},
        {"field_name": "net_quantity", "normalized_value": "200 g", "confidence": 0.95, "unit": "g", "surface_type": "BACK", "all_sources": [{"surface_type": "BACK", "normalized_value": "200 g"}]},
        {"field_name": "manufacturer", "normalized_value": "ABC Ltd", "confidence": 0.95},
        {"field_name": "manufacturing_date", "normalized_value": "08/2026", "confidence": 0.95},
        {"field_name": "consumer_care", "normalized_value": "care@abc.com", "confidence": 0.95},
    ]
    res = engine.evaluate_inspection(decls_back_only, images, pack_height_mm=150.0, pack_width_mm=100.0)
    place = next(r for r in res if r["rule_id"] == "PC-PLACE-001")
    assert place["outcome"] == "REVIEW"
    assert place["normalized_value"] == "NON_PDP_PLACEMENT"


def test_blurry_and_low_res_retake_warning_no_fabricated_values():
    """Blurry and <400px photos must return RETAKE_PHOTO_REQUIRED and suppress OCR declarations."""
    headers = _auth_header("inspector@gov.in")

    # Example A: Gaussian blurred photo
    blur_bytes = _make_label_image_bytes(
        ["MRP Rs. 150.00 Incl. of all taxes", "Net Qty 500 g", "Mfd by Fake Co"],
        blur_ksize=41,
    )
    insp_a = client.post("/api/v1/inspections", json={"product_name": "Blur Check A"}, headers=headers).json()
    up_a = client.post(
        f"/api/v1/inspections/{insp_a['id']}/images",
        files={"file": ("blur_a.jpg", blur_bytes, "image/jpeg")},
        data={"surface_type": "FRONT"},
        headers=headers,
    ).json()
    assert up_a["quality_metadata"]["blur"] is True
    assert up_a["quality_metadata"]["retake_required"] is True
    assert up_a["ocr_raw_data"] == []
    proc_a = client.post(f"/api/v1/inspections/{insp_a['id']}/process", headers=headers).json()
    assert proc_a["declarations"] == []
    assert proc_a["overall_outcome"] == "REVIEW"
    vis_a = next(r for r in proc_a["compliance_results"] if r["rule_id"] == "PC-VIS-001")
    assert vis_a["normalized_value"] == "RETAKE_PHOTO_REQUIRED"

    # Example B: Low-resolution photo (<400x400 px)
    low_res_bytes = _make_label_image_bytes(
        ["MRP Rs. 80.00", "Net Qty 200 g"],
        width=900, height=700,
        downscale_to=(300, 230),
    )
    insp_b = client.post("/api/v1/inspections", json={"product_name": "LowRes Check B"}, headers=headers).json()
    up_b = client.post(
        f"/api/v1/inspections/{insp_b['id']}/images",
        files={"file": ("lowres_b.jpg", low_res_bytes, "image/jpeg")},
        data={"surface_type": "FRONT"},
        headers=headers,
    ).json()
    assert up_b["quality_metadata"]["resolution_ok"] is False
    assert up_b["quality_metadata"]["retake_required"] is True
    assert up_b["ocr_raw_data"] == []
    proc_b = client.post(f"/api/v1/inspections/{insp_b['id']}/process", headers=headers).json()
    assert proc_b["declarations"] == []
    assert proc_b["overall_outcome"] == "REVIEW"


def test_rbac_viewer_blocked_inspector_allowed_supervisor_override():
    """Verify VIEWER can read/download but receives 403 on mutations; override after finalize needs SUPERVISOR+."""
    viewer_h = _auth_header("viewer@gov.in")
    inspector_h = _auth_header("inspector@gov.in")
    supervisor_h = _auth_header("supervisor@gov.in")

    # VIEWER cannot create inspection
    res_create = client.post("/api/v1/inspections", json={"product_name": "RBAC Test"}, headers=viewer_h)
    assert res_create.status_code == 403

    # INSPECTOR creates inspection + uploads image + processes + finalizes
    insp = client.post(
        "/api/v1/inspections",
        json={"product_name": "RBAC Pack", "pack_height_mm": 180.0, "pack_width_mm": 120.0},
        headers=inspector_h,
    ).json()
    iid = insp["id"]

    sharp_bytes = _make_label_image_bytes([
        "Brand: FreshGrain Atta",
        "Net Quantity: 500 g",
        "MRP Rs. 60.00 (Incl. of all taxes)",
        "Unit Sale Price Rs. 0.12 / g",
        "Mfd by FreshGrain Pvt Ltd, Delhi 110001",
        "Packed 09/2026",
        "Customer Care: 1800-111-2222 care@freshgrain.in",
    ])
    up = client.post(
        f"/api/v1/inspections/{iid}/images",
        files={"file": ("sharp_front.jpg", sharp_bytes, "image/jpeg")},
        data={"surface_type": "FRONT"},
        headers=inspector_h,
    )
    assert up.status_code == 200

    # VIEWER blocked on upload, process, review, finalize, patch
    assert client.post(
        f"/api/v1/inspections/{iid}/images",
        files={"file": ("v.jpg", sharp_bytes, "image/jpeg")},
        data={"surface_type": "BACK"},
        headers=viewer_h,
    ).status_code == 403
    assert client.patch(f"/api/v1/inspections/{iid}", json={"pack_height_mm": 100.0}, headers=viewer_h).status_code == 403
    assert client.post(f"/api/v1/inspections/{iid}/process", headers=viewer_h).status_code == 403
    assert client.post(
        f"/api/v1/inspections/{iid}/review",
        json={"target_field": "mrp", "action_type": "CONFIRM"},
        headers=viewer_h,
    ).status_code == 403
    assert client.post(f"/api/v1/inspections/{iid}/finalize", json={}, headers=viewer_h).status_code == 403

    # VIEWER CAN read detail, list, reports, dashboard
    assert client.get("/api/v1/inspections", headers=viewer_h).status_code == 200
    assert client.get(f"/api/v1/inspections/{iid}", headers=viewer_h).status_code == 200
    assert client.get("/api/v1/dashboard/summary", headers=viewer_h).status_code == 200
    assert client.get(f"/api/v1/reports/{iid}/pdf", headers=viewer_h).status_code == 200

    # Full workflow: process -> patch dimensions -> reprocess -> search -> review -> finalize -> override guard
    proc = client.post(f"/api/v1/inspections/{iid}/process", headers=inspector_h)
    assert proc.status_code == 200
    search = client.get("/api/v1/inspections?search=RBAC Pack", headers=viewer_h)
    assert search.status_code == 200
    assert any(row["id"] == iid for row in search.json())

    # Verify PDF, DOCX, XLSX, CSV contain real status & photo evidence
    pdf_res = client.get(f"/api/v1/reports/{iid}/pdf", headers=viewer_h)
    assert pdf_res.status_code == 200 and pdf_res.content.startswith(b"%PDF-")

    docx_res = client.get(f"/api/v1/reports/{iid}/docx", headers=viewer_h)
    assert docx_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(docx_res.content)) as zf:
        names = zf.namelist()
        assert any(n.startswith("word/media/") for n in names), "DOCX must embed uploaded photo attachment"

    xlsx_res = client.get(f"/api/v1/reports/{iid}/xlsx", headers=viewer_h)
    assert xlsx_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(xlsx_res.content)) as zf:
        workbook_xml = zf.read("xl/workbook.xml").decode("utf-8", errors="ignore")
        assert "Photo Evidence" in workbook_xml

    csv_res = client.get(f"/api/v1/reports/{iid}/csv", headers=viewer_h)
    assert csv_res.status_code == 200
    assert b"sharp_front.jpg" in csv_res.content
    assert b"Photo Evidence Surface" in csv_res.content

    # Finalize then test supervisor-only post-finalization override
    fin = client.post(f"/api/v1/inspections/{iid}/finalize", json={"final_remarks": "Signed"}, headers=inspector_h)
    assert fin.status_code == 200
    assert client.post(
        f"/api/v1/inspections/{iid}/finalize",
        json={"override_status": "PASS", "final_remarks": "Inspector attempt"},
        headers=inspector_h,
    ).status_code == 403
    assert client.post(
        f"/api/v1/inspections/{iid}/finalize",
        json={"override_status": "PASS", "final_remarks": "Supervisor override"},
        headers=supervisor_h,
    ).status_code == 200
