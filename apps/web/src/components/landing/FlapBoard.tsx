"use client";

import Link from "next/link";
import { useRef } from "react";
import { gsap, ScrollTrigger, useGSAP, prefersReducedMotion } from "@/components/motion/gsap";
import type { PackageView } from "@/lib/releasegate/view";
import { DECISION, ROLE_LABEL } from "@/lib/status";
import { slackLabel } from "@/lib/format";

const CHARSET = "ABCDEFGHIJKLMNOPRSTUVWXYZ0123456789-";

/** One split-flap character. The final character is in the markup, so no-JS shows it. */
function FlapText({ text, className }: { text: string; className?: string }) {
  return (
    <span className={className} aria-label={text}>
      {Array.from(text).map((ch, i) => (
        <span key={i} data-flap={ch} aria-hidden className={ch === " " ? "flap-space" : "flap-cell"}>
          {ch === " " ? " " : ch}
        </span>
      ))}
    </span>
  );
}

function blockerFor(p: PackageView): string {
  const failing = p.readiness.findings?.find((f) => f.status === "fail") ?? p.readiness.findings?.find((f) => f.status === "unresolved");
  if (p.readiness.status === "ready_partial") return "Sections 3–5 wait for Rev B review";
  if (failing) return p.readiness.handoff?.reason ?? failing.detail;
  if ((p.window.result.slack_days ?? 0) < 0) return "Conservative window already closed";
  return "Nothing blocks release";
}

export function FlapBoard({ packages }: { packages: PackageView[] }) {
  const root = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      if (prefersReducedMotion()) return;
      const cells = gsap.utils.toArray<HTMLElement>("[data-flap]", root.current);
      cells.forEach((cell) => {
        cell.textContent = " ";
      });

      ScrollTrigger.create({
        trigger: root.current,
        start: "top 75%",
        once: true,
        onEnter: () => {
          cells.forEach((cell, i) => {
            const target = cell.dataset.flap ?? "";
            const row = Number(cell.closest("[data-row]")?.getAttribute("data-row") ?? 0);
            const flips = 6 + Math.floor(Math.random() * 8);
            const state = { n: 0 };
            gsap.to(state, {
              n: flips,
              duration: flips * 0.055,
              delay: row * 0.12 + (i % 12) * 0.018,
              ease: "none",
              onUpdate: () => {
                const k = Math.floor(state.n);
                if (Number(cell.dataset.k) === k) return;
                cell.dataset.k = String(k);
                cell.textContent = k >= flips ? target : CHARSET[Math.floor(Math.random() * CHARSET.length)];
                cell.classList.remove("is-flipping");
                void cell.offsetWidth;
                cell.classList.add("is-flipping");
              },
              onComplete: () => {
                cell.textContent = target;
              },
            });
          });
        },
      });
    },
    { scope: root },
  );

  return (
    <div ref={root} className="overflow-x-auto">
      <table className="w-full min-w-[920px] border-separate border-spacing-y-1.5 text-left">
        <caption className="sr-only">Release board for Project Alpha, ranked by priority</caption>
        <thead>
          <tr className="type-condensed text-[13px] text-ansi61">
            <th scope="col" className="px-3 pb-2 font-medium">Rank</th>
            <th scope="col" className="px-3 pb-2 font-medium">Package</th>
            <th scope="col" className="px-3 pb-2 font-medium">Decision</th>
            <th scope="col" className="px-3 pb-2 font-medium">Window</th>
            <th scope="col" className="px-3 pb-2 font-medium">What holds it</th>
            <th scope="col" className="px-3 pb-2 font-medium">Who acts</th>
          </tr>
        </thead>
        <tbody>
          {packages.map((p, idx) => {
            const d = DECISION[p.readiness.status];
            const slack = p.window.result.slack_days;
            return (
              <tr key={p.tag} data-row={idx} className="group">
                <td className="rounded-l-lg bg-[#22272b] px-3 py-3 align-middle">
                  <FlapText text={String(p.priority.rank).padStart(2, "0")} className="flap-row text-ansi61" />
                </td>
                <td className="bg-[#22272b] px-3 py-3 align-middle">
                  <Link href={`/packages/${p.tag.toLowerCase()}`} className="flex flex-col gap-1 outline-none">
                    <FlapText text={p.tag} className="flap-row text-paper" />
                    <span className="text-[13px] text-ansi61 group-hover:text-paper/80">{p.description}</span>
                  </Link>
                </td>
                <td className="bg-[#22272b] px-3 py-3 align-middle">
                  <span className="flex items-center gap-2.5">
                    <span className="lamp" style={{ "--lamp": d.lamp } as React.CSSProperties} aria-hidden />
                    <FlapText text={d.verb.toUpperCase()} className="flap-row" />
                  </span>
                  <span className="mt-1 block text-[13px]" style={{ color: d.lamp }}>{d.label}</span>
                </td>
                <td className="bg-[#22272b] px-3 py-3 align-middle">
                  <FlapText text={slack === null ? "??" : slack < 0 ? `-${String(-slack).padStart(2, "0")}` : String(slack).padStart(2, "0")} className="flap-row tabular" />
                  <span className={`mt-1 block text-[13px] ${slack !== null && slack < 0 ? "text-[#ff8a87]" : "text-ansi61"}`}>{slackLabel(slack)}</span>
                </td>
                <td className="max-w-[26ch] bg-[#22272b] px-3 py-3 align-middle text-[14px] leading-snug text-paper/85">{blockerFor(p)}</td>
                <td className="rounded-r-lg bg-[#22272b] px-3 py-3 align-middle text-[14px] text-paper/85">{ROLE_LABEL[p.priority.owner_role]}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
