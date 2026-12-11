from __future__ import annotations

import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from app.models.models import Document, ExportProject, ExtractedField, RiskFinding


def _normalize_text(val: str | None) -> str:
    if not val:
        return ""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", val.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _normalize_country(val: str | None) -> str:
    norm = _normalize_text(val)
    aliases = {
        "uae": "united arab emirates",
        "u a e": "united arab emirates",
        "dubai": "united arab emirates",
        "united arab emirates": "united arab emirates",
        "in": "india",
        "india": "india",
        "usa": "united states",
        "us": "united states",
        "uk": "united kingdom",
    }
    return aliases.get(norm, norm)


def _token_similarity(a: str, b: str) -> float:
    na = _normalize_text(a)
    nb = _normalize_text(b)
    if not na or not nb:
        return 1.0
    if na == nb:
        return 1.0
    seq_ratio = SequenceMatcher(None, na, nb).ratio()
    tokens_a = set(na.split())
    tokens_b = set(nb.split())
    jaccard = len(tokens_a & tokens_b) / max(len(tokens_a | tokens_b), 1)
    return max(seq_ratio, jaccard)


def run_risk_rule_engine(db: Session, project: ExportProject) -> List[RiskFinding]:
    """
    Deterministic Python Rule Engine for Export Risk & Error Detection.
    Operates strictly on actual extracted_fields & uploaded documents in PostgreSQL.
    Never fabricates findings or generates random risk scores.
    """
    docs: List[Document] = (
        db.query(Document)
        .filter(Document.project_id == project.id)
        .order_by(Document.id.asc())
        .all()
    )
    extracted_pairs: List[Tuple[Document, ExtractedField]] = []
    for doc in docs:
        if doc.extracted_field is not None:
            extracted_pairs.append((doc, doc.extracted_field))

    # Clear existing findings for this project and recompute deterministically
    db.query(RiskFinding).filter(RiskFinding.project_id == project.id).delete()
    db.flush()

    findings_to_add: List[RiskFinding] = []
    now = datetime.now(timezone.utc)

    def add_finding(
        *,
        rule_code: str,
        risk_title: str,
        severity: str,
        affected_document: str,
        conflicting_field: str,
        extracted_values: Dict[str, Any],
        explanation: str,
        recommended_action: str,
    ):
        findings_to_add.append(
            RiskFinding(
                project_id=project.id,
                rule_code=rule_code,
                risk_title=risk_title,
                severity=severity,
                affected_document=affected_document,
                conflicting_field=conflicting_field,
                extracted_values=extracted_values,
                explanation=explanation,
                recommended_action=recommended_action,
                status="Open",
                detected_at=now,
            )
        )

    # 1. Missing core documents check
    doc_types_present = {d.doc_type.lower() for d in docs}
    if "commercial invoice" not in doc_types_present:
        add_finding(
            rule_code="RISK-MISSING-DOC-INV",
            risk_title="Missing Commercial Invoice",
            severity="High",
            affected_document="Workspace Document Set",
            conflicting_field="Commercial Invoice",
            extracted_values={"uploaded_document_types": [d.doc_type for d in docs]},
            explanation="No Commercial Invoice PDF has been uploaded and processed for this export workspace.",
            recommended_action="Upload the Commercial Invoice PDF in Document Intelligence to enable customs value and line-item verification.",
        )
    if "packing list" not in doc_types_present:
        add_finding(
            rule_code="RISK-MISSING-DOC-PL",
            risk_title="Missing Packing List",
            severity="High",
            affected_document="Workspace Document Set",
            conflicting_field="Packing List",
            extracted_values={"uploaded_document_types": [d.doc_type for d in docs]},
            explanation="No Packing List PDF has been uploaded for cross-document quantity and package verification.",
            recommended_action="Upload the Packing List PDF in Document Intelligence so the Rule Engine can compare quantities and weights.",
        )

    # 2. Missing required fields per document
    for doc, ef in extracted_pairs:
        if ef.missing_fields:
            severity = "High" if any(f in ef.missing_fields for f in ["quantity", "declared_value", "currency", "invoice_number"]) else "Medium"
            add_finding(
                rule_code="RISK-MISSING-FIELDS",
                risk_title=f"Missing Required Fields in {doc.doc_type}",
                severity=severity,
                affected_document=f"{doc.doc_type} ({doc.original_filename})",
                conflicting_field=", ".join(ef.missing_fields),
                extracted_values={"missing_fields": ef.missing_fields},
                explanation=f"The following expected fields were not detected in {doc.original_filename}: {', '.join(ef.missing_fields)}.",
                recommended_action=f"Verify and complete missing fields ({', '.join(ef.missing_fields)}) on {doc.original_filename} before customs filing.",
            )

    # 3. Cross-document comparisons when >= 2 extracted documents exist
    if len(extracted_pairs) >= 2:
        # 3a. Quantity mismatch
        qty_map = {
            f"{d.doc_type} ({d.original_filename})": ef.quantity
            for d, ef in extracted_pairs
            if ef.quantity is not None
        }
        if len(set(qty_map.values())) > 1:
            add_finding(
                rule_code="RISK-QTY-001",
                risk_title="Quantity Mismatch Across Export Documents",
                severity="High",
                affected_document=" & ".join(qty_map.keys()),
                conflicting_field="quantity",
                extracted_values=qty_map,
                explanation=(
                    "Declared shipment quantities do not match across uploaded export documents "
                    f"({', '.join(f'{k}: {v}' for k, v in qty_map.items())}). "
                    "Quantity discrepancies between Commercial Invoice and Packing List commonly trigger customs holds and Shipping Bill amendment queries."
                ),
                recommended_action="Reconcile exact unit quantities between the Commercial Invoice and Packing List and reissue the corrected PDF prior to ICEGATE filing.",
            )

        # 3b. Unit mismatch
        unit_map = {
            f"{d.doc_type} ({d.original_filename})": ef.unit
            for d, ef in extracted_pairs
            if ef.unit
        }
        if len({_normalize_text(u) for u in unit_map.values()}) > 1:
            add_finding(
                rule_code="RISK-UNIT-001",
                risk_title="Unit of Measure Inconsistency",
                severity="Medium",
                affected_document=" & ".join(unit_map.keys()),
                conflicting_field="unit",
                extracted_values=unit_map,
                explanation="Units of measure differ across documents, which may cause ambiguity during customs valuation or Let Export Order inspection.",
                recommended_action="Standardize the Unit of Measure (UOM) across all export documents (e.g., Units / Bottles / Cartons).",
            )

        # 3c. Currency mismatch
        curr_map = {
            f"{d.doc_type} ({d.original_filename})": ef.currency
            for d, ef in extracted_pairs
            if ef.currency
        }
        if len({c.upper() for c in curr_map.values()}) > 1:
            add_finding(
                rule_code="RISK-CURR-001",
                risk_title="Currency Mismatch Across Export Documents",
                severity="High",
                affected_document=" & ".join(curr_map.keys()),
                conflicting_field="currency",
                extracted_values=curr_map,
                explanation=(
                    "Different currencies were extracted across documents "
                    f"({', '.join(f'{k}: {v}' for k, v in curr_map.items())}). "
                    "Export invoices and supporting documents must present consistent billing currency for bank realization (e-BRC) and customs assessment."
                ),
                recommended_action="Align the currency code (e.g., USD) across both Commercial Invoice and Packing List, or remove conflicting currency amounts from the Packing List.",
            )

        # 3d. Declared value mismatch (when currency matches)
        val_entries = [
            (f"{d.doc_type} ({d.original_filename})", ef.declared_value, (ef.currency or "").upper())
            for d, ef in extracted_pairs
            if ef.declared_value is not None
        ]
        if len(val_entries) >= 2 and len({c for _, _, c in val_entries if c}) <= 1:
            unique_vals = {round(v, 2) for _, v, _ in val_entries}
            if len(unique_vals) > 1:
                add_finding(
                    rule_code="RISK-VAL-001",
                    risk_title="Declared Value Discrepancy",
                    severity="High",
                    affected_document=" & ".join(name for name, _, _ in val_entries),
                    conflicting_field="declared_value",
                    extracted_values={name: f"{val} {curr}".strip() for name, val, curr in val_entries},
                    explanation="Total declared values differ across export documents sharing the same currency.",
                    recommended_action="Verify unit prices and totals and ensure consistent declared export value across documents.",
                )

        # 3e. Invoice number mismatch
        inv_map = {
            f"{d.doc_type} ({d.original_filename})": ef.invoice_number
            for d, ef in extracted_pairs
            if ef.invoice_number
        }
        if len({v.strip().upper() for v in inv_map.values()}) > 1:
            add_finding(
                rule_code="RISK-INV-001",
                risk_title="Invoice Reference Number Mismatch",
                severity="High",
                affected_document=" & ".join(inv_map.keys()),
                conflicting_field="invoice_number",
                extracted_values=inv_map,
                explanation="The invoice number referenced across uploaded documents does not match.",
                recommended_action="Ensure the Packing List and supporting documents cite the exact Commercial Invoice number.",
            )

        # 3f. Exporter mismatch
        exp_map = {
            f"{d.doc_type} ({d.original_filename})": ef.exporter_name
            for d, ef in extracted_pairs
            if ef.exporter_name
        }
        exp_list = list(exp_map.items())
        if len(exp_list) >= 2:
            base_name = exp_list[0][1]
            if any(_token_similarity(base_name, other) < 0.72 for _, other in exp_list[1:]):
                add_finding(
                    rule_code="RISK-EXP-001",
                    risk_title="Exporter Name / Details Inconsistency",
                    severity="High",
                    affected_document=" & ".join(exp_map.keys()),
                    conflicting_field="exporter_name",
                    extracted_values=exp_map,
                    explanation="Exporter details differ materially between uploaded documents.",
                    recommended_action="Use the exact legal exporter name and address registered with DGFT IEC across all documents.",
                )

        # 3g. Importer mismatch
        imp_map = {
            f"{d.doc_type} ({d.original_filename})": ef.importer_name
            for d, ef in extracted_pairs
            if ef.importer_name
        }
        imp_list = list(imp_map.items())
        if len(imp_list) >= 2:
            base_imp = imp_list[0][1]
            if any(_token_similarity(base_imp, other) < 0.72 for _, other in imp_list[1:]):
                add_finding(
                    rule_code="RISK-IMP-001",
                    risk_title="Importer / Consignee Inconsistency",
                    severity="High",
                    affected_document=" & ".join(imp_map.keys()),
                    conflicting_field="importer_name",
                    extracted_values=imp_map,
                    explanation="Importer / consignee details do not match consistently across documents.",
                    recommended_action="Confirm exact consignee legal name and address with the UAE buyer and update mismatched documents.",
                )

        # 3h. Product description inconsistency
        desc_map = {
            f"{d.doc_type} ({d.original_filename})": ef.product_description
            for d, ef in extracted_pairs
            if ef.product_description
        }
        desc_list = list(desc_map.items())
        if len(desc_list) >= 2:
            base_desc = desc_list[0][1]
            if any(_token_similarity(base_desc, other) < 0.78 for _, other in desc_list[1:]):
                add_finding(
                    rule_code="RISK-DESC-001",
                    risk_title="Product Description Inconsistency",
                    severity="Medium",
                    affected_document=" & ".join(desc_map.keys()),
                    conflicting_field="product_description",
                    extracted_values=desc_map,
                    explanation=(
                        "Product descriptions vary significantly across documents, which can raise questions during customs examination "
                        "or destination product registration checks (e.g., UAE Montaji)."
                    ),
                    recommended_action="Use identical commercial product descriptions (including bottle volume and formulation type) on both Commercial Invoice and Packing List.",
                )

        # 3i. HS code mismatch across documents
        hs_map = {
            f"{d.doc_type} ({d.original_filename})": ef.hs_code
            for d, ef in extracted_pairs
            if ef.hs_code
        }
        if len({h.strip() for h in hs_map.values()}) > 1:
            add_finding(
                rule_code="RISK-HS-001",
                risk_title="HS Code Mismatch Across Documents",
                severity="High",
                affected_document=" & ".join(hs_map.keys()),
                conflicting_field="hs_code",
                extracted_values=hs_map,
                explanation="Conflicting HS classification codes appear across uploaded documents.",
                recommended_action="Verify and harmonize the exact 8-digit ITC-HS code across all export documents.",
            )

        # 3j. Origin & Destination country consistency
        orig_map = {
            f"{d.doc_type} ({d.original_filename})": ef.country_of_origin
            for d, ef in extracted_pairs
            if ef.country_of_origin
        }
        if len({_normalize_country(v) for v in orig_map.values()}) > 1:
            add_finding(
                rule_code="RISK-ORIG-001",
                risk_title="Country of Origin Mismatch",
                severity="High",
                affected_document=" & ".join(orig_map.keys()),
                conflicting_field="country_of_origin",
                extracted_values=orig_map,
                explanation="Country of Origin differs across uploaded documents.",
                recommended_action="Confirm true origin and align all documents before applying for Certificate of Origin.",
            )

        dest_map = {
            f"{d.doc_type} ({d.original_filename})": ef.destination_country
            for d, ef in extracted_pairs
            if ef.destination_country
        }
        if len({_normalize_country(v) for v in dest_map.values()}) > 1:
            add_finding(
                rule_code="RISK-DEST-001",
                risk_title="Destination Country Mismatch",
                severity="High",
                affected_document=" & ".join(dest_map.keys()),
                conflicting_field="destination_country",
                extracted_values=dest_map,
                explanation="Destination country differs across uploaded documents.",
                recommended_action="Ensure final destination country matches buyer order, invoice, packing list, and shipping bill.",
            )

    # 4. Compare extracted document fields against active workspace profile
    for doc, ef in extracted_pairs:
        if project.destination_country and ef.destination_country:
            if _normalize_country(project.destination_country) != _normalize_country(ef.destination_country):
                add_finding(
                    rule_code="RISK-PROJ-DEST",
                    risk_title="Document Destination Differs from Export Workspace",
                    severity="Medium",
                    affected_document=f"{doc.doc_type} ({doc.original_filename})",
                    conflicting_field="destination_country",
                    extracted_values={
                        "workspace_destination": project.destination_country,
                        "document_destination": ef.destination_country,
                    },
                    explanation="The destination country extracted from the uploaded PDF does not match the active Export Workspace.",
                    recommended_action="Confirm you uploaded the document for the correct shipment or update the workspace destination.",
                )

    for finding in findings_to_add:
        db.add(finding)
    db.commit()
    for finding in findings_to_add:
        db.refresh(finding)

    return findings_to_add
