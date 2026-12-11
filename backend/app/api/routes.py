from __future__ import annotations

import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.copilot import ask_export_copilot
from app.compliance.engine import evaluate_project_compliance, suggest_hs_codes
from app.core.config import UPLOAD_DIR, get_settings
from app.database.session import get_db, get_db_status
from app.documents.extractor import classify_document, extract_structured_fields
from app.documents.processor import extract_pdf_text
from app.incentives.engine import evaluate_incentives_for_project
from app.models.models import (
    ChatMessage,
    ChatSession,
    ComplianceResult,
    Document,
    ExportDestination,
    ExportProject,
    ExtractedField,
    GeneratedReport,
    KnowledgeChunk,
    Product,
    RegulatoryAlert,
    RegulatoryDocumentVersion,
    RegulatorySource,
    RiskFinding,
    VectorEmbedding,
)
from app.rag.pipeline import (
    backfill_missing_embeddings,
    ingest_knowledge_document,
    ingest_pdf_to_knowledge_base,
    retrieve_relevant_chunks,
)
from app.regulatory_monitor.monitor import record_source_snapshot, refresh_regulatory_source
from app.reports.generator import generate_export_intelligence_report
from app.risk_engine.engine import run_risk_rule_engine
from app.sample_helpers import load_sample_docs_into_project
from app.schemas.schemas import (
    ChatAskRequest,
    ChatAskResponse,
    ComplianceAnalysisResponse,
    ComplianceCheckRequest,
    DocumentResponse,
    ExtractedFieldsSchema,
    GeneratedReportResponse,
    IncentiveMatchResponse,
    KnowledgeIngestRequest,
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
    RegulatoryAlertResponse,
    RegulatorySourceCreate,
    RegulatorySourceResponse,
    RiskFindingResponse,
)

router = APIRouter(prefix="/api")


def _get_project_or_404(db: Session, project_id: int) -> ExportProject:
    project = db.query(ExportProject).filter(ExportProject.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail=f"Export workspace #{project_id} not found.")
    return project


def _validate_pdf_upload(file: UploadFile, content: bytes) -> None:
    settings = get_settings()
    filename = (file.filename or "").lower()
    if not filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF (.pdf) files are accepted.")
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )
    if not content[:5].startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Invalid file signature: file is not a valid PDF.")


def _serialize_document(doc: Document) -> Dict[str, Any]:
    ef = doc.extracted_field
    ef_payload = None
    if ef is not None:
        ef_payload = ExtractedFieldsSchema(
            exporter_name=ef.exporter_name,
            importer_name=ef.importer_name,
            invoice_number=ef.invoice_number,
            invoice_date=ef.invoice_date,
            product_description=ef.product_description,
            quantity=ef.quantity,
            unit=ef.unit,
            declared_value=ef.declared_value,
            currency=ef.currency,
            country_of_origin=ef.country_of_origin,
            destination_country=ef.destination_country,
            hs_code=ef.hs_code,
            missing_fields=ef.missing_fields or [],
            confidence_notes=ef.confidence_notes,
        )
    return {
        "id": doc.id,
        "project_id": doc.project_id,
        "doc_type": doc.doc_type,
        "filename": doc.filename,
        "original_filename": doc.original_filename,
        "file_size_bytes": doc.file_size_bytes,
        "mime_type": doc.mime_type,
        "extraction_method": doc.extraction_method,
        "ocr_used": doc.ocr_used,
        "processing_status": doc.processing_status,
        "page_count": doc.page_count,
        "raw_text": doc.raw_text,
        "error_message": doc.error_message,
        "is_sample": doc.is_sample,
        "created_at": doc.created_at,
        "extracted_fields": ef_payload,
    }


# -------------------- Health & Settings --------------------
@router.get("/health")
def health_check():
    settings = get_settings()
    db_status = get_db_status()
    return {
        "status": "ok" if db_status.get("connected") else "degraded",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database": db_status,
        "gemini_configured": settings.gemini_configured,
        "gemini_chat_model": settings.GEMINI_CHAT_MODEL,
        "gemini_embedding_model": settings.GEMINI_EMBEDDING_MODEL,
    }


