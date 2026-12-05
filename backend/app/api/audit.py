from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.all_models import AuditLog
from app.services.audit_ledger_service import verify_audit_chain, verify_inspection_integrity

router = APIRouter(prefix="/audit", tags=["Audit Ledger Verification"])


@router.get("/verify")
def verify_ledger(db: Session = Depends(get_db)):
    """Recompute the append-only SHA-256 chain and report the first broken entry."""
    return verify_audit_chain(db)


@router.get("/verify/document/{inspection_id}")
def verify_document(
    inspection_id: str,
    pdf_sha256: Optional[str] = Query(None, description="Optional client-computed SHA-256 of a local PDF"),
    db: Session = Depends(get_db),
):
    """Verify hash-chain, uploaded photos, and final PDF integrity ('unchanged' vs 'modified')."""
    return verify_inspection_integrity(db, inspection_id, submitted_pdf_sha256=pdf_sha256)


@router.get("/entries")
def list_audit_entries(
    record_id: Optional[str] = None,
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(AuditLog)
    if record_id:
        query = query.filter(AuditLog.record_id == record_id)
    rows = query.order_by(AuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "timestamp": r.timestamp,
            "user": r.user,
            "action": r.action,
            "record_id": r.record_id,
            "payload_hash": r.payload_hash,
            "prev_hash": r.prev_hash,
            "entry_hash": r.entry_hash,
            "signature": r.signature,
        }
        for r in rows
    ]
