import React, { useEffect, useState } from 'react';
import { Award, CheckCircle2, ExternalLink, HelpCircle, XCircle } from 'lucide-react';
import { api } from '../services/api';
import { useWorkspace } from '../context/WorkspaceContext';
import { NoWorkspaceBanner } from '../components/NoWorkspaceBanner';
import { SampleBadge, StatusPill } from '../components/Badges';
import type { IncentiveMatch } from '../types';

export const IncentiveDiscoveryPage: React.FC = () => {
  const { activeProject } = useWorkspace();
  const [schemes, setSchemes] = useState<IncentiveMatch[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeProject) return;
    setLoading(true);
    setError(null);
    api
      .getIncentives(activeProject.id)
      .then(setSchemes)
      .catch((err: any) => setError(err.message))
      .finally(() => setLoading(false));
  }, [activeProject?.id]);

  if (!activeProject) return <NoWorkspaceBanner />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Government Incentive Discovery</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Configurable Python eligibility engine evaluating RoDTEP, Duty Drawback, Advance Authorisation, and EPCG against your export workspace. Scheme rates are never fabricated.
          </p>
        </div>
        <StatusPill text={`Workspace: ${activeProject.product_name}`} tone="navy" />
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{error}</div>}
      {loading && <div className="text-sm text-slate-500">Evaluating incentive eligibility conditions...</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {schemes.map((sc) => {
          const tone = sc.overall_status.includes('Not Applicable')
            ? 'red'
            : sc.overall_status.includes('Conditions Satisfied')
            ? 'teal'
            : 'amber';

          return (
            <div key={sc.scheme_code} className="card-enterprise p-5 space-y-4 flex flex-col justify-between">
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <Award className="w-4 h-4 text-teal-600 shrink-0" />
                      <h2 className="text-base font-bold text-navy-900">{sc.scheme_name}</h2>
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5">{sc.administering_body}</div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {sc.is_sample && <SampleBadge label="Sample Rule" />}
                  </div>
                </div>

                <div>
                  <StatusPill text={sc.overall_status} tone={tone} />
                </div>

                <p className="text-xs text-slate-700">{sc.summary}</p>

                <div className="space-y-2 pt-1">
                  <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Eligibility Condition Checks
                  </div>
                  {sc.matched_conditions.map((cond) => (
                    <div
                      key={cond.condition_key}
                      className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 flex items-start gap-2.5 text-xs"
                    >
                      {cond.status === 'Satisfied' ? (
                        <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                      ) : cond.status === 'Not Met' ? (
                        <XCircle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
                      ) : (
                        <HelpCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                      )}
                      <div>
                        <div className="font-semibold text-navy-900">
                          {cond.condition_label} — <span className="text-slate-600">{cond.status}</span>
                        </div>
                        <div className="text-slate-600 mt-0.5">{cond.detail}</div>
                      </div>
                    </div>
                  ))}
                </div>

                {sc.missing_information.length > 0 && (
                  <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1">
                    <div className="font-semibold">Additional Information Needed:</div>
                    <ul className="list-disc pl-4 space-y-0.5">
                      {sc.missing_information.map((m, i) => (
                        <li key={i}>{m}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              <div className="pt-3 border-t border-slate-100 space-y-1.5">
                <p className="text-[11px] text-slate-500 italic">{sc.disclaimer}</p>
                {sc.official_source_url && (
                  <a
                    href={sc.official_source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline"
                  >
                    {sc.official_source_title} <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
