import Link from "next/link";
import { longestLead, type PackageView, type PdfDocument } from "@/lib/releasegate/view";
import { DocumentPage } from "@/components/ui/DocumentPage";
import { JsonBlock } from "@/components/ui/JsonBlock";
import { SlackChart, WindowRuler } from "@/components/ui/WindowRuler";
import { Brand } from "@/components/ui/Brand";
import { ButtonArrow } from "@/components/ui/ButtonArrow";
import { documents } from "@/preview/documents";
import { DECISION, ROLE_LABEL } from "@/lib/status";
import { daysBetween, longDate, shortDate } from "@/lib/format";
import { CountBackMeter, type MeterStep } from "@/components/landing/CountBackMeter";

/* ---------------------------------------------------------------- Window */

export function WindowSection({ packages, asOf }: { packages: PackageView[]; asOf: string }) {
  const swgrA = packages.find((p) => p.tag === "SWGR-A")!;
  const rows = [...packages]
    .sort((a, b) => (a.window.result.slack_days ?? 999) - (b.window.result.slack_days ?? 999))
    .map((p) => ({
      tag: p.tag,
      href: `/packages/${p.tag.toLowerCase()}`,
      slack: p.window.result.slack_days,
      latest: p.window.result.latest_release,
      note: p.window.result.latest_release ? `Release by ${shortDate(p.window.result.latest_release)}` : "Ask the supplier",
    }));
  const w = swgrA.window.result;
  const ros = w.ros_date ?? asOf.slice(0, 10);
  const lead = longestLead(w) ?? 0;
  const steps: MeterStep[] = [
    { label: "Required on site", detail: shortDate(ros), delta: daysBetween(asOf.slice(0, 10), ros) },
    { label: "Site buffer", detail: "receiving and setting", delta: -w.site_buffer_days },
    { label: "Transit", detail: "from the quote", delta: -(w.transit_days ?? 0) },
    { label: "Factory", detail: `${lead} weeks, longest quote`, delta: -lead * 7 },
    { label: "Latest safe release", detail: shortDate(w.latest_release!), delta: 0 },
  ];

  return (
    <section id="window" className="grain rails relative isolate bg-switchroom text-paper" aria-labelledby="window-title">
      <div className="relative z-10 mx-auto max-w-[1400px] px-5 py-24 md:px-10 md:py-32">
        {/* Two rows on wide screens: the argument beside the SWGR-A ruler, then the meter beside every package's slack. */}
        <div className="grid gap-12 lg:grid-cols-[minmax(0,28rem)_1fr] lg:gap-x-16 lg:gap-y-14">
          <div>
            <h2 id="window-title" className="type-display text-[clamp(2.2rem,4.2vw,4rem)]">Count back from the day it must be on site.</h2>
            <p className="mt-5 max-w-[46ch] type-lead text-[17px] leading-relaxed text-paper/60">
              Required-on-site date, minus site buffer, minus transit, minus the longest quoted lead time. Each input carries its source, and a policy default is labeled as an assumption. When a quote does not say what starts the clock, there is no date, only a question.
            </p>
          </div>
          <div className="lg:self-end">
            <p className="mb-5 text-[15px] text-paper/85">
              <span className="nameplate mr-2 h-6 px-2 text-[12px]">SWGR-A</span>
              Latest safe release {longDate(swgrA.window.result.latest_release!)}, {swgrA.window.result.slack_days} days from today.
            </p>
            <WindowRuler result={swgrA.window.result} asOf={asOf} />
          </div>
          <CountBackMeter steps={steps} />
          <div className="lg:self-center">
            <SlackChart rows={rows} />
          </div>
        </div>
      </div>
    </section>
  );
}

/* -------------------------------------------------------------- Hand-offs */

