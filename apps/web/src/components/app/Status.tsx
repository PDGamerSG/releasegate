import type { Decision } from "@/lib/releasegate/view";
import type { RuleStatus } from "@/lib/releasegate/envelope";
import { DECISION, RULE_STATUS } from "@/lib/status";
import { cn } from "@/lib/format";

/** A release decision as a lit pilot lamp and its label. */
export function DecisionBadge({ decision, size = "md", className }: { decision: Decision; size?: "sm" | "md" | "lg"; className?: string }) {
  const d = DECISION[decision];
  return (
    <span
      className={cn(
        "inline-flex items-center whitespace-nowrap rounded-full font-semibold",
        size === "sm" && "h-6 gap-1.5 px-2.5 text-[12px]",
        size === "md" && "h-7 gap-2 px-3 text-[13px]",
        size === "lg" && "h-10 gap-2.5 px-4 text-[16px]",
        className,
      )}
      style={{ color: d.color, background: d.tint }}
    >
      <span className={cn("lamp", size !== "lg" && "lamp-sm")} style={{ "--lamp": d.lamp } as React.CSSProperties} aria-hidden />
      {d.label}
    </span>
  );
}

export function RulePill({ status, className }: { status: RuleStatus; className?: string }) {
  const s = RULE_STATUS[status];
  return (
    <span className={cn("inline-flex h-6 min-w-[5.25rem] items-center justify-center rounded-full px-2.5 text-[12px] font-semibold", className)} style={{ color: s.color, background: s.tint }}>
      {s.label}
    </span>
  );
}

/** An equipment tag, engraved like the phenolic nameplate on the enclosure. */
export function Nameplate({ tag, size = "md" }: { tag: string; size?: "sm" | "md" | "lg" }) {
  return (
    <span className={cn("nameplate", size === "sm" && "h-6 px-2 text-[12px]", size === "md" && "h-7 px-2.5 text-[14px]", size === "lg" && "h-11 px-4 text-[22px]")}>{tag}</span>
  );
}

export function PageHeader({ title, lead, children }: { title: string; lead?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-x-10 gap-y-5">
      <div className="max-w-[62ch]">
        <h1 className="type-display text-[clamp(2.1rem,3.6vw,3.2rem)]">{title}</h1>
        {lead && <p className="mt-3 text-[16px] leading-relaxed text-text-2">{lead}</p>}
      </div>
      {children}
    </header>
  );
}

export function SectionTitle({ id, title, lead, aside }: { id?: string; title: string; lead?: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-x-8 gap-y-2">
      <div>
        <h2 id={id} className="type-title text-[22px] font-semibold">
          {title}
        </h2>
        {lead && <p className="mt-1 max-w-[70ch] text-[15px] leading-relaxed text-text-2">{lead}</p>}
      </div>
      {aside}
    </div>
  );
}
