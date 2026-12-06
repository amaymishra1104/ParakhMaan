import io
import os
import sqlite3
from datetime import timedelta

import cv2
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pypdf import PdfReader

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token, get_password_hash, verify_password
from app.main import app
from app.models.all_models import AuditLog, Image as ImageModel, Inspection
from app.services.audit_ledger_service import sha256_file

client = TestClient(app)


def _auth_header(email: str = "inspector@gov.in", password: str = "demo") -> dict:
    rate_limiter.reset()
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _make_sample_jpeg_with_gps_exif(orientation: int = 6) -> bytes:
    im = Image.new("RGB", (700, 450), color=(240, 240, 240))
    draw = ImageDraw.Draw(im)
    draw.rectangle([20, 20, 680, 430], outline=(20, 20, 20), width=4)
    draw.text((60, 120), "PARAG MILK FOODS LTD", fill=(15, 15, 15))
    draw.text((60, 200), "MRP Rs. 165.00 Net Wt 200 g", fill=(15, 15, 15))
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x010F] = "Apple Test Camera"  # Make tag should be stripped
    buf = io.BytesIO()
    im.save(buf, format="JPEG", exif=exif.tobytes(), quality=92)
    return buf.getvalue()


def test_bcrypt_hashing_and_jwt_expiry_and_require_auth(monkeypatch):
    h = get_password_hash("s3cur3Pass!")
    assert h.startswith("$2")
    assert verify_password("s3cur3Pass!", h) is True
    assert verify_password("wrong", h) is False

    # Expired JWT must be rejected
    expired_tok = create_access_token(
        subject="test-sub",
        role="INSPECTOR",
        expires_delta=timedelta(seconds=-10),
    )
    res_exp = client.post(
        "/api/v1/inspections",
        json={"product_name": "Expired Token"},
        headers={"Authorization": f"Bearer {expired_tok}"},
    )
    assert res_exp.status_code == 401

    # REQUIRE_AUTH=true rejects missing Authorization header
    monkeypatch.setattr(settings, "REQUIRE_AUTH", True)
    res_anon = client.post("/api/v1/inspections", json={"product_name": "Anon"})
    assert res_anon.status_code == 401
    monkeypatch.setattr(settings, "REQUIRE_AUTH", False)

    # Public register cannot elevate role to ADMIN
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"attacker_{os.getpid()}_{id(h)}@example.com",
            "full_name": "Attacker",
            "password": "password123",
            "role": "ADMIN",
        },
    )
    assert reg.status_code == 200
    assert reg.json()["role"] == "VIEWER"


def test_cors_locked_and_rate_limits(monkeypatch):
    assert "*" not in settings.BACKEND_CORS_ORIGINS

    rate_limiter.reset()
    monkeypatch.setattr(settings, "LOGIN_RATE_LIMIT_MAX", 2)
    for _ in range(2):
        r = client.post("/api/v1/auth/login", json={"email": "wrong@gov.in", "password": "bad"})
        assert r.status_code == 400
    r3 = client.post("/api/v1/auth/login", json={"email": "wrong@gov.in", "password": "bad"})
    assert r3.status_code == 429
    rate_limiter.reset()


def test_upload_exif_orientation_before_strip_and_type_validation():
    hdr = _auth_header()
    insp_id = client.post("/api/v1/inspections", json={"product_name": "EXIF Strip Test"}, headers=hdr).json()["id"]

    # Reject non-image disguised payload
    bad_up = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        files={"file": ("malware.exe", io.BytesIO(b"MZ_NOT_AN_IMAGE"), "application/octet-stream")},
        data={"surface_type": "FRONT"},
        headers=hdr,
    )
    assert bad_up.status_code == 400

    bad_jpg_bytes = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        files={"file": ("fake.jpg", io.BytesIO(b"not_really_jpeg"), "image/jpeg")},
        data={"surface_type": "FRONT"},
        headers=hdr,
    )
    assert bad_jpg_bytes.status_code == 400

    # Valid JPEG with EXIF Orientation=6 (700x450 -> upright 450x700) + Make tag
    raw_jpg = _make_sample_jpeg_with_gps_exif(orientation=6)
    up = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        files={"file": ("rotated.jpg", io.BytesIO(raw_jpg), "image/jpeg")},
        data={"surface_type": "FRONT"},
        headers=hdr,
    )
    assert up.status_code == 200, up.text
    im_json = up.json()
    assert im_json["sha256_hash"] == sha256_file(im_json["file_path"])

    # Verify stored file is rotated upright AND EXIF metadata stripped
    with Image.open(im_json["file_path"]) as saved:
        assert saved.size == (450, 700)
        assert len(saved.getexif()) == 0


