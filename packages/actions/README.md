# releasegate-actions

`draft_actions`, specialist 9 (SPEC §5). It turns one package's specialist outputs into drafts that a person reviews, edits and sends. **ReleaseGate never sends anything.** This package imports no network library, and a test fails if drafting opens a connection.

No language model is called. The wording of each kind of draft is fixed in `templates.py`. Every fact in a draft is copied from a finding or a hand-off, together with its citation.

## Input and output

- **Input.** A `DraftRequest` holds 1 to 20 `releasegate/1.0` envelopes from tools 2 to 8, all for the same project and package. An earlier `draft_actions` output is refused.
- **Output.** A `releasegate/1.0` envelope from `draft_actions`.
  - Its status is always `ok`, and its `result` is a `DraftActionsResult`, made of the `drafts` and the drafts that were `withheld`, with the reason for each.
  - Its findings are the findings the drafts cite.
  - It has one hand-off per draft, to the role that must review and send it. When release is withheld because the assessment or window needs confirmation, its primary hand-off tells the owner what to provide.
  - Its confidence is that of the least confident input.

The models are in `releasegate_core.drafts`. Their JSON Schemas are in `packages/core/schemas/releasegate-1.0/`.

## What is drafted

| Draft | To | Written when |
|---|---|---|
| Release letter | supplier | `assess_package` computes a `ready` or `ready_partial` verdict and a firm release window from the same assessment inputs, and every check passes. A partial release letter limits manufacture to the scope cited under R9. |
| Resubmittal request | supplier | A finding fails a submittal check: a disposition (R3) or a configuration attribute (R5, `configuration.*`). There is one point per failing finding, citing both sides. |
| Approval request | the approving role named by the hand-off | A hand-off without a question goes to the engineer of record, or asks for an approval or an authorization (R6, R9) from an approving role. |
| RFI | the role named by the hand-off | Any other hand-off. Its question, if any, is quoted. |

- **Grouping.** Drafts are grouped by kind and recipient, so each recipient gets one request listing everything they must provide.
- **Repeated hand-offs.** When several tools raise the same hand-off, it becomes one point that lists every source.
- **Sender.** The sender is the buyer, who runs the release board. A request addressed to the buyer comes from the project manager instead.

## Citations

Each `DraftPoint` keeps its `sources`, meaning the run, tool, rule and status of every finding or hand-off it comes from. Its `cites` are numbers into the draft's `citations`.

The plain-text `body`:
- opens with "DRAFT. Not sent.", and adds a synthetic-data line when any input is synthetic;
- marks each point with `[n]`;
- ends with a numbered list of sources: document, page, sheet row or locator, the verbatim quote, and the first 12 characters of the sha256.

A point about missing evidence has no citation. Its body line says that no document is on file yet.

## Use

```python
from releasegate_actions.engine import draft_actions
from releasegate_core.drafts import DraftRequest

envelope = draft_actions(DraftRequest(envelopes=[configuration_envelope, notes_envelope]))
```

The MCP tool `draft_actions` and REST endpoint `POST /v1/drafts` return requests and RFIs from supplied envelopes. Submit source files to `assess_package` or `POST /v1/assess` for a release letter.

From the command line, draft every package of a JSON file of envelopes:

```bash
uv run python -m releasegate_actions envelopes.json --out drafts.json
```

The file holds `{"packages": [{"project_id", "package_id", "envelopes": [...]}]}`, and the output has one `draft_actions` envelope per package. `just drafts-export` uses it to rebuild the web app's draft snapshot from the preview envelopes.

## Release calendar

`releasegate_actions.calendar` lists the dates in a set of envelopes from any packages of a project ([ADR 0009](../../docs/decisions/0009-release-calendar.md)):
- **Hand-off due.** Every hand-off with a `due_date` is an all-day event for the role it names. Identical hand-offs from several envelopes merge into one event that lists every source.
- **Release dates.** Each `compute_release_window` envelope with status `ok` gives its `latest_release` and `optimistic_release`, with the days left, or the days since the window closed, counted from the calendar's `as_of`. A window with no date goes in `skipped` and is never guessed.

Every event cites the evidence its date rests on. `to_ics` writes the events as an RFC 5545 calendar. A UID hashes what an event is about but not its date, so a subscribed calendar moves the entry when a re-run moves the date.

