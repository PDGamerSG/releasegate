"use client";

import Link from "next/link";
import type { EmailDocument, PdfDocument, SheetDocument, SourceDocument } from "@/lib/releasegate/view";
import { DocumentPage, type Mark } from "@/components/ui/DocumentPage";
import { RulePill } from "@/components/app/Status";
import { boxOf, sameLocation, type Box, type Cited, type Location } from "@/lib/evidence";
import { cn, shortHash } from "@/lib/format";

const METHOD: Record<string, string> = {
  native_text: "Read from the PDF text layer",
  ocr: "Read by OCR",
  vision: "Read by a vision model",
  model_extracted: "Located by the extraction model and verified against the page text",
  spreadsheet: "Read from the spreadsheet",
  email: "Read from the email body",
};

/** Pads a cited box so the framed view keeps some context around it. */
function around(b: Box, doc: PdfDocument): Box {
  const padX = Math.max(60, (b[2] - b[0]) * 0.35);
  const padY = Math.max(50, (b[3] - b[1]) * 2.5);
  return [Math.max(0, b[0] - padX), Math.max(0, b[1] - padY), Math.min(doc.width, b[2] + padX), Math.min(doc.height, b[3] + padY)];
}

interface Props {
  tag: string;
  doc: SourceDocument;
  location: Location;
  box: Box | null;
  /** Every citation of this package; the viewer marks the ones at this location. */
  cited: Cited[];
}

