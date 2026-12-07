import { Nameplate } from "@/components/app/Status";
import { cn, longDate, shortDate, shortHash } from "@/lib/format";
import {
  EQUIPMENT_LABEL,
  POSITION_LABEL,
  basisLabel,
  points,
  quotedWeeks,
  scalePercent,
  type Citation,
  type Handoff,
  type LeadTimeComparison,
  type LeadTimeRange,
  type LeadTimeResult,
  type QuotedLeadTime,
  type SkippedQuote,
} from "@/lib/leadTimes";
import { ROLE_LABEL } from "@/lib/status";

/*
  Lead-time ranges as `estimate_lead_time` returned them. Each number is a value one
  quote prints, shown with that quote's printed line, page and file hash. A basis with
  fewer than five quotes shows its hand-off and no number. Nothing on this page is
  averaged, interpolated or predicted.
*/

const title = (project: string) => project.charAt(0) + project.slice(1).toLowerCase();

function Cite({ evidence, from }: { evidence: Citation; from: string }) {
  const where = typeof evidence.page === "number" ? `page ${evidence.page}` : (evidence.locator ?? "");
  return (
    <figure className="min-w-0 rounded-md border border-line bg-bg/50 px-2.5 py-1.5 leading-snug">
      <blockquote className="font-mono text-[12px] text-text">&ldquo;{evidence.quote}&rdquo;</blockquote>
      <figcaption className="mt-0.5 text-[11.5px] text-text-3">
        {[from, where].filter(Boolean).join(", ")}
        {evidence.sha256 && (
          <>
            {" · "}
            <span className="font-mono" title={`sha256 ${evidence.sha256}`}>
              {shortHash(evidence.sha256)}
            </span>
          </>
        )}
      </figcaption>
    </figure>
  );
}

function HandoffNote({ handoff }: { handoff: Handoff }) {
  return (
    <div className="rounded-lg border border-[var(--st-human)] bg-[var(--st-human-bg)] px-3.5 py-3 text-[13.5px] leading-relaxed text-text">
      <p>
        <span className="font-semibold">{ROLE_LABEL[handoff.role as keyof typeof ROLE_LABEL] ?? handoff.role} to act.</span> {handoff.reason}.
      </p>
      <p className="mt-1 text-text-2">Needed: {handoff.evidence_needed}.</p>
    </div>
  );
}

