import React, { useEffect, useState } from 'react';
import { AlertTriangle, ExternalLink, RefreshCw, ShieldCheck } from 'lucide-react';
import { api } from '../services/api';
import { useWorkspace } from '../context/WorkspaceContext';
import { NoWorkspaceBanner } from '../components/NoWorkspaceBanner';
import { SampleBadge, StatusPill } from '../components/Badges';
import type { ComplianceAnalysis } from '../types';

export const ComplianceIntelligencePage: React.FC = () => {
  const { activeProject } = useWorkspace();
  const [data, setData] = useState<ComplianceAnalysis | null>(null);
  const [productName, setProductName] = useState('');
  const [originCountry, setOriginCountry] = useState('');
  const [destinationCountry, setDestinationCountry] = useState('');
  const [hsCode, setHsCode] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeProject) return;
    setProductName(activeProject.product_name);
    setOriginCountry(activeProject.origin_country);
    setDestinationCountry(activeProject.destination_country);
    setHsCode(activeProject.hs_code || '');

    setLoading(true);
    setError(null);
    api
      .getCompliance(activeProject.id)
      .then(setData)
      .catch((err: any) => setError(err.message))
      .finally(() => setLoading(false));
  }, [activeProject?.id]);

  if (!activeProject) return <NoWorkspaceBanner />;

  const reAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.analyzeCompliance(activeProject.id, {
        product_name: productName,
        origin_country: originCountry,
        destination_country: destinationCountry,
        hs_code: hsCode || null,
      });
      setData(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Export Compliance Intelligence</h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Product- and destination-specific compliance rules, HS code assistance, document checklist, and source-backed regulatory requirements.
        </p>
      </div>

      {/* Parameter Form (pre-populated from Active Workspace) */}
      <form onSubmit={reAnalyze} className="card-enterprise p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
        <div>
          <label className="block text-[11px] font-semibold uppercase text-slate-500 mb-1">Product</label>
          <input
            value={productName}
            onChange={(e) => setProductName(e.target.value)}
            className="w-full px-3 py-1.5 text-sm border border-slate-200 rounded-lg"
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold uppercase text-slate-500 mb-1">Origin</label>
          <input
            value={originCountry}
            onChange={(e) => setOriginCountry(e.target.value)}
            className="w-full px-3 py-1.5 text-sm border border-slate-200 rounded-lg"
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold uppercase text-slate-500 mb-1">Destination</label>
          <input
            value={destinationCountry}
            onChange={(e) => setDestinationCountry(e.target.value)}
            className="w-full px-3 py-1.5 text-sm border border-slate-200 rounded-lg"
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold uppercase text-slate-500 mb-1">HS Code</label>
          <input
            value={hsCode}
            onChange={(e) => setHsCode(e.target.value)}
            placeholder="e.g. 33030040"
            className="w-full px-3 py-1.5 text-sm border border-slate-200 rounded-lg"
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-medium hover:bg-navy-800 disabled:opacity-60"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          Analyze Compliance
        </button>
      </form>

      {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{error}</div>}

      {data && (
        <>
          {/* Non-guarantee disclaimer */}
          <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 flex items-start gap-2.5 text-xs text-amber-900">
            <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
            <span>{data.disclaimer}</span>
          </div>

          {/* HS Code Assistance */}
          <div className="card-enterprise p-5 space-y-3">
            <h2 className="text-base font-semibold text-navy-900">HS Code-Assisted Classification</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {data.hs_suggestions.map((hs, idx) => (
                <div key={idx} className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-bold text-navy-900">HS {hs.hs_code}</span>
                    <StatusPill text={hs.confidence} tone="amber" />
                  </div>
                  <div className="text-xs font-medium text-slate-700">{hs.chapter}</div>
                  <p className="text-xs text-slate-600">{hs.description}</p>
                  <p className="text-[11px] text-amber-800 font-medium">{hs.verification_note}</p>
                </div>
              ))}
            </div>
          </div>

          {/* Document Checklist */}
          <div className="card-enterprise p-5 space-y-3">
            <h2 className="text-base font-semibold text-navy-900">Export Document Checklist</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="py-2 pr-3">Document</th>
                    <th className="py-2 pr-3">Category</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Official Reference</th>
                    <th className="py-2">Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {data.document_checklist.map((item, idx) => (
                    <tr key={idx}>
                      <td className="py-2.5 pr-3 font-semibold text-navy-900">{item.document}</td>
                      <td className="py-2.5 pr-3 text-slate-600">{item.category}</td>
                      <td className="py-2.5 pr-3">
                        <StatusPill
                          text={item.status}
                          tone={item.status === 'Uploaded' ? 'teal' : item.status === 'Missing' ? 'red' : 'amber'}
                        />
                      </td>
                      <td className="py-2.5 pr-3 text-slate-600">{item.source}</td>
                      <td className="py-2.5 text-slate-600">{item.notes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Compliance Requirements Table */}
          <div className="card-enterprise p-5 space-y-3">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-teal-600" />
              <h2 className="text-base font-semibold text-navy-900">
                Compliance Requirement Evaluation ({data.compliance_results.length})
              </h2>
            </div>
            <div className="space-y-3">
              {data.compliance_results.map((cr) => (
                <div key={cr.id} className="p-4 rounded-lg border border-slate-200 bg-slate-50 space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-navy-900">{cr.requirement_title}</h3>
                    <StatusPill
                      text={cr.verification_status}
                      tone={cr.verification_status.includes('Missing') ? 'red' : 'amber'}
                    />
                  </div>
                  <p className="text-xs text-slate-700">{cr.explanation}</p>
                  <div className="text-xs text-slate-600">
                    <strong>Conditions:</strong> {cr.applicable_conditions || 'Standard'}
                  </div>
                  <div className="text-xs text-slate-600">
                    <strong>Evaluation Note:</strong> {cr.matched_reason}
                  </div>
                  <div className="text-[11px] text-teal-700 font-medium">
                    Source: {cr.source_reference}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Supporting RAG Knowledge Chunks */}
          {data.rag_sources.length > 0 && (
            <div className="card-enterprise p-5 space-y-3">
              <h2 className="text-base font-semibold text-navy-900">Knowledge Base References Retrieved</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {data.rag_sources.map((src) => (
                  <div key={src.chunk_id} className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-navy-900">{src.document_title}</span>
                      {src.is_sample && <SampleBadge label="Sample" />}
                    </div>
                    <p className="text-slate-600 line-clamp-3">{src.excerpt}</p>
                    {src.official_url && (
                      <a
                        href={src.official_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-teal-700 font-medium hover:underline"
                      >
                        Official Source <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};
