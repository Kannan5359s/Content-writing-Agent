import { useState, type FormEvent } from "react";
import { ArrowUpRight, History, Search, Trash2 } from "lucide-react";
import {
  FORMAT_LABELS,
  TONE_LABELS,
  type RunSummary,
} from "../types/editorial";
import { StatusGlyph, formatDateTime } from "../components/StatusGlyph";

export function HistoryPage({
  runs,
  loading,
  onSearch,
  onOpenRun,
  onDeleteRun,
  onNewAssignment,
}: {
  runs: RunSummary[];
  loading: boolean;
  onSearch: (query: string) => void;
  onOpenRun: (runId: string) => void;
  onDeleteRun: (runId: string) => Promise<void>;
  onNewAssignment: () => void;
}) {
  const [query, setQuery] = useState("");
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    onSearch(query);
  };

  const handleDelete = async (runId: string) => {
    if (!window.confirm("Permanently delete this run and all persisted artifacts?")) return;
    setDeletingId(runId);
    try {
      await onDeleteRun(runId);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="border-b-2 border-ink pb-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-vermilion">
            Archive
          </p>
          <h1 className="mt-1 font-serif text-[30px] font-semibold leading-tight text-ink">
            Editorial run history
          </h1>
        </div>

        <form onSubmit={handleSubmit} className="flex items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-ink-subtle" />
            <input
              type="search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                if (!e.target.value) onSearch("");
              }}
              placeholder="Filter topic, audience..."
              className="w-60 border border-rule-strong bg-sheet py-1.5 pr-3 pl-8 text-[13px] text-ink placeholder:text-ink-subtle/70 focus:border-ink focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="border border-ink bg-ink px-3 py-1.5 font-mono text-[11px] uppercase tracking-[0.06em] text-sheet hover:bg-vermilion hover:border-vermilion"
          >
            Search
          </button>
        </form>
      </div>

      {loading ? (
        <div className="border border-rule bg-sheet py-16 text-center font-mono text-[12px] text-ink-subtle">
          Reading archive from SQLite...
        </div>
      ) : runs.length === 0 ? (
        <div className="border border-rule bg-sheet px-6 py-16 text-center">
          <div className="mx-auto mb-4 flex h-11 w-11 items-center justify-center border border-rule bg-paper text-ink-subtle">
            <History className="h-5 w-5" strokeWidth={1.5} />
          </div>
          <h2 className="font-serif text-[22px] font-semibold text-ink">No matching runs</h2>
          <p className="mt-2 text-[14px] text-ink-muted">
            {query
              ? "Try clearing your filter or searching another keyword."
              : "Completed and failed editorial runs will be archived here automatically."}
          </p>
          {!query && (
            <button
              type="button"
              onClick={onNewAssignment}
              className="mt-5 bg-vermilion px-4 py-2 text-[12px] font-semibold uppercase tracking-[0.08em] text-sheet hover:bg-vermilion-dark"
            >
              Create First Assignment
            </button>
          )}
        </div>
      ) : (
        <div className="overflow-x-auto border border-rule bg-sheet">
          <table className="w-full min-w-[820px] border-collapse text-left">
            <thead>
              <tr className="border-b-2 border-ink bg-paper/70 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted">
                <th className="px-4 py-3">Assignment</th>
                <th className="px-4 py-3">Format / Tone</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Sources</th>
                <th className="px-4 py-3">Rev</th>
                <th className="px-4 py-3">Score</th>
                <th className="px-4 py-3">Created</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-rule text-[13px]">
              {runs.map((run) => (
                <tr key={run.id} className="hover:bg-paper/60 transition-colors">
                  <td className="px-4 py-3.5 max-w-[320px]">
                    <button
                      type="button"
                      onClick={() => onOpenRun(run.id)}
                      className="text-left group"
                    >
                      <div className="font-serif text-[16px] font-medium text-ink group-hover:text-vermilion line-clamp-1">
                        {run.final_title || run.topic}
                      </div>
                      <div className="mt-0.5 text-[11.5px] text-ink-subtle line-clamp-1">
                        Audience: {run.target_audience}
                      </div>
                    </button>
                  </td>
                  <td className="px-4 py-3.5 whitespace-nowrap">
                    <div className="text-[12.5px] text-ink">{FORMAT_LABELS[run.content_format]}</div>
                    <div className="font-mono text-[10px] text-ink-subtle">
                      {TONE_LABELS[run.tone]}
                    </div>
                  </td>
                  <td className="px-4 py-3.5 whitespace-nowrap">
                    <StatusGlyph status={run.status} compact />
                  </td>
                  <td className="px-4 py-3.5 font-mono text-[12px] text-ink-muted">
                    {run.research_status ? `${run.source_count}` : "—"}
                  </td>
                  <td className="px-4 py-3.5 font-mono text-[12px] text-ink-muted">
                    {run.revision_count}/{run.max_revisions}
                  </td>
                  <td className="px-4 py-3.5 font-mono text-[12px] font-semibold text-ink">
                    {run.latest_score !== null ? run.latest_score.toFixed(2) : "—"}
                  </td>
                  <td className="px-4 py-3.5 font-mono text-[11px] text-ink-subtle whitespace-nowrap">
                    {formatDateTime(run.created_at)}
                  </td>
                  <td className="px-4 py-3.5 text-right whitespace-nowrap">
                    <div className="inline-flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => onOpenRun(run.id)}
                        className="inline-flex items-center gap-1 border border-rule-strong px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.06em] text-ink hover:border-vermilion hover:text-vermilion"
                      >
                        Open
                        <ArrowUpRight className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        disabled={deletingId === run.id}
                        aria-label={`Delete run ${run.id}`}
                        onClick={() => handleDelete(run.id)}
                        className="border border-rule p-1.5 text-ink-subtle hover:border-crimson hover:text-crimson disabled:opacity-40"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
