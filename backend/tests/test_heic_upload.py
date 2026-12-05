import io
import os
import pillow_heif
from PIL import Image, ImageDraw, ImageFont
from fastapi.testclient import TestClient

from app.main import app
from app.services.image_io import decode_heif_to_pil, is_heif_data, load_image_bgr


def _make_heic_bytes_with_text() -> bytes:
    """Create a realistic high-res in-memory HEIC package image with statutory text."""
    img = Image.new("RGB", (900, 900), color=(245, 245, 240))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=28)
    lines = [
        "TEST DAIRY PACK",
        "Net Weight: 200 g",
        "MRP Rs. 165.00 (Incl. of all taxes)",
        "PKD: 15/09/2026",
        "USE BY: 14/06/2027",
        "FSSAI Lic. No. 10012022000189",
        "Manufactured by: Parag Milk Foods Ltd, Pune - 410503",
        "Customer Care: customercare@parag.com",
    ]
    y = 80
    for line in lines:
        draw.text((60, y), line, fill=(20, 20, 20), font=font)
        y += 80

    heif_file = pillow_heif.from_pillow(img)
    buf = io.BytesIO()
    heif_file.save(buf, format="HEIF")
    return buf.getvalue()


def test_heif_decode_and_bgr_load(tmp_path):
    heic_bytes = _make_heic_bytes_with_text()
    assert is_heif_data("sample.HEIC", heic_bytes)

    pil_im = decode_heif_to_pil(heic_bytes)
    assert pil_im.mode == "RGB"
    assert pil_im.size == (900, 900)

    heic_path = tmp_path / "sample.HEIC"
    heic_path.write_bytes(heic_bytes)
    bgr = load_image_bgr(str(heic_path))
    assert bgr is not None
    assert bgr.shape == (900, 900, 3)


def test_heic_preview_upload_and_process_flow():
    heic_bytes = _make_heic_bytes_with_text()
    client = TestClient(app)

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "inspector@gov.in", "password": "demo"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # 1. Preview endpoint converts HEIC -> browser-ready JPEG data URL
    prev = client.post(
        "/api/v1/inspections/preview",
        files={"file": ("IMG_TEST.HEIC", heic_bytes, "image/heic")},
        headers=headers,
    )
    assert prev.status_code == 200, prev.text
    assert prev.json()["preview_data_url"].startswith("data:image/jpeg;base64,")

    # 2. Upload to inspection saves JPEG, computes quality, runs OCR, and generates PDF
    created = client.post(
        "/api/v1/inspections",
        json={"product_name": "HEIC Upload Pack", "category": "PACKAGED_FOOD"},
        headers=headers,
    )
    assert created.status_code == 200
    insp_id = created.json()["id"]

    uploaded = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        files={"file": ("IMG_TEST.HEIC", heic_bytes, "image/heic")},
        data={"surface_type": "BACK"},
        headers=headers,
    )
    assert uploaded.status_code == 200, uploaded.text
    img_data = uploaded.json()
    assert img_data["file_path"].lower().endswith(".jpg")
    assert os.path.exists(img_data["file_path"])
    assert img_data["quality_score"] > 0.0
    assert not img_data["quality_metadata"].get("retake_required")
    assert len(img_data["ocr_raw_data"]) > 0

    processed = client.post(f"/api/v1/inspections/{insp_id}/process", headers=headers)
    assert processed.status_code == 200, processed.text
    detail = processed.json()
    assert detail["overall_outcome"] in ("PASS", "REVIEW", "POSSIBLE_NON_COMPLIANCE")
    assert detail["report_path"] and os.path.exists(detail["report_path"])
