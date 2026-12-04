"use client";

/*
 * A panel meter that counts back from the required-on-site date to the days left to release.
 * The seven-segment digits are adapted from the "Segmented LCD Number Ticker" component by
 * shadcnspace on 21st.dev; the stepping, colors and layout are this project's.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { cn } from "@/lib/format";

// Bit i lights segment i: top, upper right, lower right, bottom, lower left, upper left, middle.
const DIGIT_SEGMENTS = [63, 6, 91, 79, 102, 109, 125, 7, 127, 111];
const MINUS = 64;
const SEGMENT_PATHS = ["M2.5 1h7", "M11 2.5v6.5", "M11 12v6.5", "M2.5 20h7", "M1 12v6.5", "M1 2.5v6.5", "M2.5 10.5h7"];

function Digit({ mask }: { mask: number }) {
  return (
    <svg viewBox="0 0 12 21" className="h-[64px] w-[38px]" aria-hidden>
      {SEGMENT_PATHS.map((d, i) => (
        <path key={i} d={d} fill="none" strokeLinecap="round" strokeWidth="1.7" data-on={((mask >> i) & 1) === 1} />
      ))}
    </svg>
  );
}

/** Three digit places, unlit where the number is shorter, with a minus sign for late packages. */
function masks(value: number): number[] {
  const n = Math.round(value);
  const text = String(Math.abs(n));
  const digits = text.split("").map((c) => DIGIT_SEGMENTS[Number(c)]);
  const signed = n < 0 ? [MINUS, ...digits] : digits;
  return [...Array(Math.max(0, 3 - signed.length)).fill(0), ...signed];
}

export interface MeterStep {
  label: string;
  detail: string;
  /** Days added at this step; the first step sets the starting value. */
  delta: number;
}

const STEP_MS = 850;

export function CountBackMeter({ steps, unit = "days" }: { steps: MeterStep[]; unit?: string }) {
  const totals = useMemo(() => steps.reduce<number[]>((acc, s, i) => [...acc, i === 0 ? s.delta : acc[i - 1] + s.delta], []), [steps]);
  const final = totals[totals.length - 1];
  const root = useRef<HTMLDivElement>(null);
  const [value, setValue] = useState(final);
  const [step, setStep] = useState(steps.length - 1);
  const [run, setRun] = useState(0);

  useEffect(() => {
    const el = root.current;
    if (!el || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    let timer = 0;

    const play = () => {
      let i = 0;
      const next = () => {
        setStep(i);
        const from = i === 0 ? 0 : totals[i - 1];
        const to = totals[i];
        const start = performance.now();
        const tick = (now: number) => {
          const t = Math.min((now - start) / (STEP_MS * 0.7), 1);
          setValue(from + (to - from) * (1 - Math.pow(1 - t, 3)));
          if (t < 1) frame = requestAnimationFrame(tick);
          else if (++i < steps.length) timer = window.setTimeout(next, STEP_MS * 0.3);
        };
        frame = requestAnimationFrame(tick);
      };
      next();
    };

    const io = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        io.disconnect();
        play();
      },
      { threshold: 0.6 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      cancelAnimationFrame(frame);
      clearTimeout(timer);
    };
    // run changes when the replay button is pressed.
  }, [run, steps.length, totals]);

  return (
    <div ref={root} className="rounded-2xl border border-white/10 bg-[#1a1e21] p-5 shadow-[0_20px_40px_-24px_rgb(0_0_0/0.8)]">
      <div className="flex items-end gap-4">
        <div className="lcd" role="img" aria-label={`${final} ${unit}`}>
          {masks(value).map((m, i) => (
            <Digit key={i} mask={m} />
          ))}
        </div>
        <div className="pb-1">
          <p className="text-[15px] font-medium text-paper">{unit}</p>
          <p className="text-[13px] text-ansi61">{step === steps.length - 1 ? "left to release" : "to required on site"}</p>
        </div>
      </div>

      <ol className="mt-5 space-y-px text-[14px]">
        {steps.map((s, i) => (
          <li
            key={s.label}
            className={cn(
              "grid grid-cols-[1fr_auto] items-baseline gap-4 rounded-md px-2.5 py-1.5 transition-colors duration-300",
              i === step ? "bg-white/[0.06] text-paper" : i < step ? "text-paper/70" : "text-paper/35",
              i === steps.length - 1 && "mt-1 border-t border-white/10 pt-2.5",
            )}
          >
            <span>
              {s.label}
              <span className="ml-2 text-[12.5px] text-ansi61">{s.detail}</span>
            </span>
            <span className="font-mono tabular">{i === 0 || i === steps.length - 1 ? totals[i] : `−${Math.abs(s.delta)}`}</span>
          </li>
        ))}
      </ol>

      <button
        type="button"
        onClick={() => {
          setValue(0);
          setStep(0);
          setRun((r) => r + 1);
        }}
        className="mt-4 inline-flex h-8 items-center gap-2 rounded-full px-3 text-[13px] text-paper/70 transition-colors hover:bg-white/[0.06] hover:text-paper"
      >
        <svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M2.5 8a5.5 5.5 0 1 0 1.7-3.97" />
          <path d="M2.5 2.5v3.25h3.25" />
        </svg>
        Count back again
      </button>
    </div>
  );
}
