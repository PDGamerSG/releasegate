/* Generated from packages/core/schemas/releasegate-1.0/calendar_result.schema.json by pnpm gen:calendar. Do not edit. */

export type AsOf = string;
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
export type Date = string;
export type Description = string;
/**
 * What the date of a calendar event means.
 */
export type CalendarEventKind = "handoff_due" | "latest_release" | "optimistic_release";
export type PackageId = string | null;
export type ProjectId = string | null;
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
 * @minItems 1
 */
export type Sources = [CalendarSource, ...CalendarSource[]];
export type Rule = string | null;
export type RunId = string;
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
export type SyntheticData = boolean;
export type Title = string;
export type Uid = string;
export type Events = CalendarEvent[];
export type Name = string;
export type Skipped = string[];
export type SyntheticData1 = boolean;

/**
 * The release calendar: events in date order, and the dates that could not be set.
 */
export interface CalendarResult {
  as_of: AsOf;
  events?: Events;
  name: Name;
  skipped?: Skipped;
  synthetic_data: SyntheticData1;
}
/**
 * One all-day date in the release calendar, with what it rests on.
 */
export interface CalendarEvent {
  citations?: Citations;
  date: Date;
  description: Description;
  kind: CalendarEventKind;
  package_id?: PackageId;
  project_id?: ProjectId;
  role?: Role | null;
  sources: Sources;
  synthetic_data: SyntheticData;
  title: Title;
  uid: Uid;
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
 * The specialist output a calendar event comes from.
 */
export interface CalendarSource {
  rule?: Rule;
  run_id: RunId;
  tool: ToolName;
}
