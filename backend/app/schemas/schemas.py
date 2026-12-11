from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# -------------------- Workspace / Export Projects --------------------
class ProjectCreate(BaseModel):
    title: Optional[str] = None
    product_name: str = Field(..., min_length=1, max_length=255)
    origin_country: str = Field(default="India", min_length=2, max_length=128)
    destination_country: str = Field(..., min_length=2, max_length=128)
    hs_code: Optional[str] = Field(default=None, max_length=32)
    product_category: Optional[str] = Field(default=None, max_length=128)
    declared_value: Optional[float] = Field(default=None, ge=0)
    currency: Optional[str] = Field(default="USD", max_length=16)
    quantity: Optional[float] = Field(default=None, ge=0)
    unit: Optional[str] = Field(default=None, max_length=64)
    exporter_type: Optional[str] = Field(default="Merchant / Manufacturer Exporter", max_length=128)


class ProjectUpdate(BaseModel):
    title: Optional[str] = None
    product_name: Optional[str] = None
    origin_country: Optional[str] = None
    destination_country: Optional[str] = None
    hs_code: Optional[str] = None
    hs_verification_status: Optional[str] = None
    product_category: Optional[str] = None
    declared_value: Optional[float] = None
    currency: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    exporter_type: Optional[str] = None
    status: Optional[str] = None


class ProjectResponse(BaseModel):
    id: int
    title: str
    product_name: str
    origin_country: str
    destination_country: str
    hs_code: Optional[str] = None
    hs_verification_status: str
    product_category: Optional[str] = None
    declared_value: Optional[float] = None
    currency: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    exporter_type: Optional[str] = None
    is_sample_demo: bool
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# -------------------- Documents & Structured Extraction --------------------
class ExtractedFieldsSchema(BaseModel):
    exporter_name: Optional[str] = None
    importer_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    product_description: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    declared_value: Optional[float] = None
    currency: Optional[str] = None
    country_of_origin: Optional[str] = None
    destination_country: Optional[str] = None
    hs_code: Optional[str] = None
    missing_fields: List[str] = Field(default_factory=list)
    confidence_notes: Optional[str] = None


class DocumentResponse(BaseModel):
    id: int
    project_id: int
    doc_type: str
    filename: str
    original_filename: str
    file_size_bytes: int
    mime_type: str
    extraction_method: str
    ocr_used: bool
    processing_status: str
    page_count: Optional[int] = 0
    raw_text: Optional[str] = None
    error_message: Optional[str] = None
    is_sample: bool
    created_at: datetime
    extracted_fields: Optional[ExtractedFieldsSchema] = None


# -------------------- Risk & Error Detection --------------------
class RiskFindingResponse(BaseModel):
    id: int
    project_id: int
    rule_code: str
    risk_title: str
    severity: str
    affected_document: str
    conflicting_field: str
    extracted_values: Dict[str, Any]
    explanation: str
    recommended_action: str
    status: str
    detected_at: datetime

    model_config = {"from_attributes": True}


# -------------------- Compliance Intelligence --------------------
class ComplianceCheckRequest(BaseModel):
    product_name: Optional[str] = None
    origin_country: Optional[str] = None
    destination_country: Optional[str] = None
    hs_code: Optional[str] = None
    product_category: Optional[str] = None


class ComplianceResultResponse(BaseModel):
    id: int
    project_id: int
    requirement_title: str
    explanation: str
    source_reference: str
    applicable_conditions: Optional[str] = None
    verification_status: str
    matched_reason: Optional[str] = None
    checked_at: datetime

    model_config = {"from_attributes": True}


class HSClassificationSuggestion(BaseModel):
    hs_code: str
    description: str
    chapter: str
    confidence: str
    verification_note: str


class ComplianceAnalysisResponse(BaseModel):
    project_id: int
    hs_suggestions: List[HSClassificationSuggestion]
    document_checklist: List[Dict[str, Any]]
    compliance_results: List[ComplianceResultResponse]
    rag_sources: List[Dict[str, Any]]
    disclaimer: str


# -------------------- Incentive Discovery --------------------
class IncentiveConditionEval(BaseModel):
    condition_key: str
    condition_label: str
    status: str
    detail: str
    is_mandatory: bool


class IncentiveMatchResponse(BaseModel):
    scheme_code: str
    scheme_name: str
    administering_body: str
    summary: str
    official_source_title: str
    official_source_url: Optional[str] = None
    overall_status: str
    matched_conditions: List[IncentiveConditionEval]
    missing_information: List[str]
    disclaimer: str
    is_sample: bool = False


# -------------------- AI Export Copilot & RAG --------------------
class ChatAskRequest(BaseModel):
    project_id: Optional[int] = None
    session_id: Optional[int] = None
    question: str = Field(..., min_length=2, max_length=3000)


class CitationItem(BaseModel):
    chunk_id: int
    document_title: str
    department: str
    category: str
    official_url: Optional[str] = None
    similarity: float
    excerpt: str
    is_sample: bool = False


class ChatMessageResponse(BaseModel):
    id: int
    session_id: int
    role: str
    content: str
    citations_json: List[Dict[str, Any]] = Field(default_factory=list)
    confidence_note: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatAskResponse(BaseModel):
    session_id: int
    answer: str
    citations: List[CitationItem]
    grounding_status: str
    confidence_note: str
    gemini_used: bool


# -------------------- Knowledge Base --------------------
class KnowledgeIngestRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    official_url: Optional[str] = None
    department: str = Field(..., min_length=2, max_length=128)
    category: str = Field(..., min_length=2, max_length=128)
    publication_date: Optional[str] = None
    content_text: str = Field(..., min_length=20)
    is_sample: bool = False


# -------------------- Regulatory Update Monitor --------------------
class RegulatorySourceCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    url: Optional[str] = None
    department: str = Field(..., min_length=2, max_length=128)
    category: str = Field(..., min_length=2, max_length=128)
    country_scope: str = Field(default="India / Global", max_length=128)
    initial_content: Optional[str] = None


class RegulatorySourceResponse(BaseModel):
    id: int
    title: str
    url: Optional[str] = None
    department: str
    category: str
    country_scope: str
    check_status: str
    last_checked_at: Optional[datetime] = None
    last_error: Optional[str] = None
    is_active: bool
    is_sample: bool
    version_count: int = 0
    latest_hash: Optional[str] = None


class RegulatoryAlertResponse(BaseModel):
    id: int
    source_id: int
    source_title: Optional[str] = None
    title: str
    alert_date: datetime
    change_summary: str
    affected_topics: List[str]
    severity: str
    previous_excerpt: Optional[str] = None
    new_excerpt: Optional[str] = None
    is_sample: bool


# -------------------- Reports --------------------
class GeneratedReportResponse(BaseModel):
    id: int
    project_id: int
    report_title: str
    file_path: str
    summary_json: Dict[str, Any]
    generated_at: datetime

    model_config = {"from_attributes": True}
