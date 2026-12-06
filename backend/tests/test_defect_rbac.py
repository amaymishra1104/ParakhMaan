import base64
import io

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.rate_limit import rate_limiter
from app.main import app


client = TestClient(app, raise_server_exceptions=False)
EXPECTED_403_PREFIX = "Role 'VIEWER' cannot perform this action. Required role: ADMIN, INSPECTOR, SUPERVISOR"


def _login_headers(email: str, password: str = "demo") -> dict:
    rate_limiter.reset()
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _tiny_jpeg_bytes() -> bytes:
    img = np.full((120, 160, 3), 235, dtype=np.uint8)
    cv2.rectangle(img, (20, 20), (140, 100), (40, 40, 40), 2)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def _tiny_b64() -> str:
    return "data:image/jpeg;base64," + base64.b64encode(_tiny_jpeg_bytes()).decode("ascii")


def test_defect_rbac_matrix_viewer_vs_inspector(monkeypatch):
    """Test matrix across defect write/run/review/delete/enroll/frame and read-only endpoints."""
    insp_hdr = _login_headers("inspector@gov.in")
    view_hdr = _login_headers("viewer@gov.in")
    monkeypatch.setattr(settings, "REQUIRE_AUTH", True)

    # Seed one real defect inspection & image as INSPECTOR so sub-routes have real IDs
    created = client.post(
        "/api/v1/defects/inspections",
        json={"product_name": "Defect RBAC Matrix Pack", "category": "PACKAGING"},
        headers=insp_hdr,
    )
    assert created.status_code == 200, created.text
    insp_id = created.json()["id"]

    jpg = _tiny_jpeg_bytes()
    b64 = _tiny_b64()
    analyzed = client.post(
        f"/api/v1/defects/inspections/{insp_id}/analyze",
        files={"file": ("panel.jpg", io.BytesIO(jpg), "image/jpeg")},
        data={"surface_type": "SURFACE"},
        headers=insp_hdr,
    )
    assert analyzed.status_code == 200, analyzed.text
    img_id = analyzed.json()["image"]["id"]
    det_id = "nonexistent-det-id"

    def _call(method: str, path: str, hdrs: dict, payload_kind: str = "none"):
        if payload_kind == "json_create":
            return client.post(path, json={"product_name": "Viewer Attempt", "category": "PACKAGING"}, headers=hdrs)
        if payload_kind == "file":
            return client.post(
                path,
                files={"file": ("sample.jpg", io.BytesIO(jpg), "image/jpeg")},
                data={"surface_type": "SURFACE"},
                headers=hdrs,
            )
        if payload_kind == "video":
            return client.post(
                path,
                files={"file": ("clip.mp4", io.BytesIO(b"not-a-video"), "video/mp4")},
                headers=hdrs,
            )
        if payload_kind == "capture":
            return client.post(path, json={"image_base64": b64, "surface_type": "SURFACE"}, headers=hdrs)
        if payload_kind == "finalize":
            return client.post(path, json={"final_remarks": "ok"}, headers=hdrs)
        if payload_kind == "feedback":
            return client.post(path, json={"action": "CONFIRM"}, headers=hdrs)
        if payload_kind == "enroll":
            return client.post(path, json={"product_id": "rbac_prod", "images_base64": [b64, b64]}, headers=hdrs)
        if payload_kind == "frame":
            return client.post(path, json={"image_base64": b64}, headers=hdrs)
        if payload_kind == "ref_cmp":
            return client.post(
                path,
                json={"inspected_image_base64": b64, "reference_image_base64": b64},
                headers=hdrs,
            )
        if payload_kind == "files_multi":
            return client.post(
                path,
                files=[("files", ("a.jpg", io.BytesIO(jpg), "image/jpeg"))],
                headers=hdrs,
            )
        if method == "DELETE":
            return client.delete(path, headers=hdrs)
        if method == "POST":
            return client.post(path, headers=hdrs)
        return client.get(path, headers=hdrs)

    # 1. Write / Run / Review / Enroll / Delete matrix: VIEWER=403 (exact LM message), INSPECTOR != 401/403
    write_matrix = [
        ("POST", "/api/v1/defects/inspections", "json_create"),
        ("POST", f"/api/v1/defects/inspections/{insp_id}/reference", "file"),
        ("POST", f"/api/v1/defects/inspections/{insp_id}/analyze", "file"),
        ("POST", f"/api/v1/defects/inspections/{insp_id}/capture", "capture"),
        ("POST", f"/api/v1/defects/inspections/{insp_id}/video", "video"),
        ("POST", f"/api/v1/defects/detections/{det_id}/feedback", "feedback"),
        ("POST", f"/api/v1/defects/inspections/{insp_id}/finalize", "finalize"),
        ("POST", "/api/v1/defects/enroll-product", "enroll"),
        ("POST", "/api/v1/defects/anomaly/enroll", "enroll"),
        ("POST", "/api/v1/defects/analyze-frame", "frame"),
        ("POST", "/api/v1/defects/reference/compare", "ref_cmp"),
        ("POST", "/api/v1/defects/dataset/export", "none"),
        ("POST", "/api/v1/defects/models/precision?precision=FP32", "none"),
        ("POST", "/api/v1/defects/anomaly/train-bank", "files_multi"),
        ("POST", "/api/v1/defects/plc/config", "none"),
        ("DELETE", f"/api/v1/defects/inspections/{insp_id}/images/{img_id}", "none"),
    ]

    try:
        for method, path, kind in write_matrix:
            v_resp = _call(method, path, view_hdr, kind)
            assert v_resp.status_code == 403, f"Expected 403 for VIEWER on {method} {path}, got {v_resp.status_code}: {v_resp.text}"
            assert EXPECTED_403_PREFIX in v_resp.json().get("detail", ""), v_resp.text

            i_resp = _call(method, path, insp_hdr, kind)
            assert i_resp.status_code not in (401, 403), f"INSPECTOR blocked on {method} {path}: {i_resp.status_code}"

        # 2. Read-only GET endpoints must stay open (200) to VIEWER and INSPECTOR
        read_matrix = [
            "/api/v1/defects/status",
            "/api/v1/defects/inspections",
            f"/api/v1/defects/inspections/{insp_id}",
            f"/api/v1/defects/inspections/{insp_id}/report",
            "/api/v1/defects/anomaly/models",
            "/api/v1/defects/analytics",
            "/api/v1/defects/log",
            "/api/v1/defects/types",
            "/api/v1/defects/benchmarks",
            "/api/v1/defects/models/status",
            "/api/v1/defects/analytics/pareto",
            "/api/v1/defects/models/jetson-profile",
            "/api/v1/defects/plc/status",
        ]
        for path in read_matrix:
            v_resp = client.get(path, headers=view_hdr)
            assert v_resp.status_code == 200, f"Expected 200 for VIEWER GET {path}, got {v_resp.status_code}: {v_resp.text}"
            i_resp = client.get(path, headers=insp_hdr)
            assert i_resp.status_code == 200, f"Expected 200 for INSPECTOR GET {path}, got {i_resp.status_code}"
    finally:
        import os
        rbac_npz = os.path.join(settings.STORAGE_DIR, "anomaly_models", "rbac_prod.npz")
        if os.path.exists(rbac_npz):
            os.remove(rbac_npz)
