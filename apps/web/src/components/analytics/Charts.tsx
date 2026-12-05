import Link from "next/link";
import type { CSSProperties } from "react";
import { ChartFrame, Mark } from "@/components/analytics/ChartFrame";
import { Key } from "@/components/analytics/Panel";
import { Nameplate } from "@/components/app/Status";
import type { CellStatus, ConfidencePoint, DecisionCount, RoleLoad, RuleRow, RunwayRow, SourceCount } from "@/lib/analytics";
import { compactUsd } from "@/lib/analytics";
import { FILE_FAMILIES, type FileFamily, type ProjectCorpus } from "@/lib/corpus";
import { cn, dayMonth, shortDate, slackLabel } from "@/lib/format";
import { RULES } from "@/lib/releasegate/view";
import { DECISION, ROLE_LABEL } from "@/lib/status";

const lamp = (color: string) => ({ "--lamp": color }) as CSSProperties;

/* ------------------------------------------------------------- decision mix */

/** One whole split into its decisions: a segmented bar with a legend that names every part. */
export function DecisionMix({ mix }: { mix: DecisionCount[] }) {
  const total = mix.reduce((sum, d) => sum + d.count, 0);
  return (
    <ChartFrame>
      <div className="flex h-4 w-full gap-[2px]" role="img" aria-label={mix.map((d) => `${DECISION[d.decision].label}: ${d.count}`).join(", ")}>
        {mix
          .filter((d) => d.count > 0)
          .map((d, i, shown) => (
            <Mark
              key={d.decision}
              label={`${DECISION[d.decision].label}: ${d.count} of ${total}`}
              tip={
                <>
                  <span className="font-semibold">{DECISION[d.decision].label}</span>
                  <span className="text-text-2"> · {d.count} of {total}</span>
                  <span className="mt-0.5 block font-mono text-[11.5px] text-text-3">{d.tags.join(", ")}</span>
                </>
              }
              className={cn("h-full", i === 0 && "rounded-l-[4px]", i === shown.length - 1 && "rounded-r-[4px]")}
              style={{ width: `${(d.count / total) * 100}%`, background: DECISION[d.decision].color }}
            />
          ))}
      </div>
      <ul className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
        {mix.map((d) => (
          <li key={d.decision} className="min-w-0">
            <span className="flex items-center gap-2 text-[13px] text-text-2">
              <span className="lamp lamp-sm" style={lamp(DECISION[d.decision].lamp)} aria-hidden />
              {DECISION[d.decision].label}
            </span>
            <span className="mt-1 block text-[26px] font-semibold leading-none tabular">{d.count}</span>
            <span className="mt-1 block truncate font-mono text-[11.5px] text-text-3">{d.tags.length ? d.tags.join(", ") : "None"}</span>
          </li>
        ))}
      </ul>
    </ChartFrame>
  );
}

/* ----------------------------------------------------------------- runway */

function niceStep(span: number): number {
  return span > 120 ? 28 : span > 56 ? 14 : 7;
}

/**
 * Days of runway per package. The solid dot is the latest safe release from the slow end
 * of the quoted lead time; the open dot is what the fast end would allow.
 */
