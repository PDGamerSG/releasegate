"use client";

import Link from "next/link";
import { useRef } from "react";
import { gsap, useGSAP, prefersReducedMotion } from "@/components/motion/gsap";
import type { PackageView } from "@/lib/releasegate/view";
import { DECISION, ROLE_LABEL } from "@/lib/status";
import { cn, shortDate, slackLabel } from "@/lib/format";
import { blockerFor } from "@/lib/summary";
import { Stamp } from "@/components/ui/Stamp";

/** Each row gets a slightly different stamp angle, the way a reviewer's hand lands. */
const TILTS = [-4, -2, -5, -3, -1.5, -3.5];

/**
 * The landing release board as a reviewer's ledger: one hairline row per package, ranked,
 * with the decision stamped in its ink. Stamps press in once as the ledger scrolls into view;
 * without scripting or with reduced motion they are simply there.
 */
export function ReleaseLedger({ packages }: { packages: PackageView[] }) {
  const root = useRef<HTMLOListElement>(null);

  useGSAP(
    () => {
      if (prefersReducedMotion()) return;
      gsap.from("[data-stamp]", {
        scale: 1.6,
        autoAlpha: 0,
        duration: 0.32,
        ease: "power4.in",
        stagger: 0.14,
        scrollTrigger: { trigger: root.current, start: "top 70%", once: true },
      });
    },
    { scope: root },
  );

  return (
    <ol ref={root} className="border-t border-ink" aria-label="Packages ranked by release priority">
      {packages.map((p, i) => {
        const d = DECISION[p.readiness.status];
        const w = p.window.result;
        const slack = w.slack_days;
        const late = slack !== null && slack < 0;
        const due = p.readiness.handoff?.due_date ?? p.priority.due_date;
        return (
          <li key={p.tag} className="border-b border-ink/15">
            <Link
              href={`/packages/${p.tag.toLowerCase()}`}
              className="ledger-row grid grid-cols-[3.25rem_minmax(0,1fr)_auto] items-start gap-x-4 gap-y-4 px-1 py-7 md:grid-cols-[4.5rem_minmax(0,1.2fr)_11rem_9.5rem_minmax(0,1.4fr)_10rem_1.5rem] md:items-center md:gap-x-6"
            >
              <span className="type-figure text-[44px] text-ink/30 md:text-[64px]" aria-label={`Rank ${p.priority.rank}`}>
                {String(p.priority.rank).padStart(2, "0")}
              </span>

              <span className="min-w-0">
                <span className="block font-mono text-[15px] font-semibold tracking-[-0.01em] text-ink">{p.tag}</span>
                <span className="mt-1 block text-[15px] leading-snug text-ink/80">{p.description}</span>
                <span className="mt-1 block truncate text-[13px] text-ink/50">{p.supplier}</span>
              </span>

              <span className="justify-self-end md:justify-self-start">
                <Stamp decision={p.readiness.status} tilt={TILTS[i % TILTS.length]} className="text-[17px]" />
              </span>

              <span className="col-start-2 md:col-start-auto">
                <span className={cn("type-figure block text-[40px]", late ? "text-st-blocked" : slack === null ? "text-st-human" : "text-ink")}>
                  {slack === null ? "?" : Math.abs(slack)}
                </span>
                <span className="mt-1.5 block text-[13px] leading-tight text-ink/55">
                  {slack === null ? "Window unknown" : slackLabel(slack).replace(/^\d+\s/, "")}
                  {w.latest_release && <span className="block">Release by {shortDate(w.latest_release)}</span>}
                </span>
              </span>

              <span className="col-span-2 col-start-2 text-[15px] leading-snug text-ink/80 md:col-span-1 md:col-start-auto">{blockerFor(p)}</span>

              <span className="col-span-2 col-start-2 text-[14px] leading-tight md:col-span-1 md:col-start-auto">
                <span className="block font-medium text-ink">{ROLE_LABEL[p.priority.owner_role]}</span>
                <span className="text-ink/55">{due ? `By ${shortDate(due)}` : "No date"}</span>
                <span className="sr-only">Decision: {d.label}</span>
              </span>

              <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden className="ledger-arrow hidden text-ink md:block">
                <path d="M4 10h11m-4-4.5L15.5 10 11 14.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </Link>
          </li>
        );
      })}
    </ol>
  );
}
