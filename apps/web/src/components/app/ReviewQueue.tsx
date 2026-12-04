"use client";

import Link from "next/link";
import { useState } from "react";
import type { PackageView, Role } from "@/lib/releasegate/view";
import { DecisionBadge, Nameplate } from "@/components/app/Status";
import { ROLE_LABEL } from "@/lib/status";
import { cn, daysBetween, shortDate } from "@/lib/format";

export interface QueueItem {
  pkg: PackageView;
  /** Link to the citation that raised the hand-off. */
  evidenceHref: string;
}

/** Every hand-off, soonest first, filterable by the role that must act. */
export function ReviewQueue({ items, asOf }: { items: QueueItem[]; asOf: string }) {
  const roles = [...new Set(items.map((i) => i.pkg.readiness.handoff!.role))];
  const [role, setRole] = useState<Role | "all">("all");
  const shown = role === "all" ? items : items.filter((i) => i.pkg.readiness.handoff!.role === role);

  return (
    <div>
      <div role="group" aria-label="Filter by role" className="mb-6 flex flex-wrap gap-2">
        <Chip active={role === "all"} onClick={() => setRole("all")}>
          Everyone <span className="tabular opacity-60">{items.length}</span>
        </Chip>
        {roles.map((r) => (
          <Chip key={r} active={role === r} onClick={() => setRole(r)}>
            {ROLE_LABEL[r]} <span className="tabular opacity-60">{items.filter((i) => i.pkg.readiness.handoff!.role === r).length}</span>
          </Chip>
        ))}
      </div>

      <ol className="space-y-3">
        {shown.map(({ pkg: p, evidenceHref }) => {
          const h = p.readiness.handoff!;
          const left = h.due_date ? daysBetween(asOf, h.due_date) : null;
          const urgent = left !== null && left <= 2;
          return (
            <li key={p.tag} className="grid overflow-hidden rounded-xl border border-line bg-surface md:grid-cols-[11rem_1fr]">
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
                  <Nameplate tag={p.tag} size="sm" />
                  <DecisionBadge decision={p.readiness.status} size="sm" />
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
                <div className="mt-4 flex flex-wrap gap-2">
                  <Link href={evidenceHref} className="inline-flex h-9 items-center rounded-full bg-text px-4 text-[13px] font-semibold text-bg transition-opacity hover:opacity-90">
                    Open the evidence
                  </Link>
                  <Link href={`/packages/${p.tag.toLowerCase()}`} className="inline-flex h-9 items-center rounded-full border border-line px-4 text-[13px] font-medium text-text-2 transition-colors hover:border-line-strong hover:text-text">
                    Full proof trace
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

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "inline-flex h-9 items-center gap-2 rounded-full border px-4 text-[14px] transition-colors",
        active ? "border-text bg-text text-bg" : "border-line text-text-2 hover:border-line-strong hover:text-text",
      )}
    >
      {children}
    </button>
  );
}
