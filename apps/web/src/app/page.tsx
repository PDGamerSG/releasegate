import { SmoothScroll } from "@/components/motion/SmoothScroll";
import { LandingNav } from "@/components/landing/LandingNav";
import { Hero } from "@/components/landing/Hero";
import { ReleaseLedger } from "@/components/landing/ReleaseLedger";
import { ProofSequence } from "@/components/landing/ProofSequence";
import { AmberSection, Footer, HandoffSection, Principles, WindowSection } from "@/components/landing/Sections";
import { alpha, byPriority, getPackage } from "@/preview/alpha";
import { DECISION, DECISION_ORDER } from "@/lib/status";
import { longDate } from "@/lib/format";

export default function Home() {
  const ranked = byPriority();
  const counts = DECISION_ORDER.map((d) => ({ d, n: alpha.packages.filter((p) => p.readiness.status === d).length }));

  // The overview opens in the switch room, whatever theme the app is set to; paper sections set their own.
  return (
    <div data-theme="dark" className="bg-switchroom text-paper">
      <SmoothScroll />
      <LandingNav />
      <main>
        <Hero pkg={getPackage("SWGR-A")!} />

        <section id="board" data-theme="light" className="rails rails-ink bg-paper text-ink" aria-labelledby="board-title">
          <div className="relative z-10 mx-auto max-w-[1400px] px-5 pb-24 pt-24 md:px-10 md:pb-36 md:pt-32">
            <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,34rem)] lg:items-end">
              <div>
                <h2 id="board-title" className="type-display text-[clamp(3rem,7vw,6.5rem)]">
                  This morning&apos;s board.
                </h2>
                <p className="type-lead mt-6 max-w-[46ch] text-[18px] leading-relaxed text-ink/70">
                  Six long-lead packages on Project Alpha, ranked by what must move first. Each decision is stamped only after every rule has its page.
                </p>
              </div>
              <dl className="grid grid-cols-4 border-l border-ink/15">
                {counts.map(({ d, n }) => (
                  <div key={d} className="border-r border-ink/15 px-4 pb-1">
                    <dt className="text-[13px] leading-tight text-ink/60">{DECISION[d].label}</dt>
                    <dd className="type-figure mt-3 text-[clamp(3rem,5vw,4.5rem)]" style={{ color: n > 0 ? DECISION[d].color : undefined }}>
                      {n}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>

            <p className="mb-4 mt-20 flex flex-wrap justify-between gap-2 text-[13px] text-ink/55">
              <span>Project Alpha, synthetic data</span>
              <span>As of {longDate(alpha.as_of)}</span>
            </p>
            <ReleaseLedger packages={ranked} />
          </div>
        </section>

        <ProofSequence pkg={getPackage("SWGR-A")!} />
        <WindowSection packages={alpha.packages} asOf={alpha.as_of} />
        <HandoffSection packages={alpha.packages} />
        <AmberSection packages={alpha.packages} />
        <Principles />
      </main>
      <Footer />
    </div>
  );
}
