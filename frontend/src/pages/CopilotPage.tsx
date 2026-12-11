import React, { useEffect, useState } from 'react';
import { BookOpen, ExternalLink, Loader2, MessageSquareText, Send } from 'lucide-react';
import { api } from '../services/api';
import { useWorkspace } from '../context/WorkspaceContext';
import { SampleBadge, StatusPill } from '../components/Badges';
import type { CitationItem } from '../types';

interface MessageItem {
  role: 'user' | 'assistant';
  content: string;
  citations?: CitationItem[];
  confidence_note?: string;
  grounding_status?: string;
  gemini_used?: boolean;
}

const SUGGESTED_QUESTIONS = [
  'What documents are generally required to export perfume from India to UAE?',
  'What UAE Dubai Municipality labeling and registration rules apply to imported perfumes?',
  'Which Indian export incentive schemes like RoDTEP or Duty Drawback could be relevant?',
  'What dangerous goods or MSDS requirements apply to alcohol-based perfume air shipments?',
];

export const CopilotPage: React.FC = () => {
  const { activeProject } = useWorkspace();
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeCitations, setActiveCitations] = useState<CitationItem[]>([]);

  useEffect(() => {
    setSessionId(null);
    setMessages([]);
    setActiveCitations([]);
  }, [activeProject?.id]);

  const sendQuestion = async (questionText: string) => {
    const q = questionText.trim();
    if (!q || loading) return;

    setError(null);
    setMessages((prev) => [...prev, { role: 'user', content: q }]);
    setInput('');
    setLoading(true);

    try {
      const res = await api.askCopilot({
        project_id: activeProject?.id ?? null,
        session_id: sessionId,
        question: q,
      });
      setSessionId(res.session_id);
      setActiveCitations(res.citations || []);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.answer,
          citations: res.citations,
          confidence_note: res.confidence_note,
          grounding_status: res.grounding_status,
          gemini_used: res.gemini_used,
        },
      ]);
    } catch (err: any) {
      setError(err.message || 'Failed to query AI Export Copilot.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">AI Export Copilot</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            RAG-grounded export regulatory assistant backed by PostgreSQL vector retrieval and Google Gemini. Never fabricates official rules or rates.
          </p>
        </div>
        {activeProject && (
          <StatusPill
            text={`Context: ${activeProject.product_name} (${activeProject.origin_country} → ${activeProject.destination_country})`}
            tone="teal"
          />
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Chat Panel */}
        <div className="lg:col-span-2 card-enterprise flex flex-col h-[620px]">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between bg-slate-50 rounded-t-xl">
            <div className="flex items-center gap-2 text-sm font-semibold text-navy-900">
              <MessageSquareText className="w-4 h-4 text-teal-600" />
              Session Conversation
            </div>
            {sessionId && <span className="text-xs text-slate-500">Session #{sessionId}</span>}
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {messages.length === 0 ? (
              <div className="py-8 space-y-4">
                <p className="text-sm text-slate-600 text-center max-w-md mx-auto">
                  Ask an export compliance, documentation, or incentive question. ExportIQ retrieves matching PostgreSQL knowledge chunks before generating an answer.
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {SUGGESTED_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      onClick={() => sendQuestion(q)}
                      className="text-left p-3 rounded-lg border border-slate-200 bg-slate-50 hover:border-teal-500 hover:bg-teal-50/40 text-xs text-navy-900 font-medium transition-colors"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m, idx) => (
                <div
                  key={idx}
                  className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
                >
                  <div
                    className={`max-w-[88%] rounded-xl px-4 py-3 text-sm whitespace-pre-wrap ${
                      m.role === 'user'
                        ? 'bg-navy-900 text-white'
                        : 'bg-slate-100 text-slate-900 border border-slate-200'
                    }`}
                  >
                    {m.content}
                  </div>
                  {m.role === 'assistant' && m.confidence_note && (
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                      <span>{m.confidence_note}</span>
                      {m.citations && m.citations.length > 0 && (
                        <button
                          onClick={() => setActiveCitations(m.citations || [])}
                          className="text-teal-700 font-medium hover:underline"
                        >
                          View {m.citations.length} source(s)
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ))
            )}
            {loading && (
              <div className="flex items-center gap-2 text-sm text-slate-500">
                <Loader2 className="w-4 h-4 animate-spin text-teal-600" />
                Retrieving PostgreSQL knowledge chunks &amp; generating grounded response...
              </div>
            )}
          </div>

          {error && (
            <div className="mx-4 mb-2 px-3 py-2 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">
              {error}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuestion(input);
            }}
            className="p-3 border-t border-slate-200 flex gap-2"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about export documents, UAE Montaji, HS 3303, RoDTEP, CEPA..."
              className="flex-1 px-3.5 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-medium hover:bg-navy-800 disabled:opacity-50"
            >
              <Send className="w-4 h-4" />
              Ask
            </button>
          </form>
        </div>

        {/* Retrieved Citations Panel */}
        <div className="card-enterprise p-4 h-[620px] flex flex-col">
          <div className="flex items-center gap-2 pb-3 border-b border-slate-200">
            <BookOpen className="w-4 h-4 text-teal-600" />
            <h2 className="text-sm font-semibold text-navy-900">Retrieved Official References</h2>
          </div>
          <div className="flex-1 overflow-y-auto pt-3 space-y-3">
            {activeCitations.length === 0 ? (
              <p className="text-xs text-slate-500">
                Retrieved PostgreSQL knowledge chunks and citations for the current response will appear here.
              </p>
            ) : (
              activeCitations.map((c) => (
                <div key={c.chunk_id} className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-1.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="text-xs font-semibold text-navy-900">{c.document_title}</div>
                    {c.is_sample && <SampleBadge label="Sample" />}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                    <span>{c.department}</span>
                    <span>•</span>
                    <span>Score: {(c.similarity * 100).toFixed(0)}%</span>
                  </div>
                  <p className="text-xs text-slate-700 line-clamp-4">{c.excerpt}</p>
                  {c.official_url && (
                    <a
                      href={c.official_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-teal-700 hover:underline"
                    >
                      Official Reference <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
