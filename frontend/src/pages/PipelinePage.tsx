import { useMemo, useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  ChevronRight,
  RotateCcw,
  Square,
  Workflow,
} from "lucide-react";
import {
  FORMAT_LABELS,
  TONE_LABELS,
  type AgentExecutionRecord,
  type AgentName,
  type AppPage,
  type RunDetail,
} from "../types/editorial";
import {
  StatusGlyph,
  formatDuration,
  formatTimestamp,
} from "../components/StatusGlyph";

const AGENT_META: Array<{
  name: AgentName;
  index: string;
  title: string;
  subtitle: string;
}> = [
  {
    name: "planner",
    index: "01",
    title: "Planner",
    subtitle: "Intent, outline & research questions",
  },
  {
    name: "researcher",
    index: "02",
    title: "Researcher",
    subtitle: "Web search, sanitization & evidence map",
  },
  {
    name: "writer",
    index: "03",
    title: "Writer",
    subtitle: "Original prose & revision cycles",
  },
  {
    name: "reviewer",
    index: "04",
    title: "Reviewer",
    subtitle: "Fact-check audit & routing decision",
  },
];

function summarizeOutput(exec: AgentExecutionRecord): string {
  const out = exec.output_data;
  if (!out) {
    if (exec.error_message) return "Failed before output.";
    return exec.status === "running"
      ? exec.agent_name === "researcher"
        ? "Running web search and evidence synthesis..."
        : "Generating structured model output..."
      : "Waiting for execution.";
  }
  if (exec.agent_name === "planner") {
    const outline = Array.isArray(out.outline) ? out.outline.length : 0;
    const qs = Array.isArray(out.research_questions) ? out.research_questions.length : 0;
    return `${outline} sections outlined · ${qs} research questions`;
  }
  if (exec.agent_name === "researcher") {
    const sources = Array.isArray(out.sources) ? out.sources.length : 0;
    const findings = Array.isArray(out.findings) ? out.findings.length : 0;
    const st = String(out.research_status ?? "unknown");
    return `${st} · ${sources} sources · ${findings} findings`;
  }
  if (exec.agent_name === "writer") {
    const v = out.version ?? exec.cycle;
    const words = out.word_count ?? "?";
    const cited = Array.isArray(out.cited_source_urls) ? out.cited_source_urls.length : 0;
    return `Draft v${String(v)} · ${String(words)} words · ${cited} verified citations`;
  }
  if (exec.agent_name === "reviewer") {
    const score = typeof out.overall_score === "number" ? out.overall_score.toFixed(2) : "—";
    const decision = String(out.decision ?? "—");
    return `Score ${score}/10 · ${decision.replace("_", " ")}`;
  }
  return "Completed";
}

