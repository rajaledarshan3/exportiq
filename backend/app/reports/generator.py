from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.compliance.engine import COMPLIANCE_DISCLAIMER, evaluate_project_compliance
from app.core.config import REPORTS_DIR, get_settings
from app.incentives.engine import evaluate_incentives_for_project
from app.models.models import (
    Document,
    ExportProject,
    ExtractedField,
    GeneratedReport,
    RegulatoryAlert,
    RiskFinding,
)
from app.risk_engine.engine import run_risk_rule_engine

logger = logging.getLogger(__name__)


def _p(text: Any, style) -> Paragraph:
    return Paragraph(escape(str(text if text is not None else "—")), style)


def _styled_table(data: List[List[Any]], col_widths: List[float], header_bg: str = "#0B1F3A") -> Table:
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_bg)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def _build_ai_recommendations(
    project: ExportProject,
    risks: List[RiskFinding],
    compliance_data: Dict[str, Any],
    incentives: List[Dict[str, Any]],
) -> tuple[str, bool]:
    settings = get_settings()
    summary_context = (
        f"Project: {project.title} | Product: {project.product_name} | "
        f"{project.origin_country} -> {project.destination_country} | HS: {project.hs_code or 'Unverified'}\n"
        f"High/Medium Risk Count: {len(risks)}\n"
        + "\n".join(f"- [{r.severity}] {r.risk_title}: {r.recommended_action}" for r in risks[:8])
        + "\nIncentives evaluated: "
        + ", ".join(f"{i['scheme_name']} ({i['overall_status']})" for i in incentives)
    )

    if settings.gemini_configured:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            resp = client.models.generate_content(
                model=settings.GEMINI_CHAT_MODEL,
                contents=(
                    "Based ONLY on the following actual ExportIQ analysis findings, write 4-6 concise, "
                    "actionable pre-shipment recommendations. Do NOT invent rates, legal approvals, or external facts.\n\n"
                    + summary_context
                ),
                config=types.GenerateContentConfig(temperature=0.15),
            )
            if resp.text and resp.text.strip():
                return resp.text.strip(), True
        except Exception as exc:
            logger.warning("Gemini report recommendations fallback used: %s", exc)

    # Deterministic grounded recommendations directly from findings
    lines = []
    for r in risks[:5]:
        lines.append(f"• [{r.severity} Priority] {r.risk_title}: {r.recommended_action}")
    if not lines:
        lines.append("• No cross-document discrepancies detected among uploaded documents; confirm all checklists prior to ICEGATE filing.")
    lines.append("• Verify exact 8-digit ITC-HS code and Dubai/UAE destination registration requirements with your Customs House Agent (CHA) and importer.")
    lines.append("• Confirm RoDTEP / Duty Drawback declaration codes at Shipping Bill filing; never assume scheme rates without official DGFT/CBIC lookup.")
    return "\n".join(lines), False