function QuoteList({ quotes }: { quotes: QuotedLeadTime[] }) {
  return (
    <ul className="divide-y divide-line">
      {quotes.map((q) => (
        <li key={`${q.project_id}-${q.package_id}-${q.doc_id}`} className="grid gap-x-4 gap-y-2 py-3 md:grid-cols-[minmax(0,15rem)_minmax(0,1fr)]">
          <div className="min-w-0 text-[13.5px]">
            <p className="font-semibold tabular text-text">{quotedWeeks(q)}</p>
            <p className="text-text-2">
              {q.supplier_name ?? "Supplier not named"}
              {q.quote_number && <span className="font-mono text-[12.5px]"> · {q.quote_number}</span>}
            </p>
            <p className="text-[12.5px] text-text-3">
              {title(q.project_id)} {q.package_id}
              {q.quote_date && `, dated ${shortDate(q.quote_date)}`}
            </p>
          </div>
          <ul className="flex min-w-0 flex-wrap gap-2">
            {q.evidence.map((e, i) => (
              <li key={i} className="max-w-full">
                <Cite evidence={e} from="" />
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ul>
  );
}

function Scale({ range }: { range: LeadTimeRange }) {
  const { shortest, typical_low: low, typical_high: high, plan_for: plan, longest } = range;
  if (!shortest || !low || !high || !plan || !longest) return null;
  const at = (weeks: string) => scalePercent(weeks, shortest.weeks, longest.weeks);
  return (
    <div aria-hidden className="px-1 pb-1 pt-7">
      <div className="relative h-2 rounded-full bg-surface-2">
        <div className="absolute inset-y-0 rounded-full bg-accent/70" style={{ left: `${at(low.weeks)}%`, width: `${Math.max(at(high.weeks) - at(low.weeks), 1.5)}%` }} />
        <div className="absolute -top-1.5 h-5 w-0.5 bg-text" style={{ left: `${at(plan.weeks)}%` }} />
        <span className="absolute -top-7 -translate-x-1/2 whitespace-nowrap text-[11.5px] font-medium text-text" style={{ left: `${Math.min(92, Math.max(8, at(plan.weeks)))}%` }}>
          plan for {plan.weeks}
        </span>
      </div>
      <div className="mt-1.5 flex justify-between text-[11.5px] tabular text-text-3">
        <span>{shortest.weeks} weeks</span>
        <span>{longest.weeks} weeks</span>
      </div>
    </div>
  );
}

function RangeCard({ range }: { range: LeadTimeRange }) {
  const id = `range-${range.package_type}-${range.clock_basis}-${range.week_type}`;
  return (
    <section aria-labelledby={id} className="rounded-xl border border-line bg-surface">
      <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-3 px-5 pt-5">
        <div className="min-w-0">
          <h3 id={id} className="type-title text-[20px] font-semibold">
            {EQUIPMENT_LABEL[range.package_type]}
          </h3>
          <p className="text-[13.5px] text-text-2">{basisLabel(range)}</p>
        </div>
        <dl className="flex flex-wrap gap-x-6 gap-y-1 text-[12.5px] text-text-2">
          {[
            ["Quotes", range.sample_size],
            ["Suppliers", range.suppliers],
            ["Projects", range.projects.length],
            ["Confidence", range.confidence.toFixed(2)],
          ].map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd className="type-title text-[20px] font-semibold tabular text-text">{value}</dd>
            </div>
          ))}
        </dl>
      </div>

      <div className="space-y-4 px-5 pb-5 pt-3">
        <p className="max-w-[75ch] text-[15px] leading-relaxed text-text">{range.summary}</p>
        <Scale range={range} />
        <ol className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
          {points(range).map(({ key, label, point }) => (
            <li key={key} className="min-w-0 space-y-1.5">
              <p className="text-[12.5px] text-text-2">{label}</p>
              <p className={cn("type-title text-[24px] font-semibold tabular", key === "plan_for" ? "text-text" : "text-text-2")}>
                {point.weeks} <span className="text-[13px] font-normal text-text-3">weeks</span>
              </p>
              <Cite evidence={point.evidence} from={`${title(point.project_id)} ${point.package_id}`} />
            </li>
          ))}
        </ol>
        <details className="group">
          <summary className="cursor-pointer text-[13.5px] font-medium text-text-2 underline underline-offset-4 hover:text-text">
            The {range.sample_size} quotes behind this range
          </summary>
          <div className="mt-2">
            <QuoteList quotes={range.quotes} />
            <p className="mt-2 text-[12px] text-text-3">
              Confidence basis: <span className="font-mono">{range.confidence_basis.join(", ")}</span>
            </p>
          </div>
        </details>
      </div>
    </section>
  );
}

function Comparison({ comparison }: { comparison: LeadTimeComparison }) {
  const tone = comparison.position === "shorter_than_history" ? "border-[var(--st-human)] bg-[var(--st-human-bg)]" : "border-line bg-surface";
  return (
    <section aria-label="A new quote against the quotes on file" className={cn("rounded-xl border px-5 py-4", tone)}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <Nameplate tag={comparison.package_id} size="sm" />
        <h2 className="type-title text-[18px] font-semibold">{POSITION_LABEL[comparison.position]}</h2>
        {comparison.past_quotes > 0 && (
          <span className="text-[13px] tabular text-text-2">
            {comparison.past_quotes_longer} of {comparison.past_quotes} past quotes state a longer lead time
          </span>
        )}
      </div>
      <p className="mt-2 max-w-[80ch] text-[14.5px] leading-relaxed text-text-2">{comparison.note}</p>
      {comparison.quoted && (
        <ul className="mt-3 flex flex-wrap gap-2">
          {comparison.quoted.evidence.map((e, i) => (
            <li key={i} className="max-w-full">
              <Cite evidence={e} from={comparison.quoted?.quote_number ?? ""} />
            </li>
          ))}
        </ul>
      )}
      {comparison.handoff && (
        <div className="mt-3">
          <HandoffNote handoff={comparison.handoff} />
        </div>
      )}
      <p className="mt-3 text-[12.5px] text-text-3">The comparison is advice. The release window is still computed from the package&apos;s own quote.</p>
    </section>
  );
}

function TooFew({ ranges }: { ranges: LeadTimeRange[] }) {
  return (
    <section aria-labelledby="too-few">
      <h2 id="too-few" className="type-title text-[22px] font-semibold">
        No range: too few quotes
      </h2>
      <p className="mt-1 max-w-[70ch] text-[15px] leading-relaxed text-text-2">A basis with fewer than five quotes gives no number. The quotes are listed, and a person is asked for the ones still missing.</p>
      <ul className="mt-4 space-y-2">
        {ranges.map((r) => (
          <li key={`${r.package_type}-${r.clock_basis}-${r.week_type}`} className="rounded-xl border border-dashed border-line-strong px-5 py-4">
            <details>
              <summary className="cursor-pointer">
                <span className="text-[15px] font-semibold text-text">{EQUIPMENT_LABEL[r.package_type]}</span>
                <span className="text-[13.5px] text-text-2">
                  {" "}
                  · {basisLabel(r)} · {r.sample_size} {r.sample_size === 1 ? "quote" : "quotes"} on file
                </span>
              </summary>
              <div className="mt-3 space-y-3">
                {r.handoff && <HandoffNote handoff={r.handoff} />}
                <QuoteList quotes={r.quotes} />
              </div>
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Skipped({ skipped }: { skipped: SkippedQuote[] }) {
  return (
    <section aria-labelledby="skipped">
      <h2 id="skipped" className="type-title text-[22px] font-semibold">
        Quotes left out
      </h2>
      <p className="mt-1 max-w-[70ch] text-[15px] leading-relaxed text-text-2">A quote with no clear basis is never pooled under a guess. Each one is listed with the reason.</p>
      <ul className="mt-4 divide-y divide-line rounded-xl border border-line bg-surface px-5">
        {skipped.map((s) => (
          <li key={`${s.project_id}-${s.package_id}`} className="space-y-2 py-3.5">
            <p className="text-[14px] text-text">
              <span className="font-semibold">
                {title(s.project_id)} {s.package_id}
              </span>
              <span className="text-text-2"> · {s.reason}</span>
            </p>
            {(s.evidence ?? []).length > 0 && (
              <ul className="flex flex-wrap gap-2">
                {(s.evidence ?? []).map((e, i) => (
                  <li key={i} className="max-w-full">
                    <Cite evidence={e} from="" />
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function LeadTimeRanges({ result }: { result: LeadTimeResult }) {
  const ranges = result.ranges ?? [];
  const given = ranges.filter((r) => r.status === "ok");
  const tooFew = ranges.filter((r) => r.status !== "ok");
  const skipped = result.skipped ?? [];
  const pooled = given.reduce((n, r) => n + r.sample_size, 0);

  return (
    <div className="space-y-10">
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: "Ranges given", value: given.length },
          { label: "Quotes behind them", value: pooled },
          { label: "Bases with too few quotes", value: tooFew.length },
          { label: "Quotes left out, with the reason", value: skipped.length },
        ].map((s) => (
          <div key={s.label} className="rounded-xl border border-line bg-surface px-4 py-3">
            <dt className="text-[12.5px] text-text-2">{s.label}</dt>
            <dd className="type-title mt-1 text-[26px] font-semibold tabular">{s.value}</dd>
          </div>
        ))}
      </dl>

      {result.comparison && <Comparison comparison={result.comparison} />}

      <div className="space-y-4">
        {given.map((r) => (
          <RangeCard key={`${r.package_type}-${r.clock_basis}-${r.week_type}`} range={r} />
        ))}
      </div>

      {tooFew.length > 0 && <TooFew ranges={tooFew} />}
      {skipped.length > 0 && <Skipped skipped={skipped} />}

      <section aria-label="Method" className="rounded-xl border border-line bg-surface px-5 py-4">
        <h2 className="text-[14px] font-semibold text-text">How the numbers are computed</h2>
        <p className="mt-1.5 max-w-[90ch] text-[13.5px] leading-relaxed text-text-2">{result.method}</p>
        <p className="mt-2 text-[12.5px] text-text-3">
          As of {longDate(result.as_of)}. {result.synthetic_data ? "Synthetic data: every supplier, quote and project on this page is fictional. " : ""}A range is history, not a promise from a supplier.
        </p>
      </section>
    </div>
  );
}
