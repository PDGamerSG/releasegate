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

  const placeCallout = useCallback((x: number, y: number, visible: boolean) => {
    const el = callout.current;
    if (!el) return;
    el.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`;
    el.dataset.on = visible ? "true" : "false";
  }, []);

  useEffect(() => {
    // Feature checks run after hydration so server and client markup match.
    /* eslint-disable react-hooks/set-state-in-effect */
    setCanRender(hasWebGL());
    setReduced(prefersReducedMotion());
    /* eslint-enable react-hooks/set-state-in-effect */
    const el = root.current;
    if (!el) return;
    const io = new IntersectionObserver(([entry]) => setActive(entry.isIntersecting), { threshold: 0 });
    io.observe(el);
    return () => io.disconnect();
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
    <section ref={root} className="relative isolate min-h-[100svh] overflow-hidden bg-switchroom text-paper">
      <div className="absolute inset-0 -z-10" style={{ background: "radial-gradient(120% 80% at 70% 35%, #2a3036 0%, #1c2024 55%, #15181b 100%)" }} />
      <div className="absolute inset-0 -z-10">{canRender && <LineupScene progress={progress} reduced={reduced} active={active} placeCallout={placeCallout} />}
        <div ref={callout} data-on="false" className="lineup-callout pointer-events-none absolute left-0 top-0 max-md:hidden" aria-hidden>
          <span className="lineup-callout-line" />
          <span className="lineup-callout-text">
            Main breaker, section 1
            <b>4000AF on PO Rev 3</b>
            <b>3200AF on approved Rev B</b>
          </span>
        </div>
      </div>
      {/* Keep the copy readable over the scene on narrow screens. */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 -z-0 h-[70%] bg-gradient-to-t from-switchroom via-switchroom/80 to-transparent md:h-[55%] md:via-switchroom/40" />

      <div data-hero-copy className="relative mx-auto flex min-h-[100svh] max-w-[1400px] flex-col justify-end px-5 pb-14 pt-28 md:px-10 md:pb-20">
        <p data-hero-meta className="mb-6 text-sm text-ansi61">
          Project Alpha, a synthetic 96 MW campus. Board as of 7 December 2026.
        </p>
        <h1 data-hero-question className="type-display max-w-[13ch] text-[clamp(2.7rem,6.6vw,6.6rem)]">
          Can SWGR-A go to the factory today?
        </h1>

        <div className="mt-8 grid max-w-[1100px] gap-6 md:grid-cols-[minmax(0,34rem)_1fr] md:items-end">
          <div>
            <p data-hero-answer className="text-[clamp(1.05rem,1.5vw,1.3rem)] leading-[1.45] text-paper/90">
              <strong className="font-semibold text-[#ff8a87]">No.</strong> PO Rev 3 raised the main bus and main breaker to 4000&nbsp;A after Rev&nbsp;B of the drawings was approved at 3200&nbsp;A. The Engineer of Record must approve a resubmittal, and the release window closes in 9&nbsp;days.
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <CiteChip href="/packages/swgr-a?evidence=po-alpha-1001-r3:1" label="PO-ALPHA-1001 Rev 3" where="page 1" />
              <CiteChip href="/packages/swgr-a?evidence=sub-262300-003-rb:2" label="26 23 00-003 Rev B" where="page 2" />
            </div>
          </div>
          <div className="flex flex-wrap gap-3 md:justify-end">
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
              className="inline-flex h-12 items-center rounded-full border border-white/25 px-6 text-[15px] font-medium text-paper transition-colors hover:border-white/60"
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
