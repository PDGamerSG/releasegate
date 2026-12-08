import type { Metadata } from "next";
import Link from "next/link";
import { DecisionBadge, Nameplate, PageHeader, SectionTitle } from "@/components/app/Status";
import { alpha, byPriority } from "@/preview/alpha";
import type { PackageView } from "@/lib/releasegate/view";
import { DECISION, ROLE_LABEL } from "@/lib/status";
import { addDays, cn, dayMonth, daysBetween, shortDate, slackLabel } from "@/lib/format";
import { costOfDelay, POLICY_PATH } from "@/lib/policy";

export const metadata: Metadata = { title: "Priority" };

const SPAN = 42;

function severity(p: PackageView): string {
  const s = p.readiness.status;
  if (s === "blocked") return (p.window.result.slack_days ?? 0) < 0 ? "Blocked and late" : "Blocked";
  return DECISION[s].label;
}

function dueOf(p: PackageView): string | null {
  return p.readiness.handoff?.due_date ?? p.priority.due_date;
}

export default function PriorityPage() {
  const packages = byPriority();
  const today = alpha.as_of.slice(0, 10);
  const weeks = Array.from({ length: SPAN / 7 + 1 }, (_, i) => addDays(today, i * 7));
  const pos = (iso: string) => Math.min(100, Math.max(0, (daysBetween(today, iso) / SPAN) * 100));

  return (
    <>
      <PageHeader
        title="Priority"
        lead="Overdue packages that can be released come first, starting with the fewest days of slack. The remaining packages are ranked by decision severity, then slack, schedule float and cost of delay."
      />

      <section aria-labelledby="ranking-title" className="mb-14">
        <h2 id="ranking-title" className="sr-only">
          Ranking
        </h2>
        <div className="overflow-x-auto card">
          <table className="w-full min-w-[860px] table-fixed text-left text-[14px] [&_td]:px-3.5 [&_th]:px-3.5 2xl:[&_td]:px-4 2xl:[&_th]:px-4">
            <caption className="sr-only">Packages in priority order with the keys that ranked them</caption>
            <thead>
              <tr className="border-b border-line bg-surface-2/50 text-[12.5px] text-text-3">
                <th scope="col" className="w-12 px-4 py-3 font-medium">
                  Rank
                </th>
                <th scope="col" className="w-[10rem] px-4 py-3 font-medium">
                  Package
                </th>
                <th scope="col" className="w-[8.5rem] px-4 py-3 font-medium">
                  1. Urgency
                </th>
                <th scope="col" className="w-[6.75rem] px-4 py-3 font-medium">
                  2. Slack
                </th>
                <th scope="col" className="w-[7.5rem] px-4 py-3 font-medium">
                  3. Schedule float
                </th>
                <th scope="col" className="w-[9.5rem] px-4 py-3 font-medium">
                  4. Cost of delay
                </th>
                <th scope="col" className="px-4 py-3 font-medium">
                  Next action
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {packages.map((p) => {
                const cod = costOfDelay(p.tag);
                const slack = p.window.result.slack_days;
                const link = p.window.result.schedule_activity;
                const due = dueOf(p);
                return (
                  <tr key={p.tag} className="align-top">
                    <td className="px-4 py-4 text-[14px] font-medium tabular text-text-3">{String(p.priority.rank).padStart(2, "0")}</td>
                    <td className="px-4 py-4">
                      <Link href={`/packages/${p.tag.toLowerCase()}`} className="group block">
                        <Nameplate tag={p.tag} size="sm" />
                        <span className="mt-1.5 block text-[13.5px] leading-snug text-text-2 group-hover:text-text">{p.description}</span>
                      </Link>
                    </td>
                    <td className="px-4 py-4">
                      <DecisionBadge decision={p.readiness.status} size="sm" />
                      {severity(p) !== DECISION[p.readiness.status].label && <span className="mt-1.5 block text-[12px] text-text-3">{severity(p)}</span>}
                    </td>
                    <td className={cn("whitespace-nowrap px-4 py-4 font-medium tabular", slack === null ? "text-st-human" : slack < 0 ? "text-st-blocked" : "")}>{slackLabel(slack)}</td>
                    <td className={cn("px-4 py-4 tabular", link?.critical ? "font-semibold text-st-blocked" : "font-medium")}>
                      {link?.total_float_days == null ? (
                        <span className="text-text-3">Not linked</span>
                      ) : (
                        <>
                          {link.total_float_days} days{link.critical ? ", critical" : ""}
                          <span className="mt-0.5 block whitespace-nowrap font-mono text-[11px] font-normal text-text-3">{link.activity_code}</span>
                        </>
                      )}
                    </td>
                    <td className="px-4 py-4">
                      <span className="whitespace-nowrap font-medium tabular">USD {cod.usd.toLocaleString("en-US")}/day</span>
                      <span className="mt-0.5 block break-all font-mono text-[11px] leading-snug text-text-3" title={`${POLICY_PATH}, ${cod.source}`}>
                        {cod.source}
                      </span>
                    </td>
                    <td className="px-4 py-4">
                      <span className="block max-w-[44ch] text-[13.5px] leading-snug">{p.priority.next_action}</span>
                      <span className="mt-1 block text-[12px] text-text-3">
                        {ROLE_LABEL[p.priority.owner_role]}
                        {due ? `, by ${shortDate(due)}` : ""}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-[13px] leading-relaxed text-text-3">
          Key 3 is the total float of the package&apos;s activity in the project schedule (ALPHA_schedule.xer): a critical activity, with no float, ranks first among packages with the same slack.
        </p>
      </section>

      <section aria-labelledby="calendar-title" className="card p-5 md:p-7">
        <SectionTitle id="calendar-title" title="Next six weeks" lead="Each line runs from today to the latest safe release date. The diamond is when the next action is due." />
        <div className="overflow-x-auto">
          <div className="min-w-[720px]">
            <div className="relative ml-28 h-6 text-[11px] tabular text-text-3" aria-hidden>
              {weeks.map((w, i) => (
                <span key={w} className={cn("absolute", i === 0 ? "" : "-translate-x-1/2", i === weeks.length - 1 && "-translate-x-full")} style={{ left: `${pos(w)}%` }}>
                  {i === 0 ? "Today" : dayMonth(w)}
                </span>
              ))}
            </div>
            <div className="relative">
              <div className="pointer-events-none absolute inset-y-0 left-28 right-0" aria-hidden>
                {weeks.map((w, i) => (
                  <span key={w} className={cn("absolute inset-y-0 w-px", i === 0 ? "bg-line-strong" : "bg-line")} style={{ left: `${pos(w)}%` }} />
                ))}
              </div>
              <ul className="relative">
              {packages.map((p) => {
                const w = p.window.result;
                const due = dueOf(p);
                const lamp = DECISION[p.readiness.status].lamp;
                const late = w.slack_days !== null && w.slack_days < 0;
                return (
                  <li key={p.tag} className="relative flex h-12 items-center">
                    <Link href={`/packages/${p.tag.toLowerCase()}`} className="type-index w-28 shrink-0 text-[15px] font-semibold hover:underline">
                      {p.tag}
                    </Link>
                    <div className="relative h-full flex-1">
                      {w.latest_release && !late && (
                        <>
                          <span className="absolute top-1/2 h-[3px] -translate-y-1/2 rounded-full" style={{ left: 0, width: `${pos(w.latest_release)}%`, background: lamp }} />
                          <span className="absolute top-1/2 h-3 w-[3px] -translate-y-1/2 rounded-full" style={{ left: `${pos(w.latest_release)}%`, background: lamp }} />
                          <span className="absolute top-[2px] whitespace-nowrap pl-2 text-[11px] text-text-3" style={{ left: `${pos(w.latest_release)}%` }}>
                            Release by {dayMonth(w.latest_release)}
                          </span>
                        </>
                      )}
                      {late && (
                        <span className="absolute top-[2px] left-1 whitespace-nowrap text-[11px] font-medium text-st-blocked">
                          Window closed {dayMonth(w.latest_release!)}, {-w.slack_days!} days ago
                        </span>
                      )}
                      {!w.latest_release && <span className="absolute top-[2px] left-1 whitespace-nowrap text-[11px] font-medium text-st-human">No window until the supplier answers</span>}
                      {due && (
                        <span
                          className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rotate-45 rounded-[2px] border-2 border-surface bg-text"
                          style={{ left: `${pos(due)}%` }}
                          title={`${p.priority.next_action}, due ${shortDate(due)}`}
                        />
                      )}
                    </div>
                  </li>
                );
              })}
              </ul>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
