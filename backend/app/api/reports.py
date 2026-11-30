import os
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.all_models import Inspection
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
        "status": insp.status,
        "overall_outcome": insp.overall_outcome,
        "created_at": insp.created_at,
        "final_remarks": insp.final_remarks,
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

    if insp.report_path and os.path.exists(insp.report_path):
        return FileResponse(
            insp.report_path,
            media_type="application/pdf",
            filename=os.path.basename(insp.report_path)
        )

    insp_dict = _build_insp_dict(insp)
    path = pdf_report_service.generate_inspection_report(insp_dict)
    insp.report_path = path
    db.commit()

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
