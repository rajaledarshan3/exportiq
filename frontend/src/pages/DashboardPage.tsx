import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Award,
  BellRing,
  FileOutput,
  FileSearch,
  FolderPlus,
  Layers,
  MessageSquareText,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../services/api';
import { useWorkspace } from '../context/WorkspaceContext';
import { SampleBadge, SeverityBadge } from '../components/Badges';
import type { ExportProject } from '../types';

export const DashboardPage: React.FC = () => {
  const { setActiveProjectId } = useWorkspace();
  const navigate = useNavigate();
  const [data, setData] = useState<any>(null);
  const [projects, setProjects] = useState<ExportProject[]>([]);
  const [search, setSearch] = useState('');
  const [destFilter, setDestFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = async () => {
    setLoading(true);
    setError(null);
    try {
      const [dash, projList] = await Promise.all([
        api.dashboard(),
        api.listProjects({ search: search || undefined, destination: destFilter || undefined }),
      ]);
      setData(dash);
      setProjects(projList);
    } catch (err: any) {
      setError(err.message || 'Unable to load dashboard from backend API.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard();
  }, [search, destFilter]);

  const openWorkspace = (project: ExportProject, route = '/compliance') => {
    setActiveProjectId(project.id);
    navigate(route);
  };

  const metrics = data?.metrics || {};
  const riskChartData = data?.risk_breakdown || [];
  const barColors: Record<string, string> = {
    High: '#DC2626',
    Medium: '#D97706',
    Low: '#0D9488',
  };

  const metricCards = [
    { label: 'Export Workspaces', value: metrics.total_workspaces ?? 0, icon: Layers, sub: `${metrics.sample_workspaces ?? 0} sample demo` },
    { label: 'Documents Processed', value: metrics.documents_processed ?? 0, icon: FileSearch, sub: 'PyMuPDF & PaddleOCR' },
    { label: 'Detected Issues', value: metrics.detected_issues ?? 0, icon: AlertTriangle, sub: `${metrics.high_severity_issues ?? 0} high severity` },
    { label: 'Compliance Checks', value: metrics.compliance_checks_performed ?? 0, icon: ShieldCheck, sub: 'Rule-evaluated items' },
    { label: 'Potential Incentives', value: metrics.potential_incentive_matches ?? 0, icon: Award, sub: 'Schemes needing review' },
    { label: 'Regulatory Alerts', value: metrics.regulatory_alerts ?? 0, icon: BellRing, sub: 'Snapshot comparisons' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold text-navy-900">Export Intelligence Dashboard</h1>
            {(metrics.sample_workspaces ?? 0) > 0 && <SampleBadge label="Includes Sample Demo Data" />}
          </div>
          <p className="text-sm text-slate-600 mt-1">
            Real-time overview of export workspaces, extracted documents, deterministic risk findings, and regulatory alerts stored in PostgreSQL.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/new-analysis"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-medium hover:bg-navy-800"
          >
            <FolderPlus className="w-4 h-4" />
            New Export Analysis
          </Link>
          <Link
            to="/copilot"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-teal-600 text-teal-700 bg-teal-50 text-sm font-medium hover:bg-teal-100"
          >
            <MessageSquareText className="w-4 h-4" />
            Ask AI Copilot
          </Link>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl border border-red-200 bg-red-50 text-sm text-red-700">
          <strong>Backend / Database Notice:</strong> {error}. Verify PostgreSQL is running and configured in Settings.
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {metricCards.map(({ label, value, icon: Icon, sub }) => (
          <div key={label} className="card-enterprise p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</span>
              <Icon className="w-4 h-4 text-teal-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-navy-900">{loading ? '—' : value}</div>
            <div className="mt-1 text-xs text-slate-500">{sub}</div>
          </div>
        ))}
      </div>

      {/* Main Grid: Workspaces + Risk Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 card-enterprise p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-semibold text-navy-900">Export Workspaces</h2>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="w-4 h-4 text-slate-400 absolute left-2.5 top-2.5" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search product, title, HS..."
                  className="pl-8 pr-3 py-1.5 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>
              <input
                type="text"
                value={destFilter}
                onChange={(e) => setDestFilter(e.target.value)}
                placeholder="Filter destination..."
                className="px-3 py-1.5 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 w-40"
              />
            </div>
          </div>

          <div className="divide-y divide-slate-100">
            {projects.length === 0 ? (
              <div className="py-8 text-center text-sm text-slate-500">
                No matching export workspaces found. Create one in New Export Analysis.
              </div>
            ) : (
              projects.map((p) => (
                <div key={p.id} className="py-3.5 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-navy-900 text-sm">{p.title}</span>
                      {p.is_sample_demo && <SampleBadge label="Sample Demo" />}
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      {p.product_name} • {p.origin_country} → {p.destination_country} • HS: {p.hs_code || 'Unassigned'}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => openWorkspace(p, '/documents')}
                      className="px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700"
                    >
                      Documents
                    </button>
                    <button
                      onClick={() => openWorkspace(p, '/risks')}
                      className="px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700"
                    >
                      Risks
                    </button>
                    <button
                      onClick={() => openWorkspace(p, '/compliance')}
                      className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg bg-navy-900 text-white hover:bg-navy-800"
                    >
                      Open <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="card-enterprise p-5 flex flex-col">
          <h2 className="text-base font-semibold text-navy-900">Detected Risk Breakdown</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Actual findings produced by the Python Rule Engine across uploaded documents.
          </p>
          <div className="flex-1 min-h-[220px] mt-4">
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={riskChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="severity" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#475569' }} />
                <Tooltip />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {riskChartData.map((entry: any) => (
                    <Cell key={entry.severity} fill={barColors[entry.severity] || '#0B1F3A'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Bottom Grid: Alerts, Reports, Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card-enterprise p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-navy-900">Recent Regulatory Alerts</h2>
            <Link to="/regulatory-monitor" className="text-xs font-medium text-teal-700 hover:underline">
              View Monitor
            </Link>
          </div>
          <div className="space-y-3">
            {(data?.recent_alerts || []).length === 0 ? (
              <p className="text-xs text-slate-500">No regulatory alerts logged yet.</p>
            ) : (
              data.recent_alerts.map((al: any) => (
                <div key={al.id} className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="flex items-center justify-between gap-2">
                    <SeverityBadge severity={al.severity} />
                    {al.is_sample && <SampleBadge />}
                  </div>
                  <div className="text-xs font-semibold text-navy-900 mt-1.5">{al.title}</div>
                  <div className="text-[11px] text-slate-500 mt-1">
                    {new Date(al.alert_date).toLocaleDateString()}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="card-enterprise p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-navy-900">Recent Export Reports</h2>
            <Link to="/reports" className="text-xs font-medium text-teal-700 hover:underline">
              All Reports
            </Link>
          </div>
          <div className="space-y-3">
            {(data?.recent_reports || []).length === 0 ? (
              <p className="text-xs text-slate-500">
                No PDF reports generated yet. Open Export Reports to generate one.
              </p>
            ) : (
              data.recent_reports.map((rep: any) => (
                <div key={rep.id} className="p-3 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-navy-900 truncate">{rep.report_title}</div>
                    <div className="text-[11px] text-slate-500">
                      {new Date(rep.generated_at).toLocaleString()}
                    </div>
                  </div>
                  <a
                    href={api.downloadReportUrl(rep.id)}
                    className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded bg-navy-900 text-white text-xs font-medium hover:bg-navy-800"
                  >
                    <FileOutput className="w-3.5 h-3.5" /> PDF
                  </a>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="card-enterprise p-5">
          <h2 className="text-sm font-semibold text-navy-900 mb-3">Recent Activity</h2>
          <div className="space-y-2.5">
            {(data?.recent_activity || []).length === 0 ? (
              <p className="text-xs text-slate-500">No activity recorded yet.</p>
            ) : (
              data.recent_activity.map((act: any, idx: number) => (
                <div key={idx} className="text-xs border-l-2 border-teal-500 pl-3 py-1">
                  <div className="flex items-center gap-2 font-medium text-navy-900">
                    <span className="truncate">{act.title}</span>
                    {act.is_sample && <SampleBadge label="Sample" />}
                  </div>
                  <div className="text-slate-500 truncate">{act.detail}</div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
