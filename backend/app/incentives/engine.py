from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models.models import Document, ExportProject, ExtractedField, IncentiveScheme


def _evaluate_condition(
    condition_key: str,
    project: ExportProject,
    docs: List[Document],
    extracted_fields: List[ExtractedField],
) -> Dict[str, str]:
    """Deterministic Python evaluation of individual government incentive eligibility conditions."""
    origin = (project.origin_country or "").strip().lower()
    hs_code = (project.hs_code or "").strip()
    if not hs_code:
        for ef in extracted_fields:
            if ef.hs_code:
                hs_code = ef.hs_code.strip()
                break

    doc_types = {d.doc_type.lower() for d in docs}
    has_invoice = "commercial invoice" in doc_types
    has_shipping_bill = "shipping bill" in doc_types
    declared_val = project.declared_value or next(
        (ef.declared_value for ef in extracted_fields if ef.declared_value), None
    )
    exporter_type = (project.exporter_type or "").lower()

    if condition_key == "origin_india":
        if origin == "india":
            return {"status": "Satisfied", "detail": "Origin country is India."}
        return {"status": "Not Met", "detail": f"Origin country is '{project.origin_country}', whereas Indian export schemes require export from India."}

    if condition_key == "hs_code_available":
        if hs_code and len(hs_code) >= 6:
            return {
                "status": "Satisfied",
                "detail": f"HS code '{hs_code}' is available for official schedule lookup (verify 8-digit ITC-HS in DGFT/CBIC).",
            }
        return {"status": "Missing Info", "detail": "8-digit ITC-HS code is required to verify scheme eligibility and schedule inclusion."}

    if condition_key == "commercial_invoice_present":
        if has_invoice and declared_val is not None:
            return {"status": "Satisfied", "detail": f"Commercial Invoice present with declared value {declared_val} {project.currency or ''}."}
        return {"status": "Missing Info", "detail": "Commercial Invoice with FOB/declared export value is needed."}

    if condition_key == "shipping_bill_declaration":
        if has_shipping_bill:
            return {"status": "Verification Required", "detail": "Shipping Bill uploaded; verify scheme declaration code (e.g., RODTEPY / DBK) on ICEGATE."}
        return {"status": "Missing Info", "detail": "Shipping Bill is not yet uploaded; scheme must be claimed at Shipping Bill filing on ICEGATE."}

    if condition_key == "iec_and_rcmc":
        return {
            "status": "Verification Required",
            "detail": "Exporter must hold an active DGFT Importer-Exporter Code (IEC) and valid AD Code / RCMC (verify manually).",
        }

    if condition_key == "non_overlapping_benefit":
        return {
            "status": "Verification Required",
            "detail": "Verify shipment is not claiming excluded overlapping benefits (e.g., Advance Authorisation / EOU exclusions under RoDTEP).",
        }

    if condition_key == "imported_inputs_used":
        if "manufacturer" in exporter_type:
            return {
                "status": "Verification Required",
                "detail": "Exporter profile indicates Manufacturer/Merchant Exporter; confirm whether duty-free imported inputs are used under SION norms.",
            }
        return {
            "status": "Missing Info",
            "detail": "Input import bill of materials / SION norm linkage is not provided in current workspace.",
        }

    if condition_key == "capital_goods_import":
        return {
            "status": "Missing Info",
            "detail": "EPCG applies only when importing capital goods for export production with a 6x duty-saved export obligation; no capital goods import details provided.",
        }

    return {"status": "Verification Required", "detail": "Manual verification against official scheme guidelines required."}


def evaluate_incentives_for_project(db: Session, project: ExportProject) -> List[Dict[str, Any]]:
    """
    Evaluate Indian government export incentive schemes (RoDTEP, Duty Drawback, Advance Authorisation, EPCG)
    using deterministic rules. Never fabricates scheme rates or financial payout amounts.
    """
    schemes = db.query(IncentiveScheme).filter(IncentiveScheme.is_active.is_(True)).order_by(IncentiveScheme.id.asc()).all()
    docs = db.query(Document).filter(Document.project_id == project.id).all()
    extracted = db.query(ExtractedField).filter(ExtractedField.project_id == project.id).all()

    results: List[Dict[str, Any]] = []

    for scheme in schemes:
        evaluated_conditions: List[Dict[str, Any]] = []
        missing_info: List[str] = []
        has_not_met = False
        satisfied_count = 0
        verification_needed = False

        for cond in scheme.conditions:
            outcome = _evaluate_condition(cond.condition_key, project, docs, extracted)
            evaluated_conditions.append(
                {
                    "condition_key": cond.condition_key,
                    "condition_label": cond.condition_label,
                    "status": outcome["status"],
                    "detail": outcome["detail"],
                    "is_mandatory": bool(cond.is_mandatory),
                }
            )
            if outcome["status"] == "Not Met" and cond.is_mandatory:
                has_not_met = True
            elif outcome["status"] == "Satisfied":
                satisfied_count += 1
            elif outcome["status"] == "Missing Info":
                missing_info.append(cond.condition_label + ": " + outcome["detail"])
                verification_needed = True
            else:
                verification_needed = True

        if has_not_met:
            overall_status = "Not Applicable (Origin / Mandatory Condition Not Met)"
        elif scheme.scheme_code in {"ADV_AUTH", "EPCG"} and missing_info:
            overall_status = "Additional Verification Required"
        elif satisfied_count >= 2 and not missing_info:
            overall_status = "Conditions Satisfied Based on Available Information"
        elif satisfied_count >= 1:
            overall_status = "Potentially Relevant — Additional Verification Required"
        else:
            overall_status = "Additional Verification Required"

        results.append(
            {
                "scheme_code": scheme.scheme_code,
                "scheme_name": scheme.scheme_name,
                "administering_body": scheme.administering_body,
                "summary": scheme.summary,
                "official_source_title": scheme.official_source_title,
                "official_source_url": scheme.official_source_url,
                "overall_status": overall_status,
                "matched_conditions": evaluated_conditions,
                "missing_information": missing_info,
                "disclaimer": scheme.disclaimer,
                "is_sample": bool(scheme.is_sample),
            }
        )

    return results
