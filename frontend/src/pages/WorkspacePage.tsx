import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, FilePenLine, Play, Search, Sparkles } from "lucide-react";
import {
  FORMAT_LABELS,
  TONE_LABELS,
  type ConfigStatus,
  type ContentFormat,
  type ContentTone,
  type CreateRunRequest,
  type RunSummary,
} from "../types/editorial";
import { ApiError } from "../api/client";
import { StatusGlyph, formatDateTime } from "../components/StatusGlyph";

const PIPELINE_ROLES = [
  {
    index: "01",
    name: "Planner",
    desc: "Decomposes intent into audience framing, section outline, and verifiable research questions.",
  },
  {
    index: "02",
    name: "Researcher",
    desc: "Executes live web search, sanitizes untrusted pages, and validates every source URL.",
  },
  {
    index: "03",
    name: "Writer",
    desc: "Drafts original prose grounded solely in retrieved findings and executes targeted revisions.",
  },
  {
    index: "04",
    name: "Reviewer",
    desc: "Scores factual grounding, citations, and craft; routes weak drafts back for revision.",
  },
];

export function WorkspacePage({
  config,
  backendError,
  recentRuns,
  loadingRuns,
  onCreateRun,
  onOpenRun,
  onOpenHistory,
}: {
  config: ConfigStatus | null;
  backendError: string | null;
  recentRuns: RunSummary[];
  loadingRuns: boolean;
  onCreateRun: (payload: CreateRunRequest) => Promise<void>;
  onOpenRun: (runId: string) => void;
  onOpenHistory: () => void;
}) {
  const [topic, setTopic] = useState("");
  const [contentFormat, setContentFormat] = useState<ContentFormat>("article");
  const [targetAudience, setTargetAudience] = useState("");
  const [tone, setTone] = useState<ContentTone>("journalistic");
  const [additionalInstructions, setAdditionalInstructions] = useState("");
  const [maxRevisions, setMaxRevisions] = useState<number>(config?.max_revisions ?? 2);
  const [revisionsTouched, setRevisionsTouched] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<{ message: string; missing?: string[] } | null>(null);

  useEffect(() => {
    if (!revisionsTouched && config) {
      setMaxRevisions(config.max_revisions);
    }
  }, [config, revisionsTouched]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (topic.trim().length < 5) {
      setError({ message: "Topic must be at least 5 characters." });
      return;
    }
    if (targetAudience.trim().length < 3) {
      setError({ message: "Target audience must be at least 3 characters." });
      return;
    }

    setSubmitting(true);
    try {
      await onCreateRun({
        topic: topic.trim(),
        content_format: contentFormat,
        target_audience: targetAudience.trim(),
        tone,
        additional_instructions: additionalInstructions.trim(),
        max_revisions: maxRevisions,
      });
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.message, missing: err.missingCredentials });
      } else {
        setError({ message: err instanceof Error ? err.message : "Failed to start workflow." });
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
      {/* Left column: Assignment Brief Form */}
      <section className="lg:col-span-7">
        <div className="border-b-2 border-ink pb-3 mb-5 flex items-end justify-between gap-4 lg:min-h-[76px]">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-vermilion">
              New Editorial Assignment
            </p>
            <h1 className="font-serif text-[32px] font-semibold leading-[1.12] tracking-[-0.025em] text-ink mt-1">
              Commission a multi-agent piece
            </h1>
          </div>
          <span className="hidden shrink-0 pb-1 font-mono text-[11px] text-ink-subtle sm:inline">
            4-STAGE GRAPH
          </span>
        </div>

        <form onSubmit={handleSubmit} className="bg-sheet border border-rule p-6 space-y-5">
          <div>
            <label
              htmlFor="topic-input"
              className="block font-mono text-[11px] uppercase tracking-[0.1em] text-ink-muted mb-1.5"
            >
              Topic / Thesis *
            </label>
            <textarea
              id="topic-input"
              rows={3}
              required
              minLength={5}
              maxLength={400}
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="e.g., How grid-scale sodium-ion batteries compare to LFP for municipal energy storage in 2026"
              className="w-full resize-none border border-rule-strong bg-paper/60 px-3.5 py-2.5 font-serif text-[17px] leading-snug text-ink placeholder:text-ink-subtle/70 focus:border-ink focus:bg-sheet focus:outline-none"
            />
            <div className="mt-1 flex justify-between font-mono text-[10px] text-ink-subtle">
              <span>Be specific to sharpen Researcher queries.</span>
              <span>{topic.length}/400</span>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="format-select"
                className="block font-mono text-[11px] uppercase tracking-[0.1em] text-ink-muted mb-1.5"
              >
                Content Format
              </label>
              <select
                id="format-select"
                value={contentFormat}
                onChange={(e) => setContentFormat(e.target.value as ContentFormat)}
                className="w-full border border-rule-strong bg-paper/60 px-3 py-2 text-[13px] text-ink focus:border-ink focus:bg-sheet focus:outline-none"
              >
                {(Object.keys(FORMAT_LABELS) as ContentFormat[]).map((key) => (
                  <option key={key} value={key}>
                    {FORMAT_LABELS[key]}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="tone-select"
                className="block font-mono text-[11px] uppercase tracking-[0.1em] text-ink-muted mb-1.5"
              >
                Editorial Tone
              </label>
              <select
                id="tone-select"
                value={tone}
                onChange={(e) => setTone(e.target.value as ContentTone)}
                className="w-full border border-rule-strong bg-paper/60 px-3 py-2 text-[13px] text-ink focus:border-ink focus:bg-sheet focus:outline-none"
              >
                {(Object.keys(TONE_LABELS) as ContentTone[]).map((key) => (
                  <option key={key} value={key}>
                    {TONE_LABELS[key]}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label
                htmlFor="audience-input"
                className="block font-mono text-[11px] uppercase tracking-[0.1em] text-ink-muted mb-1.5"
              >
                Target Audience *
              </label>
              <input
                id="audience-input"
                type="text"
                required
                minLength={3}
                maxLength={240}
                value={targetAudience}
                onChange={(e) => setTargetAudience(e.target.value)}
                placeholder="e.g., Utility planners and energy policy analysts"
                className="w-full border border-rule-strong bg-paper/60 px-3 py-2 text-[13px] text-ink placeholder:text-ink-subtle/70 focus:border-ink focus:bg-sheet focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="revisions-select"
                className="block font-mono text-[11px] uppercase tracking-[0.1em] text-ink-muted mb-1.5"
              >
                Max Revisions
              </label>
              <select
                id="revisions-select"
                value={maxRevisions}
                onChange={(e) => {
                  setMaxRevisions(Number(e.target.value));
                  setRevisionsTouched(true);
                }}
                className="w-full border border-rule-strong bg-paper/60 px-3 py-2 font-sans text-[13px] tabular-nums text-ink focus:border-ink focus:bg-sheet focus:outline-none"
              >
                {[0, 1, 2, 3, 4, 5].map((n) => (
                  <option key={n} value={n}>
                    {n} {n === 1 ? "cycle" : "cycles"}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label
              htmlFor="notes-input"
              className="block font-mono text-[11px] uppercase tracking-[0.1em] text-ink-muted mb-1.5"
            >
              Editorial Constraints / Angle <span className="text-ink-subtle">(optional)</span>
            </label>
            <textarea
              id="notes-input"
              rows={2}
              maxLength={1200}
              value={additionalInstructions}
              onChange={(e) => setAdditionalInstructions(e.target.value)}
              placeholder="Specify scope boundaries, required comparisons, or claims to avoid."
              className="w-full resize-none border border-rule bg-paper/60 px-3.5 py-2 text-[13px] leading-relaxed text-ink placeholder:text-ink-subtle/70 focus:border-ink focus:bg-sheet focus:outline-none"
            />
          </div>

          {error && (
            <div
              role="alert"
              className="border border-crimson/40 bg-crimson-soft/80 px-4 py-3 text-[13px] text-crimson"
            >
              <p className="font-medium leading-snug">{error.message}</p>
              {error.missing && error.missing.length > 0 && (
                <p className="mt-1 font-mono text-[11px] text-crimson/90">
                  Update backend/.env with valid credentials and restart the API server to enable live execution.
                </p>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-rule pt-4">
            <div className="font-mono text-[11px] text-ink-subtle">
              {backendError
                ? "API offline — start backend server."
                : config?.ready
                  ? `Threshold: ${config.approval_score_threshold.toFixed(1)}/10 · Max queries: ${config.max_search_queries}`
                  : "Requires GEMINI_API_KEY & TAVILY_API_KEY"}
            </div>
            <button
              type="submit"
              disabled={submitting || Boolean(backendError)}
              className="inline-flex items-center gap-2 bg-vermilion px-5 py-2.5 text-[12px] font-semibold uppercase tracking-[0.08em] text-sheet transition-colors hover:bg-vermilion-dark disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5 fill-current" strokeWidth={1.5} />
              {submitting ? "Dispatching..." : "Run Editorial Workflow"}
            </button>
          </div>
        </form>

        {/* Compact editorial pipeline legend (no fake metrics) */}
        <div className="mt-6 grid grid-cols-1 gap-px border border-rule bg-rule sm:grid-cols-2">
          {PIPELINE_ROLES.map((role) => (
            <div key={role.index} className="bg-paper px-4 py-3.5">
              <div className="flex items-baseline gap-2">
                <span className="font-mono text-[11px] font-semibold text-vermilion">
                  {role.index}
                </span>
                <h2 className="font-serif text-[16px] font-semibold text-ink">{role.name}</h2>
              </div>
              <p className="mt-1 text-[12px] leading-relaxed text-ink-muted">{role.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Right column: Recent Projects Ledger */}
      <aside className="lg:col-span-5">
        <div className="border-b-2 border-ink pb-3 mb-5 flex items-end justify-between lg:min-h-[76px]">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-ink-subtle">
              Editorial Ledger
            </p>
            <h2 className="font-serif text-[26px] font-semibold leading-[1.16] text-ink mt-1">
              Recent projects
            </h2>
          </div>
          {recentRuns.length > 0 && (
            <button
              type="button"
              onClick={onOpenHistory}
              className="inline-flex items-center gap-1 font-mono text-[11px] uppercase tracking-[0.06em] text-ink-muted hover:text-vermilion"
            >
              View archive
              <ArrowRight className="h-3 w-3" />
            </button>
          )}
        </div>

        <div className="border border-rule bg-sheet">
          {loadingRuns ? (
            <div className="px-5 py-10 text-center font-mono text-[12px] text-ink-subtle">
              Loading persisted runs...
            </div>
          ) : recentRuns.length === 0 ? (
            <div className="px-6 py-12 text-center">
              <div className="mx-auto mb-4 flex h-10 w-10 items-center justify-center border border-rule bg-paper text-ink-subtle">
                <FilePenLine className="h-4 w-4" strokeWidth={1.5} />
              </div>
              <p className="font-serif text-[18px] text-ink">The desk is clear.</p>
              <p className="mx-auto mt-1.5 max-w-[32ch] text-[13px] leading-relaxed text-ink-muted">
                No editorial runs are recorded in SQLite yet. Submit an assignment brief to
                trigger the Planner, Researcher, Writer, and Reviewer agents.
              </p>
              <div className="mt-5 inline-flex items-center gap-3 border-t border-rule pt-3 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-subtle">
                <span className="inline-flex items-center gap-1">
                  <Sparkles className="h-3 w-3" /> Real LLM calls
                </span>
                <span>·</span>
                <span className="inline-flex items-center gap-1">
                  <Search className="h-3 w-3" /> Live web search
                </span>
              </div>
            </div>
          ) : (
            <ul className="divide-y divide-rule">
              {recentRuns.slice(0, 8).map((run) => (
                <li key={run.id}>
                  <button
                    type="button"
                    onClick={() => onOpenRun(run.id)}
                    className="group block w-full px-5 py-4 text-left transition-colors hover:bg-paper/80"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <p className="font-serif text-[16px] font-medium leading-snug text-ink group-hover:text-vermilion line-clamp-2">
                        {run.final_title || run.topic}
                      </p>
                      <StatusGlyph status={run.status} compact />
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[11px] text-ink-subtle">
                      <span>{FORMAT_LABELS[run.content_format]}</span>
                      <span>·</span>
                      <span>{formatDateTime(run.created_at)}</span>
                      {run.latest_score !== null && (
                        <>
                          <span>·</span>
                          <span className="text-ink-muted font-medium">
                            {run.latest_score.toFixed(2)}/10
                          </span>
                        </>
                      )}
                      {run.revision_count > 0 && (
                        <>
                          <span>·</span>
                          <span>{run.revision_count} rev</span>
                        </>
                      )}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </aside>
    </div>
  );
}
