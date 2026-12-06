/* Generated from packages/core/schemas/releasegate-1.0/envelope.schema.json by pnpm gen:envelope. Do not edit. */

export type AsOf = string;
export type Confidence = number;
export type ConfidenceBasis = string[];
export type Code = string | null;
export type Detail = string;
export type Bbox = [unknown, unknown, unknown, unknown] | null;
export type Column = string | null;
export type DocId = string | null;
/**
 * What a piece of evidence points at.
 */
export type EvidenceKind = "document" | "assumption" | "policy" | "input";
export type Locator = string | null;
/**
 * How a value was read from its source. Drives confidence (SPEC §6).
 */
export type ExtractionMethod =
  | "native_text"
  | "ocr"
  | "vision"
  | "model_extracted"
  | "spreadsheet"
  | "email"
  | "schedule"
  | "structured_input"
  | "manual";
export type Page = number | null;
export type Quote = string;
export type Row = number | null;
export type Sha256 = string | null;
export type Sheet = string | null;
export type Source = string | null;
export type Evidence = Evidence1[];
export type Rule = string;
/**
 * Outcome of one release rule or one checker finding.
 */
export type RuleStatus = "pass" | "fail" | "unresolved";
export type Findings = Finding[];
export type DueDate = string | null;
export type EvidenceNeeded = string;
export type Question = string | null;
export type Reason = string;
/**
 * Project role that owns an action or an approval. Used in hand-offs.
 */
export type Role =
  | "buyer"
  | "procurement_manager"
  | "project_engineer"
  | "engineer_of_record"
  | "project_manager"
  | "owner_representative"
  | "supplier"
  | "contracts_manager"
  | "document_controller"
  | "scheduler";
export type Rule1 = string | null;
export type Handoffs = Handoff[];
export type Cached = boolean;
export type CostUsd = number;
export type InputTokens = number;
export type LatencyMs = number;
export type Model = string;
export type OutputTokens = number;
export type PromptHash = string | null;
export type PromptId = string | null;
export type PromptVersion = string | null;
export type Purpose = string | null;
export type ModelUsage = ModelUsage1[];
export type PackageId = string | null;
export type ProjectId = string | null;
export type RunId = string;
export type Schema = "releasegate/1.0";
/**
 * Top-level ``status`` of a ``releasegate/1.0`` envelope.
 *
 * ``check_release_readiness`` uses the four decision values. Other specialists use
 * ``ok`` when they produced a complete answer, ``needs_human`` when they abstained,
 * and ``error`` when the input could not be processed.
 */
export type EnvelopeStatus = "ready" | "ready_partial" | "blocked" | "needs_human" | "ok" | "error";
export type Summary = string;
export type SyntheticData = boolean;
export type TimingMs = number;
/**
 * The ten specialists (SPEC §5).
 */
export type ToolName =
  | "ingest_documents"
  | "resolve_controlling_records"
  | "match_configuration"
  | "check_authority"
  | "track_review_notes"
  | "check_release_readiness"
  | "compute_release_window"
  | "rank_release_priority"
  | "draft_actions"
  | "watch_changes";
export type Warnings = string[];

/**
 * Structured, cited answer from one specialist.
 */
export interface Envelope {
  as_of: AsOf;
  confidence: Confidence;
  confidence_basis?: ConfidenceBasis;
  findings?: Findings;
  handoff?: Handoff | null;
  handoffs?: Handoffs;
  model_usage?: ModelUsage;
  package_id?: PackageId;
  project_id?: ProjectId;
  result?: Result;
  run_id: RunId;
  schema?: Schema;
  status: EnvelopeStatus;
  summary: Summary;
  synthetic_data: SyntheticData;
  timing_ms?: TimingMs;
  tool: ToolName;
  warnings?: Warnings;
}
/**
 * One rule or check outcome with its evidence.
 *
 * ``pass`` and ``fail`` must cite at least one piece of evidence. Only ``unresolved``
 * may stand without it, because missing evidence is exactly what it reports.
 */
export interface Finding {
  code?: Code;
  detail: Detail;
  evidence?: Evidence;
  rule: Rule;
  status: RuleStatus;
}
/**
 * One citation.
 *
 * For ``document`` evidence, ``doc_id`` and ``sha256`` are required, plus at least one
 * location: ``page`` (with an optional ``bbox``), ``row`` (spreadsheets), or
 * ``locator`` (for example ``body`` of an email). ``assumption`` and ``policy``
 * evidence must name their ``source``.
 */
export interface Evidence1 {
  bbox?: Bbox;
  column?: Column;
  doc_id?: DocId;
  kind?: EvidenceKind;
  locator?: Locator;
  method?: ExtractionMethod | null;
  page?: Page;
  quote: Quote;
  row?: Row;
  sha256?: Sha256;
  sheet?: Sheet;
  source?: Source;
}
/**
 * Who must act, why, and exactly what evidence would settle the question.
 */
export interface Handoff {
  due_date?: DueDate;
  evidence_needed: EvidenceNeeded;
  question?: Question;
  reason: Reason;
  role: Role;
  rule?: Rule1;
}
/**
 * One language-model call, metered (SPEC §19 rule 8).
 */
export interface ModelUsage1 {
  cached?: Cached;
  cost_usd?: CostUsd;
  input_tokens?: InputTokens;
  latency_ms?: LatencyMs;
  model: Model;
  output_tokens?: OutputTokens;
  prompt_hash?: PromptHash;
  prompt_id?: PromptId;
  prompt_version?: PromptVersion;
  purpose?: Purpose;
}
export interface Result {
  [k: string]: unknown;
}
