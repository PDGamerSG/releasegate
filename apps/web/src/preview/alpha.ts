/*
  SYNTHETIC. Project Alpha is a fictional 96 MW data center campus.

  The verdicts, release windows, configuration diffs and priority ranks below are the
  engine's own output: `just engine-export` ingests every Alpha package folder in
  data/synthetic, runs check_release_readiness (R1 to R10), match_configuration,
  compute_release_window and rank_release_priority, and writes engine/alpha.json. Nothing
  in those envelopes is written by hand. Only the package descriptions and the document
  timelines are written here, from the Alpha document set, to give each package context.
*/
import type {
  ConfigRow,
  ConfigState,
  Decision,
  Envelope,
  Evidence,
  PackageView,
  PriorityRow,
  ProjectView,
  Role,
  TimelineEvent,
  WindowResult,
} from "@/lib/releasegate/view";
import { documentByFile, getDocument } from "./documents";
import snapshot from "./engine/alpha.json";

/* ------------------------------------------------------- engine output shapes */

interface Side {
  doc_id: string;
  revision: string;
  text: string | null;
  value: string | null;
  evidence: Evidence | null;
}

interface Comparison {
  key: string;
  label: string;
  release_critical: boolean;
  status: "match" | "mismatch" | "missing" | "unreadable" | "review" | "not_stated";
  po: Side;
  submittal: Side;
  detail: string;
}

interface Change {
  key: string;
  kind: "changed" | "added" | "removed" | "unreadable";
  before: Side;
  after: Side;
  covered: boolean;
  blocking: boolean;
  detail: string;
}

interface RevisionRef {
  doc_id: string;
  revision: string;
  revision_date: string | null;
}

interface ConfigurationResult {
  po: RevisionRef | null;
  submittal: RevisionRef | null;
  approval_date: string | null;
  comparisons: Comparison[];
  changes_after_approval: Change[];
}

interface ReleasedScope {
  scope: string;
  sections: string | null;
  detail: string;
}

interface PriorityResultRow {
  rank: number;
  package_id: string;
  next_action: string;
  owner_role: Role;
  due_date: string | null;
  evidence: Evidence[];
}

interface EnginePackage {
  package_id: string;
  package_type: string;
  readiness: Envelope;
  configuration: Envelope;
  window: Envelope | null;
  window_error: string | null;
}

interface EngineSnapshot {
  synthetic_data: boolean;
  project_id: string;
  as_of: string;
  policy_source: string | null;
  packages: EnginePackage[];
  priority: Envelope | null;
}

const engine = snapshot as unknown as EngineSnapshot;

/* -------------------------------------------- package context, from the documents */

interface Context {
  type: string;
  description: string;
  spec_section: string;
  supplier: string;
  po_number: string;
  submittal_number: string;
  ofci: boolean;
  /** Document events, each naming its file in the Alpha document set. */
  timeline: { date: string; label: string; file?: string; effect?: string }[];
}

