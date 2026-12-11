import React, { useEffect, useState } from 'react';
import { BookOpen, ExternalLink, Search, Sparkles, Upload } from 'lucide-react';
import { api } from '../services/api';
import { SampleBadge, StatusPill } from '../components/Badges';
import type { KnowledgeDocSummary } from '../types';

export const KnowledgeBasePage: React.FC = () => {
  const [docs, setDocs] = useState<KnowledgeDocSummary[]>([]);
  const [query, setQuery] = useState('');
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [retrievalMode, setRetrievalMode] = useState<string | null>(null);
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [department, setDepartment] = useState('DGFT');
  const [category, setCategory] = useState('Export Compliance & Documentation');
  const [officialUrl, setOfficialUrl] = useState('');
  const [textContent, setTextContent] = useState('');
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadDocs = async () => {
    try {
      const list = await api.listKnowledgeDocs();
      setDocs(list);
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadDocs();
  }, []);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.searchKnowledge(query.trim());
      setSearchResults(res.results || []);
      setRetrievalMode(res.retrieval_mode);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setStatusMsg(null);
    try {
      if (pdfFile) {
        const fd = new FormData();
        fd.append('file', pdfFile);
        fd.append('title', title);
        fd.append('department', department);
        fd.append('category', category);
        if (officialUrl.trim()) fd.append('official_url', officialUrl.trim());
        const res = await api.ingestKnowledgePdf(fd);
        setStatusMsg(
          `Indexed "${res.document_title}" (${res.chunks_created} chunks, ${res.embeddings_generated} Gemini embeddings).`,
        );
      } else {
        const res = await api.ingestKnowledgeText({
          title,
          department,
          category,
          official_url: officialUrl.trim() || null,
          content_text: textContent,
          is_sample: false,
        });
        setStatusMsg(
          `Indexed "${res.document_title}" (${res.chunks_created} chunks, ${res.embeddings_generated} Gemini embeddings).`,
        );
      }
      setPdfFile(null);
      setTitle('');
      setTextContent('');
      await loadDocs();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleBackfill = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.backfillEmbeddings();
      setStatusMsg(
        res.skipped_no_api_key
          ? 'GEMINI_API_KEY is not configured; configure it in .env to generate Gemini embeddings.'
          : `Generated Gemini embeddings for ${res.processed} knowledge chunk(s).`,
      );
      await loadDocs();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">RAG Knowledge Base</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Manage official regulatory PDFs and documents chunked and stored in PostgreSQL with Gemini Embedding vectors.
          </p>
        </div>
        <button
          onClick={handleBackfill}
          disabled={busy}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-teal-600 bg-teal-50 text-teal-800 text-xs font-semibold hover:bg-teal-100"
        >
          <Sparkles className="w-4 h-4" />
          Generate Missing Gemini Embeddings
        </button>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{error}</div>}
      {statusMsg && <div className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-sm text-teal-800">{statusMsg}</div>}

      {/* Indexed Knowledge Documents */}
      <div className="card-enterprise p-5 space-y-3">
        <div className="flex items-center gap-2">
          <BookOpen className="w-4 h-4 text-teal-600" />
          <h2 className="text-base font-semibold text-navy-900">Indexed Documents ({docs.length})</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500 uppercase">
                <th className="py-2 pr-3">Title</th>
                <th className="py-2 pr-3">Department</th>
                <th className="py-2 pr-3">Category</th>
                <th className="py-2 pr-3">Chunks</th>
                <th className="py-2">Vectors</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {docs.map((d) => (
                <tr key={d.document_title}>
                  <td className="py-2.5 pr-3">
                    <div className="flex items-center gap-2 font-semibold text-navy-900">
                      <span>{d.document_title}</span>
                      {d.is_sample && <SampleBadge label="Sample" />}
                    </div>
                    {d.official_url && (
                      <a
                        href={d.official_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] text-teal-700 hover:underline"
                      >
                        {d.official_url} <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 text-slate-700">{d.department}</td>
                  <td className="py-2.5 pr-3 text-slate-600">{d.category}</td>
                  <td className="py-2.5 pr-3 font-mono">{d.chunk_count}</td>
                  <td className="py-2.5">
                    <StatusPill
                      text={`${d.embedded_count}/${d.chunk_count}`}
                      tone={d.embedded_count > 0 ? 'teal' : 'amber'}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Test Vector Retrieval + Ingest New Document */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card-enterprise p-5 space-y-3">
          <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-2">
            <Search className="w-4 h-4 text-teal-600" />
            Test PostgreSQL RAG Similarity Search
          </h2>
          <form onSubmit={handleSearch} className="flex gap-2">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g., UAE Montaji registration for perfumes"
              className="flex-1 px-3 py-2 text-sm border border-slate-200 rounded-lg"
            />
            <button
              type="submit"
              disabled={busy}
              className="px-4 py-2 rounded-lg bg-navy-900 text-white text-xs font-semibold hover:bg-navy-800"
            >
              Search
            </button>
          </form>
          {retrievalMode && (
            <div className="text-[11px] text-slate-500">
              Retrieval Mode: <span className="font-mono font-semibold">{retrievalMode}</span>
            </div>
          )}
          <div className="space-y-2 max-h-72 overflow-y-auto">
            {searchResults.map((r) => (
              <div key={r.chunk_id} className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1">
                <div className="flex justify-between gap-2 font-semibold text-navy-900">
                  <span>{r.document_title}</span>
                  <span>{(r.similarity * 100).toFixed(1)}%</span>
                </div>
                <p className="text-slate-600">{r.excerpt}</p>
              </div>
            ))}
          </div>
        </div>

        <form onSubmit={handleIngest} className="card-enterprise p-5 space-y-3">
          <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-2">
            <Upload className="w-4 h-4 text-teal-600" />
            Add Regulatory Document to Knowledge Base
          </h2>
          <input
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Official Document Title"
            className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
          />
          <div className="grid grid-cols-2 gap-2">
            <input
              required
              value={department}
              onChange={(e) => setDepartment(e.target.value)}
              placeholder="Department (DGFT, CBIC)"
              className="px-3 py-2 text-sm border border-slate-200 rounded-lg"
            />
            <input
              required
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Category"
              className="px-3 py-2 text-sm border border-slate-200 rounded-lg"
            />
          </div>
          <input
            value={officialUrl}
            onChange={(e) => setOfficialUrl(e.target.value)}
            placeholder="Official URL (optional)"
            className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
          />
          <input
            type="file"
            accept=".pdf,application/pdf"
            onChange={(e) => setPdfFile(e.target.files?.[0] || null)}
            className="block w-full text-xs border border-slate-200 rounded-lg p-1.5"
          />
          {!pdfFile && (
            <textarea
              required
              rows={3}
              value={textContent}
              onChange={(e) => setTextContent(e.target.value)}
              placeholder="Or paste official regulatory text directly..."
              className="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg"
            />
          )}
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-navy-900 text-white text-xs font-semibold hover:bg-navy-800"
          >
            Process &amp; Index into PostgreSQL
          </button>
        </form>
      </div>
    </div>
  );
};
