import type { ReactNode } from "react";
import {
  BookOpen,
  FilePenLine,
  History,
  Newspaper,
  Workflow,
} from "lucide-react";
import type { AppPage, ConfigStatus, RunDetail } from "../types/editorial";
import { ConfigBanner } from "./ConfigBanner";
import { StatusGlyph } from "./StatusGlyph";

const NAV_ITEMS: Array<{ id: AppPage; label: string; icon: typeof Newspaper }> = [
  { id: "workspace", label: "Assignment Desk", icon: Newspaper },
  { id: "pipeline", label: "Live Workflow", icon: Workflow },
  { id: "research", label: "Research Desk", icon: BookOpen },
  { id: "editor", label: "Editor", icon: FilePenLine },
  { id: "history", label: "Archive", icon: History },
];

function ContentFlowWordmark() {
  return (
    <div className="flex items-center gap-3 select-none">
      {/* Custom geometric editorial press mark */}
      <svg
        width="26"
        height="26"
        viewBox="0 0 26 26"
        fill="none"
        aria-hidden="true"
        className="shrink-0"
      >
        <rect x="1" y="1" width="24" height="24" stroke="#171513" strokeWidth="1.5" />
        <line x1="6" y1="7" x2="20" y2="7" stroke="#171513" strokeWidth="1.5" />
        <line x1="6" y1="12.5" x2="15.5" y2="12.5" stroke="#b83327" strokeWidth="2.2" />
        <line x1="6" y1="18" x2="20" y2="18" stroke="#171513" strokeWidth="1.2" />
        <rect x="17.5" y="11" width="2.8" height="3" fill="#b83327" />
      </svg>
      <div className="flex items-baseline gap-2">
        <span className="font-serif text-[23px] font-semibold leading-none tracking-[-0.03em] text-ink">
          Content<span className="italic font-normal text-vermilion">Flow</span>
        </span>
        <span className="hidden border-l border-rule-strong pl-2 font-mono text-[10px] uppercase tracking-[0.14em] text-ink-subtle sm:inline">
          Editorial Studio
        </span>
      </div>
    </div>
  );
}

export function Shell({
  activePage,
  onNavigate,
  config,
  backendError,
  activeRun,
  children,
}: {
  activePage: AppPage;
  onNavigate: (page: AppPage) => void;
  config: ConfigStatus | null;
  backendError: string | null;
  activeRun: RunDetail | null;
  children: ReactNode;
}) {
  const isReady = Boolean(config?.ready) && !backendError;

  return (
    <div className="min-h-screen flex flex-col">
      {/* Masthead */}
      <header className="sticky top-0 z-30 border-b border-ink/20 bg-paper/95 backdrop-blur-xs">
        <div className="mx-auto max-w-[1440px] px-5">
          <div className="flex h-14 items-center justify-between gap-4 border-b border-rule">
            <button
              type="button"
              onClick={() => onNavigate("workspace")}
              className="text-left focus-visible:outline-offset-4"
            >
              <ContentFlowWordmark />
            </button>

            <div className="flex items-center gap-4">
              {activeRun && (
                <button
                  type="button"
                  onClick={() => onNavigate("pipeline")}
                  className="hidden items-center gap-2 border border-rule bg-sheet px-2.5 py-1 text-left transition-colors hover:border-ink-muted md:flex"
                >
                  <span className="max-w-[200px] truncate font-mono text-[11px] text-ink-muted">
                    {activeRun.id}
                  </span>
                  <StatusGlyph status={activeRun.status} compact />
                </button>
              )}

              <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.06em] text-ink-muted">
                <span
                  className={`h-2 w-2 ${
                    backendError
                      ? "bg-crimson"
                      : isReady
                        ? "bg-forest"
                        : "bg-ochre"
                  }`}
                />
                <span className="hidden sm:inline">
                  {backendError
                    ? "API Offline"
                    : isReady
                      ? `Live · ${config?.gemini_model}`
                      : "Config Required"}
                </span>
              </div>
            </div>
          </div>

          {/* Primary editorial navigation rail */}
          <nav
            aria-label="Primary workspace navigation"
            className="flex items-center gap-1 overflow-x-auto"
          >
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activePage === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onNavigate(item.id)}
                  className={`relative flex shrink-0 items-center gap-2 px-3 py-2.5 text-[12px] font-medium tracking-[0.02em] transition-colors ${
                    isActive
                      ? "text-ink"
                      : "text-ink-muted hover:text-ink"
                  }`}
                >
                  <Icon
                    className={`h-3.5 w-3.5 ${isActive ? "text-vermilion" : "text-ink-subtle"}`}
                    strokeWidth={1.65}
                  />
                  <span>{item.label}</span>
                  {item.id === "research" && activeRun?.research && (
                    <span className="font-mono text-[10px] text-ink-subtle">
                      ({activeRun.research.sources.length})
                    </span>
                  )}
                  {item.id === "editor" && activeRun?.drafts.length ? (
                    <span className="font-mono text-[10px] text-ink-subtle">
                      v{activeRun.drafts[activeRun.drafts.length - 1].version}
                    </span>
                  ) : null}
                  {isActive && (
                    <span className="absolute right-0 bottom-0 left-0 h-[2px] bg-vermilion" />
                  )}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      <ConfigBanner config={config} backendError={backendError} />

      <main className="mx-auto w-full max-w-[1440px] flex-1 px-5 py-6">
        {children}
      </main>

      <footer className="mt-8 border-t border-rule bg-paper">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-2 px-5 py-3 font-mono text-[11px] text-ink-subtle">
          <span>CONTENTFLOW AI — PLANNER · RESEARCHER · WRITER · REVIEWER</span>
          <span>LANGGRAPH ORCHESTRATION · FASTAPI · SQLITE</span>
        </div>
      </footer>
    </div>
  );
}
