import Link from "next/link";
import { leadRange, type ConfigRow, type ConfigState, type PackageView } from "@/lib/releasegate/view";
import { DecisionBadge, Nameplate, RulePill, SectionTitle } from "@/components/app/Status";
import { EvidenceChip } from "@/components/app/EvidenceChip";
import { WindowRuler } from "@/components/ui/WindowRuler";
import { JsonBlock } from "@/components/ui/JsonBlock";
import { HandoffTranslation } from "@/components/translate/HandoffTranslation";
import { DECISION, ROLE_LABEL } from "@/lib/status";
import { cn, daysBetween, longDate, shortDate } from "@/lib/format";
import { documents } from "@/preview/documents";
import { packetFor, packetHref } from "@/lib/brief";

const BASIS: Record<string, string> = {
  grounded_all_fields: "Every value found in its source",
  native_text_layer: "Read from PDF text, not OCR",
  model_extracted: "Some values were located by the extraction model",
  deterministic_rules: "Decided by code",
  missing_clock_basis: "Lead-time clock not stated",
  email_body: "Read from the email body",
  spreadsheet_cells: "Read from spreadsheet cells",
  abstained: "Abstained where evidence is missing",
  all_rules_decided: "Every rule decided",
  incomplete_rules: "Some rules undecided",
  decisive_failures: "A failing rule decides it",
  document_completeness: "Every document read",
  grounding_floor: "Weakest grounded value",
  deterministic_comparison: "Compared by code",
  deterministic_date_arithmetic: "Dates computed by code",
  normalized_units: "Units normalized",
  policy_assumption: "Uses a policy default",
  policy_settings: "Policy settings applied",
};