export function PipelinePage({
  run,
  sseConnected,
  onCancel,
  onNavigate,
}: {
  run: RunDetail | null;
  sseConnected: boolean;
  onCancel: () => Promise<void>;
  onNavigate: (page: AppPage) => void;
}) {
  const [selectedAgent, setSelectedAgent] = useState<AgentName | "all">("all");
  const [expandedExecs, setExpandedExecs] = useState<Record<string, boolean>>({});

  const latestByAgent = useMemo(() => {
    const map: Partial<Record<AgentName, AgentExecutionRecord>> = {};
    if (!run) return map;
    for (const ex of run.executions) {
      map[ex.agent_name] = ex;
    }
    return map;
  }, [run]);

  const countsByAgent = useMemo(() => {
    const map: Record<AgentName, number> = {
      planner: 0,
      researcher: 0,
      writer: 0,
      reviewer: 0,
    };
    if (!run) return map;
    for (const ex of run.executions) {
      map[ex.agent_name] = (map[ex.agent_name] ?? 0) + 1;
    }
    return map;
  }, [run]);

  const toggleExpand = (id: string) => {
    setExpandedExecs((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  if (!run) {
    return (
      <div className="border border-rule bg-sheet px-6 py-16 text-center">
        <div className="mx-auto mb-4 flex h-11 w-11 items-center justify-center border border-rule bg-paper text-ink-subtle">
          <Workflow className="h-5 w-5" strokeWidth={1.5} />
        </div>
        <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-vermilion mb-1.5">
          Live Workflow
        </p>
        <h1 className="font-serif text-[26px] font-semibold text-ink">No active workflow</h1>
        <p className="mx-auto mt-2 max-w-[44ch] text-[14px] text-ink-muted">
          Submit a new assignment brief or open a run from the Archive to inspect real LangGraph
          transitions, agent timestamps, outputs, and revision loops.
        </p>
        <div className="mt-6 flex items-center justify-center gap-3">
          <button
            type="button"
            onClick={() => onNavigate("workspace")}
            className="bg-vermilion px-4 py-2 text-[12px] font-semibold uppercase tracking-[0.08em] text-sheet hover:bg-vermilion-dark"
          >
            Go to Assignment Desk
          </button>
          <button
            type="button"
            onClick={() => onNavigate("history")}
            className="border border-rule-strong px-4 py-2 text-[12px] font-medium text-ink hover:border-ink"
          >
            Open Archive
          </button>
        </div>
      </div>
    );
  }

  const isActive = run.status === "queued" || run.status === "running";
  const visibleExecs =
    selectedAgent === "all"
      ? run.executions
      : run.executions.filter((e) => e.agent_name === selectedAgent);

  return (
    <div className="space-y-6">
      {/* Run header */}
      <div className="border-b-2 border-ink pb-4 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-vermilion">
              Live Agent Workflow
            </span>
            <span className="font-mono text-[11px] text-ink-subtle">{run.id}</span>
            <StatusGlyph status={run.status} compact />
            {sseConnected && isActive && (
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-cobalt">
                SSE LIVE
              </span>
            )}
          </div>
          <h1 className="mt-1.5 font-serif text-[28px] font-semibold leading-tight text-ink">
            {run.topic}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[11px] text-ink-muted">
            <span>{FORMAT_LABELS[run.content_format]}</span>
            <span>{TONE_LABELS[run.tone]}</span>
            <span>Audience: {run.target_audience}</span>
            <span>
              Revisions: {run.revision_count}/{run.max_revisions}
            </span>
            {run.latest_review && (
              <span className="font-semibold text-ink">
                Latest Score: {run.latest_review.overall_score.toFixed(2)}/10
              </span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isActive && (
            <button
              type="button"
              onClick={onCancel}
              className="inline-flex items-center gap-1.5 border border-crimson/50 bg-crimson-soft px-3 py-1.5 font-mono text-[11px] uppercase tracking-[0.06em] text-crimson hover:bg-crimson hover:text-sheet"
            >
              <Square className="h-3 w-3 fill-current" />
              Cancel
            </button>
          )}
          {run.research && (
            <button
              type="button"
              onClick={() => onNavigate("research")}
              className="border border-rule-strong bg-sheet px-3 py-1.5 text-[12px] font-medium text-ink hover:border-ink"
            >
              Research Desk ({run.research.sources.length})
            </button>
          )}
          {run.drafts.length > 0 && (
            <button
              type="button"
              onClick={() => onNavigate("editor")}
              className="bg-ink px-3.5 py-1.5 text-[12px] font-medium text-sheet hover:bg-vermilion"
            >
              Open Editor (v{run.drafts[run.drafts.length - 1].version})
            </button>
          )}
        </div>
      </div>

      {run.error_message && (
        <div role="alert" className="border border-crimson/40 bg-crimson-soft px-4 py-3 text-[13px] text-crimson">
          <strong className="font-mono text-[11px] uppercase tracking-[0.06em]">
            Workflow Error:{" "}
          </strong>
          {run.error_message}
        </div>
      )}

      {/* Visual 4-Stage LangGraph Pipeline Strip */}
      <div className="border border-rule bg-sheet p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-rule pb-2">
          <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-subtle">
            LangGraph StateGraph Topology
          </span>
          <span className="inline-flex items-center gap-1.5 font-mono text-[10px] text-ink-muted">
            <RotateCcw className="h-3 w-3 text-vermilion" />
            Conditional loop: Reviewer → Writer when needs_revision &amp; revision_count &lt;{" "}
            {run.max_revisions}
          </span>
        </div>

        <div className="grid grid-cols-1 gap-2 lg:grid-cols-[1fr_auto_1fr_auto_1fr_auto_1fr] items-stretch">
          {AGENT_META.map((agent, idx) => {
            const latest = latestByAgent[agent.name];
            const status = latest?.status ?? "pending";
            const isSelected = selectedAgent === agent.name;
            const cycles = countsByAgent[agent.name];
            return (
              <div key={agent.name} className="contents">
                <button
                  type="button"
                  onClick={() =>
                    setSelectedAgent((cur) => (cur === agent.name ? "all" : agent.name))
                  }
                  className={`flex flex-col justify-between border p-3.5 text-left transition-colors ${
                    isSelected
                      ? "border-vermilion bg-vermilion-soft/40"
                      : status === "running"
                        ? "border-cobalt bg-cobalt-soft/40"
                        : "border-rule bg-paper/50 hover:border-ink-muted"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[10px] font-semibold text-vermilion">
                        AGENT {agent.index}
                      </span>
                      <StatusGlyph status={status} compact />
                    </div>
                    <h2 className="mt-1.5 font-serif text-[19px] font-semibold text-ink">
                      {agent.title}
                    </h2>
                    <p className="mt-0.5 text-[12px] text-ink-muted">{agent.subtitle}</p>
                  </div>
                  <div className="mt-3 border-t border-rule pt-2 font-mono text-[10px] text-ink-subtle flex items-center justify-between">
                    <span>{cycles > 0 ? `${cycles} run${cycles > 1 ? "s" : ""}` : "Not run"}</span>
                    <span>{latest ? formatDuration(latest.duration_ms) : "—"}</span>
                  </div>
                </button>
                {idx < AGENT_META.length - 1 && (
                  <div className="hidden items-center justify-center lg:flex text-rule-strong">
                    <ArrowRight className="h-4 w-4" strokeWidth={1.5} />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Main split: Execution Records + Event Stream */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="lg:col-span-8 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-serif text-[20px] font-semibold text-ink">
              Execution records{" "}
              <span className="font-mono text-[12px] font-normal text-ink-subtle">
                ({visibleExecs.length})
              </span>
            </h2>
            {selectedAgent !== "all" && (
              <button
                type="button"
                onClick={() => setSelectedAgent("all")}
                className="font-mono text-[11px] uppercase tracking-[0.06em] text-vermilion hover:underline"
              >
                Show all agents
              </button>
            )}
          </div>

          {visibleExecs.length === 0 ? (
            <div className="border border-rule bg-sheet px-5 py-10 text-center font-mono text-[12px] text-ink-subtle">
              {isActive
                ? "Waiting for agent execution events from backend..."
                : "No execution records match this filter."}
            </div>
          ) : (
            <div className="divide-y divide-rule border border-rule bg-sheet">
              {visibleExecs.map((ex) => {
                const isOpen = Boolean(expandedExecs[ex.id]);
                return (
                  <article key={ex.id} className="p-4">
                    <button
                      type="button"
                      onClick={() => toggleExpand(ex.id)}
                      className="flex w-full items-start justify-between gap-3 text-left"
                    >
                      <div className="flex items-start gap-2.5 min-w-0">
                        {isOpen ? (
                          <ChevronDown className="mt-1 h-4 w-4 shrink-0 text-ink-subtle" />
                        ) : (
                          <ChevronRight className="mt-1 h-4 w-4 shrink-0 text-ink-subtle" />
                        )}
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.08em] text-ink">
                              {ex.agent_name}
                            </span>
                            <span className="font-mono text-[10px] text-ink-subtle">
                              cycle {ex.cycle}
                            </span>
                            <StatusGlyph status={ex.status} compact />
                          </div>
                          <p className="mt-1 text-[13px] text-ink-muted">
                            {summarizeOutput(ex)}
                          </p>
                        </div>
                      </div>
                      <div className="shrink-0 text-right font-mono text-[11px] text-ink-subtle">
                        <div>{formatDuration(ex.duration_ms)}</div>
                        <div>{formatTimestamp(ex.started_at)}</div>
                      </div>
                    </button>

                    {ex.error_message && (
                      <div className="mt-3 ml-6 border border-crimson/35 bg-crimson-soft/70 px-3 py-2 font-mono text-[11px] text-crimson">
                        {ex.error_message}
                      </div>
                    )}

                    {isOpen && (
                      <div className="mt-4 ml-6 space-y-3 border-t border-rule pt-3">
                        <div className="grid grid-cols-2 gap-3 font-mono text-[11px] sm:grid-cols-4">
                          <div>
                            <span className="block text-[10px] uppercase text-ink-subtle">
                              Started
                            </span>
                            <span className="text-ink">{formatTimestamp(ex.started_at)}</span>
                          </div>
                          <div>
                            <span className="block text-[10px] uppercase text-ink-subtle">
                              Completed
                            </span>
                            <span className="text-ink">{formatTimestamp(ex.completed_at)}</span>
                          </div>
                          <div>
                            <span className="block text-[10px] uppercase text-ink-subtle">
                              Model
                            </span>
                            <span className="text-ink">{ex.model_used || "—"}</span>
                          </div>
                          <div>
                            <span className="block text-[10px] uppercase text-ink-subtle">
                              Attempts
                            </span>
                            <span className="text-ink">{ex.attempt}</span>
                          </div>
                        </div>

                        {ex.input_summary && (
                          <div className="text-[12px] text-ink-muted">
                            <span className="font-mono text-[10px] uppercase tracking-[0.06em] text-ink-subtle">
                              Input:{" "}
                            </span>
                            {ex.input_summary}
                          </div>
                        )}

                        {ex.output_data && (
                          <div>
                            <p className="mb-1 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-subtle">
                              Actual Persisted Output (JSON)
                            </p>
                            <pre className="max-h-96 overflow-auto border border-rule bg-paper p-3 font-mono text-[11px] leading-relaxed text-ink">
                              {JSON.stringify(ex.output_data, null, 2)}
                            </pre>
                          </div>
                        )}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </section>

        {/* Persisted SSE event log */}
        <aside className="lg:col-span-4 space-y-3">
          <h2 className="font-serif text-[20px] font-semibold text-ink">
            Event log{" "}
            <span className="font-mono text-[12px] font-normal text-ink-subtle">
              ({run.events.length})
            </span>
          </h2>
          <div className="max-h-[540px] overflow-y-auto border border-rule bg-sheet divide-y divide-rule">
            {run.events.length === 0 ? (
              <div className="px-4 py-8 text-center font-mono text-[11px] text-ink-subtle">
                No events recorded yet.
              </div>
            ) : (
              run.events.map((evt, idx) => (
                <div key={evt.id ?? `${evt.event_type}-${idx}`} className="px-3.5 py-2.5">
                  <div className="flex items-center justify-between gap-2 font-mono text-[10px] text-ink-subtle">
                    <span className="uppercase tracking-[0.06em] text-ink-muted">
                      {evt.agent_name ? `${evt.agent_name} · ` : ""}
                      {evt.event_type}
                    </span>
                    <span>{formatTimestamp(evt.created_at)}</span>
                  </div>
                  <p className="mt-1 text-[12px] leading-snug text-ink">{evt.message}</p>
                </div>
              ))
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
