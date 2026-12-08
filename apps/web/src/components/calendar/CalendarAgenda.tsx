"use client";

import { useMemo, useState, useSyncExternalStore } from "react";
import { EvidenceChip } from "@/components/app/EvidenceChip";
import { Nameplate } from "@/components/app/Status";
import { FEED_PATH, KIND_LABEL, byMonth, summaryLines, webcalUrl, type CalendarEvent, type CalendarEventKind, type CalendarResult } from "@/lib/calendar";
import { cn, daysBetween, longDate, slackLabel } from "@/lib/format";
import { ROLE_LABEL, toneStyle, type Tone } from "@/lib/status";
import type { Evidence } from "@/lib/releasegate/view";

/*
  An agenda of the release calendar, with the controls that put it into a person's own
  calendar: download the .ics file once, or subscribe to the feed so later runs move the
  same entries. Every date shows the hand-off or window it comes from and its citations.
*/

type Filter = "all" | "handoff" | "release";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "All dates" },
  { key: "handoff", label: "Hand-offs" },
  { key: "release", label: "Release dates" },
];

const KIND_TONE: Record<CalendarEventKind, Tone> = {
  handoff_due: "human",
  latest_release: "blocked",
  optimistic_release: "partial",
};

const MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

function monthLabel(key: string): string {
  const [y, m] = key.split("-").map(Number);
  return `${MONTH_NAMES[m - 1]} ${y}`;
}

function keep(event: CalendarEvent, filter: Filter): boolean {
  if (filter === "all") return true;
  return filter === "handoff" ? event.kind === "handoff_due" : event.kind !== "handoff_due";
}

const noSubscription = () => () => {};

/** The site's origin in the browser; `null` while rendering on the server. */
function useOrigin(): string | null {
  return useSyncExternalStore(
    noSubscription,
    () => window.location.origin,
    () => null,
  );
}

