"use client";

import Link from "next/link";
import { useState } from "react";
import { Nameplate, RulePill } from "@/components/app/Status";
import { DOCUMENT_KIND, filterEvidenceRegister, type EvidenceRegisterEntry } from "@/lib/evidence-register";

type Kind = EvidenceRegisterEntry["kind"];
const control = "mt-1.5 h-11 w-full rounded-lg border border-line bg-bg px-3 text-[14px] text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent";

export function EvidenceRegister({ entries }: { entries: EvidenceRegisterEntry[] }) {
  const [query, setQuery] = useState("");
  const [tag, setTag] = useState("");
  const [kind, setKind] = useState<Kind | "">("");
  const packages = [...new Set(entries.flatMap(({ references }) => references.map((ref) => ref.tag)))].sort();
  const shown = filterEvidenceRegister(entries, query, tag, kind);

  function clearFilters() {
    setQuery("");
    setTag("");
    setKind("");
  }

  return (
    <section aria-label="Project evidence" className="space-y-4">
      <div className="grid gap-4 rounded-xl border border-line bg-surface p-4 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)] md:p-5">
        <label className="text-[13px] font-medium text-text-2">
          Search evidence
          <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="e.g. 4000AF or R5" className={control} />
        </label>
        <label className="text-[13px] font-medium text-text-2">
          Package
          <select value={tag} onChange={(event) => setTag(event.target.value)} className={control}>
            <option value="">All packages</option>
            {packages.map((item) => <option key={item}>{item}</option>)}
          </select>
        </label>
        <label className="text-[13px] font-medium text-text-2">
          Format
          <select value={kind} onChange={(event) => setKind(event.target.value as Kind | "")} className={control}>
            <option value="">All formats</option>
            {Object.entries(DOCUMENT_KIND).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
      </div>

      <div className="flex min-h-8 items-center justify-between gap-4 px-1">
        <p role="status" className="text-[13px] text-text-3">
          {shown.length} of {entries.length} documents
        </p>
        {(query || tag || kind) && (
          <button type="button" onClick={clearFilters} className="min-h-8 text-[13px] font-medium text-text-2 underline underline-offset-4 hover:text-text">
            Clear filters
          </button>
        )}
      </div>

      {shown.length ? (
        <ul className="space-y-2" aria-label="Matching documents">
          {shown.map((entry) => <DocumentRow key={entry.id} entry={entry} />)}
        </ul>
      ) : (
        <div className="rounded-xl border border-dashed border-line-strong py-10 text-center">
          <p className="text-[15px] font-medium text-text">No matching documents</p>
          <p className="mt-1 text-[13px] text-text-3">Try another search or clear a filter.</p>
        </div>
      )}
    </section>
  );
}

function DocumentRow({ entry }: { entry: EvidenceRegisterEntry }) {
  const tags = [...new Set(entry.references.map(({ tag }) => tag))];
  return (
    <li>
      <details className="group rounded-xl border border-line bg-surface">
        <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-4 gap-y-2 rounded-xl px-4 py-3.5 transition-colors hover:bg-surface-2/60 md:px-5 [&::-webkit-details-marker]:hidden">
          <span className="grid h-9 min-w-12 shrink-0 place-items-center rounded-md border border-line bg-bg px-2 font-mono text-[11px] text-text-2">
            {entry.kind === "sheet" ? "XLSX" : DOCUMENT_KIND[entry.kind]}
          </span>
          <span className="min-w-0 flex-[1_1_13rem]">
            <span className="block text-[15px] font-semibold leading-snug">{entry.title}</span>
            <span className="block break-all font-mono text-[12px] text-text-3">{entry.file}</span>
          </span>
          <span className="flex flex-wrap items-center gap-1" aria-label="Cited by packages">
            {tags.map((tag) => <Nameplate key={tag} tag={tag} size="sm" />)}
          </span>
          <span className="ml-auto flex items-center gap-2 text-[12px] tabular text-text-3">
            {entry.references.length} {entry.references.length === 1 ? "citation" : "citations"}
            <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" className="transition-transform group-open:rotate-180" aria-hidden>
              <path d="m4 6 4 4 4-4" />
            </svg>
          </span>
        </summary>
        <ul className="divide-y divide-line border-t border-line" aria-label="Document citations">
          {entry.references.map((ref, index) => (
            <li key={index} className="flex flex-wrap items-start gap-x-4 gap-y-2 px-4 py-3.5 md:px-5">
              <div className="min-w-0 flex-[1_1_23rem]">
                <div className="flex flex-wrap items-center gap-2 text-[12px] font-medium text-text-3">
                  <span>{ref.tag} · {ref.rule} · {ref.label}</span>
                  <RulePill status={ref.status} className="h-5 min-w-0 text-[11px]" />
                </div>
                <q className="mt-1.5 block break-words text-[14px] leading-relaxed text-text-2">{ref.quote}</q>
              </div>
              <Link
                href={ref.href}
                className="inline-flex min-h-9 shrink-0 items-center rounded-full border border-line px-3 text-[13px] font-medium hover:border-line-strong"
              >
                Open {ref.label.toLowerCase()}
                <span className="sr-only"> for {ref.tag}, {ref.rule}</span>
              </Link>
            </li>
          ))}
        </ul>
      </details>
    </li>
  );
}
