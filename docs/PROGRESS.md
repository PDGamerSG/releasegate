# Progress log

This file is the memory between working sessions. Read it first in every session. Update it in every pull request, and at the end of every session. The rules for it are in [BUILD_GUIDE §13](BUILD_GUIDE.md#13-progress-and-handover).

## Now

- **In progress:** M2 Document AI
- **Branch:** one branch per backlog item, as named in `BACKLOG.md`

## Next

1. RG-035 · Purchase order extractor
2. RG-036 · Submittal and transmittal extractor
3. RG-060 · API skeleton

## Blocked

- Live model extraction and live evaluation runs need an `ANTHROPIC_API_KEY` in a local `.env`. It was requested on 2026-12-03 and not yet provided. Everything else runs offline from recorded responses, so building continues.

## Open questions for the owner

- Please provide an `ANTHROPIC_API_KEY` for the local `.env` (never committed).
- Division: Students or Professionals?
- Names and affiliations of all team members, for the Devpost submission.
- License for the code. Note: `xerparser`, which SPEC §12 and RG-042 plan to use for P6 import, is GPL-3.0 (today it is only a test dependency), and PyMuPDF is AGPL-3.0. If the chosen license is not GPL-compatible, RG-042 will need its own XER reader.
- Who writes the held-out answer keys for Project Zeta (RG-025)? It must not be whoever writes the rules code. They run `uv run python -m eval.author` for each Zeta package (see `eval/README.md`), and a check rejects held-out keys from a rules author.
- Cloud hosts: on 2026-12-04 the owner chose Render, on the owner's account, and the web preview is live there. Still open for RG-091: the Postgres host (Neon or Render Postgres) and object storage (R2 or S3), and who owns those accounts.

## Status by milestone

| Milestone | Items | Merged | Notes |
|---|---|---|---|
| M0 Foundation | 13 | 13 | Complete on 2026-12-03. |
| M1 Synthetic data and answer keys | 13 | 13 | Complete on 2026-12-04. Six projects (Alpha, Beta, Gamma and the case catalog Delta, Epsilon, Zeta), 444 files, labels kept apart, and the key, split and freeze tooling. No answer keys are written yet. |
| M2 Document AI | 17 | 9 | RG-027 to RG-034 and RG-124 merged. |
| M3 Decision engine | 12 | 1 | RG-044 rule framework merged. |
| M4 Schedule and priority | 4 | 1 | RG-056 calendar engine merged. |
| M5 Platform | 10 | 0 | |
| M6 Web app | 13 | 1 | RG-123 interface preview merged. Views read labeled preview envelopes until RG-064; RG-070 to RG-079 stay open. |
| M7 Evaluation lab | 7 | 0 | |
| M8 Deployment and security | 5 | 0 | |
| M9 Submission | 5 | 0 | |
| R2 Round 2 | 22 | 0 | |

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
