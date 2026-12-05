# 0009 · A release calendar of cited dates, as JSON and as an ICS feed

- **Status** Accepted
- **Date** 2026-12-05
- **Backlog item** RG-203

## Context

A release window that closes in nine days only helps if someone sees it in time. Buyers and engineers of record live in their own calendars, not in ReleaseGate. EXPANSION lists this as E-12, and the research note of 5 December ranked it eighth (see `research/feature_research_2026-12-05.md`), because it puts deadlines in tools people already use without touching a decision.

The envelopes already carry every date the calendar needs:
- each hand-off has an optional `due_date`;
- each `compute_release_window` envelope has `latest_release` and `optimistic_release` in its result.

The window result is still a plain dict until RG-057 types it.

## Decision

Add a read-only view over envelopes the specialists already returned. It has two parts:
- models in `releasegate_core.calendar`;
- an engine in `releasegate_actions.calendar` that is deterministic, calls no model and opens no connection.

**Events.**
- **Hand-off due.** Every hand-off with a `due_date` becomes one all-day event for the role it names. Hand-offs with the same project, package, role, rule and reason are merged into one event that lists every source run. On Alpha, the XFMR-2 readiness verdict and release window wait on the same supplier answer, so they give one event. If the same hand-off is given two due dates, the event takes the earliest and its description names the later ones.
- **Release dates.** A window envelope with status `ok` gives one event for each of `latest_release` and `optimistic_release`. Each value must be an ISO date (`YYYY-MM-DD`), and anything else is skipped. A window that is not `ok`, or gives no date, is listed in `skipped` with the reason. A date is never guessed.
- **Slack.** It is counted in code from the date of the calendar's `as_of`, which is the latest `as_of` of the input. A window that has already closed stays in the calendar, and its description says how many days before `as_of` it closed.
- **Citations.** A release date cites the window's findings: the lead-time, transit and ROS quotes and the site-buffer policy line. A hand-off cites the open findings of its own rule in the envelope that raised it. When that rule only has passing findings, as on a partial release, those are cited. Otherwise every open finding of the envelope is cited. When nothing is left to cite, the description says so.

**ICS output (RFC 5545).**
- **Lines.** CRLF line ends. Lines are folded at 75 octets, never inside a UTF-8 character. Backslash, semicolon, comma and line breaks are escaped.
- **Calendar.** `VERSION:2.0`, `PRODID:-//ReleaseGate//Release calendar//EN`, `CALSCALE:GREGORIAN` and `METHOD:PUBLISH`. `X-WR-CALNAME` names the project and marks synthetic data.
- **Events.** Each event is all-day: `DTSTART;VALUE=DATE`, with `DTEND` on the next day. `DTSTAMP` is the calendar's `as_of` in UTC, so the same input always gives the same bytes.
- **UID.** It is a hash of the project, package, kind, role, rule and reason, and it leaves out the date. When a re-run moves a date, a subscribed calendar moves the same entry instead of adding another.
- **Description.** It starts with `SYNTHETIC DATA.` when the input is synthetic. It then gives the reason, the evidence needed and the question, the source runs, tools and rules, and each citation's document, location, quote and the first 12 characters of its sha256.

**Not an envelope.** The calendar returns `CalendarResult`, not a `releasegate/1.0` envelope. `ToolName` is closed, and adding a tool to it would change the envelope contract. The three models are exported as JSON Schemas beside the envelope's.

**Where it is served.**
- **API.** `POST /v1/calendar` returns JSON. `POST /v1/calendar/ics` returns `text/calendar`. Each takes up to 200 envelopes.
- **MCP.** A read-only `calendar_events` tool, which brings the server to 15 tools.
- **Feed.** `just calendar-export` runs the preview envelopes through the engine. It writes `apps/web/src/preview/calendar.json` and `apps/web/public/calendar/alpha.ics`, so the deployed site serves a feed to subscribe to at `/calendar/alpha.ics`.
- **Web.** A new `/calendar` page shows the agenda by month. Each date can be opened to show its reason, citations, source runs and UID. Three controls sit above it: "Download .ics", "Subscribe" (`webcal://` on the site's own host) and "Copy feed address".

## Options considered

- **Make the calendar an eleventh specialist with an envelope.** This was rejected. It would change the closed `ToolName` and the envelope contract for a view that decides nothing.
- **Build the ICS with the `icalendar` library.** This was rejected for the product code. The writer is about sixty lines, and the RFC rules it needs (folding, escaping, all-day dates) are tested directly. `icalendar` is kept as a test-only dependency, so every output is parsed back by an independent implementation.
- **Put the date in the UID.** This was rejected. A moved date would leave the old entry in every subscribed calendar.
- **Timed events at the end of the working day.** This was rejected. A due date has no time of day in the envelopes, so inventing one would be a fabrication. All-day events also avoid time-zone drift.
- **A live feed URL from the API.** The API has no stored runs until RG-062 and RG-064. The static feed of the preview envelopes comes first. A per-project feed from stored verdicts replaces it later, with the same UIDs.

## Consequences

- No verdict reads the calendar, so it cannot make a package less safe. It needs no evaluation cases and no feature flag (EXPANSION, "How to take on an idea").
- The feed is only as current as its last export. The snapshot must be regenerated (`just calendar-export`) whenever `apps/web/src/preview/alpha.ts` changes. A contract test checks that the feed is the snapshot written as ICS.
- `.ics` files are excluded from the pre-commit text fixers and from git line-ending conversion. A folded line may end in a space that belongs to the value, and RFC 5545 needs CRLF.
- Subscribing with `webcal://` needs the site to be public over HTTPS, which the Render deploy is.

## Evaluation

- **Engine.** 28 tests, all run with sockets blocked:
  - both release dates of a window, with their citations;
  - a window that has already closed, and one that closes today;
  - a `needs_human` window with no date;
  - six kinds of date value that are not ISO dates;
  - the merging of identical hand-offs, and two due dates for one hand-off;
  - citations from a hand-off's rule, from a rule with only passing findings, and none at all;
  - date order, and the synthetic mark;
  - the UID staying the same when a date moves;
  - every ICS output parsed by `icalendar` with no errors on any event;
  - the calendar properties, CRLF and the 75-octet limit;
  - folding across UTF-8 characters, and escaping that round-trips.
- **Elsewhere.** 10 model tests, 3 export tests, 6 API tests, 3 MCP tests and 5 snapshot contract tests.
