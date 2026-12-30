import { useCallback, useEffect, useRef, useState } from "react";
import {
  cancelRun,
  createRun,
  deleteRun,
  fetchHealth,
  getRun,
  listRuns,
  regenerateDraft,
  saveDraftEdit,
  subscribeToRunEvents,
} from "./api/client";
import { Shell } from "./components/Shell";
import { EditorPage } from "./pages/EditorPage";
import { HistoryPage } from "./pages/HistoryPage";
import { PipelinePage } from "./pages/PipelinePage";
import { ResearchDeskPage } from "./pages/ResearchDeskPage";
import { WorkspacePage } from "./pages/WorkspacePage";
import type {
  AppPage,
  ConfigStatus,
  ContentTone,
  CreateRunRequest,
  DraftVersion,
  RunDetail,
  RunSummary,
  WorkflowEvent,
} from "./types/editorial";

const VALID_PAGES: AppPage[] = ["workspace", "pipeline", "research", "editor", "history"];

function parseHash(): { page: AppPage; runId: string | null } {
  const raw = window.location.hash.replace(/^#\/?/, "");
  const parts = raw.split("/").filter(Boolean);
  if (parts[0] === "run" && parts[1]) {
    const pageCandidate = parts[2] as AppPage;
    return {
      runId: decodeURIComponent(parts[1]),
      page: VALID_PAGES.includes(pageCandidate) ? pageCandidate : "pipeline",
    };
  }
  const pageCandidate = parts[0] as AppPage;
  return {
    page: VALID_PAGES.includes(pageCandidate) ? pageCandidate : "workspace",
    runId: null,
  };
}

function writeHash(page: AppPage, runId: string | null) {
  const next =
    runId && (page === "pipeline" || page === "research" || page === "editor")
      ? `#/run/${encodeURIComponent(runId)}/${page}`
      : `#/${page}`;
  if (window.location.hash !== next) {
    window.history.replaceState(null, "", next);
  }
}

export function App() {
  const initial = parseHash();
  const [activePage, setActivePage] = useState<AppPage>(initial.page);
  const [activeRunId, setActiveRunId] = useState<string | null>(initial.runId);
  const [activeRun, setActiveRun] = useState<RunDetail | null>(null);
  const [config, setConfig] = useState<ConfigStatus | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [loadingRuns, setLoadingRuns] = useState(true);
  const [sseConnected, setSseConnected] = useState(false);

  const unsubscribeRef = useRef<(() => void) | null>(null);

  const refreshHealth = useCallback(async () => {
    try {
      const health = await fetchHealth();
      setConfig(health.config);
      setBackendError(null);
    } catch (err) {
      setBackendError(err instanceof Error ? err.message : "Could not reach backend API");
    }
  }, []);

  const refreshRuns = useCallback(async (search?: string) => {
    setLoadingRuns(true);
    try {
      const data = await listRuns(search);
      setRuns(data);
    } catch {
      // Backend error banner already handles offline state
    } finally {
      setLoadingRuns(false);
    }
  }, []);

  const loadRun = useCallback(async (runId: string) => {
    try {
      const detail = await getRun(runId);
      setActiveRun(detail);
      setActiveRunId(detail.id);
      return detail;
    } catch {
      setActiveRun(null);
      setActiveRunId(null);
      return null;
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
    void refreshRuns();
    if (initial.runId) {
      void loadRun(initial.runId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    writeHash(activePage, activeRunId);
    window.scrollTo({ top: 0, behavior: "auto" });
  }, [activePage, activeRunId]);

  useEffect(() => {
    const onHashChange = () => {
      const parsed = parseHash();
      setActivePage(parsed.page);
      if (parsed.runId && parsed.runId !== activeRunId) {
        setActiveRunId(parsed.runId);
        void loadRun(parsed.runId);
      }
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, [activeRunId, loadRun]);

  // Attach real SSE subscription whenever the active run is queued or running
  useEffect(() => {
    if (unsubscribeRef.current) {
      unsubscribeRef.current();
      unsubscribeRef.current = null;
    }
    setSseConnected(false);

    if (!activeRun || (activeRun.status !== "queued" && activeRun.status !== "running")) {
      return;
    }

    const runId = activeRun.id;
    setSseConnected(true);
    let syncTimer: number | null = null;
    const scheduleSync = (refreshList = false) => {
      if (syncTimer !== null) window.clearTimeout(syncTimer);
      syncTimer = window.setTimeout(() => {
        syncTimer = null;
        void loadRun(runId);
        if (refreshList) void refreshRuns();
      }, 180);
    };

    const stop = subscribeToRunEvents(runId, {
      onEvent: (event: WorkflowEvent) => {
        setActiveRun((prev) => {
          if (!prev || prev.id !== runId) return prev;
          if (event.id !== null && prev.events.some((e) => e.id === event.id)) {
            return prev;
          }
          return { ...prev, events: [...prev.events, event] };
        });

        // Pull authoritative persisted state from backend (coalesced across SSE replay bursts)
        if (
          event.event_type === "agent_started" ||
          event.event_type === "agent_completed" ||
          event.event_type === "agent_failed" ||
          event.event_type === "run_completed" ||
          event.event_type === "run_failed" ||
          event.event_type === "run_cancelled"
        ) {
          const isTerminal =
            event.event_type === "run_completed" ||
            event.event_type === "run_failed" ||
            event.event_type === "run_cancelled";
          scheduleSync(isTerminal);
        }
      },
      onStreamEnd: () => {
        setSseConnected(false);
        scheduleSync(true);
      },
      onError: () => {
        setSseConnected(false);
        if (syncTimer !== null) window.clearTimeout(syncTimer);
        syncTimer = window.setTimeout(() => {
          syncTimer = null;
          void loadRun(runId);
          void refreshRuns();
        }, 1200);
      },
    });

    unsubscribeRef.current = () => {
      if (syncTimer !== null) window.clearTimeout(syncTimer);
      stop();
    };
    return () => {
      if (syncTimer !== null) window.clearTimeout(syncTimer);
      stop();
      unsubscribeRef.current = null;
      setSseConnected(false);
    };
  }, [activeRun?.id, activeRun?.status, loadRun, refreshRuns]);

  const handleNavigate = useCallback((page: AppPage) => {
    setActivePage(page);
    if (page === "history" || page === "workspace") {
      void refreshRuns();
    }
  }, [refreshRuns]);

  const handleCreateRun = useCallback(
    async (payload: CreateRunRequest) => {
      const created = await createRun(payload);
      setActiveRun(created);
      setActiveRunId(created.id);
      setActivePage("pipeline");
      void refreshRuns();
    },
    [refreshRuns],
  );

  const handleOpenRun = useCallback(
    async (runId: string) => {
      const detail = await loadRun(runId);
      if (!detail) return;
      if (detail.status === "queued" || detail.status === "running" || !detail.drafts.length) {
        setActivePage("pipeline");
      } else {
        setActivePage("editor");
      }
    },
    [loadRun],
  );

  const handleCancelRun = useCallback(async () => {
    if (!activeRun) return;
    await cancelRun(activeRun.id);
    await loadRun(activeRun.id);
    void refreshRuns();
  }, [activeRun, loadRun, refreshRuns]);

  const handleDeleteRun = useCallback(
    async (runId: string) => {
      await deleteRun(runId);
      if (activeRunId === runId) {
        setActiveRun(null);
        setActiveRunId(null);
      }
      await refreshRuns();
    },
    [activeRunId, refreshRuns],
  );

  const handleSaveEdit = useCallback(
    async (
      runId: string,
      payload: { title?: string; subtitle?: string; content_markdown: string },
    ): Promise<DraftVersion> => {
      const saved = await saveDraftEdit(runId, payload);
      await loadRun(runId);
      void refreshRuns();
      return saved;
    },
    [loadRun, refreshRuns],
  );

  const handleRegenerate = useCallback(
    async (runId: string, payload: { instructions: string; tone?: ContentTone }) => {
      const updated = await regenerateDraft(runId, payload);
      setActiveRun(updated);
      setActiveRunId(updated.id);
      void refreshRuns();
    },
    [refreshRuns],
  );

  return (
    <Shell
      activePage={activePage}
      onNavigate={handleNavigate}
      config={config}
      backendError={backendError}
      activeRun={activeRun}
    >
      {activePage === "workspace" && (
        <WorkspacePage
          config={config}
          backendError={backendError}
          recentRuns={runs}
          loadingRuns={loadingRuns}
          onCreateRun={handleCreateRun}
          onOpenRun={handleOpenRun}
          onOpenHistory={() => handleNavigate("history")}
        />
      )}
      {activePage === "pipeline" && (
        <PipelinePage
          run={activeRun}
          sseConnected={sseConnected}
          onCancel={handleCancelRun}
          onNavigate={handleNavigate}
        />
      )}
      {activePage === "research" && (
        <ResearchDeskPage run={activeRun} onNavigate={handleNavigate} />
      )}
      {activePage === "editor" && (
        <EditorPage
          run={activeRun}
          onSaveEdit={handleSaveEdit}
          onRegenerate={handleRegenerate}
          onNavigate={handleNavigate}
        />
      )}
      {activePage === "history" && (
        <HistoryPage
          runs={runs}
          loading={loadingRuns}
          onSearch={(q) => void refreshRuns(q)}
          onOpenRun={handleOpenRun}
          onDeleteRun={handleDeleteRun}
          onNewAssignment={() => handleNavigate("workspace")}
        />
      )}
    </Shell>
  );
}
