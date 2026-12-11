import type {
  ChatAskResponse,
  ComplianceAnalysis,
  ExportDocument,
  ExportProject,
  GeneratedReport,
  IncentiveMatch,
  KnowledgeDocSummary,
  RegulatoryAlert,
  RegulatorySource,
  RiskFinding,
} from '../types';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(path, options);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore non-JSON errors
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<any>('/api/health'),
  settingsStatus: () => request<any>('/api/settings/status'),
  dashboard: () => request<any>('/api/dashboard'),
  destinations: () => request<any[]>('/api/destinations'),

  // Projects / Export Workspaces
  listProjects: (params?: { search?: string; destination?: string }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set('search', params.search);
    if (params?.destination) qs.set('destination', params.destination);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<ExportProject[]>(`/api/projects${suffix}`);
  },
  createProject: (data: Partial<ExportProject>) =>
    request<ExportProject>('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteProject: (id: number) =>
    request<{ deleted: boolean }>(`/api/projects/${id}`, { method: 'DELETE' }),
  loadSampleDocs: (projectId: number) =>
    request<{ documents: ExportDocument[]; risks_detected: number }>(
      `/api/projects/${projectId}/load-sample-docs`,
      { method: 'POST' },
    ),

  // Documents
  listDocuments: (projectId: number) =>
    request<ExportDocument[]>(`/api/projects/${projectId}/documents`),
  uploadDocument: (projectId: number, file: File, docType: string, forceOcr: boolean) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('doc_type', docType);
    fd.append('force_ocr', String(forceOcr));
    return request<ExportDocument>(`/api/projects/${projectId}/documents/upload`, {
      method: 'POST',
      body: fd,
    });
  },

  // Risk Engine
  listRisks: (projectId: number) =>
    request<RiskFinding[]>(`/api/projects/${projectId}/risks`),
  analyzeRisks: (projectId: number) =>
    request<RiskFinding[]>(`/api/projects/${projectId}/risks/analyze`, { method: 'POST' }),

  // Compliance
  getCompliance: (projectId: number) =>
    request<ComplianceAnalysis>(`/api/projects/${projectId}/compliance`),
  analyzeCompliance: (projectId: number, payload: Record<string, unknown>) =>
    request<ComplianceAnalysis>(`/api/projects/${projectId}/compliance/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // Incentives
  getIncentives: (projectId: number) =>
    request<IncentiveMatch[]>(`/api/projects/${projectId}/incentives`),

  // Copilot
  askCopilot: (payload: { project_id: number | null; session_id: number | null; question: string }) =>
    request<ChatAskResponse>('/api/copilot/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  listCopilotSessions: (projectId?: number) =>
    request<any[]>(`/api/copilot/sessions${projectId ? `?project_id=${projectId}` : ''}`),
  getSessionMessages: (sessionId: number) =>
    request<{ session: any; messages: any[] }>(`/api/copilot/sessions/${sessionId}/messages`),

  // Knowledge Base
  listKnowledgeDocs: () => request<KnowledgeDocSummary[]>('/api/knowledge-base'),
  ingestKnowledgeText: (payload: Record<string, unknown>) =>
    request<any>('/api/knowledge-base/ingest-text', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  ingestKnowledgePdf: (formData: FormData) =>
    request<any>('/api/knowledge-base/ingest-pdf', {
      method: 'POST',
      body: formData,
    }),
  backfillEmbeddings: () =>
    request<any>('/api/knowledge-base/backfill-embeddings', { method: 'POST' }),
  searchKnowledge: (q: string) =>
    request<{ query: string; retrieval_mode: string; results: any[] }>(
      `/api/knowledge-base/search?q=${encodeURIComponent(q)}`,
    ),

  // Regulatory Monitor
  listRegulatorySources: () => request<RegulatorySource[]>('/api/regulatory-monitor/sources'),
  createRegulatorySource: (payload: Record<string, unknown>) =>
    request<any>('/api/regulatory-monitor/sources', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  refreshRegulatorySource: (sourceId: number) =>
    request<any>(`/api/regulatory-monitor/sources/${sourceId}/refresh`, { method: 'POST' }),
  uploadSourceSnapshot: (sourceId: number, formData: FormData) =>
    request<any>(`/api/regulatory-monitor/sources/${sourceId}/upload-snapshot`, {
      method: 'POST',
      body: formData,
    }),
  listRegulatoryAlerts: () => request<RegulatoryAlert[]>('/api/regulatory-monitor/alerts'),

  // Reports
  listReports: (projectId?: number) =>
    request<GeneratedReport[]>(`/api/reports${projectId ? `?project_id=${projectId}` : ''}`),
  generateReport: (projectId: number) =>
    request<GeneratedReport>(`/api/projects/${projectId}/reports/generate`, { method: 'POST' }),
  downloadReportUrl: (reportId: number) => `/api/reports/${reportId}/download`,
};
