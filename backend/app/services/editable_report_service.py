import os
import csv
import io
from datetime import datetime
from typing import Dict, Any, List, Optional
from app.core.config import settings

class EditableReportService:
    """
    Service for generating editable inspection reports in DOCX, XLSX, and CSV formats.
    Complies with SIH26034 requirement for editable statutory inspection reports.
    """

    def generate_docx_report(self, inspection_data: Dict[str, Any]) -> str:
        """Generates editable Microsoft Word (.docx) inspection report using python-docx."""
        import docx
        from docx.shared import Inches, Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT

        insp_id = inspection_data.get("id", "unknown")
        insp_num = inspection_data.get("inspection_number", f"INSP-{insp_id[:8]}")
        filename = f"Inspection_Report_{insp_num}.docx"
        output_path = os.path.join(settings.REPORTS_DIR, filename)
        os.makedirs(settings.REPORTS_DIR, exist_ok=True)

        doc = docx.Document()

        # Page margins
        for section in doc.sections:
            section.top_margin = Inches(0.75)
            section.bottom_margin = Inches(0.75)
            section.left_margin = Inches(0.75)
            section.right_margin = Inches(0.75)

        # Statutory Header
        title = doc.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title.add_run("GOVERNMENT OF INDIA\nMINISTRY OF CONSUMER AFFAIRS, FOOD & PUBLIC DISTRIBUTION\nDEPARTMENT OF CONSUMER AFFAIRS\nLEGAL METROLOGY DIVISION")
        run.bold = True
        run.font.size = Pt(11)
        run.font.color.rgb = RGBColor(15, 23, 42)

        sub_title = doc.add_paragraph()
        sub_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        sub_run = sub_title.add_run("STATUTORY COMPLIANCE INSPECTION REPORT\n[The Legal Metrology (Packaged Commodities) Rules, 2011]")
        sub_run.bold = True
        sub_run.font.size = Pt(13)
        sub_run.font.color.rgb = RGBColor(30, 41, 59)

        doc.add_paragraph().paragraph_format.space_after = Pt(6)

        # Overview Metadata Table
        doc.add_heading("1. Inspection Summary", level=2)
        summary_table = doc.add_table(rows=5, cols=2)
        summary_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        summary_data = [
            ("Inspection Number", str(insp_num)),
            ("Product / Commodity Name", str(inspection_data.get("product_name", "N/A"))),
            ("Brand Name", str(inspection_data.get("brand_name", "N/A"))),
            ("Commodity Category", str(inspection_data.get("category", "PACKAGED_COMMODITY"))),
            ("Statutory Verdict (Decision Support)", f"{inspection_data.get('overall_outcome', 'UNKNOWN')} (Decision support — verify against pack)"),
        ]
        for row_idx, (label, val) in enumerate(summary_data):
            cell_0 = summary_table.cell(row_idx, 0)
            cell_1 = summary_table.cell(row_idx, 1)
            cell_0.text = label
            cell_1.text = val
            cell_0.paragraphs[0].runs[0].bold = True
            cell_0.width = Inches(2.5)
            cell_1.width = Inches(4.5)

        doc.add_paragraph().paragraph_format.space_after = Pt(10)

        # Compliance Verdicts Table
        doc.add_heading("2. Statutory Rule Evaluation Results", level=2)
        results = inspection_data.get("compliance_results", [])
        if results:
            comp_table = doc.add_table(rows=len(results) + 1, cols=4)
            comp_table.alignment = WD_TABLE_ALIGNMENT.CENTER
            headers = ["Rule ID", "Statutory Declaration", "Status", "Legal Reference"]
            for col_idx, h_text in enumerate(headers):
                cell = comp_table.cell(0, col_idx)
                cell.text = h_text
                cell.paragraphs[0].runs[0].bold = True
                cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
                # Shading header cell blue
                from docx.oxml import OxmlElement
                from docx.oxml.ns import qn
                tcPr = cell._tc.get_or_add_tcPr()
                shd = OxmlElement('w:shd')
                shd.set(qn('w:val'), 'clear')
                shd.set(qn('w:color'), 'auto')
                shd.set(qn('w:fill'), '1E3A8A')
                tcPr.append(shd)

            for r_idx, r in enumerate(results, start=1):
                rule_id = str(r.get("rule_id", "N/A"))
                field = str(r.get("field", "N/A")).replace("_", " ").title()
                status = str(r.get("outcome") or r.get("status") or "N/A")
                ref = str(r.get("legal_reference", "PCR, 2011"))

                comp_table.cell(r_idx, 0).text = rule_id
                comp_table.cell(r_idx, 1).text = field
                comp_table.cell(r_idx, 2).text = status
                comp_table.cell(r_idx, 3).text = ref
                # Color status
                p = comp_table.cell(r_idx, 2).paragraphs[0]
                if p.runs:
                    if status in ("PASS", "COMPLIANT"):
                        p.runs[0].font.color.rgb = RGBColor(22, 101, 52)
                        p.runs[0].bold = True
                    elif status in ("POSSIBLE_NON_COMPLIANCE", "NON_COMPLIANT"):
                        p.runs[0].font.color.rgb = RGBColor(185, 28, 28)
                        p.runs[0].bold = True
        else:
            doc.add_paragraph("No compliance results available.")

        doc.add_paragraph().paragraph_format.space_after = Pt(10)

        # Declarations Table
        doc.add_heading("3. Extracted Statutory Declarations (AI-extracted: verify against the pack)", level=2)
        decls = inspection_data.get("declarations", [])
        if decls:
            decl_table = doc.add_table(rows=len(decls) + 1, cols=3)
            decl_table.alignment = WD_TABLE_ALIGNMENT.CENTER
            decl_headers = ["Declaration Field", "AI-Extracted Value (Verify Against Pack)", "Confidence"]
            for col_idx, h_text in enumerate(decl_headers):
                cell = decl_table.cell(0, col_idx)
                cell.text = h_text
                cell.paragraphs[0].runs[0].bold = True
                cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
                tcPr = cell._tc.get_or_add_tcPr()
                from docx.oxml import OxmlElement
                from docx.oxml.ns import qn
                shd = OxmlElement('w:shd')
                shd.set(qn('w:val'), 'clear')
                shd.set(qn('w:color'), 'auto')
                shd.set(qn('w:fill'), '334155')
                tcPr.append(shd)

            for d_idx, d in enumerate(decls, start=1):
                decl_table.cell(d_idx, 0).text = str(d.get("field_name", "N/A")).replace("_", " ").title()
                decl_table.cell(d_idx, 1).text = str(d.get("normalized_value", "N/A"))
                decl_table.cell(d_idx, 2).text = f"{float(d.get('confidence', 1.0))*100:.1f}%"
        else:
            doc.add_paragraph("No declarations extracted.")

        # Photographic Evidence Section
        images = [
            im for im in inspection_data.get("images", [])
            if im.get("file_path") and os.path.exists(im["file_path"])
        ]
        if images:
            doc.add_heading("4. Photographic Package Evidence", level=2)
            for im in images[:6]:
                surf = str(im.get("surface_type", "UNKNOWN"))
                fname = str(im.get("original_filename", os.path.basename(im["file_path"])))
                qscore = float(im.get("quality_score", 0.0)) * 100.0
                doc.add_paragraph(f"Surface: {surf} | File: {fname} | Quality: {qscore:.0f}%")
                try:
                    doc.add_picture(im["file_path"], width=Inches(2.8))
                except Exception:
                    pass

        # Footer Certification
        doc.add_paragraph().paragraph_format.space_after = Pt(16)
        cert = doc.add_paragraph("Decision support report generated by ParakhMaan AI Legal Metrology & Compliance Platform: AI-extracted values must be verified against the physical package under Rule 6 & Rule 7 of Legal Metrology (Packaged Commodities) Rules, 2011.")
        cert.runs[0].italic = True
        cert.runs[0].font.size = Pt(9)

        doc.save(output_path)
        return output_path

    def generate_xlsx_report(self, inspection_data: Dict[str, Any]) -> str:
        """Generates editable Microsoft Excel (.xlsx) workbook using openpyxl."""
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

        insp_id = inspection_data.get("id", "unknown")
        insp_num = inspection_data.get("inspection_number", f"INSP-{insp_id[:8]}")
        filename = f"Inspection_Report_{insp_num}.xlsx"
        output_path = os.path.join(settings.REPORTS_DIR, filename)
        os.makedirs(settings.REPORTS_DIR, exist_ok=True)

        wb = openpyxl.Workbook()
        
        # 1. Summary Sheet
        ws_sum = wb.active
        ws_sum.title = "Summary"
        ws_sum.column_dimensions['A'].width = 28
        ws_sum.column_dimensions['B'].width = 45

        title_font = Font(name="Calibri", size=14, bold=True, color="1E3A8A")
        header_font = Font(name="Calibri", size=11, bold=True)
        ws_sum.append(["Legal Metrology Compliance Report"])
        ws_sum["A1"].font = title_font

        ws_sum.append(["Rule Authority", "Legal Metrology (Packaged Commodities) Rules, 2011"])
        ws_sum.append(["Inspection Number", str(insp_num)])
        ws_sum.append(["Product Name", str(inspection_data.get("product_name", "N/A"))])
        ws_sum.append(["Brand Name", str(inspection_data.get("brand_name", "N/A"))])
        ws_sum.append(["Category", str(inspection_data.get("category", "PACKAGED_COMMODITY"))])
        ws_sum.append(["Statutory Outcome", str(inspection_data.get("overall_outcome", "UNKNOWN"))])
        ws_sum.append(["Generated At", datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")])

        # 2. Compliance Results Sheet
        ws_comp = wb.create_sheet(title="Compliance Results")
        headers = ["Rule ID", "Statutory Field", "Compliance Status", "Detected Value", "Severity", "Legal Reference"]
        ws_comp.append(headers)

        header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
        header_font_white = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        for col_num in range(1, len(headers) + 1):
            cell = ws_comp.cell(row=1, column=col_num)
            cell.fill = header_fill
            cell.font = header_font_white
            cell.alignment = Alignment(horizontal="center", vertical="center")

        green_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
        red_fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")

        results = inspection_data.get("compliance_results", [])
        for r in results:
            status = str(r.get("outcome") or r.get("status") or "N/A")
            row = [
                str(r.get("rule_id", "N/A")),
                str(r.get("field", "N/A")).replace("_", " ").title(),
                status,
                str(r.get("detected_value", "N/A")),
                str(r.get("severity", "N/A")),
                str(r.get("legal_reference", "PCR, 2011"))
            ]
            ws_comp.append(row)
            curr_row = ws_comp.max_row
            status_cell = ws_comp.cell(row=curr_row, column=3)
            if status in ("PASS", "COMPLIANT"):
                status_cell.fill = green_fill
                status_cell.font = Font(name="Calibri", bold=True, color="166534")
            elif status in ("POSSIBLE_NON_COMPLIANCE", "NON_COMPLIANT"):
                status_cell.fill = red_fill
                status_cell.font = Font(name="Calibri", bold=True, color="991B1B")

        for col in ['A', 'B', 'C', 'D', 'E', 'F']:
            ws_comp.column_dimensions[col].width = 22

        # 3. Declarations Sheet
        ws_decl = wb.create_sheet(title="Declarations")
        decl_headers = ["Field Name", "Detected Value", "Normalized Value", "Confidence", "Extraction Method"]
        ws_decl.append(decl_headers)
        for col_num in range(1, len(decl_headers) + 1):
            cell = ws_decl.cell(row=1, column=col_num)
            cell.fill = PatternFill(start_color="334155", end_color="334155", fill_type="solid")
            cell.font = header_font_white

        for d in inspection_data.get("declarations", []):
            ws_decl.append([
                str(d.get("field_name", "N/A")),
                str(d.get("detected_value", "N/A")),
                str(d.get("normalized_value", "N/A")),
                f"{float(d.get('confidence', 1.0))*100:.1f}%",
                str(d.get("extraction_method", "REGEX"))
            ])
        for col in ['A', 'B', 'C', 'D', 'E']:
            ws_decl.column_dimensions[col].width = 24

        # 4. Photo Evidence Sheet
        ws_img = wb.create_sheet(title="Photo Evidence")
        img_headers = ["Image ID", "Surface Type", "Original Filename", "Quality Score", "File Path"]
        ws_img.append(img_headers)
        for im in inspection_data.get("images", []):
            ws_img.append([
                str(im.get("id", "N/A")),
                str(im.get("surface_type", "UNKNOWN")),
                str(im.get("original_filename", "N/A")),
                f"{float(im.get('quality_score', 0.0))*100:.0f}%",
                str(im.get("file_path", "N/A"))
            ])
        for col in ['A', 'B', 'C', 'D', 'E']:
            ws_img.column_dimensions[col].width = 24

        wb.save(output_path)
        return output_path

    def generate_csv_report(self, inspection_data: Dict[str, Any]) -> str:
        """Generates standard CSV report file."""
        insp_id = inspection_data.get("id", "unknown")
        insp_num = inspection_data.get("inspection_number", f"INSP-{insp_id[:8]}")
        filename = f"Inspection_Report_{insp_num}.csv"
        output_path = os.path.join(settings.REPORTS_DIR, filename)
        os.makedirs(settings.REPORTS_DIR, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["=== LEGAL METROLOGY COMPLIANCE INSPECTION REPORT ==="])
            writer.writerow(["Inspection Number", insp_num])
            writer.writerow(["Product Name", inspection_data.get("product_name", "N/A")])
            writer.writerow(["Brand Name", inspection_data.get("brand_name", "N/A")])
            writer.writerow(["Category", inspection_data.get("category", "PACKAGED_COMMODITY")])
            writer.writerow(["Overall Outcome", inspection_data.get("overall_outcome", "UNKNOWN")])
            writer.writerow([])
            writer.writerow(["Rule ID", "Statutory Field", "Status", "Detected Value", "Severity", "Legal Reference"])
            for r in inspection_data.get("compliance_results", []):
                writer.writerow([
                    r.get("rule_id", "N/A"),
                    r.get("field", "N/A"),
                    r.get("outcome") or r.get("status") or "N/A",
                    r.get("detected_value", "N/A"),
                    r.get("severity", "N/A"),
                    r.get("legal_reference", "PCR, 2011")
                ])
            writer.writerow([])
            writer.writerow(["Field Name", "Normalized Value", "Confidence", "Extraction Method"])
            for d in inspection_data.get("declarations", []):
                writer.writerow([
                    d.get("field_name", "N/A"),
                    d.get("normalized_value", "N/A"),
                    f"{float(d.get('confidence', 1.0))*100:.1f}%",
                    d.get("extraction_method", "REGEX")
                ])
            writer.writerow([])
            writer.writerow(["Photo Evidence Surface", "Original Filename", "Quality Score", "File Path"])
            for im in inspection_data.get("images", []):
                writer.writerow([
                    im.get("surface_type", "UNKNOWN"),
                    im.get("original_filename", "N/A"),
                    f"{float(im.get('quality_score', 0.0))*100:.0f}%",
                    im.get("file_path", "N/A")
                ])

        return output_path

editable_report_service = EditableReportService()
