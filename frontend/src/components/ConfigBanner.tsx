import { AlertTriangle } from "lucide-react";
import type { ConfigStatus } from "../types/editorial";

export function ConfigBanner({
  config,
  backendError,
}: {
  config: ConfigStatus | null;
  backendError: string | null;
}) {
  if (backendError) {
    return (
      <div className="border-b border-crimson/35 bg-crimson-soft/80 px-5 py-2.5 text-xs text-crimson">
        <div className="mx-auto flex max-w-[1440px] items-center gap-2.5 font-mono">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
          <span>
            BACKEND UNREACHABLE — {backendError}. Start FastAPI on{" "}
            <code className="border border-crimson/25 bg-sheet px-1">127.0.0.1:8000</code> to
            run workflows or read history.
          </span>
        </div>
      </div>
    );
  }

  if (!config || config.ready) return null;

  return (
    <div className="border-b border-ochre/35 bg-ochre-soft/90 px-5 py-2.5 text-xs text-ochre">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-x-6 gap-y-1.5 lg:flex-nowrap">
        <div className="flex items-center gap-2.5 min-w-0">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
          <span className="leading-snug">
            <strong className="font-semibold">Live execution disabled:</strong> Missing{" "}
            <span className="font-mono font-medium">
              {config.missing_credentials.join(", ")}
            </span>
            . Copy <code className="border border-ochre/25 bg-sheet px-1 font-mono">.env.example</code>{" "}
            to <code className="border border-ochre/25 bg-sheet px-1 font-mono">backend/.env</code>{" "}
            with real credentials. No mock outputs are served in production.
          </span>
        </div>
        <span className="shrink-0 whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.06em]">
          Gemini: {config.gemini_configured ? "SET" : "UNSET"} · Tavily:{" "}
          {config.tavily_configured ? "SET" : "UNSET"}
        </span>
      </div>
    </div>
  );
}