@router.get("/settings/status")
def settings_status(db: Session = Depends(get_db)):
    settings = get_settings()
    db_status = get_db_status()
    chunk_count = db.query(KnowledgeChunk).count() if db_status.get("connected") else 0
    emb_count = db.query(VectorEmbedding).count() if db_status.get("connected") else 0
    return {
        "environment": settings.APP_ENV,
        "database": db_status,
        "gemini_configured": settings.gemini_configured,
        "gemini_chat_model": settings.GEMINI_CHAT_MODEL,
        "gemini_embedding_model": settings.GEMINI_EMBEDDING_MODEL,
        "max_upload_size_mb": settings.MAX_UPLOAD_SIZE_MB,
        "knowledge_chunks": chunk_count,
        "vector_embeddings": emb_count,
        "pgvector_install_instructions": None
        if db_status.get("pgvector_enabled")
        else [
            "pgvector extension is not currently installed in local PostgreSQL.",
            "Option A (Docker Compose): Run `docker compose up --build` which uses `pgvector/pgvector:pg17` with pgvector preinstalled.",
            "Option B (Windows PostgreSQL 18): Install/compile pgvector for PostgreSQL 18 x64, copy vector.dll to C:\\Program Files\\PostgreSQL\\18\\lib\\ and vector.control + vector--*.sql to C:\\Program Files\\PostgreSQL\\18\\share\\extension\\, then run `CREATE EXTENSION IF NOT EXISTS vector;` in the `exportiq` database.",
        ],
    }


@router.get("/destinations")
def list_destinations(db: Session = Depends(get_db)):
    return db.query(ExportDestination).order_by(ExportDestination.country_name.asc()).all()


# -------------------- Dashboard --------------------
@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db)):
    projects = db.query(ExportProject).order_by(ExportProject.updated_at.desc()).all()
    docs = db.query(Document).order_by(Document.created_at.desc()).all()
    risks = db.query(RiskFinding).order_by(RiskFinding.detected_at.desc()).all()
    comp_count = db.query(ComplianceResult).count()
    alerts = db.query(RegulatoryAlert).order_by(RegulatoryAlert.alert_date.desc()).limit(6).all()
    reports = db.query(GeneratedReport).order_by(GeneratedReport.generated_at.desc()).limit(6).all()

    # Calculate genuine potential incentive matches across projects
    potential_incentive_matches = 0
    for proj in projects[:10]:
        evals = evaluate_incentives_for_project(db, proj)
        potential_incentive_matches += sum(
            1 for item in evals if "Not Applicable" not in item["overall_status"]
        )

    # Risk breakdown by severity for chart
    severity_counts = {"High": 0, "Medium": 0, "Low": 0}
    for r in risks:
        if r.severity in severity_counts:
            severity_counts[r.severity] += 1

    # Recent real activity feed
    activity: List[Dict[str, Any]] = []
    for d in docs[:5]:
        activity.append(
            {
                "type": "document",
                "title": f"Processed {d.doc_type}: {d.original_filename}",
                "detail": f"Method: {'PaddleOCR' if d.ocr_used else 'PyMuPDF'} | Status: {d.processing_status}",
                "timestamp": d.created_at,
                "is_sample": d.is_sample,
            }
        )
    for r in risks[:5]:
        activity.append(
            {
                "type": "risk",
                "title": f"[{r.severity}] {r.risk_title}",
                "detail": r.affected_document,
                "timestamp": r.detected_at,
                "is_sample": False,
            }
        )
    for rep in reports[:4]:
        activity.append(
            {
                "type": "report",
                "title": rep.report_title,
                "detail": "Export Intelligence PDF generated",
                "timestamp": rep.generated_at,
                "is_sample": False,
            }
        )
    activity.sort(key=lambda x: x["timestamp"], reverse=True)

    return {
        "metrics": {
            "total_workspaces": len(projects),
            "sample_workspaces": sum(1 for p in projects if p.is_sample_demo),
            "documents_processed": len(docs),
            "detected_issues": len(risks),
            "high_severity_issues": severity_counts["High"],
            "compliance_checks_performed": comp_count,
            "potential_incentive_matches": potential_incentive_matches,
            "regulatory_alerts": db.query(RegulatoryAlert).count(),
        },
        "risk_breakdown": [
            {"severity": "High", "count": severity_counts["High"]},
            {"severity": "Medium", "count": severity_counts["Medium"]},
            {"severity": "Low", "count": severity_counts["Low"]},
        ],
        "recent_projects": [ProjectResponse.model_validate(p).model_dump() for p in projects[:10]],
        "recent_reports": [GeneratedReportResponse.model_validate(rep).model_dump() for rep in reports],
        "recent_alerts": [
            {
                "id": a.id,
                "title": a.title,
                "severity": a.severity,
                "alert_date": a.alert_date,
                "affected_topics": a.affected_topics,
                "is_sample": a.is_sample,
            }
            for a in alerts
        ],
        "recent_activity": activity[:10],
    }


