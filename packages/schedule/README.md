# releasegate-schedule

Date arithmetic for release decisions: working calendars, the release window calculation, critical path and float, priority ranking across projects, and importers for P6 XER, MS Project XML and P&D log spreadsheets.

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
