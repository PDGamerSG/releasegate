# Progress log

This file is the memory between working sessions. Read it first in every session. Update it in every pull request, and at the end of every session. The rules for it are in [BUILD_GUIDE §13](BUILD_GUIDE.md#13-progress-and-handover).

## Now

8 December 2026 (IST). Kaya extended the Round 1 deadline to **Tuesday 8 December 2026, 23:59** ([Devpost update](https://kaya-ai-grand-challenge.devpost.com/updates)). #77 (judge review fixes) is merged. Work on this day follows [`research/feature_research_2026-12-08.md`](../research/feature_research_2026-12-08.md), one pull request per item.

8 December 2026, RG-210 on `feat/web-lead-times`. The page `/lead-times` shows the committed `estimate_lead_time` snapshot of the six synthetic projects (`just lead-times-export`): five ranges with the quote line, page and file hash behind each number, seven bases with too few quotes and their hand-offs, five quotes left out with the reason, and the SWGR-A quote against the 11 other switchgear quotes. The page computes no lead time of its own. `tests/test_web_lead_times_snapshot.py` checks every citation against the files of the project it names. The engine's text now prints UPS, ATS and PDU in capitals. Checked in a browser against the local dev server.

8 December 2026, RG-209 on `docs/track-coverage`. The README maps the Track 03 brief to the suite: spec and submittal compliance, schedule and delivery risk, lead time prediction and private deployment are built; vendor pre-qualification is partial (cited risk signals, no licensing, safety, finance or legal check, no pass or fail); bid leveling, product discovery and vendor discovery are not built. A second table links each line of "what every specialist must do" to where a reader can check it. The Round 1 deadline is updated to 8 December, 11:59 PM, in the README, AGENTS, HANDOFF, SPEC and BUILD_GUIDE.

8 December 2026, RG-208 on `feat/lead-time-ranges`. `estimate_lead_time` pools past supplier quotes into lead-time ranges by equipment type, clock basis and week type (MCP tool, `POST /v1/lead-time`, `python -m releasegate_worker lead-times`). Each point of a range is a value a cited quote prints, fewer than five quotes give `needs_human`, and a target package's own quote is compared with the others and never replaced. Run on the six synthetic projects from their PDFs: five ranges, seven bases with too few quotes, five quotes skipped with reasons ([ADR 0015](decisions/0015-lead-time-ranges.md)). The back-test holds out each project in turn: 26 of 36 held-out quotes were inside the range of the other projects (0.72) and 30 were at or under the plan-for figure (0.83). Switchgear was below the floor its confidence states (8 of 12 against 0.81), the other tested types above it, and the sample is too small to settle it. The formula was not changed after the result.

8 December 2026, RG-112 on `build/airgapped-profile`. `just offline` starts the whole stack on a Docker network with no gateway, behind one nginx container that forwards ports 3000, 8000 and 8001. `just offline-check` proves it and runs in CI (`offline` workflow): the API, MCP and web containers get `Network is unreachable` for `1.1.1.1:443` and cannot resolve `example.com`, the gateway control connects, and SWGR-A is decided through the gateway. `tests/test_no_egress.py` assesses every Alpha package with each socket call guarded and finds no attempt. The model container (`--profile local-model`) was not started on this machine, for lack of disk space; the provider it serves was checked against Ollama on the host in RG-111.

8 December 2026, RG-111 on `feat/private-provider`. `RG_LLM_PROVIDER=ollama` sends the fallback extraction to an open-weight model served by Ollama, and the Claude API is never contacted. Checked live on a laptop with `granite4:micro` (2.1 GB, Apache-2.0): the synthetic quote probe got its lead time and clock start back as `model_extracted` citations in 1.4 s at $0, and an ungrounded span on a purchase order probe was dropped ([ADR 0014](decisions/0014-private-model-provider.md)).

8 December 2026, RG-207 on `feat/try-sample-packages`. `/try` offers the synthetic packages of Projects Alpha, Beta and Gamma through `GET /v1/samples`. Loading one fills the upload list, each file can be removed, and later picks add to the list. Checked in a browser against a local API: SWGR-A with all 18 files is `blocked` on R5 in 29 s (the scanned copy is read by OCR), and without PO Rev 3 and the scanned copy it is `ready` in 0.8 s.

7 December 2026, judge follow-up on `fix/release-letter-gate`. Release letters require an assessment of the source files, a release verdict and a firm window for the same inputs. Conflicting on-site dates produce provisional windows with a cited scheduler hand-off. `releasegate check` exits 0 for `ready` with a firm window.

7 December 2026, judge follow-up on `fix/email-holds-logging`. R10 holds manufacture for buyer confirmation when new email text contains a stop notice tied to the package or controlling PO. The API logs only the request ID, route template and exception class on unexpected errors, and SQLAlchemy hides bound parameters. The README metrics match the committed evaluation reports.

7 December 2026, judge follow-up on `fix/window-priority-provenance`. Priority requires matching assessment inputs before recommending release. Unconfirmed quotes produce provisional windows and a cited buyer hand-off. File assessments apply the OFCI approval policy when the caller sets the flag or the supported package documents identify OFCI. Caller-supplied readiness snapshots ask for source files. Offline replay preserved all 43 keyed decisions, with 25/25 dev, 13/18 calibration and zero false readies.

6 December 2026, afternoon (IST). At the owner's request, the rest of Round 1 is built in **one pull request, #71** (`feat/round1-completion`), in small commits merged with a merge commit. It is not merged yet.

What #71 contains, all verified on this machine:
- **Document AI.** Submittal, transmittal and stamp reading; review notes and closures; quotes; authority matrix and delegations; early releases; commercial status and deposits; addenda; written approvals; P6 XER and MS Project XML schedules; OCR through Tesseract for pages with no text layer ([ADR 0013](decisions/0013-ocr-tesseract.md)); and the ingestion pipeline (`ingest_documents`, `POST /v1/ingest`).
- **Decision engine.** Rules R1 to R10, partial release coverage, the decision with its 10,000-example invariants, confidence, hand-offs and `check_release_readiness`. Verdicts are stored with their input snapshot and replay identically for every Alpha package (`releasegate_rules.verdicts`).
- **Schedule.** Release window, critical path and float (matching every synthetic XER), and priority ranking.
- **Platform.** REST routes for readiness, release window and priority; MCP tools 1 to 8; API and MCP images with Tesseract; `docker compose -f deploy/docker-compose.yml up --build` (or `just up`) runs the web app, API, MCP server, Postgres and Neo4j, migrates and seeds the graph.
- **Web.** Every view reads the engine's own run over Project Alpha (`just engine-export`), with the cited pages rendered for the evidence viewer.
- **Judge path (from the 6 December review).** `assess_package` decides a package from its files in one call: ingestion, readiness, configuration match, release window and drafts. It is served as an MCP tool, as `POST /v1/assess` and on the web page `/try`, which the landing page, sidebar and command menu link to. `just demo` runs SWGR-A through the MCP server over stdio three ways (matching PO: ready; PO Rev 3 at 4000 A: blocked on R5 citing both pages; reviewed submittals removed: needs_human) and a test runs it. The README opens with a judge guide and a live, preview or planned table.
- **`/try` checked end to end (6 December, `fix/try-own-data`).** Uploads in the browser and over `POST /v1/assess`, locally and on Render, give the demo's three SWGR-A decisions with cited pages. Fixed: typed note dates are written at noon UTC rather than with the `-0000` unknown zone, so a typed early release keeps its signing date (SWGR-B typed now matches the uploaded .eml, ready_partial); the form has a package type field, since a tag such as `LVSG-9` names no type; the table help text asks for a title line first, which the classifier needs; and the authority detail no longer reads "on None". Dev evaluation unchanged.
- **Evaluation.** 43 frozen keys (dev 25, calibration 18), written by the ReleaseGate team from each case's documents and its stated story outcome, before the first scored run. The same team writes the rules code, so the keys are not independent. Dev 100.0% (25/25), calibration 83.3% (15/18), false ready 0 in both, hand-off role 100%, every citation found. A second Tesseract reading that agrees word for word now lifts OCR confidence, which cleared the two generator faxes. The three calibration misses are an unreadable stamp (UPS-E111), a low-confidence stamp and an uncategorized open note (SWGR-E101), and an unread review date (XFMR-E109). Reports in [`eval/reports/`](../eval/reports/). CI runs the dev split on every pull request.

- **Audit follow-ups (6 December, `feat/audit-improvements`).** From the external audit of 6 December, the items still open after #71:
  - Model fallback extraction: when the deterministic readers leave a PO, submittal, stamp, transmittal or quote field empty, `claude-sonnet-5-5` may point at the printed line, and the grounding guard keeps it only if it is on the page (`model_extracted` method, lower confidence). It runs only with `RG_LLM_MODE=live` or a matching cassette, so the evaluation and the demo are unchanged at $0. A live check on a synthetic quote cost $0.0032.
  - `releasegate check <folder>` (and `just check`) assesses a package folder in process; exit 0 means ready.
  - Citation tamper benchmark: 976/976 tampered values stopped on Project Alpha (`eval/reports/tamper.md`).
  - Priority: an overdue ready or ready_partial package now ranks first (GEN-1 on Alpha), SPEC §7.2 updated. The board downloads its ranked rows as CSV, and `just engine-export as_of=YYYY-MM-DD` sets the board date.
  - `.gitattributes` keeps prompt files and answer keys byte-identical on Windows checkouts. README adds "Why this fits Amber" and the simulated-data limits.
  - Evaluation after the change: dev 100.0% (25/25), calibration 72.2% (13/18), false ready 0 in both.

Engine outcome on Alpha as of 7 December: SWGR-A blocked (R5), SWBD-1 blocked (R4), XFMR-2 needs_human, SWGR-B ready_partial, GEN-1 ready (window closed 6 days ago), UPS-1 ready. Every Alpha quote's validity has lapsed by then, so `draft_actions` withholds the release letters and says why.

Two fixes in #71 matter beyond their files: `snapshot_hash` now sorts a model's set fields, so the same inputs give the same input hash in every process; and the API tests no longer shadow the repository's `tests` folder, which had stopped CI at collection.

## Next

1. Merge #71 once its checks pass. Then redeploy and rerun `just web-snapshots`, since the committed snapshot's input hashes predate the hashing fix. After the deploy, check `https://releasegate.pallabdas.me/try` with the SWGR-A files and `POST https://releasegate-api.onrender.com/v1/assess`.
2. **Submission (owner).** Video of at most five minutes, an 8 to 10 slide deck, track, division and team affiliations on Devpost by 20:00 IST. Lead the pitch with the SWGR-A 3200 A to 4000 A change. Decide how judges get the hosted MCP bearer token.
3. **Buyer check (owner).** Ask one procurement or submittal reviewer to run the SWGR-A case: would they hold the release, who must act, what evidence would change their mind, and how long the same review takes by hand.
4. **Held-out keys.** A person who has not written rules code writes and freezes the Project Zeta keys (RG-086, `eval/README.md`; keys from any id in `rules_authors` are refused), then run `--split held_out --publish` once and publish it as it is.
5. Open items, in cut order (SPEC §20): RG-064 verdict and replay endpoints over stored verdicts; RG-065 Claude Desktop check; RG-062 and RG-063 (stored records, worker queue); RG-038 classifier on scans; RG-039 vision stamp reader; RG-042 P&D log import; RG-066 to RG-069; RG-085 nightly live run; RG-091 to RG-098 submission.

**Carry-overs.**
- The database tables `authority_entries` and `delegations` do not have the fields added in RG-047. Those are the actions and their evidence, the row end date, the delegation reference, and the release `signed_at`. The note-closure table also lacks the RG-048 fields `revision`, `closes` and `closed_at`. Add them with an Alembic migration in RG-062.

## Blocked

- `ANTHROPIC_API_KEY` is available in the local `.env`. The Render API uses replay mode for document extraction. Both Render services have the AuraDB password, and `releasegate-api` has the Sarvam key.

## Open questions for the owner

- Division: Students or Professionals?
- The team members and their Devpost profiles are listed in the [README](../README.md). Confirm their college or company affiliations for submission.
- License for the code. Note: `xerparser`, which SPEC §12 and RG-042 plan to use for P6 import, is GPL-3.0 (today it is only a test dependency), and PyMuPDF is AGPL-3.0. If the chosen license is not GPL-compatible, RG-042 will need its own XER reader.
- Who writes the held-out answer keys for Project Zeta (RG-025)? It must not be whoever writes the rules code. They run `uv run python -m eval.author` for each Zeta package (see `eval/README.md`), and a check rejects held-out keys from a rules author.
- Cloud hosts: on 2026-12-04 the owner chose Render, on the owner's account, with paid plans only (never the free plan, about $450 of credit). The web app, the API and Render Postgres 16 run there (PR #45). Still open for RG-091: object storage (R2 or S3), and who owns that account.
- Retiring the legacy `releasegate-graph` service on Render requires owner approval. The API and MCP server use AuraDB.

## Web preview

- RG-125 adds the Evidence register on `feat/web-evidence-register`. It indexes cited Project Alpha documents and links their quotes to the existing package viewer.
- RG-126 adds the Analytics view on `feat/web-analytics`: decision mix, release runway, rule outcomes, cost of delay by role, confidence, citation sources and the six-project corpus, each with a table view.
- RG-118 (partial) adds the evidence graph, merged in #61:
  - `packages/graph` projects all six synthetic projects (608 nodes, 818 edges) into Neo4j: documents by sha256, packages, PO revisions and what supersedes what, vendors, and email senders, recipients, replies and attachments. No model call.
  - The API serves read-only `/v1/graph` routes and answers `503 graph-unavailable` without Neo4j.
  - `render.yaml` adds `releasegate-graph`, a private Neo4j service with a 10 GB disk and a generated password. The API's pre-deploy step syncs `data/synthetic` into it. (Replaced on 5 December: that service never started, and the cloud graph now lives in Neo4j AuraDB. See the deploy line below and the amendment to ADR 0004.)
  - `/graph` in the web app draws the graph with filters, search, a node inspector with two-link reach, Alpha preview decisions matched by sha256, and panels for vendor exposure, people, PO revision chains and duplicate files. It reads the API when it answers and the committed snapshot (`just graph-export`) otherwise.
  - Still open for RG-118: facts and verdicts in the graph, after RG-064. Regenerate the snapshot whenever `data/synthetic` changes.
- RG-065 (partial) adds the MCP server on `feat/mcp-server`:
  - 12 read-only tools: `classify_document`, `extract_purchase_order`, tools 2 to 5 over a `PackageRecords` snapshot, and six evidence-graph tools.
  - Transports are stdio (`uv run releasegate-mcp`) and streamable HTTP at `/mcp`, behind `RG_MCP_TOKEN`.
  - `render.yaml` adds `releasegate-mcp` (1 CPU, 2 GB) with a generated token. To give it to a client, read `RG_MCP_TOKEN` in the Render dashboard.
  - Still open: tools 1 and 6 to 8, stored records after RG-064, and the Claude Desktop check. The feature research behind this choice is in `research/feature_research_2026-12-05.md`.
- RG-101 adds `draft_actions` on `feat/actions-drafts` ([ADR 0007](decisions/0007-draft-actions.md)):
  - `packages/actions` turns one package's envelopes into drafts by fixed templates, with no model call:
    - a resubmittal request to the supplier for each failing configuration or disposition check;
    - approval requests and RFIs for each hand-off;
    - a release letter only from a ready verdict when nothing else is open.
  - Every point cites its findings and documents. Drafts are always `draft`, and tests block sockets to prove that drafting opens no connection.
  - It is served as the MCP tool `draft_actions` (13 tools now) and as `POST /v1/drafts`.
  - Release letters from real verdicts wait on RG-055.
- RG-102 adds the draft review page `/drafts` on `feat/web-drafts`:
  - It lists each preview package's drafts. A person edits the subject and text, sees each point's citations, and approves the exact text under their name.
  - Copy, `.eml` (an unsent draft for their own mail client) and `.txt` stay off until approval, and any later edit voids it. Nothing is sent.
  - The page reads `apps/web/src/preview/drafts.json`, written by `just drafts-export`: the preview envelopes go through `draft_actions`. When `NEXT_PUBLIC_RG_API_URL` is set, "Redraft live" calls `POST /v1/drafts`.
  - The preview envelopes now meet the contract: valid run ids, an R9 finding on the full releases of UPS-1 and GEN-1, and the supplier hand-off on the XFMR-2 window.
  - Approvals are kept in the browser only, until accounts exist (RG-062). Rerun `just drafts-export` whenever `src/preview/alpha.ts` changes.
- RG-202 adds the vendor scorecard on `feat/vendor-scorecard` ([ADR 0008](decisions/0008-vendor-scorecard.md)):
  - `releasegate_graph.insights.vendor_scorecard` counts, for each vendor, the PO revisions reissued, on hold, cancelled or not executed, and the review comments and submittals filed under packages that only it supplies. Each count lists its documents with sha256 and printed text. There is no score.
  - The projection now keeps each PO revision's status and signature text (`status_quote`, `executed_quote`), so a hold can be cited from the graph.
  - It is served as `GET /v1/graph/vendors/scorecard`, the MCP tool `graph_vendor_scorecard` (14 tools now), the `scorecard` list of the graph snapshot, and the `/vendors` page. `/graph?project=…&node=…` opens a cited document in the graph.
  - On the synthetic projects: 7 PO reissues across 4 vendors, 21 review comment and 60 submittal documents, and no hold, cancellation or unsigned revision. Rerun `just graph-export` whenever the projection or `data/synthetic` changes.
- RG-203 adds the release calendar on `feat/calendar-feed` ([ADR 0009](decisions/0009-release-calendar.md)):
  - `releasegate_actions.calendar` turns envelopes from any packages of a project into all-day events: each hand-off due date for its role (identical hand-offs merged), and each release window's latest and optimistic release dates with the days left or the days since it closed. Every event cites its evidence. A window with no date is listed in `skipped` and never guessed.
  - `to_ics` writes RFC 5545. The UID leaves out the date, so a subscribed calendar moves the entry when a re-run moves the date. Every output is parsed back with `icalendar` in the tests.
  - It is served as `POST /v1/calendar` (JSON), `POST /v1/calendar/ics` (`text/calendar`), the MCP tool `calendar_events` (15 tools now), and the `/calendar` page with download and `webcal://` subscribe controls. The deployed site serves the preview feed at `/calendar/alpha.ics`.
  - On the Alpha preview: 15 events (5 hand-offs, 5 latest and 5 optimistic release dates). GEN-1's latest release date has passed, and XFMR-2's window gives no date. Rerun `just calendar-export` whenever `src/preview/alpha.ts` changes.
- RG-201 adds hand-off translation on `feat/handoff-translate`. `POST /v1/translate` sends the reason, the evidence needed and the draft question to Sarvam (`mayura:v1`) and checks that every number, date and tag survives. The package page and the review queue show the translation under the English. The deployed API translated a synthetic hand-off into Hindi using `RG_SARVAM_API_KEY`.

## Status by milestone

| Milestone | Items | Merged | Notes |
|---|---|---|---|
| M0 Foundation | 13 | 13 | Complete on 2026-12-03. |
| M1 Synthetic data and answer keys | 13 | 13 | Complete on 2026-12-04. Six projects (Alpha, Beta, Gamma and the case catalog Delta, Epsilon, Zeta), 444 files, labels kept apart, and the key, split and freeze tooling. No answer keys are written yet. |
| M2 Document AI | 18 | 15 | RG-027 to RG-037, RG-040, RG-041, RG-043 and RG-124, with RG-036, RG-037, RG-040, RG-041 and RG-043 in #71. RG-038 and RG-042 are partial (see the backlog); RG-039 is open. |
| M3 Decision engine | 12 | 12 | RG-044 to RG-048 merged; RG-049 to RG-055 in #71. |
| M4 Schedule and priority | 4 | 4 | RG-056 merged; RG-057 to RG-059 in #71. |
| M5 Platform | 10 | 1 | RG-060 API skeleton merged. |
| M6 Web app | 13 | 1 | RG-123 interface preview merged. Views read labeled preview envelopes until RG-064; RG-070 to RG-079 stay open. |
| M7 Evaluation lab | 7 | 3 | RG-082 to RG-084 in #71. RG-085 is partial: the dev split runs in CI, with no frozen dev keys yet. |
| M8 Deployment and security | 5 | 1 | RG-090 one-command stack in #71. RG-089 waits only for a worker image. The web app, the API, the MCP server and Postgres run on paid Render plans; RG-091 stays open. |
| M9 Submission | 5 | 0 | |
| R2 Round 2 | 22 | 2 | RG-101 and RG-102 merged early (#64, #65). |
| Expansion | 6 | 5 | RG-201–205 merged. RG-206 is implemented on `feat/release-evidence-packet` and awaits merge. |

## Merged pull requests

Add one line per merged pull request, newest at the bottom.

| Date (IST) | Item | Pull request | Commits | Notes |
|---|---|---|---|---|
| 2026-12-02 | (setup) | direct push | 1 | Specification, research and agent rules |
| 2026-12-03 | (handover) | #1 | 6 | Build guide, backlog, expansion ideas, progress log, ADRs, attribution guard |
| 2026-12-03 | (handover) | `docs/handoff` | 2 | HANDOFF.md with state, first actions, permissions and kickoff prompt |
| 2026-12-03 | RG-001 Workspace scaffold | #3 | 4 | uv workspace with 8 members, smoke test, justfile |
| 2026-12-03 | RG-002 Continuous integration | #4 | 4 | ruff, pyright strict for packages, CI lint/type/test required on main |
| 2026-12-03 | RG-003 Developer hygiene | #5 | 3 | pre-commit (whitespace, large files, gitleaks), editorconfig, .env.example |
| 2026-12-03 | RG-004 Core identifiers and enums | #6 | 3 | enums from SPEC §5-§8, Disposition.parse, ULID and content ids |
| 2026-12-03 | RG-005 Evidence and envelope models (`releasegate/1.0`) | #7 | 4 | Evidence, Finding, Handoff, ModelUsage, Envelope; committed JSON Schemas; SPEC §8 golden |
| 2026-12-03 | RG-006 Units and electrical notation | #8 | 4 | quantity/range parser, electrical notation parsers, 150+ table cases, property tests |
| 2026-12-03 | RG-007 Release-critical attribute catalog | #9 | 3 | catalog schema/loader; 7 YAML catalogs covering every SPEC §4.3 attribute |
| 2026-12-03 | RG-008 Project policy schema | #10 | 4 | Policy model, YAML loader with file:line errors and line-cited policy evidence, 3 example policies |
| 2026-12-03 | RG-009 Database foundation | #11 | 4 | SQLAlchemy base/sessions/settings, Alembic in-package, tenancy+document tables, PG16 CI service |
| 2026-12-03 | RG-010 Domain tables | #12 | 4 | procurement, submittal, authority, commercial, schedule and extraction tables (migrations 0003-0005) |
| 2026-12-03 | RG-011 Event store and versioned verdicts | #13 | 4 | append-only events (trigger), runs, versioned verdicts with snapshot hash, replay helper |
| 2026-12-03 | RG-012 Content-addressed object storage | #14 | 3 | sha256-addressed local and S3 stores, dedup verified against MinIO in CI |
| 2026-12-03 | RG-013 Infrastructure services in Compose | #15 | 2 | compose with healthy Postgres 16, Redis, MinIO; just infra-up/down/test-infra |
| 2026-12-03 | RG-014 Synthetic world registry | #16 | 5 | releasegate-synth package: registry models, deny-list of real companies, seeded world generator with pinned fingerprint; root test keeps product code away from the generator and answer keys |
| 2026-12-03 | RG-015 Purchase order renderer | #17 | 4 | PurchaseOrder model, layouts A (Letter, sans) and B (A4, serif amendment), revision series with unsigned, hold, release and cancel steps; deterministic PDFs with text layers |
| 2026-12-03 | RG-016 Submittal and transmittal renderer | #18 | 5 | Submittal model with layouts A (drawing set, title block) and B (product data), transmittals in two layouts, vector stamps for all five dispositions with stamp revision independent of sheet revision |
| 2026-12-03 | RG-017 Degraded scan variants | #19 | 3 | flatbed and fax scans and phone photos in three severities (severe expects needs_human); handwritten initials, dates, revisions and ticks on stamps |
| 2026-12-03 | RG-018 Authority, delegation and contract documents | #20 | 3 | authority matrix xlsx, delegation letters (PDF and email) for valid, expired, future-dated, out-of-scope and over-value cases, contract excerpts and addenda |
| 2026-12-03 | RG-019 Quotes and emails | #21 | 4 | quotes with lead-time ranges and all clock bases in three wordings, threaded .eml with quoted replies and attachments, closure, early release and conflicting date emails |
| 2026-12-03 | RG-020 Schedule artifacts | #22 | 5 | P6 XER, MS Project XML and P&D log writers share one generator CPM; xerparser reads back every float. |
| 2026-12-04 | RG-021 Scenario language | #23 | 6 | Package scenarios and project files in YAML render to a document folder with a hash manifest; labels go to a separate root. |
| 2026-12-04 | RG-022 Project Alpha | #24 | 4 | Six Alpha package scenarios rendered to 58 files (2.6 MB) with a manifest and separate labels; a test keeps the committed set current. |
| 2026-12-04 | RG-123 Interface preview | #26 | 26 | Next.js app in apps/web: 3D overview, board, package proof trace with evidence viewer, config diff, review, priority and policy views on preview envelopes cited to the committed Alpha set; web CI job; apps/web excluded from the uv workspace. |
| 2026-12-04 | RG-023 Projects Beta and Gamma | #25 | 7 | Beta (6 packages, vendors 5-7, layout B, its own policy) and Gamma (5 owner-furnished packages, owner approvals, layout B). Alpha moved to layout A throughout so no layout is shared. Single-layout documents (contract, authority matrix, delegation, addendum) are shared by all projects. |
| 2026-12-04 | RG-024 Adversarial case catalog | #27 | 6 | 39 case folders in three new projects: Delta (native, layout A), Epsilon (scans and faxes, layout B) and Zeta (phone photos, mixed layouts). Each of cases 1-12 appears in at least three formats; the three projects share a baseline policy. Adding the projects to the world changed its fingerprint but not Alpha, Beta or Gamma. |
| 2026-12-04 | RG-025 Answer keys, splits and freezing | #28 | 5 | Answer-key schema, an authoring command that reads only the documents manifest, splits by project (dev Alpha/Beta/Delta, calibration Gamma/Epsilon, held-out Zeta) and author, and FROZEN.sha256 with verify, freeze and correct. No keys are written yet; held-out keys need an author who does not write rules code. |
| 2026-12-04 | RG-026 Data documentation | #29 | 2 | docs/DATA.md: rebuild commands for all six sets, generator layers, labels, deny-list, splits, the five rules that keep keys independent, and public sources. |
| 2026-12-04 | RG-027 Page model and native PDF text | #30 | 3 | Page and word model in PDF points (top-left origin) with lines grouped by vertical overlap; PyMuPDF text layer; page PNGs cached by sha256, page and dpi. |
| 2026-12-04 | RG-028 Model client | #31 | 4 | ModelClient in packages/docai/llm: task router from RG_MODEL_* settings, JSON-schema structured output via output_config.format (forced tool_choice is rejected by current Sonnet and Opus), SDK timeout and retries, ModelUsage metering with a configurable price table, sha256-keyed record-and-replay cassettes; all tests use a fake transport. |
| 2026-12-04 | (deploy) Web preview on Render | #32 | 4 | render.yaml Blueprint for the web app on Render's free plan, auto-deployed from `main` after CI; live at https://releasegate.pallabdas.me (a Namecheap CNAME to releasegate-web.onrender.com). Groundwork for RG-091, which stays open. |
| 2026-12-04 | RG-029 Prompt registry | #33 | 3 | Prompts as packages/docai/prompts/<id>.md with YAML front matter (id, version, task, description, effort, max_tokens); prompts.lock holds the sha256 of every released version; check fails on an edit without a version bump (a test runs it, so CI fails); ModelClient.call requires a registered Prompt and records its id, version and hash. |
| 2026-12-04 | RG-030 Document classifier | #34 | 4 | Classifier in releasegate_docai.classify: schedules by format, weighted heading and vocabulary cues with evidence-based confidence, email kept as email unless authorization or delegation cues are decisive, Haiku fallback kept only when its quote is grounded. Dev and calibration: 323/323 readable documents right, 0 wrong, 15 scans and photos unknown until OCR (RG-038). |
| 2026-12-04 | RG-124 Domain record models | #35 | 2 | `releasegate_core.records`: Grounded[T] values with evidence, records for every SPEC §9 fact type, PackageRecords per package, ExtractionIssue for dropped values. Added to the backlog so extractors and rules can be built in parallel. |
| 2026-12-04 | (web) Landing hero redesign | #36 | 6 | The hero lineup is now a glTF model built by a Blender script from the SWGR-A Rev B data (`apps/web/scripts/blender/switchgear.py`, about 400 KB compressed), lit with a key spot, contact shadows, a reflective floor and postprocessing. The callout uses a leader line, and proof and hand-off crops no longer cut through words. No backlog item; web preview only. |
| 2026-12-04 | RG-044 Rule framework | #38 | 5 | RuleResult that cannot pass or fail without evidence (type and runtime), Rule base, RuleContext with injected policy and setting citations, registry running R1-R10 into a ProofTrace where missing or broken rules are unresolved. |
| 2026-12-04 | RG-032 Spreadsheet ingestion | #39 | 4 | xlsx and csv cells cite sheet, row, column and displayed text; header detection below title rows; typed reads that return issues for ambiguous cells and None for blanks; all synthetic workbooks fully cited. |
| 2026-12-04 | RG-056 Calendar engine | #37 | 5 | WorkCalendar from policy calendars: workday arithmetic, calendar and working week conversion rounding toward earlier release, BasisNeeded for an unstated week type; table and hypothesis property tests. |
| 2026-12-04 | (web) Hero framing at every screen size | #41 | 3 | The camera keeps a constant horizontal view on wide screens, the copy column is narrower, and below 1024 px the stage stacks above the copy. Checked from 375 to 1920 px wide. No backlog item; web preview only. |
| 2026-12-04 | RG-031 Table extraction | #42 | 4 | Ruled tables from PyMuPDF and borderless ones from word alignment, cells built from page words with boxes, heading roles and table kinds, label pairs mapped to the catalog; 571/571 labelled attributes on native Alpha and Beta reach a key (ADR 0002). |
| 2026-12-04 | RG-034 Grounding guard | #40 | 5 | Values kept only when printed: token matching that never fuzzes digits, unit-aware equivalence, exact quotes with union boxes and OCR confidence, label proximity, plain-text grounding, per-field kept and dropped counts; six invented values dropped on Alpha. |
| 2026-12-04 | RG-033 Email ingestion | #43 | 5 | `.eml` and `.msg` with zone-aware dates (no zone is an issue, never a guess), new-text spans that exclude quoted replies, forward headers and signatures, recursive attachments linked to the parent, and threads rebuilt from reply links and UTC send time; all 46 synthetic emails read with no issue. |
| 2026-12-04 | RG-060 API skeleton | #44 | 7 | FastAPI factory with RG_ settings; /healthz and /readyz (database and object store, bounded timeouts, 503 problem); X-Request-ID on every response; RFC 9457 problems incl. generic 500; OpenAPI document committed and checked |
| 2026-12-04 | Render paid plans and API service (towards RG-091) | #45 | 4 | Web moved off the free plan to 1 CPU/2 GB; API on 2 CPU/4 GB with a 10 GB upload disk, migrations before each deploy; Postgres 16 on 0.5 CPU/1 GB, private network only; postgres:// URLs opened with psycopg |
| 2026-12-04 | RG-045 resolve_controlling_records | #46 | 5 | Revision chains ordered by supersession, labels, then dates, with date checks; controlling PO = latest executed; reviewed submittal = latest stamped, superseded-without-review flagged; ambiguity gives needs_human with role hand-offs |
| 2026-12-04 | RG-046 match_configuration | #48 | 6 | Tool 3 match_configuration: per-kind value reader, catalog comparison modes, post-approval PO change detection (critical fails, non-critical noted), envelope cited on both sides |
| 2026-12-04 | RG-047 check_authority | #49 | 6 | Tool 4 check_authority: matrix rows by action, type, value and dates; delegations in their own time zone with delegator authority; required roles (EOR, owner for OFCI); unknown on missing matrix or unclear identity |
| 2026-12-04 | RG-048 track_review_notes | #50 | 8 | Tool 5 tracks review notes: policy classification, open, closed and superseded, response linking, and closer authority through check_act. Dev projects checked from labels. |
| 2026-12-04 | (web) Type, logo, favicon and navbars | #52 | 7 | Geist and Geist Mono replace Archivo and IBM Plex Mono; a barrier-gate logo mark with matching icon.svg, favicon.ico and apple-icon.png; the landing navbar keeps only the logo, GitHub and Open the board; the app side rail becomes a slim top bar. No backlog item; web preview only. |
| 2026-12-04 | RG-035 Purchase order extractor | #47 | 7 | Label-driven PO extraction (not tied to one layout): header, revision, status and execution from signals that must agree, lines, catalog attributes with shared-label splits; 255/255 header fields and 884/884 attributes on the 53 native dev and calibration POs, full unsigned/hold/release/cancel series in both layouts. Rotated watermark words no longer merge text lines. |
| 2026-12-04 | (web) Sidebar, compact navbar and panel elements | #53 | 7 | App navigation moves into a left sidebar with drawn icons; the landing navbar is a compact centered pill; decision counts and board filters are lit annunciator windows; paper buttons carry a pilot lamp; the specialists are drawn as a one-line diagram; the closing call to action lifts a barrier gate on hover or focus. No backlog item; web preview only. |
| 2026-12-04 | (web) Command menu and count-back meter | #54 | 4 | Cmd+K or Ctrl+K opens a command menu that jumps to any package, opens a cited document at its first citation, or moves between pages; the release-window section counts back from 343 days to 9 on a seven-segment panel meter. Both are adapted from 21st.dev community components and credited in the README. No backlog item; web preview only. |
| 2026-12-04 | (web) Hero and section placement | #55 | 4 | The overview hero copy is centered beside the switchgear lineup instead of pinned to the bottom of the screen; the release-window section sets the count-back meter beside the slack chart; the envelope card stays in view beside Amber's tool chain. No backlog item; web preview only. |
| 2026-12-05 | RG-126 Analytics view | #60 | 8 | `/analytics` charts counted by code from the preview envelopes, `policies/alpha.yaml` and the corpus manifests: decision mix, release runway against the fast end of each quote, a rule-by-package outcome grid, cost of delay by hand-off role, confidence against the policy floor, citation sources and files per project. Hover tooltips, keyboard focus and a table under every chart. |
| 2026-12-05 | RG-118 Evidence graph (partial) | #61 | 26 | `packages/graph` projects all six synthetic projects into Neo4j (608 nodes, 818 edges) with a re-runnable sync; read-only `/v1/graph` routes with 503 without Neo4j; Neo4j in compose, CI and as a Render private service synced on each API deploy; `/graph` explorer with filters, search, two-link reach, Alpha preview overlay and graph panels, falling back to a committed snapshot. Verdicts join the graph after RG-064, so RG-118 stays open. |
| 2026-12-05 | RG-201 Hand-off translation | #62 | 8 | Sarvam `mayura:v1` translation of hand-off wording into ten Indian languages through `POST /v1/translate`, with a value guard that names any number, date or tag the translation lost; quotes are never sent; 503 without `RG_SARVAM_API_KEY`. Tested against a stand-in; no live Sarvam call yet. |
| 2026-12-05 | RG-065 MCP server (partial) | #63 | 8 | Read-only MCP server on the official SDK over stdio and streamable HTTP with a bearer token: document tools, specialists 2 to 5 over a `PackageRecords` snapshot, and six graph tools reading Neo4j or the project folders. Tools 1 and 6 to 8 register as they land. |
| 2026-12-05 | RG-101 `draft_actions` engine | #64 | 8 | `packages/actions` drafts release letters, resubmittal requests, approval requests and RFIs from envelopes by fixed templates, every point cited; drafts can only be `draft`, and socket-blocking tests prove nothing is sent. Served over MCP and `POST /v1/drafts`. |
| 2026-12-05 | RG-102 Draft review UI | #65 | 11 | `/drafts` lists each preview package's drafts to edit, check against their citations and approve under a name; copy, `.eml` and `.txt` unlock only after approval and any edit voids it; nothing is sent. The snapshot is the engine's own output (`just drafts-export`), and the preview envelopes now meet the contract. |
| 2026-12-05 | RG-202 Vendor delivery-risk scorecard | #66 | 13 | `vendor_scorecard` counts each vendor's PO reissues, holds, cancellations and unsigned revisions, and the review comments and submittals on packages only it supplies, each count listing its documents with sha256 and printed text; no score. Served over Neo4j, the API, MCP, the graph snapshot and `/vendors`. |
| 2026-12-05 | RG-203 Release calendar feed | #67 | 15 | Hand-off due dates and release window dates as cited all-day events, merged across envelopes; RFC 5545 output with date-free UIDs, parsed back by `icalendar` in tests. Served over `POST /v1/calendar` and `/ics`, the MCP tool `calendar_events`, the `/calendar` page and the `/calendar/alpha.ics` feed. |
| 2026-12-05 | (deploy) Evidence graph on Neo4j AuraDB | #68 | 3 | The Render Neo4j service never started: its generated password contained `/`, which `NEO4J_AUTH` rejects. Every API deploy since #61 then failed in its pre-deploy sync, so production stayed on #47. The API and MCP now read Neo4j AuraDB Free (`c83b5229`) over TLS, with the password set in the Render dashboard. The Render service is removed from the Blueprint, and a failed graph sync no longer blocks a deploy. Synced from a developer machine: 608 nodes, 818 edges. |
| 2026-12-05 | RG-204 Cited revision comparison | #69 | 2 | An opt-in REST and MCP view compares two controlling-record envelopes and keeps both sets of evidence, unresolved observations and hand-offs. Enable with `RG_REVISION_COMPARISON_ENABLED=true`. |
| 2026-12-05 | RG-205 Weekly executive release brief | #70 | 2 | An opt-in REST and MCP view summarizes existing readiness verdicts, hand-offs and cited release dates for seven days. The API also renders email-ready text. Enable with `RG_EXECUTIVE_BRIEF_ENABLED=true`. |
| 2026-12-06 | (web) Inter type and compact buttons | #72 | 5 | Inter with its optical size axis replaces Geist for sans text; headlines track at -0.04em and section leads use a quieter type-lead style; buttons become 40 px rectangles with an 8 px radius, solid white primary and translucent secondary, with a hover arrow in place of the pilot lamp; navigation and footer links stay gray until pointed at. No backlog item; web preview only. |
