"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { gsap, ScrollTrigger, SplitText, useGSAP, prefersReducedMotion } from "@/components/motion/gsap";

const LineupScene = dynamic(() => import("./LineupScene"), { ssr: false });

function hasWebGL(): boolean {
  try {
    const c = document.createElement("canvas");
    return Boolean(c.getContext("webgl2") ?? c.getContext("webgl"));
  } catch {
    return false;
  }
}

export function Hero() {
  const root = useRef<HTMLElement>(null);
  const progress = useRef(0);
  const callout = useRef<HTMLDivElement>(null);
  const [canRender, setCanRender] = useState(false);
  const [reduced, setReduced] = useState(false);
  const [active, setActive] = useState(true);
  const [ready, setReady] = useState(false);
  const [shift, setShift] = useState(0);
  const onReady = useCallback(() => setReady(true), []);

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
    if (root.current) io.observe(root.current);
    return () => {
      io.disconnect();
      wide.removeEventListener("change", onWide);
    };
  }, []);

  useGSAP(
    () => {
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

      const question = SplitText.create("[data-hero-question]", { type: "lines", mask: "lines" });
      const answer = SplitText.create("[data-hero-answer]", { type: "lines", mask: "lines" });
      const tl = gsap.timeline({ defaults: { ease: "expo.out" } });
      tl.from(question.lines, { yPercent: 110, duration: 1.2, stagger: 0.08 }, 0.15)
        .from("[data-hero-meta]", { autoAlpha: 0, duration: 0.8 }, 0.5)
        .from(answer.lines, { yPercent: 110, duration: 1, stagger: 0.07 }, 3.0)
        .from("[data-hero-cite]", { autoAlpha: 0, y: 8, duration: 0.6, stagger: 0.08 }, 3.4)
        .from("[data-hero-cta]", { autoAlpha: 0, y: 10, duration: 0.7, stagger: 0.08 }, 3.6)
        // Give the text back its natural line breaks so it reflows on resize.
        .eventCallback("onComplete", () => {
          question.revert();
          answer.revert();
        });

      gsap.to("[data-hero-copy]", {
        yPercent: -18,
        autoAlpha: 0.15,
        ease: "none",
        scrollTrigger: { trigger: root.current, start: "top top", end: "bottom top", scrub: true },
      });
    },
    { scope: root },
  );

  return (
    <section ref={root} className="relative isolate overflow-hidden bg-[#14171a] text-paper lg:min-h-[100svh]">
      {/* The scene. Full-bleed behind the copy on wide screens, a stage above it on narrow ones. */}
      <div className="relative h-[58svh] min-h-[340px] lg:absolute lg:inset-0 lg:h-auto">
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
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-[#14171a] to-transparent lg:hidden" />
      </div>
      {/* Keep the copy readable where it sits over the scene. */}
      <div className="pointer-events-none absolute inset-y-0 left-0 hidden w-[58%] bg-gradient-to-r from-[#14171a] via-[#14171a]/75 to-transparent lg:block" />
      <div className="pointer-events-none absolute inset-x-0 bottom-0 hidden h-40 bg-gradient-to-t from-switchroom to-transparent lg:block" />

      <div data-hero-copy className="relative mx-auto flex max-w-[1400px] flex-col px-5 pb-16 md:px-10 lg:min-h-[100svh] lg:justify-end lg:pb-24 lg:pt-28">
        <div className="max-w-[40rem] lg:max-w-[42%]">
          <p data-hero-meta className="mb-5 text-[14px] text-ansi61">
            Project Alpha, a synthetic 96 MW campus. Board as of 7 December 2026.
          </p>
          <h1 data-hero-question className="type-display text-[clamp(2.5rem,4.3vw,4.15rem)]">
            Can <span className="whitespace-nowrap">SWGR-A</span> go to the factory today?
          </h1>
          <p data-hero-answer className="mt-7 max-w-[30rem] text-[clamp(1.05rem,1.35vw,1.25rem)] leading-[1.5] text-paper/85">
            <strong className="font-semibold text-[#ff8a87]">No.</strong> PO Rev 3 raised the main bus and main breaker to 4000&nbsp;A after Rev&nbsp;B of the drawings was approved at 3200&nbsp;A. The Engineer of Record must approve a resubmittal, and the release window closes in 9&nbsp;days.
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            <CiteChip href="/packages/swgr-a?evidence=po-alpha-1001-r3:1" label="PO-ALPHA-1001 Rev 3" where="page 1" />
            <CiteChip href="/packages/swgr-a?evidence=sub-262300-003-rb:2" label="26 23 00-003 Rev B" where="page 2" />
          </div>
          <div className="mt-9 flex flex-wrap gap-3">
            <Link
              data-hero-cta
              href="/board"
              className="inline-flex h-12 items-center rounded-full bg-paper px-6 text-[15px] font-semibold text-switchroom transition-colors hover:bg-white"
            >
              Open the release board
            </Link>
            <a
              data-hero-cta
              href="#proof"
              className="inline-flex h-12 items-center rounded-full border border-white/20 bg-white/[0.03] px-6 text-[15px] font-medium text-paper backdrop-blur-sm transition-colors hover:border-white/55"
            >
              See how it decided
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}

function CiteChip({ href, label, where }: { href: string; label: string; where: string }) {
  return (
    <Link
      data-hero-cite
      href={href}
      className="inline-flex items-center gap-2 rounded-md border border-white/15 bg-white/[0.04] px-2.5 py-1.5 text-[13px] text-paper/85 backdrop-blur-sm transition-colors hover:border-[#7d8cff] hover:text-white"
    >
      <svg width="11" height="13" viewBox="0 0 11 13" aria-hidden className="text-ansi61">
        <path d="M1 .5h6l3.5 3.5v8.5H1z" fill="none" stroke="currentColor" />
        <path d="M3 7h5M3 9.5h5" stroke="#ffd640" strokeWidth="1.4" />
      </svg>
      <span className="font-mono text-[12px]">{label}</span>
      <span className="text-ansi61">{where}</span>
    </Link>
  );
}
