import React from 'react';
import { Link } from 'react-router-dom';
import { FolderPlus } from 'lucide-react';

export const NoWorkspaceBanner: React.FC = () => (
  <div className="card-enterprise p-8 text-center">
    <h2 className="text-lg font-semibold text-navy-900">No Active Export Workspace Selected</h2>
    <p className="mt-1 text-sm text-slate-600 max-w-lg mx-auto">
      Create an export workspace (for example, exporting Perfume from India to UAE) to share product, HS code,
      and document intelligence across all ExportIQ modules.
    </p>
    <Link
      to="/new-analysis"
      className="mt-4 inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-medium hover:bg-navy-800"
    >
      <FolderPlus className="w-4 h-4" />
      New Export Analysis
    </Link>
  </div>
);
