import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { WorkspaceProvider } from './context/WorkspaceContext';
import { AppLayout } from './layouts/AppLayout';
import { DashboardPage } from './pages/DashboardPage';
import { NewExportAnalysisPage } from './pages/NewExportAnalysisPage';
import { CopilotPage } from './pages/CopilotPage';
import { DocumentIntelligencePage } from './pages/DocumentIntelligencePage';
import { ComplianceIntelligencePage } from './pages/ComplianceIntelligencePage';
import { IncentiveDiscoveryPage } from './pages/IncentiveDiscoveryPage';
import { RiskDetectionPage } from './pages/RiskDetectionPage';
import { RegulatoryMonitorPage } from './pages/RegulatoryMonitorPage';
import { ExportReportsPage } from './pages/ExportReportsPage';
import { KnowledgeBasePage } from './pages/KnowledgeBasePage';
import { SettingsPage } from './pages/SettingsPage';

export function App() {
  return (
    <WorkspaceProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/new-analysis" element={<NewExportAnalysisPage />} />
            <Route path="/copilot" element={<CopilotPage />} />
            <Route path="/documents" element={<DocumentIntelligencePage />} />
            <Route path="/compliance" element={<ComplianceIntelligencePage />} />
            <Route path="/incentives" element={<IncentiveDiscoveryPage />} />
            <Route path="/risks" element={<RiskDetectionPage />} />
            <Route path="/regulatory-monitor" element={<RegulatoryMonitorPage />} />
            <Route path="/reports" element={<ExportReportsPage />} />
            <Route path="/knowledge-base" element={<KnowledgeBasePage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </WorkspaceProvider>
  );
}

export default App;
