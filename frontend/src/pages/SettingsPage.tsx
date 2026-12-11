import React, { useEffect, useState } from 'react';
import { Database, KeyRound, Settings, Shield } from 'lucide-react';
import { api } from '../services/api';
import { StatusPill } from '../components/Badges';

export const SettingsPage: React.FC = () => {
  const [status, setStatus] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .settingsStatus()
      .then(setStatus)
      .catch((err: any) => setError(err.message));
  }, []);

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Platform Settings &amp; Diagnostics</h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Backend PostgreSQL + pgvector configuration, Gemini API key status (server-side only), and security limits.
        </p>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{error}</div>}

      {status && (
        <div className="space-y-4">
          <div className="card-enterprise p-5 space-y-3">
            <div className="flex items-center gap-2 text-base font-semibold text-navy-900">
              <Database className="w-4 h-4 text-teal-600" />
              PostgreSQL &amp; pgvector Status
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-slate-500">Connection</div>
                <div className="mt-1">
                  <StatusPill
                    text={status.database?.connected ? `Connected (${status.database?.database_name})` : 'Disconnected'}
                    tone={status.database?.connected ? 'teal' : 'red'}
                  />
                </div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-slate-500">pgvector Extension</div>
                <div className="mt-1">
                  <StatusPill
                    text={status.database?.pgvector_enabled ? 'Enabled (Native VECTOR 768)' : 'Not Installed (JSONB Fallback)'}
                    tone={status.database?.pgvector_enabled ? 'teal' : 'amber'}
                  />
                </div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-slate-500">Knowledge Chunks / Vectors</div>
                <div className="mt-1 font-semibold text-navy-900">
                  {status.knowledge_chunks} chunks / {status.vector_embeddings} embeddings
                </div>
              </div>
            </div>

            {status.database?.error && (
              <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-800">
                <strong>PostgreSQL Error:</strong> {status.database.error}
              </div>
            )}

            {status.pgvector_install_instructions && (
              <div className="p-3.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1">
                <div className="font-semibold">pgvector Installation &amp; Configuration Steps:</div>
                {status.pgvector_install_instructions.map((line: string, i: number) => (
                  <div key={i}>{line}</div>
                ))}
              </div>
            )}
          </div>

          <div className="card-enterprise p-5 space-y-3">
            <div className="flex items-center gap-2 text-base font-semibold text-navy-900">
              <KeyRound className="w-4 h-4 text-teal-600" />
              Google Gemini AI Configuration (Backend `.env` Only)
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-slate-500">GEMINI_API_KEY</div>
                <div className="mt-1">
                  <StatusPill
                    text={status.gemini_configured ? 'Configured on Backend' : 'Not Configured'}
                    tone={status.gemini_configured ? 'teal' : 'amber'}
                  />
                </div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-slate-500">Chat Model</div>
                <div className="mt-1 font-mono font-semibold text-navy-900">{status.gemini_chat_model}</div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-slate-500">Embedding Model</div>
                <div className="mt-1 font-mono font-semibold text-navy-900">{status.gemini_embedding_model}</div>
              </div>
            </div>
          </div>

          <div className="card-enterprise p-5 space-y-2 text-xs text-slate-600">
            <div className="flex items-center gap-2 text-base font-semibold text-navy-900">
              <Shield className="w-4 h-4 text-teal-600" />
              Security &amp; Validation Controls
            </div>
            <p>• API keys are stored strictly in backend `.env` and never exposed in frontend code.</p>
            <p>• PDF uploads are validated for `.pdf` extension, `%PDF` magic header, and size limit ({status.max_upload_size_mb} MB max).</p>
            <p>• Uploaded files are isolated inside `backend/uploads/` separate from public web assets.</p>
            <p>• ExportIQ maintains a dedicated `exportiq` database and never modifies existing `ProcureAI` databases.</p>
          </div>
        </div>
      )}
    </div>
  );
};
