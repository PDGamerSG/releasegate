import type { Decision, Role } from "@/lib/releasegate/view";
import type { RuleStatus } from "@/lib/releasegate/envelope";

interface DecisionStyle {
  label: string;
  /** Short line used on the board. */
  verb: string;
  /** CSS custom property for text and marks. */
  color: string;
  /** CSS custom property for tinted backgrounds. */
  tint: string;
  /** The pilot-light color, used in the 3D scene and on lamps. */
  lamp: string;
  /** The status token family for pills: --st-<tone>, --st-<tone>-bg, -edge and -dot. */
  tone: Tone;
}

export type Tone = "ready" | "partial" | "blocked" | "human";

/** CSS custom properties that color a .pill in a status tone. */
export function toneStyle(tone: Tone): React.CSSProperties {
  return {
    "--pill-fg": `var(--st-${tone})`,
    "--pill-bg": `var(--st-${tone}-bg)`,
    "--pill-edge": `var(--st-${tone}-edge)`,
    "--pill-dot": `var(--st-${tone}-dot)`,
  } as React.CSSProperties;
}

export const DECISION: Record<Decision, DecisionStyle> = {
  ready: { label: "Ready", verb: "Release", color: "var(--st-ready)", tint: "var(--st-ready-bg)", lamp: "#3fcf8e", tone: "ready" },
  ready_partial: { label: "Partial release", verb: "Release in part", color: "var(--st-partial)", tint: "var(--st-partial-bg)", lamp: "#6cb8f5", tone: "partial" },
  blocked: { label: "Blocked", verb: "Hold", color: "var(--st-blocked)", tint: "var(--st-blocked-bg)", lamp: "#f0524f", tone: "blocked" },
  needs_human: { label: "Needs a person", verb: "Ask", color: "var(--st-human)", tint: "var(--st-human-bg)", lamp: "#f2a93b", tone: "human" },
};

export const DECISION_ORDER: Decision[] = ["blocked", "needs_human", "ready_partial", "ready"];

export const RULE_STATUS: Record<RuleStatus, { label: string; color: string; tint: string; tone: Tone }> = {
  pass: { label: "Pass", color: "var(--st-ready)", tint: "var(--st-ready-bg)", tone: "ready" },
  fail: { label: "Fail", color: "var(--st-blocked)", tint: "var(--st-blocked-bg)", tone: "blocked" },
  unresolved: { label: "Unresolved", color: "var(--st-human)", tint: "var(--st-human-bg)", tone: "human" },
};

export const ROLE_LABEL: Record<Role, string> = {
  buyer: "Buyer",
  procurement_manager: "Procurement manager",
  project_engineer: "Project engineer",
  engineer_of_record: "Engineer of Record",
  project_manager: "Project manager",
  owner_representative: "Owner's representative",
  supplier: "Supplier",
  contracts_manager: "Contracts manager",
  document_controller: "Document controller",
  scheduler: "Scheduler",
};