const CONTEXT: Record<string, Context> = {
  "SWGR-A": {
    type: "Switchgear",
    description: "480 V main switchgear lineup, six sections",
    spec_section: "26 23 00",
    supplier: "Thornbury Cross Energy Apparatus",
    po_number: "PO-ALPHA-1001",
    submittal_number: "26 23 00-003",
    ofci: false,
    timeline: [
      { date: "2026-04-10", label: "Quote Q-SG-2231 received", file: "Q-SG-2231.pdf" },
      { date: "2026-05-04", label: "PO-ALPHA-1001 Rev 0 issued", file: "PO-ALPHA-1001_rev0.pdf" },
      { date: "2026-06-22", label: "Submittal Rev A issued" },
      { date: "2026-07-06", label: "Rev A returned Revise and Resubmit" },
      { date: "2026-07-27", label: "Submittal Rev B issued" },
      { date: "2026-08-14", label: "Rev B stamped No Exceptions Taken", file: "262300-003_RevB_reviewed.pdf", effect: "Release allowed" },
      { date: "2026-10-19", label: "PO Rev 3 raises main bus and breaker to 4000 A", file: "PO-ALPHA-1001_rev3.pdf", effect: "Ready became blocked (R5)" },
    ],
  },
  "XFMR-2": {
    type: "Transformer",
    description: "2500 kVA pad-mounted transformer",
    spec_section: "26 12 19",
    supplier: "Rowanbrae Energy Apparatus",
    po_number: "PO-ALPHA-1007",
    submittal_number: "26 12 19-002",
    ofci: false,
    timeline: [
      { date: "2026-04-27", label: "Quote Q-7731 received", file: "Q-7731.pdf" },
      { date: "2026-05-18", label: "PO-ALPHA-1007 Amendment 00 issued", file: "PO-ALPHA-1007_rev0.pdf" },
      { date: "2026-06-29", label: "Submittal Rev A issued" },
      { date: "2026-07-17", label: "Rev A stamped No Exceptions Taken", file: "261219-002_RevA_reviewed.pdf", effect: "Needs a person: lead-time basis unknown" },
    ],
  },
  "UPS-1": {
    type: "UPS",
    description: "1250 kVA modular UPS",
    spec_section: "26 33 53",
    supplier: "Oakhaven Critical Power",
    po_number: "PO-ALPHA-1012",
    submittal_number: "26 33 53-001",
    ofci: false,
    timeline: [
      { date: "2026-05-12", label: "Quote Q-UPS-0418 received", file: "Q-UPS-0418.pdf" },
      { date: "2026-06-01", label: "PO-ALPHA-1012 Rev 0 issued", file: "PO-ALPHA-1012_rev0.pdf" },
      { date: "2026-07-06", label: "Submittal Rev A issued" },
      { date: "2026-07-24", label: "Rev A stamped Furnish as Corrected", file: "263353-001_RevA_reviewed.pdf", effect: "Release allowed" },
      { date: "2026-09-21", label: "PO Rev 1 moves the delivery point", file: "PO1012 revised delivery.pdf", effect: "Re-checked: still ready" },
      { date: "2026-09-21", label: "Same PO uploaded again under another name; same hash, ignored" },
    ],
  },
  "SWGR-B": {
    type: "Switchgear",
    description: "480 V distribution switchgear, five sections",
    spec_section: "26 23 00",
    supplier: "Thornbury Cross Energy Apparatus",
    po_number: "PO-ALPHA-1004",
    submittal_number: "26 23 00-004",
    ofci: false,
    timeline: [
      { date: "2026-04-24", label: "Quote Q-SG-2240 received", file: "Q-SG-2240.pdf" },
      { date: "2026-05-11", label: "PO-ALPHA-1004 Rev 0 issued", file: "PO-ALPHA-1004_rev0.pdf" },
      { date: "2026-09-07", label: "Submittal Rev A issued" },
      { date: "2026-09-25", label: "Rev A returned Revise and Resubmit", file: "262300-004_RevA_reviewed.pdf", effect: "Blocked (R3)" },
      { date: "2026-11-09", label: "Submittal Rev B issued for review", file: "262300-004_RevB.pdf" },
      { date: "2026-11-30", label: "Owner releases sections 1 and 2 early", file: "swgr-b-early-release-2.eml", effect: "Blocked became ready for sections 1 and 2" },
    ],
  },
  "SWBD-1": {
    type: "Switchboard",
    description: "480 V distribution switchboard",
    spec_section: "26 24 13",
    supplier: "Kestrel Ridge Energy Apparatus",
    po_number: "PO-ALPHA-1009",
    submittal_number: "26 24 13-001",
    ofci: false,
    timeline: [
      { date: "2026-05-02", label: "Quote Q-SB-1190 received", file: "Q-SB-1190.pdf" },
      { date: "2026-06-08", label: "PO-ALPHA-1009 Rev 0 issued", file: "PO-ALPHA-1009_rev0.pdf" },
      { date: "2026-07-13", label: "Submittal Rev A issued" },
      { date: "2026-07-31", label: "Rev A stamped Make Corrections Noted, two comments", file: "262413-001_RevA_comments.pdf", effect: "Blocked (R4, comment 1)" },
      { date: "2026-08-20", label: "Contractor asks to close comment 1" },
      { date: "2026-08-24", label: "Engineer of Record: comment 1 remains open", file: "swbd-1-comment-1-2.eml", effect: "Still blocked" },
    ],
  },
  "GEN-1": {
    type: "Generator",
    description: "2500 kW standby generator",
    spec_section: "26 32 13",
    supplier: "Wrenfield Critical Power",
    po_number: "PO-ALPHA-1015",
    submittal_number: "26 32 13-001",
    ofci: false,
    timeline: [
      { date: "2026-03-30", label: "Quote Q-GN-5502 received", file: "Q-GN-5502.pdf" },
      { date: "2026-04-20", label: "PO-ALPHA-1015 Rev 0 issued", file: "PO-ALPHA-1015_rev0.pdf" },
      { date: "2026-06-01", label: "Submittal Rev A issued" },
      { date: "2026-06-19", label: "Rev A stamped Make Corrections Noted", file: "263213-001_RevA_reviewed.pdf", effect: "Blocked (R4, comment 1)" },
      { date: "2026-07-08", label: "Engineer of Record closes comment 1", file: "gen-1-comment-1-2.eml", effect: "Blocked became ready" },
      { date: "2026-12-01", label: "Conservative release window closes", effect: "Ready, 6 days late" },
    ],
  },
};