def test_audit_chain_pdf_qr_and_tamper_detection():
    hdr = _auth_header()
    insp_id = client.post("/api/v1/inspections", json={"product_name": "Ledger Tamper Check"}, headers=hdr).json()["id"]

    jpg = _make_sample_jpeg_with_gps_exif(orientation=1)
    up = client.post(
        f"/api/v1/inspections/{insp_id}/images",
        files={"file": ("front.jpg", io.BytesIO(jpg), "image/jpeg")},
        data={"surface_type": "FRONT"},
        headers=hdr,
    )
    assert up.status_code == 200
    img_id = up.json()["id"]
    img_path = up.json()["file_path"]

    proc = client.post(f"/api/v1/inspections/{insp_id}/process", headers=hdr)
    assert proc.status_code == 200
    fin = client.post(f"/api/v1/inspections/{insp_id}/finalize", json={"final_remarks": "Signed"}, headers=hdr)
    assert fin.status_code == 200
    pdf_path = fin.json()["report_path"]
    assert pdf_path and os.path.exists(pdf_path)

    # QR verify URL must appear in generated PDF
    pdf_text = "\n".join((page.extract_text() or "") for page in PdfReader(pdf_path).pages)
    assert f"/verify?inspection_id={insp_id}" in pdf_text

    # Before tampering: chain valid and document status == unchanged
    v_chain = client.get("/api/v1/audit/verify").json()
    assert v_chain["valid"] is True
    assert v_chain["first_broken_entry"] is None

    v_doc = client.get(f"/api/v1/audit/verify/document/{insp_id}").json()
    assert v_doc["status"] == "unchanged"
    assert v_doc["pdf"]["intact"] is True
    assert all(p["intact"] for p in v_doc["photos"])

    # 1. Tamper stored photo bytes on disk -> must fail document verification
    orig_photo_bytes = open(img_path, "rb").read()
    with open(img_path, "wb") as fh:
        fh.write(orig_photo_bytes + b"TAMPER")
    v_photo_tampered = client.get(f"/api/v1/audit/verify/document/{insp_id}").json()
    assert v_photo_tampered["status"] == "modified"
    assert not any(p["intact"] for p in v_photo_tampered["photos"] if p["image_id"] == img_id)
    with open(img_path, "wb") as fh:
        fh.write(orig_photo_bytes)

    # 2. Tamper stored PDF bytes on disk -> must fail document verification
    orig_pdf_bytes = open(pdf_path, "rb").read()
    with open(pdf_path, "wb") as fh:
        fh.write(orig_pdf_bytes + b"\n%TAMPER")
    v_pdf_tampered = client.get(f"/api/v1/audit/verify/document/{insp_id}").json()
    assert v_pdf_tampered["status"] == "modified"
    assert v_pdf_tampered["pdf"]["intact"] is False
    with open(pdf_path, "wb") as fh:
        fh.write(orig_pdf_bytes)

    # 3. Tamper an audit_log row directly in SQL -> /audit/verify must report first broken entry, then restore
    db = SessionLocal()
    try:
        target_row = (
            db.query(AuditLog)
            .filter(AuditLog.record_id == img_id, AuditLog.action == "IMAGE_UPLOADED")
            .first()
        )
        assert target_row is not None
        orig_payload_hash = target_row.payload_hash
        target_row.payload_hash = "deadbeef" * 8
        db.commit()

        v_broken = client.get("/api/v1/audit/verify").json()
        assert v_broken["valid"] is False
        assert v_broken["first_broken_entry"]["id"] == target_row.id

        v_doc_broken = client.get(f"/api/v1/audit/verify/document/{insp_id}").json()
        assert v_doc_broken["status"] == "modified"
        assert v_doc_broken["chain_valid"] is False

        # Restore row so DB stays healthy for remaining suite tests
        target_row.payload_hash = orig_payload_hash
        db.commit()
        assert client.get("/api/v1/audit/verify").json()["valid"] is True
    finally:
        db.close()


