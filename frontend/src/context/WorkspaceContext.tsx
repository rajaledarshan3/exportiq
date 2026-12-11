import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';
import type { ExportProject } from '../types';

interface WorkspaceContextValue {
  projects: ExportProject[];
  activeProject: ExportProject | null;
  setActiveProjectId: (id: number) => void;
  refreshProjects: (selectId?: number) => Promise<void>;
  health: any;
  loading: boolean;
}

const WorkspaceContext = createContext<WorkspaceContextValue>({
  projects: [],
  activeProject: null,
  setActiveProjectId: () => {},
  refreshProjects: async () => {},
  health: null,
  loading: true,
});

export const WorkspaceProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [projects, setProjects] = useState<ExportProject[]>([]);
  const [activeId, setActiveId] = useState<number | null>(() => {
    const saved = localStorage.getItem('exportiq_active_project_id');
    return saved ? Number(saved) : null;
  });
  const [health, setHealth] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const refreshProjects = useCallback(async (selectId?: number) => {
    try {
      const [projList, healthRes] = await Promise.all([
        api.listProjects().catch(() => [] as ExportProject[]),
        api.health().catch(() => null),
      ]);
      setProjects(projList);
      setHealth(healthRes);

      if (selectId) {
        setActiveId(selectId);
        localStorage.setItem('exportiq_active_project_id', String(selectId));
      } else if (projList.length > 0) {
        setActiveId((prev) => {
          const valid = prev && projList.some((p) => p.id === prev);
          const chosen = valid ? prev! : projList[0].id;
          localStorage.setItem('exportiq_active_project_id', String(chosen));
          return chosen;
        });
      } else {
        setActiveId(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshProjects();
  }, [refreshProjects]);

  const setActiveProjectId = (id: number) => {
    setActiveId(id);
    localStorage.setItem('exportiq_active_project_id', String(id));
  };

  const activeProject = projects.find((p) => p.id === activeId) || projects[0] || null;

  return (
    <WorkspaceContext.Provider
      value={{
        projects,
        activeProject,
        setActiveProjectId,
        refreshProjects,
        health,
        loading,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
};

export const useWorkspace = () => useContext(WorkspaceContext);
