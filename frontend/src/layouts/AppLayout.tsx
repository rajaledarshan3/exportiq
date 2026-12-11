import React, { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  AlertTriangle,
  Award,
  BellRing,
  BookOpen,
  FileCheck2,
  FileOutput,
  FileSearch,
  FolderPlus,
  LayoutDashboard,
  Menu,
  MessageSquareText,
  Settings,
  ShieldCheck,
  X,
} from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { SampleBadge } from '../components/Badges';

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/new-analysis', label: 'New Export Analysis', icon: FolderPlus },
  { to: '/copilot', label: 'AI Export Copilot', icon: MessageSquareText },
  { to: '/documents', label: 'Document Intelligence', icon: FileSearch },
  { to: '/compliance', label: 'Compliance Intelligence', icon: ShieldCheck },
  { to: '/incentives', label: 'Incentive Discovery', icon: Award },
  { to: '/risks', label: 'Risk & Error Detection', icon: AlertTriangle },
  { to: '/regulatory-monitor', label: 'Regulatory Update Monitor', icon: BellRing },
  { to: '/reports', label: 'Export Reports', icon: FileOutput },
  { to: '/knowledge-base', label: 'Knowledge Base', icon: BookOpen },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export const AppLayout: React.FC = () => {
  const { projects, activeProject, setActiveProjectId, health } = useWorkspace();
  const [mobileOpen, setMobileOpen] = useState(false);

  const dbConnected = health?.database?.connected;
  const geminiReady = health?.gemini_configured;

  const sidebarContent = (
    <div className="flex flex-col h-full bg-navy-900 text-slate-100 w-64">
      <div className="px-5 py-5 border-b border-navy-800 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-teal-600 flex items-center justify-center text-white font-bold text-sm">
            IQ
          </div>
          <div>
            <div className="text-base font-bold tracking-tight text-white">ExportIQ</div>
            <div className="text-[11px] text-teal-400 font-medium">Trade Compliance Platform</div>
          </div>
        </div>
        <button
          onClick={() => setMobileOpen(false)}
          className="lg:hidden text-slate-300 hover:text-white"
          aria-label="Close navigation"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-teal-600 text-white'
                  : 'text-slate-300 hover:bg-navy-800 hover:text-white'
              }`
            }
          >
            <Icon className="w-4 h-4 shrink-0" />
            <span className="truncate">{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="p-4 border-t border-navy-800 text-xs space-y-2">
        <div className="flex items-center justify-between text-slate-300">
          <span>PostgreSQL</span>
          <span className={dbConnected ? 'text-teal-400 font-medium' : 'text-amber-400 font-medium'}>
            {dbConnected ? 'Connected' : 'Not Connected'}
          </span>
        </div>
        <div className="flex items-center justify-between text-slate-300">
          <span>Gemini AI</span>
          <span className={geminiReady ? 'text-teal-400 font-medium' : 'text-amber-400 font-medium'}>
            {geminiReady ? 'Configured' : 'Key Missing'}
          </span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block shrink-0">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10">{sidebarContent}</div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-slate-200 px-4 lg:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded-lg border border-slate-200 text-slate-700"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="flex items-center gap-2">
              <FileCheck2 className="w-4 h-4 text-teal-600 hidden sm:block" />
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Active Workspace
              </span>
              {projects.length > 0 ? (
                <select
                  value={activeProject?.id ?? ''}
                  onChange={(e) => setActiveProjectId(Number(e.target.value))}
                  className="text-sm font-semibold text-navy-900 bg-slate-50 border border-slate-200 rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-teal-500"
                >
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.title}
                    </option>
                  ))}
                </select>
              ) : (
                <span className="text-sm text-slate-500">None selected</span>
              )}
              {activeProject?.is_sample_demo && <SampleBadge label="Sample Demo" />}
            </div>
          </div>

          {activeProject && (
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
              <span className="px-2.5 py-1 rounded-md bg-slate-100 border border-slate-200 font-medium text-navy-900">
                {activeProject.origin_country} → {activeProject.destination_country}
              </span>
              <span className="px-2.5 py-1 rounded-md bg-teal-50 border border-teal-200 font-medium text-teal-700">
                HS: {activeProject.hs_code || 'Pending'}
              </span>
            </div>
          )}
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
