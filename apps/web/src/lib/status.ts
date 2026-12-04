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
}

export const DECISION: Record<Decision, DecisionStyle> = {
  ready: { label: "Ready", verb: "Release", color: "var(--st-ready)", tint: "var(--st-ready-bg)", lamp: "#3fcf8e" },
  ready_partial: { label: "Partial release", verb: "Release in part", color: "var(--st-partial)", tint: "var(--st-partial-bg)", lamp: "#6cb8f5" },
  blocked: { label: "Blocked", verb: "Hold", color: "var(--st-blocked)", tint: "var(--st-blocked-bg)", lamp: "#f0524f" },
  needs_human: { label: "Needs a person", verb: "Ask", color: "var(--st-human)", tint: "var(--st-human-bg)", lamp: "#f2a93b" },
};

export const DECISION_ORDER: Decision[] = ["blocked", "needs_human", "ready_partial", "ready"];

export const RULE_STATUS: Record<RuleStatus, { label: string; color: string; tint: string }> = {
  pass: { label: "Pass", color: "var(--st-ready)", tint: "var(--st-ready-bg)" },
  fail: { label: "Fail", color: "var(--st-blocked)", tint: "var(--st-blocked-bg)" },
  unresolved: { label: "Unresolved", color: "var(--st-human)", tint: "var(--st-human-bg)" },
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
