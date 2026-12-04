import { citationsOf, evidenceHref, locationOf } from "@/lib/evidence";
import type { RuleStatus } from "@/lib/releasegate/envelope";
import type { PackageView, SourceDocument } from "@/lib/releasegate/view";

export interface EvidenceReference {
  tag: string;
  label: string;
  rule: string;
  status: RuleStatus;
  quote: string;
  href: string;
}

export interface EvidenceRegisterEntry {
  id: string;
  title: string;
  file: string;
  kind: SourceDocument["kind"];
  references: EvidenceReference[];
}

export const DOCUMENT_KIND = { pdf: "PDF", email: "Email", sheet: "Spreadsheet" } as const;

export function buildEvidenceRegister(
  packages: readonly PackageView[],
  docs: Readonly<Record<string, SourceDocument>>,
): EvidenceRegisterEntry[] {
  const entries = new Map<string, EvidenceRegisterEntry>();
  const seen = new Set<string>();

  for (const pkg of packages) {
    for (const { evidence, rule, status, tool } of citationsOf(pkg)) {
      const location = locationOf(evidence);
      const href = evidenceHref(pkg.tag, evidence);
      const doc = location && docs[location.doc_id];
      if (!location || !href || !doc || doc.sha256 !== evidence.sha256 || !evidence.quote) continue;
      if (doc.kind === "pdf" && (!location.page || !doc.images[location.page])) continue;
      if (doc.kind === "sheet" && !doc.rows.some(({ row }) => row === location.row)) continue;

      const key = JSON.stringify([href, rule, status, evidence.quote]);
      if (seen.has(key)) continue;
      seen.add(key);

      const label = doc.kind === "pdf" ? `Page ${location.page}`
        : doc.kind === "sheet" ? `Row ${location.row}`
        : "Email body";
      const entry = entries.get(doc.doc_id) ?? {
        id: doc.doc_id, title: doc.title, file: doc.file, kind: doc.kind, references: [],
      };
      entry.references.push({ tag: pkg.tag, label, rule: tool === "window" ? "Window" : rule, status, quote: evidence.quote, href });
      entries.set(doc.doc_id, entry);
    }
  }

  return [...entries.values()].sort((a, b) => a.title.localeCompare(b.title, "en"));
}

export function filterEvidenceRegister(
  entries: EvidenceRegisterEntry[],
  query: string,
  tag: string,
  kind: SourceDocument["kind"] | "",
): EvidenceRegisterEntry[] {
  const terms = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  return entries.flatMap((entry) => {
    if (kind && entry.kind !== kind) return [];
    const references = entry.references.filter((ref) => {
      if (tag && ref.tag !== tag) return false;
      const text = [entry.title, entry.file, ref.tag, ref.rule, ref.quote].join(" ").toLowerCase();
      return terms.every((term) => text.includes(term));
    });
    return references.length ? [{ ...entry, references }] : [];
  });
}
