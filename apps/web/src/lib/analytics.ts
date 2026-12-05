import type { Decision, Evidence, Handoff, PackageView, Role, RuleId } from "@/lib/releasegate/view";
import { RULES } from "@/lib/releasegate/view";
import type { RuleStatus } from "@/lib/releasegate/envelope";
import { DECISION_ORDER } from "@/lib/status";
import { costOfDelay } from "@/lib/policy";

/*
  Portfolio figures for the analytics view. Every number here is counted or summed by
  code from the envelopes, the policy and the document manifests; nothing is estimated.
*/

export interface DecisionCount {
  decision: Decision;
  count: number;
  tags: string[];
}

/** How many packages hold each decision, in severity order. */
export function decisionMix(packages: PackageView[]): DecisionCount[] {
  return DECISION_ORDER.map((decision) => {
    const tags = packages.filter((p) => p.readiness.status === decision).map((p) => p.tag);
    return { decision, count: tags.length, tags };
  });
}

/** Every hand-off a readiness envelope carries, whether single or listed. */
export function handoffsOf(p: PackageView): Handoff[] {
  const list = [...(p.readiness.handoffs ?? [])];
  if (p.readiness.handoff) list.unshift(p.readiness.handoff);
  return list;
}

export interface RunwayRow {
  tag: string;
  decision: Decision;
  /** Days from today to the latest safe release, using the slow end of the quoted lead time. */
  slack: number | null;
  /** Days from today to the release date that the fast end of the quote would allow. */
  optimistic: number | null;
  latest: string | null;
  optimisticDate: string | null;
}

export function runway(packages: PackageView[]): RunwayRow[] {
  return packages.map((p) => ({
    tag: p.tag,
    decision: p.readiness.status,
    slack: p.window.result.slack_days,
    optimistic: p.window.result.optimistic_slack_days,
    latest: p.window.result.latest_release,
    optimisticDate: p.window.result.optimistic_release,
  }));
}

export type CellStatus = RuleStatus | "not_applied";

export interface RuleCell {
  rule: RuleId;
  status: CellStatus;
  /** Findings the rule produced on this package, with their details. */
  findings: { status: RuleStatus; detail: string }[];
}

export interface RuleRow {
  tag: string;
  decision: Decision;
  cells: RuleCell[];
}

/** One rule's outcome on one package: any fail wins, then any unresolved, then pass. */
function combine(statuses: RuleStatus[]): CellStatus {
  if (statuses.length === 0) return "not_applied";
  if (statuses.includes("fail")) return "fail";
  if (statuses.includes("unresolved")) return "unresolved";
  return "pass";
}

export function ruleMatrix(packages: PackageView[]): RuleRow[] {
  return packages.map((p) => ({
    tag: p.tag,
    decision: p.readiness.status,
    cells: RULES.map(({ id }) => {
      const findings = (p.readiness.findings ?? []).filter((f) => f.rule === id).map((f) => ({ status: f.status, detail: f.detail }));
      return { rule: id, status: combine(findings.map((f) => f.status)), findings };
    }),
  }));
}

export interface RuleTotals {
  rule: RuleId;
  name: string;
  pass: number;
  fail: number;
  unresolved: number;
  not_applied: number;
}

export function ruleTotals(rows: RuleRow[]): RuleTotals[] {
  return RULES.map(({ id, name }, i) => {
    const totals: RuleTotals = { rule: id, name, pass: 0, fail: 0, unresolved: 0, not_applied: 0 };
    for (const row of rows) totals[row.cells[i].status] += 1;
    return totals;
  });
}

export interface RoleLoad {
  role: Role;
  tags: string[];
  /** Policy cost of delay of the packages waiting on this role, in USD per day. */
  exposure: number;
  /** The earliest due date among the role's hand-offs. */
  due: string | null;
}

/** Hand-offs grouped by the role that must act, largest daily exposure first. */
export function roleLoad(packages: PackageView[]): RoleLoad[] {
  const byRole = new Map<Role, RoleLoad>();
  for (const p of packages) {
    for (const h of handoffsOf(p)) {
      const load = byRole.get(h.role) ?? { role: h.role, tags: [], exposure: 0, due: null };
      if (!load.tags.includes(p.tag)) {
        load.tags.push(p.tag);
        load.exposure += costOfDelay(p.tag).usd;
      }
      if (h.due_date && (!load.due || h.due_date < load.due)) load.due = h.due_date;
      byRole.set(h.role, load);
    }
  }
  return [...byRole.values()].sort((a, b) => b.exposure - a.exposure || a.role.localeCompare(b.role));
}

