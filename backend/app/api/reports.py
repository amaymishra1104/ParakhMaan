import os
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.all_models import Inspection
from app.services.audit_ledger_service import append_audit_entry, sha256_file
from app.services.pdf_report_service import pdf_report_service
from app.services.editable_report_service import editable_report_service

router = APIRouter(prefix="/inspections", tags=["Reports"])
reports_alias_router = APIRouter(prefix="/reports", tags=["Reports"])

def _build_insp_dict(insp: Inspection) -> dict:
    return {
        "id": insp.id,
        "inspection_number": insp.inspection_number,
        "product_name": insp.product_name,
        "brand_name": insp.brand_name,
        "category": insp.category,
        "location": insp.location,
        "status": insp.status,
        "overall_outcome": insp.overall_outcome,
        "pack_height_mm": insp.pack_height_mm,
        "pack_width_mm": insp.pack_width_mm,
        "pack_depth_mm": insp.pack_depth_mm,
        "package_shape": insp.package_shape,
        "created_at": insp.created_at,
        "final_remarks": insp.final_remarks,
        "images": [
            {
                "id": img.id,
                "surface_type": img.surface_type,
                "file_path": img.file_path,
                "original_filename": img.original_filename,
                "quality_score": img.quality_score,
            }
            for img in insp.images
        ],
        "compliance_results": [r.__dict__ for r in insp.compliance_results],
        "declarations": [d.__dict__ for d in insp.declarations],
        "reviewer_actions": [a.__dict__ for a in insp.reviewer_actions]
    }

@router.get("/{id}/report")
@reports_alias_router.get("/{id}/report")
@reports_alias_router.get("/{id}/pdf")
def get_pdf_report(id: str, db: Session = Depends(get_db)):
    insp = db.query(Inspection).filter(Inspection.id == id).first()
    if not insp:
        raise HTTPException(status_code=404, detail="Inspection not found")

    insp_dict = _build_insp_dict(insp)
    path = pdf_report_service.generate_inspection_report(insp_dict)
    insp.report_path = path
    pdf_sha = sha256_file(path) or ""
    prev_sha = insp.report_sha256
    insp.report_sha256 = pdf_sha
    db.commit()
    if pdf_sha and pdf_sha != prev_sha:
        append_audit_entry(
            db,
            user="report_service",
            action="PDF_REPORT_GENERATED",
            record_id=insp.id,
            payload_hash=pdf_sha,
        )

    return FileResponse(
        path,
        media_type="application/pdf",
        filename=os.path.basename(path)
    )

@router.get("/{id}/docx")
@reports_alias_router.get("/{id}/docx")
def get_docx_report(id: str, db: Session = Depends(get_db)):
    insp = db.query(Inspection).filter(Inspection.id == id).first()
    if not insp:
        raise HTTPException(status_code=404, detail="Inspection not found")

    insp_dict = _build_insp_dict(insp)
    docx_path = editable_report_service.generate_docx_report(insp_dict)
    return FileResponse(
        docx_path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=os.path.basename(docx_path)
    )

@router.get("/{id}/xlsx")
@reports_alias_router.get("/{id}/xlsx")
def get_xlsx_report(id: str, db: Session = Depends(get_db)):
    insp = db.query(Inspection).filter(Inspection.id == id).first()
    if not insp:
        raise HTTPException(status_code=404, detail="Inspection not found")

    insp_dict = _build_insp_dict(insp)
    xlsx_path = editable_report_service.generate_xlsx_report(insp_dict)
    return FileResponse(
        xlsx_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=os.path.basename(xlsx_path)
    )

@router.get("/{id}/csv")
@reports_alias_router.get("/{id}/csv")
def get_csv_report(id: str, db: Session = Depends(get_db)):
    insp = db.query(Inspection).filter(Inspection.id == id).first()
    if not insp:
        raise HTTPException(status_code=404, detail="Inspection not found")

    insp_dict = _build_insp_dict(insp)
    csv_path = editable_report_service.generate_csv_report(insp_dict)
    return FileResponse(
        csv_path,
        media_type="text/csv",
        filename=os.path.basename(csv_path)
    )
