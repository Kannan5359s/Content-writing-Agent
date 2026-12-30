export function StatusGlyph({
  status,
  label,
  compact = false,
}: {
  status: string;
  label?: string;
  compact?: boolean;
}) {
  const map: Record<
    string,
    { text: string; bg: string; border: string; dot: string; display: string; pulse?: boolean }
  > = {
    approved: {
      text: "text-forest",
      bg: "bg-forest-soft",
      border: "border-forest/30",
      dot: "bg-forest",
      display: "Approved",
    },
    complete: {
      text: "text-forest",
      bg: "bg-forest-soft",
      border: "border-forest/30",
      dot: "bg-forest",
      display: "Complete",
    },
    completed: {
      text: "text-forest",
      bg: "bg-forest-soft",
      border: "border-forest/30",
      dot: "bg-forest",
      display: "Completed",
    },
    verified: {
      text: "text-forest",
      bg: "bg-forest-soft",
      border: "border-forest/30",
      dot: "bg-forest",
      display: "Verified",
    },
    supported: {
      text: "text-forest",
      bg: "bg-forest-soft",
      border: "border-forest/30",
      dot: "bg-forest",
      display: "Supported",
    },
    running: {
      text: "text-cobalt",
      bg: "bg-cobalt-soft",
      border: "border-cobalt/35",
      dot: "bg-cobalt",
      display: "Running",
      pulse: true,
    },
    queued: {
      text: "text-cobalt",
      bg: "bg-cobalt-soft",
      border: "border-cobalt/25",
      dot: "bg-cobalt/70",
      display: "Queued",
    },
    partially_verified: {
      text: "text-ochre",
      bg: "bg-ochre-soft",
      border: "border-ochre/30",
      dot: "bg-ochre",
      display: "Partially verified",
    },
    partially_supported: {
      text: "text-ochre",
      bg: "bg-ochre-soft",
      border: "border-ochre/30",
      dot: "bg-ochre",
      display: "Partially supported",
    },
    partial: {
      text: "text-ochre",
      bg: "bg-ochre-soft",
      border: "border-ochre/30",
      dot: "bg-ochre",
      display: "Partial",
    },
    degraded: {
      text: "text-ochre",
      bg: "bg-ochre-soft",
      border: "border-ochre/30",
      dot: "bg-ochre",
      display: "Degraded",
    },
    needs_revision: {
      text: "text-ochre",
      bg: "bg-ochre-soft",
      border: "border-ochre/35",
      dot: "bg-ochre",
      display: "Needs revision",
    },
    completed_with_warnings: {
      text: "text-ochre",
      bg: "bg-ochre-soft",
      border: "border-ochre/35",
      dot: "bg-ochre",
      display: "Completed w/ warnings",
    },
    uncertain: {
      text: "text-ochre",
      bg: "bg-ochre-soft",
      border: "border-ochre/30",
      dot: "bg-ochre",
      display: "Uncertain",
    },
    conflicting: {
      text: "text-crimson",
      bg: "bg-crimson-soft",
      border: "border-crimson/35",
      dot: "bg-crimson",
      display: "Conflicting",
    },
    unavailable: {
      text: "text-crimson",
      bg: "bg-crimson-soft",
      border: "border-crimson/30",
      dot: "bg-crimson",
      display: "Unavailable",
    },
    unsupported: {
      text: "text-crimson",
      bg: "bg-crimson-soft",
      border: "border-crimson/35",
      dot: "bg-crimson",
      display: "Unsupported",
    },
    rejected: {
      text: "text-crimson",
      bg: "bg-crimson-soft",
      border: "border-crimson/35",
      dot: "bg-crimson",
      display: "Rejected",
    },
    failed: {
      text: "text-crimson",
      bg: "bg-crimson-soft",
      border: "border-crimson/35",
      dot: "bg-crimson",
      display: "Failed",
    },
    cancelled: {
      text: "text-ink-muted",
      bg: "bg-desk",
      border: "border-rule-strong",
      dot: "bg-ink-subtle",
      display: "Cancelled",
    },
    pending: {
      text: "text-ink-subtle",
      bg: "bg-transparent",
      border: "border-rule",
      dot: "bg-rule-strong",
      display: "Pending",
    },
  };

  const token = map[status] ?? {
    text: "text-ink-muted",
    bg: "bg-desk",
    border: "border-rule",
    dot: "bg-ink-subtle",
    display: status,
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 border font-mono uppercase tracking-[0.06em] whitespace-nowrap ${token.text} ${token.bg} ${token.border} ${
        compact ? "px-1.5 py-0.5 text-[10px]" : "px-2 py-0.5 text-[11px]"
      }`}
    >
      <span
        className={`inline-block h-1.5 w-1.5 shrink-0 ${token.dot} ${token.pulse ? "animate-ink-pulse" : ""}`}
      />
      {label ?? token.display}
    </span>
  );
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(2)}s`;
}
