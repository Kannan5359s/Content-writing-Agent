import { useState } from "react";
import { AlertTriangle, BookOpen, ExternalLink, ShieldAlert } from "lucide-react";
import type { AppPage, EvidenceStatus, RunDetail } from "../types/editorial";
import { StatusGlyph } from "../components/StatusGlyph";

const FILTER_OPTIONS: Array<{ id: "all" | EvidenceStatus; label: string }> = [
  { id: "all", label: "All Findings" },
  { id: "verified", label: "Verified" },
  { id: "partially_verified", label: "Partially Verified" },
  { id: "uncertain", label: "Uncertain" },
  { id: "conflicting", label: "Conflicting" },
];

export function ResearchDeskPage({
  run,
  onNavigate,
}: {
  run: RunDetail | null;
  onNavigate: (page: AppPage) => void;
}) {
  const [filter, setFilter] = useState<"all" | EvidenceStatus>("all");

  if (!run) {
    return (
      <div className="border border-rule bg-sheet px-6 py-16 text-center">
        <div className="mx-auto mb-4 flex h-11 w-11 items-center justify-center border border-rule bg-paper text-ink-subtle">
          <BookOpen className="h-5 w-5" strokeWidth={1.5} />
        </div>
        <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-vermilion mb-1.5">
          Research Desk
        </p>
        <h1 className="font-serif text-[26px] font-semibold text-ink">Research Desk is empty</h1>
        <p className="mx-auto mt-2 max-w-[44ch] text-[14px] text-ink-muted">
          Open a completed run or launch a new assignment to inspect verified findings, source
          titles, validated URLs, excerpts, and evidence status.
        </p>
        <button
          type="button"
          onClick={() => onNavigate("workspace")}
          className="mt-6 bg-vermilion px-4 py-2 text-[12px] font-semibold uppercase tracking-[0.08em] text-sheet hover:bg-vermilion-dark"
        >
          New Assignment
        </button>
      </div>
    );
  }

  const research = run.research;
  if (!research) {
    return (
      <div className="border border-rule bg-sheet px-6 py-16 text-center">
        <h1 className="font-serif text-[24px] font-semibold text-ink">
          Research has not completed yet
        </h1>
        <p className="mt-2 text-[14px] text-ink-muted">
          Current run status: <strong className="font-mono">{run.status}</strong>. Check the Live
          Workflow view for execution progress or errors.
        </p>
        <button
          type="button"
          onClick={() => onNavigate("pipeline")}
          className="mt-5 border border-rule-strong px-4 py-2 text-[12px] font-medium text-ink hover:border-ink"
        >
          Inspect Live Workflow
        </button>
      </div>
    );
  }

  const filteredFindings =
    filter === "all"
      ? research.findings
      : research.findings.filter((f) => f.evidence_status === filter);

  return (
    <div className="space-y-6">
      <div className="border-b-2 border-ink pb-4 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-vermilion">
              Research Desk
            </span>
            <StatusGlyph status={research.research_status} compact />
          </div>
          <h1 className="mt-1.5 font-serif text-[28px] font-semibold leading-tight text-ink">
            {run.topic}
          </h1>
          <p className="mt-2 max-w-[78ch] text-[14px] leading-relaxed text-ink-muted">
            {research.research_summary}
          </p>
        </div>

        <div className="flex gap-5 font-mono text-[11px] border border-rule bg-sheet px-4 py-2.5">
          <div>
            <span className="block text-[10px] uppercase text-ink-subtle">Sources</span>
            <span className="text-[16px] font-semibold text-ink">{research.sources.length}</span>
          </div>
          <div className="border-l border-rule pl-5">
            <span className="block text-[10px] uppercase text-ink-subtle">Findings</span>
            <span className="text-[16px] font-semibold text-ink">{research.findings.length}</span>
          </div>
          <div className="border-l border-rule pl-5">
            <span className="block text-[10px] uppercase text-ink-subtle">Queries</span>
            <span className="text-[16px] font-semibold text-ink">
              {research.queries_executed.length}
            </span>
          </div>
        </div>
      </div>

      {/* Explicit unavailable / error banner */}
      {(research.research_status === "unavailable" || research.errors.length > 0) && (
        <div
          role="alert"
          className="border border-crimson/35 bg-crimson-soft/80 px-4 py-3 text-[13px] text-crimson space-y-1"
        >
          <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.06em] font-semibold">
            <AlertTriangle className="h-3.5 w-3.5" />
            {research.research_status === "unavailable"
              ? "External Research Unavailable"
              : "Partial Search Errors Encountered"}
          </div>
          <ul className="list-disc pl-5 text-[12px] space-y-0.5">
            {research.errors.length > 0 ? (
              research.errors.map((err, i) => <li key={i}>{err}</li>)
            ) : (
              <li>Zero verified web results were returned for the executed queries.</li>
            )}
          </ul>
        </div>
      )}

      {/* Anti-fabrication & prompt-injection transparency strip */}
      {(research.dropped_unverified_urls.length > 0 || research.injection_flags_count > 0) && (
        <div className="border border-ochre/35 bg-ochre-soft/80 px-4 py-2.5 text-[12px] text-ochre flex flex-wrap items-center gap-x-6 gap-y-1">
          {research.dropped_unverified_urls.length > 0 && (
            <span className="inline-flex items-center gap-1.5">
              <ShieldAlert className="h-3.5 w-3.5" />
              Removed {research.dropped_unverified_urls.length} unverified URL(s) not present in
              retrieved search results.
            </span>
          )}
          {research.injection_flags_count > 0 && (
            <span className="inline-flex items-center gap-1.5">
              <ShieldAlert className="h-3.5 w-3.5" />
              Flagged {research.injection_flags_count} source(s) containing potential prompt
              injection patterns; treated strictly as untrusted data.
            </span>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        {/* Findings column */}
        <section className="lg:col-span-7 space-y-4 lg:sticky lg:top-28 lg:self-start">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-serif text-[22px] font-semibold text-ink">Evidence ledger</h2>
            <div className="flex flex-wrap gap-1">
              {FILTER_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setFilter(opt.id)}
                  className={`border px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.06em] transition-colors ${
                    filter === opt.id
                      ? "border-ink bg-ink text-sheet"
                      : "border-rule bg-sheet text-ink-muted hover:border-ink-muted"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {filteredFindings.length === 0 ? (
            <div className="border border-rule bg-sheet px-5 py-10 text-center text-[13px] text-ink-subtle">
              No findings match this evidence filter.
            </div>
          ) : (
            <div className="divide-y divide-rule border border-rule bg-sheet">
              {filteredFindings.map((finding) => (
                <article key={finding.id} className="p-4 space-y-2">
                  <div className="flex items-start justify-between gap-3">
                    <p className="text-[14px] font-medium leading-relaxed text-ink">
                      {finding.claim}
                    </p>
                    <StatusGlyph status={finding.evidence_status} compact />
                  </div>
                  {finding.excerpt_note && (
                    <p className="text-[12px] italic text-ink-muted">{finding.excerpt_note}</p>
                  )}
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    {finding.supporting_sources.length === 0 ? (
                      <span className="font-mono text-[11px] text-ink-subtle">
                        No verified backing URL attached.
                      </span>
                    ) : (
                      finding.supporting_sources.map((url) => (
                        <a
                          key={url}
                          href={url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex max-w-full items-center gap-1 border border-rule bg-paper px-2 py-0.5 font-mono text-[10px] text-cobalt hover:border-vermilion hover:text-vermilion truncate"
                        >
                          <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                          <span className="truncate">{url}</span>
                        </a>
                      ))
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}

          {/* Gaps & uncertainties */}
          {research.gaps_and_uncertainties.length > 0 && (
            <div className="border border-rule bg-paper p-4">
              <h3 className="font-mono text-[11px] uppercase tracking-[0.1em] text-ochre font-semibold mb-2">
                Open gaps &amp; uncertainties
              </h3>
              <ul className="list-disc pl-5 space-y-1 text-[13px] text-ink-muted">
                {research.gaps_and_uncertainties.map((gap, i) => (
                  <li key={i}>{gap}</li>
                ))}
              </ul>
            </div>
          )}
        </section>

        {/* Retrieved Sources column */}
        <aside className="lg:col-span-5 space-y-4">
          <h2 className="font-serif text-[22px] font-semibold text-ink">
            Retrieved sources ({research.sources.length})
          </h2>

          {research.sources.length === 0 ? (
            <div className="border border-rule bg-sheet px-5 py-10 text-center text-[13px] text-ink-subtle">
              No external sources retrieved for this run.
            </div>
          ) : (
            <div className="divide-y divide-rule border border-rule bg-sheet">
              {research.sources.map((src, idx) => (
                <article key={src.url} className="p-4 space-y-1.5">
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-subtle">
                      [{idx + 1}] {src.domain}
                      {src.published_date ? ` · ${src.published_date}` : ""}
                    </span>
                    {src.injection_flagged && (
                      <span className="border border-ochre/40 bg-ochre-soft px-1.5 py-0.5 font-mono text-[9px] uppercase text-ochre">
                        Sanitized
                      </span>
                    )}
                  </div>
                  <a
                    href={src.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-start gap-1.5 font-serif text-[16px] font-medium leading-snug text-ink hover:text-vermilion"
                  >
                    <span>{src.title}</span>
                    <ExternalLink className="mt-1 h-3 w-3 shrink-0 text-ink-subtle" />
                  </a>
                  <p className="text-[12px] leading-relaxed text-ink-muted">{src.snippet}</p>
                  <p className="font-mono text-[10px] text-ink-subtle truncate">
                    Query: &ldquo;{src.query}&rdquo;
                  </p>
                  {src.injection_flagged && src.injection_reasons.length > 0 && (
                    <p className="font-mono text-[10px] text-ochre">
                      Flagged patterns: {src.injection_reasons.join(", ")}
                    </p>
                  )}
                </article>
              ))}
            </div>
          )}

          {research.queries_executed.length > 0 && (
            <div className="border border-rule bg-paper p-4">
              <h3 className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-subtle mb-2">
                Executed search queries
              </h3>
              <ol className="list-decimal pl-5 space-y-1 font-mono text-[11px] text-ink-muted">
                {research.queries_executed.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ol>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
