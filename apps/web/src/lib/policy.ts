import { readFileSync } from "node:fs";
import path from "node:path";
import { parse } from "yaml";

/** The parts of `releasegate-policy/1` the web app shows. */
export interface ReleasePolicy {
  schema: string;
  project_id: string;
  project_name: string;
  synthetic: boolean;
  timezone: string;
  notes: {
    categories: { blocking: string[]; non_blocking: string[] };
    blocking_keywords: string[];
    non_blocking_keywords: string[];
    closure_roles: string[];
  };
  approvals: { required_roles: string[]; required_roles_ofci: string[]; for_record_only_permits_release: boolean };
  commercial: { require_confirmed_price: boolean; require_deposit: boolean };
  early_release: { allowed: boolean; authorized_roles: string[] };
  window: {
    site_buffer_days: number;
    default_transit_days: number;
    review_cycle_days: number;
    week_type_when_unstated: string | null;
    action_lead_days: number;
    factory_calendar: { name: string; workdays: number[]; holidays: string[] };
    site_calendar: { name: string; workdays: number[]; holidays: string[] };
  };
  priority: { cost_of_delay_per_day_usd: number; by_package_usd: Record<string, number> };
  confidence: { min_ocr_confidence: number; min_decision_confidence: number };
  precedence: string[];
}

export const POLICY_PATH = "policies/alpha.yaml";

// Read once at build time from the repository's policy folder (apps/web runs two levels down).
const raw = readFileSync(path.join(process.cwd(), "..", "..", POLICY_PATH), "utf8");

/** Policy for Project Alpha, with dates kept as ISO strings. */
export const alphaPolicy = parse(raw, { schema: "core" }) as ReleasePolicy;

export function costOfDelay(tag: string): { usd: number; source: string } {
  const own = alphaPolicy.priority.by_package_usd[tag];
  return own !== undefined
    ? { usd: own, source: `priority.by_package_usd.${tag}` }
    : { usd: alphaPolicy.priority.cost_of_delay_per_day_usd, source: "priority.cost_of_delay_per_day_usd" };
}
