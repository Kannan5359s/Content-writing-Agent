import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  Copy,
  Download,
  FilePenLine,
  RefreshCw,
  Save,
} from "lucide-react";
import {
  CRITERION_LABELS,
  TONE_LABELS,
  type AppPage,
  type ContentTone,
  type DraftVersion,
  type ReviewReport,
  type RunDetail,
} from "../types/editorial";
import { ApiError, getExportUrl } from "../api/client";
import { MarkdownView } from "../components/MarkdownView";
import { StatusGlyph, formatDateTime } from "../components/StatusGlyph";

type ViewMode = "split" | "edit" | "preview";

export function EditorPage({
  run,
  onSaveEdit,
  onRegenerate,
  onNavigate,
}: {
  run: RunDetail | null;
  onSaveEdit: (
    runId: string,
    payload: { title?: string; subtitle?: string; content_markdown: string },
  ) => Promise<DraftVersion>;
  onRegenerate: (
    runId: string,
    payload: { instructions: string; tone?: ContentTone },
  ) => Promise<void>;
  onNavigate: (page: AppPage) => void;
}) {
  const [selectedVersion, setSelectedVersion] = useState<number | null>(null);
  const initialDraft = run && run.drafts.length > 0 ? run.drafts[run.drafts.length - 1] : null;
  const [title, setTitle] = useState(initialDraft?.title ?? "");
  const [subtitle, setSubtitle] = useState(initialDraft?.subtitle ?? "");
  const [content, setContent] = useState(initialDraft?.content_markdown ?? "");
  const [mode, setMode] = useState<ViewMode>("split");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  // Regenerate drawer
  const [showRegen, setShowRegen] = useState(false);
  const [regenNotes, setRegenNotes] = useState("");
  const [regenTone, setRegenTone] = useState<ContentTone | "">("");
  const [regenerating, setRegenerating] = useState(false);

  const activeDraft: DraftVersion | null = useMemo(() => {
    if (!run || run.drafts.length === 0) return null;
    if (selectedVersion !== null) {
      const found = run.drafts.find((d) => d.version === selectedVersion);
      if (found) return found;
    }
    return run.drafts[run.drafts.length - 1];
  }, [run, selectedVersion]);

  const matchingReview: ReviewReport | null = useMemo(() => {
    if (!run || !activeDraft) return null;
    const forVersion = [...run.reviews]
      .reverse()
      .find((r) => r.draft_version === activeDraft.version);
    return forVersion ?? run.latest_review ?? null;
  }, [run, activeDraft]);

  useEffect(() => {
    if (run && run.drafts.length > 0) {
      if (dirty) return;
      const latest = run.drafts[run.drafts.length - 1];
      setSelectedVersion(latest.version);
    } else {
      setSelectedVersion(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run?.id, run?.drafts.length]);

  useEffect(() => {
    if (activeDraft) {
      setTitle(activeDraft.title);
      setSubtitle(activeDraft.subtitle);
      setContent(activeDraft.content_markdown);
      setDirty(false);
    }
  }, [activeDraft?.version, run?.id]);

  if (!run) {
    return (
      <div className="border border-rule bg-sheet px-6 py-16 text-center">
        <div className="mx-auto mb-4 flex h-11 w-11 items-center justify-center border border-rule bg-paper text-ink-subtle">
          <FilePenLine className="h-5 w-5" strokeWidth={1.5} />
        </div>
        <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-vermilion mb-1.5">
          Editorial Copy Desk
        </p>
        <h1 className="font-serif text-[26px] font-semibold text-ink">No draft open</h1>
        <p className="mx-auto mt-2 max-w-[44ch] text-[14px] text-ink-muted">
          Select a completed run from the Archive or commission a new piece to edit prose,
          inspect Reviewer scoring, copy text, or export Markdown.
        </p>
        <button
          type="button"
          onClick={() => onNavigate("workspace")}
          className="mt-6 bg-vermilion px-4 py-2 text-[12px] font-semibold uppercase tracking-[0.08em] text-sheet hover:bg-vermilion-dark"
        >
          Go to Assignment Desk
        </button>
      </div>
    );
  }

  if (!activeDraft) {
    return (
      <div className="border border-rule bg-sheet px-6 py-16 text-center">
        <h1 className="font-serif text-[24px] font-semibold text-ink">
          Waiting for the Writer draft
        </h1>
        <p className="mt-2 text-[14px] text-ink-muted">
          Current run status: <strong className="font-mono">{run.status}</strong>. Open Live
          Workflow to track progress or inspect errors.
        </p>
        <button
          type="button"
          onClick={() => onNavigate("pipeline")}
          className="mt-5 border border-rule-strong px-4 py-2 text-[12px] font-medium text-ink hover:border-ink"
        >
          View Live Workflow
        </button>
      </div>
    );
  }

  const liveWordCount = content.trim()
    ? content
        .replace(/https?:\/\/\S+/g, "")
        .replace(/[#*_`>|[\]()]+/g, " ")
        .trim()
        .split(/\s+/).length
    : 0;

  const handleSave = async () => {
    setSaving(true);
    setFeedback(null);
    try {
      const saved = await onSaveEdit(run.id, {
        title: title.trim() || activeDraft.title,
        subtitle: subtitle.trim(),
        content_markdown: content,
      });
      setSelectedVersion(saved.version);
      setDirty(false);
      setFeedback({ kind: "ok", text: `Saved edit as draft v${saved.version}.` });
    } catch (err) {
      setFeedback({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to save draft.",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleCopy = async () => {
    const text = `# ${title}\n\n${subtitle ? `*${subtitle}*\n\n` : ""}${content}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setFeedback({ kind: "err", text: "Clipboard copy denied by browser permissions." });
    }
  };

  const handleRegenerate = async () => {
    setRegenerating(true);
    setFeedback(null);
    try {
      await onRegenerate(run.id, {
        instructions: regenNotes.trim(),
        tone: regenTone || undefined,
      });
      setShowRegen(false);
      setRegenNotes("");
      onNavigate("pipeline");
    } catch (err) {
      const msg =
        err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Failed.";
      setFeedback({ kind: "err", text: msg });
    } finally {
      setRegenerating(false);
    }
  };

  const canRegenerate = Boolean(run.plan && run.research) && run.status !== "running";

  return (
    <div className="space-y-5">
      {/* Toolbar */}
      <div className="border-b-2 border-ink pb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-vermilion">
            Editorial Copy Desk
          </span>
          <StatusGlyph status={run.status} compact />

          {/* Version selector */}
          <select
            aria-label="Draft version selector"
            value={activeDraft.version}
            onChange={(e) => setSelectedVersion(Number(e.target.value))}
            className="border border-rule-strong bg-sheet px-2.5 py-1 font-mono text-[11px] text-ink"
          >
            {run.drafts.map((d) => (
              <option key={d.version} value={d.version}>
                v{d.version}
                {d.is_user_edit ? " (User edit)" : d.is_regeneration ? " (Regen)" : " (AI)"} —{" "}
                {d.word_count}w
              </option>
            ))}
          </select>

          <span className="font-mono text-[11px] text-ink-subtle">
            {liveWordCount} words · {content.length} chars
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex border border-rule-strong bg-paper">
            {(["edit", "split", "preview"] as ViewMode[]).map((v) => (
              <button
                key={v}
                type="button"
                onClick={() => setMode(v)}
                className={`px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.06em] ${
                  mode === v ? "bg-ink text-sheet" : "text-ink-muted hover:text-ink"
                }`}
              >
                {v}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 border border-rule-strong bg-sheet px-3 py-1.5 text-[12px] font-medium text-ink hover:border-ink"
          >
            {copied ? <Check className="h-3.5 w-3.5 text-forest" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? "Copied" : "Copy"}
          </button>

          <a
            href={getExportUrl(run.id, activeDraft.version)}
            download
            className="inline-flex items-center gap-1.5 border border-rule-strong bg-sheet px-3 py-1.5 text-[12px] font-medium text-ink hover:border-ink"
          >
            <Download className="h-3.5 w-3.5" />
            Export .md
          </a>

          {canRegenerate && (
            <button
              type="button"
              onClick={() => setShowRegen((s) => !s)}
              className="inline-flex items-center gap-1.5 border border-rule-strong bg-sheet px-3 py-1.5 text-[12px] font-medium text-ink hover:border-vermilion hover:text-vermilion"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Regenerate
            </button>
          )}

          <button
            type="button"
            onClick={handleSave}
            disabled={saving || !dirty}
            className="inline-flex items-center gap-1.5 bg-vermilion px-3.5 py-1.5 text-[12px] font-semibold text-sheet hover:bg-vermilion-dark disabled:cursor-not-allowed disabled:opacity-45"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? "Saving..." : dirty ? "Save Edit" : "Saved"}
          </button>
        </div>
      </div>

      {feedback && (
        <div
          className={`border px-4 py-2 text-[12px] font-mono ${
            feedback.kind === "ok"
              ? "border-forest/35 bg-forest-soft text-forest"
              : "border-crimson/35 bg-crimson-soft text-crimson"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {showRegen && (
        <div className="border border-ink bg-sheet p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-serif text-[18px] font-semibold text-ink">
              Regenerate draft from saved plan &amp; research
            </h2>
            <span className="font-mono text-[10px] uppercase text-ink-subtle">
              Writer → Reviewer cycle
            </span>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <div className="sm:col-span-3">
              <input
                type="text"
                value={regenNotes}
                onChange={(e) => setRegenNotes(e.target.value)}
                placeholder="Optional editorial guidance (e.g., tighten the opening, add a comparison table)"
                className="w-full border border-rule-strong bg-paper px-3 py-2 text-[13px] text-ink"
              />
            </div>
            <select
              value={regenTone}
              onChange={(e) => setRegenTone(e.target.value as ContentTone | "")}
              className="border border-rule-strong bg-paper px-3 py-2 text-[13px] text-ink"
            >
              <option value="">Keep tone ({TONE_LABELS[run.tone]})</option>
              {(Object.keys(TONE_LABELS) as ContentTone[]).map((t) => (
                <option key={t} value={t}>
                  {TONE_LABELS[t]}
                </option>
              ))}
            </select>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowRegen(false)}
              className="border border-rule px-3 py-1.5 text-[12px] text-ink-muted"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={regenerating}
              onClick={handleRegenerate}
              className="bg-ink px-4 py-1.5 text-[12px] font-semibold text-sheet hover:bg-vermilion disabled:opacity-50"
            >
              {regenerating ? "Starting..." : "Run Regeneration"}
            </button>
          </div>
        </div>
      )}

      {/* Main layout: Editor/Preview + Reviewer Scorecard Rail */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-8 space-y-3">
          {/* Headline / Subtitle edit bar */}
          <div className="border border-rule bg-sheet px-5 py-4 space-y-2">
            <input
              aria-label="Draft headline"
              type="text"
              value={title}
              onChange={(e) => {
                setTitle(e.target.value);
                setDirty(true);
              }}
              className="w-full border-0 bg-transparent font-serif text-[26px] font-semibold leading-tight text-ink focus:outline-none"
            />
            <input
              aria-label="Draft subtitle"
              type="text"
              value={subtitle}
              onChange={(e) => {
                setSubtitle(e.target.value);
                setDirty(true);
              }}
              placeholder="Optional deck / subtitle"
              className="w-full border-0 bg-transparent font-serif text-[16px] italic text-ink-muted placeholder:text-ink-subtle/60 focus:outline-none"
            />
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-rule pt-2 font-mono text-[10px] text-ink-subtle">
              <span>Saved {formatDateTime(activeDraft.created_at)}</span>
              <span>{activeDraft.cited_source_urls.length} verified citation(s)</span>
              {activeDraft.unrecognized_urls.length > 0 && (
                <span className="text-crimson font-semibold">
                  {activeDraft.unrecognized_urls.length} unrecognized URL(s) flagged
                </span>
              )}
              {activeDraft.revision_notes && (
                <span className="truncate max-w-[42ch]">Note: {activeDraft.revision_notes}</span>
              )}
            </div>
          </div>

          <div
            className={`grid gap-4 ${
              mode === "split" ? "grid-cols-1 lg:grid-cols-2" : "grid-cols-1"
            }`}
          >
            {mode !== "preview" && (
              <div className="border border-rule bg-sheet flex flex-col">
                <div className="border-b border-rule bg-paper/70 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-subtle flex justify-between">
                  <span>Markdown Source</span>
                  {dirty && <span className="text-vermilion font-semibold">Unsaved changes</span>}
                </div>
                <textarea
                  aria-label="Markdown editor"
                  value={content}
                  onChange={(e) => {
                    setContent(e.target.value);
                    setDirty(true);
                  }}
                  className="min-h-[560px] w-full flex-1 resize-y border-0 bg-sheet p-4 font-mono text-[12.5px] leading-[1.68] text-ink focus:outline-none"
                />
              </div>
            )}

            {mode !== "edit" && (
              <div className="border border-rule bg-sheet">
                <div className="border-b border-rule bg-paper/70 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-subtle">
                  Publication Preview
                </div>
                <div className="min-h-[560px] p-6 overflow-x-auto">
                  <MarkdownView content={content} />
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Reviewer Scorecard Rail */}
        <aside className="xl:col-span-4 space-y-4 xl:sticky xl:top-28 xl:self-start xl:max-h-[calc(100vh-8rem)] xl:overflow-y-auto">
          <div className="border border-rule bg-sheet p-5 space-y-4">
            <div className="flex items-start justify-between gap-2 border-b border-rule pb-3">
              <div>
                <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-subtle">
                  Standards Review
                </p>
                <h2 className="font-serif text-[20px] font-semibold text-ink">
                  {matchingReview
                    ? `Draft v${matchingReview.draft_version} audit`
                    : "No review yet"}
                </h2>
              </div>
              {matchingReview && (
                <div className="text-right">
                  <div className="font-mono text-[22px] font-semibold leading-none text-ink">
                    {matchingReview.overall_score.toFixed(2)}
                    <span className="text-[12px] text-ink-subtle">/10</span>
                  </div>
                  <div className="mt-1">
                    <StatusGlyph status={matchingReview.decision} compact />
                  </div>
                </div>
              )}
            </div>

            {!matchingReview ? (
              <p className="text-[13px] text-ink-subtle">
                Reviewer scoring will appear here once Agent 04 evaluates the draft.
              </p>
            ) : (
              <>
                <p className="text-[13px] leading-relaxed text-ink-muted">
                  {matchingReview.summary}
                </p>

                {matchingReview.guardrail_overrides.length > 0 && (
                  <div className="border border-ochre/40 bg-ochre-soft/80 p-3 space-y-1">
                    <p className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.06em] font-semibold text-ochre">
                      <AlertTriangle className="h-3 w-3" />
                      Deterministic Guardrails Applied
                    </p>
                    <ul className="list-disc pl-4 space-y-0.5 text-[11.5px] text-ochre">
                      {matchingReview.guardrail_overrides.map((note, idx) => (
                        <li key={idx}>{note}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="space-y-3 pt-1">
                  {matchingReview.criteria_scores.map((c) => (
                    <div key={c.criterion} className="space-y-1">
                      <div className="flex items-baseline justify-between gap-2 text-[12px]">
                        <span className="font-medium text-ink">
                          {CRITERION_LABELS[c.criterion]}{" "}
                          <span className="font-mono text-[10px] text-ink-subtle">
                            ({Math.round(c.weight * 100)}%)
                          </span>
                        </span>
                        <span className="font-mono text-[12px] font-semibold text-ink">
                          {c.score.toFixed(1)}
                        </span>
                      </div>
                      <div className="h-1.5 w-full bg-desk overflow-hidden">
                        <div
                          className={`h-full ${
                            c.score >= 7.5
                              ? "bg-forest"
                              : c.score >= 5.5
                                ? "bg-ochre"
                                : "bg-crimson"
                          }`}
                          style={{ width: `${Math.min(100, Math.max(0, c.score * 10))}%` }}
                        />
                      </div>
                      <p className="text-[11.5px] leading-snug text-ink-subtle">{c.rationale}</p>
                    </div>
                  ))}
                </div>

                {matchingReview.unsupported_claims.length > 0 && (
                  <div className="border-t border-rule pt-3 space-y-2">
                    <h3 className="font-mono text-[10px] uppercase tracking-[0.1em] text-crimson font-semibold">
                      Claim checks ({matchingReview.unsupported_claims.length})
                    </h3>
                    {matchingReview.unsupported_claims.map((claim, idx) => (
                      <div
                        key={idx}
                        className="border border-rule bg-paper p-2.5 text-[12px] space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <StatusGlyph status={claim.verdict} compact />
                          <span className="font-mono text-[10px] uppercase text-ink-subtle">
                            {claim.severity}
                          </span>
                        </div>
                        <p className="font-medium text-ink">{claim.claim}</p>
                        {claim.explanation && (
                          <p className="text-[11.5px] text-ink-muted">{claim.explanation}</p>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {matchingReview.corrections.length > 0 && (
                  <div className="border-t border-rule pt-3 space-y-1.5">
                    <h3 className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-subtle font-semibold">
                      Suggested corrections
                    </h3>
                    <ul className="list-disc pl-4 space-y-1 text-[12px] text-ink-muted">
                      {matchingReview.corrections.map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
