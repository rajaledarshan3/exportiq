from __future__ import annotations

import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy.orm import Session

from app.compliance.engine import evaluate_project_compliance
from app.core.config import KNOWLEDGE_BASE_DIR, UPLOAD_DIR
from app.documents.extractor import classify_document, extract_structured_fields
from app.documents.processor import extract_pdf_text
from app.models.models import (
    ComplianceRequirement,
    Document,
    EligibilityCondition,
    ExportDestination,
    ExportProject,
    ExtractedField,
    IncentiveScheme,
    KnowledgeChunk,
    Product,
    RegulatoryAlert,
    RegulatoryDocumentVersion,
    RegulatorySource,
    User,
)
from app.rag.pipeline import ingest_pdf_to_knowledge_base
from app.risk_engine.engine import run_risk_rule_engine
from app.services.sample_generator import ensure_sample_export_pdfs

logger = logging.getLogger(__name__)

SAMPLE_KB_DOCS = [
    {
        "filename": "SAMPLE_DGFT_Perfumery_Export_India_Guide.pdf",
        "title": "DGFT & CBIC Export Guidelines for Perfumery & Cosmetics (HS 3303) [Sample Reference]",
        "department": "DGFT / CBIC",
        "category": "Export Compliance & Documentation",
        "official_url": "https://www.dgft.gov.in",
        "publication_date": "2026-01-15",
        "paragraphs": [
            "SAMPLE REGULATORY KNOWLEDGE DOCUMENT FOR DEMONSTRATION PURPOSES.",
            "1. Exporter Registration: Every Indian exporter of perfumery, toilet waters, and cosmetic preparations (ITC-HS Chapter 33, heading 3303, such as 33030040 for perfumes and 33030050 for eau de toilette) must hold an active Importer-Exporter Code (IEC) issued by the Directorate General of Foreign Trade (DGFT) and register their Authorised Dealer (AD) Code with ICEGATE at the port of export.",
            "2. Core Mandatory Export Documents from India: (a) Commercial Invoice showing exporter, consignee, invoice number, date, product description, quantity, unit, FOB/CIF value, currency, HS code, and origin; (b) Packing List matching exact unit quantities, carton counts, net weight, and gross weight; (c) Electronic Shipping Bill filed on ICEGATE; (d) Bill of Lading or Air Waybill; (e) Certificate of Origin (Non-Preferential or Preferential under India-UAE CEPA).",
            "3. Alcohol-Based Perfumes & Dangerous Goods Compliance: Alcohol-based perfumes containing ethyl alcohol are commonly classified under UN 1266 (Perfumery products, Class 3 Flammable Liquids) under IATA Dangerous Goods Regulations (air freight) and IMDG Code (sea freight). Exporters must provide a valid Material Safety Data Sheet (MSDS / SDS), UN-approved packaging where required, and dangerous goods declaration.",
            "4. Consistency Across Documents: Customs clearance requires strict consistency between the Commercial Invoice, Packing List, and Shipping Bill regarding quantity, currency, unit of measure, exporter/importer legal names, and HS classification.",
        ],
    },
    {
        "filename": "SAMPLE_UAE_Cosmetics_Perfume_Import_Compliance.pdf",
        "title": "UAE Dubai Municipality Montaji & MoIAT Import Rules for Perfumes [Sample Reference]",
        "department": "UAE Regulatory / Dubai Municipality",
        "category": "Destination Country Compliance",
        "official_url": "https://www.dm.gov.ae",
        "publication_date": "2026-02-10",
        "paragraphs": [
            "SAMPLE REGULATORY KNOWLEDGE DOCUMENT FOR DEMONSTRATION PURPOSES.",
            "1. Product Registration (Montaji): Cosmetics and perfumery products imported into Dubai / UAE for commercial sale generally require registration by the licensed UAE importer through the Dubai Municipality Montaji Consumer Products Safety portal prior to customs release, or conformity verification under MoIAT (UAE Ministry of Industry and Advanced Technology) standards.",
            "2. Bilingual Labeling Requirements: Retail perfume packaging entering the UAE must include mandatory English and Arabic information: product name, brand, full ingredient list, batch/lot number, country of origin ('Made in India'), net volume/weight, manufacturing/expiry or PAO details, storage instructions, and warnings for flammable alcohol content.",
            "3. Supporting Certificates: UAE importers frequently require a Certificate of Free Sale or Good Manufacturing Practice (GMP) certificate, ingredient/allergen conformity (IFRA declaration), and an attested Certificate of Origin. Under the India-UAE Comprehensive Economic Partnership Agreement (CEPA), eligible Indian-origin goods accompanied by a valid CEPA Certificate of Origin may qualify for preferential UAE customs tariffs, subject to Rules of Origin verification.",
        ],
    },
    {
        "filename": "SAMPLE_Indian_Export_Incentives_RoDTEP_DBK.pdf",
        "title": "Indian Government Export Incentive Schemes: RoDTEP, Duty Drawback, Advance Authorisation & EPCG [Sample Reference]",
        "department": "DGFT / CBIC",
        "category": "Government Export Incentives",
        "official_url": "https://www.dgft.gov.in/CP/?opt=rodtep",
        "publication_date": "2026-03-01",
        "paragraphs": [
            "SAMPLE REGULATORY KNOWLEDGE DOCUMENT FOR DEMONSTRATION PURPOSES.",
            "1. RoDTEP (Remission of Duties and Taxes on Exported Products): Administered by CBIC and DGFT, RoDTEP refunds embedded central, state, and local duties/taxes not refunded under other mechanisms. Exporters must make an explicit RoDTEP claim ('RODTEPY') in the Shipping Bill at the time of export on ICEGATE and hold a valid IEC. Exact HS-level rates and caps must be verified directly from the official DGFT Appendix 4R schedule.",
            "2. Duty Drawback (DBK - Section 75 of Customs Act, 1962): Administered by CBIC, Duty Drawback rebates customs and central excise duties paid on inputs used in export manufacture. Exporters must select the correct Drawback Serial Number on the Shipping Bill and ensure they do not simultaneously claim conflicting schemes where prohibited.",
            "3. Advance Authorisation (DGFT): Allows duty-free import of physical inputs required for manufacturing export products, subject to Standard Input Output Norms (SION) or ad-hoc norms and a mandatory export obligation.",
            "4. EPCG (Export Promotion Capital Goods): Allows import of capital goods for pre-production, production, and post-production at zero customs duty, subject to an export obligation equivalent to 6 times the duties saved within 6 years. Verify scheme exclusions carefully before filing.",
        ],
    },
    {
        "filename": "SAMPLE_India_UAE_CEPA_Origin_Guide.pdf",
        "title": "India-UAE CEPA Preferential Certificate of Origin Guidelines [Sample Reference]",
        "department": "Ministry of Commerce / DGFT",
        "category": "Preferential Trade Agreements",
        "official_url": "https://coo.dgft.gov.in",
        "publication_date": "2026-01-20",
        "paragraphs": [
            "SAMPLE REGULATORY KNOWLEDGE DOCUMENT FOR DEMONSTRATION PURPOSES.",
            "1. India-UAE CEPA Overview: The Comprehensive Economic Partnership Agreement between India and the United Arab Emirates provides preferential tariff access for qualifying originating products exported from India to the UAE.",
            "2. Issuance Process: Exporters apply electronically via the DGFT Common Digital Platform for Issuance of Certificate of Origin (coo.dgft.gov.in) using valid IEC credentials, Commercial Invoice, Packing List, and cost/origin declaration showing satisfaction of Rules of Origin (change in tariff classification and regional value content criteria).",
            "3. Verification: Invoice numbers, product descriptions, HS codes, and quantities on the Certificate of Origin must match the Commercial Invoice and Packing List exactly to avoid rejection by UAE Customs.",
        ],
    },
]


