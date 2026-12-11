import React, { useEffect, useState } from 'react';
import { BellRing, ExternalLink, Plus, RefreshCw, Upload } from 'lucide-react';
import { api } from '../services/api';
import { SampleBadge, SeverityBadge, StatusPill } from '../components/Badges';
import type { RegulatoryAlert, RegulatorySource } from '../types';

export const RegulatoryMonitorPage: React.FC = () => {
  const [sources, setSources] = useState<RegulatorySource[]>([]);
  const [alerts, setAlerts] = useState<RegulatoryAlert[]>([]);
  const [newSource, setNewSource] = useState({
    title: '',
    url: '',
    department: 'DGFT',
    category: 'DGFT',
    country_scope: 'India',
    initial_content: '',
  });
  const [selectedSourceId, setSelectedSourceId] = useState<number | null>(null);
  const [snapshotFile, setSnapshotFile] = useState<File | null>(null);
  const [snapshotText, setSnapshotText] = useState('');
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadMonitor = async () => {
    try {
      const [srcs, alts] = await Promise.all([
        api.listRegulatorySources(),
        api.listRegulatoryAlerts(),
      ]);
      setSources(srcs);
      setAlerts(alts);
      if (srcs.length > 0 && selectedSourceId === null) {
        setSelectedSourceId(srcs[0].id);
      }
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadMonitor();
  }, []);

  const handleAddSource = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.createRegulatorySource({
        ...newSource,
        url: newSource.url.trim() || null,
        initial_content: newSource.initial_content.trim() || null,
      });
      setStatusMsg(`Registered "${res.source.title}" — Status: ${res.source.check_status}`);
      setNewSource({ title: '', url: '', department: 'DGFT', category: 'DGFT', country_scope: 'India', initial_content: '' });
      await loadMonitor();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRefresh = async (sourceId: number) => {
    setBusy(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.refreshRegulatorySource(sourceId);
      setStatusMsg(
        res.ok
          ? `Source #${sourceId} checked: ${res.status}`
          : `Source #${sourceId} retrieval status: ${res.status} (${res.error || 'Access restricted'})`,
      );
      await loadMonitor();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleUploadSnapshot = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSourceId) return;
    setBusy(true);
    setError(null);
    setStatusMsg(null);
    try {
      const fd = new FormData();
      if (snapshotFile) fd.append('file', snapshotFile);
      if (snapshotText.trim()) fd.append('content_text', snapshotText.trim());
      const res = await api.uploadSourceSnapshot(selectedSourceId, fd);
      setStatusMsg(
        res.alert_created
          ? `Change detected! Generated Alert #${res.alert_id}: ${res.change_summary}`
          : `Snapshot recorded: ${res.status}`,
      );
      setSnapshotFile(null);
      setSnapshotText('');
      await loadMonitor();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Regulatory Update Monitor</h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Registry of DGFT, CBIC, incentive portals, and UAE regulatory sources with SHA-256 snapshot versioning, diff detection, and accurate retrieval status reporting.
        </p>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{error}</div>}
      {statusMsg && <div className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-sm text-teal-800">{statusMsg}</div>}

      {/* Official Source Registry */}
      <div className="card-enterprise p-5 space-y-4">
        <h2 className="text-base font-semibold text-navy-900">Official Source Registry ({sources.length})</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500 uppercase">
                <th className="py-2 pr-3">Source Title</th>
                <th className="py-2 pr-3">Department / Category</th>
                <th className="py-2 pr-3">Snapshots</th>
                <th className="py-2 pr-3">Retrieval Status</th>
                <th className="py-2 pr-3">Last Checked</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sources.map((s) => (
                <tr key={s.id}>
                  <td className="py-2.5 pr-3">
                    <div className="flex items-center gap-2 font-semibold text-navy-900">
                      <span>{s.title}</span>
                      {s.is_sample && <SampleBadge label="Sample" />}
                    </div>
                    {s.url && (
                      <a
                        href={s.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] text-teal-700 hover:underline"
                      >
                        {s.url} <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                    {s.last_error && (
                      <div className="text-[11px] text-red-600 mt-0.5">Error: {s.last_error}</div>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 text-slate-600">
                    <div>{s.department}</div>
                    <div className="text-[11px] text-slate-400">{s.category}</div>
                  </td>
                  <td className="py-2.5 pr-3 font-mono text-slate-700">{s.version_count}</td>
                  <td className="py-2.5 pr-3">
                    <StatusPill
                      text={s.check_status}
                      tone={s.check_status.includes('Failed') ? 'red' : s.check_status.includes('Change') ? 'amber' : 'teal'}
                    />
                  </td>
                  <td className="py-2.5 pr-3 text-slate-500">
                    {s.last_checked_at ? new Date(s.last_checked_at).toLocaleString() : 'Never'}
                  </td>
                  <td className="py-2.5">
                    <button
                      onClick={() => handleRefresh(s.id)}
                      disabled={busy}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 font-medium text-navy-900"
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                      Refresh
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Source + Upload Updated Snapshot for Comparison */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={handleAddSource} className="card-enterprise p-5 space-y-3">
          <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-2">
            <Plus className="w-4 h-4 text-teal-600" />
            Add Official Regulatory Source
          </h2>
          <input
            required
            value={newSource.title}
            onChange={(e) => setNewSource({ ...newSource, title: e.target.value })}
            placeholder="Source title (e.g., DGFT Trade Notice on Perfumery)"
            className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
          />
          <input
            value={newSource.url}
            onChange={(e) => setNewSource({ ...newSource, url: e.target.value })}
            placeholder="Official URL (optional, e.g., https://www.dgft.gov.in/...)"
            className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
          />
          <div className="grid grid-cols-2 gap-2">
            <input
              required
              value={newSource.department}
              onChange={(e) => setNewSource({ ...newSource, department: e.target.value })}
              placeholder="Department (DGFT / CBIC)"
              className="px-3 py-2 text-sm border border-slate-200 rounded-lg"
            />
            <select
              value={newSource.category}
              onChange={(e) => setNewSource({ ...newSource, category: e.target.value })}
              className="px-3 py-2 text-sm border border-slate-200 rounded-lg"
            >
              <option>DGFT</option>
              <option>CBIC</option>
              <option>Government Export Incentive Portals</option>
              <option>Destination-Country Regulatory Sources</option>
            </select>
          </div>
          <textarea
            rows={2}
            value={newSource.initial_content}
            onChange={(e) => setNewSource({ ...newSource, initial_content: e.target.value })}
            placeholder="Optional baseline regulatory text (if URL is gated or offline)"
            className="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg"
          />
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-navy-900 text-white text-xs font-semibold hover:bg-navy-800"
          >
            Register Source
          </button>
        </form>

        <form onSubmit={handleUploadSnapshot} className="card-enterprise p-5 space-y-3">
          <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-2">
            <Upload className="w-4 h-4 text-teal-600" />
            Upload Regulatory PDF / Text Snapshot to Detect Changes
          </h2>
          <select
            value={selectedSourceId ?? ''}
            onChange={(e) => setSelectedSourceId(Number(e.target.value))}
            className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
          >
            {sources.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
          <input
            type="file"
            accept=".pdf,application/pdf"
            onChange={(e) => setSnapshotFile(e.target.files?.[0] || null)}
            className="block w-full text-xs border border-slate-200 rounded-lg p-1.5"
          />
          <textarea
            rows={2}
            value={snapshotText}
            onChange={(e) => setSnapshotText(e.target.value)}
            placeholder="Or paste updated regulatory notice text to compare against the previous snapshot..."
            className="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg"
          />
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700"
          >
            Compare &amp; Record Snapshot
          </button>
        </form>
      </div>

      {/* Dated Regulatory Alerts */}
      <div className="card-enterprise p-5 space-y-3">
        <div className="flex items-center gap-2">
          <BellRing className="w-4 h-4 text-teal-600" />
          <h2 className="text-base font-semibold text-navy-900">Dated Regulatory Change Alerts ({alerts.length})</h2>
        </div>
        {alerts.length === 0 ? (
          <p className="text-xs text-slate-500">No regulatory changes detected yet.</p>
        ) : (
          <div className="space-y-3">
            {alerts.map((al) => (
              <div key={al.id} className="p-4 rounded-lg border border-slate-200 bg-slate-50 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-navy-900">{al.title}</span>
                    {al.is_sample && <SampleBadge label="Sample Alert" />}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-slate-500">
                      {new Date(al.alert_date).toLocaleString()}
                    </span>
                    <SeverityBadge severity={al.severity} />
                  </div>
                </div>
                <div className="text-xs text-slate-700">
                  <strong>Change Summary:</strong> {al.change_summary}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {al.affected_topics.map((t) => (
                    <StatusPill key={t} text={t} tone="teal" />
                  ))}
                </div>
                {(al.previous_excerpt || al.new_excerpt) && (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-[11px]">
                    <div className="p-2 rounded bg-red-50 border border-red-200 text-red-900">
                      <strong>Previous Excerpt:</strong> {al.previous_excerpt || '—'}
                    </div>
                    <div className="p-2 rounded bg-teal-50 border border-teal-200 text-teal-900">
                      <strong>Updated Excerpt:</strong> {al.new_excerpt || '—'}
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
