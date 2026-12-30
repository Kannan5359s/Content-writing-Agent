import type {
  ContentFormat,
  ContentTone,
  CreateRunRequest,
  DraftVersion,
  HealthResponse,
  RunDetail,
  RunSummary,
  WorkflowEvent,
} from "../types/editorial";

export class ApiError extends Error {
  status: number;
  code?: string;
  missingCredentials?: string[];

  constructor(
    message: string,
    status: number,
    options?: { code?: string; missingCredentials?: string[] },
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = options?.code;
    this.missingCredentials = options?.missingCredentials;
  }
}

async function parseErrorResponse(res: Response): Promise<ApiError> {
  let message = `Request failed (${res.status})`;
  let code: string | undefined;
  let missingCredentials: string[] | undefined;

  try {
    const data = (await res.json()) as {
      detail?:
        | string
        | { error?: string; message?: string; missing_credentials?: string[] }
        | Array<{ loc?: Array<string | number>; msg?: string }>;
    };
    if (typeof data.detail === "string") {
      message = data.detail;
    } else if (Array.isArray(data.detail)) {
      message = data.detail
        .map((item) => {
          const field = item.loc ? item.loc[item.loc.length - 1] : "field";
          return `${String(field)}: ${item.msg ?? "invalid"}`;
        })
        .join("; ");
    } else if (data.detail && typeof data.detail === "object") {
      message = data.detail.message ?? message;
      code = data.detail.error;
      missingCredentials = data.detail.missing_credentials;
    }
  } catch {
    // Non-JSON error body
  }

  return new ApiError(message, res.status, { code, missingCredentials });
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch("/api/health");
  if (!res.ok) throw await parseErrorResponse(res);
  return (await res.json()) as HealthResponse;
}

export async function listRuns(search?: string): Promise<RunSummary[]> {
  const params = new URLSearchParams({ limit: "80" });
  if (search && search.trim()) params.set("q", search.trim());
  const res = await fetch(`/api/runs?${params.toString()}`);
  if (!res.ok) throw await parseErrorResponse(res);
  return (await res.json()) as RunSummary[];
}

export async function getRun(runId: string): Promise<RunDetail> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}`);
  if (!res.ok) throw await parseErrorResponse(res);
  return (await res.json()) as RunDetail;
}

export async function createRun(payload: CreateRunRequest): Promise<RunDetail> {
  const res = await fetch("/api/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return (await res.json()) as RunDetail;
}

export async function deleteRun(runId: string): Promise<void> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}`, {
    method: "DELETE",
  });
  if (!res.ok) throw await parseErrorResponse(res);
}

export async function cancelRun(runId: string): Promise<void> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/cancel`, {
    method: "POST",
  });
  if (!res.ok) throw await parseErrorResponse(res);
}

export async function saveDraftEdit(
  runId: string,
  payload: { title?: string; subtitle?: string; content_markdown: string },
): Promise<DraftVersion> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/draft`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return (await res.json()) as DraftVersion;
}

export async function regenerateDraft(
  runId: string,
  payload: {
    instructions: string;
    tone?: ContentTone;
    content_format?: ContentFormat;
    max_revisions?: number;
  },
): Promise<RunDetail> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/regenerate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseErrorResponse(res);
  return (await res.json()) as RunDetail;
}

export function getExportUrl(runId: string, version?: number): string {
  const base = `/api/runs/${encodeURIComponent(runId)}/export`;
  return version ? `${base}?version=${version}` : base;
}

export function subscribeToRunEvents(
  runId: string,
  handlers: {
    onEvent: (event: WorkflowEvent) => void;
    onStreamEnd: () => void;
    onError: (err: Event) => void;
  },
): () => void {
  const source = new EventSource(`/api/runs/${encodeURIComponent(runId)}/events`);

  const knownEvents = [
    "run_queued",
    "run_started",
    "agent_started",
    "agent_completed",
    "agent_failed",
    "run_completed",
    "run_failed",
    "run_cancelled",
    "draft_edited",
    "regeneration_queued",
  ];

  const listener = (msg: MessageEvent<string>) => {
    try {
      const parsed = JSON.parse(msg.data) as WorkflowEvent;
      handlers.onEvent(parsed);
    } catch {
      // Ignore malformed SSE payloads
    }
  };

  for (const evtName of knownEvents) {
    source.addEventListener(evtName, listener as EventListener);
  }

  source.addEventListener("stream_end", () => {
    source.close();
    handlers.onStreamEnd();
  });

  source.onerror = (err) => {
    handlers.onError(err);
  };

  return () => {
    source.close();
  };
}
