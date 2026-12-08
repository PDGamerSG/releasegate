import type { Decision } from "@/lib/releasegate/view";
import { DECISION } from "@/lib/status";
import { cn } from "@/lib/format";

/** The decision as a reviewer's rubber stamp, in the decision's ink. */
export function Stamp({ decision, tilt = -3, className }: { decision: Decision; tilt?: number; className?: string }) {
  const d = DECISION[decision];
  return (
    <span
      data-stamp
      className={cn("stamp", className)}
      style={{ "--ink-c": d.color, "--tilt": `${tilt}deg` } as React.CSSProperties}
      title={d.label}
    >
      {d.verb}
    </span>
  );
}
