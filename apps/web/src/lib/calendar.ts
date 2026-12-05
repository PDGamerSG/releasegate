import type { CalendarEvent, CalendarEventKind, CalendarResult } from "@/lib/releasegate/calendar";
import snapshot from "@/preview/calendar.json";

/*
  The release calendar: every hand-off due date and every release window's latest and
  optimistic release dates, built by `releasegate_actions.calendar` from the preview
  envelopes (`just calendar-export`). The same events are served as an RFC 5545 feed at
  /calendar/alpha.ics, which a calendar application can import or subscribe to. Event
  UIDs do not change when a date moves, so a subscribed calendar moves the entry
  instead of adding another.
*/

export type { CalendarEvent, CalendarEventKind, CalendarResult };

/** Where the deployed site serves the feed of the preview calendar. */
export const FEED_PATH = "/calendar/alpha.ics";

export function snapshotCalendar(): CalendarResult {
  return snapshot as unknown as CalendarResult;
}

export const KIND_LABEL: Record<CalendarEventKind, string> = {
  handoff_due: "Hand-off due",
  latest_release: "Latest safe release",
  optimistic_release: "Optimistic release",
};

/** The lines of an event's description a person reads: no synthetic mark, no source list. */
export function summaryLines(event: CalendarEvent): string[] {
  const [head] = event.description.split("\n\nSources:");
  return head.split("\n").filter((line) => line && line !== "SYNTHETIC DATA.");
}

/** Events grouped by calendar month, in date order, keyed "2026-12". */
export function byMonth(events: CalendarEvent[]): [string, CalendarEvent[]][] {
  const months = new Map<string, CalendarEvent[]>();
  for (const event of events) {
    const key = event.date.slice(0, 7);
    months.set(key, [...(months.get(key) ?? []), event]);
  }
  return [...months.entries()];
}

/** The feed address for a calendar application: `webcal://` on the site's own host. */
export function webcalUrl(origin: string): string {
  return `${origin.replace(/^https?:/, "webcal:")}${FEED_PATH}`;
}
