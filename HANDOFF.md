# Handoff: build ReleaseGate

**For:** the Claude Code session (or person) taking over this project.
**Handed over:** 3 December 2026. The state below was last updated on 5 December 2026, in the evening (IST).
**Repository:** <https://github.com/PDGamerSG/releasegate>.

You have no access to the conversation that produced this repository. Everything you need is in the repository itself. This file tells you where to start.

---

## 1. Your mission

Build **ReleaseGate**, a release-to-manufacture control tower for long-lead electrical equipment, as an entry in Track 03 of the Kaya AI Grand Challenge (Edition 2). In one line, it tells a buyer whether a switchgear, transformer or similar package can be released to the factory today. If not, it says:
- what blocks the release
- who has to clear it
- how many days are left

Each answer is cited to the source documents.

Build it **completely and properly**:
- Work through every item in [`docs/BACKLOG.md`](docs/BACKLOG.md).
- Each item becomes its own pull request, made of small, real commits.
- Once the planned scope is done, keep expanding the product using [`docs/EXPANSION.md`](docs/EXPANSION.md).

| Deadline | Date and time (IST) |
|---|---|
| Round 1 submission | **Sunday 6 December 2026, 23:45**. Aim to have everything ready by **20:00**. |
| Top 10 announced | 12 December 2026 |
| Live finale, Mumbai | 17 December 2026 |

## 2. State of the repository at handoff