export function PackageHeader({ pkg: p }: { pkg: PackageView }) {
  const r = p.readiness;
  const d = DECISION[r.status];
  const meta = [
    ["Type", p.type],
    ["Spec section", p.spec_section],
    ["Supplier", p.supplier],
    ["Controlling PO", p.po],
    ["Controlling submittal", p.submittal],
    ["Owner furnished", p.ofci ? "Yes" : "No"],
  ];

  return (
    <header className="mb-10">
      <nav aria-label="Breadcrumb" className="mb-5 text-[13px] text-text-3">
        <Link href="/board" className="hover:text-text">
          Release board
        </Link>
        <span className="px-2" aria-hidden>
          /
        </span>
        <span className="text-text-2">{p.tag}</span>
      </nav>

      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,30rem)]">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <Nameplate tag={p.tag} size="lg" />
            <span className="text-[13px] text-text-3">Priority {p.priority.rank} of 6</span>
          </div>
          <h1 className="type-display mt-4 max-w-[22ch] text-[clamp(1.9rem,3.2vw,2.9rem)]">{p.description}</h1>
          <dl className="mt-6 grid grid-cols-2 gap-x-6 gap-y-3 text-[14px] sm:grid-cols-3">
            {meta.map(([k, v]) => (
              <div key={k}>
                <dt className="text-[12px] text-text-3">{k}</dt>
                <dd className="mt-0.5 font-medium">{v}</dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="relative overflow-hidden rounded-xl border p-5" style={{ borderColor: d.color, background: d.tint }}>
          <div className="flex items-center justify-between gap-3">
            <DecisionBadge decision={r.status} size="lg" className="bg-transparent px-0" />
            <span className="text-[12px] text-text-3">check_release_readiness</span>
          </div>
          {(() => {
            const packet = packetFor(r.project_id ?? "ALPHA", p.tag);
            return packet ? (
              <a href={packetHref(packet)} target="_blank" rel="noopener" className="mt-2 inline-block text-[12.5px] font-medium text-accent hover:underline">
                Printable evidence packet
              </a>
            ) : null;
          })()}
          <p className="mt-3 text-[16px] leading-relaxed text-text">{r.summary}</p>
          {p.released_scope && <p className="mt-2 text-[14px] leading-relaxed text-text-2">Released scope: {p.released_scope}</p>}
          <div className="mt-5 border-t border-line pt-4">
            <div className="flex items-baseline justify-between">
              <span className="text-[13px] text-text-2">Confidence from evidence</span>
              <span className="type-title text-[20px] font-semibold tabular">{Math.round(r.confidence * 100)}%</span>
            </div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-line" aria-hidden>
              <div className="h-full rounded-full bg-text" style={{ width: `${r.confidence * 100}%` }} />
            </div>
            <ul className="mt-3 flex flex-wrap gap-1.5">
              {(r.confidence_basis ?? []).map((b) => (
                <li key={b} className="rounded-full border border-line px-2.5 py-0.5 text-[12px] text-text-2">
                  {BASIS[b] ?? b}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </header>
  );
}

export function HandoffPanel({ pkg: p, asOf }: { pkg: PackageView; asOf: string }) {
  const h = p.readiness.handoff;
  if (!h) return null;
  const left = h.due_date ? daysBetween(asOf, h.due_date) : null;

  return (
    <section aria-labelledby="handoff-title" className="mb-12 rounded-xl border border-line bg-surface">
      <div className="grid gap-6 p-5 md:grid-cols-[14rem_1fr] md:p-6">
        <div>
          <p className="text-[12px] text-text-3">Who must act</p>
          <h2 id="handoff-title" className="type-title mt-1 text-[22px] font-semibold">
            {ROLE_LABEL[h.role]}
          </h2>
          {h.due_date && (
            <p className="mt-3 text-[14px]">
              <span className="font-semibold">By {shortDate(h.due_date)}</span>
              <span className={cn("block text-[13px]", left !== null && left <= 3 ? "text-st-blocked" : "text-text-3")}>
                {left === null ? "" : left < 0 ? `${-left} days overdue` : left === 0 ? "Due today" : `${left} days from today`}
              </span>
            </p>
          )}
          {h.rule && <p className="mt-3 text-[13px] text-text-3">From rule {h.rule}</p>}
        </div>
        <div className="space-y-4">
          <div>
            <p className="text-[12px] text-text-3">Why</p>
            <p className="mt-1 text-[15px] leading-relaxed">{h.reason}</p>
          </div>
          <div>
            <p className="text-[12px] text-text-3">Evidence that would settle it</p>
            <p className="mt-1 text-[15px] leading-relaxed">{h.evidence_needed}</p>
          </div>
          {h.question && (
            <figure className="rounded-lg border border-dashed border-line-strong bg-bg/50 p-4">
              <figcaption className="text-[12px] text-text-3">Draft question. ReleaseGate writes drafts only and sends nothing.</figcaption>
              <blockquote className="mt-1.5 text-[15px] leading-relaxed">{h.question}</blockquote>
            </figure>
          )}
          <HandoffTranslation handoff={h} />
        </div>
      </div>
    </section>
  );
}

const CLOCK: Record<string, string> = {
  from_release: "after release to manufacture",
  from_drawing_approval: "after drawing approval",
  aro: "after receipt of order",
  unstated: "with no stated start",
};

export function WindowPanel({ pkg: p, asOf }: { pkg: PackageView; asOf: string }) {
  const w = p.window.result;
  const facts = [
    ["Lead time", leadRange(w) === null ? "No quoted lead time" : `${leadRange(w)} ${w.week_type === "unstated" ? "" : `${w.week_type} `}weeks ${CLOCK[w.clock_basis]}`],
    ["Transit", w.transit_days === null ? "Unknown" : `${w.transit_days} days, ${w.transit_source === "quote" ? "from the quote" : "policy default (assumption)"}`],
    ["Site buffer", `${w.site_buffer_days} days, from policy`],
    ["Required on site", w.ros_date ? longDate(w.ros_date) : "Not known"],
    ["Latest safe release", w.latest_release ? longDate(w.latest_release) : "Cannot be computed"],
    ["Optimistic release", w.optimistic_release ? `${longDate(w.optimistic_release)}, shortest lead time` : "Not computed"],
  ];

  return (
    <section aria-labelledby="window-title" id="window" className="mb-12 scroll-mt-28">
      <SectionTitle id="window-title" title="Release window" lead={p.window.summary} aside={<span className="text-[12px] text-text-3">compute_release_window, SPEC §7.1</span>} />
      <div className="rounded-xl border border-line bg-surface p-5 md:p-6">
        <WindowRuler result={w} asOf={asOf} tone="light" />
        <dl className="mt-6 grid gap-x-8 gap-y-3 border-t border-line pt-5 text-[14px] sm:grid-cols-2 lg:grid-cols-3">
          {facts.map(([k, v]) => (
            <div key={k}>
              <dt className="text-[12px] text-text-3">{k}</dt>
              <dd className="mt-0.5 font-medium">{v}</dd>
            </div>
          ))}
        </dl>
        <ul className="mt-6 space-y-3 border-t border-line pt-5">
          {(p.window.findings ?? []).map((f, i) => (
            <li key={i} className="grid gap-2 sm:grid-cols-[8rem_1fr_auto] sm:items-start">
              <span className="text-[13px] font-medium capitalize text-text-2">{f.rule.replace("_", " ")}</span>
              <div>
                <p className="text-[14px] leading-relaxed">{f.detail}</p>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {(f.evidence ?? []).map((e, j) => (
                    <EvidenceChip key={j} tag={p.tag} evidence={e} jump="always" />
                  ))}
                </div>
              </div>
              <RulePill status={f.status} />
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

const STATE: Record<ConfigState, { label: string; color: string; tint: string }> = {
  match: { label: "Match", color: "var(--st-ready)", tint: "var(--st-ready-bg)" },
  mismatch: { label: "Differs", color: "var(--st-human)", tint: "var(--st-human-bg)" },
  missing: { label: "Missing", color: "var(--st-human)", tint: "var(--st-human-bg)" },
  unreadable: { label: "Unreadable", color: "var(--st-human)", tint: "var(--st-human-bg)" },
  review: { label: "Needs review", color: "var(--st-human)", tint: "var(--st-human-bg)" },
  changed_after_approval: { label: "Changed after approval", color: "var(--st-blocked)", tint: "var(--st-blocked-bg)" },
};

export function ConfigDiff({ pkg: p }: { pkg: PackageView }) {
  const rows = p.config;
  const differ = rows.filter((r) => r.state !== "match");
  const critical = differ.filter((r) => r.critical);
  const lead =
    differ.length === 0
      ? `All ${rows.length} attributes on the controlling PO match the approved submittal.`
      : `${differ.length} of ${rows.length} attributes differ. ${critical.length === 0 ? "None of them is release-critical." : `${critical.length} ${critical.length === 1 ? "is" : "are"} release-critical.`}`;

  return (
    <section aria-labelledby="config-title" id="configuration" className="mb-12 scroll-mt-28">
      <SectionTitle id="config-title" title="Configuration" lead={lead} aside={<span className="text-[12px] text-text-3">match_configuration</span>} />
      <div className="overflow-x-auto rounded-xl border border-line bg-surface">
        <table className="w-full min-w-[760px] text-left text-[14px]">
          <caption className="sr-only">Controlling PO against the approved submittal, attribute by attribute</caption>
          <thead>
            <tr className="border-b border-line text-[12px] text-text-3">
              <th scope="col" className="px-4 py-3 font-medium">
                Attribute
              </th>
              <th scope="col" className="px-4 py-3 font-medium">
                {p.po}
              </th>
              <th scope="col" className="px-4 py-3 font-medium">
                {p.submittal}
              </th>
              <th scope="col" className="px-4 py-3 font-medium">
                Result
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((r) => (
              <ConfigLine key={r.attribute} tag={p.tag} row={r} />
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function ConfigLine({ tag, row: r }: { tag: string; row: ConfigRow }) {
  const s = STATE[r.state];
  const off = r.state !== "match";
  return (
    <tr className={cn("align-top", off && r.critical && "bg-[var(--st-blocked-bg)]/40")}>
      <th scope="row" className="relative px-4 py-3 font-medium">
        {off && <span aria-hidden className="absolute inset-y-2 left-0 w-[3px] rounded-r-full" style={{ background: s.color }} />}
        {r.label}
        <span className="mt-0.5 block text-[12px] font-normal text-text-3">{r.critical ? "Release-critical" : "Not release-critical"}</span>
      </th>
      <ConfigCell tag={tag} side={r.po} strong={off} />
      <ConfigCell tag={tag} side={r.submittal} strong={off} />
      <td className="px-4 py-3">
        <span className="inline-flex rounded-full px-2.5 py-0.5 text-[12px] font-semibold" style={{ color: s.color, background: s.tint }}>
          {s.label}
        </span>
        {r.note && <span className="mt-1 block max-w-[24ch] text-[12px] leading-snug text-text-3">{r.note}</span>}
      </td>
    </tr>
  );
}

function ConfigCell({ tag, side, strong }: { tag: string; side: ConfigRow["po"]; strong: boolean }) {
  return (
    <td className="px-4 py-3">
      <span className={cn("block", strong ? "font-semibold" : "text-text-2", side.value === null && "italic text-text-3")}>{side.value ?? "Not stated"}</span>
      {side.evidence && (
        <span className="mt-1.5 block">
          <EvidenceChip tag={tag} evidence={side.evidence} jump="always" />
        </span>
      )}
    </td>
  );
}

export function Timeline({ pkg: p }: { pkg: PackageView }) {
  return (
    <section aria-labelledby="timeline-title" id="timeline" className="mb-12 scroll-mt-28">
      <SectionTitle id="timeline-title" title="Timeline" lead="Document events, and the verdict each one changed." />
      <ol className="relative ml-2 border-l border-line-strong">
        {p.timeline.map((ev, i) => {
          const doc = ev.doc_id ? documents[ev.doc_id] : undefined;
          const bad = ev.effect && /blocked|person|late|closed/i.test(ev.effect);
          return (
            <li key={i} className="relative pb-6 pl-6 last:pb-0">
              <span
                aria-hidden
                className={cn("absolute -left-[5px] top-1.5 h-[9px] w-[9px] rounded-full border-2 border-bg", ev.effect ? (bad ? "bg-st-blocked" : "bg-st-ready") : "bg-line-strong")}
              />
              <p className="text-[12px] tabular text-text-3">{longDate(ev.date)}</p>
              <p className="mt-0.5 text-[15px] font-medium">{ev.label}</p>
              <div className="mt-1.5 flex flex-wrap items-center gap-2">
                {ev.effect && (
                  <span className={cn("rounded-full px-2.5 py-0.5 text-[12px] font-semibold", bad ? "bg-st-blocked/10 text-st-blocked" : "bg-st-ready/10 text-st-ready")}>{ev.effect}</span>
                )}
                {doc && (
                  <Link
                    href={`/packages/${p.tag.toLowerCase()}?evidence=${doc.doc_id}${doc.kind === "pdf" ? ":1" : ""}#evidence`}
                    className="font-mono text-[12px] text-text-3 underline decoration-line-strong underline-offset-2 hover:text-text"
                  >
                    {doc.file}
                  </Link>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export function EnvelopeBlock({ pkg: p }: { pkg: PackageView }) {
  return (
    <section aria-labelledby="envelope-title" className="mb-4">
      <SectionTitle
        id="envelope-title"
        title="Envelopes"
        lead={
          <>
            What Amber receives over MCP: the same <code className="font-mono text-[13px]">releasegate/1.0</code> envelope the board reads.
          </>
        }
      />
      <div className="space-y-3">
        {[p.readiness, p.window].map((env) => (
          <details key={env.run_id} className="group overflow-hidden rounded-xl border border-line bg-[#15181b]">
            <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-[14px] text-[#eef0ee] [&::-webkit-details-marker]:hidden">
              <span className="font-mono text-[13px]">{env.tool}</span>
              <span className="text-[12px] text-[#8b9398] group-open:hidden">Show JSON</span>
              <span className="hidden text-[12px] text-[#8b9398] group-open:inline">Hide JSON</span>
            </summary>
            <JsonBlock value={env} className="max-h-[32rem] overflow-auto border-t border-white/10 px-4 py-3" />
          </details>
        ))}
      </div>
    </section>
  );
}
