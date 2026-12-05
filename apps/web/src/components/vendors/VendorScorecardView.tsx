"use client";

import { useEffect, useMemo, useState } from "react";
import { graphHref, loadScorecard, type CitedDocument, type GraphSource, type SignalKey, type VendorScorecard } from "@/lib/graph";
import { cn } from "@/lib/format";

/*
  The vendor scorecard: for each vendor, how many documents on file show each
  delivery-risk signal, and which documents they are. `releasegate_graph` counts them
  from the evidence graph. Nothing here is weighted, combined or predicted.
*/

interface SignalInfo {
  key: SignalKey;
  label: string;
  column: string;
  meaning: string;
  /** What the cited quote is, for the signals that keep one. */
  quote?: string;
}

export const SIGNALS: SignalInfo[] = [
  { key: "po_reissue", label: "PO revisions reissued", column: "Reissues", meaning: "Purchase order revisions on file after each order's first revision on file. Copies of one revision count once.", quote: "Revision as printed" },
  { key: "po_hold", label: "PO revisions on hold", column: "On hold", meaning: "Purchase order revisions that print the status on hold.", quote: "Status as printed" },
  { key: "po_cancelled", label: "PO revisions cancelled", column: "Cancelled", meaning: "Purchase order revisions that print the status cancelled.", quote: "Status as printed" },
  { key: "po_unsigned", label: "PO revisions not executed", column: "Unsigned", meaning: "Purchase order revisions whose signature block was read as not executed.", quote: "Signature block as printed" },
  { key: "review_comments", label: "Review comment documents", column: "Comments", meaning: "Review comments filed under packages that only this vendor supplies." },
  { key: "submittal", label: "Submittal documents", column: "Submittals", meaning: "Submittals filed under packages that only this vendor supplies." },
];

type SortKey = "name" | "orders" | "projects" | SignalKey;

function countOf(card: VendorScorecard, key: SignalKey): number {
  return card.signals.find((s) => s.key === key)?.count ?? 0;
}

function sortValue(card: VendorScorecard, key: SortKey): number | string {
  if (key === "name") return card.name;
  if (key === "orders") return card.orders;
  if (key === "projects") return card.projects.length;
  return countOf(card, key);
}

const title = (p: string) => p.charAt(0) + p.slice(1).toLowerCase();

function Header({ label, sortKey, sort, onSort, align = "right", hint }: { label: string; sortKey: SortKey; sort: { key: SortKey; desc: boolean }; onSort: (k: SortKey) => void; align?: "left" | "right"; hint?: string }) {
  const active = sort.key === sortKey;
  return (
    <th scope="col" aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"} className={cn("px-2 py-2 font-medium first:pl-0", align === "right" ? "text-right" : "text-left")}>
      <button type="button" onClick={() => onSort(sortKey)} aria-label={`${label}, sort`} title={hint} className={cn("inline-flex items-center gap-1 rounded hover:text-text", active ? "text-text" : "text-text-3")}>
        {label}
        <span aria-hidden className={cn("text-[10px]", active ? "opacity-100" : "opacity-0")}>
          {sort.desc ? "▼" : "▲"}
        </span>
      </button>
    </th>
  );
}

