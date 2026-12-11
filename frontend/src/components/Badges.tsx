import React from 'react';

export const SampleBadge: React.FC<{ label?: string }> = ({ label = 'Sample Data' }) => (
  <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-amber-50 text-amber-800 border border-amber-200">
    {label}
  </span>
);

export const SeverityBadge: React.FC<{ severity: string }> = ({ severity }) => {
  const s = severity.toLowerCase();
  const cls =
    s === 'high'
      ? 'bg-red-50 text-red-700 border-red-200'
      : s === 'medium'
      ? 'bg-amber-50 text-amber-800 border-amber-200'
      : 'bg-slate-100 text-slate-700 border-slate-200';
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${cls}`}>
      {severity}
    </span>
  );
};

export const StatusPill: React.FC<{ text: string; tone?: 'teal' | 'navy' | 'amber' | 'red' | 'slate' }> = ({
  text,
  tone = 'slate',
}) => {
  const styles: Record<string, string> = {
    teal: 'bg-teal-50 text-teal-700 border-teal-200',
    navy: 'bg-slate-100 text-navy-900 border-slate-300',
    amber: 'bg-amber-50 text-amber-800 border-amber-200',
    red: 'bg-red-50 text-red-700 border-red-200',
    slate: 'bg-slate-100 text-slate-700 border-slate-200',
  };
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-md text-xs font-medium border ${styles[tone]}`}>
      {text}
    </span>
  );
};
