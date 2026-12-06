/* Generated from packages/core/schemas/releasegate-1.0/draft_actions_result.schema.json by pnpm gen:drafts. Do not edit. */

export type Body = string;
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
export type Citations = Evidence[];
export type DraftId = string;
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
/**
 * Kinds of document ``draft_actions`` writes (SPEC §5, tool 9). Drafts are never sent.
 */
export type DraftKind = "release_letter" | "resubmittal_request" | "approval_request" | "rfi";
export type PackageId = string | null;
/**
 * @minItems 1
 */
export type Points = [DraftPoint, ...DraftPoint[]];
export type Cites = number[];
/**
 * @minItems 1
 */
export type Sources = [DraftSource, ...DraftSource[]];
export type Rule = string;
export type RunId = string;
/**
 * Outcome of one release rule or one checker finding.
 */
export type RuleStatus = "pass" | "fail" | "unresolved";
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
export type Text = string;
export type ProjectId = string | null;
export type Status = "draft";
export type Subject = string;
export type SyntheticData = boolean;
export type Drafts = Draft[];
export type Withheld = string[];

/**
 * The ``result`` of a ``draft_actions`` envelope.
 */
export interface DraftActionsResult {
  drafts?: Drafts;
  withheld?: Withheld;
}
/**
 * One draft letter, request or RFI, for a person to review and send.
 */
export interface Draft {
  body: Body;
  citations?: Citations;
  draft_id: DraftId;
  from_role: Role;
  kind: DraftKind;
  package_id?: PackageId;
  points: Points;
  project_id?: ProjectId;
  status?: Status;
  subject: Subject;
  synthetic_data: SyntheticData;
  to_role: Role;
}
/**
 * One citation.
 *
 * For ``document`` evidence, ``doc_id`` and ``sha256`` are required, plus at least one
 * location: ``page`` (with an optional ``bbox``), ``row`` (spreadsheets), or
 * ``locator`` (for example ``body`` of an email). ``assumption`` and ``policy``
 * evidence must name their ``source``.
 */
export interface Evidence {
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
 * One numbered point of a draft, with what it rests on.
 */
export interface DraftPoint {
  cites?: Cites;
  sources: Sources;
  text: Text;
}
/**
 * The specialist output one point of a draft comes from.
 */
export interface DraftSource {
  rule: Rule;
  run_id: RunId;
  status?: RuleStatus | null;
  tool: ToolName;
}
