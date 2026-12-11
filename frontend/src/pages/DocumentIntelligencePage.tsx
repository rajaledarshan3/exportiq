import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, ArrowRight, FileCheck2, FileText, Loader2, Upload } from 'lucide-react';
import { api } from '../services/api';
import { useWorkspace } from '../context/WorkspaceContext';
import { NoWorkspaceBanner } from '../components/NoWorkspaceBanner';
import { SampleBadge, StatusPill } from '../components/Badges';
import type { ExportDocument } from '../types';

export const DocumentIntelligencePage: React.FC = () => {
  const { activeProject } = useWorkspace();
  const [docs, setDocs] = useState<ExportDocument[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<number | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [docType, setDocType] = useState('Auto-Detect');
  const [forceOcr, setForceOcr] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const fetchDocs = async () => {
    if (!activeProject) return;
    setLoading(true);
    try {
      const list = await api.listDocuments(activeProject.id);
      setDocs(list);
      if (list.length > 0) {
        setSelectedDocId((prev) => (prev && list.some((d) => d.id === prev) ? prev : list[0].id));
      } else {
        setSelectedDocId(null);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDocs();
  }, [activeProject?.id]);

  if (!activeProject) return <NoWorkspaceBanner />;

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError('Please select a PDF file to upload.');
      return;
    }
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setError('Only PDF (.pdf) files are supported.');
      return;
    }
    setUploading(true);
    setError(null);
    setStatusMsg(null);
    try {
      const uploaded = await api.uploadDocument(activeProject.id, file, docType, forceOcr);
      setStatusMsg(
        `Processed "${uploaded.original_filename}" as ${uploaded.doc_type} using ${
          uploaded.ocr_used ? 'PaddleOCR' : 'PyMuPDF'
        }. Risk Engine updated automatically.`,
      );
      setFile(null);
      await fetchDocs();
      setSelectedDocId(uploaded.id);
    } catch (err: any) {
      setError(err.message || 'Document upload or processing failed.');
    } finally {
      setUploading(false);
    }
  };

  const handleLoadSamples = async () => {
    setUploading(true);
    setError(null);
    try {
      const res = await api.loadSampleDocs(activeProject.id);
      setStatusMsg(
        `Loaded ${res.documents.length} sample PDFs and detected ${res.risks_detected} rule finding(s).`,
      );
      await fetchDocs();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const activeDoc = docs.find((d) => d.id === selectedDocId) || docs[0] || null;
  const ef = activeDoc?.extracted_fields;

  const fieldRows: Array<[string, string | number | null | undefined]> = ef
    ? [
        ['Exporter Name', ef.exporter_name],
        ['Importer Name', ef.importer_name],
        ['Invoice Number', ef.invoice_number],
        ['Invoice Date', ef.invoice_date],
        ['Product Description', ef.product_description],
        ['Quantity', ef.quantity],
        ['Unit', ef.unit],
        ['Declared Value', ef.declared_value],
        ['Currency', ef.currency],
        ['Country of Origin', ef.country_of_origin],
        ['Destination Country', ef.destination_country],
        ['HS Code', ef.hs_code],
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Intelligent Document Processing</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Upload Commercial Invoices, Packing Lists, or Certificates of Origin. Extracts text via PyMuPDF and PaddleOCR, validates structured fields with Pydantic, and triggers Risk Detection.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleLoadSamples}
            disabled={uploading}
            className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-navy-900 hover:bg-slate-50"
          >
            Load Sample Perfume PDFs
          </button>
          <Link
            to="/risks"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700"
          >
            View Risk Findings <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {/* Upload Form */}
      <form onSubmit={handleUpload} className="card-enterprise p-5 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 items-end">
          <div className="md:col-span-2">
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              Export PDF File (Max 15 MB)
            </label>
            <input
              type="file"
              accept=".pdf,application/pdf"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full text-sm text-slate-700 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-navy-900 file:text-white hover:file:bg-navy-800 border border-slate-200 rounded-lg p-1"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              Document Classification
            </label>
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
            >
              <option>Auto-Detect</option>
              <option>Commercial Invoice</option>
              <option>Packing List</option>
              <option>Certificate of Origin</option>
              <option>Shipping Bill</option>
            </select>
          </div>
          <div>
            <button
              type="submit"
              disabled={uploading}
              className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-navy-900 text-white text-sm font-semibold hover:bg-navy-800 disabled:opacity-60"
            >
              {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
              {uploading ? 'Processing...' : 'Upload & Extract'}
            </button>
          </div>
        </div>
        <label className="inline-flex items-center gap-2 text-xs text-slate-600 cursor-pointer">
          <input
            type="checkbox"
            checked={forceOcr}
            onChange={(e) => setForceOcr(e.target.checked)}
            className="rounded border-slate-300"
          />
          Force PaddleOCR extraction (useful to test OCR on digital PDFs; automatic for scanned PDFs)
        </label>
      </form>

      {error && (
        <div className="p-3.5 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}
      {statusMsg && (
        <div className="p-3.5 rounded-lg bg-teal-50 border border-teal-200 text-sm text-teal-800 flex items-center gap-2">
          <FileCheck2 className="w-4 h-4 shrink-0" />
          {statusMsg}
        </div>
      )}

      {/* Documents List & Preview */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card-enterprise p-4 space-y-2">
          <h2 className="text-sm font-semibold text-navy-900 pb-2 border-b border-slate-100">
            Workspace Documents ({docs.length})
          </h2>
          {loading ? (
            <p className="text-xs text-slate-500 py-4">Loading documents...</p>
          ) : docs.length === 0 ? (
            <p className="text-xs text-slate-500 py-4">
              No PDFs uploaded yet. Upload a Commercial Invoice &amp; Packing List or click "Load Sample Perfume PDFs".
            </p>
          ) : (
            docs.map((d) => (
              <button
                key={d.id}
                onClick={() => setSelectedDocId(d.id)}
                className={`w-full text-left p-3 rounded-lg border transition-colors ${
                  activeDoc?.id === d.id
                    ? 'border-teal-600 bg-teal-50/50'
                    : 'border-slate-200 hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-navy-900">{d.doc_type}</span>
                  {d.is_sample && <SampleBadge label="Sample" />}
                </div>
                <div className="text-xs text-slate-600 truncate mt-0.5">{d.original_filename}</div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  <StatusPill text={d.ocr_used ? 'PaddleOCR' : 'PyMuPDF'} tone="navy" />
                  <StatusPill
                    text={d.processing_status}
                    tone={d.processing_status === 'processed' ? 'teal' : 'amber'}
                  />
                </div>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-2 card-enterprise p-5 space-y-4">
          {!activeDoc ? (
            <div className="py-12 text-center text-sm text-slate-500">
              Select a processed document to inspect extracted structured fields and missing field alerts.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div>
                  <h2 className="text-base font-semibold text-navy-900 flex items-center gap-2">
                    <FileText className="w-4 h-4 text-teal-600" />
                    {activeDoc.doc_type} — {activeDoc.original_filename}
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Pages: {activeDoc.page_count} • Method: {activeDoc.ocr_used ? 'PaddleOCR' : 'PyMuPDF'} •{' '}
                    {ef?.confidence_notes}
                  </p>
                </div>
              </div>

              {ef && ef.missing_fields.length > 0 && (
                <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900">
                  <strong>Missing Required Fields Detected:</strong> {ef.missing_fields.join(', ')}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {fieldRows.map(([label, val]) => (
                  <div key={label} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</div>
                    <div className={`text-sm mt-0.5 font-medium ${val === null || val === undefined || val === '' ? 'text-red-600 italic' : 'text-navy-900'}`}>
                      {val !== null && val !== undefined && val !== '' ? String(val) : 'Missing / Not Detected'}
                    </div>
                  </div>
                ))}
              </div>

              {activeDoc.raw_text && (
                <details className="pt-2">
                  <summary className="text-xs font-semibold text-teal-700 cursor-pointer">
                    View Raw Extracted Text ({activeDoc.raw_text.length} chars)
                  </summary>
                  <pre className="mt-2 p-3 rounded-lg bg-slate-900 text-slate-100 text-xs overflow-x-auto max-h-56 whitespace-pre-wrap">
                    {activeDoc.raw_text}
                  </pre>
                </details>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