export function Runway({ rows, asOf }: { rows: RunwayRow[]; asOf: string }) {
  const known = rows.flatMap((r) => [r.slack, r.optimistic]).filter((v): v is number => v !== null);
  const least = Math.min(...known, 0);
  const most = Math.max(...known, 7);
  const step = niceStep(most - least);
  const lo = Math.min(Math.floor(least / step) * step, -step);
  const max = Math.ceil(most / step) * step;
  const pos = (d: number) => ((d - lo) / (max - lo)) * 100;
  const ticks: number[] = [];
  for (let t = lo; t <= max; t += step) ticks.push(t);

  return (
    <ChartFrame>
      <div className="mb-4 flex flex-wrap gap-x-5 gap-y-2">
        <Key color="var(--text-2)" shape="dot" label="Latest safe release, slow end of the quote" />
        <span className="inline-flex items-center gap-1.5 text-[12.5px] text-text-2">
          <span aria-hidden className="inline-block h-2.5 w-2.5 rounded-full border-2 border-text-2" />
          Fast end of the quote
        </span>
        <Key color="var(--st-blocked-bg)" label="Before today: the window has closed" />
      </div>
      <div className="overflow-x-auto">
        <div className="min-w-[640px]">
          <div className="grid grid-cols-[7.5rem_minmax(0,1fr)_7rem] items-end">
            <span />
            <div className="relative h-6 text-[11px] tabular text-text-3" aria-hidden>
              {ticks.map((t) => (
                <span key={t} className={cn("absolute -translate-x-1/2 whitespace-nowrap", t === 0 && "font-semibold text-text")} style={{ left: `${pos(t)}%` }}>
                  {t === 0 ? "Today" : `${t > 0 ? "+" : ""}${t}d`}
                </span>
              ))}
            </div>
            <span />
          </div>
          <div className="relative">
            <div className="pointer-events-none absolute inset-y-0 left-[7.5rem] right-[7rem]" aria-hidden>
              {ticks.map((t) => (
                <span key={t} className={cn("absolute inset-y-0 w-px", t === 0 ? "bg-line-strong" : "bg-[var(--grid)]")} style={{ left: `${pos(t)}%` }} />
              ))}
              <span className="absolute inset-y-0 bg-[var(--st-blocked-bg)]" style={{ left: 0, width: `${pos(0)}%` }} />
            </div>
            {rows.map((r) => {
              const d = DECISION[r.decision];
              const tip = (
                <>
                  <span className="font-semibold">{r.tag}</span>
                  <span className="text-text-2"> · {d.label}</span>
                  {r.slack === null ? (
                    <span className="mt-0.5 block text-text-2">The quote does not state what starts the lead-time clock, so no window can be computed.</span>
                  ) : (
                    <>
                      <span className="mt-0.5 block text-text-2">
                        Latest safe release {r.latest ? shortDate(r.latest) : "unknown"}: {slackLabel(r.slack)}
                      </span>
                      {r.optimistic !== null && (
                        <span className="block text-text-3">
                          Fast end allows {r.optimisticDate ? shortDate(r.optimisticDate) : "unknown"} ({r.optimistic > 0 ? `+${r.optimistic}` : r.optimistic} days)
                        </span>
                      )}
                    </>
                  )}
                </>
              );
              return (
                <Mark
                  key={r.tag}
                  label={`${r.tag}: ${slackLabel(r.slack)}`}
                  tip={tip}
                  className="relative grid h-12 grid-cols-[7.5rem_minmax(0,1fr)_7rem] items-center rounded-md hover:bg-surface-2/50"
                >
                  <Link href={`/packages/${r.tag.toLowerCase()}#window`} className="flex items-center gap-2 pl-1" tabIndex={-1}>
                    <span className="lamp lamp-sm" style={lamp(d.lamp)} aria-hidden />
                    <Nameplate tag={r.tag} size="sm" />
                  </Link>
                  <div className="relative h-full">
                    {r.slack === null ? (
                      <span className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 whitespace-nowrap rounded-full border border-dashed border-line-strong px-2.5 py-0.5 text-[11.5px] text-text-3">
                        Window unknown: clock basis missing
                      </span>
                    ) : (
                      <>
                        {r.optimistic !== null && (
                          <span
                            className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full"
                            style={{ left: `${pos(r.slack)}%`, width: `${pos(r.optimistic) - pos(r.slack)}%`, background: `color-mix(in oklab, ${d.color} 32%, transparent)` }}
                          />
                        )}
                        {r.optimistic !== null && (
                          <span
                            className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 bg-surface"
                            style={{ left: `${pos(r.optimistic)}%`, borderColor: d.color }}
                          />
                        )}
                        <span
                          className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-surface"
                          style={{ left: `${pos(r.slack)}%`, background: d.color }}
                        />
                      </>
                    )}
                  </div>
                  <span className={cn("pl-3 text-[12.5px] font-medium tabular", r.slack !== null && r.slack < 0 ? "text-st-blocked" : "text-text-2")}>
                    {slackLabel(r.slack)}
                    {r.latest && <span className="block text-[11px] font-normal text-text-3">by {dayMonth(r.latest)}</span>}
                  </span>
                </Mark>
              );
            })}
          </div>
        </div>
      </div>
      <p className="sr-only">Days are counted from {shortDate(asOf)}.</p>
    </ChartFrame>
  );
}

/* ------------------------------------------------------------ rule matrix */

