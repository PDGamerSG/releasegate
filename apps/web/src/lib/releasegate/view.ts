import type { Envelope, Evidence1, Finding, Handoff, Role } from "./envelope";

export type { Envelope, Finding, Handoff, Role };
export type Evidence = Evidence1;

/** The four values `check_release_readiness` may return (SPEC §6). */
export type Decision = "ready" | "ready_partial" | "blocked" | "needs_human";

/** The rule catalog the proof trace walks, in order (SPEC §6). */
export const RULES = [
  { id: "R1", name: "Controlling PO revision identified and executed" },
  { id: "R2", name: "Controlling submittal revision identified" },
  { id: "R3", name: "Disposition permits fabrication" },
  { id: "R4", name: "Approved-as-noted notes closed" },
  { id: "R5", name: "Configuration match" },
  { id: "R6", name: "Approver authority" },
  { id: "R7", name: "No later addenda or spec changes" },
  { id: "R8", name: "Commercial prerequisites" },
  { id: "R9", name: "Early or partial release exception" },
  { id: "R10", name: "Evidence completeness" },
] as const;

export type RuleId = (typeof RULES)[number]["id"];

/** A page of a PDF that has a rendered image for the evidence viewer. */
export interface PdfDocument {
  kind: "pdf";
  doc_id: string;
  file: string;
  title: string;
  sha256: string;
  /** Page size in PDF points; bboxes use the same space. */
  width: number;
  height: number;
  page_count: number;
  /** Rendered pages available in the preview, keyed by page number. */
  images: Record<number, string>;
}

export interface EmailDocument {
  kind: "email";
  doc_id: string;
  file: string;
  title: string;
  sha256: string;
  from: string;
  to: string;
  cc?: string;
  date: string;
  subject: string;
  body: string[];
  quoted: string[];
}

export interface SheetDocument {
  kind: "sheet";
  doc_id: string;
  file: string;
  title: string;
  sha256: string;
  sheet: string;
  header: string[];
  /** Spreadsheet rows with their 1-based row numbers. */
  rows: { row: number; cells: string[] }[];
}

export type SourceDocument = PdfDocument | EmailDocument | SheetDocument;

/** Result body of a `compute_release_window` envelope (SPEC §7.1). */
export type WindowResult = {
  clock_basis: "from_release" | "from_drawing_approval" | "aro" | "unstated";
  week_type: "calendar" | "working" | "unstated";
  lead_time_weeks: [number, number];
  ros_date: string;
  transit_days: number | null;
  transit_source: "quote" | "policy_default" | "unknown";
  site_buffer_days: number;
  latest_release: string | null;
  optimistic_release: string | null;
  slack_days: number | null;
  optimistic_slack_days: number | null;
};

export type ConfigState = "match" | "mismatch" | "missing" | "changed_after_approval";

export interface ConfigSide {
  value: string | null;
  evidence?: Evidence;
}

export interface ConfigRow {
  attribute: string;
  label: string;
  critical: boolean;
  po: ConfigSide;
  submittal: ConfigSide;
  state: ConfigState;
  note?: string;
}

export interface PriorityRow {
  rank: number;
  next_action: string;
  owner_role: Role;
  due_date: string | null;
}

export interface TimelineEvent {
  date: string;
  label: string;
  doc_id?: string;
  /** A verdict this event changed, if any. */
  effect?: string;
}

export interface PackageView {
  tag: string;
  type: string;
  description: string;
  spec_section: string;
  supplier: string;
  po: string;
  submittal: string;
  ofci: boolean;
  readiness: Envelope & { status: Decision };
  window: Envelope & { result: WindowResult };
  config: ConfigRow[];
  priority: PriorityRow;
  released_scope?: string;
  timeline: TimelineEvent[];
}

export interface ProjectView {
  project_id: string;
  name: string;
  as_of: string;
  timezone: string;
  synthetic: true;
  packages: PackageView[];
}
