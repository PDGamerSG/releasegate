"use client";

import Link from "next/link";
import { useState } from "react";
import type { Decision, PackageView } from "@/lib/releasegate/view";
import { DECISION, DECISION_ORDER, ROLE_LABEL, toneStyle } from "@/lib/status";
import { cn, shortDate, slackLabel } from "@/lib/format";
import { blockerFor } from "@/lib/summary";
import { boardCsv } from "@/lib/boardCsv";
import { DecisionBadge, Nameplate } from "@/components/app/Status";

type Filter = Decision | "all";

const COLUMNS = "xl:grid-cols-[2rem_minmax(0,1.75fr)_8.5rem_8.5rem_minmax(0,1.35fr)_11rem_1rem]";

/** Initials for a role, for the owner avatar: "Engineer of Record" gives "ER". */
function initials(label: string) {
  return label
    .split(/\s+/)
    .filter((w) => /^[A-Z]/.test(w))
    .map((w) => w[0])
    .join("")
    .slice(0, 2);
}

/** The release board: decision counts that double as filters, then one row per package, ranked. */
export function BoardView({ packages, projectId, asOf }: { packages: PackageView[]; projectId: string; asOf: string }) {
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const shown = packages
    .filter((p) => filter === "all" || p.readiness.status === filter)
    .filter((p) => !q || `${p.tag} ${p.description} ${p.supplier}`.toLowerCase().includes(q));
  const count = (d: Decision) => packages.filter((p) => p.readiness.status === d).length;

  function downloadCsv() {
    const file = new Blob(["﻿", boardCsv(shown, projectId)], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = `releasegate-${projectId.toLowerCase()}-board-${asOf.slice(0, 10)}.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <div className="space-y-6">
      <div role="group" aria-label="Filter by decision" className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <StatCard pressed={filter === "all"} onClick={() => setFilter("all")} label="All packages" count={packages.length} note="Ranked by priority" className="col-span-2 md:col-span-1" />
        {DECISION_ORDER.map((d) => (
          <StatCard
            key={d}
            pressed={filter === d}
            onClick={() => setFilter(filter === d ? "all" : d)}
            label={DECISION[d].label}
            count={count(d)}
            tone={DECISION[d].tone}
            note={NOTES[d]}
          />
        ))}
      </div>

      <section className="card overflow-hidden" aria-labelledby="packages-title">
        <div className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-4">
          <div className="mr-auto">
            <h2 id="packages-title" className="type-title text-[17px]">
              Packages
            </h2>
            <p className="text-[13px] text-text-3">
              {shown.length} of {packages.length} shown
              {filter !== "all" && <> with decision {DECISION[filter].label.toLowerCase()}</>}
            </p>
          </div>
          <label className="relative block w-full sm:w-64">
            <span className="sr-only">Filter packages</span>
            <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-text-3">
              <circle cx="7" cy="7" r="4.75" />
              <path d="m10.5 10.5 3.25 3.25" />
            </svg>
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Tag, equipment or supplier"
              className="h-9 w-full rounded-lg border border-line bg-surface pl-9 pr-3 text-[14px] text-text placeholder:text-text-3 focus:border-line-strong focus:outline-none focus-visible:outline-2 focus-visible:outline-accent"
            />
          </label>
          <button type="button" onClick={downloadCsv} disabled={shown.length === 0} className="btn btn-sm btn-outline h-9 text-text disabled:cursor-not-allowed disabled:opacity-40">
            <svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden>
              <path d="M8 2v8m-3-3 3 3 3-3M2.5 11v2.5h11V11" />
            </svg>
            Download CSV
          </button>
        </div>

        <div className={cn("hidden gap-5 border-b border-line bg-surface-2/50 px-5 py-2.5 text-[12.5px] font-medium text-text-3 xl:grid", COLUMNS)} aria-hidden>
          <span>Rank</span>
          <span>Package</span>
          <span>Decision</span>
          <span>Release window</span>
          <span>What holds it</span>
          <span>Who acts</span>
          <span />
        </div>

        <ol aria-label="Packages ranked by release priority" className="divide-y divide-line">
          {shown.map((p) => (
            <BoardRow key={p.tag} pkg={p} />
          ))}
        </ol>
        {shown.length === 0 && (
          <p className="px-5 py-12 text-center text-[14.5px] text-text-2">
            No package matches.{" "}
            <button
              type="button"
              className="font-medium text-accent-text underline underline-offset-2"
              onClick={() => {
                setFilter("all");
                setQuery("");
              }}
            >
              Show all packages
            </button>
          </p>
        )}
      </section>
    </div>
  );
}

const NOTES: Record<Decision, string> = {
  blocked: "A rule fails",
  needs_human: "Evidence missing or unclear",
  ready_partial: "Some sections can go",
  ready: "Every rule passes",
};

function StatCard({
  label,
  count,
  note,
  tone,
  pressed,
  onClick,
  className,
}: {
  label: string;
  count: number;
  note: string;
  tone?: (typeof DECISION)[Decision]["tone"];
  pressed: boolean;
  onClick: () => void;
  className?: string;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        "card flex flex-col items-start gap-4 p-4 text-left transition-[box-shadow,border-color] duration-150",
        pressed ? "border-text shadow-[0_0_0_1px_var(--text)]" : "hover:border-line-strong",
        className,
      )}
    >
      <span className="flex w-full items-center justify-between gap-2 text-[13.5px] font-medium text-text-2">
        {label}
        {tone && (
          <span className="pill-dot" style={toneStyle(tone)} aria-hidden />
        )}
      </span>
      <span>
        <span className="type-figure block text-[32px] tabular">{count}</span>
        <span className="mt-1.5 block text-[12.5px] text-text-3">{note}</span>
      </span>
    </button>
  );
}

function BoardRow({ pkg: p }: { pkg: PackageView }) {
  const w = p.window.result;
  const slack = w.slack_days;
  const late = slack !== null && slack < 0;
  const handoff = p.readiness.handoff;
  const role = ROLE_LABEL[p.priority.owner_role];
  const due = handoff?.due_date ?? p.priority.due_date;

  return (
    <li>
      <Link
        href={`/packages/${p.tag.toLowerCase()}`}
        className={cn(
          "group grid grid-cols-[2rem_1fr] gap-x-4 gap-y-3 px-5 py-4 transition-colors duration-150 hover:bg-surface-2/60 focus-visible:bg-surface-2/60 xl:items-center xl:gap-5",
          COLUMNS,
        )}
      >
        <span className="row-span-3 pt-0.5 text-[14px] font-medium tabular text-text-3 xl:row-span-1 xl:pt-0">{String(p.priority.rank).padStart(2, "0")}</span>

        <span className="min-w-0">
          <span className="block truncate text-[14.5px] font-medium text-text">{p.description}</span>
          <span className="mt-1.5 flex min-w-0 items-center gap-2">
            <Nameplate tag={p.tag} size="sm" />
            <span className="truncate text-[12.5px] text-text-3">{p.supplier}</span>
          </span>
        </span>

        <span className="col-start-2 flex flex-wrap items-center gap-x-6 gap-y-2 xl:contents">
          <span>
            <DecisionBadge decision={p.readiness.status} />
          </span>
          <span className="leading-tight">
            <span className={cn("block text-[14px] font-semibold tabular", late ? "text-st-blocked" : slack === null ? "text-st-human" : "text-text")}>{slackLabel(slack)}</span>
            <span className="text-[12.5px] text-text-3">{w.latest_release ? `Release by ${shortDate(w.latest_release)}` : "Lead-time basis unknown"}</span>
          </span>
        </span>

        <span className="col-start-2 text-[14px] leading-snug text-text-2 xl:col-start-auto">{blockerFor(p)}</span>

        <span className="col-start-2 flex items-center gap-2.5 xl:col-start-auto">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-line bg-surface-2 text-[11.5px] font-semibold text-text-2" aria-hidden>
            {initials(role)}
          </span>
          <span className="min-w-0 leading-tight">
            <span className="block truncate text-[13.5px] font-medium text-text">{role}</span>
            <span className="text-[12.5px] text-text-3">{due ? `By ${shortDate(due)}` : "No date"}</span>
          </span>
        </span>

        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden className="hidden text-text-3 transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-text xl:block">
          <path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </Link>
    </li>
  );
}
