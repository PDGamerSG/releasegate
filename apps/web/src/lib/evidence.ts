import type { Evidence, PackageView } from "@/lib/releasegate/view";
import type { RuleStatus } from "@/lib/releasegate/envelope";
import { documents } from "@/preview/documents";

export type Box = [number, number, number, number];

/** The bbox of a citation as numbers, or null when it has none. */
export function boxOf(e: Evidence): Box | null {
  if (!Array.isArray(e.bbox) || e.bbox.length !== 4) return null;
  const b = e.bbox.map(Number);
  return b.every(Number.isFinite) ? (b as Box) : null;
}

/** Where a citation points inside its document: a page, a spreadsheet row, or the whole email. */
export interface Location {
  doc_id: string;
  page?: number;
  row?: number;
}

export function locationOf(e: Evidence): Location | null {
  if (!e.doc_id) return null;
  if (typeof e.page === "number") return { doc_id: e.doc_id, page: e.page };
  if (typeof e.row === "number") return { doc_id: e.doc_id, row: e.row };
  return { doc_id: e.doc_id };
}

/** `doc:page`, `doc:row` or `doc`, as used in the `evidence` search parameter. */
export function locationKey(l: Location): string {
  if (l.page !== undefined) return `${l.doc_id}:${l.page}`;
  if (l.row !== undefined) return `${l.doc_id}:${l.row}`;
  return l.doc_id;
}

export function parseLocation(value: string | null): Location | null {
  if (!value) return null;
  const [doc_id, n] = value.split(":");
  const doc = documents[doc_id];
  if (!doc) return null;
  const num = Number(n);
  if (doc.kind === "pdf") return { doc_id, page: Number.isInteger(num) && num >= 1 && num <= doc.page_count ? num : 1 };
  if (doc.kind === "sheet") return Number.isInteger(num) ? { doc_id, row: num } : { doc_id };
  return { doc_id };
}

export function parseBox(value: string | null): Box | null {
  if (!value) return null;
  const b = value.split("-").map(Number);
  return b.length === 4 && b.every(Number.isFinite) ? (b as Box) : null;
}

/** Link to a package with one citation open in the evidence viewer. */
export function evidenceHref(tag: string, e: Evidence): string | null {
  const l = locationOf(e);
  if (!l) return null;
  const box = boxOf(e);
  const params = new URLSearchParams({ evidence: locationKey(l) });
  if (box) params.set("box", box.join("-"));
  return `/packages/${tag.toLowerCase()}?${params.toString()}#evidence`;
}

export function sameLocation(a: Location | null, b: Location | null): boolean {
  return !!a && !!b && a.doc_id === b.doc_id && a.page === b.page && a.row === b.row;
}

/** A citation together with the finding it supports. */
export interface Cited {
  evidence: Evidence;
  rule: string;
  status: RuleStatus;
  detail: string;
  tool: "readiness" | "window";
}

export function citationsOf(pkg: PackageView): Cited[] {
  const out: Cited[] = [];
  for (const [tool, env] of [
    ["readiness", pkg.readiness],
    ["window", pkg.window],
  ] as const) {
    for (const f of env.findings ?? []) {
      for (const e of f.evidence ?? []) out.push({ evidence: e, rule: f.rule, status: f.status, detail: f.detail, tool });
    }
  }
  return out;
}

/** The citation to open first: the first failing or unresolved one, else the first document citation. */
export function defaultLocation(pkg: PackageView): { location: Location; box: Box | null } | null {
  const cited = citationsOf(pkg).filter((c) => c.evidence.doc_id && documents[c.evidence.doc_id]);
  const pick = cited.find((c) => c.status === "fail") ?? cited.find((c) => c.status === "unresolved") ?? cited[0];
  if (!pick) return null;
  const location = locationOf(pick.evidence);
  return location ? { location, box: boxOf(pick.evidence) } : null;
}
