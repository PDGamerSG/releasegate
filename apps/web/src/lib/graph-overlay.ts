import { citationsOf, evidenceHref } from "@/lib/evidence";
import type { Decision } from "@/lib/releasegate/view";
import type { RuleStatus } from "@/lib/releasegate/envelope";
import { DECISION } from "@/lib/status";
import { alpha } from "@/preview/alpha";

/*
  Decisions laid over the evidence graph. Until the decision endpoints exist (RG-064) the
  only decisions are the labelled preview envelopes for Project Alpha, so the overlay
  covers Alpha and says so. Documents are matched by sha256, never by file name.
*/

export interface OverlayPackage {
  decision: Decision;
  label: string;
  lamp: string;
  color: string;
  summary: string;
  href: string;
}

export interface OverlayCitation {
  tag: string;
  rule: string;
  status: RuleStatus;
  detail: string;
  quote: string;
  href: string | null;
}

export interface Overlay {
  project: string;
  source: "preview";
  packages: Record<string, OverlayPackage>;
  /** Findings that cite each document, keyed by the document's sha256. */
  citations: Record<string, OverlayCitation[]>;
}

export function previewOverlay(): Overlay {
  const packages: Record<string, OverlayPackage> = {};
  const citations: Record<string, OverlayCitation[]> = {};
  for (const p of alpha.packages) {
    const d = DECISION[p.readiness.status];
    packages[p.tag] = { decision: p.readiness.status, label: d.label, lamp: d.lamp, color: d.color, summary: p.readiness.summary, href: `/packages/${p.tag.toLowerCase()}` };
    for (const c of citationsOf(p)) {
      const sha = c.evidence.sha256;
      if (!sha) continue;
      const list = (citations[sha] ??= []);
      if (list.some((x) => x.tag === p.tag && x.rule === c.rule && x.quote === c.evidence.quote)) continue;
      list.push({ tag: p.tag, rule: c.rule, status: c.status, detail: c.detail, quote: c.evidence.quote, href: evidenceHref(p.tag, c.evidence) });
    }
  }
  return { project: alpha.project_id, source: "preview", packages, citations };
}
