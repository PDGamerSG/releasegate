import type { Metadata } from "next";
import Link from "next/link";
import { Corpus, ConfidenceDots, DecisionMix, EvidenceSources, RoleExposure, RuleMatrix, Runway } from "@/components/analytics/Charts";
import { DataTable, Panel } from "@/components/analytics/Panel";
import { PageHeader } from "@/components/app/Status";
import {
  compactUsd,
  confidencePoints,
  decisionMix,
  evidenceBySource,
  headline,
  roleLoad,
  ruleMatrix,
  ruleTotals,
  runway,
} from "@/lib/analytics";
import { corpus, FILE_FAMILIES } from "@/lib/corpus";
import { longDate, shortDate, slackLabel } from "@/lib/format";
import { alphaPolicy, POLICY_PATH } from "@/lib/policy";
import { DECISION, ROLE_LABEL } from "@/lib/status";
import { alpha, byPriority } from "@/preview/alpha";

export const metadata: Metadata = { title: "Analytics" };

function Tile({ label, value, note, tone }: { label: string; value: React.ReactNode; note: React.ReactNode; tone?: string }) {
  return (
    <div className="rounded-xl border border-line bg-surface px-5 py-4">
      <p className="text-[13px] text-text-2">{label}</p>
      <p className="mt-2 text-[30px] font-semibold leading-none tracking-[-0.03em] tabular" style={tone ? { color: tone } : undefined}>
        {value}
      </p>
      <p className="mt-2 text-[12.5px] leading-snug text-text-3">{note}</p>
    </div>
  );
}