```python
from releasegate_actions.calendar import calendar_events, to_ics
from releasegate_core.calendar import CalendarRequest

calendar = calendar_events(CalendarRequest(envelopes=envelopes))
ics_text = to_ics(calendar)
```

The MCP server serves it as the `calendar_events` tool. The API serves it as `POST /v1/calendar` (JSON) and `POST /v1/calendar/ics` (`text/calendar`). From the command line, build one calendar from every package of an envelope file:

```bash
uv run python -m releasegate_actions.calendar_export envelopes.json --json calendar.json --ics calendar.ics
```

`just calendar-export` uses it to write the web app's agenda snapshot and the `/calendar/alpha.ics` feed from the preview envelopes.

## Revision comparison

Run `resolve_controlling_records` for the same package at two different `as_of` times. Save the envelopes as `older.json` and `newer.json`. With `RG_REVISION_COMPARISON_ENABLED=true` on the API, compare them in either order.

```bash
jq -s '{snapshots: .}' older.json newer.json | curl --fail-with-body \
  -H 'Content-Type: application/json' --data-binary @- \
  http://localhost:8000/v1/revision-comparison
```

The response sorts runs by time and keeps their original findings and hand-offs. A changed revision or attribute includes both cited values. An observation missing from either run is `unknown`. The comparison reports what was read in the two runs. Use the readiness and release-window tools for fabrication eligibility and dates. The same `snapshots` input works with the MCP tool `compare_revisions` when the flag is set on the MCP server. [ADR 0010](../../docs/decisions/0010-revision-comparison.md)

## Executive brief

Save readiness verdicts and optional release-window envelopes as a JSON object with an `envelopes` array. Enable `RG_EXECUTIVE_BRIEF_ENABLED=true` on the API, then get the email-ready copy.

```bash
curl --fail-with-body -H 'Content-Type: application/json' \
  --data-binary @envelopes.json http://localhost:8000/v1/executive-brief/text
```

Use `POST /v1/executive-brief` or the opt-in MCP tool `executive_brief` for JSON with the findings, dates and citations. The brief uses the newest supplied verdict and window per package, preserves the run IDs, and labels synthetic data. It reports the seven days from the newest run in UTC. Copy the rendered text into an email to share it. [ADR 0011](../../docs/decisions/0011-executive-brief.md)

To try the preview with Alpha's existing synthetic runs, generate the request from the web demo fixture.

```bash
node apps/web/scripts/export-preview-envelopes.mjs \
  | jq '{envelopes: [.packages[].envelopes[]]}' > envelopes.json
```

## Release evidence packet

Save one readiness envelope as `verdict.json` and enable `RG_RELEASE_EVIDENCE_ENABLED=true` on the API. Export a copy you can open and print.

```bash
jq '{verdict: .}' verdict.json | curl --fail-with-body \
  -H 'Content-Type: application/json' --data-binary @- \
  http://localhost:8000/v1/release-evidence/print > release-evidence.html
```

Use `POST /v1/release-evidence` or MCP `release_evidence_packet` for the JSON index. Supply `controlling_records` for the same package and `as_of` time to include its cited revision numbers. Supply a later `newer_verdict` for the same package to mark the exported verdict superseded by that run. Otherwise freshness is unverified. The SHA-256 digest covers the canonical JSON of the original verdict. [ADR 0012](../../docs/decisions/0012-release-evidence-packet.md)

## Tests

```bash
uv run pytest packages/actions
```

- `test_engine.py` covers:
  - which drafts are written and to whom;
  - withholding a release letter;
  - the partial scope;
  - de-duplicating repeated hand-offs;
  - refused inputs;
  - checking that every cited value comes from the inputs.
- `test_calendar.py` covers the release dates of a window, a closed window, a `needs_human` window, dates that are not ISO dates, merged hand-offs, citations, the UID when a date moves, and ICS folding and escaping. Every ICS output is parsed back with `icalendar`, and each event must have no errors. It runs with sockets blocked.
- `test_calendar_export.py` covers the export command.
- `test_no_network.py` blocks sockets and drafts every scenario. It also checks that no module imports a network library.
