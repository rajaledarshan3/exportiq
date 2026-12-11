import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, RefreshCw } from 'lucide-react';
import { api } from '../services/api';
import { useWorkspace } from '../context/WorkspaceContext';
import { NoWorkspaceBanner } from '../components/NoWorkspaceBanner';
import { SeverityBadge } from '../components/Badges';
import type { RiskFinding } from '../types';

export const RiskDetectionPage: React.FC = () => {
  const { activeProject } = useWorkspace();
  const [risks, setRisks] = useState<RiskFinding[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRisks = async () => {
    if (!activeProject) return;
    setLoading(true);
    setError(null);
    try {
      const list = await api.listRisks(activeProject.id);
      setRisks(list);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRisks();
  }, [activeProject?.id]);

  if (!activeProject) return <NoWorkspaceBanner />;

  const reRunEngine = async () => {
    setLoading(true);
    setError(null);
    try {
      const updated = await api.analyzeRisks(activeProject.id);
      setRisks(updated);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Export Risk &amp; Error Detection</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Deterministic Python Rule Engine comparing actual extracted data across uploaded PDFs to flag mismatches, missing fields, and missing documents.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to="/documents"
            className="px-3.5 py-2 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-navy-900 hover:bg-slate-50"
          >
            Upload / Review PDFs
          </Link>
          <button
            onClick={reRunEngine}
            disabled={loading}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 text-white text-xs font-semibold hover:bg-navy-800 disabled:opacity-60"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Re-run Rule Engine
          </button>
        </div>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{error}</div>}

      {risks.length === 0 && !loading ? (
        <div className="card-enterprise p-8 text-center space-y-2">
          <CheckCircle2 className="w-8 h-8 text-teal-600 mx-auto" />
          <div className="text-base font-semibold text-navy-900">No Discrepancies Detected</div>
          <p className="text-xs text-slate-600 max-w-md mx-auto">
            All uploaded documents for this workspace currently pass deterministic cross-document checks.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {risks.map((r) => (
            <div key={r.id} className="card-enterprise p-5 space-y-3 border-l-4 border-l-red-600">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <AlertTriangle
                    className={`w-5 h-5 ${
                      r.severity === 'High'
                        ? 'text-red-600'
                        : r.severity === 'Medium'
                        ? 'text-amber-600'
                        : 'text-slate-500'
                    }`}
                  />
                  <h2 className="text-base font-bold text-navy-900">{r.risk_title}</h2>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono text-slate-500">{r.rule_code}</span>
                  <SeverityBadge severity={r.severity} />
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                  <span className="font-semibold text-slate-500 uppercase">Affected Document(s):</span>
                  <div className="mt-0.5 font-medium text-navy-900">{r.affected_document}</div>
                </div>
                <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                  <span className="font-semibold text-slate-500 uppercase">Conflicting Field:</span>
                  <div className="mt-0.5 font-medium text-navy-900">{r.conflicting_field}</div>
                </div>
              </div>

              <div className="p-3 rounded-lg bg-slate-900 text-slate-100 text-xs space-y-1">
                <div className="text-teal-400 font-semibold uppercase text-[11px]">Extracted Values Compared</div>
                {Object.entries(r.extracted_values || {}).map(([docLabel, val]) => (
                  <div key={docLabel} className="flex flex-wrap justify-between gap-2 border-b border-slate-800 py-1 last:border-0">
                    <span className="text-slate-300">{docLabel}</span>
                    <span className="font-mono font-semibold text-white">
                      {Array.isArray(val) ? val.join(', ') : String(val)}
                    </span>
                  </div>
                ))}
              </div>

              <div className="text-xs text-slate-700">
                <strong>Explanation:</strong> {r.explanation}
              </div>
              <div className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-xs text-teal-900">
                <strong>Recommended Corrective Action:</strong> {r.recommended_action}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
