"use client";

import Link from "next/link";
import { useState } from "react";
import type { Decision, PackageView } from "@/lib/releasegate/view";
import { DECISION, DECISION_ORDER, ROLE_LABEL } from "@/lib/status";
import { cn, shortDate, slackLabel } from "@/lib/format";
import { blockerFor } from "@/lib/summary";
import { boardCsv } from "@/lib/boardCsv";
import { DecisionBadge, Nameplate } from "@/components/app/Status";
import { AnnunciatorButton } from "@/components/ui/Annunciator";

type Filter = Decision | "all";

/** The release board: one row per package, ranked, with a decision filter. */
export function BoardView({ packages, projectId, asOf }: { packages: PackageView[]; projectId: string; asOf: string }) {
  const [filter, setFilter] = useState<Filter>("all");
  const shown = filter === "all" ? packages : packages.filter((p) => p.readiness.status === filter);
  const count = (d: Decision) => packages.filter((p) => p.readiness.status === d).length;

  function downloadCsv() {
    const file = new Blob(["\uFEFF", boardCsv(shown, projectId)], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = `releasegate-${projectId.toLowerCase()}-board-${asOf.slice(0, 10)}.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <div>
      <div role="group" aria-label="Filter by decision" className="mb-6 grid grid-cols-2 gap-2.5 sm:grid-cols-5">
        <AnnunciatorButton pressed={filter === "all"} onClick={() => setFilter("all")} label="All packages" count={packages.length} className="col-span-2 sm:col-span-1" />
        {DECISION_ORDER.map((d) => (
          <AnnunciatorButton key={d} pressed={filter === d} onClick={() => setFilter(d)} label={DECISION[d].label} count={count(d)} lamp={DECISION[d].lamp} />
        ))}
      </div>

      <div className="mb-4 flex justify-end">
        <button
          type="button"
          onClick={downloadCsv}
          disabled={shown.length === 0}
          className="inline-flex h-10 items-center gap-2 rounded-lg bg-text px-4 text-[14px] font-semibold text-bg hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden>
            <path d="M8 2v8m-3-3 3 3 3-3M2.5 11v2.5h11V11" />
          </svg>
          Download CSV
        </button>
      </div>

      <div className="hidden grid-cols-[3rem_minmax(0,1.5fr)_10rem_9rem_minmax(0,1.6fr)_11rem] gap-4 px-5 pb-2 text-[12px] font-medium text-text-3 xl:grid" aria-hidden>
        <span>Rank</span>
        <span>Package</span>
        <span>Decision</span>
        <span>Window</span>
        <span>What holds it</span>
        <span>Who acts</span>
      </div>

      <ol className="space-y-2" aria-label="Packages ranked by release priority">
        {shown.map((p) => (
          <BoardRow key={p.tag} pkg={p} />
        ))}
      </ol>
      {shown.length === 0 && (
        <p className="rounded-lg border border-dashed border-line-strong p-8 text-center text-text-2">
          No package has this decision today.{" "}
          <button type="button" className="font-medium text-accent-text underline" onClick={() => setFilter("all")}>
            Show all packages
          </button>
        </p>
      )}
    </div>
  );
}

function BoardRow({ pkg: p }: { pkg: PackageView }) {
  const w = p.window.result;
  const slack = w.slack_days;
  const late = slack !== null && slack < 0;
  const handoff = p.readiness.handoff;

  return (
    <li>
      <Link
        href={`/packages/${p.tag.toLowerCase()}`}
        className="group grid grid-cols-[2.5rem_1fr] gap-x-4 gap-y-3 rounded-xl border border-line bg-surface px-5 py-4 transition-[border-color,transform] duration-300 ease-gate hover:-translate-y-px hover:border-line-strong xl:grid-cols-[3rem_minmax(0,1.5fr)_10rem_9rem_minmax(0,1.6fr)_11rem] xl:items-center xl:gap-4"
      >
        <span className="type-index row-span-2 pt-1 text-[22px] font-semibold tabular text-text-3 xl:row-span-1 xl:pt-0">
          {String(p.priority.rank).padStart(2, "0")}
        </span>
        <span className="min-w-0">
          <span className="flex flex-wrap items-center gap-2.5">
            <Nameplate tag={p.tag} />
            <span className="text-[15px] font-medium">{p.description}</span>
          </span>
          <span className="mt-1.5 block truncate text-[13px] text-text-3">
            {p.supplier}, spec section {p.spec_section}
          </span>
        </span>

        <span className="col-start-2 flex flex-wrap items-center gap-x-6 gap-y-3 xl:contents">
          <span>
            <DecisionBadge decision={p.readiness.status} />
          </span>
          <span className="leading-tight">
            <span className={cn("block text-[15px] font-semibold tabular", late ? "text-st-blocked" : slack === null ? "text-st-human" : "text-text")}>{slackLabel(slack)}</span>
            <span className="text-[12px] text-text-3">{w.latest_release ? `Release by ${shortDate(w.latest_release)}` : "Lead-time basis unknown"}</span>
          </span>
        </span>

        <span className="col-start-2 text-[14px] leading-snug text-text-2 xl:col-start-auto">{blockerFor(p)}</span>
        <span className="col-start-2 flex items-center justify-between gap-3 text-[13px] leading-tight xl:col-start-auto">
          <span>
            <span className="block font-medium text-text">{ROLE_LABEL[p.priority.owner_role]}</span>
            <span className="text-text-3">{handoff?.due_date ? `By ${shortDate(handoff.due_date)}` : p.priority.due_date ? `By ${shortDate(p.priority.due_date)}` : "No date"}</span>
          </span>
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden className="shrink-0 text-text-3 transition-transform duration-300 ease-gate group-hover:translate-x-0.5 group-hover:text-text">
            <path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
      </Link>
    </li>
  );
}