def generate_export_intelligence_report(db: Session, project: ExportProject) -> GeneratedReport:
    """
    Generate a consolidated, professional downloadable PDF Export Intelligence Report
    backed strictly by actual PostgreSQL analysis results.
    """
    # Ensure latest deterministic evaluations are current
    risks = run_risk_rule_engine(db, project)
    compliance_data = evaluate_project_compliance(db, project)
    incentives = evaluate_incentives_for_project(db, project)
    docs = db.query(Document).filter(Document.project_id == project.id).order_by(Document.id.asc()).all()
    alerts = db.query(RegulatoryAlert).order_by(RegulatoryAlert.alert_date.desc()).limit(6).all()

    ai_recs, gemini_used = _build_ai_recommendations(project, risks, compliance_data, incentives)

    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"ExportIQ_Intelligence_Report_Proj{project.id}_{timestamp_str}.pdf"
    filepath = REPORTS_DIR / filename
    filepath.parent.mkdir(parents=True, exist_ok=True)

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], textColor=colors.HexColor("#0B1F3A"), fontSize=16, spaceAfter=6)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], textColor=colors.HexColor("#0B1F3A"), fontSize=11.5, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9, leading=13, textColor=colors.HexColor("#1E293B"))
    cell = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=8, leading=11, textColor=colors.HexColor("#0F172A"))
    cell_bold = ParagraphStyle("CellBold", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)

    doc = SimpleDocTemplate(
        str(filepath),
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )

    elements: List[Any] = []
    sample_badge = " [SAMPLE DEMONSTRATION WORKSPACE]" if project.is_sample_demo else ""
    elements.append(Paragraph(f"ExportIQ — Export Intelligence Report{escape(sample_badge)}", h1))
    elements.append(
        Paragraph(
            f"Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} | Project ID: #{project.id}",
            body,
        )
    )
    elements.append(Spacer(1, 8))

    # 1. Project & HS Summary
    elements.append(Paragraph("1. Export Project &amp; Classification Summary", h2))
    proj_rows = [
        [_p("Field", cell_bold), _p("Value", cell_bold)],
        [_p("Workspace Title", cell), _p(project.title, cell)],
        [_p("Product", cell), _p(f"{project.product_name} ({project.product_category or 'General'})", cell)],
        [_p("Trade Corridor", cell), _p(f"{project.origin_country} -> {project.destination_country}", cell)],
        [_p("HS Code & Status", cell), _p(f"{project.hs_code or 'Not Provided'} — {project.hs_verification_status}", cell)],
        [_p("Declared Shipment Profile", cell), _p(f"{project.quantity or '—'} {project.unit or ''} | Value: {project.declared_value or '—'} {project.currency or ''}", cell)],
    ]
    elements.append(_styled_table(proj_rows, [52 * mm, 128 * mm]))

    # 2. Export Document Checklist
    elements.append(Paragraph("2. Export Document Checklist", h2))
    chk_rows = [[_p("Document", cell_bold), _p("Category", cell_bold), _p("Status", cell_bold), _p("Notes", cell_bold)]]
    for item in compliance_data["document_checklist"]:
        chk_rows.append([
            _p(item["document"], cell),
            _p(item["category"], cell),
            _p(item["status"], cell),
            _p(item["notes"], cell),
        ])
    elements.append(_styled_table(chk_rows, [45 * mm, 35 * mm, 32 * mm, 68 * mm]))

    # 3. Extracted Document Information & Missing Fields
    elements.append(Paragraph("3. Extracted Document Data &amp; Missing Fields", h2))
    if docs:
        doc_rows = [[
            _p("Document", cell_bold),
            _p("Method", cell_bold),
            _p("Qty / Unit", cell_bold),
            _p("Value / Curr", cell_bold),
            _p("Missing Fields", cell_bold),
        ]]
        for d in docs:
            ef: ExtractedField | None = d.extracted_field
            qty_str = f"{ef.quantity} {ef.unit or ''}".strip() if ef and ef.quantity is not None else "—"
            val_str = f"{ef.declared_value} {ef.currency or ''}".strip() if ef and ef.declared_value is not None else "—"
            miss_str = ", ".join(ef.missing_fields) if ef and ef.missing_fields else "None"
            doc_rows.append([
                _p(f"{d.doc_type}\n({d.original_filename})", cell),
                _p("PaddleOCR" if d.ocr_used else d.extraction_method.upper(), cell),
                _p(qty_str, cell),
                _p(val_str, cell),
                _p(miss_str, cell),
            ])
        elements.append(_styled_table(doc_rows, [48 * mm, 24 * mm, 28 * mm, 30 * mm, 50 * mm]))
    else:
        elements.append(Paragraph("No PDF documents have been uploaded for this workspace.", body))

    # 4. Risk & Error Detection Findings
    elements.append(Paragraph("4. Risk &amp; Discrepancy Findings (Python Rule Engine)", h2))
    if risks:
        risk_rows = [[
            _p("Severity", cell_bold),
            _p("Risk Title &amp; Field", cell_bold),
            _p("Extracted Values", cell_bold),
            _p("Recommended Action", cell_bold),
        ]]
        for r in risks:
            vals_text = "; ".join(f"{k}: {v}" for k, v in (r.extracted_values or {}).items())
            risk_rows.append([
                _p(r.severity, cell),
                _p(f"{r.risk_title}\n({r.conflicting_field})", cell),
                _p(vals_text, cell),
                _p(r.recommended_action, cell),
            ])
        elements.append(_styled_table(risk_rows, [20 * mm, 48 * mm, 52 * mm, 60 * mm], header_bg="#7F1D1D"))
    else:
        elements.append(Paragraph("No discrepancies detected by the Rule Engine.", body))

    # 5. Compliance Analysis
    elements.append(Paragraph("5. Compliance Requirements Analysis", h2))
    comp_rows = [[_p("Requirement", cell_bold), _p("Status", cell_bold), _p("Source", cell_bold), _p("Conditions / Reason", cell_bold)]]
    for cr in compliance_data["compliance_results"]:
        comp_rows.append([
            _p(cr.requirement_title, cell),
            _p(cr.verification_status, cell),
            _p(cr.source_reference, cell),
            _p(cr.matched_reason or cr.applicable_conditions or "", cell),
        ])
    if len(comp_rows) > 1:
        elements.append(_styled_table(comp_rows, [45 * mm, 35 * mm, 45 * mm, 55 * mm]))

    # 6. Government Incentive Discovery
    elements.append(Paragraph("6. Government Export Incentive Evaluation", h2))
    inc_rows = [[_p("Scheme", cell_bold), _p("Status", cell_bold), _p("Missing Info / Verification", cell_bold)]]
    for inc in incentives:
        miss = "; ".join(inc["missing_information"]) if inc["missing_information"] else "Verify exact schedule rate on DGFT/CBIC."
        inc_rows.append([
            _p(f"{inc['scheme_name']}\n({inc['administering_body']})", cell),
            _p(inc["overall_status"], cell),
            _p(miss, cell),
        ])
    elements.append(_styled_table(inc_rows, [48 * mm, 52 * mm, 80 * mm], header_bg="#0F766E"))

    # 7. Regulatory Monitor Alerts
    elements.append(Paragraph("7. Recent Regulatory Updates &amp; Alerts", h2))
    if alerts:
        alert_rows = [[_p("Date", cell_bold), _p("Alert Title", cell_bold), _p("Summary", cell_bold)]]
        for al in alerts:
            alert_rows.append([
                _p(al.alert_date.strftime("%Y-%m-%d"), cell),
                _p(f"{al.title}" + (" [Sample]" if al.is_sample else ""), cell),
                _p(al.change_summary, cell),
            ])
        elements.append(_styled_table(alert_rows, [26 * mm, 64 * mm, 90 * mm]))
    else:
        elements.append(Paragraph("No regulatory alerts recorded.", body))

    # 8. AI / Rule-Based Recommendations & Official References
    elements.append(Paragraph("8. Actionable Recommendations", h2))
    for line in ai_recs.splitlines():
        if line.strip():
            elements.append(Paragraph(escape(line.strip()), body))

    elements.append(Paragraph("9. Official References &amp; Human Verification Requirements", h2))
    refs = {
        "DGFT Foreign Trade Policy & ITC(HS)": "https://www.dgft.gov.in",
        "CBIC / ICEGATE Customs & Drawback": "https://www.icegate.gov.in",
        "India-UAE CEPA Certificate of Origin": "https://coo.dgft.gov.in",
        "Dubai Municipality Montaji Cosmetic Portal": "https://www.dm.gov.ae",
    }
    for name, url in refs.items():
        elements.append(Paragraph(f"• {escape(name)}: {escape(url)}", body))
    elements.append(Spacer(1, 6))
    elements.append(Paragraph(f"<b>Human Verification Notice:</b> {escape(COMPLIANCE_DISCLAIMER)}", body))

    doc.build(elements)

    summary_json = {
        "project_title": project.title,
        "product_name": project.product_name,
        "destination_country": project.destination_country,
        "documents_count": len(docs),
        "risk_count": len(risks),
        "high_risk_count": sum(1 for r in risks if r.severity == "High"),
        "compliance_checks": len(compliance_data["compliance_results"]),
        "incentives_evaluated": len(incentives),
        "gemini_recommendations_used": gemini_used,
    }

    report_row = GeneratedReport(
        project_id=project.id,
        report_title=f"Export Intelligence Report — {project.title}",
        file_path=str(filepath),
        summary_json=summary_json,
    )
    db.add(report_row)
    db.commit()
    db.refresh(report_row)
    return report_row
