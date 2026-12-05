import type { Metadata } from "next";
import { PageHeader, SectionTitle } from "@/components/app/Status";
import { alphaPolicy as policy, POLICY_PATH } from "@/lib/policy";
import { documentByType } from "@/preview/documents";
import type { SheetDocument } from "@/lib/releasegate/view";
import { cn, shortDate, shortHash } from "@/lib/format";

export const metadata: Metadata = { title: "Policy and authority" };

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const human = (s: string) => s.replaceAll("_", " ");

function Panel({ title, keyPath, children, className }: { title: string; keyPath: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={cn("rounded-xl border border-line bg-surface p-5", className)} aria-label={title}>
      <div className="mb-4 flex items-baseline justify-between gap-3">
        <h3 className="text-[16px] font-semibold">{title}</h3>
        <code className="font-mono text-[11px] text-text-3">{keyPath}</code>
      </div>
      {children}
    </section>
  );
}

function Fact({ label, value, note }: { label: string; value: React.ReactNode; note?: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-line py-2 last:border-b-0">
      <dt className="text-[14px] text-text-2">{label}</dt>
      <dd className="text-right text-[14px] font-medium">
        {value}
        {note && <span className="block text-[12px] font-normal text-text-3">{note}</span>}
      </dd>
    </div>
  );
}

function Tags({ items, tone = "plain" }: { items: string[]; tone?: "plain" | "block" | "pass" }) {
  return (
    <ul className="flex flex-wrap gap-1.5">
      {items.map((t) => (
        <li
          key={t}
          className={cn(
            "rounded-full px-2.5 py-0.5 text-[12.5px]",
            tone === "block" && "bg-[var(--st-blocked-bg)] text-st-blocked",
            tone === "pass" && "bg-[var(--st-ready-bg)] text-st-ready",
            tone === "plain" && "border border-line text-text-2",
          )}
        >
          {human(t)}
        </li>
      ))}
    </ul>
  );
}

const yes = (b: boolean) => (b ? "Yes" : "No");

