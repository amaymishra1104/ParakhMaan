"""Append-only SHA-256 hash-chain audit ledger, optional Ed25519 signing, and artifact integrity verification."""

import base64
import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.all_models import AuditLog, Image as ImageModel, Inspection

GENESIS_HASH = "0" * 64
_LEDGER_LOCK = threading.Lock()


def _load_ed25519_private_key():
    raw_val = (settings.AUDIT_ED25519_PRIVATE_KEY or os.getenv("AUDIT_ED25519_PRIVATE_KEY", "")).strip()
    if not raw_val:
        return None
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if "BEGIN " in raw_val:
        return serialization.load_pem_private_key(raw_val.replace("\\n", "\n").encode("utf-8"), password=None)
    if len(raw_val) == 64 and all(c in "0123456789abcdefABCDEF" for c in raw_val):
        return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(raw_val))
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(raw_val))


def _load_ed25519_public_key():
    raw_val = (settings.AUDIT_ED25519_PUBLIC_KEY or os.getenv("AUDIT_ED25519_PUBLIC_KEY", "")).strip()
    if raw_val:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        if "BEGIN " in raw_val:
            return serialization.load_pem_public_key(raw_val.replace("\\n", "\n").encode("utf-8"))
        if len(raw_val) == 64 and all(c in "0123456789abcdefABCDEF" for c in raw_val):
            return Ed25519PublicKey.from_public_bytes(bytes.fromhex(raw_val))
        return Ed25519PublicKey.from_public_bytes(base64.b64decode(raw_val))
    priv = _load_ed25519_private_key()
    return priv.public_key() if priv is not None else None


def sign_entry_hash(entry_hash: str) -> Optional[str]:
    priv = _load_ed25519_private_key()
    if priv is None:
        return None
    sig = priv.sign(entry_hash.encode("utf-8"))
    return base64.b64encode(sig).decode("ascii")


