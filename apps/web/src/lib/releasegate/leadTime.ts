/* Generated from packages/core/schemas/releasegate-1.0/lead_time_result.schema.json by pnpm gen:lead-time. Do not edit. */

export type AsOf = string;
/**
 * Event that starts a supplier's lead-time clock (SPEC §7.1).
 */
export type ClockBasis = "aro" | "from_drawing_approval" | "from_release" | "unstated";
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
export type Rule = string | null;
export type Note = string;
export type PackageId = string;
/**
 * Equipment package type. Each type has its own attribute catalog.
 */
export type PackageType = "switchgear" | "switchboard" | "transformer" | "generator" | "ups" | "pdu" | "ats" | "other";
export type PastQuotes = number;
export type PastQuotesLonger = number;
/**
 * Where a package's own quote sits against the past quotes on its basis.
 */
export type LeadTimePosition = "shorter_than_history" | "within_history" | "longer_than_history" | "no_history";
export type ProjectId = string;
export type DocId = string;
/**
 * @minItems 1
 */
export type Evidence = [Evidence1, ...Evidence1[]];
export type Bbox = [unknown, unknown, unknown, unknown] | null;
export type Column = string | null;
export type DocId1 = string | null;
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
export type MaxWeeks = string;
export type MinWeeks = string;
export type PackageId1 = string;
export type ProjectId1 = string;
export type QuoteDate = string | null;
export type QuoteNumber = string | null;
export type ReadingConfidence = number;
export type SupplierName = string | null;
/**
 * Whether a lead time in weeks counts calendar weeks or working weeks.
 */
export type WeekType = "calendar" | "working" | "unstated";
export type Method = string;
export type Confidence = number;
export type ConfidenceBasis = string[];
export type PackageId2 = string;
export type ProjectId2 = string;
export type Weeks = string;
export type Projects = string[];
/**
 * @minItems 1
 */
export type Quotes = [QuotedLeadTime, ...QuotedLeadTime[]];
export type SampleSize = number;
export type LeadTimeStatus = "ok" | "needs_human";
export type Summary = string;
export type Suppliers = number;
export type Ranges = LeadTimeRange[];
export type DocId2 = string | null;
export type Evidence2 = Evidence1[];
export type PackageId3 = string;
export type ProjectId3 = string;
export type Reason1 = string;
export type Skipped = SkippedQuote[];
export type SyntheticData = boolean;

/**
 * Lead-time ranges by equipment type and basis, largest sample first.
 */
export interface LeadTimeResult {
  as_of: AsOf;
  comparison?: LeadTimeComparison | null;
  method: Method;
  ranges?: Ranges;
  skipped?: Skipped;
  synthetic_data: SyntheticData;
}
/**
 * A package's own quote against the past quotes on the same basis.
 *
 * The comparison is advice for the person who checks the quote. It never replaces the
 * quote: the release window is always computed from the package's own quote.
 */
export interface LeadTimeComparison {
  clock_basis?: ClockBasis | null;
  handoff?: Handoff | null;
  note: Note;
  package_id: PackageId;
  package_type: PackageType;
  past_quotes: PastQuotes;
  past_quotes_longer: PastQuotesLonger;
  position: LeadTimePosition;
  project_id: ProjectId;
  quoted?: QuotedLeadTime | null;
  week_type?: WeekType | null;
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
  rule?: Rule;
}
/**
 * One past quote a range rests on, with the lines that print its lead time.
 */
export interface QuotedLeadTime {
  doc_id: DocId;
  evidence: Evidence;
  max_weeks: MaxWeeks;
  min_weeks: MinWeeks;
  package_id: PackageId1;
  project_id: ProjectId1;
  quote_date?: QuoteDate;
  quote_number?: QuoteNumber;
  reading_confidence: ReadingConfidence;
  supplier_name?: SupplierName;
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
  doc_id?: DocId1;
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
 * What suppliers quoted for one equipment type on one basis.
 */
export interface LeadTimeRange {
  clock_basis: ClockBasis;
  confidence: Confidence;
  confidence_basis: ConfidenceBasis;
  handoff?: Handoff | null;
  longest?: LeadTimePoint | null;
  package_type: PackageType;
  plan_for?: LeadTimePoint | null;
  projects: Projects;
  quotes: Quotes;
  sample_size: SampleSize;
  shortest?: LeadTimePoint | null;
  status: LeadTimeStatus;
  summary: Summary;
  suppliers: Suppliers;
  typical_high?: LeadTimePoint | null;
  typical_low?: LeadTimePoint | null;
  week_type: WeekType;
}
/**
 * One number of a range: a value a past quote prints, and where it prints it.
 */
export interface LeadTimePoint {
  evidence: Evidence1;
  package_id: PackageId2;
  project_id: ProjectId2;
  weeks: Weeks;
}
/**
 * A quote left out of every range, and why.
 */
export interface SkippedQuote {
  doc_id?: DocId2;
  evidence?: Evidence2;
  package_id: PackageId3;
  project_id: ProjectId3;
  reason: Reason1;
}