def test_ed25519_signing_and_tamper_detection(monkeypatch):
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.services.audit_ledger_service import append_audit_entry, compute_entry_hash

    priv = Ed25519PrivateKey.generate()
    priv_raw = priv.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    monkeypatch.setattr(settings, "AUDIT_ED25519_PRIVATE_KEY", base64.b64encode(priv_raw).decode("ascii"))
    monkeypatch.setattr(settings, "AUDIT_ED25519_PUBLIC_KEY", base64.b64encode(pub_raw).decode("ascii"))

    db = SessionLocal()
    row_id = None
    try:
        row = append_audit_entry(
            db,
            user="ed25519@gov.in",
            action="ED25519_TEST",
            record_id="rec-ed-1",
            payload_hash="a" * 64,
        )
        row_id = row.id
        assert row.signature

        v_ok = client.get("/api/v1/audit/verify").json()
        assert v_ok["valid"] is True
        assert v_ok["ed25519_enabled"] is True
        assert v_ok["signatures_verified"] >= 1

        # Simulate a full DB write attacker rebuilding the SHA-256 chain without the private key
        row.payload_hash = "b" * 64
        row.entry_hash = compute_entry_hash(
            row.timestamp, row.user, row.action, row.record_id, row.payload_hash, row.prev_hash
        )
        db.commit()

        v_forged = client.get("/api/v1/audit/verify").json()
        assert v_forged["valid"] is False
        assert v_forged["first_broken_entry"]["id"] == row.id
        assert v_forged["first_broken_entry"]["reason"] == "ED25519_SIGNATURE_INVALID"
    finally:
        if row_id is not None:
            db.query(AuditLog).filter(AuditLog.id == row_id).delete()
            db.commit()
        db.close()


def test_strict_get_endpoints_require_auth_and_startup_warmup(monkeypatch):
    from app.api.auth import ensure_demo_accounts
    from app.services.warmup_service import warmup_ocr_and_scene_gate

    # Warm-up executes dummy inference on OCR & SceneGate and reports via /api/health
    warm = warmup_ocr_and_scene_gate()
    assert warm["warmed_up"] is True
    assert warm["rapid_ocr_warmed"] is True
    assert warm["scene_gate_eval_warmed"] is True

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["warmed_up"] is True

    # Under REQUIRE_AUTH=true and DEMO_MODE=false, GET inspections & seeded demo accounts work strictly
    db = SessionLocal()
    try:
        ensure_demo_accounts(db)
    finally:
        db.close()

    monkeypatch.setattr(settings, "REQUIRE_AUTH", True)
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    assert client.get("/api/v1/inspections").status_code == 401
    assert client.get("/api/v1/inspections/non-existent-id").status_code == 401

    rate_limiter.reset()
    tok_res = client.post("/api/v1/auth/login", json={"email": "viewer@gov.in", "password": settings.DEMO_PASSWORD})
    assert tok_res.status_code == 200
    v_hdr = {"Authorization": f"Bearer {tok_res.json()['access_token']}"}
    assert client.get("/api/v1/inspections", headers=v_hdr).status_code == 200
    assert client.post("/api/v1/inspections", json={"product_name": "X"}, headers=v_hdr).status_code == 403
