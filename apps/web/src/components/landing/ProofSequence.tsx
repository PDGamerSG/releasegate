"use client";

import { useRef, useState } from "react";
import { ScrollTrigger, useGSAP, gsap } from "@/components/motion/gsap";
import { DocumentPage, type Box, type Mark } from "@/components/ui/DocumentPage";
import { RULES, type PackageView, type PdfDocument } from "@/lib/releasegate/view";
import { documents } from "@/preview/documents";
import { RULE_STATUS } from "@/lib/status";
import { cn } from "@/lib/format";

interface Step {
  upTo: number; // index into RULES that is resolved by the end of this step
  doc: string;
  page: number;
  frame: Box;
  marks: Mark[];
  caption: string;
}

const STEPS: Step[] = [
  {
    upTo: 0,
    doc: "doc_a15bd2d8c1befb3afc548c5d",
    page: 1,
    frame: [334, 10, 612, 194],
    marks: [
      { bbox: [500, 79, 555, 94], label: "R1" },
      { bbox: [424, 127, 459, 139] },
    ],
    caption: "PO Rev 3 is the latest revision, and it is executed. It controls.",
  },
  {
    upTo: 3,
    doc: "doc_57e1507e61fc984da4ba1472",
    page: 1,
    frame: [486, 34, 758, 226],
    marks: [
      { bbox: [506, 71, 607, 82], label: "R3" },
      { bbox: [506, 123, 594, 132] },
      { bbox: [506, 152, 614, 161], label: "R2" },
    ],
    caption: "Rev B of the drawings is stamped No Exceptions Taken by the Engineer of Record.",
  },
  {
    upTo: 4,
    doc: "doc_a15bd2d8c1befb3afc548c5d",
    page: 1,
    frame: [44, 470, 330, 656],
    marks: [
      { bbox: [54, 558, 247, 569], tone: "fail", label: "R5" },
      { bbox: [54, 591, 250, 603], tone: "fail" },
      { bbox: [54, 608, 250, 619], tone: "fail" },
    ],
    caption: "But PO Rev 3, issued on 19 October, orders a 4000 A main bus and a 4000AF/4000AT main breaker.",
  },
  {
    upTo: 4,
    doc: "doc_57e1507e61fc984da4ba1472",
    page: 2,
    frame: [30, 40, 394, 270],
    marks: [
      { bbox: [43, 131, 207, 142], tone: "fail", label: "R5" },
      { bbox: [43, 164, 210, 176], tone: "fail" },
      { bbox: [43, 181, 210, 192], tone: "fail" },
    ],
    caption: "The drawings approved on 14 August show 3200 A. The approval does not cover what was ordered.",
  },
  {
    upTo: 9,
    doc: "doc_57e1507e61fc984da4ba1472",
    page: 2,
    frame: [0, 0, 792, 612],
    marks: [{ bbox: [43, 131, 207, 142], tone: "fail" }],
    caption: "Every other rule passes with evidence. One failure is enough: hold the release and send it to the Engineer of Record.",
  },
];

