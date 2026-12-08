import type { Decision } from "@/lib/releasegate/view";
import type { RuleStatus } from "@/lib/releasegate/envelope";
import { DECISION, RULE_STATUS, toneStyle } from "@/lib/status";
import { cn } from "@/lib/format";

/** A release decision as a status pill: tinted fill, hairline edge and a dot. */
export function DecisionBadge({ decision, size = "md", className }: { decision: Decision; size?: "sm" | "md" | "lg"; className?: string }) {
  const d = DECISION[decision];
  return (
    <span className={cn("pill", size === "lg" && "pill-lg", className)} style={toneStyle(d.tone)}>
      <span className="pill-dot" aria-hidden />
      {d.label}
    </span>
  );
}

export function RulePill({ status, className }: { status: RuleStatus; className?: string }) {
  const s = RULE_STATUS[status];
  return (
    <span className={cn("pill min-w-[5.5rem] justify-center", className)} style={toneStyle(s.tone)}>
      <span className="pill-dot" aria-hidden />
      {s.label}
    </span>
  );
}

/** An equipment tag as a quiet mono chip. */
export function Nameplate({ tag, size = "md" }: { tag: string; size?: "sm" | "md" | "lg" }) {
  return (
    <span className={cn("tag", size === "sm" && "h-6 px-1.5 text-[12px]", size === "md" && "h-7 px-2 text-[13px]", size === "lg" && "h-10 px-3 text-[20px]")}>{tag}</span>
  );
}

export function PageHeader({ title, lead, children }: { title: string; lead?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-x-10 gap-y-5">
      <div className="max-w-[64ch]">
        <h1 className="type-display text-[clamp(1.75rem,2.6vw,2.25rem)]">{title}</h1>
        {lead && <p className="mt-2 text-[15.5px] leading-relaxed text-text-2">{lead}</p>}
      </div>
      {children}
    </header>
  );
}

export function SectionTitle({ id, title, lead, aside }: { id?: string; title: string; lead?: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-x-8 gap-y-2">
      <div>
        <h2 id={id} className="type-title text-[18px]">
          {title}
        </h2>
        {lead && <p className="mt-1 max-w-[70ch] text-[14.5px] leading-relaxed text-text-2">{lead}</p>}
      </div>
      {aside}
    </div>
  );
}
