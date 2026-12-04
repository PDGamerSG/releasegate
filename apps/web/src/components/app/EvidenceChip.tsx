"use client";

import Link from "next/link";
import type { Evidence } from "@/lib/releasegate/view";
import { evidenceHref } from "@/lib/evidence";
import { documents } from "@/preview/documents";
import { cn } from "@/lib/format";

function where(e: Evidence): string {
  if (typeof e.page === "number") return `page ${e.page}`;
  if (typeof e.row === "number") return `row ${e.row}`;
  if (e.locator) return e.locator;
  return "";
}

function fileLabel(docId: string): string {
  const doc = documents[docId];
  return doc ? doc.file.replace(/\.(pdf|eml|xlsx)$/i, "") : docId;
}

/**
 * One citation. Document citations open in the evidence viewer; policy and input
 * citations show their source, since there is no page to open.
 */
export function EvidenceChip({ tag, evidence: e, active = false, jump = "narrow" }: { tag: string; evidence: Evidence; active?: boolean; jump?: "always" | "narrow" }) {
  const href = e.doc_id ? evidenceHref(tag, e) : null;

  if (!href || !e.doc_id) {
    const label = e.kind === "policy" ? "Policy" : e.kind === "assumption" ? "Assumption" : "Input";
    return (
      <span className="inline-flex max-w-full items-start gap-2 rounded-md border border-dashed border-line-strong px-2.5 py-1.5 text-[12.5px] leading-snug text-text-2">
        <span className="shrink-0 font-semibold text-text">{label}</span>
        <span className="min-w-0">
          <span className="font-mono text-[12px]">{e.quote}</span>
          {e.source && <span className="block text-[11.5px] text-text-3">{e.source}</span>}
        </span>
      </span>
    );
  }

  return (
    <Link
      href={href}
      scroll={false}
      replace
      onClick={() => {
        const wide = window.matchMedia("(min-width: 1024px)").matches;
        if (jump === "always" || !wide) {
          requestAnimationFrame(() => document.getElementById("evidence")?.scrollIntoView({ behavior: "smooth", block: "start" }));
        }
      }}
      aria-current={active ? "true" : undefined}
      className={cn(
        "group inline-flex max-w-full items-start gap-2 rounded-md border px-2.5 py-1.5 text-left text-[12.5px] leading-snug transition-colors",
        active ? "border-accent bg-accent/10 text-text" : "border-line bg-bg/50 text-text-2 hover:border-line-strong hover:text-text",
      )}
    >
      <svg width="11" height="13" viewBox="0 0 11 13" aria-hidden className="mt-[3px] shrink-0 text-text-3">
        <path d="M1 .5h6l3.5 3.5v8.5H1z" fill="none" stroke="currentColor" />
        <path d="M3 7h5M3 9.5h5" stroke="var(--highlight-line)" strokeWidth="1.4" />
      </svg>
      <span className="min-w-0">
        <span className="font-mono text-[12px] text-text">&ldquo;{e.quote}&rdquo;</span>
        <span className="block text-[11.5px] text-text-3">
          {fileLabel(e.doc_id)}, {where(e)}
        </span>
      </span>
    </Link>
  );
}