# -------------------- Export Workspaces / Projects --------------------
@router.get("/projects", response_model=List[ProjectResponse])
def list_projects(
    search: Optional[str] = Query(default=None),
    destination: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(ExportProject)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            (ExportProject.title.ilike(term))
            | (ExportProject.product_name.ilike(term))
            | (ExportProject.hs_code.ilike(term))
        )
    if destination:
        q = q.filter(ExportProject.destination_country.ilike(f"%{destination.strip()}%"))
    return q.order_by(ExportProject.updated_at.desc()).all()


@router.post("/projects", response_model=ProjectResponse)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    title = payload.title or f"{payload.product_name}: {payload.origin_country} -> {payload.destination_country}"
    suggestions = suggest_hs_codes(payload.product_name, payload.hs_code)
    hs_code = payload.hs_code or (
        suggestions[0]["hs_code"] if suggestions and suggestions[0]["hs_code"] != "Unclassified" else None
    )
    hs_status = (
        "User Provided — Verify 8-Digit ITC-HS"
        if payload.hs_code
        else ("Candidate Match — Verification Required" if hs_code else "Unclassified — Lookup Required")
    )
    category = payload.product_category
    if not category and any(
        k in payload.product_name.lower() for k in ["perfume", "fragrance", "cosmetic", "eau de"]
    ):
        category = "Cosmetics & Perfumery"

    project = ExportProject(
        title=title,
        product_name=payload.product_name,
        origin_country=payload.origin_country,
        destination_country=payload.destination_country,
        hs_code=hs_code,
        hs_verification_status=hs_status,
        product_category=category or "General Merchandise",
        declared_value=payload.declared_value,
        currency=payload.currency,
        quantity=payload.quantity,
        unit=payload.unit,
        exporter_type=payload.exporter_type,
        is_sample_demo=False,
        status="Active",
    )
    db.add(project)
    db.flush()

    db.add(
        Product(
            project_id=project.id,
            name=payload.product_name,
            hs_code=hs_code,
            category=category or "General Merchandise",
            unit=payload.unit,
            quantity=payload.quantity,
            total_value=payload.declared_value,
            currency=payload.currency,
        )
    )
    db.commit()
    db.refresh(project)

    # Immediately run initial compliance analysis for seamless workflow
    evaluate_project_compliance(db, project)
    return project


@router.get("/projects/{project_id}", response_model=ProjectResponse)
def get_project(project_id: int, db: Session = Depends(get_db)):
    return _get_project_or_404(db, project_id)


