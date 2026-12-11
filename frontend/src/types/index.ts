export interface ExportProject {
  id: number;
  title: string;
  product_name: string;
  origin_country: string;
  destination_country: string;
  hs_code: string | null;
  hs_verification_status: string;
  product_category: string | null;
  declared_value: number | null;
  currency: string | null;
  quantity: number | null;
  unit: string | null;
  exporter_type: string | null;
  is_sample_demo: boolean;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ExtractedFields {
  exporter_name: string | null;
  importer_name: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  product_description: string | null;
  quantity: number | null;
  unit: string | null;
  declared_value: number | null;
  currency: string | null;
  country_of_origin: string | null;
  destination_country: string | null;
  hs_code: string | null;
  missing_fields: string[];
  confidence_notes: string | null;
}

export interface ExportDocument {
  id: number;
  project_id: number;
  doc_type: string;
  filename: string;
  original_filename: string;
  file_size_bytes: number;
  mime_type: string;
  extraction_method: string;
  ocr_used: boolean;
  processing_status: string;
  page_count: number | null;
  raw_text: string | null;
  error_message: string | null;
  is_sample: boolean;
  created_at: string;
  extracted_fields: ExtractedFields | null;
}

export interface RiskFinding {
  id: number;
  project_id: number;
  rule_code: string;
  risk_title: string;
  severity: 'High' | 'Medium' | 'Low' | string;
  affected_document: string;
  conflicting_field: string;
  extracted_values: Record<string, unknown>;
  explanation: string;
  recommended_action: string;
  status: string;
  detected_at: string;
}

export interface ComplianceResultItem {
  id: number;
  project_id: number;
  requirement_title: string;
  explanation: string;
  source_reference: string;
  applicable_conditions: string | null;
  verification_status: string;
  matched_reason: string | null;
  checked_at: string;
}

export interface ComplianceAnalysis {
  project_id: number;
  hs_suggestions: Array<{
    hs_code: string;
    description: string;
    chapter: string;
    confidence: string;
    verification_note: string;
  }>;
  document_checklist: Array<{
    document: string;
    category: string;
    status: string;
    source: string;
    notes: string;
  }>;
  compliance_results: ComplianceResultItem[];
  rag_sources: CitationItem[];
  disclaimer: string;
}

export interface IncentiveMatch {
  scheme_code: string;
  scheme_name: string;
  administering_body: string;
  summary: string;
  official_source_title: string;
  official_source_url: string | null;
  overall_status: string;
  matched_conditions: Array<{
    condition_key: string;
    condition_label: string;
    status: string;
    detail: string;
    is_mandatory: boolean;
  }>;
  missing_information: string[];
  disclaimer: string;
  is_sample: boolean;
}

export interface CitationItem {
  chunk_id: number;
  document_title: string;
  department: string;
  category: string;
  official_url: string | null;
  similarity: number;
  excerpt: string;
  is_sample: boolean;
}

export interface ChatAskResponse {
  session_id: number;
  answer: string;
  citations: CitationItem[];
  grounding_status: string;
  confidence_note: string;
  gemini_used: boolean;
}

export interface RegulatorySource {
  id: number;
  title: string;
  url: string | null;
  department: string;
  category: string;
  country_scope: string;
  check_status: string;
  last_checked_at: string | null;
  last_error: string | null;
  is_active: boolean;
  is_sample: boolean;
  version_count: number;
  latest_hash: string | null;
}

export interface RegulatoryAlert {
  id: number;
  source_id: number;
  source_title: string | null;
  title: string;
  alert_date: string;
  change_summary: string;
  affected_topics: string[];
  severity: string;
  previous_excerpt: string | null;
  new_excerpt: string | null;
  is_sample: boolean;
}

export interface GeneratedReport {
  id: number;
  project_id: number;
  report_title: string;
  file_path: string;
  summary_json: Record<string, unknown>;
  generated_at: string;
}

export interface KnowledgeDocSummary {
  document_title: string;
  department: string;
  category: string;
  official_url: string | null;
  publication_date: string | null;
  is_sample: boolean;
  chunk_count: number;
  embedded_count: number;
  last_indexed: string;
}