def verify_entry_signature(entry_hash: str, signature_b64: Optional[str], pub_key=None) -> Optional[bool]:
    """Return True/False when verification ran, or None when no public key is available."""
    pub = pub_key or _load_ed25519_public_key()
    if pub is None or not signature_b64:
        return None
    from cryptography.exceptions import InvalidSignature

    try:
        pub.verify(base64.b64decode(signature_b64), entry_hash.encode("utf-8"))
        return True
    except (InvalidSignature, ValueError, Exception):
        return False


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> Optional[str]:
    if not path or not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compute_entry_hash(
    timestamp: str,
    user: str,
    action: str,
    record_id: str,
    payload_hash: str,
    prev_hash: str,
) -> str:
    canonical = f"{timestamp}|{user}|{action}|{record_id}|{payload_hash}|{prev_hash}".encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def append_audit_entry(
    db: Session,
    user: str,
    action: str,
    record_id: str,
    payload_hash: str,
) -> AuditLog:
    """Append a single immutable hash-linked record to audit_log."""
    with _LEDGER_LOCK:
        prev_row = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
        prev_hash = prev_row.entry_hash if prev_row else GENESIS_HASH
        ts = datetime.now(timezone.utc).isoformat()
        user_str = str(user or "system")
        action_str = str(action)
        record_str = str(record_id)
        p_hash = str(payload_hash)
        entry_hash = compute_entry_hash(ts, user_str, action_str, record_str, p_hash, prev_hash)
        sig = sign_entry_hash(entry_hash)

        row = AuditLog(
            timestamp=ts,
            user=user_str,
            action=action_str,
            record_id=record_str,
            payload_hash=p_hash,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            signature=sig,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row


def verify_audit_chain(db: Session) -> Dict[str, Any]:
    """Recompute every entry_hash, prev_hash, and optional Ed25519 signature across audit_log."""
    rows: List[AuditLog] = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
    expected_prev = GENESIS_HASH
    pub_key = _load_ed25519_public_key()
    signatures_verified = 0

    for row in rows:
        expected_entry = compute_entry_hash(
            row.timestamp,
            row.user,
            row.action,
            row.record_id,
            row.payload_hash,
            row.prev_hash,
        )
        if row.prev_hash != expected_prev:
            return {
                "valid": False,
                "total_entries": len(rows),
                "ed25519_enabled": pub_key is not None,
                "signatures_verified": signatures_verified,
                "first_broken_entry": {
                    "id": row.id,
                    "action": row.action,
                    "record_id": row.record_id,
                    "reason": "PREV_HASH_MISMATCH",
                    "expected_prev_hash": expected_prev,
                    "actual_prev_hash": row.prev_hash,
                },
                "latest_entry_hash": rows[-1].entry_hash if rows else None,
            }
        if row.entry_hash != expected_entry:
            return {
                "valid": False,
                "total_entries": len(rows),
                "ed25519_enabled": pub_key is not None,
                "signatures_verified": signatures_verified,
                "first_broken_entry": {
                    "id": row.id,
                    "action": row.action,
                    "record_id": row.record_id,
                    "reason": "ENTRY_HASH_MISMATCH",
                    "expected_entry_hash": expected_entry,
                    "actual_entry_hash": row.entry_hash,
                },
                "latest_entry_hash": rows[-1].entry_hash if rows else None,
            }
        if pub_key is not None and row.signature:
            sig_ok = verify_entry_signature(row.entry_hash, row.signature, pub_key=pub_key)
            if sig_ok is False:
                return {
                    "valid": False,
                    "total_entries": len(rows),
                    "ed25519_enabled": True,
                    "signatures_verified": signatures_verified,
                    "first_broken_entry": {
                        "id": row.id,
                        "action": row.action,
                        "record_id": row.record_id,
                        "reason": "ED25519_SIGNATURE_INVALID",
                    },
                    "latest_entry_hash": rows[-1].entry_hash if rows else None,
                }
            if sig_ok is True:
                signatures_verified += 1
        expected_prev = row.entry_hash

    return {
        "valid": True,
        "total_entries": len(rows),
        "ed25519_enabled": pub_key is not None,
        "signatures_verified": signatures_verified,
        "first_broken_entry": None,
        "latest_entry_hash": rows[-1].entry_hash if rows else None,
    }


def verify_inspection_integrity(
    db: Session,
    inspection_id: str,
    submitted_pdf_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """Verify hash-chain + stored photos + stored PDF report for an inspection."""
    chain = verify_audit_chain(db)
    insp = db.query(Inspection).filter(Inspection.id == inspection_id).first()
    if not insp:
        return {
            "inspection_id": inspection_id,
            "status": "not_found",
            "chain_valid": chain["valid"],
            "first_broken_entry": chain["first_broken_entry"],
            "reasons": ["Inspection not found"],
            "photos": [],
            "pdf": None,
        }

    reasons: List[str] = []
    if not chain["valid"]:
        reasons.append(f"Audit log chain broken at entry id={chain['first_broken_entry']['id']}")

    photo_checks: List[Dict[str, Any]] = []
    for img in insp.images:
        disk_hash = sha256_file(img.file_path)
        ledger_row = (
            db.query(AuditLog)
            .filter(AuditLog.action.in_(["IMAGE_UPLOADED", "CAMERA_CAPTURED"]), AuditLog.record_id == img.id)
            .order_by(AuditLog.id.desc())
            .first()
        )
        expected_hash = img.sha256_hash or (ledger_row.payload_hash if ledger_row else None)
        intact = bool(disk_hash and expected_hash and disk_hash == expected_hash)
        if ledger_row and img.sha256_hash and ledger_row.payload_hash != img.sha256_hash:
            intact = False
        if not intact:
            reasons.append(f"Photo tampered or missing: {img.original_filename} ({img.id})")
        photo_checks.append({
            "image_id": img.id,
            "filename": img.original_filename,
            "surface_type": img.surface_type,
            "expected_sha256": expected_hash,
            "disk_sha256": disk_hash,
            "intact": intact,
        })

    pdf_ledger = (
        db.query(AuditLog)
        .filter(AuditLog.action == "PDF_REPORT_GENERATED", AuditLog.record_id == insp.id)
        .order_by(AuditLog.id.desc())
        .first()
    )
    expected_pdf_hash = (pdf_ledger.payload_hash if pdf_ledger else None) or insp.report_sha256
    disk_pdf_hash = sha256_file(insp.report_path) if insp.report_path else None
    pdf_intact = True
    if expected_pdf_hash:
        if not disk_pdf_hash or disk_pdf_hash != expected_pdf_hash:
            pdf_intact = False
            reasons.append("PDF report on disk does not match recorded SHA-256")
        if pdf_ledger and insp.report_sha256 and pdf_ledger.payload_hash != insp.report_sha256:
            pdf_intact = False
            reasons.append("Inspection report_sha256 differs from audit_log entry")
        if submitted_pdf_sha256 and submitted_pdf_sha256.strip().lower() != expected_pdf_hash.lower():
            pdf_intact = False
            reasons.append("Submitted PDF SHA-256 does not match recorded SHA-256")
    elif submitted_pdf_sha256:
        pdf_intact = False
        reasons.append("No recorded PDF SHA-256 found in audit_log for this inspection")

    overall_unchanged = chain["valid"] and all(p["intact"] for p in photo_checks) and pdf_intact and bool(expected_pdf_hash or photo_checks)

    return {
        "inspection_id": insp.id,
        "inspection_number": insp.inspection_number,
        "product_name": insp.product_name,
        "status": "unchanged" if overall_unchanged else "modified",
        "chain_valid": chain["valid"],
        "total_audit_entries": chain["total_entries"],
        "first_broken_entry": chain["first_broken_entry"],
        "reasons": reasons,
        "photos": photo_checks,
        "pdf": {
            "report_path": insp.report_path,
            "expected_sha256": expected_pdf_hash,
            "disk_sha256": disk_pdf_hash,
            "submitted_sha256": submitted_pdf_sha256,
            "intact": pdf_intact,
        },
    }
