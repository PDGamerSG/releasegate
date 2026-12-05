"use client";

import Link from "next/link";
import { useState } from "react";
import type { Role } from "@/lib/releasegate/view";
import { DecisionBadge, Nameplate } from "@/components/app/Status";
import { HandoffTranslation } from "@/components/translate/HandoffTranslation";
import { ROLE_LABEL } from "@/lib/status";
import { cn, daysBetween, shortDate } from "@/lib/format";
import { DEADLINE_FILTERS, matchesDeadline, reviewCsv, type DeadlineFilter, type QueueItem } from "@/lib/review";

/** Hand-offs sorted by their due date and filterable by role and deadline. */
export function ReviewQueue({ items, asOf }: { items: QueueItem[]; asOf: string }) {
  const roles = [...new Set(items.map(({ handoff }) => handoff.role))];
  const [role, setRole] = useState<Role | "all">("all");
  const [deadline, setDeadline] = useState<DeadlineFilter>("all");
  const shown = items.filter(({ handoff }) =>
    (role === "all" || handoff.role === role) && matchesDeadline(handoff.due_date, asOf, deadline),
  );

  function clearFilters() {
    setRole("all");
    setDeadline("all");
  }

  function download() {
    const file = new Blob(["\uFEFF", reviewCsv(shown, asOf, window.location.origin)], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = `releasegate-alpha-review-${asOf.slice(0, 10)}.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <div>
      <div className="mb-6 rounded-xl border border-line bg-surface p-4 md:p-5">
        <div className="flex flex-wrap items-end gap-4">
          <label className="min-w-0 flex-1 text-[13px] font-medium text-text-2 sm:flex-none">
            Owner role
            <select
              value={role}
              onChange={(event) => setRole(event.target.value as Role | "all")}
              className={filterControl}
            >
              <option value="all">Everyone</option>
              {roles.map((id) => <option key={id} value={id}>{ROLE_LABEL[id]}</option>)}
            </select>
          </label>
          <label className="min-w-0 flex-1 text-[13px] font-medium text-text-2 sm:flex-none">
            Deadline
            <select
              value={deadline}
              onChange={(event) => setDeadline(event.target.value as DeadlineFilter)}
              className={filterControl}
            >
              {DEADLINE_FILTERS.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          <button
            type="button"
            onClick={download}
            disabled={shown.length === 0}
            className="inline-flex h-11 items-center gap-2 rounded-lg bg-text px-4 text-[14px] font-semibold text-bg hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40 sm:ml-auto"
          >
            <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden>
              <path d="M8 2v8m-3-3 3 3 3-3M2.5 11v2.5h11V11" />
            </svg>
            Download CSV
          </button>
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3 text-[13px]">
          <p role="status" className="text-text-3">
            {shown.length} of {items.length} follow-ups · Deadlines as of {shortDate(asOf)}
          </p>
          {(role !== "all" || deadline !== "all") && (
            <button type="button" onClick={clearFilters} className="font-medium text-text-2 underline underline-offset-4 hover:text-text">
              Clear filters
            </button>
          )}
        </div>
      </div>

      {shown.length === 0 && (
        <p className="rounded-xl border border-dashed border-line-strong p-10 text-center text-[15px] text-text-2">
          No follow-ups match these filters.
        </p>
      )}
      <ol className="space-y-3">
        {shown.map(({ tag, decision, handoff: h, evidenceHref }) => {
          const left = h.due_date ? daysBetween(asOf, h.due_date) : null;
          const urgent = left !== null && left <= 2;
          return (
            <li key={tag} className="grid overflow-hidden rounded-xl border border-line bg-surface md:grid-cols-[11rem_1fr]">
              <div className={cn("flex flex-row items-baseline justify-between gap-3 border-b border-line p-5 md:flex-col md:justify-start md:border-b-0 md:border-r", urgent && "bg-[var(--st-blocked-bg)]")}>
                <div>
                  <p className="text-[12px] text-text-3">Due</p>
                  <p className="type-title mt-0.5 text-[20px] font-semibold tabular">{h.due_date ? shortDate(h.due_date) : "No date"}</p>
                </div>
                <p className={cn("text-[13px] font-medium", urgent ? "text-st-blocked" : "text-text-2")}>
                  {left === null ? "" : left < 0 ? `${-left} days overdue` : left === 0 ? "Due today" : left === 1 ? "Tomorrow" : `In ${left} days`}
                </p>
              </div>
              <div className="p-5">
                <div className="flex flex-wrap items-center gap-2.5">
                  <Nameplate tag={tag} size="sm" />
                  <DecisionBadge decision={decision} size="sm" />
                  <span className="text-[13px] text-text-3">
                    For the {ROLE_LABEL[h.role]}
                    {h.rule ? `, rule ${h.rule}` : ""}
                  </span>
                </div>
                <p className="mt-3 text-[16px] font-medium leading-snug">{h.reason}</p>
                <dl className="mt-3 grid gap-3 text-[14px] lg:grid-cols-2">
                  <div>
                    <dt className="text-[12px] text-text-3">Evidence that would settle it</dt>
                    <dd className="mt-0.5 leading-relaxed text-text-2">{h.evidence_needed}</dd>
                  </div>
                  {h.question && (
                    <div>
                      <dt className="text-[12px] text-text-3">Draft question, not sent</dt>
                      <dd className="mt-0.5 border-l-2 border-line-strong pl-3 leading-relaxed text-text-2">{h.question}</dd>
                    </div>
                  )}
                </dl>
                <HandoffTranslation handoff={h} className="mt-4" />
                <div className="mt-4 flex flex-wrap gap-2">
                  <Link href={evidenceHref} className="inline-flex h-9 items-center rounded-full bg-text px-4 text-[13px] font-semibold text-bg transition-opacity hover:opacity-90">
                    Open the evidence
                  </Link>
                  <Link href={`/packages/${tag.toLowerCase()}`} className="inline-flex h-9 items-center rounded-full border border-line px-4 text-[13px] font-medium text-text-2 transition-colors hover:border-line-strong hover:text-text">
                    Full proof trace
                  </Link>
                  <Link href={`/drafts?package=${tag.toLowerCase()}`} className="inline-flex h-9 items-center rounded-full border border-line px-4 text-[13px] font-medium text-text-2 transition-colors hover:border-line-strong hover:text-text">
                    Drafts for this package
                  </Link>
                </div>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

const filterControl = "mt-1.5 block h-11 w-full rounded-lg border border-line bg-bg px-2.5 text-[14px] text-text sm:min-w-40";
