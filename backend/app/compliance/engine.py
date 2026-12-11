from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.models import (
    ComplianceRequirement,
    ComplianceResult,
    Document,
    ExportProject,
    ExtractedField,
)
from app.rag.pipeline import retrieve_relevant_chunks

HS_ASSIST_CATALOG = [
    {
        "keywords": ["perfume", "eau de parfum", "eau de toilette", "fragrance", "cologne", "attar", "scent"],
        "hs_code": "33030040",
        "description": "Perfumes and toilet waters — Perfumes (not containing spirit / spirituous depending on subheading; verify 3303.00.40 vs 3303.00.50)",
        "chapter": "Chapter 33 — Essential oils and resinoids; perfumery, cosmetic or toilet preparations",
        "category": "Cosmetics & Perfumery",
    },
    {
        "keywords": ["cosmetic", "cream", "lotion", "skincare", "makeup", "lip", "serum"],
        "hs_code": "33049990",
        "description": "Beauty or make-up preparations and preparations for the care of the skin",
        "chapter": "Chapter 33 — Cosmetics & Skin Care",
        "category": "Cosmetics & Perfumery",
    },
    {
        "keywords": ["essential oil", "rose oil", "sandalwood oil", "oud", "agarwood"],
        "hs_code": "33012990",
        "description": "Essential oils other than those of citrus fruit",
        "chapter": "Chapter 33 — Essential Oils",
        "category": "Cosmetics & Perfumery",
    },
    {
        "keywords": ["spice", "turmeric", "pepper", "cardamom", "cumin", "masala"],
        "hs_code": "09109990",
        "description": "Spices (ginger, saffron, turmeric, thyme, bay leaves, curry and other spices)",
        "chapter": "Chapter 09 — Coffee, Tea, Mate and Spices",
        "category": "Food & Spices",
    },
    {
        "keywords": ["textile", "garment", "apparel", "shirt", "cotton", "fabric"],
        "hs_code": "62052000",
        "description": "Men's or boys' shirts, of cotton",
        "chapter": "Chapter 62 — Articles of apparel and clothing accessories",
        "category": "Textiles & Apparel",
    },
    {
        "keywords": ["pharma", "tablet", "capsule", "medicine", "medicament"],
        "hs_code": "30049099",
        "description": "Medicaments consisting of mixed or unmixed products for therapeutic or prophylactic uses",
        "chapter": "Chapter 30 — Pharmaceutical Products",
        "category": "Pharmaceuticals",
    },
]

COMPLIANCE_DISCLAIMER = (
    "DISCLAIMER: ExportIQ provides deterministic rule checks and knowledge-base guidance only. "
    "It does NOT constitute legal approval or guarantee of customs clearance. "
    "Final HS classification, hazardous goods declarations, and destination product registrations "
    "must be verified with DGFT, CBIC/ICEGATE, a licensed Customs House Agent (CHA), and destination authorities."
)


def suggest_hs_codes(product_name: str, existing_hs: Optional[str] = None) -> List[Dict[str, str]]:
    """Suggest candidate ITC-HS codes based on product description keywords (verification always required)."""
    lowered = (product_name or "").lower()
    matches: List[Dict[str, str]] = []

    for item in HS_ASSIST_CATALOG:
        if any(kw in lowered for kw in item["keywords"]):
            matches.append(
                {
                    "hs_code": item["hs_code"],
                    "description": item["description"],
                    "chapter": item["chapter"],
                    "confidence": "Candidate Match (Keyword Assisted)",
                    "verification_note": "Verify exact 8-digit ITC-HS code in DGFT ITC(HS) Export Schedule before filing Shipping Bill.",
                }
            )

    if existing_hs and not any(m["hs_code"] == existing_hs for m in matches):
        matches.insert(
            0,
            {
                "hs_code": existing_hs,
                "description": f"User-supplied HS code ({existing_hs}) for {product_name}",
                "chapter": f"Chapter {existing_hs[:2]}" if len(existing_hs) >= 2 else "Custom",
                "confidence": "User Provided",
                "verification_note": "Confirm tariff subheading alignment with CBIC / DGFT official tariff schedule.",
            },
        )

    if not matches:
        matches.append(
            {
                "hs_code": existing_hs or "Unclassified",
                "description": f"No automatic HS keyword match found for '{product_name}'.",
                "chapter": "Manual Lookup Required",
                "confidence": "Verification Required",
                "verification_note": "Look up the 8-digit ITC-HS code on DGFT / ICEGATE Indian Trade Portal.",
            }
        )
    return matches


