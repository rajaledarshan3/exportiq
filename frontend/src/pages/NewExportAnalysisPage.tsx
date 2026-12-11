import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CheckCircle2, FolderPlus, Sparkles } from 'lucide-react';
import { api } from '../services/api';
import { useWorkspace } from '../context/WorkspaceContext';

export const NewExportAnalysisPage: React.FC = () => {
  const { refreshProjects } = useWorkspace();
  const navigate = useNavigate();

  const [form, setForm] = useState({
    title: '',
    product_name: '',
    origin_country: 'India',
    destination_country: 'United Arab Emirates',
    hs_code: '',
    product_category: 'Cosmetics & Perfumery',
    quantity: '100',
    unit: 'Units',
    declared_value: '4500',
    currency: 'USD',
    exporter_type: 'Manufacturer Exporter',
  });
  const [loadSampleDocs, setLoadSampleDocs] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const applyPerfumePreset = () => {
    setForm({
      title: 'Perfume Shipment: India -> UAE',
      product_name: 'Eau de Parfum Floral Essence 100ml',
      origin_country: 'India',
      destination_country: 'United Arab Emirates',
      hs_code: '33030040',
      product_category: 'Cosmetics & Perfumery',
      quantity: '100',
      unit: 'Units',
      declared_value: '4500',
      currency: 'USD',
      exporter_type: 'Manufacturer Exporter',
    });
    setLoadSampleDocs(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const created = await api.createProject({
        title: form.title.trim() || undefined,
        product_name: form.product_name.trim(),
        origin_country: form.origin_country.trim(),
        destination_country: form.destination_country.trim(),
        hs_code: form.hs_code.trim() || undefined,
        product_category: form.product_category.trim() || undefined,
        quantity: form.quantity ? Number(form.quantity) : undefined,
        unit: form.unit.trim() || undefined,
        declared_value: form.declared_value ? Number(form.declared_value) : undefined,
        currency: form.currency.trim() || undefined,
        exporter_type: form.exporter_type,
      });

      if (loadSampleDocs) {
        await api.loadSampleDocs(created.id);
      }

      await refreshProjects(created.id);
      navigate('/compliance');
    } catch (err: any) {
      setError(err.message || 'Failed to create export workspace.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">New Export Analysis</h1>
          <p className="text-sm text-slate-600 mt-1">
            Create a shared Export Workspace. All six modules (Copilot, Document Intelligence, Compliance, Incentives, Risks, and Reports) use this workspace automatically.
          </p>
        </div>
        <button
          type="button"
          onClick={applyPerfumePreset}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-teal-600 bg-teal-50 text-teal-800 text-xs font-semibold hover:bg-teal-100"
        >
          <Sparkles className="w-4 h-4" />
          Fill Perfume (India → UAE) Demo Preset
        </button>
      </div>

      {error && (
        <div className="p-4 rounded-xl border border-red-200 bg-red-50 text-sm text-red-700">{error}</div>
      )}

      <form onSubmit={handleSubmit} className="card-enterprise p-6 space-y-5">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              Workspace Title (Optional)
            </label>
            <input
              type="text"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="e.g., Dubai Perfume Consignment Dec 2026"
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              Product Name *
            </label>
            <input
              type="text"
              required
              value={form.product_name}
              onChange={(e) => setForm({ ...form, product_name: e.target.value })}
              placeholder="e.g., Eau de Parfum Floral Essence 100ml"
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              Origin Country *
            </label>
            <input
              type="text"
              required
              value={form.origin_country}
              onChange={(e) => setForm({ ...form, origin_country: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              Destination Country *
            </label>
            <input
              type="text"
              required
              value={form.destination_country}
              onChange={(e) => setForm({ ...form, destination_country: e.target.value })}
              placeholder="e.g., United Arab Emirates"
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              HS Code (Optional — AI/Rule Assisted)
            </label>
            <input
              type="text"
              value={form.hs_code}
              onChange={(e) => setForm({ ...form, hs_code: e.target.value })}
              placeholder="Leave blank for candidate suggestion (e.g., 33030040)"
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              Product Category
            </label>
            <select
              value={form.product_category}
              onChange={(e) => setForm({ ...form, product_category: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option>Cosmetics &amp; Perfumery</option>
              <option>Food &amp; Spices</option>
              <option>Textiles &amp; Apparel</option>
              <option>Pharmaceuticals</option>
              <option>General Merchandise</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              Quantity &amp; Unit
            </label>
            <div className="flex gap-2">
              <input
                type="number"
                value={form.quantity}
                onChange={(e) => setForm({ ...form, quantity: e.target.value })}
                className="w-1/2 px-3 py-2 text-sm border border-slate-200 rounded-lg"
              />
              <input
                type="text"
                value={form.unit}
                onChange={(e) => setForm({ ...form, unit: e.target.value })}
                className="w-1/2 px-3 py-2 text-sm border border-slate-200 rounded-lg"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              Declared Value &amp; Currency
            </label>
            <div className="flex gap-2">
              <input
                type="number"
                value={form.declared_value}
                onChange={(e) => setForm({ ...form, declared_value: e.target.value })}
                className="w-2/3 px-3 py-2 text-sm border border-slate-200 rounded-lg"
              />
              <input
                type="text"
                value={form.currency}
                onChange={(e) => setForm({ ...form, currency: e.target.value })}
                className="w-1/3 px-3 py-2 text-sm border border-slate-200 rounded-lg"
              />
            </div>
          </div>
        </div>

        <label className="flex items-start gap-2.5 p-3 rounded-lg bg-slate-50 border border-slate-200 cursor-pointer">
          <input
            type="checkbox"
            checked={loadSampleDocs}
            onChange={(e) => setLoadSampleDocs(e.target.checked)}
            className="mt-0.5 rounded border-slate-300 text-teal-600"
          />
          <span className="text-xs text-slate-700">
            <strong>Attach Sample Demonstration PDFs</strong> (Synthetic Commercial Invoice &amp; Packing List with deliberate quantity and currency discrepancies for immediate Rule Engine demonstration).
          </span>
        </label>

        <div className="flex justify-end gap-3 pt-2">
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-navy-900 text-white text-sm font-semibold hover:bg-navy-800 disabled:opacity-60"
          >
            {submitting ? (
              'Creating Workspace & Running Compliance...'
            ) : (
              <>
                <FolderPlus className="w-4 h-4" />
                Create Workspace &amp; Run Initial Compliance
              </>
            )}
          </button>
        </div>
      </form>

      <div className="card-enterprise p-4 flex items-start gap-3 bg-slate-50">
        <CheckCircle2 className="w-5 h-5 text-teal-600 shrink-0 mt-0.5" />
        <p className="text-xs text-slate-600">
          Creating a workspace saves the shipment profile in PostgreSQL and automatically initiates initial compliance checks so you can move seamlessly to Document Intelligence, Risk Detection, and Reporting.
        </p>
      </div>
    </div>
  );
};