/** Opens one cited document at the cited page, row or message, with the quoted regions marked. */
export function EvidenceViewer({ tag, doc, location, box, cited }: Props) {
  const here = cited.filter((c) => c.evidence.doc_id === doc.doc_id && (doc.kind !== "pdf" || c.evidence.page === location.page));
  // One mark per distinct box; a failing citation wins over a passing one on the same box.
  const unique = new Map<string, Cited>();
  for (const c of here) {
    const k = boxOf(c.evidence)?.join(",") ?? `${c.evidence.row ?? ""}${c.evidence.quote}`;
    const prev = unique.get(k);
    if (!prev || (prev.status === "pass" && c.status !== "pass")) unique.set(k, c);
  }
  const quotes = [...unique.values()];
  const method = here[0]?.evidence.method ?? (doc.kind === "pdf" ? "native_text" : doc.kind === "email" ? "email" : "spreadsheet");
  const base = `/packages/${tag.toLowerCase()}`;

  return (
    <div className="overflow-hidden card">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <p className="truncate text-[15px] font-semibold">{doc.title}</p>
          <p className="mt-0.5 flex flex-wrap gap-x-3 text-[12px] text-text-3">
            <span className="font-mono">{doc.file}</span>
            <span title={doc.sha256} className="font-mono">
              sha256 {shortHash(doc.sha256)}
            </span>
            <span>{METHOD[method ?? ""] ?? method}</span>
          </p>
        </div>
        {doc.kind === "pdf" && <PageSwitcher doc={doc} page={location.page ?? 1} base={base} />}
      </div>

      <div className="p-3 md:p-4">
        {doc.kind === "pdf" && <PdfView doc={doc} page={location.page ?? 1} box={box} quotes={quotes} base={base} />}
        {doc.kind === "email" && <EmailView doc={doc} quotes={quotes} />}
        {doc.kind === "sheet" && <SheetView doc={doc} location={location} quotes={quotes} />}
      </div>

      {quotes.length > 0 && (
        <ul className="divide-y divide-line border-t border-line" aria-label="Citations at this location">
          {quotes.map((c, i) => {
            const b = boxOf(c.evidence);
            const isActive = !!box && !!b && b.join() === box.join();
            return (
              <li key={i} className={cn("flex items-start gap-3 px-4 py-2.5 text-[13px]", isActive && "bg-accent/[0.07]")}>
                <span className="type-index w-14 shrink-0 pt-0.5 font-semibold tabular text-text-3">{c.rule.startsWith("R") ? c.rule : "Window"}</span>
                <span className="min-w-0 flex-1">
                  <span className="evidence-mark rounded-[2px] px-0.5 font-mono text-[12.5px] text-text">{c.evidence.quote}</span>
                  {b && (
                    <span className="ml-2 whitespace-nowrap font-mono text-[11px] text-text-3" title={`Box on the page (x0, y0, x1, y1): ${b.join(", ")}`}>
                      box {b.map((n) => Math.round(n)).join(", ")}
                    </span>
                  )}
                </span>
                <RulePill status={c.status} className="min-w-0 shrink-0" />
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function PageSwitcher({ doc, page, base }: { doc: PdfDocument; page: number; base: string }) {
  const pages = Array.from({ length: doc.page_count }, (_, i) => i + 1);
  return (
    <nav aria-label="Pages" className="flex items-center gap-1">
      {pages.map((n) => (
        <Link
          key={n}
          href={`${base}?evidence=${doc.doc_id}:${n}`}
          scroll={false}
          replace
          aria-current={n === page ? "page" : undefined}
          className={cn(
            "grid h-7 min-w-7 place-items-center rounded-md px-1.5 text-[12px] tabular transition-colors",
            n === page ? "bg-text font-semibold text-bg" : "text-text-2 hover:bg-surface-2",
          )}
        >
          {n}
        </Link>
      ))}
    </nav>
  );
}

function PdfView({ doc, page, box, quotes, base }: { doc: PdfDocument; page: number; box: Box | null; quotes: Cited[]; base: string }) {
  const marks: Mark[] = quotes.flatMap((c) => {
    const b = boxOf(c.evidence);
    if (!b) return [];
    const active = !!box && b.join() === box.join();
    return [{ bbox: b, tone: c.status === "fail" ? "fail" : c.status === "unresolved" ? "warn" : "cite", label: active ? (c.rule.startsWith("R") ? c.rule : undefined) : undefined }];
  });
  const framed = box ? around(box, doc) : undefined;

  return (
    <div>
      <DocumentPage
        doc={doc}
        page={page}
        marks={marks}
        frame={framed}
        fill={0.94}
        maxZoom={2.4}
        aspect={box ? 0.62 : doc.height / doc.width}
        className="ring-1 ring-line"
      />
      <div className="mt-2 flex items-center justify-between text-[12px] text-text-3">
        <span>
          Page {page} of {doc.page_count}
          {!doc.images[page] && ", not rendered in this preview"}
        </span>
        {box && (
          <Link href={`${base}?evidence=${doc.doc_id}:${page}`} scroll={false} replace className="font-medium text-accent-text hover:underline">
            Show the whole page
          </Link>
        )}
      </div>
    </div>
  );
}

function Highlighted({ text, quotes }: { text: string; quotes: string[] }) {
  const q = quotes.find((s) => s && text.includes(s));
  if (!q) return <>{text}</>;
  const i = text.indexOf(q);
  return (
    <>
      {text.slice(0, i)}
      <mark className="evidence-mark rounded-[2px] px-0.5 text-inherit">{q}</mark>
      {text.slice(i + q.length)}
    </>
  );
}

function EmailView({ doc, quotes }: { doc: EmailDocument; quotes: Cited[] }) {
  const qs = quotes.map((c) => c.evidence.quote);
  return (
    <article className="rounded-lg bg-[#f8f9f8] p-5 text-[#15191c] ring-1 ring-line">
      <dl className="grid grid-cols-[4.5rem_1fr] gap-y-1 border-b border-[#cdd2d0] pb-3 text-[13px]">
        <dt className="text-[#6d757a]">From</dt>
        <dd className="font-medium">{doc.from}</dd>
        <dt className="text-[#6d757a]">To</dt>
        <dd>{doc.to}</dd>
        {doc.cc && (
          <>
            <dt className="text-[#6d757a]">Cc</dt>
            <dd>{doc.cc}</dd>
          </>
        )}
        <dt className="text-[#6d757a]">Date</dt>
        <dd className="tabular">{doc.date}</dd>
        <dt className="text-[#6d757a]">Subject</dt>
        <dd className="font-medium">{doc.subject}</dd>
      </dl>
      <div className="mt-4 space-y-3 text-[15px] leading-relaxed">
        {doc.body.map((p, i) => (
          <p key={i}>
            <Highlighted text={p} quotes={qs} />
          </p>
        ))}
      </div>
      {doc.quoted.length > 0 && (
        <blockquote className="mt-4 space-y-2 border-l-2 border-[#cdd2d0] pl-4 text-[14px] leading-relaxed text-[#4a5257]">
          {doc.quoted.map((p, i) => (
            <p key={i}>{p}</p>
          ))}
        </blockquote>
      )}
    </article>
  );
}

function SheetView({ doc, location, quotes }: { doc: SheetDocument; location: Location; quotes: Cited[] }) {
  const citedRows = new Set(quotes.map((c) => c.evidence.row));
  const citedCol = new Map(quotes.map((c) => [c.evidence.row, c.evidence.column]));
  return (
    <div className="overflow-x-auto rounded-lg ring-1 ring-line">
      <table className="w-full min-w-[720px] border-collapse bg-[#f8f9f8] text-left text-[12.5px] text-[#15191c]">
        <caption className="bg-[#e3e6e4] px-3 py-1.5 text-left text-[12px] font-medium text-[#4a5257]">Sheet: {doc.sheet}</caption>
        <thead>
          <tr className="bg-[#eef0ee]">
            <th scope="col" className="w-10 border border-[#cdd2d0] px-2 py-1.5 text-center font-medium text-[#6d757a]">
              #
            </th>
            {doc.header.map((h) => (
              <th key={h} scope="col" className="border border-[#cdd2d0] px-2 py-1.5 font-semibold">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {doc.rows.map((r) => {
            const on = citedRows.has(r.row) || sameLocation(location, { doc_id: doc.doc_id, row: r.row });
            return (
              <tr key={r.row} className={on ? "bg-[rgb(255_214_64/0.28)]" : undefined}>
                <th scope="row" className="border border-[#cdd2d0] px-2 py-1.5 text-center font-normal tabular text-[#6d757a]">
                  {r.row}
                </th>
                {r.cells.map((cell, i) => (
                  <td
                    key={i}
                    className={cn("border border-[#cdd2d0] px-2 py-1.5", on && citedCol.get(r.row) === doc.header[i] && "font-semibold shadow-[inset_0_-2px_0_#d39b00]")}
                  >
                    {cell}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