function FeedControls() {
  const origin = useOrigin();
  const [copied, setCopied] = useState(false);
  const httpUrl = origin ? `${origin}${FEED_PATH}` : FEED_PATH;

  async function copy() {
    try {
      await navigator.clipboard.writeText(httpUrl);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <a href={FEED_PATH} download="releasegate-alpha.ics" className="btn btn-primary">
        Download .ics
      </a>
      <a
        href={origin ? webcalUrl(origin) : FEED_PATH}
        className="btn btn-secondary"
      >
        Subscribe
      </a>
      <button type="button" onClick={copy} className="btn px-3 text-text-2 underline decoration-line-strong underline-offset-4 hover:text-text">
        {copied ? "Feed address copied" : "Copy feed address"}
      </button>
    </div>
  );
}

function Citations({ event }: { event: CalendarEvent }) {
  const citations = event.citations ?? [];
  if (citations.length === 0) {
    return <p className="text-[13px] text-text-3">No evidence is attached to this hand-off in its source run.</p>;
  }
  return (
    <ul className="flex flex-wrap gap-2">
      {citations.map((c, i) => (
        <li key={`${c.doc_id ?? c.source}-${i}`} className="max-w-full">
          <EvidenceChip tag={event.package_id ?? ""} evidence={c as unknown as Evidence} jump="always" />
        </li>
      ))}
    </ul>
  );
}

function EventRow({ event, today }: { event: CalendarEvent; today: string }) {
  const [open, setOpen] = useState(false);
  const days = daysBetween(today, event.date);
  const [, ...detail] = summaryLines(event);
  const what = event.kind === "handoff_due" && event.role ? `${ROLE_LABEL[event.role]} to act${event.sources[0]?.rule ? ` on ${event.sources[0].rule}` : ""}` : KIND_LABEL[event.kind];

  return (
    <li className="card">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className={cn("group flex w-full flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 text-left transition-colors duration-150 hover:bg-surface-2/50", open ? "rounded-t-2xl" : "rounded-2xl")}>
        <span className="w-[9.5rem] shrink-0">
          <span className="block whitespace-nowrap text-[14.5px] font-semibold tabular text-text">{longDate(event.date)}</span>
          <span className={cn("block text-[12.5px] tabular", days < 0 ? "text-[var(--st-blocked)]" : days <= 7 ? "text-[var(--st-human)]" : "text-text-3")}>
            {days < 0 ? `${-days} ${-days === 1 ? "day" : "days"} ago` : slackLabel(days)}
          </span>
        </span>
        <span className="w-16 shrink-0">{event.package_id && <Nameplate tag={event.package_id} size="sm" />}</span>
        <span className="shrink-0 sm:w-[10.5rem]">
          <span className="pill" style={toneStyle(KIND_TONE[event.kind])}>
            <span className="pill-dot" aria-hidden />
            {KIND_LABEL[event.kind]}
          </span>
        </span>
        <span className="min-w-0 flex-1 text-[14.5px] text-text">{what}</span>
        <span aria-hidden className="inline-flex items-center gap-1 text-[12.5px] text-text-3 group-hover:text-text-2">
          {open ? "Hide" : "Details"}
          <svg width="14" height="14" viewBox="0 0 16 16" className={cn("transition-transform duration-200", open && "rotate-180")}>
            <path d="m4.5 6.25 3.5 3.5 3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
      </button>
      {open && (
        <div className="space-y-4 border-t border-line px-4 py-4">
          <ul className="space-y-1.5 text-[14px] leading-relaxed text-text-2">
            {detail.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
          <Citations event={event} />
          <p className="text-[12px] text-text-3">
            From{" "}
            {event.sources.map((s, i) => (
              <span key={s.run_id}>
                {i > 0 && ", "}
                <span className="font-mono">{s.tool}</span> run <span className="font-mono">{s.run_id}</span>
              </span>
            ))}
            . Calendar UID <span className="font-mono">{event.uid}</span>.
          </p>
        </div>
      )}
    </li>
  );
}

export function CalendarAgenda({ calendar }: { calendar: CalendarResult }) {
  const [filter, setFilter] = useState<Filter>("all");
  const today = calendar.as_of.slice(0, 10);
  const all = useMemo(() => calendar.events ?? [], [calendar.events]);
  const skipped = calendar.skipped ?? [];
  const events = useMemo(() => all.filter((e) => keep(e, filter)), [all, filter]);
  const counts = {
    handoff: all.filter((e) => e.kind === "handoff_due").length,
    closed: all.filter((e) => e.kind === "latest_release" && e.date < today).length,
    week: all.filter((e) => e.date >= today && daysBetween(today, e.date) <= 7).length,
  };

  return (
    <div className="space-y-8">
      <section aria-label="Add to your calendar" className="flex flex-wrap items-end justify-between gap-4 card px-5 py-4">
        <div className="max-w-[60ch]">
          <h2 className="type-title text-[18px] font-semibold">{calendar.name}</h2>
          <p className="mt-1 text-[13.5px] leading-relaxed text-text-2">
            As of {longDate(calendar.as_of)}. Subscribe once and each later run moves the same entries, because an entry&apos;s ID never includes its date. Every entry carries its sources and quotes.
          </p>
        </div>
        <FeedControls />
      </section>

      <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {[
          { label: "Hand-offs with a due date", value: counts.handoff },
          { label: "Dates in the next 7 days", value: counts.week },
          { label: "Latest release dates already passed", value: counts.closed },
        ].map((s) => (
          <div key={s.label} className="card px-4 py-3">
            <dt className="text-[12.5px] text-text-2">{s.label}</dt>
            <dd className={cn("type-title mt-1 text-[26px] font-semibold tabular", s.value === 0 && "text-text-3")}>{s.value}</dd>
          </div>
        ))}
      </dl>

      <div role="group" aria-label="Show" className="segmented">
        {FILTERS.map((f) => (
          <button
            key={f.key}
            type="button"
            aria-pressed={filter === f.key}
            onClick={() => setFilter(f.key)}
          >
            {f.label}
          </button>
        ))}
      </div>

      {byMonth(events).map(([month, monthEvents]) => (
        <section key={month} aria-labelledby={`month-${month}`}>
          <h3 id={`month-${month}`} className="mb-3 text-[13px] font-semibold uppercase tracking-wide text-text-3">
            {monthLabel(month)}
          </h3>
          <ol className="space-y-2">
            {monthEvents.map((e) => (
              <EventRow key={e.uid} event={e} today={today} />
            ))}
          </ol>
        </section>
      ))}

      {skipped.length > 0 && (
        <section aria-label="Dates not set" className="rounded-xl border border-dashed border-line-strong px-5 py-4">
          <h3 className="text-[14px] font-semibold text-text">No date, so not in the calendar</h3>
          <ul className="mt-2 space-y-1 text-[13.5px] text-text-2">
            {skipped.map((s) => (
              <li key={s}>{s}. A date is never guessed: see the package&apos;s hand-off.</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