/** Where a citation came from, in the words the register uses. */
export type EvidenceSource = "PDF text layer" | "OCR" | "Vision" | "Email body" | "Spreadsheet row" | "Schedule" | "Policy line" | "Stated input";

export const EVIDENCE_SOURCES: EvidenceSource[] = ["PDF text layer", "OCR", "Vision", "Email body", "Spreadsheet row", "Schedule", "Policy line", "Stated input"];

function sourceOf(e: Evidence): EvidenceSource {
  if (e.kind === "policy") return "Policy line";
  if (e.kind === "input" || e.kind === "assumption") return "Stated input";
  switch (e.method) {
    case "ocr":
      return "OCR";
    case "vision":
      return "Vision";
    case "email":
      return "Email body";
    case "spreadsheet":
      return "Spreadsheet row";
    case "schedule":
      return "Schedule";
    default:
      return "PDF text layer";
  }
}

/** Every citation in the readiness and window envelopes and the configuration diffs. */
export function allEvidence(packages: PackageView[]): Evidence[] {
  const out: Evidence[] = [];
  for (const p of packages) {
    for (const f of [...(p.readiness.findings ?? []), ...(p.window.findings ?? [])]) out.push(...(f.evidence ?? []));
    for (const row of p.config) {
      if (row.po.evidence) out.push(row.po.evidence);
      if (row.submittal.evidence) out.push(row.submittal.evidence);
    }
  }
  return out;
}

export interface SourceCount {
  source: EvidenceSource;
  count: number;
}

export function evidenceBySource(packages: PackageView[]): SourceCount[] {
  const counts = new Map<EvidenceSource, number>();
  for (const e of allEvidence(packages)) counts.set(sourceOf(e), (counts.get(sourceOf(e)) ?? 0) + 1);
  return EVIDENCE_SOURCES.map((source) => ({ source, count: counts.get(source) ?? 0 }))
    .filter((s) => s.count > 0)
    .sort((a, b) => b.count - a.count);
}

/** Distinct documents cited, by sha256. */
export function citedDocuments(packages: PackageView[]): number {
  return new Set(allEvidence(packages).flatMap((e) => (e.sha256 ? [e.sha256] : []))).size;
}

export interface ConfidencePoint {
  tag: string;
  decision: Decision;
  confidence: number;
  basis: string[];
}

export function confidencePoints(packages: PackageView[]): ConfidencePoint[] {
  return packages
    .map((p) => ({ tag: p.tag, decision: p.readiness.status, confidence: p.readiness.confidence, basis: p.readiness.confidence_basis ?? [] }))
    .sort((a, b) => a.confidence - b.confidence);
}

export interface Headline {
  packages: number;
  notReady: number;
  /** Cost of delay per day summed over packages that cannot release in full today. */
  exposure: number;
  /** The open window that closes first. */
  nextClose: { tag: string; days: number; date: string } | null;
  late: string[];
  citations: number;
  documents: number;
}

export function headline(packages: PackageView[]): Headline {
  const notReady = packages.filter((p) => p.readiness.status !== "ready");
  const open = packages
    .filter((p) => p.window.result.slack_days !== null && p.window.result.slack_days >= 0 && p.window.result.latest_release)
    .sort((a, b) => (a.window.result.slack_days ?? 0) - (b.window.result.slack_days ?? 0));
  const first = open[0];
  return {
    packages: packages.length,
    notReady: notReady.length,
    exposure: notReady.reduce((sum, p) => sum + costOfDelay(p.tag).usd, 0),
    nextClose: first ? { tag: first.tag, days: first.window.result.slack_days ?? 0, date: first.window.result.latest_release ?? "" } : null,
    late: packages.filter((p) => (p.window.result.slack_days ?? 0) < 0).map((p) => p.tag),
    citations: allEvidence(packages).length,
    documents: citedDocuments(packages),
  };
}

/** "USD 120K", "USD 1.3M". */
export function compactUsd(value: number): string {
  if (value >= 1_000_000) return `USD ${(value / 1_000_000).toFixed(value % 1_000_000 === 0 ? 0 : 1)}M`;
  if (value >= 1_000) return `USD ${Math.round(value / 1_000)}K`;
  return `USD ${value}`;
}
