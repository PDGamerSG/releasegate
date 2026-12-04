"use client";

import { useSearchParams } from "next/navigation";
import { RULES, type PackageView } from "@/lib/releasegate/view";
import type { RuleStatus } from "@/lib/releasegate/envelope";
import { EvidenceChip } from "@/components/app/EvidenceChip";
import { EvidenceViewer } from "@/components/app/EvidenceViewer";
import { RulePill } from "@/components/app/Status";
import { boxOf, citationsOf, locationOf, parseBox, parseLocation, sameLocation, type Box, type Location } from "@/lib/evidence";
import { documents } from "@/preview/documents";
import { cn } from "@/lib/format";

export interface Selection {
  location: Location;
  box: Box | null;
}

/** Reads the open citation from the URL (`?evidence=doc:page&box=x0-y0-x1-y1`). */
export function PackageWorkspaceFromUrl({ pkg, fallback }: { pkg: PackageView; fallback: Selection | null }) {
  const params = useSearchParams();
  const location = parseLocation(params.get("evidence"));
  const selection = location ? { location, box: parseBox(params.get("box")) } : fallback;
  return <PackageWorkspace pkg={pkg} selection={selection} />;
}

/** The proof trace beside the evidence viewer. */
export function PackageWorkspace({ pkg, selection }: { pkg: PackageView; selection: Selection | null }) {
  const cited = citationsOf(pkg);
  const doc = selection ? documents[selection.location.doc_id] : undefined;

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:gap-8">
      <section aria-labelledby="trace-title">
        <h2 id="trace-title" className="type-wide text-[22px] font-semibold">
          Proof trace
        </h2>
        <p className="mt-1 text-[15px] leading-relaxed text-text-2">Ten rules, checked by code in order. Open any citation to see it on the page.</p>
        <ProofTrace pkg={pkg} selection={selection} />
      </section>

      <section id="evidence" aria-label="Evidence viewer" className="scroll-mt-28 lg:sticky lg:top-6 lg:self-start">
        {doc && selection ? (
          <EvidenceViewer tag={pkg.tag} doc={doc} location={selection.location} box={selection.box} cited={cited} />
        ) : (
          <div className="grid min-h-[20rem] place-items-center rounded-xl border border-dashed border-line-strong p-8 text-center text-text-2">
            Choose a citation in the proof trace to open its document here.
          </div>
        )}
      </section>
    </div>
  );
}

function ruleStatus(statuses: RuleStatus[]): RuleStatus | null {
  if (statuses.length === 0) return null;
  if (statuses.includes("fail")) return "fail";
  if (statuses.includes("unresolved")) return "unresolved";
  return "pass";
}

function ProofTrace({ pkg, selection }: { pkg: PackageView; selection: Selection | null }) {
  const findings = pkg.readiness.findings ?? [];

  return (
    <ol className="mt-5 space-y-2">
      {RULES.map((r) => {
        const fs = findings.filter((f) => f.rule === r.id);
        const status = ruleStatus(fs.map((f) => f.status));
        const open = status === "fail" || status === "unresolved";
        return (
          <li
            key={r.id}
            className={cn(
              "rounded-xl border bg-surface",
              status === "fail" ? "border-st-blocked/50" : status === "unresolved" ? "border-st-human/50" : "border-line",
            )}
          >
            <div className="flex items-center gap-3 px-4 py-3">
              <span className="type-condensed w-9 shrink-0 text-[15px] font-semibold tabular text-text-3">{r.id}</span>
              <span className={cn("flex-1 text-[15px]", open ? "font-semibold" : "font-medium", !status && "text-text-3")}>{r.name}</span>
              {status ? <RulePill status={status} /> : <span className="inline-flex h-6 min-w-[5.25rem] items-center justify-center rounded-full bg-surface-2 px-2.5 text-[12px] text-text-3">Not used</span>}
            </div>
            {fs.length > 0 && (
              <div className="space-y-3 border-t border-line px-4 pb-4 pt-3">
                {fs.map((f, i) => (
                  <div key={i}>
                    <p className={cn("text-[14px] leading-relaxed", f.status === "pass" ? "text-text-2" : "text-text")}>{f.detail}</p>
                    {(f.evidence ?? []).length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {(f.evidence ?? []).map((e, j) => {
                          const b = boxOf(e);
                          const active = !!selection && sameLocation(selection.location, locationOf(e)) && (b ? !!selection.box && b.join() === selection.box.join() : !selection.box);
                          return <EvidenceChip key={j} tag={pkg.tag} evidence={e} active={active} />;
                        })}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
            {!status && r.id === "R9" && (
              <p className="border-t border-line px-4 py-2.5 text-[13px] text-text-3">No early or partial release is claimed for this package.</p>
            )}
          </li>
        );
      })}
    </ol>
  );
}