function Totals({ cards }: { cards: VendorScorecard[] }) {
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
      {SIGNALS.map((s) => {
        const total = cards.reduce((n, c) => n + countOf(c, s.key), 0);
        const vendors = cards.filter((c) => countOf(c, s.key) > 0).length;
        return (
          <div key={s.key} className="rounded-xl border border-line bg-surface px-4 py-3">
            <dt className="text-[12.5px] text-text-2">{s.label}</dt>
            <dd className="mt-1 flex items-baseline gap-2">
              <span className={cn("type-title text-[26px] font-semibold tabular", total === 0 && "text-text-3")}>{total}</span>
              <span className="text-[12px] text-text-3">{total === 0 ? "none on file" : `${vendors} ${vendors === 1 ? "vendor" : "vendors"}`}</span>
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

function DocumentRow({ doc, quoteLabel }: { doc: CitedDocument; quoteLabel?: string }) {
  const where = [doc.project && title(doc.project), doc.package].filter(Boolean).join(" · ");
  const order = [doc.po_number, doc.revision !== null && doc.po_number ? `rev ${doc.revision}` : null, doc.revision_date].filter(Boolean).join(" · ");
  return (
    <li className="grid gap-1 py-2.5 sm:grid-cols-[minmax(0,1fr)_auto] sm:gap-4">
      <div className="min-w-0">
        <p className="truncate font-mono text-[12.5px] text-text" title={doc.file}>
          {doc.file}
        </p>
        <p className="mt-0.5 text-[12px] text-text-3">
          {where}
          {order && <span className="tabular"> · {order}</span>}
        </p>
        {doc.quote !== null && quoteLabel && (
          <p className="mt-1 text-[12.5px] text-text-2">
            {quoteLabel}: <q className="font-mono font-medium text-text">{doc.quote}</q>
          </p>
        )}
      </div>
      <div className="flex items-center gap-3 sm:flex-col sm:items-end sm:gap-1">
        {doc.sha256 && (
          <span className="font-mono text-[11px] text-text-3" title={`sha256 ${doc.sha256}`}>
            sha256 {doc.sha256.slice(0, 12)}
          </span>
        )}
        {doc.project && (
          <a href={graphHref(doc.project, doc.doc_id)} className="text-[12.5px] font-medium text-accent hover:underline">
            Open in graph
          </a>
        )}
      </div>
    </li>
  );
}

function VendorDetail({ card }: { card: VendorScorecard }) {
  return (
    <section id="vendor-detail" aria-labelledby="vendor-detail-title" className="scroll-mt-6 rounded-xl border border-line bg-surface p-5">
      <h2 id="vendor-detail-title" className="type-title text-[20px] font-semibold">
        {card.name}
      </h2>
      <p className="mt-1 text-[13.5px] text-text-2">
        {card.orders} {card.orders === 1 ? "order" : "orders"} in {card.projects.map(title).join(", ")}. Packages: {card.packages.join(", ")}.
      </p>
      {card.shared_packages.length > 0 && (
        <p className="mt-2 text-[13px] text-text-2">
          Shared with another supplier, so their review comments and submittals are not counted here: {card.shared_packages.join(", ")}.
        </p>
      )}
      <div className="mt-4 divide-y divide-line border-t border-line">
        {SIGNALS.map((s) => {
          const signal = card.signals.find((x) => x.key === s.key);
          const docs = signal?.documents ?? [];
          return (
            <section key={s.key} aria-labelledby={`signal-${s.key}`} className="py-3.5">
              <h3 id={`signal-${s.key}`} className="flex items-baseline gap-2 text-[14.5px] font-semibold">
                <span className={cn("tabular", docs.length === 0 && "text-text-3")}>{docs.length}</span>
                {s.label}
              </h3>
              <p className="mt-0.5 text-[12.5px] text-text-3">{s.meaning}</p>
              {docs.length === 0 ? (
                <p className="mt-1.5 text-[13px] text-text-2">None on file.</p>
              ) : (
                <ul className="mt-1 divide-y divide-line">
                  {docs.map((d) => (
                    <DocumentRow key={`${s.key}-${d.doc_id}`} doc={d} quoteLabel={s.quote} />
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>
    </section>
  );
}

export function VendorScorecardView() {
  const [data, setData] = useState<{ source: GraphSource; cards: VendorScorecard[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "orders", desc: true });
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    loadScorecard()
      .then((found) => {
        const wanted = new URLSearchParams(window.location.search).get("vendor");
        setSelected(found.cards.find((c) => c.vendor_id === wanted)?.vendor_id ?? found.cards[0]?.vendor_id ?? null);
        setData(found);
      })
      .catch(() => setError("The vendor scorecard could not be loaded."));
  }, []);

  const cards = useMemo(() => {
    if (!data) return [];
    const sign = sort.desc ? -1 : 1;
    return [...data.cards].sort((a, b) => {
      const x = sortValue(a, sort.key);
      const y = sortValue(b, sort.key);
      const byKey = typeof x === "string" || typeof y === "string" ? String(x).localeCompare(String(y)) : x - y;
      return byKey * sign || a.name.localeCompare(b.name);
    });
  }, [data, sort]);

  const onSort = (key: SortKey) => setSort((s) => (s.key === key ? { key, desc: !s.desc } : { key, desc: key !== "name" }));

  const pick = (id: string) => {
    setSelected(id);
    requestAnimationFrame(() => {
      const el = document.getElementById("vendor-detail");
      if (el && el.getBoundingClientRect().top > window.innerHeight * 0.6) el.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  };

  if (error) return <p className="rounded-xl border border-line bg-surface p-5 text-[14px] text-text-2">{error}</p>;
  if (!data) return <p className="text-[14px] text-text-3">Loading the vendor scorecard…</p>;

  const card = data.cards.find((c) => c.vendor_id === selected) ?? null;

  return (
    <div className="space-y-6">
      <Totals cards={data.cards} />

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 2xl:grid-cols-[minmax(0,1fr)_30rem]">
        <section aria-labelledby="scorecard-title" className="rounded-xl border border-line bg-surface p-5">
          <h2 id="scorecard-title" className="type-title text-[17px] font-semibold">
            Signals by vendor
          </h2>
          <p className="mt-1 text-[13.5px] leading-relaxed text-text-2">Each number is a count of documents. Select a vendor to see them. Sort by any column; no column is a score.</p>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[46rem] text-[13px]">
              <caption className="sr-only">Delivery-risk signals by vendor, counted from documents on file</caption>
              <thead>
                <tr className="border-b border-line text-[12.5px]">
                  <Header label="Vendor" sortKey="name" sort={sort} onSort={onSort} align="left" />
                  <Header label="Orders" sortKey="orders" sort={sort} onSort={onSort} />
                  <Header label="Projects" sortKey="projects" sort={sort} onSort={onSort} />
                  {SIGNALS.map((s) => (
                    <Header key={s.key} label={s.column} sortKey={s.key} sort={sort} onSort={onSort} hint={s.meaning} />
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {cards.map((c) => {
                  const on = c.vendor_id === selected;
                  return (
                    <tr key={c.vendor_id} className={cn(on && "bg-surface-2")}>
                      <th scope="row" className="py-2 pr-2 text-left font-normal">
                        <button type="button" aria-pressed={on} onClick={() => pick(c.vendor_id)} className={cn("block max-w-[16rem] truncate text-left hover:underline", on ? "font-semibold text-text" : "text-text")}>
                          {c.name}
                        </button>
                      </th>
                      <td className="px-2 py-2 text-right tabular text-text-2">{c.orders}</td>
                      <td className="px-2 py-2 text-right tabular text-text-2" title={c.projects.map(title).join(", ")}>
                        {c.projects.length}
                      </td>
                      {SIGNALS.map((s) => {
                        const n = countOf(c, s.key);
                        return (
                          <td key={s.key} className={cn("px-2 py-2 text-right tabular", n === 0 ? "text-text-3" : "font-semibold text-text")}>
                            {n}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-4 border-t border-line pt-3 text-[12px] text-text-3">
            {data.source === "neo4j" ? "Counted in the live graph in Neo4j." : "Counted from the graph snapshot by the same function the API runs against Neo4j."} A zero means no such document is on file, not that the vendor is safe.
          </p>
        </section>

        {card && <VendorDetail card={card} />}
      </div>
    </div>
  );
}