def _build_document_checklist(
    product_name: str,
    origin_country: str,
    destination_country: str,
    uploaded_types: set[str],
) -> List[Dict[str, Any]]:
    lowered_prod = (product_name or "").lower()
    lowered_dest = (destination_country or "").lower()

    checklist = [
        {
            "document": "Commercial Invoice",
            "category": "Mandatory Core",
            "status": "Uploaded" if "commercial invoice" in uploaded_types else "Missing",
            "source": "DGFT Foreign Trade Policy / CBIC Export Documentation",
            "notes": "Must match Packing List and Shipping Bill values, quantities, currency, and HS code.",
        },
        {
            "document": "Packing List",
            "category": "Mandatory Core",
            "status": "Uploaded" if "packing list" in uploaded_types else "Missing",
            "source": "CBIC / Customs Export Clearance Guidelines",
            "notes": "Itemized package count, net/gross weights, and exact quantities matching Commercial Invoice.",
        },
        {
            "document": "Shipping Bill (via ICEGATE)",
            "category": "Mandatory Customs Filing",
            "status": "Uploaded" if "shipping bill" in uploaded_types else "Verification Required",
            "source": "CBIC ICEGATE Portal (icegate.gov.in)",
            "notes": "Filed electronically prior to customs Let Export Order (LEO); includes RoDTEP/DBK declaration.",
        },
        {
            "document": "Certificate of Origin (Non-Preferential or India-UAE CEPA)",
            "category": "Origin / Tariff Preference",
            "status": "Uploaded" if "certificate of origin" in uploaded_types else "Verification Required",
            "source": "DGFT Common Digital Platform for CoO (coo.dgft.gov.in)",
            "notes": "India-UAE CEPA CoO can reduce UAE import duties if Rules of Origin criteria are satisfied.",
        },
    ]

    if any(k in lowered_prod for k in ["perfume", "fragrance", "cosmetic", "eau de", "cologne"]):
        checklist.append(
            {
                "document": "Material Safety Data Sheet (MSDS / SDS) & DG Declaration",
                "category": "Product / Transport Safety",
                "status": "Verification Required",
                "source": "IATA Dangerous Goods Regulations (Class 3 Flammable Liquids) / IMDG Code",
                "notes": "Alcohol-based perfumes typically require UN 1266 / Class 3 MSDS and carrier DG acceptance.",
            }
        )

    if "uae" in lowered_dest or "united arab emirates" in lowered_dest or "dubai" in lowered_dest:
        if any(k in lowered_prod for k in ["perfume", "fragrance", "cosmetic"]):
            checklist.append(
                {
                    "document": "Dubai Municipality Montaji Registration & Bilingual Label Proof",
                    "category": "Destination Regulatory",
                    "status": "Verification Required",
                    "source": "Dubai Municipality Consumer Products Safety / MoIAT UAE",
                    "notes": "Cosmetics & perfumes imported into Dubai/UAE require Montaji registration via UAE importer and Arabic/English labeling.",
                }
            )
            checklist.append(
                {
                    "document": "Certificate of Free Sale / GMP & Ingredient/Alcohol Declaration",
                    "category": "Destination Regulatory",
                    "status": "Verification Required",
                    "source": "UAE Product Conformity & Indian State FDA / CDSCO",
                    "notes": "Importer/distributor may require Free Sale Certificate and IFRA/alcohol percentage attestation.",
                }
            )

    return checklist