const CELL: Record<CellStatus, { label: string; color: string; tint: string }> = {
  pass: { label: "Pass", color: "var(--st-ready)", tint: "var(--st-ready-bg)" },
  fail: { label: "Fail", color: "var(--st-blocked)", tint: "var(--st-blocked-bg)" },
  unresolved: { label: "Unresolved", color: "var(--st-human)", tint: "var(--st-human-bg)" },
  not_applied: { label: "Not applied", color: "var(--text-3)", tint: "transparent" },
};

function Glyph({ status }: { status: CellStatus }) {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {status === "pass" && <path d="m3 7.3 2.6 2.6L11 4.4" />}
      {status === "fail" && <path d="m3.8 3.8 6.4 6.4M10.2 3.8l-6.4 6.4" />}
      {status === "unresolved" && (
        <>
          <path d="M5.2 5.1a1.9 1.9 0 1 1 2.7 1.7c-.6.3-.9.8-.9 1.4v.3" />
          <path d="M7 10.6v.1" />
        </>
      )}
      {status === "not_applied" && <path d="M4.5 7h5" />}
    </svg>
  );
}

export function RuleMatrix({ rows }: { rows: RuleRow[] }) {
  return (
    <ChartFrame>
      <div className="mb-4 flex flex-wrap gap-x-5 gap-y-2">
        {(Object.keys(CELL) as CellStatus[]).map((s) => (
          <span key={s} className="inline-flex items-center gap-1.5 text-[12.5px] text-text-2">
            <span className="inline-flex h-5 w-5 items-center justify-center rounded-[5px]" style={{ color: CELL[s].color, background: CELL[s].tint, boxShadow: s === "not_applied" ? "inset 0 0 0 1px var(--line)" : undefined }}>
              <Glyph status={s} />
            </span>
            {CELL[s].label}
          </span>
        ))}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] table-fixed border-separate border-spacing-[3px] text-[12px]">
          <caption className="sr-only">Outcome of each release rule on each package</caption>
          <thead>
            <tr className="text-text-3">
              <th scope="col" className="w-28 text-left font-medium">
                Package
              </th>
              {RULES.map((r) => (
                <th key={r.id} scope="col" className="font-mono font-medium" title={r.name}>
                  {r.id}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.tag}>
                <th scope="row" className="pr-2 text-left font-normal">
                  <Link href={`/packages/${row.tag.toLowerCase()}`} className="inline-flex items-center gap-2">
                    <span className="lamp lamp-sm" style={lamp(DECISION[row.decision].lamp)} aria-hidden />
                    <Nameplate tag={row.tag} size="sm" />
                  </Link>
                </th>
                {row.cells.map((cell, i) => {
                  const s = CELL[cell.status];
                  return (
                    <td key={cell.rule} className="p-0">
                      <Mark
                        label={`${row.tag} ${cell.rule}: ${s.label}`}
                        tip={
                          <>
                            <span className="font-semibold">
                              {row.tag} · {cell.rule}
                            </span>
                            <span className="text-text-2"> {RULES[i].name}</span>
                            {cell.findings.length === 0 ? (
                              <span className="mt-0.5 block text-text-3">No finding: the rule did not apply to this package.</span>
                            ) : (
                              cell.findings.map((f, k) => (
                                <span key={k} className="mt-1 block text-text-2">
                                  <span className="font-medium" style={{ color: CELL[f.status].color }}>
                                    {CELL[f.status].label}.
                                  </span>{" "}
                                  {f.detail}
                                </span>
                              ))
                            )}
                          </>
                        }
                        className="flex h-9 items-center justify-center rounded-[6px] transition-transform hover:scale-[1.06]"
                        style={{ color: s.color, background: s.tint, boxShadow: cell.status === "not_applied" ? "inset 0 0 0 1px var(--line)" : undefined }}
                      >
                        <Glyph status={cell.status} />
                        {cell.findings.length > 1 && <span className="ml-0.5 text-[10.5px] font-semibold tabular">×{cell.findings.length}</span>}
                      </Mark>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </ChartFrame>
  );
}

/* ---------------------------------------------------------- horizontal bars */

interface BarDatum {
  key: string;
  label: React.ReactNode;
  sub?: React.ReactNode;
  value: number;
  valueLabel: string;
  tip: React.ReactNode;
  aria: string;
}

/** One series of horizontal bars from a shared baseline, value at the tip. */
function Bars({ data, color = "var(--series-1)", labelWidth = "10rem" }: { data: BarDatum[]; color?: string; labelWidth?: string }) {
  const max = Math.max(...data.map((d) => d.value), 1);
  return (
    <ChartFrame>
      <ul className="space-y-1">
        {data.map((d) => (
          <li key={d.key}>
            <Mark label={d.aria} tip={d.tip} className="grid min-h-11 items-center gap-3 rounded-md py-1 pr-1 hover:bg-surface-2/50" style={{ gridTemplateColumns: `${labelWidth} minmax(0,1fr)` }}>
              <span className="min-w-0 pl-1">
                <span className="block truncate text-[13px] text-text">{d.label}</span>
                {d.sub && <span className="block truncate text-[11.5px] text-text-3">{d.sub}</span>}
              </span>
              <span className="flex min-w-0 items-center gap-2">
                <span className="h-3.5 shrink-0 rounded-r-[4px]" style={{ width: `calc(${(d.value / max) * 100}% - 5.5rem)`, minWidth: 4, background: color }} />
                <span className="whitespace-nowrap text-[12.5px] font-medium tabular text-text-2">{d.valueLabel}</span>
              </span>
            </Mark>
          </li>
        ))}
      </ul>
    </ChartFrame>
  );
}

export function RoleExposure({ loads }: { loads: RoleLoad[] }) {
  return (
    <Bars
      labelWidth="11rem"
      data={loads.map((l) => ({
        key: l.role,
        label: ROLE_LABEL[l.role],
        sub: `${l.tags.join(", ")}${l.due ? ` · due ${dayMonth(l.due)}` : ""}`,
        value: l.exposure,
        valueLabel: `${compactUsd(l.exposure)}/day`,
        aria: `${ROLE_LABEL[l.role]}: ${compactUsd(l.exposure)} per day across ${l.tags.join(", ")}`,
        tip: (
          <>
            <span className="font-semibold">{ROLE_LABEL[l.role]}</span>
            <span className="mt-0.5 block text-text-2">
              Holds {l.tags.length} {l.tags.length === 1 ? "hand-off" : "hand-offs"}: {l.tags.join(", ")}
            </span>
            <span className="block text-text-2">USD {l.exposure.toLocaleString("en-US")} cost of delay per day</span>
            {l.due && <span className="block text-text-3">First due {shortDate(l.due)}</span>}
          </>
        ),
      }))}
    />
  );
}

export function EvidenceSources({ sources }: { sources: SourceCount[] }) {
  const total = sources.reduce((sum, s) => sum + s.count, 0);
  return (
    <Bars
      color="var(--series-3)"
      labelWidth="9rem"
      data={sources.map((s) => ({
        key: s.source,
        label: s.source,
        value: s.count,
        valueLabel: `${s.count}`,
        aria: `${s.source}: ${s.count} citations`,
        tip: (
          <>
            <span className="font-semibold">{s.source}</span>
            <span className="text-text-2">
              {" "}
              · {s.count} of {total} citations ({Math.round((s.count / total) * 100)}%)
            </span>
          </>
        ),
      }))}
    />
  );
}

/* ------------------------------------------------------------- confidence */

export function ConfidenceDots({ points, floor }: { points: ConfidencePoint[]; floor: number }) {
  const lo = Math.min(0.5, Math.floor(Math.min(...points.map((p) => p.confidence)) * 10) / 10);
  const hi = 1;
  const pos = (v: number) => ((v - lo) / (hi - lo)) * 100;
  const ticks: number[] = [];
  for (let t = lo; t <= hi + 1e-9; t += 0.1) ticks.push(Math.round(t * 10) / 10);

  return (
    <ChartFrame>
      <div className="mb-3 flex flex-wrap gap-x-5 gap-y-2">
        <Key color="var(--st-human)" shape="line" label={`Policy floor ${floor.toFixed(2)}: below it, the answer is needs_human`} />
      </div>
      <div className="grid grid-cols-[6.5rem_minmax(0,1fr)] items-end">
        <span />
        <div className="relative mr-6 h-5 text-[11px] tabular text-text-3" aria-hidden>
          {ticks.map((t) => (
            <span key={t} className="absolute -translate-x-1/2" style={{ left: `${pos(t)}%` }}>
              {t.toFixed(1)}
            </span>
          ))}
        </div>
      </div>
      <div className="relative">
        <div className="pointer-events-none absolute inset-y-0 left-[6.5rem] right-6" aria-hidden>
          {ticks.map((t) => (
            <span key={t} className="absolute inset-y-0 w-px bg-[var(--grid)]" style={{ left: `${pos(t)}%` }} />
          ))}
          <span className="absolute inset-y-0 w-0.5 bg-st-human" style={{ left: `${pos(floor)}%` }} />
        </div>
        {points.map((p) => {
          const d = DECISION[p.decision];
          return (
            <Mark
              key={p.tag}
              label={`${p.tag}: confidence ${p.confidence.toFixed(2)}`}
              tip={
                <>
                  <span className="font-semibold">{p.tag}</span>
                  <span className="text-text-2">
                    {" "}
                    · {p.confidence.toFixed(2)} · {d.label}
                  </span>
                  <span className="mt-0.5 block font-mono text-[11px] text-text-3">{p.basis.join(", ")}</span>
                </>
              }
              className="grid h-10 grid-cols-[6.5rem_minmax(0,1fr)] items-center rounded-md hover:bg-surface-2/50"
            >
              <span className="pl-1">
                <Nameplate tag={p.tag} size="sm" />
              </span>
              <span className="relative mr-6 h-full">
                <span className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-surface" style={{ left: `${pos(p.confidence)}%`, background: d.color }} />
                <span className="absolute top-1/2 ml-3 -translate-y-1/2 text-[12px] font-medium tabular text-text-2" style={{ left: `${pos(p.confidence)}%` }}>
                  {p.confidence.toFixed(2)}
                </span>
              </span>
            </Mark>
          );
        })}
      </div>
    </ChartFrame>
  );
}

/* ----------------------------------------------------------------- corpus */

const FAMILY_COLOR: Record<FileFamily, string> = {
  PDF: "var(--series-1)",
  Email: "var(--series-2)",
  Spreadsheet: "var(--series-3)",
  Schedule: "var(--series-4)",
  Photo: "var(--series-5)",
};

export function Corpus({ projects }: { projects: ProjectCorpus[] }) {
  const max = Math.max(...projects.map((p) => p.files), 1);
  return (
    <ChartFrame>
      <div className="mb-4 flex flex-wrap gap-x-4 gap-y-2">
        {FILE_FAMILIES.map((f) => (
          <Key key={f} color={FAMILY_COLOR[f]} label={f} />
        ))}
      </div>
      <ul className="space-y-1">
        {projects.map((p) => (
          <li key={p.project}>
            <Mark
              label={`${p.project}: ${p.files} files`}
              tip={
                <>
                  <span className="font-semibold">Project {p.project.charAt(0) + p.project.slice(1).toLowerCase()}</span>
                  <span className="text-text-2">
                    {" "}
                    · {p.split} split · {p.packages} package folders
                  </span>
                  {FILE_FAMILIES.filter((f) => p.byFamily[f] > 0).map((f) => (
                    <span key={f} className="mt-0.5 flex items-center justify-between gap-4 text-text-2">
                      <Key color={FAMILY_COLOR[f]} label={f} />
                      <span className="tabular">{p.byFamily[f]}</span>
                    </span>
                  ))}
                </>
              }
              className="grid min-h-11 grid-cols-[7rem_minmax(0,1fr)] items-center gap-3 rounded-md py-1 pr-1 hover:bg-surface-2/50"
            >
              <span className="pl-1">
                <span className="block text-[13px] text-text">{p.project.charAt(0) + p.project.slice(1).toLowerCase()}</span>
                <span className="block text-[11.5px] text-text-3">{p.split}</span>
              </span>
              <span className="flex min-w-0 items-center gap-2">
                <span className="flex h-3.5 gap-[2px]" style={{ width: `calc(${(p.files / max) * 100}% - 3rem)` }}>
                  {FILE_FAMILIES.filter((f) => p.byFamily[f] > 0).map((f, i, shown) => (
                    <span key={f} className={cn("h-full", i === shown.length - 1 && "rounded-r-[4px]")} style={{ flexGrow: p.byFamily[f], flexBasis: 0, minWidth: 3, background: FAMILY_COLOR[f] }} />
                  ))}
                </span>
                <span className="whitespace-nowrap text-[12.5px] font-medium tabular text-text-2">{p.files}</span>
              </span>
            </Mark>
          </li>
        ))}
      </ul>
    </ChartFrame>
  );
}