@router.patch("/projects/{project_id}", response_model=ProjectResponse)
def update_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(project, field, val)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/projects/{project_id}")
def delete_project(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    proj_dir = UPLOAD_DIR / f"project_{project.id}"
    db.delete(project)
    db.commit()
    if proj_dir.exists():
        shutil.rmtree(proj_dir, ignore_errors=True)
    return {"deleted": True, "project_id": project_id}


@router.post("/projects/{project_id}/load-sample-docs")
def load_sample_docs(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    docs = load_sample_docs_into_project(db, project)
    risks = run_risk_rule_engine(db, project)
    return {
        "documents": [_serialize_document(d) for d in docs],
        "risks_detected": len(risks),
    }


# -------------------- Module 2: Document Intelligence --------------------
@router.get("/projects/{project_id}/documents", response_model=List[DocumentResponse])
def list_project_documents(project_id: int, db: Session = Depends(get_db)):
    _get_project_or_404(db, project_id)
    docs = db.query(Document).filter(Document.project_id == project_id).order_by(Document.id.asc()).all()
    return [_serialize_document(d) for d in docs]


@router.post("/projects/{project_id}/documents/upload", response_model=DocumentResponse)
async def upload_document(
    project_id: int,
    file: UploadFile = File(...),
    doc_type: str = Form(default="Auto-Detect"),
    force_ocr: bool = Form(default=False),
    db: Session = Depends(get_db),
):
    project = _get_project_or_404(db, project_id)
    content = await file.read()
    _validate_pdf_upload(file, content)

    proj_dir = UPLOAD_DIR / f"project_{project.id}"
    proj_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex[:12]}_{Path(file.filename or 'document.pdf').name}"
    dest_path = proj_dir / safe_name
    dest_path.write_bytes(content)

    raw_text, page_count, method, ocr_used, err = extract_pdf_text(dest_path, force_ocr=force_ocr)
    detected_type = classify_document(raw_text, file.filename or safe_name, doc_type)
    fields = extract_structured_fields(raw_text, detected_type, use_ai_assist=True)

    doc_row = Document(
        project_id=project.id,
        doc_type=detected_type,
        filename=safe_name,
        original_filename=file.filename or safe_name,
        file_path=str(dest_path),
        file_size_bytes=len(content),
        mime_type="application/pdf",
        extraction_method=method,
        ocr_used=ocr_used,
        processing_status="processed" if not err else ("warning" if raw_text else "error"),
        raw_text=raw_text,
        page_count=page_count,
        error_message=err,
        is_sample=False,
    )
    db.add(doc_row)
    db.flush()

    ef_row = ExtractedField(
        document_id=doc_row.id,
        project_id=project.id,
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
    db.add(ef_row)
    db.commit()
    db.refresh(doc_row)

    # Automatically re-run deterministic Rule Engine & Compliance check
    run_risk_rule_engine(db, project)
    evaluate_project_compliance(db, project)
    db.refresh(doc_row)
    return _serialize_document(doc_row)


# -------------------- Module 5: Risk & Error Detection --------------------
@router.get("/projects/{project_id}/risks", response_model=List[RiskFindingResponse])
def get_project_risks(project_id: int, db: Session = Depends(get_db)):
    _get_project_or_404(db, project_id)
    return db.query(RiskFinding).filter(RiskFinding.project_id == project_id).order_by(RiskFinding.id.asc()).all()


@router.post("/projects/{project_id}/risks/analyze", response_model=List[RiskFindingResponse])
def analyze_project_risks(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    return run_risk_rule_engine(db, project)


# -------------------- Module 3: Compliance Intelligence --------------------
@router.get("/projects/{project_id}/compliance", response_model=ComplianceAnalysisResponse)
def get_project_compliance(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    return evaluate_project_compliance(db, project)


@router.post("/projects/{project_id}/compliance/analyze", response_model=ComplianceAnalysisResponse)
def analyze_project_compliance(
    project_id: int,
    payload: ComplianceCheckRequest,
    db: Session = Depends(get_db),
):
    project = _get_project_or_404(db, project_id)
    return evaluate_project_compliance(
        db,
        project,
        override_product=payload.product_name,
        override_origin=payload.origin_country,
        override_destination=payload.destination_country,
        override_hs_code=payload.hs_code,
        override_category=payload.product_category,
    )


# -------------------- Module 4: Incentive Discovery --------------------
@router.get("/projects/{project_id}/incentives", response_model=List[IncentiveMatchResponse])
def get_project_incentives(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    return evaluate_incentives_for_project(db, project)


# -------------------- Module 1: AI Export Copilot --------------------
@router.post("/copilot/ask", response_model=ChatAskResponse)
def copilot_ask(payload: ChatAskRequest, db: Session = Depends(get_db)):
    if payload.project_id is not None:
        _get_project_or_404(db, payload.project_id)
    return ask_export_copilot(
        db,
        question=payload.question,
        project_id=payload.project_id,
        session_id=payload.session_id,
    )


@router.get("/copilot/sessions")
def list_copilot_sessions(project_id: Optional[int] = Query(default=None), db: Session = Depends(get_db)):
    q = db.query(ChatSession)
    if project_id is not None:
        q = q.filter(ChatSession.project_id == project_id)
    return q.order_by(ChatSession.updated_at.desc()).limit(25).all()


@router.get("/copilot/sessions/{session_id}/messages")
def get_session_messages(session_id: int, db: Session = Depends(get_db)):
    sess = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return {"session": sess, "messages": msgs}


# -------------------- RAG Knowledge Base --------------------
@router.get("/knowledge-base")
def list_knowledge_documents(db: Session = Depends(get_db)):
    rows = (
        db.query(
            KnowledgeChunk.document_title,
            KnowledgeChunk.department,
            KnowledgeChunk.category,
            KnowledgeChunk.official_url,
            KnowledgeChunk.publication_date,
            KnowledgeChunk.is_sample,
            func.count(KnowledgeChunk.id).label("chunk_count"),
            func.count(VectorEmbedding.id).label("embedded_count"),
            func.max(KnowledgeChunk.retrieval_date).label("last_indexed"),
        )
        .outerjoin(VectorEmbedding, VectorEmbedding.chunk_id == KnowledgeChunk.id)
        .group_by(
            KnowledgeChunk.document_title,
            KnowledgeChunk.department,
            KnowledgeChunk.category,
            KnowledgeChunk.official_url,
            KnowledgeChunk.publication_date,
            KnowledgeChunk.is_sample,
        )
        .order_by(func.max(KnowledgeChunk.retrieval_date).desc())
        .all()
    )
    return [
        {
            "document_title": r.document_title,
            "department": r.department,
            "category": r.category,
            "official_url": r.official_url,
            "publication_date": r.publication_date,
            "is_sample": r.is_sample,
            "chunk_count": r.chunk_count,
            "embedded_count": r.embedded_count,
            "last_indexed": r.last_indexed,
        }
        for r in rows
    ]


@router.post("/knowledge-base/ingest-text")
def ingest_kb_text(payload: KnowledgeIngestRequest, db: Session = Depends(get_db)):
    return ingest_knowledge_document(
        db,
        title=payload.title,
        content_text=payload.content_text,
        department=payload.department,
        category=payload.category,
        official_url=payload.official_url,
        publication_date=payload.publication_date,
        is_sample=payload.is_sample,
    )


@router.post("/knowledge-base/ingest-pdf")
async def ingest_kb_pdf(
    file: UploadFile = File(...),
    title: str = Form(...),
    department: str = Form(...),
    category: str = Form(...),
    official_url: Optional[str] = Form(default=None),
    publication_date: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
):
    content = await file.read()
    _validate_pdf_upload(file, content)
    kb_upload_dir = UPLOAD_DIR / "knowledge_pdfs"
    kb_upload_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = kb_upload_dir / f"{uuid.uuid4().hex[:10]}_{Path(file.filename or 'kb.pdf').name}"
    pdf_path.write_bytes(content)

    try:
        return ingest_pdf_to_knowledge_base(
            db,
            pdf_path=pdf_path,
            title=title,
            department=department,
            category=category,
            official_url=official_url,
            publication_date=publication_date,
            is_sample=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/knowledge-base/backfill-embeddings")
def backfill_kb_embeddings(db: Session = Depends(get_db)):
    return backfill_missing_embeddings(db)


@router.get("/knowledge-base/search")
def search_kb(q: str = Query(..., min_length=2), top_k: int = Query(default=5, ge=1, le=15), db: Session = Depends(get_db)):
    results, mode = retrieve_relevant_chunks(db, q, top_k=top_k)
    return {"query": q, "retrieval_mode": mode, "results": results}


# -------------------- Module 6: Regulatory Update Monitor --------------------
@router.get("/regulatory-monitor/sources", response_model=List[RegulatorySourceResponse])
def list_regulatory_sources(db: Session = Depends(get_db)):
    sources = db.query(RegulatorySource).order_by(RegulatorySource.id.asc()).all()
    out = []
    for src in sources:
        latest = (
            db.query(RegulatoryDocumentVersion)
            .filter(RegulatoryDocumentVersion.source_id == src.id)
            .order_by(RegulatoryDocumentVersion.retrieved_at.desc(), RegulatoryDocumentVersion.id.desc())
            .first()
        )
        ver_count = (
            db.query(RegulatoryDocumentVersion)
            .filter(RegulatoryDocumentVersion.source_id == src.id)
            .count()
        )
        out.append(
            {
                "id": src.id,
                "title": src.title,
                "url": src.url,
                "department": src.department,
                "category": src.category,
                "country_scope": src.country_scope,
                "check_status": src.check_status,
                "last_checked_at": src.last_checked_at,
                "last_error": src.last_error,
                "is_active": src.is_active,
                "is_sample": src.is_sample,
                "version_count": ver_count,
                "latest_hash": latest.content_hash if latest else None,
            }
        )
    return out


@router.post("/regulatory-monitor/sources")
def create_regulatory_source(payload: RegulatorySourceCreate, db: Session = Depends(get_db)):
    src = RegulatorySource(
        title=payload.title,
        url=payload.url,
        department=payload.department,
        category=payload.category,
        country_scope=payload.country_scope,
        check_status="Registered — Pending Check",
        is_active=True,
        is_sample=False,
    )
    db.add(src)
    db.commit()
    db.refresh(src)

    result: Dict[str, Any] = {"source_id": src.id, "status": src.check_status}
    if payload.initial_content:
        result = record_source_snapshot(db, src, payload.initial_content, is_sample=False)
    elif payload.url:
        result = refresh_regulatory_source(db, src)

    db.refresh(src)
    return {"source": src, "check_result": result}


@router.post("/regulatory-monitor/sources/{source_id}/refresh")
def refresh_source(source_id: int, db: Session = Depends(get_db)):
    src = db.query(RegulatorySource).filter(RegulatorySource.id == source_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Regulatory source not found.")
    return refresh_regulatory_source(db, src)


@router.post("/regulatory-monitor/sources/{source_id}/upload-snapshot")
async def upload_source_snapshot(
    source_id: int,
    file: Optional[UploadFile] = File(default=None),
    content_text: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
):
    src = db.query(RegulatorySource).filter(RegulatorySource.id == source_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Regulatory source not found.")

    extracted = ""
    if file is not None:
        raw_bytes = await file.read()
        _validate_pdf_upload(file, raw_bytes)
        reg_dir = UPLOAD_DIR / "regulatory_pdfs"
        reg_dir.mkdir(parents=True, exist_ok=True)
        pdf_path = reg_dir / f"src{src.id}_{uuid.uuid4().hex[:8]}_{Path(file.filename or 'reg.pdf').name}"
        pdf_path.write_bytes(raw_bytes)
        extracted, _, _, _, err = extract_pdf_text(pdf_path)
        if not extracted.strip():
            raise HTTPException(status_code=400, detail=err or "Could not extract text from uploaded regulatory PDF.")
    elif content_text:
        extracted = content_text
    else:
        raise HTTPException(status_code=400, detail="Provide either a regulatory PDF file or snapshot text.")

    return record_source_snapshot(db, src, extracted, is_sample=False)


@router.get("/regulatory-monitor/alerts", response_model=List[RegulatoryAlertResponse])
def list_regulatory_alerts(db: Session = Depends(get_db)):
    alerts = db.query(RegulatoryAlert).order_by(RegulatoryAlert.alert_date.desc()).all()
    out = []
    for al in alerts:
        out.append(
            {
                "id": al.id,
                "source_id": al.source_id,
                "source_title": al.source.title if al.source else None,
                "title": al.title,
                "alert_date": al.alert_date,
                "change_summary": al.change_summary,
                "affected_topics": al.affected_topics or [],
                "severity": al.severity,
                "previous_excerpt": al.previous_excerpt,
                "new_excerpt": al.new_excerpt,
                "is_sample": al.is_sample,
            }
        )
    return out


# -------------------- Export Intelligence Reports --------------------
@router.get("/reports", response_model=List[GeneratedReportResponse])
def list_reports(project_id: Optional[int] = Query(default=None), db: Session = Depends(get_db)):
    q = db.query(GeneratedReport)
    if project_id is not None:
        q = q.filter(GeneratedReport.project_id == project_id)
    return q.order_by(GeneratedReport.generated_at.desc()).all()


@router.post("/projects/{project_id}/reports/generate", response_model=GeneratedReportResponse)
def generate_report(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    return generate_export_intelligence_report(db, project)


@router.get("/reports/{report_id}/download")
def download_report(report_id: int, db: Session = Depends(get_db)):
    report = db.query(GeneratedReport).filter(GeneratedReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    path = Path(report.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Report PDF file not found on server.")
    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        filename=path.name,
    )