export function HandoffSection({ packages }: { packages: PackageView[] }) {
  const get = (t: string) => packages.find((p) => p.tag === t)!;
  const xfmr = get("XFMR-2");
  const swbd = get("SWBD-1");
  const swgrB = get("SWGR-B");
  // The quote line the engine cites for XFMR-2's lead time.
  const leadCite = xfmr.window.findings?.find((f) => f.rule === "lead_time")?.evidence?.find((e) => e.doc_id && e.page);
  const leadBox = leadCite?.bbox && leadCite.bbox.length === 4 ? (leadCite.bbox as [number, number, number, number]) : null;

  return (
    <section id="handoffs" data-theme="light" className="rails rails-ink relative bg-paper text-ink" aria-labelledby="handoffs-title">
      <div className="relative z-10 mx-auto max-w-[1400px] px-5 py-24 md:px-10 md:py-32">
        <h2 id="handoffs-title" className="type-display max-w-[18ch] text-[clamp(2.2rem,4.2vw,4rem)]">
          When the evidence runs out, it asks the right person.
        </h2>
        <p className="type-lead mt-5 max-w-[60ch] text-[17px] leading-relaxed text-[#57524a]">
          A wrong “ready” is the worst mistake a release tool can make. So nothing defaults to ready. Missing, unreadable or ambiguous evidence becomes a hand-off that names the role, the reason and the exact document that would settle it.
        </p>

        <div className="mt-16 divide-y divide-[#d9d1c0] border-y border-[#d9d1c0]">
          <HandoffRow
            pkg={xfmr}
            evidence={
              <DocumentPage
                doc={documents[leadCite?.doc_id ?? ""] as PdfDocument}
                page={leadCite?.page ?? 1}
                frame={[50, 179, 536, 349]}
                marks={leadBox ? [{ bbox: leadBox, tone: "warn" }] : []}
                aspect={0.36}
                fill={1}
              />
            }
            source={`${documents[leadCite?.doc_id ?? ""]?.file ?? "Quote"}, page ${leadCite?.page ?? 1}`}
          />
          <HandoffRow
            pkg={swbd}
            evidence={
              <div className="rounded-md bg-white p-5 text-[15px] leading-relaxed shadow-[0_1px_0_#d9d1c0]">
                <p className="text-[13px] text-[#7a7468]">From Bram Zielinski, Engineer of Record. 24 August 2026.</p>
                <p className="mt-2">
                  Sheet E-101 does not yet address comment 1 on 26 24 13-001 Rev A. <mark className="evidence-mark rounded-[2px] px-0.5 text-inherit">The comment remains open.</mark>
                </p>
              </div>
            }
            source="swbd-1-comment-1-2.eml"
          />
          <HandoffRow
            pkg={swgrB}
            evidence={
              <div className="rounded-md bg-white p-5 shadow-[0_1px_0_#d9d1c0]">
                <div className="grid grid-cols-5 gap-1.5" role="img" aria-label="Sections 1 and 2 released; sections 3 to 5 on hold">
                  {[1, 2, 3, 4, 5].map((n) => (
                    <div key={n} className="flex aspect-[3/5] flex-col justify-between rounded-[3px] border border-[#aaa190] bg-[#e8e1d2] p-1.5">
                      <span className="h-2 w-2 rounded-full" style={{ background: n <= 2 ? "#3fcf8e" : "#f0524f", boxShadow: `0 0 8px ${n <= 2 ? "#3fcf8e" : "#f0524f"}` }} />
                      <span className="type-index text-[12px] font-semibold text-[#57524a]">Sec {n}</span>
                    </div>
                  ))}
                </div>
                <p className="mt-3 text-[14px] leading-relaxed">
                  “You are authorized to release <mark className="evidence-mark rounded-[2px] px-0.5 text-inherit">sections 1-2 of SWGR-B</mark> to manufacture, effective December 1, 2026 through January 15, 2027.”
                </p>
              </div>
            }
            source="swgr-b-early-release-2.eml"
          />
        </div>
      </div>
    </section>
  );
}

