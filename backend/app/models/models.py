from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.database.session import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False)
    full_name = Column(String(255), nullable=False)
    company_name = Column(String(255), nullable=True)
    role = Column(String(64), nullable=False, default="exporter")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    projects = relationship("ExportProject", back_populates="user")


class ExportDestination(Base):
    __tablename__ = "export_destinations"

    id = Column(Integer, primary_key=True, index=True)
    country_code = Column(String(8), unique=True, nullable=False)
    country_name = Column(String(128), nullable=False)
    region = Column(String(128), nullable=True)
    regulatory_authority = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class ExportProject(Base):
    __tablename__ = "export_projects"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False)
    product_name = Column(String(255), nullable=False)
    origin_country = Column(String(128), nullable=False, default="India")
    destination_country = Column(String(128), nullable=False)
    hs_code = Column(String(32), nullable=True, index=True)
    hs_verification_status = Column(String(64), nullable=False, default="Verification Required")
    product_category = Column(String(128), nullable=True)
    declared_value = Column(Float, nullable=True)
    currency = Column(String(16), nullable=True, default="USD")
    quantity = Column(Float, nullable=True)
    unit = Column(String(64), nullable=True)
    exporter_type = Column(String(128), nullable=True, default="Merchant / Manufacturer Exporter")
    is_sample_demo = Column(Boolean, nullable=False, default=False)
    status = Column(String(64), nullable=False, default="Active")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="projects")
    products = relationship("Product", back_populates="project", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="project", cascade="all, delete-orphan")
    extracted_fields = relationship("ExtractedField", back_populates="project", cascade="all, delete-orphan")
    compliance_results = relationship("ComplianceResult", back_populates="project", cascade="all, delete-orphan")
    risk_findings = relationship("RiskFinding", back_populates="project", cascade="all, delete-orphan")
    generated_reports = relationship("GeneratedReport", back_populates="project", cascade="all, delete-orphan")
    chat_sessions = relationship("ChatSession", back_populates="project", cascade="all, delete-orphan")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("export_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    hs_code = Column(String(32), nullable=True)
    category = Column(String(128), nullable=True)
    unit = Column(String(64), nullable=True)
    quantity = Column(Float, nullable=True)
    unit_price = Column(Float, nullable=True)
    total_value = Column(Float, nullable=True)
    currency = Column(String(16), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    project = relationship("ExportProject", back_populates="products")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("export_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    doc_type = Column(String(64), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    mime_type = Column(String(128), nullable=False, default="application/pdf")
    extraction_method = Column(String(64), nullable=False, default="pymupdf")
    ocr_used = Column(Boolean, nullable=False, default=False)
    processing_status = Column(String(64), nullable=False, default="pending")
    raw_text = Column(Text, nullable=True)
    page_count = Column(Integer, nullable=True, default=0)
    error_message = Column(Text, nullable=True)
    is_sample = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    project = relationship("ExportProject", back_populates="documents")
    extracted_field = relationship("ExtractedField", back_populates="document", uselist=False, cascade="all, delete-orphan")


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), unique=True, nullable=False)
    project_id = Column(Integer, ForeignKey("export_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    exporter_name = Column(String(255), nullable=True)
    importer_name = Column(String(255), nullable=True)
    invoice_number = Column(String(128), nullable=True)
    invoice_date = Column(String(64), nullable=True)
    product_description = Column(Text, nullable=True)
    quantity = Column(Float, nullable=True)
    unit = Column(String(64), nullable=True)
    declared_value = Column(Float, nullable=True)
    currency = Column(String(16), nullable=True)
    country_of_origin = Column(String(128), nullable=True)
    destination_country = Column(String(128), nullable=True)
    hs_code = Column(String(32), nullable=True)
    missing_fields = Column(JSONB, nullable=False, default=list)
    confidence_notes = Column(Text, nullable=True)
    raw_structured_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    document = relationship("Document", back_populates="extracted_field")
    project = relationship("ExportProject", back_populates="extracted_fields")


class RegulatorySource(Base):
    __tablename__ = "regulatory_sources"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    url = Column(String(1024), nullable=True)
    department = Column(String(128), nullable=False)
    category = Column(String(128), nullable=False)
    country_scope = Column(String(128), nullable=False, default="India / Global")
    check_status = Column(String(64), nullable=False, default="Not Checked")
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    is_sample = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    versions = relationship("RegulatoryDocumentVersion", back_populates="source", cascade="all, delete-orphan")
    alerts = relationship("RegulatoryAlert", back_populates="source", cascade="all, delete-orphan")


class RegulatoryDocumentVersion(Base):
    __tablename__ = "regulatory_document_versions"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("regulatory_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    content_hash = Column(String(64), nullable=False)
    content_text = Column(Text, nullable=False)
    retrieved_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    change_summary = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    source = relationship("RegulatorySource", back_populates="versions")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("regulatory_sources.id", ondelete="SET NULL"), nullable=True)
    document_title = Column(String(255), nullable=False)
    official_url = Column(String(1024), nullable=True)
    department = Column(String(128), nullable=False)
    category = Column(String(128), nullable=False)
    publication_date = Column(String(64), nullable=True)
    retrieval_date = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    chunk_index = Column(Integer, nullable=False)
    chunk_text = Column(Text, nullable=False)
    token_estimate = Column(Integer, nullable=False, default=0)
    is_sample = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    embedding_record = relationship("VectorEmbedding", back_populates="chunk", uselist=False, cascade="all, delete-orphan")


class VectorEmbedding(Base):
    __tablename__ = "vector_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    chunk_id = Column(Integer, ForeignKey("knowledge_chunks.id", ondelete="CASCADE"), unique=True, nullable=False)
    embedding_model = Column(String(128), nullable=False)
    embedding_dim = Column(Integer, nullable=False, default=768)
    # Note: native `embedding VECTOR(768)` column is managed dynamically in session.py when pgvector is installed
    embedding_json = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    chunk = relationship("KnowledgeChunk", back_populates="embedding_record")


class ComplianceRequirement(Base):
    __tablename__ = "compliance_requirements"

    id = Column(Integer, primary_key=True, index=True)
    rule_code = Column(String(64), unique=True, nullable=False)
    product_category = Column(String(128), nullable=False)
    hs_prefix = Column(String(16), nullable=True)
    origin_country = Column(String(128), nullable=False, default="India")
    destination_country = Column(String(128), nullable=False)
    requirement_title = Column(String(255), nullable=False)
    explanation = Column(Text, nullable=False)
    source_title = Column(String(255), nullable=False)
    source_url = Column(String(1024), nullable=True)
    conditions = Column(Text, nullable=True)
    is_mandatory = Column(Boolean, nullable=False, default=True)
    verification_note = Column(Text, nullable=True)
    is_sample = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class ComplianceResult(Base):
    __tablename__ = "compliance_results"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("export_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    requirement_id = Column(Integer, ForeignKey("compliance_requirements.id", ondelete="SET NULL"), nullable=True)
    requirement_title = Column(String(255), nullable=False)
    explanation = Column(Text, nullable=False)
    source_reference = Column(String(512), nullable=False)
    applicable_conditions = Column(Text, nullable=True)
    verification_status = Column(String(64), nullable=False)
    matched_reason = Column(Text, nullable=True)
    checked_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    project = relationship("ExportProject", back_populates="compliance_results")


class IncentiveScheme(Base):
    __tablename__ = "incentive_schemes"

    id = Column(Integer, primary_key=True, index=True)
    scheme_code = Column(String(64), unique=True, nullable=False)
    scheme_name = Column(String(255), nullable=False)
    administering_body = Column(String(255), nullable=False)
    summary = Column(Text, nullable=False)
    official_source_title = Column(String(255), nullable=False)
    official_source_url = Column(String(1024), nullable=True)
    disclaimer = Column(Text, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    is_sample = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    conditions = relationship("EligibilityCondition", back_populates="scheme", cascade="all, delete-orphan")


class EligibilityCondition(Base):
    __tablename__ = "eligibility_conditions"

    id = Column(Integer, primary_key=True, index=True)
    scheme_id = Column(Integer, ForeignKey("incentive_schemes.id", ondelete="CASCADE"), nullable=False)
    condition_key = Column(String(64), nullable=False)
    condition_label = Column(String(255), nullable=False)
    rule_expression = Column(String(255), nullable=False)
    required_field = Column(String(64), nullable=True)
    description = Column(Text, nullable=False)
    is_mandatory = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    scheme = relationship("IncentiveScheme", back_populates="conditions")


class RiskFinding(Base):
    __tablename__ = "risk_findings"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("export_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_code = Column(String(64), nullable=False)
    risk_title = Column(String(255), nullable=False)
    severity = Column(String(16), nullable=False)
    affected_document = Column(String(255), nullable=False)
    conflicting_field = Column(String(128), nullable=False)
    extracted_values = Column(JSONB, nullable=False, default=dict)
    explanation = Column(Text, nullable=False)
    recommended_action = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="Open")
    detected_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    project = relationship("ExportProject", back_populates="risk_findings")


class RegulatoryAlert(Base):
    __tablename__ = "regulatory_alerts"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("regulatory_sources.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    alert_date = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    change_summary = Column(Text, nullable=False)
    affected_topics = Column(JSONB, nullable=False, default=list)
    severity = Column(String(32), nullable=False, default="Medium")
    previous_excerpt = Column(Text, nullable=True)
    new_excerpt = Column(Text, nullable=True)
    is_sample = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    source = relationship("RegulatorySource", back_populates="alerts")


class GeneratedReport(Base):
    __tablename__ = "generated_reports"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("export_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    report_title = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    summary_json = Column(JSONB, nullable=False, default=dict)
    generated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    project = relationship("ExportProject", back_populates="generated_reports")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("export_projects.id", ondelete="CASCADE"), nullable=True)
    title = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    project = relationship("ExportProject", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(32), nullable=False)
    content = Column(Text, nullable=False)
    citations_json = Column(JSONB, nullable=False, default=list)
    confidence_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    session = relationship("ChatSession", back_populates="messages")
