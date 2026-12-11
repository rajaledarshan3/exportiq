import React, { useEffect, useState } from 'react';
import { Download, FileOutput, Loader2 } from 'lucide-react';
import { api } from '../services/api';
import { useWorkspace } from '../context/WorkspaceContext';
import { NoWorkspaceBanner } from '../components/NoWorkspaceBanner';
import type { GeneratedReport } from '../types';

export const ExportReportsPage: React.FC = () => {
  const { activeProject } = useWorkspace();
  const [reports, setReports] = useState<GeneratedReport[]>([]);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReports = async () => {
    try {
      const list = await api.listReports(activeProject?.id);
      setReports(list);
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadReports();
  }, [activeProject?.id]);

  if (!activeProject) return <NoWorkspaceBanner />;

  const handleGenerate = async () => {
    setGenerating(true);
    setError(null);
    try {
      await api.generateReport(activeProject.id);
      await loadReports();
    } catch (err: any) {
      setError(err.message || 'Failed to generate Export Intelligence Report.');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Export Intelligence Reports</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Generate a downloadable, consolidated PDF report compiling actual project details, extracted fields, missing fields, compliance checks, risk findings, incentives, and regulatory updates.
          </p>
        </div>
        <button
          onClick={handleGenerate}
          disabled={generating}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-navy-900 text-white text-sm font-semibold hover:bg-navy-800 disabled:opacity-60"
        >
          {generating ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileOutput className="w-4 h-4" />}
          {generating ? 'Compiling PDF Report...' : 'Generate Consolidated PDF Report'}
        </button>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{error}</div>}

      <div className="card-enterprise p-5 space-y-3">
        <h2 className="text-base font-semibold text-navy-900">
          Generated Reports for {activeProject.title} ({reports.length})
        </h2>
        {reports.length === 0 ? (
          <p className="text-sm text-slate-500 py-6 text-center">
            No reports generated yet for this workspace. Click "Generate Consolidated PDF Report" above to build one now.
          </p>
        ) : (
          <div className="divide-y divide-slate-100">
            {reports.map((rep) => (
              <div key={rep.id} className="py-3.5 flex flex-wrap items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="text-sm font-semibold text-navy-900">{rep.report_title}</div>
                  <div className="text-xs text-slate-500">
                    Generated: {new Date(rep.generated_at).toLocaleString()} • Docs:{' '}
                    {String(rep.summary_json?.documents_count ?? 0)} • Risks:{' '}
                    {String(rep.summary_json?.risk_count ?? 0)} (High:{' '}
                    {String(rep.summary_json?.high_risk_count ?? 0)}) • Compliance Checks:{' '}
                    {String(rep.summary_json?.compliance_checks ?? 0)}
                  </div>
                </div>
                <a
                  href={api.downloadReportUrl(rep.id)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700"
                >
                  <Download className="w-4 h-4" />
                  Download PDF
                </a>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