export function ProofSequence({ pkg }: { pkg: PackageView }) {
  const root = useRef<HTMLElement>(null);
  const [step, setStep] = useState(STEPS.length - 1);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(min-width: 960px) and (prefers-reduced-motion: no-preference)", () => {
        setStep(0);
        const st = ScrollTrigger.create({
          trigger: root.current,
          start: "top top",
          end: () => `+=${window.innerHeight * 3.2}`,
          pin: true,
          scrub: true,
          onUpdate: (self) => setStep(Math.min(STEPS.length - 1, Math.floor(self.progress * STEPS.length * 0.999))),
        });
        return () => {
          st.kill();
          setStep(STEPS.length - 1);
        };
      });
      return () => mm.revert();
    },
    { scope: root },
  );

  const s = STEPS[step];
  const doc = documents[s.doc] as PdfDocument;
  const findingsByRule = new Map<string, NonNullable<PackageView["readiness"]["findings"]>>();
  for (const f of pkg.readiness.findings ?? []) {
    findingsByRule.set(f.rule, [...(findingsByRule.get(f.rule) ?? []), f]);
  }
  const done = step === STEPS.length - 1;

  return (
    <section ref={root} id="proof" className="relative bg-paper text-[#17150f]" aria-labelledby="proof-title">
      <div className="mx-auto grid min-h-[100svh] max-w-[1400px] gap-10 px-5 py-20 md:px-10 lg:grid-cols-[minmax(0,30rem)_1fr] lg:items-center lg:gap-16 lg:pb-8 lg:pt-24">
        <div>
          <h2 id="proof-title" className="type-display text-[clamp(2rem,3.3vw,3.3rem)]">
            Ten rules. One answer you can check.
          </h2>
          <p className="mt-4 max-w-[46ch] text-[16px] leading-relaxed text-[#57524a]">
            A language model reads the documents. Code decides. Each rule passes, fails or stays unresolved, and each result points at the page it came from.
          </p>

          <ol className="mt-6 divide-y divide-[#d9d1c0] border-y border-[#d9d1c0]" aria-label="SWGR-A proof trace">
            {RULES.map((r, i) => {
              const fs = findingsByRule.get(r.id);
              const resolved = i <= s.upTo;
              const status = fs?.some((f) => f.status === "fail") ? "fail" : fs?.some((f) => f.status === "unresolved") ? "unresolved" : fs ? "pass" : null;
              const st = status ? RULE_STATUS[status] : null;
              return (
                <li key={r.id} className="flex items-center gap-3 py-2 text-[15px]">
                  <span className="type-index w-8 shrink-0 font-semibold tabular text-[#7a7468]">{r.id}</span>
                  <span className={cn("flex-1 transition-colors duration-500", resolved ? "text-[#17150f]" : "text-[#aaa190]")}>{r.name}</span>
                  <span
                    className={cn("min-w-[5.5rem] rounded-full px-2.5 py-0.5 text-center text-[12px] font-semibold transition-all duration-500", resolved ? "opacity-100" : "opacity-0")}
                    style={st ? { color: st.color, background: st.tint } : { color: "#7a7468", background: "#e8e1d2" }}
                  >
                    {st ? st.label : "Not used"}
                  </span>
                </li>
              );
            })}
          </ol>
        </div>

        <div className="relative">
          <DocumentPage doc={doc} page={s.page} frame={s.frame} marks={s.marks} aspect={0.66} fill={1} maxZoom={3} className="shadow-[0_30px_80px_-30px_rgba(21,25,28,0.45)]" />
          {/* Warm the cache so each step's page is ready before it is shown. */}
          <div className="hidden" aria-hidden>
            {Array.from(new Set(STEPS.map((st) => (documents[st.doc] as PdfDocument).images[st.page]))).map((src) =>
              // eslint-disable-next-line @next/next/no-img-element
              src ? <img key={src} src={src} alt="" loading="eager" /> : null,
            )}
          </div>
          <div
            aria-hidden={!done}
            className={cn(
              "pointer-events-none absolute right-[6%] top-[10%] origin-center transition-all duration-500",
              done ? "scale-100 opacity-100" : "scale-[1.6] opacity-0",
            )}
          >
            <Stamp />
          </div>
          <p className="mt-5 min-h-[3.2em] max-w-[60ch] text-[17px] leading-relaxed text-[#17150f]" aria-live="polite">
            <span className="mr-2 font-mono text-[13px] text-[#7a7468]">{doc.file}, page {s.page}</span>
            {s.caption}
          </p>
          <div className="mt-3 flex gap-1.5" aria-hidden>
            {STEPS.map((_, i) => (
              <span key={i} className={cn("h-1 flex-1 rounded-full transition-colors duration-500", i <= step ? "bg-[#17150f]" : "bg-[#d9d1c0]")} />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

/** A rubber stamp, inked a little unevenly. */
function Stamp() {
  return (
    <svg width="250" height="122" viewBox="0 0 250 122" className="-rotate-[7deg]" role="img" aria-label="Blocked by rule R5">
      <defs>
        <filter id="ink" x="-5%" y="-5%" width="110%" height="110%">
          <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="7" result="noise" />
          <feColorMatrix in="noise" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -2.4 1.6" result="speckle" />
          <feComposite in="SourceGraphic" in2="speckle" operator="in" result="inked" />
          <feTurbulence type="turbulence" baseFrequency="0.04" numOctaves="1" seed="3" result="warp" />
          <feDisplacementMap in="inked" in2="warp" scale="2.2" />
        </filter>
      </defs>
      <g filter="url(#ink)" fill="none" stroke="#c0302d" color="#c0302d">
        <rect x="4" y="4" width="242" height="114" rx="8" strokeWidth="5" />
        <rect x="13" y="13" width="224" height="96" rx="4" strokeWidth="1.6" />
        <text x="125" y="66" textAnchor="middle" fill="currentColor" stroke="none" fontSize="42" fontWeight="800" style={{ letterSpacing: "0.03em" }}>
          BLOCKED
        </text>
        <text x="125" y="94" textAnchor="middle" fill="currentColor" stroke="none" fontSize="13" fontWeight="600" style={{ letterSpacing: "0.08em" }}>
          R5 CONFIGURATION MATCH
        </text>
      </g>
    </svg>
  );
}