function HandoffRow({ pkg, evidence, source }: { pkg: PackageView; evidence: React.ReactNode; source: string }) {
  const d = DECISION[pkg.readiness.status];
  const h = pkg.readiness.handoff;
  return (
    <article className="grid gap-8 py-12 lg:grid-cols-[14rem_minmax(0,1fr)_minmax(0,22rem)] lg:gap-12">
      <div>
        <Link href={`/packages/${pkg.tag.toLowerCase()}`} className="nameplate h-9 px-3 text-[16px]">
          {pkg.tag}
        </Link>
        <p className="mt-3 text-[15px] text-[#57524a]">{pkg.description}</p>
        <p className="mt-3 inline-flex items-center gap-2 text-[14px] font-semibold" style={{ color: d.color }}>
          <span className="lamp lamp-sm" style={{ "--lamp": d.lamp } as React.CSSProperties} aria-hidden />
          {d.label}
        </p>
      </div>
      <div>
        {evidence}
        <p className="mt-2 font-mono text-[12px] text-[#7a7468]">{source}</p>
      </div>
      {h && (
        <div className="text-[15px] leading-relaxed">
          <p className="text-[13px] text-[#7a7468]">Goes to</p>
          <p className="type-display text-[28px]">{ROLE_LABEL[h.role]}</p>
          <p className="mt-3 text-[#17150f]">{h.question ?? h.evidence_needed}</p>
          {h.due_date && <p className="mt-3 text-[13px] text-[#7a7468]">Needed by {longDate(h.due_date)}</p>}
        </div>
      )}
    </article>
  );
}

/* ------------------------------------------------------------------ Amber */

interface Step {
  tool: string;
  does: string;
}

/** The specialists in calling order. The middle three run side by side. */
const CHAIN: (Step | Step[])[] = [
  { tool: "ingest_documents", does: "Reads PDFs, scans, emails, spreadsheets and schedules into cited fields" },
  { tool: "resolve_controlling_records", does: "Finds the PO and submittal revisions that control" },
  [
    { tool: "match_configuration", does: "Compares every release-critical attribute" },
    { tool: "check_authority", does: "Checks each signer against the matrix and delegations" },
    { tool: "track_review_notes", does: "Tracks each review note to its closure" },
  ],
  { tool: "check_release_readiness", does: "Applies rules R1 to R10 and decides" },
  { tool: "compute_release_window", does: "Counts back from the required-on-site date" },
  { tool: "rank_release_priority", does: "Orders the portfolio by what to chase first" },
];

function StepText({ step }: { step: Step }) {
  return (
    <span className="min-w-0">
      <span className="block font-mono text-[13.5px] text-paper">{step.tool}</span>
      <span className="mt-0.5 block text-[14px] leading-snug text-paper/60">{step.does}</span>
    </span>
  );
}

/** A breaker on the bus: a small square node. The decision node is lit. */
function Node({ lit }: { lit?: boolean }) {
  return (
    <span
      aria-hidden
      className="relative z-10 mt-[5px] block h-[11px] w-[11px] rounded-[2px] border bg-[#11100d]"
      style={
        lit
          ? { borderColor: "#f0524f", background: "#f0524f", boxShadow: "0 0 0 3px rgb(240 82 79 / 0.18), 0 1px 10px rgb(240 82 79 / 0.7)" }
          : { borderColor: "#958e81" }
      }
    />
  );
}

/** The tool chain drawn like a one-line diagram: a vertical bus with a parallel feeder for tools 3 to 5. */
function ToolChain() {
  return (
    <ol className="relative mt-10" aria-label="Specialists in calling order">
      <span aria-hidden className="absolute bottom-[14px] left-[5px] top-[10px] w-px bg-gradient-to-b from-white/25 via-white/20 to-white/5" />
      {CHAIN.map((step) =>
        Array.isArray(step) ? (
          <li key="parallel" className="relative py-2 pl-[38px]">
            <span aria-hidden className="absolute bottom-[26px] left-[5px] top-[19px] w-[34px] rounded-r-md border border-l-0 border-white/20" />
            <p className="mb-1 pl-5 text-[12px] text-ansi61">These three run side by side.</p>
            <ol className="space-y-0">
              {step.map((s) => (
                <li key={s.tool} className="grid grid-cols-[11px_1fr] gap-4 py-2 -ml-[5px]">
                  <Node />
                  <StepText step={s} />
                </li>
              ))}
            </ol>
          </li>
        ) : (
          <li key={step.tool} className="grid grid-cols-[11px_1fr] gap-4 py-2.5">
            <Node lit={step.tool === "check_release_readiness"} />
            <StepText step={step} />
          </li>
        ),
      )}
    </ol>
  );
}

