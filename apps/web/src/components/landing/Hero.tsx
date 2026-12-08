"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { ButtonArrow } from "@/components/ui/ButtonArrow";
import { gsap, ScrollTrigger, SplitText, useGSAP, prefersReducedMotion } from "@/components/motion/gsap";
import type { PackageView } from "@/lib/releasegate/view";
import { DECISION, ROLE_LABEL } from "@/lib/status";

const LineupScene = dynamic(() => import("./LineupScene"), { ssr: false });

function hasWebGL(): boolean {
  try {
    const c = document.createElement("canvas");
    return Boolean(c.getContext("webgl2") ?? c.getContext("webgl"));
  } catch {
    return false;
  }
}

/** The facts under the stage, all read from the engine's SWGR-A envelopes. */
function useFacts(pkg: PackageView) {
  const mismatch = pkg.config.find((c) => c.critical && (c.state === "mismatch" || c.state === "changed_after_approval"));
  return {
    mismatch,
    handoff: pkg.readiness.handoffs?.[0],
    decision: DECISION[pkg.readiness.status],
    daysLeft: pkg.window.result.slack_days,
  };
}

export function Hero({ pkg }: { pkg: PackageView }) {
  const root = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const progress = useRef(0);
  const callout = useRef<HTMLDivElement>(null);
  const [canRender, setCanRender] = useState(false);
  const [reduced, setReduced] = useState(false);
  const [active, setActive] = useState(true);
  const [ready, setReady] = useState(false);
  const [shift, setShift] = useState(0);
  const onReady = useCallback(() => setReady(true), []);
  const facts = useFacts(pkg);

  const placeCallout = useCallback((x: number, y: number, baseY: number, visible: boolean) => {
    const el = callout.current;
    if (!el) return;
    el.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`;
    el.style.setProperty("--leader", `${Math.max(24, baseY - y).toFixed(1)}px`);
    el.dataset.on = visible ? "true" : "false";
  }, []);

  useEffect(() => {
    // Feature checks run after hydration so server and client markup match.
    /* eslint-disable react-hooks/set-state-in-effect */
    setCanRender(hasWebGL());
    setReduced(prefersReducedMotion());
    /* eslint-enable react-hooks/set-state-in-effect */
    // On wide screens the lineup sits to the right of the copy.
    const wide = window.matchMedia("(min-width: 1024px)");
    const onWide = () => setShift(wide.matches ? 0.215 : 0);
    onWide();
    wide.addEventListener("change", onWide);
    const io = new IntersectionObserver(([entry]) => setActive(entry.isIntersecting), { threshold: 0 });
    if (stage.current) io.observe(stage.current);
    return () => {
      io.disconnect();
      wide.removeEventListener("change", onWide);
    };
  }, []);

  useGSAP(
    () => {
      // The camera moves in on the main section as the hero scrolls away.
      ScrollTrigger.create({
        trigger: root.current,
        start: "top top",
        end: "bottom top",
        scrub: true,
        onUpdate: (self) => {
          progress.current = self.progress;
        },
      });

      if (prefersReducedMotion()) return;

      // No line masks: they clip the descenders of a tightly set headline.
      const title = SplitText.create("[data-hero-title]", { type: "lines" });
      gsap
        .timeline({ defaults: { ease: "expo.out" } })
        .from(title.lines, { autoAlpha: 0, yPercent: 30, duration: 1.1, stagger: 0.08 }, 0.1)
        .from("[data-hero-fade]", { autoAlpha: 0, y: 12, duration: 0.8, stagger: 0.07 }, 0.4)
        .eventCallback("onComplete", () => title.revert());

      gsap.from("[data-hero-step]", {
        autoAlpha: 0,
        y: 16,
        duration: 0.8,
        stagger: 0.1,
        ease: "expo.out",
        scrollTrigger: { trigger: "[data-hero-steps]", start: "top 85%" },
      });
    },
    { scope: root },
  );

  return (
    <section ref={root} className="relative isolate overflow-hidden bg-switchroom text-paper">
      <div className="relative lg:min-h-[100svh]">
        {/* The lineup. Full-bleed behind the copy on wide screens, a stage above it on narrow ones. */}
        <div ref={stage} className="relative h-[54svh] min-h-[320px] lg:absolute lg:inset-0 lg:h-auto">
          <div className={`absolute inset-0 transition-opacity duration-[1400ms] ease-gate ${ready ? "opacity-100" : "opacity-0"}`}>
            {canRender && (
              <LineupScene progress={progress} reduced={reduced} active={active} placeCallout={placeCallout} shift={shift} onReady={onReady} />
            )}
          </div>
          <div ref={callout} data-on="false" className="lineup-callout pointer-events-none absolute left-0 top-0 max-lg:hidden" aria-hidden>
            <span className="lineup-callout-line" />
            <span className="lineup-callout-text">
              <span className="lineup-callout-title">Main breaker 52-M</span>
              <span>
                Approved Rev B <b>3200AF</b>
              </span>
              <span>
                PO Rev 3 <b className="text-[#ff8a87]">4000AF</b>
              </span>
            </span>
          </div>
          {/* Blend the stage into the copy below it on narrow screens. */}
          <div className="pointer-events-none absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-switchroom to-transparent lg:hidden" />
        </div>
        {/* Keep the copy readable where it sits over the scene. */}
        <div className="pointer-events-none absolute inset-y-0 left-0 hidden w-[56%] bg-gradient-to-r from-switchroom via-switchroom/80 to-transparent lg:block" />
        <div className="pointer-events-none absolute inset-x-0 bottom-0 hidden h-40 bg-gradient-to-t from-switchroom to-transparent lg:block" />

        {/* What it is, who it is for, what to do next, and the answer for one package. */}
        <div className="relative z-10 mx-auto -mt-10 flex max-w-[1400px] flex-col px-5 pb-6 md:px-10 lg:mt-0 lg:min-h-[100svh] lg:justify-center lg:pb-16 lg:pt-28">
          <div className="max-w-[38rem] lg:max-w-[44%]">
            <h1 data-hero-title className="type-display text-[clamp(2.4rem,4.4vw,4rem)]">
              Catch the wrong equipment order before the factory builds it.
            </h1>
            <p data-hero-fade className="type-lead mt-6 max-w-[32rem] text-[clamp(1.05rem,1.25vw,1.15rem)] leading-[1.55] text-paper/65">
              ReleaseGate checks purchase orders against approved drawings and tells you what can go to the factory today.
            </p>
            <div className="mt-8 flex flex-wrap gap-2.5">
              <Link data-hero-fade href="/try" className="btn btn-primary btn-lg">
                Try it on a sample package
                <ButtonArrow />
              </Link>
              <Link data-hero-fade href="/board" className="btn btn-secondary btn-lg">
                Open the release board
              </Link>
            </div>

            {/* The answer for the package on the right, read from its envelopes. */}
            <div data-hero-fade className="mt-10 max-w-[30rem] rounded-xl border border-white/10 bg-switchroom/60 p-4 backdrop-blur-md md:p-5">
              <div className="flex items-center justify-between gap-4 text-[13px] text-ansi61">
                <span className="font-mono text-paper">{pkg.tag}</span>
                <span className="shrink-0">Synthetic</span>
              </div>
              <p className="mt-3 flex items-center gap-2.5 text-[17px] font-medium tracking-[-0.01em]">
                <span className="h-2 w-2 rounded-full" style={{ background: facts.decision.lamp, boxShadow: `0 0 10px ${facts.decision.lamp}` }} aria-hidden />
                {facts.decision.label}
              </p>
              {facts.mismatch && (
                <p className="mt-1.5 text-[14px] text-paper/70">
                  PO {facts.mismatch.po.value}, approved {facts.mismatch.submittal.value}
                </p>
              )}
              <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 border-t border-white/10 pt-3 text-[13px] text-ansi61">
                {facts.handoff && <span className="text-paper">{ROLE_LABEL[facts.handoff.role]}</span>}
                {facts.daysLeft !== null && <span>{facts.daysLeft} days left</span>}
                <Link href={`/packages/${pkg.tag.toLowerCase()}`} className="link-quiet ml-auto text-paper/80 hover:text-paper">
                  See the proof
                </Link>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* How it works, in three plain steps. */}
      <div className="relative z-10 mx-auto max-w-[1400px] px-5 pb-16 pt-12 md:px-10 md:pb-20 lg:pt-4">
        <ol data-hero-steps className="grid gap-x-10 gap-y-8 border-t border-white/10 pt-10 md:grid-cols-3">
          <Step n="01" title="Reads">
            POs, drawings and sign-offs.
          </Step>
          <Step n="02" title="Checks">
            Ten release rules, in code.
          </Step>
          <Step n="03" title="Decides">
            Who must act, and by when.
          </Step>
        </ol>

      </div>
    </section>
  );
}

function Step({ n, title, children }: { n: string; title: string; children: React.ReactNode }) {
  return (
    <li data-hero-step>
      <p className="font-mono text-[12px] text-ansi61">{n}</p>
      <h2 className="mt-2 text-[17px] font-medium tracking-[-0.015em]">{title}</h2>
      <p className="mt-1.5 text-[14.5px] text-paper/60">{children}</p>
    </li>
  );
}
