import { daysBetween } from "@/lib/format";
import type { Decision, Handoff } from "@/lib/releasegate/view";
import { DECISION, ROLE_LABEL } from "@/lib/status";

export interface QueueItem {
  tag: string;
  decision: Decision;
  handoff: Handoff;
  releasedScope?: string;
  evidenceHref: string;
}

export const DEADLINE_FILTERS = [
  { id: "all", label: "All deadlines" },
  { id: "overdue", label: "Overdue" },
  { id: "upcoming", label: "Due within 7 days" },
  { id: "undated", label: "No due date" },
] as const;

export type DeadlineFilter = (typeof DEADLINE_FILTERS)[number]["id"];

export function matchesDeadline(dueDate: string | null | undefined, asOf: string, filter: DeadlineFilter): boolean {
  if (filter === "all") return true;
  if (!dueDate) return filter === "undated";
  const days = daysBetween(asOf, dueDate);
  if (filter === "overdue") return days < 0;
  return filter === "upcoming" && days >= 0 && days <= 7;
}

function csvField(value: string): string {
  // Treat spreadsheet formula prefixes as text when someone opens the CSV in a spreadsheet.
  const text = /^[\t\r\n]|^\s*[=+@-]/.test(value) ? `'${value}` : value;
  return `"${text.replaceAll('"', '""')}"`;
}

export function reviewCsv(items: QueueItem[], asOf: string, origin: string): string {
  const header = [
    "Dataset", "As of", "Package", "Decision", "Owner", "Due date", "Rule",
    "Reason", "Evidence needed", "Draft question", "Released scope", "Evidence link",
  ];
  const rows = items.map(({ tag, decision, handoff, releasedScope, evidenceHref }) => [
    "Synthetic preview",
    asOf,
    tag,
    DECISION[decision].label,
    ROLE_LABEL[handoff.role],
    handoff.due_date ?? "",
    handoff.rule ?? "",
    handoff.reason,
    handoff.evidence_needed,
    handoff.question ?? "",
    releasedScope ?? "",
    new URL(evidenceHref, origin).href,
  ]);
  return [header, ...rows].map((row) => row.map(csvField).join(",")).join("\r\n") + "\r\n";
}
