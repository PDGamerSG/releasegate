"use client";

import Link from "next/link";
import { useState } from "react";
import { DecisionBadge, Nameplate } from "@/components/app/Status";
import { EvidenceChip } from "@/components/app/EvidenceChip";
import { packetFor, packetHref, type BriefPackage, type BriefSnapshot, type PacketEntry } from "@/lib/brief";
import { cn, longDate, shortHash, slackLabel } from "@/lib/format";
import { DECISION_ORDER, ROLE_LABEL } from "@/lib/status";

/*
  The weekly brief: each package's latest verdict, who must act and by when, and its
  latest safe release date, as `releasegate_actions.executive_brief` assembled them. The
  email-ready text is the same brief in plain text, to copy into a person's own mail
  client. Nothing is sent from here.
*/

function byUrgency(a: BriefPackage, b: BriefPackage): number {
  const order = DECISION_ORDER.indexOf(a.status) - DECISION_ORDER.indexOf(b.status);
  if (order !== 0) return order;
  return (a.window?.days_left ?? Number.MAX_SAFE_INTEGER) - (b.window?.days_left ?? Number.MAX_SAFE_INTEGER);
}

function PacketLink({ entry }: { entry: PacketEntry | undefined }) {
  if (!entry) return null;
  return (
    <a href={packetHref(entry)} target="_blank" rel="noopener" className="text-[13px] font-medium text-accent hover:underline">
      Evidence packet
    </a>
  );
}

function PackageCard({ pkg }: { pkg: BriefPackage }) {
  const packet = packetFor(pkg.project_id, pkg.package_id);
  const window = pkg.window;
  return (
    <li className="rounded-xl border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center gap-3">
        <Link href={`/packages/${pkg.package_id}`} className="hover:underline">
          <Nameplate tag={pkg.package_id} />
        </Link>
        <DecisionBadge decision={pkg.status} size="sm" />
        <span className="ml-auto flex items-center gap-4">
          <PacketLink entry={packet} />
        </span>
      </div>
      <p className="mt-3 text-[14px] leading-relaxed text-text">{pkg.summary}</p>

      {window ? (
        <div className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-[13px]">
          <span className="text-text-2">Latest safe release</span>
          <span className="font-semibold tabular">{longDate(window.latest_release)}</span>
          <span className={cn("tabular", window.days_left < 0 ? "font-semibold text-[var(--st-blocked)]" : "text-text-2")}>{slackLabel(window.days_left)}</span>
          {window.due_this_week && <span className="rounded-full bg-surface-2 px-2 py-0.5 text-[12px] font-medium text-text">Due this week</span>}
          <span className="flex flex-wrap gap-1.5">
            {window.citations.map((c, i) => (
              <EvidenceChip key={i} tag={pkg.package_id} evidence={c} />
            ))}
          </span>
        </div>
      ) : (
        <p className="mt-3 text-[13px] text-text-2">No release date: the window could not be computed from cited inputs.</p>
      )}

      {pkg.handoffs.length > 0 && (
        <ul className="mt-4 divide-y divide-line border-t border-line">
          {pkg.handoffs.map((h, i) => (
            <li key={i} className="grid gap-1 py-2.5 sm:grid-cols-[12rem_minmax(0,1fr)_auto] sm:gap-4">
              <span className="text-[13px] font-semibold">{ROLE_LABEL[h.role] ?? h.role}</span>
              <span className="text-[13px] text-text-2">{h.evidence_needed}</span>
              <span className="text-[12.5px] tabular text-text-3">{h.due_date ? `By ${longDate(h.due_date)}` : "No due date"}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 font-mono text-[11px] text-text-3">
        Run {pkg.run_id}
        {packet && <> · verdict sha256 {shortHash(packet.verdict_sha256)}</>}
      </p>
    </li>
  );
}

export function WeeklyBrief({ snapshot }: { snapshot: BriefSnapshot }) {
  const { brief, text } = snapshot;
  const [copied, setCopied] = useState(false);
  const packages = [...brief.packages].sort(byUrgency);
  const counts = DECISION_ORDER.map((d) => [d, brief.packages.filter((p) => p.status === d).length] as const);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  const download = `data:text/plain;charset=utf-8,${encodeURIComponent(text)}`;

  return (
    <div className="space-y-6">
      <section aria-labelledby="brief-week" className="rounded-xl border border-line bg-surface p-5">
        <div className="flex flex-wrap items-center gap-3">
          <h2 id="brief-week" className="type-title text-[17px] font-semibold">
            Week of {longDate(brief.week_starts)} to {longDate(brief.week_ends)}
          </h2>
          {brief.synthetic_data && <span className="rounded-full bg-surface-2 px-2 py-0.5 text-[12px] font-semibold text-text-2">Synthetic</span>}
        </div>
        <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-3">
          {counts.map(([d, n]) => (
            <div key={d} className="flex items-center gap-2">
              <dt>
                <DecisionBadge decision={d} size="sm" />
              </dt>
              <dd className={cn("type-title text-[22px] font-semibold tabular", n === 0 && "text-text-3")}>{n}</dd>
            </div>
          ))}
        </dl>
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
          <button type="button" onClick={copy} className="inline-flex h-10 items-center rounded-lg bg-text px-4 text-[13.5px] font-semibold text-bg hover:opacity-90">
            {copied ? "Copied" : "Copy email text"}
          </button>
          <a href={download} download="releasegate-weekly-brief.txt" className="inline-flex h-10 items-center rounded-lg border border-line-strong px-4 text-[13.5px] font-semibold text-text hover:bg-surface-2">
            Download .txt
          </a>
          <span className="text-[12.5px] text-text-3">ReleaseGate never sends it. Paste it into your own mail.</span>
        </div>
      </section>

      <ul className="space-y-4" aria-label="Packages this week">
        {packages.map((p) => (
          <PackageCard key={`${p.project_id}/${p.package_id}`} pkg={p} />
        ))}
      </ul>

      <details className="rounded-xl border border-line bg-surface p-5">
        <summary className="cursor-pointer text-[14px] font-semibold">Email-ready text</summary>
        <pre className="mt-3 overflow-x-auto whitespace-pre-wrap font-mono text-[12.5px] leading-relaxed text-text-2">{text}</pre>
      </details>
    </div>
  );
}
