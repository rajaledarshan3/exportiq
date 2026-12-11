-- ExportIQ PostgreSQL Schema Initialization Script
-- Target database: exportiq (separate from any existing ProcureAI database)
-- Requires PostgreSQL 15+ and pgvector extension for native vector similarity search.

-- Enable pgvector extension (install pgvector binaries for your PostgreSQL version first)
CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Users
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    company_name VARCHAR(255),
    role VARCHAR(64) NOT NULL DEFAULT 'exporter',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Export Destinations
CREATE TABLE IF NOT EXISTS export_destinations (
    id SERIAL PRIMARY KEY,
    country_code VARCHAR(8) UNIQUE NOT NULL,
    country_name VARCHAR(128) NOT NULL,
    region VARCHAR(128),
    regulatory_authority VARCHAR(255),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Export Projects (Shared Workspace Context)
CREATE TABLE IF NOT EXISTS export_projects (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL,
    product_name VARCHAR(255) NOT NULL,
    origin_country VARCHAR(128) NOT NULL DEFAULT 'India',
    destination_country VARCHAR(128) NOT NULL,
    hs_code VARCHAR(32),
    hs_verification_status VARCHAR(64) NOT NULL DEFAULT 'Verification Required',
    product_category VARCHAR(128),
    declared_value DOUBLE PRECISION,
    currency VARCHAR(16) DEFAULT 'USD',
    quantity DOUBLE PRECISION,
    unit VARCHAR(64),
    exporter_type VARCHAR(128) DEFAULT 'Merchant / Manufacturer Exporter',
    is_sample_demo BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(64) NOT NULL DEFAULT 'Active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_export_projects_dest ON export_projects(destination_country);
CREATE INDEX IF NOT EXISTS idx_export_projects_hs ON export_projects(hs_code);

-- 4. Products
CREATE TABLE IF NOT EXISTS products (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES export_projects(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    hs_code VARCHAR(32),
    category VARCHAR(128),
    unit VARCHAR(64),
    quantity DOUBLE PRECISION,
    unit_price DOUBLE PRECISION,
    total_value DOUBLE PRECISION,
    currency VARCHAR(16),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_products_project ON products(project_id);

-- 5. Documents
CREATE TABLE IF NOT EXISTS documents (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES export_projects(id) ON DELETE CASCADE,
    doc_type VARCHAR(64) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    file_path VARCHAR(512) NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    mime_type VARCHAR(128) NOT NULL DEFAULT 'application/pdf',
    extraction_method VARCHAR(64) NOT NULL DEFAULT 'pymupdf',
    ocr_used BOOLEAN NOT NULL DEFAULT FALSE,
    processing_status VARCHAR(64) NOT NULL DEFAULT 'pending',
    raw_text TEXT,
    page_count INTEGER DEFAULT 0,
    error_message TEXT,
    is_sample BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_documents_project ON documents(project_id);
CREATE INDEX IF NOT EXISTS idx_documents_type ON documents(doc_type);

-- 6. Extracted Fields
CREATE TABLE IF NOT EXISTS extracted_fields (
    id SERIAL PRIMARY KEY,
    document_id INTEGER UNIQUE NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    project_id INTEGER NOT NULL REFERENCES export_projects(id) ON DELETE CASCADE,
    exporter_name VARCHAR(255),
    importer_name VARCHAR(255),
    invoice_number VARCHAR(128),
    invoice_date VARCHAR(64),
    product_description TEXT,
    quantity DOUBLE PRECISION,
    unit VARCHAR(64),
    declared_value DOUBLE PRECISION,
    currency VARCHAR(16),
    country_of_origin VARCHAR(128),
    destination_country VARCHAR(128),
    hs_code VARCHAR(32),
    missing_fields JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence_notes TEXT,
    raw_structured_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_extracted_fields_project ON extracted_fields(project_id);

-- 7. Regulatory Sources
CREATE TABLE IF NOT EXISTS regulatory_sources (
    id SERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    url VARCHAR(1024),
    department VARCHAR(128) NOT NULL,
    category VARCHAR(128) NOT NULL,
    country_scope VARCHAR(128) NOT NULL DEFAULT 'India / Global',
    check_status VARCHAR(64) NOT NULL DEFAULT 'Not Checked',
    last_checked_at TIMESTAMPTZ,
    last_error TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_sample BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Regulatory Document Versions (Snapshots)
CREATE TABLE IF NOT EXISTS regulatory_document_versions (
    id SERIAL PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES regulatory_sources(id) ON DELETE CASCADE,
    content_hash VARCHAR(64) NOT NULL,
    content_text TEXT NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    change_summary TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_reg_versions_source ON regulatory_document_versions(source_id, retrieved_at DESC);

-- 9. Knowledge Chunks
CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id SERIAL PRIMARY KEY,
    source_id INTEGER REFERENCES regulatory_sources(id) ON DELETE SET NULL,
    document_title VARCHAR(255) NOT NULL,
    official_url VARCHAR(1024),
    department VARCHAR(128) NOT NULL,
    category VARCHAR(128) NOT NULL,
    publication_date VARCHAR(64),
    retrieval_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    chunk_index INTEGER NOT NULL,
    chunk_text TEXT NOT NULL,
    token_estimate INTEGER NOT NULL DEFAULT 0,
    is_sample BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_cat ON knowledge_chunks(category, department);

-- 10. Vector Embeddings (pgvector 768-dim for Gemini text-embedding-004)
CREATE TABLE IF NOT EXISTS vector_embeddings (
    id SERIAL PRIMARY KEY,
    chunk_id INTEGER UNIQUE NOT NULL REFERENCES knowledge_chunks(id) ON DELETE CASCADE,
    embedding_model VARCHAR(128) NOT NULL,
    embedding_dim INTEGER NOT NULL DEFAULT 768,
    embedding VECTOR(768),
    embedding_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_vector_embeddings_hnsw
    ON vector_embeddings USING hnsw (embedding vector_cosine_ops);

-- 11. Compliance Requirements
CREATE TABLE IF NOT EXISTS compliance_requirements (
    id SERIAL PRIMARY KEY,
    rule_code VARCHAR(64) UNIQUE NOT NULL,
    product_category VARCHAR(128) NOT NULL,
    hs_prefix VARCHAR(16),
    origin_country VARCHAR(128) NOT NULL DEFAULT 'India',
    destination_country VARCHAR(128) NOT NULL,
    requirement_title VARCHAR(255) NOT NULL,
    explanation TEXT NOT NULL,
    source_title VARCHAR(255) NOT NULL,
    source_url VARCHAR(1024),
    conditions TEXT,
    is_mandatory BOOLEAN NOT NULL DEFAULT TRUE,
    verification_note TEXT,
    is_sample BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. Compliance Results
CREATE TABLE IF NOT EXISTS compliance_results (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES export_projects(id) ON DELETE CASCADE,
    requirement_id INTEGER REFERENCES compliance_requirements(id) ON DELETE SET NULL,
    requirement_title VARCHAR(255) NOT NULL,
    explanation TEXT NOT NULL,
    source_reference VARCHAR(512) NOT NULL,
    applicable_conditions TEXT,
    verification_status VARCHAR(64) NOT NULL,
    matched_reason TEXT,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_compliance_results_project ON compliance_results(project_id);

-- 13. Incentive Schemes
CREATE TABLE IF NOT EXISTS incentive_schemes (
    id SERIAL PRIMARY KEY,
    scheme_code VARCHAR(64) UNIQUE NOT NULL,
    scheme_name VARCHAR(255) NOT NULL,
    administering_body VARCHAR(255) NOT NULL,
    summary TEXT NOT NULL,
    official_source_title VARCHAR(255) NOT NULL,
    official_source_url VARCHAR(1024),
    disclaimer TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_sample BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 14. Eligibility Conditions
CREATE TABLE IF NOT EXISTS eligibility_conditions (
    id SERIAL PRIMARY KEY,
    scheme_id INTEGER NOT NULL REFERENCES incentive_schemes(id) ON DELETE CASCADE,
    condition_key VARCHAR(64) NOT NULL,
    condition_label VARCHAR(255) NOT NULL,
    rule_expression VARCHAR(255) NOT NULL,
    required_field VARCHAR(64),
    description TEXT NOT NULL,
    is_mandatory BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. Risk Findings
CREATE TABLE IF NOT EXISTS risk_findings (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES export_projects(id) ON DELETE CASCADE,
    rule_code VARCHAR(64) NOT NULL,
    risk_title VARCHAR(255) NOT NULL,
    severity VARCHAR(16) NOT NULL,
    affected_document VARCHAR(255) NOT NULL,
    conflicting_field VARCHAR(128) NOT NULL,
    extracted_values JSONB NOT NULL DEFAULT '{}'::jsonb,
    explanation TEXT NOT NULL,
    recommended_action TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'Open',
    detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_risk_findings_project ON risk_findings(project_id);

-- 16. Regulatory Alerts
CREATE TABLE IF NOT EXISTS regulatory_alerts (
    id SERIAL PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES regulatory_sources(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    alert_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    change_summary TEXT NOT NULL,
    affected_topics JSONB NOT NULL DEFAULT '[]'::jsonb,
    severity VARCHAR(32) NOT NULL DEFAULT 'Medium',
    previous_excerpt TEXT,
    new_excerpt TEXT,
    is_sample BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_reg_alerts_date ON regulatory_alerts(alert_date DESC);

-- 17. Generated Reports
CREATE TABLE IF NOT EXISTS generated_reports (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES export_projects(id) ON DELETE CASCADE,
    report_title VARCHAR(255) NOT NULL,
    file_path VARCHAR(512) NOT NULL,
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_generated_reports_project ON generated_reports(project_id);

-- 18. Chat Sessions
CREATE TABLE IF NOT EXISTS chat_sessions (
    id SERIAL PRIMARY KEY,
    project_id INTEGER REFERENCES export_projects(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 19. Chat Messages
CREATE TABLE IF NOT EXISTS chat_messages (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    role VARCHAR(32) NOT NULL,
    content TEXT NOT NULL,
    citations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id, created_at ASC);
