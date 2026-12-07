import { byPriority } from "@/preview/alpha";
import { documents } from "@/preview/documents";
import { citationsOf, evidenceHref } from "@/lib/evidence";
import { DECISION, ROLE_LABEL } from "@/lib/status";

export type MenuGroup = "Packages" | "Documents" | "Pages";

/** One place the command menu can go. Plain data, so a server layout can pass it to the client. */
export interface MenuEntry {
  id: string;
  group: MenuGroup;
  label: string;
  hint?: string;
  href: string;
  keywords: string[];
  /** Equipment tag, shown as a nameplate. */
  tag?: string;
  /** Pilot-lamp color of the package decision. */
  lamp?: string;
  status?: string;
}

const PAGES: MenuEntry[] = [
  { id: "page-try", group: "Pages", label: "Try your own package", href: "/try", keywords: ["upload", "assess", "my documents", "decide", "test", "own files"] },
  { id: "page-board", group: "Pages", label: "Release board", href: "/board", keywords: ["packages", "ranked", "board"] },
  { id: "page-review", group: "Pages", label: "Review queue", href: "/review", keywords: ["hand-offs", "handoffs", "questions", "inbox"] },
  { id: "page-drafts", group: "Pages", label: "Drafts", href: "/drafts", keywords: ["letters", "rfi", "resubmittal", "approval request", "release letter", "email"] },
  { id: "page-priority", group: "Pages", label: "Priority", href: "/priority", keywords: ["rank", "order", "chase", "cost of delay"] },
  { id: "page-calendar", group: "Pages", label: "Release calendar", href: "/calendar", keywords: ["ics", "subscribe", "due dates", "deadlines", "agenda", "webcal", "outlook", "google calendar"] },
  { id: "page-brief", group: "Pages", label: "Weekly release brief", href: "/brief", keywords: ["executive", "summary", "email", "report", "evidence packet", "print", "audit"] },
  { id: "page-analytics", group: "Pages", label: "Analytics", href: "/analytics", keywords: ["charts", "graphs", "dashboard", "metrics", "runway", "exposure"] },
  { id: "page-graph", group: "Pages", label: "Evidence graph", href: "/graph", keywords: ["neo4j", "network", "vendors", "people", "revisions", "links", "impact"] },
  { id: "page-vendors", group: "Pages", label: "Vendor scorecard", href: "/vendors", keywords: ["suppliers", "delivery risk", "reissues", "holds", "cancelled", "factory"] },
  { id: "page-lead-times", group: "Pages", label: "Lead-time ranges", href: "/lead-times", keywords: ["lead time", "quotes", "weeks", "delivery", "plan for", "history", "suppliers"] },
  { id: "page-evidence", group: "Pages", label: "Evidence register", href: "/documents", keywords: ["document index", "source", "citation", "register"] },
  { id: "page-policy", group: "Pages", label: "Policy and authority", href: "/policy", keywords: ["authority matrix", "rules", "settings", "yaml"] },
  { id: "page-overview", group: "Pages", label: "Overview", href: "/", keywords: ["home", "landing"] },
];

/** Packages in priority order, then every cited document (opening at its first citation), then pages. */
export function menuEntries(): MenuEntry[] {
  const ranked = byPriority();

  const packages: MenuEntry[] = ranked.map((p) => {
    const d = DECISION[p.readiness.status];
    const h = p.readiness.handoff;
    return {
      id: `pkg-${p.tag}`,
      group: "Packages",
      label: p.tag,
      hint: p.description,
      href: `/packages/${p.tag.toLowerCase()}`,
      keywords: [p.description, d.label, ...(h ? [ROLE_LABEL[h.role]] : [])],
      tag: p.tag,
      lamp: d.lamp,
      status: d.label,
    };
  });

  const seen = new Set<string>();
  const docs: MenuEntry[] = [];
  for (const p of ranked) {
    for (const c of citationsOf(p)) {
      const id = c.evidence.doc_id;
      const doc = id ? documents[id] : undefined;
      const href = evidenceHref(p.tag, c.evidence);
      if (!id || !doc || !href || seen.has(id)) continue;
      seen.add(id);
      docs.push({ id: `doc-${id}`, group: "Documents", label: doc.title, hint: doc.file, href, keywords: [doc.file, p.tag] });
    }
  }

  return [...packages, ...docs, ...PAGES];
}