export default function PolicyPage() {
  const matrix = documentByType("authority_matrix") as SheetDocument;
  const column = (name: string) => matrix.header.findIndex((h) => h.toLowerCase().startsWith(name.toLowerCase()));
  const perms = ["Approve submittals", "Release to manufacture", "Early release", "Approve PO changes"].filter((h) => column(h) >= 0);
  const cell = (cells: string[], name: string) => (column(name) >= 0 ? (cells[column(name)] ?? "") : "");

  return (
    <>
      <PageHeader
        title="Policy and authority"
        lead={
          <>
            The rules engine reads these settings from <code className="font-mono text-[14px]">{POLICY_PATH}</code> and the authority matrix. They change verdicts, so each one is shown with what it controls. This view is read-only until the API can store edits.
          </>
        }
      />

      <section aria-labelledby="matrix-title" className="mb-12">
        <SectionTitle
          id="matrix-title"
          title="Authority matrix"
          lead="Who may approve, release and change orders. Rule R6 checks every signature against this sheet on the date it was signed."
          aside={
            <span className="font-mono text-[11px] text-text-3" title={matrix.sha256}>
              {matrix.file}, sha256 {shortHash(matrix.sha256)}
            </span>
          }
        />
        <div className="overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full min-w-[860px] text-left text-[14px]">
            <caption className="sr-only">Approval authority for Project Alpha</caption>
            <thead>
              <tr className="border-b border-line text-[12px] text-text-3">
                <th scope="col" className="px-4 py-3 font-medium">
                  Row
                </th>
                <th scope="col" className="px-4 py-3 font-medium">
                  Person
                </th>
                {perms.map((h) => (
                  <th key={h} scope="col" className="px-3 py-3 text-center font-medium">
                    {h}
                  </th>
                ))}
                <th scope="col" className="px-4 py-3 font-medium">
                  Value limit
                </th>
                <th scope="col" className="px-4 py-3 font-medium">
                  Effective
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {matrix.rows.map((r) => {
                const name = cell(r.cells, "Name");
                const role = cell(r.cells, "Role");
                const flags = perms.map((h) => cell(r.cells, h));
                const limit = cell(r.cells, "Value limit");
                const from = cell(r.cells, "Effective from");
                const to = cell(r.cells, "Effective to");
                return (
                  <tr key={r.row}>
                    <td className="px-4 py-3 font-mono text-[12px] text-text-3">{r.row}</td>
                    <td className="px-4 py-3">
                      <span className="font-medium">{name}</span>
                      <span className="block text-[12px] capitalize text-text-3">{role}</span>
                    </td>
                    {flags.map((f, i) => (
                      <td key={i} className="px-3 py-3 text-center">
                        {f === "Y" ? (
                          <span className="inline-grid h-6 w-6 place-items-center rounded-full bg-[var(--st-ready-bg)] text-st-ready" aria-label="Yes">
                            <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden>
                              <path d="M2.5 6.2 5 8.6l4.5-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                            </svg>
                          </span>
                        ) : (
                          <span className="text-text-3" aria-label="No">
                            –
                          </span>
                        )}
                      </td>
                    ))}
                    <td className="px-4 py-3 tabular">{/^\d+$/.test(limit) ? `USD ${Number(limit).toLocaleString("en-US")}` : limit}</td>
                    <td className="px-4 py-3 text-[13px] text-text-2">
                      {shortDate(from)} to {to.toLowerCase()}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-[13px] text-text-3">Synthetic. Every name is fictional. Delegations would appear here as rows with their own dates.</p>
      </section>

      <h2 className="type-title mb-5 text-[22px] font-semibold">Release policy</h2>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Review notes" keyPath="notes">
          <p className="mb-3 text-[14px] leading-relaxed text-text-2">
            Approved-as-noted submittals stay blocked while a blocking note is open (rule R4). A note blocks when its category or wording says so.
          </p>
          <div className="space-y-3">
            <div>
              <p className="mb-1.5 text-[12px] text-text-3">Blocking categories</p>
              <Tags items={policy.notes.categories.blocking} tone="block" />
            </div>
            <div>
              <p className="mb-1.5 text-[12px] text-text-3">Non-blocking categories</p>
              <Tags items={policy.notes.categories.non_blocking} tone="pass" />
            </div>
            <div>
              <p className="mb-1.5 text-[12px] text-text-3">Blocking keywords</p>
              <Tags items={policy.notes.blocking_keywords} />
            </div>
            <div>
              <p className="mb-1.5 text-[12px] text-text-3">Who may close a note</p>
              <Tags items={policy.notes.closure_roles} />
            </div>
          </div>
        </Panel>

        <Panel title="Approvals" keyPath="approvals">
          <dl>
            <Fact label="Required approver" value={policy.approvals.required_roles.map(human).join(", ")} />
            <Fact label="Owner-furnished equipment" value={policy.approvals.required_roles_ofci.map(human).join(" and ")} />
            <Fact label="For Record Only permits release" value={yes(policy.approvals.for_record_only_permits_release)} />
          </dl>
          <h4 className="mb-1 mt-5 text-[14px] font-semibold">Early release</h4>
          <dl>
            <Fact label="Allowed" value={yes(policy.early_release.allowed)} note="Partial scope only, in writing" />
            <Fact label="Who may authorize" value={policy.early_release.authorized_roles.map(human).join(", ")} />
          </dl>
          <h4 className="mb-1 mt-5 text-[14px] font-semibold">Commercial</h4>
          <dl>
            <Fact label="Confirmed price required" value={yes(policy.commercial.require_confirmed_price)} />
            <Fact label="Deposit required" value={yes(policy.commercial.require_deposit)} />
          </dl>
        </Panel>

        <Panel title="Release window" keyPath="window">
          <dl>
            <Fact label="Site buffer before required-on-site" value={`${policy.window.site_buffer_days} days`} note="Receiving, inspection and setting" />
            <Fact label="Transit when a quote is silent" value={`${policy.window.default_transit_days} days`} note="Always labeled as an assumption" />
            <Fact label="One resubmittal review cycle" value={`${policy.window.review_cycle_days} days`} />
            <Fact label="Action lead time" value={`${policy.window.action_lead_days} days`} />
            <Fact label="Week type when unstated" value={policy.window.week_type_when_unstated ?? "None, so the package needs a person"} />
          </dl>
          {[policy.window.factory_calendar, policy.window.site_calendar].map((cal) => (
            <div key={cal.name} className="mt-4">
              <p className="text-[13px] font-medium">{cal.name}</p>
              <p className="mt-1 text-[12.5px] text-text-2">
                Works {cal.workdays.map((d) => DAYS[d]).join(", ")}. Closed {cal.holidays.map((h) => shortDate(String(h))).join(", ")}.
              </p>
            </div>
          ))}
        </Panel>

        <div className="grid gap-4">
          <Panel title="Contract precedence" keyPath="precedence">
            <p className="mb-3 text-[14px] leading-relaxed text-text-2">When documents conflict, the one higher in this list controls.</p>
            <ol className="space-y-1.5">
              {policy.precedence.map((d, i) => (
                <li key={d} className="flex items-center gap-3 rounded-md bg-surface-2/70 px-3 py-2 text-[14px]">
                  <span className="type-index w-5 font-semibold tabular text-text-3">{i + 1}</span>
                  <span className="capitalize">{human(d)}</span>
                </li>
              ))}
            </ol>
          </Panel>
          <Panel title="Priority and confidence" keyPath="priority, confidence">
            <dl>
              <Fact label="Cost of delay, default" value={`USD ${policy.priority.cost_of_delay_per_day_usd.toLocaleString("en-US")}/day`} />
              {Object.entries(policy.priority.by_package_usd).map(([tag, usd]) => (
                <Fact key={tag} label={`Cost of delay, ${tag}`} value={`USD ${usd.toLocaleString("en-US")}/day`} />
              ))}
              <Fact label="Lowest OCR confidence accepted" value={policy.confidence.min_ocr_confidence.toFixed(2)} />
              <Fact label="Lowest decision confidence" value={policy.confidence.min_decision_confidence.toFixed(2)} note="Below this, the answer is Needs a person" />
            </dl>
          </Panel>
        </div>
      </div>
    </>
  );
}
