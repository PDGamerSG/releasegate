"use client";

import Link from "next/link";
import { useState } from "react";
import type { Decision, PackageView } from "@/lib/releasegate/view";
import { DECISION, DECISION_ORDER, ROLE_LABEL } from "@/lib/status";
import { cn, shortDate, slackLabel } from "@/lib/format";
import { blockerFor } from "@/lib/summary";
import { boardCsv } from "@/lib/boardCsv";
import { Stamp } from "@/components/ui/Stamp";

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
      <div className="mb-8 flex flex-wrap items-end justify-between gap-4 border-b border-line">
        <div role="group" aria-label="Filter by decision" className="-mb-px flex flex-wrap">
          <FilterTab pressed={filter === "all"} onClick={() => setFilter("all")} label="All packages" count={packages.length} />
          {DECISION_ORDER.map((d) => (
            <FilterTab key={d} pressed={filter === d} onClick={() => setFilter(d)} label={DECISION[d].label} count={count(d)} color={DECISION[d].color} />
          ))}
        </div>
        <button
          type="button"
          onClick={downloadCsv}
          disabled={shown.length === 0}
          className="btn btn-sm btn-outline mb-3 text-text disabled:cursor-not-allowed disabled:opacity-40"
        >
          <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden>
            <path d="M8 2v8m-3-3 3 3 3-3M2.5 11v2.5h11V11" />
          </svg>
          Download CSV
        </button>
      </div>

      <div className="hidden grid-cols-[3.5rem_minmax(0,1.4fr)_10rem_8rem_minmax(0,1.6fr)_11rem] gap-5 px-2 pb-3 text-[12.5px] text-text-3 xl:grid" aria-hidden>
        <span>Rank</span>
        <span>Package</span>
        <span>Decision</span>
        <span>Window</span>
        <span>What holds it</span>
        <span>Who acts</span>
      </div>

      <ol className="border-t border-text" aria-label="Packages ranked by release priority">
        {shown.map((p, i) => (
          <BoardRow key={p.tag} pkg={p} tilt={TILTS[i % TILTS.length]} />
        ))}
      </ol>
      {shown.length === 0 && (
        <p className="border-b border-line p-10 text-center text-text-2">
          No package has this decision today.{" "}
          <button type="button" className="font-medium text-accent-text underline" onClick={() => setFilter("all")}>
            Show all packages
          </button>
        </p>
      )}
    </div>
  );
}

const TILTS = [-4, -2, -5, -3, -1.5, -3.5];

function FilterTab({ label, count, color, pressed, onClick }: { label: string; count: number; color?: string; pressed: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        "group flex min-w-[7.5rem] flex-col items-start gap-2 border-b-2 px-4 pb-3 pt-1 text-left transition-colors duration-150",
        pressed ? "border-text text-text" : "border-transparent text-text-3 hover:text-text-2",
      )}
    >
      <span className="text-[13px] font-medium leading-tight">{label}</span>
      <span className="type-figure text-[40px]" style={{ color: count > 0 && color ? color : undefined }}>
        {count}
      </span>
    </button>
  );
}

function BoardRow({ pkg: p, tilt }: { pkg: PackageView; tilt: number }) {
  const w = p.window.result;
  const slack = w.slack_days;
  const late = slack !== null && slack < 0;
  const handoff = p.readiness.handoff;

  return (
    <li className="border-b border-line">
      <Link
        href={`/packages/${p.tag.toLowerCase()}`}
        className="ledger-row group grid grid-cols-[3rem_1fr] gap-x-4 gap-y-3 px-2 py-6 xl:grid-cols-[3.5rem_minmax(0,1.4fr)_10rem_8rem_minmax(0,1.6fr)_11rem] xl:items-center xl:gap-5"
      >
        <span className="type-figure row-span-2 text-[40px] text-text-3/60 xl:row-span-1 xl:text-[52px]">
          {String(p.priority.rank).padStart(2, "0")}
        </span>
        <span className="min-w-0">
          <span className="block font-mono text-[14.5px] font-semibold tracking-[-0.01em]">{p.tag}</span>
          <span className="mt-1 block text-[15px] leading-snug">{p.description}</span>
          <span className="mt-1 block truncate text-[13px] text-text-3">
            {p.supplier}, spec section {p.spec_section}
          </span>
        </span>

        <span className="col-start-2 flex flex-wrap items-center gap-x-8 gap-y-3 xl:contents">
          <span>
            <Stamp decision={p.readiness.status} tilt={tilt} className="text-[15px]" />
          </span>
          <span className="leading-tight">
            <span className={cn("type-figure block text-[34px]", late ? "text-st-blocked" : slack === null ? "text-st-human" : "text-text")}>
              {slack === null ? "?" : Math.abs(slack)}
            </span>
            <span className="mt-1 block text-[12.5px] text-text-3">
              {slack === null ? "Window unknown" : slackLabel(slack).replace(/^\d+\s/, "")}
              <span className="block">{w.latest_release ? `Release by ${shortDate(w.latest_release)}` : "Lead-time basis unknown"}</span>
            </span>
          </span>
        </span>

        <span className="col-start-2 text-[14.5px] leading-snug text-text-2 xl:col-start-auto">{blockerFor(p)}</span>
        <span className="col-start-2 flex items-center justify-between gap-3 text-[13.5px] leading-tight xl:col-start-auto">
          <span>
            <span className="block font-medium text-text">{ROLE_LABEL[p.priority.owner_role]}</span>
            <span className="text-text-3">{handoff?.due_date ? `By ${shortDate(handoff.due_date)}` : p.priority.due_date ? `By ${shortDate(p.priority.due_date)}` : "No date"}</span>
          </span>
          <svg width="18" height="18" viewBox="0 0 20 20" aria-hidden className="ledger-arrow shrink-0 text-text">
            <path d="M4 10h11m-4-4.5L15.5 10 11 14.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
      </Link>
    </li>
  );
}