def evaluate_project_compliance(
    db: Session,
    project: ExportProject,
    override_product: Optional[str] = None,
    override_origin: Optional[str] = None,
    override_destination: Optional[str] = None,
    override_hs_code: Optional[str] = None,
    override_category: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Deterministic + RAG-backed compliance evaluation for an export project.
    Persists ComplianceResult rows in PostgreSQL and never issues automatic legal approval.
    """
    product_name = override_product or project.product_name
    origin_country = override_origin or project.origin_country
    destination_country = override_destination or project.destination_country
    hs_code = override_hs_code if override_hs_code is not None else project.hs_code
    product_category = override_category or project.product_category or "General"

    hs_suggestions = suggest_hs_codes(product_name, hs_code)
    effective_hs = hs_code or (hs_suggestions[0]["hs_code"] if hs_suggestions else "")

    docs = db.query(Document).filter(Document.project_id == project.id).all()
    extracted_rows = db.query(ExtractedField).filter(ExtractedField.project_id == project.id).all()
    uploaded_types = {d.doc_type.lower() for d in docs}

    document_checklist = _build_document_checklist(product_name, origin_country, destination_country, uploaded_types)

    # Query matching deterministic compliance rules from PostgreSQL
    all_rules = db.query(ComplianceRequirement).all()
    matched_rules: List[ComplianceRequirement] = []

    dest_lower = destination_country.lower()
    prod_lower = f"{product_name} {product_category}".lower()

    for rule in all_rules:
        dest_match = (
            rule.destination_country.lower() in {"all", "global"}
            or rule.destination_country.lower() in dest_lower
            or dest_lower in rule.destination_country.lower()
            or ("uae" in dest_lower and "united arab emirates" in rule.destination_country.lower())
            or ("united arab emirates" in dest_lower and "uae" in rule.destination_country.lower())
        )
        if not dest_match:
            continue

        hs_match = bool(
            rule.hs_prefix and effective_hs and effective_hs.startswith(rule.hs_prefix)
        )
        cat_match = (
            rule.product_category.lower() == "all"
            or rule.product_category.lower() in prod_lower
            or (
                "cosmetic" in rule.product_category.lower()
                and any(k in prod_lower for k in ["perfume", "fragrance", "cosmetic", "eau de", "lotion"])
            )
        )
        if hs_match or cat_match:
            matched_rules.append(rule)

    # Clear prior results for this project and store fresh deterministic results
    db.query(ComplianceResult).filter(ComplianceResult.project_id == project.id).delete()
    db.flush()

    now = datetime.now(timezone.utc)
    saved_results: List[ComplianceResult] = []

    has_invoice = "commercial invoice" in uploaded_types
    has_packing = "packing list" in uploaded_types
    has_hs_in_docs = any(bool(ef.hs_code) for ef in extracted_rows)

    for rule in matched_rules:
        status = "Verification Required"
        reason = "Rule applies based on product/destination profile; supporting evidence requires manual verification."

        code = rule.rule_code.upper()
        if "DOC-INV-PL" in code:
            if has_invoice and has_packing:
                status = "Evidence Uploaded — Review Pending"
                reason = "Commercial Invoice and Packing List are uploaded; check Risk Engine for cross-document mismatches."
            else:
                status = "Missing Required Document"
                reason = "Commercial Invoice and/or Packing List not yet uploaded in Document Intelligence."
        elif "HS-CLASS" in code:
            if hs_code and has_hs_in_docs:
                status = "HS Present — Manual Confirmation Required"
                reason = f"HS code {hs_code} provided; confirm exact 8-digit ITC-HS subheading against DGFT tariff."
            else:
                status = "Incomplete — HS Code Missing"
                reason = "HS code is missing from project or extracted documents."
        elif "IEC-ICEGATE" in code:
            status = "Verification Required"
            reason = "Confirm active DGFT IEC (Importer-Exporter Code) and AD Code registration on ICEGATE."
        elif "MONTAJI" in code or "MSDS" in code or "CEPA" in code:
            status = "Conditional — Verification Required"
            reason = rule.verification_note or "Requires destination/carrier compliance confirmation."

        row = ComplianceResult(
            project_id=project.id,
            requirement_id=rule.id,
            requirement_title=rule.requirement_title,
            explanation=rule.explanation,
            source_reference=f"{rule.source_title}" + (f" ({rule.source_url})" if rule.source_url else ""),
            applicable_conditions=rule.conditions,
            verification_status=status,
            matched_reason=reason,
            checked_at=now,
        )
        db.add(row)
        saved_results.append(row)

    db.commit()
    for r in saved_results:
        db.refresh(r)

    # Retrieve supporting RAG knowledge chunks from PostgreSQL
    rag_query = f"Export compliance requirements for {product_name} HS {effective_hs} from {origin_country} to {destination_country}"
    rag_sources, _ = retrieve_relevant_chunks(db, rag_query, top_k=4)

    return {
        "project_id": project.id,
        "hs_suggestions": hs_suggestions,
        "document_checklist": document_checklist,
        "compliance_results": saved_results,
        "rag_sources": rag_sources,
        "disclaimer": COMPLIANCE_DISCLAIMER,
    }
