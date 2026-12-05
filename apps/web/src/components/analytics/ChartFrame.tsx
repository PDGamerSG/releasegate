"use client";

import { createContext, useCallback, useContext, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { cn } from "@/lib/format";

interface Tip {
  content: ReactNode;
  x: number;
  y: number;
}

interface FrameApi {
  show: (content: ReactNode, clientX: number, clientY: number) => void;
  hide: () => void;
}

const FrameContext = createContext<FrameApi | null>(null);

/** A chart's plot area. Marks inside it show their tooltip here, kept inside the frame. */
export function ChartFrame({ children, className }: { children: ReactNode; className?: string }) {
  const frame = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<Tip | null>(null);

  const show = useCallback((content: ReactNode, clientX: number, clientY: number) => {
    const box = frame.current?.getBoundingClientRect();
    if (!box) return;
    const x = Math.min(Math.max(clientX - box.left, 96), Math.max(96, box.width - 96));
    setTip({ content, x, y: clientY - box.top });
  }, []);
  const hide = useCallback(() => setTip(null), []);
  const api = useMemo(() => ({ show, hide }), [show, hide]);

  return (
    <div ref={frame} className={cn("relative", className)}>
      <FrameContext.Provider value={api}>{children}</FrameContext.Provider>
      {tip && (
        <div
          role="tooltip"
          className="pointer-events-none absolute z-20 w-max max-w-[260px] -translate-x-1/2 rounded-lg border border-line bg-surface px-3 py-2 text-[12.5px] leading-snug text-text shadow-[0_10px_30px_-12px_rgb(0_0_0/0.45)]"
          style={{ left: tip.x, top: tip.y, transform: "translate(-50%, calc(-100% - 12px))" }}
        >
          {tip.content}
        </div>
      )}
    </div>
  );
}

/**
 * A hoverable and focusable mark. Wrap the whole row or band, not only the ink, so the
 * hit target is larger than the mark itself.
 */
export function Mark({
  tip,
  label,
  className,
  style,
  children,
}: {
  tip: ReactNode;
  label: string;
  className?: string;
  style?: CSSProperties;
  children?: ReactNode;
}) {
  const api = useContext(FrameContext);
  return (
    <div
      tabIndex={0}
      aria-label={label}
      className={cn("outline-none focus-visible:ring-2 focus-visible:ring-accent", className)}
      style={style}
      onPointerEnter={(e) => api?.show(tip, e.clientX, e.clientY)}
      onPointerMove={(e) => api?.show(tip, e.clientX, e.clientY)}
      onPointerLeave={() => api?.hide()}
      onFocus={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        api?.show(tip, r.left + r.width / 2, r.top);
      }}
      onBlur={() => api?.hide()}
    >
      {children}
    </div>
  );
}
