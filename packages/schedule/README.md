# releasegate-schedule

Date arithmetic for release decisions: working calendars, the release window calculation, critical path and float, priority ranking across projects, lead-time ranges from past quotes, and importers for P6 XER, MS Project XML and P&D log spreadsheets.

All logic here is deterministic and tested. No language model is called.

## Calendars (`releasegate_schedule.calendars`)

`WorkCalendar.from_policy(policy.window.factory_calendar)` builds a calendar from the project policy: worked weekdays (0 is Monday) and holiday dates.

| Function | What it does |
|---|---|
| `is_workday(d)`, `roll_forward(d)`, `roll_back(d)` | Workday tests and moves to the nearest workday |
| `add_workdays(d, n)` | The n-th workday after (or before, for negative n) `d`, never counting `d` itself, like a spreadsheet's `WORKDAY` |
| `workdays_between(a, b)` | Workdays in `(a, b]`, negated when `b` is earlier |
| `add_weeks(start, weeks, week_type)` | When a lead time that starts at `start` runs out (ARO, forward) |
| `subtract_weeks(end, weeks, week_type)` | The latest start for a lead time to finish by `end` (release window, backward) |

A calendar week is seven days, holidays included. A working week is the calendar's workdays per week, counted on the calendar so holidays push it out, and always lands on a workday. Fractions of a week round up to a whole day, which only moves a release date earlier. A lead time whose week type is `unstated` or missing returns `BasisNeeded` with the question for the supplier and a hand-off helper; it is never converted with a default. A calendar with no working days raises `CalendarError`.

Property tests (`hypothesis`) check that adding then subtracting workdays is the identity on workdays, that results are monotonic in the offset, that working-week results land on workdays, and that a calendar week is exactly seven days.

## Lead-time ranges (`releasegate_schedule.lead_time`)

`estimate_lead_time(LeadTimeRequest)` answers how long suppliers quote for each kind of equipment, from the quotes in package records of any projects. It is the MCP tool `estimate_lead_time`, `POST /v1/lead-time`, and `python -m releasegate_worker lead-times <folder of projects> --as-of <date>`. See [ADR 0015](../../docs/decisions/0015-lead-time-ranges.md).

- One quote counts per package: its only quote, or the latest when several differ. Quotes dated after `as_of` are left out.
- Quotes are pooled only when they share the equipment type, the event that starts the clock and the kind of week. A quote with no clear basis is listed in `skipped` with the reason, never pooled under a default.
- A range gives `shortest`, `typical_low`, `typical_high`, `plan_for` and `longest`. Each is a value one of the quotes prints, chosen by nearest rank (the median, and the 90th percentile for `plan_for`), with that quote's citation. Nothing is averaged or interpolated.
- Fewer than five quotes on a basis give `needs_human`: the quotes are listed, no number is given, and the hand-off asks the procurement manager for the quotes still missing.
- With `target`, that package's own quote is left out of the ranges and compared with the others. When at least nine in ten state a longer lead time, the buyer gets a hand-off to confirm the quote with the supplier. The release window still uses the package's own quote.
- Confidence is the lowest reading confidence of the values used, times the extraction-method factor, times `(n - 1) / (n + 1)`: a lower bound, for any distribution, on the chance that one more quote falls between the shortest and the longest of `n`.

`back_test(LeadTimeRequest)` holds each project out in turn and reports how often the range built from the other projects held for its quotes (`lead-times --back-test`). On the six synthetic projects, 26 of 36 held-out quotes were inside the range and 30 were at or under the plan-for figure ([ADR 0015](../../docs/decisions/0015-lead-time-ranges.md)).

Property tests check that the five points are ordered, are printed values and do not depend on input order, and that adding a quote never lowers confidence.
