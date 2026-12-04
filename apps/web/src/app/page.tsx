import { SmoothScroll } from "@/components/motion/SmoothScroll";
import { LandingNav } from "@/components/landing/LandingNav";
import { Hero } from "@/components/landing/Hero";
import { FlapBoard } from "@/components/landing/FlapBoard";
import { ProofSequence } from "@/components/landing/ProofSequence";
import { AmberSection, Footer, HandoffSection, Principles, WindowSection } from "@/components/landing/Sections";
import { alpha, byPriority, getPackage } from "@/preview/alpha";
import { DECISION, DECISION_ORDER } from "@/lib/status";

export default function Home() {
  const ranked = byPriority();
  const counts = DECISION_ORDER.map((d) => ({ d, n: alpha.packages.filter((p) => p.readiness.status === d).length }));

  // The overview is always the switch room, whatever theme the app is set to.
  return (
    <div data-theme="dark" className="bg-switchroom text-paper">
      <SmoothScroll />
      <LandingNav />
      <main>
        <Hero />

        <section id="board" className="bg-switchroom text-paper" aria-labelledby="board-title">
          <div className="mx-auto max-w-[1400px] px-5 pb-24 pt-20 md:px-10 md:pb-32">
            <div className="mb-10 flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
              <div>
                <h2 id="board-title" className="type-display text-[clamp(2.2rem,4.2vw,4rem)]">This morning&apos;s board.</h2>
                <p className="mt-4 max-w-[52ch] text-[17px] leading-relaxed text-paper/75">
                  Six long-lead packages on Project Alpha, ranked by what to chase first: blocked work before questions, questions before partial releases, and the tightest windows first.
                </p>
              </div>
              <dl className="flex gap-6">
                {counts.map(({ d, n }) => (
                  <div key={d}>
                    <dt className="text-[13px] text-ansi61">{DECISION[d].label}</dt>
                    <dd className="type-display mt-1 text-[2.4rem] tabular" style={{ color: DECISION[d].lamp }}>{n}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <FlapBoard packages={ranked} />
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