| Area | State |
|---|---|
| Product specification | Complete: [`docs/SPEC.md`](docs/SPEC.md) |
| Build process, backlog, expansion, progress log | Complete: [`docs/`](docs/) |
| Merged backlog items | M0 and M1 are complete. In M2, RG-027 to RG-035 and RG-124 are merged. In M3, RG-044 to RG-048 are merged: the rule framework and tools 2 to 5. RG-056 (calendar engine), RG-060 (API skeleton), RG-123 (interface preview), RG-075, RG-125 and RG-126 are merged too. Taken early from later milestones: RG-118 (evidence graph, partial, #61), RG-065 (MCP server, partial, #63), RG-101 (`draft_actions`, #64), RG-102 (draft review page, #65) and RG-201 (hand-off translation, #62). |
| Work in progress | Decision-engine and document lane: RG-049 (rules R1 to R3) is open as PR #57, and RG-036 (submittal extraction) is open as PR #56. Feature lane: RG-202 (vendor scorecard) is open as PR #66, and RG-203 (calendar feed) has just started. See §2.1. |
| What to do next | See **Now** and **Next** in [`docs/PROGRESS.md`](docs/PROGRESS.md). Start there. |
| CI | Lint, type check, tests, hygiene, web and the attribution check run on every pull request. |
| Hosting | Render, on paid plans only, never free plans: the web app, the API, Postgres 16, Neo4j (private, for the evidence graph) and the MCP server ([`render.yaml`](render.yaml)). Each merge to `main` deploys after CI passes. |
| Secrets | `ANTHROPIC_API_KEY` and `RG_SARVAM_API_KEY` are still awaited from the owner. Nothing secret is committed. |

**Why this idea was chosen.** Independent reviews scored about 16 candidate ideas against the official judging weights:
- Accuracy 40%
- Customer value 30%
- Trust 20%
- Build quality 10%

This design was projected at 9.17/10, the only one above 9. Its strength is that decisions come from explicit records and deterministic rules, with honest hand-offs when evidence is missing. Keep that strength. The reasoning is in [`IDEATION.md`](IDEATION.md) and [`research/blind_rescore.md`](research/blind_rescore.md).

## 2.1 Where the last session stopped (5 December, evening IST)

The last session worked the **feature lane**: features ranked in [`research/feature_research_2026-12-05.md`](research/feature_research_2026-12-05.md) §4 that do not touch `packages/rules`, `packages/docai` or `packages/schedule`. Another session works the decision-engine and document lane (PRs #56 and #57). Do not edit its branches.

**Instructions the owner gave in that session, which still apply:**
- Merge your own pull requests without waiting for a review. When branch protection blocks the merge, turn on auto-merge with `gh pr merge <n> --merge --auto`. Never use `--admin`, and never squash.
- Keep building the next ranked feature without stopping between pull requests.
- Use paid Render plans only.

### Open pull request: #66, RG-202 vendor scorecard

- Branch `feat/vendor-scorecard`. Auto-merge (merge commit) is on.
- At handoff, every CI check had passed except `Test`, which was still running. Locally, 2223 tests passed (Neo4j included), and ruff, pyright, pre-commit and the web build were clean.
- If `Test` fails, fix it on that branch. Do not open a new pull request.
- What it adds is described in [ADR 0008](docs/decisions/0008-vendor-scorecard.md) and in the RG-202 entry of the backlog.

### In progress: RG-203, calendar feed (E-12, research rank 8)

- **Branch.** `feat/calendar-feed`, cut from `feat/vendor-scorecard`, because both change the MCP server and the same docs. Once #66 has merged, run `git merge origin/main` on it, then open its pull request against `main`.
- **What is done.** Only `icalendar>=6.1` (7.3.2) has been added to the root `dev` dependency group, in a `build:` commit. It is a test-only parser that validates the ICS this feature writes. No feature code exists yet.
- **RG-203 is not yet in the backlog or in EXPANSION.** Add it under "Expansion", and mark E-12 as "Taken as RG-203", in the docs commit.

**Design agreed in that session:**

1. **Models: `packages/core/src/releasegate_core/calendar.py`.**
   - `CalendarEventKind`: `handoff_due`, `latest_release` and `optimistic_release`.
   - `CalendarSource`: `run_id`, validated with `parse_id(..., IdPrefix.RUN)` like `DraftSource`, plus `tool` and an optional `rule`.
   - `CalendarEvent`:
     - identity and timing: `uid`, `kind`, `date`;
     - where: `project_id`, `package_id`;
     - text: `title`, `description`;
     - who and why: `role | None`, `sources` (at least one), `citations: list[Evidence]`;
     - `synthetic_data`.
   - `CalendarRequest`: 1 to `MAX_CALENDAR_ENVELOPES = 200` envelopes, from any packages of a project.
   - `CalendarResult`: `name`, `as_of` and `events`.
   - This is **not** a `releasegate/1.0` envelope. `ToolName` is closed, and adding a tool to it changes the envelope contract.
   - Add the three models to `schema_export.py`, and commit the generated schemas.
2. **Engine: `packages/actions/src/releasegate_actions/calendar.py`.** It provides `calendar_events(request) -> CalendarResult` and `to_ics(result) -> str`. It is deterministic, calls no model and uses no network. The existing AST import ban in `packages/actions/tests/test_no_network.py` must cover the new module.
   - **Hand-off due dates.** Every `handoff.due_date` in any envelope becomes an all-day event for `handoff.role`.
     - Merge identical hand-offs into one event that lists every source. The key is project, package, role, rule, reason and due date. For example, the XFMR-2 readiness and window envelopes share one hand-off.
   - **Release dates.** A `compute_release_window` envelope with status `ok` gives events for `result["latest_release"]` and `result["optimistic_release"]`.
     - The result is a plain dict until RG-057 types it. Parse ISO dates, and skip any other value.
     - Cite the window findings' evidence: the lead-time, transit and ROS quotes.
     - Compute the slack against `as_of` in code. A closed window stays in the calendar, and its description says how many days before `as_of` it closed.
   - **ICS output, RFC 5545.**
     - Use CRLF line endings, and fold lines at 75 octets without splitting a UTF-8 character.
     - Escape `\`, `;`, `,` and line breaks.
     - Calendar properties: `VERSION:2.0`, `PRODID:-//ReleaseGate//Release calendar//EN`, `CALSCALE:GREGORIAN`, `METHOD:PUBLISH`, and `X-WR-CALNAME` naming the project, marked synthetic.
     - Each event is all-day: `DTSTART;VALUE=DATE` and `DTEND` on the next day.
     - `DTSTAMP` is the latest `as_of`, in UTC, so the output is deterministic.
     - The `UID` is a hash of project, package, kind, role, rule and reason, **without the date**. A re-run that moves a date then updates the same event instead of adding another.
     - The description starts with `SYNTHETIC DATA.` when the input is synthetic. It then gives the source run, tool and rule, and each citation's document, page, quote and the first 12 characters of its sha256.
   - **Tests.**
     - Parse the output with `icalendar.Calendar.from_ical`, and assert that every event's `errors` list is empty.
     - Check folding and escaping.
     - Check that the UID stays the same when a date moves.
     - Check the merging of identical hand-offs, a window that has already closed, and a `needs_human` window with no date.
     - Run all of the above under the socket-blocking fixture.
3. **Where it is served.**
   - The API serves `POST /v1/calendar`, which returns JSON, and `POST /v1/calendar/ics`, which returns `text/calendar`. Model the router on `apps/api/src/releasegate_api/drafts.py`, then regenerate `apps/api/openapi.json`.
   - The MCP server gets a read-only tool, `calendar_events(envelopes)`. Add it to the tool list in `apps/mcp/tests/test_documents.py`.
   - A new `just calendar-export` recipe writes `apps/web/public/calendar/alpha.ics` from the preview envelopes. Reuse `apps/web/scripts/export-preview-envelopes.mjs`, as `drafts-export` does. The deployed site then serves a feed that a calendar can subscribe to, at `/calendar/alpha.ics`.
   - In the web app, add an agenda of the dates, with "Download .ics" and "Subscribe" (`webcal://`) controls, on `/priority` or a new page.
   - Add a contract test for the snapshot, like `tests/test_web_drafts_snapshot.py`.
4. **Docs, in the same pull request.**
   - ADR 0009, and its row in `docs/decisions/README.md`.
   - EXPANSION (E-12) and BACKLOG (RG-203).
   - SPEC: the MCP tool list, the §13 REST list and the §14 web views.
   - PROGRESS and README.
   - The READMEs of `apps/mcp` and `packages/actions`.

### After RG-203

- Research ranks 2, 3, 5 and 6 depend on the decision-engine lane: RG-043, RG-055, RG-064 and RG-040.
- Ideas the feature lane can take without that lane:
  - E-10, an executive briefing built only from envelopes;
  - E-18, the mobile review queue;
  - `.docx` export of drafts, which RG-102 left out.
- Rank each idea against the research note, add it to EXPANSION and BACKLOG, and write an ADR first.

### Local tools in this checkout

- **Web dev server.** `.claude/launch.json` names it `web-main`: `apps/web` on port 3300.
- **Neo4j tests.** A test database runs in the Docker container `rg-neo4j-test`. Run the tests against it with:
  ```bash
  RG_TEST_NEO4J_URI=bolt://localhost:57687 uv run pytest
  ```
  The tests' default password, `releasegate-dev-only`, works. Tests that need Neo4j are skipped without the variable.
- **Test summary.** To print pytest's summary line, add `-o addopts="--import-mode=importlib"`.
- **Snapshots.** Regenerate the web snapshots whenever their inputs change:
  - `just graph-export` after a change to the graph projection or to `data/synthetic`;
  - `just drafts-export` after a change to `apps/web/src/preview/alpha.ts`.

## 3. Read these before writing code

1. [`docs/SPEC.md`](docs/SPEC.md): what to build. It is the source of truth.
2. [`docs/BUILD_GUIDE.md`](docs/BUILD_GUIDE.md): how to build it, covering the pull request loop, commit rules, quality bar and no-attribution rule.
3. [`AGENTS.md`](AGENTS.md): product principles and what never to do.
4. [`docs/BACKLOG.md`](docs/BACKLOG.md): all 120 planned pull requests, in order.
5. [`docs/PROGRESS.md`](docs/PROGRESS.md): where work stopped. Read it at the start of **every** session.
6. [`research/challenge_brief.md`](research/challenge_brief.md): the official challenge rules.

## 4. First actions, in order

1. Clone the repository and check that `git`, `gh`, `uv` (Python 3.12), `pnpm` (Node 22) and Docker are available.
2. Make sure commits are authored by the human owner, never by "Claude":
   ```bash
   git config user.name
   git config user.email
   ```
3. Turn on the commit hook that blocks AI attribution:
   ```bash
   git config core.hooksPath .githooks
   ```
4. Turn off squash merging, so every pull request keeps its commits. If the repository has moved to another GitHub account, replace `PDGamerSG/releasegate` with the new location.
   ```bash
   gh api -X PATCH repos/PDGamerSG/releasegate -F allow_merge_commit=true -F allow_squash_merge=false -F allow_rebase_merge=true -F delete_branch_on_merge=true
   ```
5. Create the milestones and labels listed in [BUILD_GUIDE §4](docs/BUILD_GUIDE.md#4-first-session-setup).
6. Ask the owner for an `ANTHROPIC_API_KEY`, to go in a local `.env`. Never commit it. Unit tests use recorded responses and do not need the key. Live extraction and the evaluation runs do.
7. Take the item under **Now** in [`docs/PROGRESS.md`](docs/PROGRESS.md), and follow the work loop in [BUILD_GUIDE §5](docs/BUILD_GUIDE.md#5-the-work-loop-one-backlog-item--one-pull-request). Steps 1 to 6 are already done on the owner's machine and repository; check them, but do not repeat them.

## 5. Rules that must never be broken

These are summaries. The full text is in the linked documents.

1. **One backlog item makes one pull request.** Each pull request has small, real commits that each pass the tests. Merge with a merge commit (`gh pr merge --merge --delete-branch`), never squash. The owner wants **more than 150 commits** on `main`. The backlog plans about 250 for Round 1. Never pad the count with empty, whitespace-only or churn commits.
2. **No AI attribution anywhere.** This rules out:
   - `Co-Authored-By` trailers naming Claude or Anthropic
   - "Generated with …" lines that credit an AI tool
   - AI credits in code comments, pull request text or release notes

   [`.claude/settings.json`](.claude/settings.json), the commit hook and the `attribution` CI workflow enforce this. Do not weaken them.
3. **Models read, code decides.** Language models only classify, extract and explain. Rules, dates, units and ranking are deterministic, tested code.
4. **A false `ready` is the worst error.** When evidence is missing or unclear, the answer is `needs_human`, never `ready`.
5. **Cite everything, and fabricate nothing.** Every finding carries its document, page, region and a verbatim quote. All data is synthetic and labeled as synthetic.
6. **Keep the evaluation honest.** Held-out answer keys are frozen and written by someone who does not write the rules code. Never tune on the held-out split. Publish the first run, misses included.
7. **Do it properly.** Write tests first for rules and date maths, use strict typing, and update docs in the same pull request. No stubs presented as finished features. See [BUILD_GUIDE §8](docs/BUILD_GUIDE.md#8-quality-bar-done-properly).

## 6. What you may do without asking, and what needs the owner

**You may do these on your own:**
- create branches, commits and pull requests
- merge your own pull requests once CI passes and the self-review checklist is met
- create GitHub labels and milestones
- add ADRs and new backlog items
- choose libraries within the stack in [SPEC §11](docs/SPEC.md#11-technology-stack)

**Ask the owner first, and record the question in [`docs/PROGRESS.md`](docs/PROGRESS.md) under "Open questions":**
- API keys and secrets
- creating cloud accounts or paid services (Fly.io, Render, Vercel, Neon, R2)
- anything that costs money
- submitting on Devpost, or anything published outside the repository
- team names and affiliations, the division (Students or Professionals) and the code license
- rewriting `main` history, force-pushing, or deleting the repository or its branches

While you wait for an answer, keep building items that do not depend on it.

## 7. Known gaps at handoff

- The first commit on `main` (`31ffe6c`) still carries an AI co-author trailer from before the no-attribution rule. Fixing it needs a history rewrite and force-push, which only the owner can approve. Do not rewrite history unless the owner asks.
- Squash merging may still be enabled until step 4 of §4 is run.
- `docs/ARCHITECTURE.md`, `docs/DATA.md`, `docs/EVAL.md` and `docs/SUBMISSION.md` do not exist yet. Backlog items RG-095, RG-026, RG-086 and RG-096 create them.
- The README's run commands describe the planned setup. They start working as M0 and M8 are merged.

## 8. How to keep the owner informed

- Add one line to [`docs/PROGRESS.md`](docs/PROGRESS.md) for every merged pull request. Update its **Now**, **Next**, **Blocked** and **Open questions** sections at the end of each session.
- At the end of each milestone, write a short summary on the milestone's last pull request: what was built, the evaluation numbers, and what was cut, if anything.
- Report honestly. If something is partly done, leave it unticked and say what is missing.

## 9. Kickoff prompt

The owner can paste this into a new Claude Code session to start the work:

```text
You are taking over the ReleaseGate project at https://github.com/PDGamerSG/releasegate.
Clone it, then read HANDOFF.md and follow it exactly, including the documents it lists.
Build every item in docs/BACKLOG.md in order: one pull request per item, small real commits
that each pass the tests, merge commits only (never squash), and no AI attribution in any
commit, pull request, comment or file. Do it properly: tests first, strict typing, docs
updated in the same pull request. Start with the first-session setup in HANDOFF.md section 4,
then RG-001. Keep docs/PROGRESS.md current. Ask me only about the items HANDOFF.md section 6
says need the owner, and keep building other items while you wait.
The Round 1 deadline is 6 December 2026, 23:45 IST.
```

For every later session, this shorter prompt is enough:

```text
Continue building ReleaseGate. Read docs/PROGRESS.md, then take the next backlog item
and follow docs/BUILD_GUIDE.md.
```
