import io
import os
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.main import app
from app.services.inspection_pipeline import run_image_ocr_pipeline
from app.services.image_io import load_image_bgr


def _auth_headers(client: TestClient, email: str = "inspector@gov.in") -> dict:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": "demo"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_direct_pipeline_matches_api_upload_and_retake_gate(tmp_path):
    """Direct run_image_ocr_pipeline and API upload share exact retake gate and OCR extraction."""
    img = Image.new("RGB", (900, 900), color=(245, 245, 240))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=26)
    lines = [
        "PARAG MILK FOODS LTD",
        "Net Weight: 200 g",
        "MRP Rs. 165.00 (Incl. of all taxes)",
        "PKD: 06/AUG/26",
        "FSSAI Lic. No. 10012022001320",
    ]
    for i, line in enumerate(lines):
        draw.text((50, 80 + i * 80), line, fill=(15, 15, 15), font=font)

    sharp_path = tmp_path / "sharp_pack.jpg"
    img.save(sharp_path, format="JPEG", quality=92)

    direct_res = run_image_ocr_pipeline(str(sharp_path), surface_type="FRONT", ocr_mode="accurate", use_quality_gate=True)
    assert not direct_res["retake_required"]
    assert len(direct_res["ocr_spans"]) > 0
    direct_fields = {d["field_name"] for d in direct_res["declarations"]}

    client = TestClient(app)
    hdr = _auth_headers(client, "inspector@gov.in")
    insp_id = client.post("/api/v1/inspections", json={"product_name": "Parity Check"}, headers=hdr).json()["id"]
    with open(sharp_path, "rb") as fh:
        up = client.post(
            f"/api/v1/inspections/{insp_id}/images",
            files={"file": ("sharp_pack.jpg", fh, "image/jpeg")},
            data={"surface_type": "FRONT", "ocr_mode": "accurate"},
            headers=hdr,
        )
    assert up.status_code == 200, up.text
    api_img = up.json()
    assert not api_img["quality_metadata"]["retake_required"]
    assert len(api_img["ocr_raw_data"]) == len(direct_res["ocr_spans"])

    proc = client.post(f"/api/v1/inspections/{insp_id}/process", headers=hdr)
    assert proc.status_code == 200
    api_fields = {d["field_name"] for d in proc.json()["declarations"]}
    assert direct_fields <= api_fields


def test_exif_rotated_jpeg_loaded_upright(tmp_path):
    """JPEG with EXIF Orientation=6 (90 CW) must be transposed upright before OCR/quality checks."""
    img = Image.new("RGB", (600, 300), color=(240, 240, 240))
    exif = Image.Exif()
    exif[0x0112] = 6
    exif_path = tmp_path / "exif6.jpg"
    img.save(exif_path, format="JPEG", exif=exif.tobytes())

    bgr = load_image_bgr(str(exif_path))
    assert bgr is not None
    assert bgr.shape == (600, 300, 3)


def test_viewer_role_403_and_oversize_413(monkeypatch):
    """VIEWER receives 403 on write endpoints; oversized uploads return clean 413."""
    client = TestClient(app)
    viewer_hdr = _auth_headers(client, "viewer@gov.in")
    res_403 = client.post("/api/v1/inspections", json={"product_name": "Forbidden"}, headers=viewer_hdr)
    assert res_403.status_code == 403
    assert "VIEWER" in res_403.json()["detail"]

    insp_hdr = _auth_headers(client, "inspector@gov.in")
    insp_id = client.post("/api/v1/inspections", json={"product_name": "Size Limit"}, headers=insp_hdr).json()["id"]

    import app.services.storage_service as storage_mod
    monkeypatch.setattr(storage_mod, "MAX_UPLOAD_BYTES", 1024)
    big_bytes = b"x" * 2048
    res_413 = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        files={"file": ("too_big.jpg", io.BytesIO(big_bytes), "image/jpeg")},
        data={"surface_type": "FRONT"},
        headers=insp_hdr,
    )
    assert res_413.status_code == 413
    assert "exceeds maximum allowed size" in res_413.json()["detail"]