export default function AnalyticsPage() {
  const packages = byPriority();
  const head = headline(packages);
  const mix = decisionMix(packages);
  const runwayRows = runway(packages);
  const matrix = ruleMatrix(packages);
  const totals = ruleTotals(matrix);
  const loads = roleLoad(packages);
  const sources = evidenceBySource(packages);
  const points = confidencePoints(packages);
  const floor = alphaPolicy.confidence.min_decision_confidence;
  const corpusFiles = corpus.reduce((sum, p) => sum + p.files, 0);

  return (
    <>
      <PageHeader
        title="Analytics"
        lead={
          <>
            Where Project Alpha stands as of {longDate(alpha.as_of)}: what is held, how much runway is left, which rules stop release and who has to act. Code counts every
            figure from the envelopes, the policy and the document manifests.
          </>
        }
      />

      <section aria-label="Headline figures" className="mb-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Tile
          label="Cannot release in full today"
          value={
            <>
              {head.notReady}
              <span className="ml-1.5 text-[18px] font-medium text-text-3">of {head.packages}</span>
            </>
          }
          note="Blocked, waiting on a person, or released only in part."
        />
        <Tile label="Cost of delay at stake" value={`${compactUsd(head.exposure)}`} note={<>Per day, summed from {POLICY_PATH} for every package not ready.</>} />
        <Tile
          label="Next window to close"
          value={head.nextClose ? `${head.nextClose.days} days` : "None open"}
          tone={head.nextClose && head.nextClose.days <= 14 ? "var(--st-blocked)" : undefined}
          note={head.nextClose ? `${head.nextClose.tag}, latest safe release ${shortDate(head.nextClose.date)}.` : "No open release window."}
        />
        <Tile
          label="Citations behind the decisions"
          value={head.citations}
          note={
            <>
              Quotes from {head.documents} documents. {head.late.length ? `${head.late.join(", ")} already past the conservative window.` : ""}
            </>
          }
        />
      </section>

      <div className="grid gap-6">
        <Panel
          id="mix-title"
          title="Decision mix"
          lead="Every package gets exactly one of four decisions. Missing or unreadable evidence never becomes ready."
          source="Counted from the status of each check_release_readiness envelope."
          table={<DataTable caption="Packages per decision" head={["Decision", "Packages", "Tags"]} rows={mix.map((d) => [DECISION[d.decision].label, d.count, d.tags.join(", ") || "None"])} />}
        >
          <DecisionMix mix={mix} />
        </Panel>

        <Panel
          id="runway-title"
          title="Release runway"
          lead="Days from today to the latest safe release date. The line runs to the date the fast end of the quoted lead time would allow, so its length is the room a faster factory slot buys."
          source="From compute_release_window: ROS date minus site buffer, transit and lead time, on the project calendars (SPEC §7.1)."
          table={
            <DataTable
              caption="Release runway per package"
              head={["Package", "Decision", "Latest safe release", "Runway", "Fast-end release", "Fast-end days"]}
              rows={runwayRows.map((r) => [
                r.tag,
                DECISION[r.decision].label,
                r.latest ? shortDate(r.latest) : "Unknown",
                slackLabel(r.slack),
                r.optimisticDate ? shortDate(r.optimisticDate) : "Unknown",
                r.optimistic ?? "Unknown",
              ])}
            />
          }
        >
          <Runway rows={runwayRows} asOf={alpha.as_of} />
        </Panel>

        <Panel
          id="rules-title"
          title="Rule outcomes"
          lead="Each cell is one rule on one package. A single fail blocks release; a single unresolved rule sends the package to a person."
          source="From the findings of each readiness envelope. A rule with no finding did not apply, for example R9 when no early release was asked for."
          table={
            <DataTable
              caption="Rule outcomes across packages"
              head={["Rule", "Name", "Pass", "Fail", "Unresolved", "Not applied"]}
              rows={totals.map((t) => [t.rule, t.name, t.pass, t.fail, t.unresolved, t.not_applied])}
            />
          }
        >
          <RuleMatrix rows={matrix} />
        </Panel>

        <div className="grid gap-6 xl:grid-cols-2">
          <Panel
            id="roles-title"
            title="Who holds the cost of delay"
            lead="Each open hand-off names the role that must act. Bars add up the policy cost of delay of the packages waiting on that role."
            source={
              <>
                Hand-offs from the readiness envelopes; cost of delay from {POLICY_PATH}. <Link href="/review" className="underline hover:text-text">Open the review queue</Link>
              </>
            }
            table={
              <DataTable
                caption="Cost of delay by role"
                head={["Role", "Packages", "USD per day", "First due"]}
                rows={loads.map((l) => [ROLE_LABEL[l.role], l.tags.join(", "), l.exposure.toLocaleString("en-US"), l.due ? shortDate(l.due) : "None"])}
              />
            }
          >
            <RoleExposure loads={loads} />
          </Panel>

          <Panel
            id="confidence-title"
            title="Decision confidence"
            lead="Confidence is computed from grounding, extraction agreement, rule determinism and completeness, never from a model's view of itself."
            source={<>Floor from {POLICY_PATH}, confidence.min_decision_confidence.</>}
            table={
              <DataTable
                caption="Confidence per package"
                head={["Package", "Confidence", "Decision", "Basis"]}
                rows={points.map((p) => [p.tag, p.confidence.toFixed(2), DECISION[p.decision].label, p.basis.join(", ")])}
              />
            }
          >
            <ConfidenceDots points={points} floor={floor} />
          </Panel>

          <Panel
            id="sources-title"
            title="How the evidence was read"
            lead="Every citation records how its quote was read. Native text layers need no OCR; email bodies exclude quoted replies."
            source="Counted over the readiness and window findings and both sides of each configuration diff."
            table={<DataTable caption="Citations by source" head={["Source", "Citations"]} rows={sources.map((s) => [s.source, s.count])} />}
          >
            <EvidenceSources sources={sources} />
          </Panel>

          <Panel
            id="corpus-title"
            title="Synthetic document corpus"
            lead={`${corpusFiles} files across six fictional projects, split for development, calibration and a sealed held-out run.`}
            source="Read from data/synthetic/*/manifest.json at build time. Labels and answer keys are never read."
            table={
              <DataTable
                caption="Files per project by family"
                head={["Project", "Split", "Files", ...FILE_FAMILIES]}
                rows={corpus.map((p) => [p.project, p.split, p.files, ...FILE_FAMILIES.map((f) => p.byFamily[f])])}
              />
            }
          >
            <Corpus projects={corpus} />
          </Panel>
        </div>
      </div>
    </>
  );
}
