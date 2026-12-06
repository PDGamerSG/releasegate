import { rowsToCsv } from "./csv";
import type { PackageView } from "./releasegate/view";

const columns = [
  "Rank", "Project", "Package", "Decision", "Failing/unresolved rules", "Hand-off role",
  "Action", "Due date", "Latest release date", "Slack days", "Document", "Page", "Quote",
];

/** Use the board's existing order and the engine's ranks, even when rows are filtered. */
export function boardCsv(packages: readonly PackageView[], projectId: string): string {
  const rows = packages.map(({ tag, readiness, priority, window }) => {
    const openRules = new Set(readiness.findings?.filter(({ status }) => status !== "pass").map(({ rule }) => rule));
    const citation = priority.primary_citation;
    return [
      String(priority.rank),
      projectId,
      tag,
      readiness.status,
      [...openRules].join(", "),
      priority.owner_role,
      priority.next_action,
      priority.due_date ?? "",
      window.result.latest_release ?? "",
      String(window.result.slack_days ?? ""),
      citation?.document ?? "",
      String(citation?.page ?? ""),
      citation?.quote ?? "",
    ];
  });
  return rowsToCsv([columns, ...rows]);
}
