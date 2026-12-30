export type ContentFormat =
  | "article"
  | "deep_dive"
  | "briefing"
  | "newsletter"
  | "essay"
  | "technical_guide"
  | "thread_script";

export type ContentTone =
  | "analytical"
  | "authoritative"
  | "journalistic"
  | "conversational"
  | "technical"
  | "editorial_opinion";

export type AgentName = "planner" | "researcher" | "writer" | "reviewer";

export type ExecutionStatus =
  | "pending"
  | "running"
  | "completed"
  | "failed"
  | "skipped"
  | "degraded";

export type RunStatus =
  | "queued"
  | "running"
  | "approved"
  | "completed_with_warnings"
  | "rejected"
  | "failed"
  | "cancelled";

export type EvidenceStatus =
  | "verified"
  | "partially_verified"
  | "uncertain"
  | "conflicting";

export type ResearchStatus = "complete" | "partial" | "unavailable";

export type ReviewDecision = "approved" | "needs_revision" | "rejected";

export type AppPage = "workspace" | "pipeline" | "research" | "editor" | "history";

export interface ConfigStatus {
  gemini_configured: boolean;
  tavily_configured: boolean;
  gemini_model: string;
  ready: boolean;
  missing_credentials: string[];
  max_revisions: number;
  max_search_queries: number;
  approval_score_threshold: number;
  max_content_length: number;
  message: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  database_ok: boolean;
  config: ConfigStatus;
  timestamp: string;
}

export interface CreateRunRequest {
  topic: string;
  content_format: ContentFormat;
  target_audience: string;
  tone: ContentTone;
  additional_instructions: string;
  max_revisions?: number;
}

export interface OutlineSection {
  heading: string;
  purpose: string;
  key_points: string[];
  target_words: number;
}

export interface ResearchQuestion {
  question: string;
  search_query: string;
  priority: "high" | "medium" | "low";
  rationale: string;
}

export interface PlannerOutput {
  objective: string;
  audience_profile: string;
  editorial_angle: string;
  key_takeaways: string[];
  outline: OutlineSection[];
  research_questions: ResearchQuestion[];
  constraints: string[];
  recommended_word_count: number;
  queries_capped: boolean;
}

export interface ResearchSource {
  url: string;
  title: string;
  domain: string;
  snippet: string;
  query: string;
  published_date: string | null;
  score: number | null;
  injection_flagged: boolean;
  injection_reasons: string[];
}

export interface ResearchFinding {
  id: string;
  claim: string;
  supporting_sources: string[];
  evidence_status: EvidenceStatus;
  excerpt_note: string;
  question_addressed: string;
}

export interface ResearchOutput {
  research_status: ResearchStatus;
  research_summary: string;
  sources: ResearchSource[];
  findings: ResearchFinding[];
  gaps_and_uncertainties: string[];
  queries_executed: string[];
  dropped_unverified_urls: string[];
  injection_flags_count: number;
  errors: string[];
}

export interface DraftVersion {
  version: number;
  title: string;
  subtitle: string;
  content_markdown: string;
  sections_covered: string[];
  cited_source_urls: string[];
  unrecognized_urls: string[];
  revision_notes: string;
  word_count: number;
  character_count: number;
  truncated: boolean;
  is_user_edit: boolean;
  is_regeneration: boolean;
  created_at: string;
}

export interface CriterionScore {
  criterion:
    | "factual_grounding"
    | "source_integrity"
    | "structure_and_flow"
    | "clarity_and_style"
    | "audience_relevance"
    | "format_compliance";
  score: number;
  weight: number;
  rationale: string;
}

export interface ClaimCheck {
  claim: string;
  verdict: "supported" | "partially_supported" | "unsupported";
  severity: "low" | "medium" | "high";
  evidence_reference: string;
  explanation: string;
}

export interface ReviewReport {
  draft_version: number;
  decision: ReviewDecision;
  llm_raw_decision: ReviewDecision;
  overall_score: number;
  approval_threshold: number;
  criteria_scores: CriterionScore[];
  unsupported_claims: ClaimCheck[];
  grammar_and_clarity_issues: string[];
  corrections: string[];
  summary: string;
  approval_rationale: string;
  guardrail_overrides: string[];
  created_at: string;
}

export interface AgentExecutionRecord {
  id: string;
  run_id: string;
  agent_name: AgentName;
  attempt: number;
  cycle: number;
  status: ExecutionStatus;
  started_at: string;
  completed_at: string | null;
  duration_ms: number | null;
  model_used: string | null;
  input_summary: string;
  output_data: Record<string, unknown> | null;
  error_message: string | null;
  metadata: Record<string, unknown>;
}

export interface WorkflowEvent {
  id: number | null;
  run_id: string;
  event_type: string;
  agent_name: AgentName | null;
  status: string | null;
  message: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface RunSummary {
  id: string;
  topic: string;
  content_format: ContentFormat;
  target_audience: string;
  tone: ContentTone;
  status: RunStatus;
  revision_count: number;
  max_revisions: number;
  final_title: string | null;
  latest_score: number | null;
  research_status: ResearchStatus | null;
  source_count: number;
  word_count: number | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface RunDetail {
  id: string;
  topic: string;
  content_format: ContentFormat;
  target_audience: string;
  tone: ContentTone;
  additional_instructions: string;
  status: RunStatus;
  revision_count: number;
  max_revisions: number;
  plan: PlannerOutput | null;
  research: ResearchOutput | null;
  drafts: DraftVersion[];
  reviews: ReviewReport[];
  final_draft: DraftVersion | null;
  latest_review: ReviewReport | null;
  executions: AgentExecutionRecord[];
  events: WorkflowEvent[];
  error_message: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export const FORMAT_LABELS: Record<ContentFormat, string> = {
  article: "Feature Article",
  deep_dive: "Analytical Deep Dive",
  briefing: "Executive Briefing",
  newsletter: "Newsletter Issue",
  essay: "Editorial Essay",
  technical_guide: "Technical Guide",
  thread_script: "Thread Script",
};

export const TONE_LABELS: Record<ContentTone, string> = {
  journalistic: "Journalistic",
  analytical: "Analytical",
  authoritative: "Authoritative",
  conversational: "Conversational",
  technical: "Technical",
  editorial_opinion: "Editorial Opinion",
};

export const CRITERION_LABELS: Record<CriterionScore["criterion"], string> = {
  factual_grounding: "Factual Grounding",
  source_integrity: "Source Integrity",
  structure_and_flow: "Structure & Flow",
  clarity_and_style: "Clarity & Style",
  audience_relevance: "Audience Relevance",
  format_compliance: "Format Compliance",
};
