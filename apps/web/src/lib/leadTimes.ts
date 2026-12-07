import type {
  ClockBasis,
  Evidence1,
  Handoff,
  LeadTimeComparison,
  LeadTimePoint,
  LeadTimePosition,
  LeadTimeRange,
  LeadTimeResult,
  PackageType,
  QuotedLeadTime,
  SkippedQuote,
  WeekType,
} from "@/lib/releasegate/leadTime";
import snapshot from "@/preview/lead-times.json";

/*
  Lead-time ranges: what suppliers quoted for each kind of equipment, pooled by
  `estimate_lead_time` from the quotes of the six synthetic projects
  (`just lead-times-export`). Every number is a value one cited quote prints. The page
  shows the result as it is; it computes nothing but where a point sits on a scale.
*/

export type {
  Evidence1 as Citation,
  Handoff,
  LeadTimeComparison,
  LeadTimePoint,
  LeadTimePosition,
  LeadTimeRange,
  LeadTimeResult,
  QuotedLeadTime,
  SkippedQuote,
};

export function snapshotLeadTimes(): LeadTimeResult {
  return snapshot as unknown as LeadTimeResult;
}

export const EQUIPMENT_LABEL: Record<PackageType, string> = {
  switchgear: "Switchgear",
  switchboard: "Switchboard",
  transformer: "Transformer",
  generator: "Generator",
  ups: "UPS",
  pdu: "PDU",
  ats: "Automatic transfer switch",
  other: "Other equipment",
};

const CLOCK_LABEL: Record<ClockBasis, string> = {
  aro: "after receipt of order",
  from_drawing_approval: "from drawing approval",
  from_release: "from release to manufacture",
  unstated: "with no stated start",
};

const WEEK_LABEL: Record<WeekType, string> = {
  calendar: "Calendar weeks",
  working: "Working weeks",
  unstated: "Weeks of no stated kind",
};

/** What a range counts, for example "Calendar weeks from release to manufacture". */
export function basisLabel(basis: { clock_basis: ClockBasis; week_type: WeekType }): string {
  return `${WEEK_LABEL[basis.week_type]} ${CLOCK_LABEL[basis.clock_basis]}`;
}

export const POSITION_LABEL: Record<LeadTimePosition, string> = {
  shorter_than_history: "Shorter than the quotes on file",
  within_history: "Within the quotes on file",
  longer_than_history: "Longer than every quote on file",
  no_history: "Too few quotes to compare",
};

/** The five points of a range, shortest first, with the label a reader sees. */
export function points(range: LeadTimeRange): { key: string; label: string; point: LeadTimePoint }[] {
  const named: [string, string, LeadTimePoint | null | undefined][] = [
    ["shortest", "Shortest offer", range.shortest],
    ["typical_low", "Typical, low end", range.typical_low],
    ["typical_high", "Typical, high end", range.typical_high],
    ["plan_for", "Plan for", range.plan_for],
    ["longest", "Longest stated", range.longest],
  ];
  return named.flatMap(([key, label, point]) => (point ? [{ key, label, point }] : []));
}

/** Where a number of weeks sits between a range's shortest and longest, from 0 to 100. */
export function scalePercent(weeks: string, shortest: string, longest: string): number {
  const low = Number(shortest);
  const span = Number(longest) - low;
  if (!(span > 0)) return 50;
  return Math.min(100, Math.max(0, ((Number(weeks) - low) / span) * 100));
}

/** "38 to 44 weeks", or "40 weeks" when the quote gives one lead time. */
export function quotedWeeks(quote: { min_weeks: string; max_weeks: string }): string {
  return quote.min_weeks === quote.max_weeks ? `${quote.max_weeks} weeks` : `${quote.min_weeks} to ${quote.max_weeks} weeks`;
}