export function AmberSection({ packages }: { packages: PackageView[] }) {
  const swgrA = packages.find((p) => p.tag === "SWGR-A")!;
  const r5 = swgrA.readiness.findings?.find((f) => f.rule === "R5");
  const envelope = {
    schema: swgrA.readiness.schema,
    tool: swgrA.readiness.tool,
    as_of: swgrA.readiness.as_of,
    project_id: swgrA.readiness.project_id,
    package_id: swgrA.readiness.package_id,
    synthetic_data: swgrA.readiness.synthetic_data,
    status: swgrA.readiness.status,
    confidence: swgrA.readiness.confidence,
    confidence_basis: swgrA.readiness.confidence_basis,
    findings: r5 ? [{ ...r5, evidence: r5.evidence?.slice(0, 2).map((e) => ({ ...e, sha256: `${e.sha256?.slice(0, 12)}…` })) }] : [],
    handoff: { role: swgrA.readiness.handoff?.role, reason: swgrA.readiness.handoff?.reason, due_date: swgrA.readiness.handoff?.due_date },
  };

  return (
    <section id="amber" className="grain relative isolate bg-[#11100d] text-paper" aria-labelledby="amber-title">
      <div className="relative z-10 mx-auto max-w-[1400px] px-5 py-24 md:px-10 md:py-32">
        <div className="grid gap-14 lg:grid-cols-[minmax(0,30rem)_1fr]">
          <div>
            <h2 id="amber-title" className="type-display text-[clamp(2.2rem,4.2vw,4rem)]">Eight specialists Amber can call.</h2>
            <p className="mt-5 max-w-[48ch] type-lead text-[17px] leading-relaxed text-paper/60">
              Each specialist is an MCP tool. Amber can call one, or chain them. Every one returns the same <span className="font-mono text-[15px]">releasegate/1.0</span> envelope: a status, findings with evidence, a confidence built from that evidence, and a hand-off when a person must act.
            </p>
            <ToolChain />
          </div>
          {/* The envelope stays in view while the tool chain beside it is read. */}
          <div className="min-w-0 lg:sticky lg:top-28 lg:self-start">
            <div className="rounded-xl border border-white/10 bg-[#181612]">
              <div className="flex items-center justify-between border-b border-white/10 px-5 py-3 text-[13px] text-ansi61">
                <span className="font-mono">assess_package(project_id=&quot;ALPHA&quot;, package_id=&quot;SWGR-A&quot;, as_of=…, files=[…]).readiness</span>
              </div>
              <JsonBlock value={envelope} className="max-h-[560px] overflow-auto p-5" />
            </div>
            <p className="mt-3 text-[13px] text-ansi61">Trimmed for the page. Hashes shortened. Preview envelope for synthetic Project Alpha.</p>
          </div>
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------- Principles */

const PRINCIPLES = [
  { head: "The model reads. The code decides.", body: "Language models classify documents and extract fields. Rules, unit conversion, date arithmetic and ranking are deterministic code with tests." },
  { head: "Nothing defaults to ready.", body: "Missing, unreadable or ambiguous evidence gives “needs a person”, never “ready”. A false ready is tracked as the primary safety metric." },
  { head: "Every reason has a page.", body: "Each finding carries the document hash, the page, the region and the exact words. A value that is not in the source is dropped." },
];

export function Principles() {
  return (
    <section data-theme="light" className="rails rails-ink relative bg-paper text-ink" aria-label="How ReleaseGate decides">
      <div className="relative z-10 mx-auto max-w-[1400px] px-5 py-24 md:px-10 md:py-32">
        <div className="grid gap-y-14 md:grid-cols-3 md:gap-x-10">
          {PRINCIPLES.map((p) => (
            <div key={p.head} className="border-t border-ink pt-6">
              <h3 className="type-display text-[clamp(1.9rem,2.8vw,2.6rem)]">{p.head}</h3>
              <p className="mt-4 max-w-[38ch] text-[16px] leading-relaxed text-[#57524a]">{p.body}</p>
            </div>
          ))}
        </div>

        <div className="gate relative mt-28 grid overflow-hidden rounded-[20px] bg-switchroom text-paper shadow-[0_30px_60px_-30px_rgb(21_25_28/0.6)] md:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
          <div className="relative z-10 flex flex-col items-start justify-between gap-10 p-8 md:p-14">
            <h2 className="type-display max-w-[14ch] text-[clamp(2rem,4vw,3.6rem)]">See all six Alpha packages with their proof.</h2>
            <Link href="/board" className="gate-cta btn btn-signal btn-lg">
              Open the release board
              <ButtonArrow />
            </Link>
          </div>
          <BarrierGate />
        </div>
      </div>
    </section>
  );
}

/** A barrier gate drawn like the logo. It stays down until the button is armed, then lifts. */
function BarrierGate() {
  const stripes = [0, 1, 2, 3, 4, 5];
  return (
    <div aria-hidden className="relative min-h-[240px] md:min-h-0">
      <svg viewBox="0 0 440 300" className="absolute bottom-0 left-0 h-full max-h-[340px] w-full" preserveAspectRatio="xMinYMax meet">
        <defs>
          <filter id="lamp-glow" x="-200%" y="-200%" width="500%" height="500%">
            <feGaussianBlur stdDeviation="6" />
          </filter>
        </defs>
        <line x1="0" y1="290.5" x2="440" y2="290.5" stroke="rgb(255 255 255 / 0.14)" strokeDasharray="2 6" />
        <rect x="404" y="226" width="8" height="64" rx="2" fill="#2b2720" />
        <rect x="398" y="222" width="20" height="8" rx="2" fill="#3a352c" />
        <g className="gate-arm">
          <rect x="52" y="212" width="370" height="16" rx="8" fill="#f3eee3" />
          {stripes.map((i) => (
            <rect key={i} x={118 + i * 50} y="212" width="24" height="16" fill="#f0524f" />
          ))}
          <rect x="52" y="212" width="370" height="16" rx="8" fill="none" stroke="rgb(0 0 0 / 0.25)" />
        </g>
        <rect x="26" y="208" width="68" height="82" rx="12" fill="#2b2720" stroke="#4a443a" />
        <circle cx="60" cy="220" r="11" fill="#4a443a" />
        <circle cx="60" cy="252" r="10" fill="#11100d" />
        <g>
          <circle cx="60" cy="252" r="13" fill="#f0524f" opacity="0.55" filter="url(#lamp-glow)" />
          <circle cx="60" cy="252" r="7" fill="#f0524f" />
        </g>
        <g className="gate-lamp-go">
          <circle cx="60" cy="252" r="14" fill="#3fcf8e" opacity="0.6" filter="url(#lamp-glow)" />
          <circle cx="60" cy="252" r="7" fill="#3fcf8e" />
        </g>
        <circle cx="57.5" cy="249.5" r="2" fill="#fff" opacity="0.7" />
      </svg>
    </div>
  );
}

export function Footer() {
  return (
    <footer className="bg-[#11100d] text-paper/60">
      <div className="mx-auto grid max-w-[1400px] gap-10 px-5 py-14 md:grid-cols-[1fr_auto] md:px-10">
        <div className="max-w-[62ch] space-y-3 text-[14px] leading-relaxed">
          <Brand tone="light" />
          <p>
            Synthetic data. Project Alpha and its companies, people and documents are fictional, generated for evaluation.
          </p>
          <p>Built for Track 03 of the Kaya AI Grand Challenge, Edition 2.</p>
        </div>
        <ul className="flex gap-6 text-[14px] md:flex-col md:gap-2 md:text-right">
          <li><Link className="link-quiet" href="/board">Release board</Link></li>
          <li><Link className="link-quiet" href="/review">Review queue</Link></li>
          <li><Link className="link-quiet" href="/policy">Policy</Link></li>
          <li><a className="link-quiet" href="https://github.com/PDGamerSG/releasegate">GitHub</a></li>
        </ul>
      </div>
      <div className="mx-auto max-w-[1400px] overflow-hidden px-5 md:px-10" aria-hidden>
        <p className="type-display translate-y-[0.18em] select-none whitespace-nowrap text-[clamp(4rem,15.5vw,14.5rem)] leading-none text-paper/[0.07]">
          ReleaseGate
        </p>
      </div>
    </footer>
  );
}