def _write_kb_pdf(path: Path, title: str, meta: str, paragraphs: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"<b>{title}</b>", styles["Title"]),
        Paragraph(meta, styles["Normal"]),
        Spacer(1, 10),
    ]
    for p in paragraphs:
        story.append(Paragraph(p, styles["Normal"]))
        story.append(Spacer(1, 8))
    doc.build(story)
    return path


def seed_initial_data(db: Session) -> None:
    """
    Idempotently seed destinations, compliance rules, incentive schemes,
    sample knowledge base PDFs, regulatory sources, and the Indian Perfume -> UAE
    demonstration workspace.
    """
    # 1. Default Demo User
    user = db.query(User).filter(User.email == "demo.exporter@exportiq.local").first()
    if not user:
        user = User(
            email="demo.exporter@exportiq.local",
            full_name="Aarav Mehta (Demo Exporter)",
            company_name="AromaCraft Exports Pvt. Ltd.",
            role="exporter",
        )
        db.add(user)
        db.flush()

    # 2. Destinations
    destinations = [
        ("AE", "United Arab Emirates", "Middle East / GCC", "Federal Authority for Identity, Citizenship, Customs & Port Security / Dubai Municipality (Montaji)", "India-UAE CEPA partner; cosmetics & perfumes require Montaji registration and bilingual Arabic/English labels."),
        ("US", "United States", "North America", "US CBP / FDA", "Cosmetics subject to MoCRA facility & product listing requirements."),
        ("GB", "United Kingdom", "Europe", "HMRC / OPSS", "UK cosmetics require Responsible Person and SCPN notification."),
        ("DE", "Germany", "European Union", "German Customs (Zoll) / EU CPNP", "EU cosmetics require CPNP registration and EU Responsible Person."),
        ("SG", "Singapore", "ASEAN", "Singapore Customs / HSA", "Cosmetics require HSA notification prior to import."),
    ]
    for code, name, region, auth, notes in destinations:
        if not db.query(ExportDestination).filter(ExportDestination.country_code == code).first():
            db.add(ExportDestination(country_code=code, country_name=name, region=region, regulatory_authority=auth, notes=notes))

    # 3. Deterministic Compliance Requirements
    comp_rules = [
        {
            "rule_code": "IND-IEC-ICEGATE-01",
            "product_category": "All",
            "hs_prefix": None,
            "origin_country": "India",
            "destination_country": "All",
            "requirement_title": "Active DGFT IEC & ICEGATE Shipping Bill Filing",
            "explanation": "Exporters from India must hold an active Importer-Exporter Code (IEC), register their AD Code, and file an electronic Shipping Bill on ICEGATE before Let Export Order (LEO).",
            "source_title": "DGFT Foreign Trade Policy & CBIC ICEGATE",
            "source_url": "https://www.dgft.gov.in",
            "conditions": "Mandatory for all commercial merchandise exports from India.",
            "verification_note": "Verify active IEC status on dgft.gov.in and AD Code registration at the export port.",
        },
        {
            "rule_code": "IND-DOC-INV-PL-02",
            "product_category": "All",
            "hs_prefix": None,
            "origin_country": "India",
            "destination_country": "All",
            "requirement_title": "Commercial Invoice & Packing List Consistency",
            "explanation": "Commercial Invoice and Packing List must match in exporter/importer details, invoice reference, product description, quantity, unit of measure, currency, and HS classification.",
            "source_title": "CBIC Export Customs Documentation Guidelines",
            "source_url": "https://www.icegate.gov.in",
            "conditions": "Applies to every export consignment.",
            "verification_note": "Run ExportIQ Risk & Error Detection after uploading both PDFs.",
        },
        {
            "rule_code": "IND-HS-CLASS-03",
            "product_category": "All",
            "hs_prefix": None,
            "origin_country": "India",
            "destination_country": "All",
            "requirement_title": "8-Digit ITC-HS Classification Verification",
            "explanation": "Accurate 8-digit ITC-HS code determines export policy conditions, destination duties, and eligibility for RoDTEP / Duty Drawback.",
            "source_title": "DGFT ITC(HS) Export Classification Schedule",
            "source_url": "https://www.dgft.gov.in",
            "conditions": "Perfumes typically fall under Heading 3303 (e.g., 33030040 / 33030050).",
            "verification_note": "Confirm exact 8-digit HS code with CHA before Shipping Bill filing.",
        },
        {
            "rule_code": "UAE-MONTAJI-COSM-04",
            "product_category": "Cosmetics & Perfumery",
            "hs_prefix": "3303",
            "origin_country": "India",
            "destination_country": "United Arab Emirates",
            "requirement_title": "UAE Dubai Municipality Montaji Registration & Bilingual Labeling",
            "explanation": "Perfumes and cosmetic products imported into Dubai/UAE require product registration on the Dubai Municipality Montaji system by the UAE importer and Arabic/English product labeling.",
            "source_title": "Dubai Municipality Consumer Products Safety / MoIAT UAE",
            "source_url": "https://www.dm.gov.ae",
            "conditions": "Applies to commercial cosmetic and perfume shipments entering UAE consumer markets.",
            "verification_note": "Confirm with the UAE importer that Montaji product registration and Arabic labels are approved before dispatch.",
        },
        {
            "rule_code": "IATA-MSDS-FLAM-05",
            "product_category": "Cosmetics & Perfumery",
            "hs_prefix": "3303",
            "origin_country": "India",
            "destination_country": "All",
            "requirement_title": "Alcohol-Based Perfume MSDS & Class 3 Dangerous Goods Check",
            "explanation": "Alcohol-based perfumes are generally regulated as UN 1266 (Class 3 Flammable Liquids) for air (IATA DGR) and sea (IMDG) transport, requiring an up-to-date 16-section MSDS/SDS.",
            "source_title": "IATA Dangerous Goods Regulations / IMDG Code",
            "source_url": "https://www.iata.org",
            "conditions": "Required if flash point and alcohol concentration fall under Class 3 thresholds.",
            "verification_note": "Submit MSDS to freight forwarder/carrier to confirm UN 1266 packaging and DG declaration requirements.",
        },
        {
            "rule_code": "IND-UAE-CEPA-COO-06",
            "product_category": "All",
            "hs_prefix": None,
            "origin_country": "India",
            "destination_country": "United Arab Emirates",
            "requirement_title": "India-UAE CEPA Certificate of Origin Eligibility Check",
            "explanation": "Qualifying Indian-origin products exported to the UAE may benefit from preferential customs duty under India-UAE CEPA if accompanied by an official CEPA Certificate of Origin.",
            "source_title": "DGFT Common Digital Platform for Certificate of Origin",
            "source_url": "https://coo.dgft.gov.in",
            "conditions": "Product must satisfy India-UAE CEPA Rules of Origin criteria.",
            "verification_note": "Verify HS-specific CEPA tariff schedule and Rules of Origin before applying on coo.dgft.gov.in.",
        },
    ]
    for cr in comp_rules:
        if not db.query(ComplianceRequirement).filter(ComplianceRequirement.rule_code == cr["rule_code"]).first():
            db.add(ComplianceRequirement(**cr, is_sample=True))

    # 4. Government Incentive Schemes + Conditions
    schemes_seed = [
        {
            "scheme_code": "RODTEP",
            "scheme_name": "RoDTEP (Remission of Duties and Taxes on Exported Products)",
            "administering_body": "DGFT & CBIC (Ministry of Commerce / Finance)",
            "summary": "Refunds embedded central, state, and local taxes/duties on exported goods via transferable e-scrips, claimed on the Shipping Bill.",
            "official_source_title": "DGFT RoDTEP Scheme & Appendix 4R",
            "official_source_url": "https://www.dgft.gov.in/CP/?opt=rodtep",
            "disclaimer": "ExportIQ does NOT calculate or fabricate RoDTEP percentage rates. Verify exact HS-level rate and cap in official DGFT Appendix 4R.",
            "conditions": [
                ("origin_india", "Export Originating from India", "origin_country == India", "origin_country", "Goods must be manufactured/exported from India.", True),
                ("hs_code_available", "8-Digit ITC-HS Code Available", "hs_code present", "hs_code", "Required to look up Appendix 4R RoDTEP eligibility and cap.", True),
                ("shipping_bill_declaration", "Shipping Bill RODTEPY Claim", "shipping_bill uploaded", "shipping_bill", "Exporters must declare 'RODTEPY' on the Shipping Bill at filing.", True),
                ("non_overlapping_benefit", "No Excluded Overlapping Scheme", "manual_check", None, "Ensure export is not under excluded categories (e.g., certain Advance Authorisation/EOU exports unless notified).", False),
            ],
        },
        {
            "scheme_code": "DBK",
            "scheme_name": "Duty Drawback (Section 75, Customs Act)",
            "administering_body": "CBIC (Central Board of Indirect Taxes and Customs)",
            "summary": "Rebates customs and central excise duties suffered on imported/excisable inputs used in exported products via All Industry Rate (AIR) or Brand Rate.",
            "official_source_title": "CBIC Duty Drawback Schedule",
            "official_source_url": "https://www.cbic.gov.in",
            "disclaimer": "Verify exact Drawback Serial Number and AIR rate on official CBIC notifications. No rates are fabricated here.",
            "conditions": [
                ("origin_india", "Export Originating from India", "origin_country == India", "origin_country", "Goods must be physically exported out of India.", True),
                ("hs_code_available", "ITC-HS / Drawback Schedule Code", "hs_code present", "hs_code", "Needed to map product to CBIC Drawback Schedule.", True),
                ("commercial_invoice_present", "Commercial Invoice & FOB Value", "invoice present", "declared_value", "FOB value establishes the base for Drawback assessment.", True),
                ("shipping_bill_declaration", "Shipping Bill Drawback Declaration", "shipping_bill uploaded", "shipping_bill", "Claimed directly on the ICEGATE Shipping Bill.", True),
            ],
        },
        {
            "scheme_code": "ADV_AUTH",
            "scheme_name": "Advance Authorisation Scheme",
            "administering_body": "DGFT (Directorate General of Foreign Trade)",
            "summary": "Allows duty-free import of physical inputs incorporated into exported products (e.g., imported fragrance concentrates, specialty glass bottles) subject to export obligation.",
            "official_source_title": "DGFT Foreign Trade Policy — Chapter 4",
            "official_source_url": "https://www.dgft.gov.in",
            "disclaimer": "Requires pre-export DGFT licence and SION / ad-hoc norm approval; verify exclusions with RoDTEP/DBK.",
            "conditions": [
                ("origin_india", "Indian Exporter Eligibility", "origin_country == India", "origin_country", "Exporter must operate from India with valid IEC.", True),
                ("imported_inputs_used", "Imported Inputs & SION Linkage", "imported_inputs", "exporter_type", "Requires Bill of Materials / SION norms showing imported inputs used in export product.", True),
                ("iec_and_rcmc", "Valid IEC & Export Obligation Tracking", "iec_rcmc", None, "Requires DGFT authorization prior to duty-free input import.", True),
            ],
        },
        {
            "scheme_code": "EPCG",
            "scheme_name": "EPCG (Export Promotion Capital Goods Scheme)",
            "administering_body": "DGFT (Directorate General of Foreign Trade)",
            "summary": "Permits zero-duty import of capital goods/machinery for export manufacturing, subject to a 6x duty-saved Export Obligation over 6 years.",
            "official_source_title": "DGFT Foreign Trade Policy — Chapter 5",
            "official_source_url": "https://www.dgft.gov.in",
            "disclaimer": "Applicable only when importing capital equipment; verify Export Obligation terms on official DGFT portal.",
            "conditions": [
                ("origin_india", "Indian Manufacturer / Supporting Exporter", "origin_country == India", "origin_country", "Available to Indian manufacturer/merchant exporters tied to supporting manufacturers.", True),
                ("capital_goods_import", "Capital Goods Import Requirement", "capital_goods", None, "Applies only if importing manufacturing/packaging machinery.", True),
                ("iec_and_rcmc", "DGFT EPCG Authorisation & Bank Guarantee", "iec_rcmc", None, "Requires prior EPCG authorisation and Export Obligation fulfillment.", True),
            ],
        },
    ]

    for sc in schemes_seed:
        scheme_row = db.query(IncentiveScheme).filter(IncentiveScheme.scheme_code == sc["scheme_code"]).first()
        if not scheme_row:
            scheme_row = IncentiveScheme(
                scheme_code=sc["scheme_code"],
                scheme_name=sc["scheme_name"],
                administering_body=sc["administering_body"],
                summary=sc["summary"],
                official_source_title=sc["official_source_title"],
                official_source_url=sc["official_source_url"],
                disclaimer=sc["disclaimer"],
                is_active=True,
                is_sample=True,
            )
            db.add(scheme_row)
            db.flush()
            for key, label, expr, req_field, desc, mand in sc["conditions"]:
                db.add(
                    EligibilityCondition(
                        scheme_id=scheme_row.id,
                        condition_key=key,
                        condition_label=label,
                        rule_expression=expr,
                        required_field=req_field,
                        description=desc,
                        is_mandatory=mand,
                    )
                )

    # 5. Knowledge Base PDFs & RAG Ingestion
    if db.query(KnowledgeChunk).count() == 0:
        for kb in SAMPLE_KB_DOCS:
            pdf_path = KNOWLEDGE_BASE_DIR / kb["filename"]
            _write_kb_pdf(
                pdf_path,
                kb["title"],
                f"Department: {kb['department']} | Category: {kb['category']} | Official Ref: {kb['official_url']}",
                kb["paragraphs"],
            )
            try:
                ingest_pdf_to_knowledge_base(
                    db,
                    pdf_path=pdf_path,
                    title=kb["title"],
                    department=kb["department"],
                    category=kb["category"],
                    official_url=kb["official_url"],
                    publication_date=kb["publication_date"],
                    is_sample=True,
                )
            except Exception as exc:
                logger.warning("Failed seeding KB PDF %s: %s", kb["filename"], exc)

    # 6. Regulatory Update Monitor Sources & Sample Snapshot/Alert
    if db.query(RegulatorySource).count() == 0:
        now = datetime.now(timezone.utc)
        sources_seed = [
            {
                "title": "DGFT Public Notices & RoDTEP Portal",
                "url": "https://www.dgft.gov.in/CP/?opt=public-notice",
                "department": "DGFT",
                "category": "Government Export Incentive Portals",
                "country_scope": "India",
                "check_status": "Baseline Snapshot Recorded (Sample)",
                "snapshot_v1": "DGFT RoDTEP Appendix 4R baseline reference for Chapter 33 cosmetics and perfumery exports. Exporters must declare RODTEPY on Shipping Bill.",
                "snapshot_v2": "DGFT RoDTEP Appendix 4R updated reference: verify Chapter 33 HS 33030040 schedule validity and Shipping Bill RODTEPY declaration compliance before filing.",
                "alert_title": "Sample Alert: DGFT RoDTEP Appendix 4R Verification Notice (Demo)",
                "alert_summary": "Sample snapshot comparison detected updated verification note for Chapter 33 HS 33030040 Shipping Bill declarations.",
                "topics": ["RoDTEP & Export Incentives", "Customs & ICEGATE Filing"],
            },
            {
                "title": "CBIC Customs Tariff & Drawback Notifications",
                "url": "https://www.cbic.gov.in",
                "department": "CBIC",
                "category": "CBIC",
                "country_scope": "India",
                "check_status": "Baseline Snapshot Recorded (Sample)",
                "snapshot_v1": "CBIC Duty Drawback Section 75 guidelines for Indian exports via ICEGATE Shipping Bill.",
                "snapshot_v2": None,
                "alert_title": None,
                "alert_summary": None,
                "topics": [],
            },
            {
                "title": "Dubai Municipality Montaji Cosmetics & Perfumery Portal",
                "url": "https://www.dm.gov.ae",
                "department": "Dubai Municipality",
                "category": "Destination-Country Regulatory Sources",
                "country_scope": "United Arab Emirates",
                "check_status": "Baseline Snapshot Recorded (Sample)",
                "snapshot_v1": "Dubai Municipality Consumer Products Safety (Montaji) registration mandatory for imported perfumes and cosmetics with Arabic/English bilingual label.",
                "snapshot_v2": None,
                "alert_title": None,
                "alert_summary": None,
                "topics": [],
            },
            {
                "title": "DGFT Common Digital Platform — India-UAE CEPA CoO",
                "url": "https://coo.dgft.gov.in",
                "department": "DGFT",
                "category": "DGFT",
                "country_scope": "India -> UAE",
                "check_status": "Baseline Snapshot Recorded (Sample)",
                "snapshot_v1": "Electronic issuance of Preferential Certificate of Origin under India-UAE CEPA via coo.dgft.gov.in.",
                "snapshot_v2": None,
                "alert_title": None,
                "alert_summary": None,
                "topics": [],
            },
        ]
        for s in sources_seed:
            src = RegulatorySource(
                title=s["title"],
                url=s["url"],
                department=s["department"],
                category=s["category"],
                country_scope=s["country_scope"],
                check_status=s["check_status"],
                last_checked_at=now,
                is_active=True,
                is_sample=True,
            )
            db.add(src)
            db.flush()
            db.add(
                RegulatoryDocumentVersion(
                    source_id=src.id,
                    content_hash=f"sample-v1-{src.id}",
                    content_text=s["snapshot_v1"],
                    retrieved_at=now,
                    change_summary="Initial sample baseline snapshot.",
                )
            )
            if s["snapshot_v2"]:
                db.add(
                    RegulatoryDocumentVersion(
                        source_id=src.id,
                        content_hash=f"sample-v2-{src.id}",
                        content_text=s["snapshot_v2"],
                        retrieved_at=now,
                        change_summary="1 line(s) updated in sample regulatory snapshot",
                    )
                )
                db.add(
                    RegulatoryAlert(
                        source_id=src.id,
                        title=s["alert_title"],
                        alert_date=now,
                        change_summary=s["alert_summary"],
                        affected_topics=s["topics"],
                        severity="Medium",
                        previous_excerpt=s["snapshot_v1"],
                        new_excerpt=s["snapshot_v2"],
                        is_sample=True,
                    )
                )

    # 7. Sample Demonstration Workspace: Indian Perfume Exporter -> UAE Importer
    demo_project = db.query(ExportProject).filter(ExportProject.is_sample_demo.is_(True)).first()
    if not demo_project:
        sample_pdfs = ensure_sample_export_pdfs()
        demo_project = ExportProject(
            user_id=user.id,
            title="Perfume Export: India -> UAE (Sample Demo)",
            product_name="Eau de Parfum Floral Essence 100ml",
            origin_country="India",
            destination_country="United Arab Emirates",
            hs_code="33030040",
            hs_verification_status="Candidate Match — Confirm 8-Digit ITC-HS",
            product_category="Cosmetics & Perfumery",
            declared_value=4500.0,
            currency="USD",
            quantity=100.0,
            unit="Units",
            exporter_type="Manufacturer Exporter",
            is_sample_demo=True,
            status="Active (Sample Demo)",
        )
        db.add(demo_project)
        db.flush()

        db.add(
            Product(
                project_id=demo_project.id,
                name="Eau de Parfum Floral Essence 100ml",
                description="Alcohol-based fine fragrance bottled in 100ml glass flacons",
                hs_code="33030040",
                category="Cosmetics & Perfumery",
                unit="Units",
                quantity=100.0,
                unit_price=45.0,
                total_value=4500.0,
                currency="USD",
            )
        )

        proj_upload_dir = UPLOAD_DIR / f"project_{demo_project.id}"
        proj_upload_dir.mkdir(parents=True, exist_ok=True)

        for doc_hint, src_path in [
            ("Commercial Invoice", sample_pdfs["commercial_invoice"]),
            ("Packing List", sample_pdfs["packing_list"]),
        ]:
            dest_path = proj_upload_dir / src_path.name
            shutil.copy2(src_path, dest_path)

            raw_text, page_count, method, ocr_used, err = extract_pdf_text(dest_path)
            detected_type = classify_document(raw_text, src_path.name, doc_hint)
            fields = extract_structured_fields(raw_text, detected_type, use_ai_assist=False)

            doc_row = Document(
                project_id=demo_project.id,
                doc_type=detected_type,
                filename=src_path.name,
                original_filename=src_path.name,
                file_path=str(dest_path),
                file_size_bytes=dest_path.stat().st_size,
                mime_type="application/pdf",
                extraction_method=method,
                ocr_used=ocr_used,
                processing_status="processed" if not err else "warning",
                raw_text=raw_text,
                page_count=page_count,
                error_message=err,
                is_sample=True,
            )
            db.add(doc_row)
            db.flush()

            db.add(
                ExtractedField(
                    document_id=doc_row.id,
                    project_id=demo_project.id,
                    exporter_name=fields.exporter_name,
                    importer_name=fields.importer_name,
                    invoice_number=fields.invoice_number,
                    invoice_date=fields.invoice_date,
                    product_description=fields.product_description,
                    quantity=fields.quantity,
                    unit=fields.unit,
                    declared_value=fields.declared_value,
                    currency=fields.currency,
                    country_of_origin=fields.country_of_origin,
                    destination_country=fields.destination_country,
                    hs_code=fields.hs_code,
                    missing_fields=fields.missing_fields,
                    confidence_notes=fields.confidence_notes,
                    raw_structured_json=fields.model_dump(),
                )
            )

        db.commit()
        run_risk_rule_engine(db, demo_project)
        evaluate_project_compliance(db, demo_project)
    else:
        db.commit()