/* ------------------------------------------------------------- engine to view */

function configRows(result: ConfigurationResult): ConfigRow[] {
  const changes = new Map(result.changes_after_approval.map((c) => [c.key, c]));
  return result.comparisons
    .filter((c) => c.status !== "not_stated")
    .map((c) => {
      const change = changes.get(c.key);
      const changed = change !== undefined && change.kind === "changed" && !change.covered;
      const state: ConfigState = changed && c.status !== "match" ? "changed_after_approval" : (c.status as Exclude<Comparison["status"], "not_stated">);
      return {
        attribute: c.key,
        label: c.label,
        critical: c.release_critical,
        po: { value: c.po.text, evidence: c.po.evidence ?? undefined },
        submittal: { value: c.submittal.text, evidence: c.submittal.evidence ?? undefined },
        state,
        note: changed ? `Changed in PO Rev ${change.after.revision} after approval` : c.status === "match" ? undefined : c.detail,
      };
    });
}

function priorityRow(tag: string): PriorityRow {
  const rows = (engine.priority?.result?.rows ?? []) as PriorityResultRow[];
  const row = rows.find((r) => r.package_id === tag);
  if (!row) throw new Error(`The engine snapshot ranks no package ${tag}; rerun just engine-export`);
  const citation = row.evidence.find((evidence) => getDocument(evidence.doc_id))
    ?? row.evidence.find((evidence) => evidence.doc_id);
  return {
    rank: row.rank,
    next_action: row.next_action,
    owner_role: row.owner_role,
    due_date: row.due_date,
    primary_citation: citation?.doc_id
      ? { document: getDocument(citation.doc_id)?.file ?? citation.doc_id, page: citation.page, quote: citation.quote }
      : undefined,
  };
}

function revision(number: string, ref: RevisionRef | null): string {
  return ref ? `${number} Rev ${ref.revision}` : `${number}, not identified`;
}

function toView(p: EnginePackage): PackageView {
  const context = CONTEXT[p.package_id];
  if (!context) throw new Error(`No context written for package ${p.package_id}`);
  if (!p.window) throw new Error(`The engine returned no window for ${p.package_id}: ${p.window_error}`);
  const config = p.configuration.result as unknown as ConfigurationResult;
  const decision = p.readiness.result?.decision as { released_scope: ReleasedScope | null } | undefined;
  const timeline: TimelineEvent[] = context.timeline.map(({ file, ...event }) => ({
    ...event,
    doc_id: file ? documentByFile(file)?.doc_id : undefined,
  }));
  return {
    tag: p.package_id,
    type: context.type,
    description: context.description,
    spec_section: context.spec_section,
    supplier: context.supplier,
    po: revision(context.po_number, config.po),
    submittal: revision(context.submittal_number, config.submittal),
    ofci: context.ofci,
    readiness: p.readiness as Envelope & { status: Decision },
    window: p.window as Envelope & { result: WindowResult },
    config: configRows(config),
    priority: priorityRow(p.package_id),
    released_scope: decision?.released_scope?.detail,
    timeline,
  };
}

const packages = engine.packages.map(toView).sort((a, b) => a.priority.rank - b.priority.rank);

export const alpha: ProjectView = {
  project_id: engine.project_id,
  name: "Project Alpha, 96 MW data center campus",
  as_of: engine.as_of,
  timezone: "Asia/Kolkata",
  synthetic: true,
  packages,
};

export function getPackage(tag: string): PackageView | undefined {
  return alpha.packages.find((p) => p.tag.toLowerCase() === tag.toLowerCase());
}

/** Packages in `rank_release_priority` order (SPEC §7.2). */
export function byPriority(): PackageView[] {
  return [...alpha.packages].sort((a, b) => a.priority.rank - b.priority.rank);
}
