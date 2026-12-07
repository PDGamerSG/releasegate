# ReleaseGate build backlog

This is every planned pull request, in build order. **Each item is exactly one pull request.** Build them with the loop in [`BUILD_GUIDE.md`](BUILD_GUIDE.md#5-the-work-loop-one-backlog-item--one-pull-request). The product behind each item is specified in [`SPEC.md`](SPEC.md).

## How to read an item

```
- [ ] RG-046 · match_configuration                  ← tick when merged
  - Branch: feat/rules-match-configuration · Depends: RG-006, RG-007, RG-044
  - Commits (3): first commit · second commit · third commit     ← planned minimum
  - Builds: what the pull request contains
  - Done when: checks that must pass before merging
```

**Rules for using this backlog:**
- **Commits** is the planned minimum. Add commits when the work really has more steps. Never pad (see [BUILD_GUIDE §6](BUILD_GUIDE.md#6-commit-rules)).
- **Depends** lists items that must be merged first.
- Do not renumber items. Add new work at the end of its section with the next free ID. Ideas from [`EXPANSION.md`](EXPANSION.md) start at `RG-201`.
- If an item turns out too large for one reviewable pull request (more than about 600 changed lines, not counting fixtures), split it into `RG-046a`, `RG-046b` and so on, and note the split here.

## Totals

| Milestone | Target day (IST) | Items | Planned commits |
|---|---|---|---|
| M0 Foundation | Thu 3 Dec | 13 | 34 |
| M1 Synthetic data and answer keys | Thu 3 – Fri 4 Dec | 13 | 33 |
| M2 Document AI | Thu 3 – Fri 4 Dec | 17 | 43 |
| M3 Decision engine | Fri 4 Dec | 12 | 35 |
| M4 Schedule and priority | Fri 4 – Sat 5 Dec | 4 | 12 |
| M5 Platform: API, workers, MCP | Fri 4 – Sat 5 Dec | 10 | 26 |
| M6 Web app | Sat 5 Dec | 13 | 57 |
| M7 Evaluation lab | Fri 4 – Sun 6 Dec | 7 | 16 |
| M8 Deployment and security | Sat 5 Dec | 5 | 14 |
| M9 Submission | Sun 6 Dec | 5 | 8 |
| **Round 1 total** | **by 6 Dec 20:00 IST** | **99** | **278** |
| R2 Round 2 | 7–17 Dec | 22 | 55 |
| **All planned** | | **121** | **333** |

Even if the cut order in [SPEC §20](SPEC.md#20-build-plan) is applied, Round 1 stays well above 150 commits.

---

## M0 · Foundation (Thu 3 Dec)

- [x] **RG-001 · Workspace scaffold**
  - Branch: `chore/workspace-scaffold` · Depends: none
  - Commits (3): root `pyproject.toml` with uv workspace members · empty `packages/*` and `apps/*` Python packages, each with a README stating its purpose · `justfile` with `lint`, `typecheck`, `test`, `up` recipes
  - Builds: the layout from [SPEC §12](SPEC.md#12-repository-layout), with Python 3.12 pinned in `.python-version`.
  - Done when: on a clean clone, `uv sync`, `uv run pytest` (one smoke test) and `ruff check` all pass.

- [x] **RG-002 · Continuous integration**
  - Branch: `ci/lint-type-test` · Depends: RG-001
  - Commits (3): ruff and pyright configuration (strict for `packages/`) · GitHub Actions workflow for lint, type check and test, with uv caching · CI badge and a "Checks" section in README
  - Done when: the workflow runs on every pull request and is required before merging.

- [x] **RG-003 · Developer hygiene**
  - Branch: `chore/dev-hygiene` · Depends: RG-001
  - Commits (2): pre-commit config (ruff, end-of-file, large-file guard, gitleaks) and `.editorconfig` · `.env.example` listing every setting, with comments
  - Done when: `pre-commit run --all-files` passes, and gitleaks finds nothing.

- [x] **RG-004 · Core identifiers and enums**
  - Branch: `feat/core-enums` · Depends: RG-001
  - Commits (2): enums with docstrings for `DecisionStatus`, `RuleStatus`, `DocType`, `Disposition`, `Role`, `PackageType` and `ClockBasis` · ULID-based ID helpers (`run_`, `doc_`, `pkg_` prefixes) with tests
  - Done when: enum values match [SPEC §5–§8](SPEC.md#5-specialist-suite-mcp-tools) exactly. Tests cover parsing and serialization.

- [x] **RG-005 · Evidence and envelope models (`releasegate/1.0`)**
  - Branch: `feat/core-envelope` · Depends: RG-004
  - Commits (3): `Evidence`, `Finding`, `Handoff`, `ModelUsage` and `Envelope` Pydantic models · JSON Schema export script with committed schemas under `packages/core/schemas/` · golden tests, including the SPEC §8 example
  - Done when: the SPEC §8 example validates. A finding without evidence fails validation unless its status is `unresolved`. CI fails if committed schemas are stale.

- [x] **RG-006 · Units and electrical notation**
  - Branch: `feat/core-units` · Depends: RG-001
  - Commits (3): quantity parser for A, kA, V, kV, kVA, MVA, %, Hz, weeks and days · electrical notation parser for forms such as `4000AF/4000AT`, `65 kAIC`, `480Y/277V`, `3PH 4W` and `NEMA 3R` · property tests (round trips and unit equivalence)
  - Done when: more than 100 table-driven cases pass. `kAIC` (device) and `SCCR` (assembly) parse into different fields. Unknown units raise an error and are never guessed.

- [x] **RG-007 · Release-critical attribute catalog**
  - Branch: `feat/core-attribute-catalog` · Depends: RG-006
  - Commits (2): catalog schema and loader · YAML catalogs for switchgear, switchboard, transformer, generator, UPS, PDU and ATS
  - Builds: one comparison mode per attribute (`exact`, `at_least`, `at_most`, `set_equal`, `tolerance`), and a flag marking whether the attribute is release-critical.
  - Done when: every attribute named in [SPEC §4](SPEC.md#4-domain-knowledge-the-product-understands) is in a catalog, and the loader rejects unknown modes.

- [x] **RG-008 · Project policy schema**
  - Branch: `feat/core-policy` · Depends: RG-004
  - Commits (3): Pydantic policy model · YAML loader whose errors name the file and line · example policies for Alpha, Beta and Gamma under `policies/`
  - Builds: blocking-note rules, required approver roles per package type, commercial prerequisites, buffers, transit defaults, the calendar, and whether "For Record Only" permits release.
  - Done when: the three example policies load, and an invalid policy gives a readable error.

- [x] **RG-009 · Database foundation**
  - Branch: `feat/db-foundation` · Depends: RG-001
  - Commits (3): SQLAlchemy 2 base, session handling and settings · Alembic setup with the first migration · tables for `organizations`, `users`, `memberships`, `projects`, `packages`, `documents` and `document_pages`
  - Done when: the migration upgrades and downgrades cleanly against Postgres 16 in CI (service container).

- [x] **RG-010 · Domain tables**
  - Branch: `feat/db-domain-tables` · Depends: RG-009
  - Commits (3): procurement and submittal tables · authority, commercial and schedule tables · `extractions` table with value, unit, location and method columns
  - Done when: the tables match [SPEC §9](SPEC.md#9-data-model), and the migration round-trip test passes.

- [x] **RG-011 · Event store and versioned verdicts**
  - Branch: `feat/db-events-verdicts` · Depends: RG-010
  - Commits (3): append-only `events` table, with a database trigger that rejects UPDATE and DELETE · `verdicts` and `runs` tables with an input snapshot hash · replay helper with tests
  - Done when: a test proves that events cannot be changed, and that replaying a stored snapshot reproduces the stored verdict.

- [x] **RG-012 · Content-addressed object storage**
  - Branch: `feat/core-object-store` · Depends: RG-001
  - Commits (2): storage interface with local and S3-compatible backends · sha256 addressing, deduplication and tests against MinIO
  - Done when: uploading the same bytes twice stores one object and returns the same ID.

- [x] **RG-013 · Infrastructure services in Compose**
  - Branch: `build/compose-infra` · Depends: RG-001
  - Commits (2): `deploy/docker-compose.yml` with Postgres 16, Redis and MinIO, with health checks and named volumes · `just infra-up` and `just infra-down` recipes
  - Done when: `just infra-up` brings up all three services healthy, and the database tests run against them.

## M1 · Synthetic data and answer keys (Thu 3 – Fri 4 Dec)

All generated data is fictional and labeled synthetic. See [SPEC §18](SPEC.md#18-data-and-evaluation-lab).

- [x] **RG-014 · Synthetic world registry**
  - Branch: `data/synthetic-registry` · Depends: RG-004
  - Commits (3): registry models for fictional vendors, people (role plus a fictional name) and projects · generators with a deny-list check against real manufacturer and contractor names · deterministic seeds with tests
  - Done when: every entity has `synthetic: true`, the same seed gives the same world, and no name matches the deny-list.

- [x] **RG-015 · Purchase order renderer**
  - Branch: `data/render-po` · Depends: RG-014, RG-007
  - Commits (3): PO PDF layout A (header, revision block, line table, change log) · PO layout B, in a different vendor style · revision series generator (executed and unsigned revisions, holds, cancellations)
  - Done when: rendered PDFs have a real text layer, and every attribute value in the scenario appears on the page.

- [x] **RG-016 · Submittal and transmittal renderer**
  - Branch: `data/render-submittal` · Depends: RG-014, RG-007
  - Commits (3): submittal sheets with attribute tables and revision letters · transmittal cover sheets · vector review stamps for all five dispositions, with reviewer, role, date and revision
  - Done when: every disposition and revision combination renders, including a stamp whose revision differs from the sheet's revision.

- [x] **RG-017 · Degraded scan variants**
  - Branch: `data/render-scans` · Depends: RG-016
  - Commits (2): raster pipeline (DPI, skew, noise, blur, JPEG artifacts) · phone-photo perspective and handwritten-style initials and dates on stamps
  - Done when: each variant comes in three severities, and the most severe level is labeled so that it is expected to produce `needs_human`.

- [x] **RG-018 · Authority, delegation and contract documents**
  - Branch: `data/render-authority` · Depends: RG-014
  - Commits (2): authority matrix spreadsheet and delegation letters (PDF and email) · contract excerpt PDFs with precedence, shop drawing and early-release clauses
  - Done when: the documents cover expired, future-dated, out-of-scope and over-value delegations.

- [x] **RG-019 · Quotes and emails**
  - Branch: `data/render-quotes-emails` · Depends: RG-014
  - Commits (3): quote PDFs with lead-time ranges and each clock basis (ARO, after approval, after release, ambiguous) · `.eml` generator with threading, quoted replies and attachments · note closures, early-release authorizations and conflicting-date emails
  - Done when: the emails parse with the Python standard library, and each scenario type has at least three wording variants.

- [x] **RG-020 · Schedule artifacts**
  - Branch: `data/render-schedules` · Depends: RG-014
  - Commits (3): P6 XER writer for activities, relationships, calendars and required-on-site dates · MS Project XML writer · P&D log spreadsheet writer
  - Done when: the XER output opens with `xerparser`, and the float values match the generator's CPM calculation.

- [x] **RG-021 · Scenario language**
  - Branch: `data/scenario-dsl` · Depends: RG-015 to RG-020
  - Commits (3): YAML scenario schema describing a package's history · renderer that turns a scenario into a document folder · generator labels written to a separate folder that product code cannot read
  - Done when: one scenario file produces a complete document set, and its labels are stored apart from the documents.

- [x] **RG-022 · Project Alpha**
  - Branch: `data/project-alpha` · Depends: RG-021
  - Commits (2): six package scenarios (SWGR-A blocked by a PO revision, XFMR-2 with an ambiguous lead-time basis, a ready package, a ready_partial package, an open-note package, a package past its window) · rendered set with a manifest
  - Done when: the set matches the demo script in [SPEC §23](SPEC.md#23-demo-script-5-minutes-or-less).

- [x] **RG-023 · Projects Beta and Gamma**
  - Branch: `data/projects-beta-gamma` · Depends: RG-021
  - Commits (2): Beta (different vendors, layouts and policy) · Gamma (an OFCI-heavy project with owner approvals)
  - Done when: each project has 4–8 packages, and no layout is shared with Alpha.

- [x] **RG-024 · Adversarial case catalog**
  - Branch: `data/adversarial-cases` · Depends: RG-021
  - Commits (3): cases 1–4 from SPEC §18 · cases 5–8 · cases 9–12, each in at least three formats
  - Done when: 36 or more case folders exist, each with a one-line description of what it tests.

- [x] **RG-025 · Answer keys, splits and freezing**
  - Branch: `eval/answer-keys` · Depends: RG-005
  - Commits (3): answer-key schema (expected status, failing rules, hand-off role, release date range) · authoring CLI that shows only the documents, never the scenario labels · split manifest (dev, calibration and held-out, split by project and author) with a sha256 freeze file
  - Done when: changing a frozen key fails a check. **Held-out keys are written by someone who does not write rules code.** Dev and calibration may use generator labels.

- [x] **RG-026 · Data documentation**
  - Branch: `docs/data` · Depends: RG-022 to RG-025
  - Commits (1): `docs/DATA.md`, covering how the data is generated, its labeling, the deny-list, the splits, how keys stay independent, and the public sources used
  - Done when: a reader can regenerate every dataset from the commands in the document.

## M2 · Document AI (Thu 3 – Fri 4 Dec)

- [x] **RG-027 · Page model and native PDF text**
  - Branch: `feat/docai-pdf-text` · Depends: RG-005, RG-012
  - Commits (2): page and word model with bounding boxes in PDF points · PyMuPDF extraction with page images cached by hash
  - Done when: words and their bounding boxes on rendered Alpha documents match the renderer's known positions to within 2 points.

- [x] **RG-028 · Model client**
  - Branch: `feat/docai-llm-client` · Depends: RG-005
  - Commits (3): Anthropic client wrapper with a model router, timeouts, retries with backoff, and structured output through tool use · usage, cost and latency metering into `ModelUsage`, using a configurable price table · record-and-replay cassettes, so tests never call the live API
  - Done when: tests run offline from cassettes, and every call produces a `ModelUsage` record.

- [x] **RG-029 · Prompt registry**
  - Branch: `feat/docai-prompt-registry` · Depends: RG-028
  - Commits (2): versioned prompt files under `packages/docai/prompts/`, with metadata · prompt hash recorded on every call, plus a check that a changed prompt has a new version
  - Done when: editing a prompt without bumping its version fails CI.

- [x] **RG-030 · Document classifier**
  - Branch: `feat/docai-classifier` · Depends: RG-027, RG-029
  - Commits (3): heuristic classifier using title, header and keyword cues · Haiku fallback for low-confidence cases · evaluation on all synthetic document types
  - Done when: 98% or more of synthetic documents with readable text are classified correctly, none is given a wrong type, and anything with low confidence (including scans and photos before OCR) is returned as `unknown`, never forced into a type.

- [x] **RG-031 · Table extraction**
  - Branch: `feat/docai-tables` · Depends: RG-027
  - Commits (2): Docling table extraction mapped to the page model · header normalization for PO line and attribute tables
  - Done when: the PO tables from both layouts are recovered with cell bounding boxes.

- [x] **RG-032 · Spreadsheet ingestion**
  - Branch: `feat/docai-spreadsheets` · Depends: RG-005
  - Commits (2): xlsx and csv reader with sheet, row and cell citations · header detection and type coercion, with errors for ambiguous cells
  - Done when: every extracted value cites its sheet, row and column.

- [x] **RG-033 · Email ingestion**
  - Branch: `feat/docai-email` · Depends: RG-005, RG-012
  - Commits (3): `.eml` and `.msg` parsing with headers and normalized dates (time zones) · quoted-reply stripping, so only new text is cited · recursive attachment ingestion, linked to the parent email
  - Done when: thread order is reconstructed correctly, and a citation never points into quoted text.

- [x] **RG-034 · Grounding guard**
  - Branch: `feat/docai-grounding` · Depends: RG-027, RG-006
  - Commits (3): span matcher (normalized whitespace and unit-aware equivalence) · bounding-box resolution for matched spans · drop-and-flag behavior that turns the affected value into `unresolved`, with metrics
  - Done when: a value missing from the page is never kept. Tests include values the model invented on purpose.

- [x] **RG-035 · Purchase order extractor**
  - Branch: `feat/docai-po` · Depends: RG-029, RG-031, RG-034
  - Commits (3): PO header, revision and execution status · line items mapped to catalog attributes · tests on both layouts and all revision series
  - Done when: field accuracy on Alpha POs is 98% or more, and every field is grounded.

- [x] **RG-036 · Submittal and transmittal extractor**
  - Branch: `feat/docai-submittal` · Depends: RG-029, RG-031, RG-034
  - Commits (3): submittal revision and sheet index · attribute tables mapped to the catalog · native stamp text (disposition, reviewer, date, revision)
  - Done when: native stamps are read correctly on every disposition variant.

- [x] **RG-037 · Review note extractor**
  - Branch: `feat/docai-review-notes` · Depends: RG-036, RG-008
  - Commits (2): numbered note extraction with locations · blocking classification, where the model proposes and the policy decides
  - Done when: each note is a separate record, and how it was classified traces back to a policy rule.

- [ ] **RG-038 · OCR path**
  - Branch: `feat/docai-ocr` · Depends: RG-027
  - Commits (2): PaddleOCR PP-OCRv5 wrapper producing the same word model · detection of pages with no text layer, routing them to OCR
  - Done when: scanned Alpha pages produce words with bounding boxes, OCR confidence is carried through, and mild scans and photos join the classifier's 98% measure.
  - Status (6 Dec, partial, PR #71): Tesseract replaces PaddleOCR ([ADR 0013](decisions/0013-ocr-tesseract.md)). Pages with no text layer are OCR'd into the same word model with boxes and confidence, the rules refuse values read below `min_ocr_confidence`, and the API and MCP images and CI install Tesseract. Still open: measuring the classifier on mild scans and photos against the 98% bar.

- [ ] **RG-039 · Stamp reader**
  - Branch: `feat/docai-stamp-reader` · Depends: RG-036, RG-038
  - Commits (3): stamp region detection · vision-model reading of the ticked disposition, initials, date and revision · cross-check against OCR, where disagreement gives `unresolved`
  - Done when: on the degraded-scan set, no stamp is read with the wrong disposition, and unreadable stamps give `needs_human`.

- [x] **RG-040 · Quote extractor**
  - Branch: `feat/docai-quotes` · Depends: RG-029, RG-034
  - Commits (2): lead-time range, clock basis, validity, transit and Incoterms · ambiguity detection that produces the supplier question
  - Done when: a quote with an ambiguous basis is always flagged, and never assigned a basis.

- [x] **RG-041 · Authority and delegation extractor**
  - Branch: `feat/docai-authority` · Depends: RG-032, RG-033, RG-034
  - Commits (2): authority matrix rows · delegation letters and emails with start date, end date, scope and value limit
  - Done when: every delegation in the synthetic set is extracted with its date window.

- [ ] **RG-042 · Schedule importers**
  - Branch: `feat/schedule-importers` · Depends: RG-032
  - Commits (3): P6 XER import through `xerparser` · MS Project XML import · P&D log spreadsheet import, with row citations
  - Done when: all three formats produce the same activity records for the same synthetic project.
  - Status (6 Dec, partial, PR #71): P6 XER and MS Project XML import into the same activity records, checked on every synthetic schedule. Still open: the P&D log spreadsheet importer.

- [x] **RG-043 · Ingestion pipeline and `ingest_documents`**
  - Branch: `feat/docai-pipeline` · Depends: RG-030 to RG-042, RG-011
  - Commits (3): pipeline (deduplicate, classify, route, extract, ground, persist) · idempotent re-runs keyed by document hash and prompt version · `ingest_documents` service function returning the envelope
  - Done when: ingesting Alpha twice makes no new model calls the second time, and every record cites its source.

- [x] **RG-124 · Domain record models**
  - Branch: `feat/core-records` · Depends: RG-005, RG-007
  - Commits (2): grounded value and record models in `releasegate_core.records` · documentation
  - Builds: the typed contract between the extractors (RG-035 to RG-042) and the decision tools (RG-045 to RG-059), added so both sides can be built in parallel against one model.
  - Done when: every decidable field is a grounded value with evidence, unreadable values are `None`, and the records round-trip through JSON.

## M3 · Decision engine (Fri 4 Dec)

- [x] **RG-044 · Rule framework**
  - Branch: `feat/rules-framework` · Depends: RG-005, RG-008
  - Commits (3): `Rule` interface and `RuleResult` with evidence · registry and proof-trace builder · policy injection and per-rule configuration
  - Done when: a rule cannot return `pass` or `fail` without evidence, which is enforced by type and by test.

- [x] **RG-045 · `resolve_controlling_records`**
  - Branch: `feat/rules-controlling-records` · Depends: RG-044, RG-010
  - Commits (3): PO supersession chain (explicit references, executed status, date) · submittal revision chain · contract precedence and ambiguity, giving `needs_human`
  - Done when: every revision-chain case in the adversarial catalog resolves correctly or abstains.

- [x] **RG-046 · `match_configuration`**
  - Branch: `feat/rules-match-configuration` · Depends: RG-006, RG-007, RG-044
  - Commits (3): attribute comparison using the catalog's comparison modes · detection of PO changes made after the approval date · a result with citations on both sides for each attribute
  - Done when: critical and non-critical post-approval changes are told apart, and a missing attribute gives `unresolved`.

- [x] **RG-047 · `check_authority`**
  - Branch: `feat/rules-check-authority` · Depends: RG-044, RG-041
  - Commits (3): authority matrix lookup by role, package type, value and scope · delegation date windows with time zones · required roles (EOR, and owner for OFCI)
  - Done when: a delegation that expired the day before signing fails, and a missing matrix gives `unresolved`.

- [x] **RG-048 · `track_review_notes`**
  - Branch: `feat/rules-review-notes` · Depends: RG-044, RG-037
  - Commits (3): note lifecycle (open, closed, superseded) · linking closure evidence from emails, revised sheets and RFIs · checking the closer's authority
  - Done when: a closure from an unauthorized person does not close the note.

- [x] **RG-049 · Rules R1–R3**
  - Branch: `feat/rules-r1-r3` · Depends: RG-045
  - Commits (3): R1, the controlling PO revision is executed · R2, the controlling submittal revision is identified · R3, the disposition permits fabrication
  - Done when: each rule has pass, fail and unresolved tests, taken from [SPEC §6](SPEC.md#6-release-decision-rules).

- [x] **RG-050 · Rules R4–R6**
  - Branch: `feat/rules-r4-r6` · Depends: RG-046, RG-047, RG-048
  - Commits (3): R4, approved-as-noted notes are closed · R5, the configuration matches · R6, approver authority
  - Done when: each rule has pass, fail and unresolved tests.

- [x] **RG-051 · Rules R7–R10**
  - Branch: `feat/rules-r7-r10` · Depends: RG-044
  - Commits (4): R7, later addenda · R8, commercial prerequisites (optional by policy) · R9, early or partial release scope · R10, evidence completeness
  - Done when: R9 produces an exact released scope, and R10 catches any prerequisite without a source.

- [x] **RG-052 · Decision aggregator and invariants**
  - Branch: `feat/rules-aggregator` · Depends: RG-049 to RG-051
  - Commits (3): status aggregation (blocked, needs_human, ready_partial, ready) · listing every failing rule, not just the first · `hypothesis` invariant: no combination of inputs yields `ready` unless every rule passes with evidence
  - Done when: the invariant test runs 10,000 or more generated examples in CI.

- [x] **RG-053 · Confidence model**
  - Branch: `feat/rules-confidence` · Depends: RG-052, RG-034
  - Commits (2): confidence built from grounding, extraction agreement, rule determinism and completeness · `confidence_basis` codes, with documentation
  - Done when: confidence never comes from model self-rating, and it is monotonic in the evidence quality signals.

- [x] **RG-054 · Hand-off builder**
  - Branch: `feat/rules-handoff` · Depends: RG-052
  - Commits (2): role selection for each failing or unresolved rule · question and evidence-needed templates, with variables filled from the findings
  - Done when: every `blocked` and `needs_human` verdict in the synthetic set carries a hand-off.

- [x] **RG-055 · `check_release_readiness` service**
  - Branch: `feat/rules-readiness-service` · Depends: RG-052 to RG-054, RG-011
  - Commits (3): orchestration of tools 2–5 and the rules · versioned verdict persistence with the input snapshot hash · replay endpoint logic, with a test that replays every Alpha verdict
  - Done when: the Alpha verdicts match the demo script, and replays are identical.

## M4 · Schedule and priority (Fri 4 – Sat 5 Dec)

- [x] **RG-056 · Calendar engine**
  - Branch: `feat/schedule-calendars` · Depends: RG-006
  - Commits (3): working-day calendars with holidays · conversion between calendar weeks and working weeks · `hypothesis` property tests (adding then subtracting is identity, and results are monotonic)
  - Done when: an unstated week type raises a typed "basis needed" result, and never defaults silently.

- [x] **RG-057 · `compute_release_window`**
  - Branch: `feat/schedule-release-window` · Depends: RG-056, RG-040
  - Commits (3): conservative and optimistic dates for each clock basis · review-cycle handling when a resubmittal is needed · output with every input cited and policy defaults labeled `assumption`
  - Done when: hand-calculated cases from [SPEC §7.1](SPEC.md#71-release-window-compute_release_window) pass, including negative slack.

- [x] **RG-058 · Critical path and float**
  - Branch: `feat/schedule-cpm` · Depends: RG-042
  - Commits (3): CPM forward and backward pass over the imported network · float calculation with calendars · check against the float values stored in the XER, with a mismatch warning
  - Done when: the float values match the generator's for every synthetic schedule.

- [x] **RG-059 · `rank_release_priority`**
  - Branch: `feat/schedule-priority` · Depends: RG-055, RG-057, RG-058
  - Commits (3): sort keys from [SPEC §7.2](SPEC.md#72-priority-rank_release_priority) · next action, owner role and due date for each row · ranking across projects
  - Done when: the order is stable and deterministic, and ties are broken by package ID.

## M5 · Platform: API, workers, MCP (Fri 4 – Sat 5 Dec)

- [x] **RG-060 · API skeleton**
  - Branch: `feat/api-skeleton` · Depends: RG-009
  - Commits (2): FastAPI app with settings, health and readiness endpoints, and request IDs · RFC 9457 problem-details error handling, with the OpenAPI document committed
  - Done when: `/healthz` and `/readyz` work, and the OpenAPI document is published at `/docs`.

- [ ] **RG-061 · Authentication and tenancy**
  - Branch: `feat/api-auth` · Depends: RG-060
  - Commits (3): hashed API tokens · organization and project scoping on every query · roles (buyer, engineer, pm, owner_rep, viewer), with an OIDC-ready interface
  - Done when: a token from one organization cannot read another's data. A test checks this on every route.

- [ ] **RG-062 · Projects, packages and documents endpoints**
  - Branch: `feat/api-documents` · Depends: RG-061, RG-012
  - Commits (3): project and package CRUD · multipart upload to object storage, with the hash returned · document detail with pages and extractions
  - Done when: the endpoints are covered by API tests, and uploads larger than the configured limit are rejected.

- [ ] **RG-063 · Worker queue**
  - Branch: `feat/worker-queue` · Depends: RG-043, RG-013
  - Commits (3): Dramatiq broker on Redis, with ingestion jobs · idempotency keys, retries and a dead-letter queue · job status endpoint
  - Done when: killing a worker mid-job leads to a clean retry with no duplicate records.

- [ ] **RG-064 · Decision endpoints**
  - Branch: `feat/api-decisions` · Depends: RG-055, RG-057, RG-059, RG-062
  - Commits (3): readiness and window endpoints · priority and verdict endpoints · replay endpoint
  - Done when: every route in [SPEC §13](SPEC.md#13-apis) for Round 1 exists and returns the envelope.

- [ ] **RG-065 · MCP server**
  - Branch: `feat/mcp-server` · Depends: RG-064
  - Commits (3): FastMCP server exposing tools 1–8 · stdio and streamable HTTP transports · bearer-token authentication for HTTP
  - Done when: Claude Desktop, configured with the example config, can call every tool against the seeded data.
  - Status (5 Dec, partial, started before RG-064 because the brief requires an MCP server):
    - Done on `feat/mcp-server`:
      - stdio and streamable HTTP transports, and bearer-token authentication for HTTP;
      - read-only tools for document classification, PO extraction, tools 2 to 5 over a `PackageRecords` snapshot, and the evidence graph;
      - `releasegate-mcp` added to `render.yaml` ([ADR 0006](decisions/0006-mcp-server.md)).
    - Done since (6 Dec, PR #71): tools 1 and 6 to 8 (`ingest_documents`, `check_release_readiness`, `compute_release_window`, `rank_release_priority`), plus `draft_actions` and the calendar.
    - Still open:
      - reading stored records by `project_id`, `package_id` and `as_of` once RG-064 exists;
      - the Claude Desktop check against seeded data.

- [ ] **RG-066 · MCP tool polish**
  - Branch: `feat/mcp-polish` · Depends: RG-065
  - Commits (2): tool descriptions, input and output schemas, and examples written for agent tool choice · an MCP Inspector smoke test in CI, and `docs/MCP.md` with client configs
  - Done when: CI lists the tools and calls each one successfully.

- [ ] **RG-067 · Run metrics**
  - Branch: `feat/api-run-metrics` · Depends: RG-028, RG-064
  - Commits (2): per-run aggregation of model usage, cost and latency · `/v1/runs/{id}/usage`, plus p50 and p95 summaries
  - Done when: every envelope's `model_usage` adds up to its run total.

- [ ] **RG-068 · Observability**
  - Branch: `feat/obs-tracing` · Depends: RG-064
  - Commits (3): OpenTelemetry spans for each request, tool, model call and rule · Langfuse integration for model traces (optional through settings) · structured JSON logs that redact document text and secrets
  - Done when: one readiness request yields a single trace covering every step.

- [ ] **RG-069 · Seed command**
  - Branch: `feat/api-seed` · Depends: RG-022, RG-023, RG-063
  - Commits (2): `releasegate seed` loads Alpha, Beta and Gamma · precomputing verdicts, with a progress report
  - Done when: a fresh database is fully seeded with one command.

## M6 · Web app (Sat 5 Dec)

- [ ] **RG-070 · Web scaffold**
  - Branch: `feat/web-scaffold` · Depends: RG-060
  - Commits (3): Next.js with strict TypeScript, Tailwind and shadcn/ui · typed API client generated with `openapi-typescript` · app shell with navigation, a synthetic-data banner, and light and dark themes
  - Done when: `pnpm build` passes, and the banner appears on every page.
  - Status: the scaffold, app shell, banner and themes landed with RG-123 on this branch. What remains is the typed API client once RG-060 exists; build it on `feat/web-api-client`.

- [ ] **RG-071 · Release board**
  - Branch: `feat/web-release-board` · Depends: RG-070, RG-064
  - Commits (3): package cards showing status, days left, blocker and owner · project and status filters, plus sorting by priority · loading, empty and error states
  - Done when: the Alpha board matches the demo script.

- [ ] **RG-072 · Package detail and proof trace**
  - Branch: `feat/web-package-detail` · Depends: RG-071
  - Commits (3): rule-by-rule trace with statuses · evidence list with quotes · hand-off panel showing role, reason and evidence needed
  - Done when: every finding shows its evidence, and `unresolved` findings are visually distinct.

- [ ] **RG-073 · Evidence viewer**
  - Branch: `feat/web-evidence-viewer` · Depends: RG-072
  - Commits (3): PDF rendering with `react-pdf` · bounding-box highlight overlay that scrolls to the cited page · spreadsheet and email evidence views
  - Done when: clicking any evidence opens the exact cited region.

- [ ] **RG-074 · Configuration diff**
  - Branch: `feat/web-config-diff` · Depends: RG-072
  - Commits (2): side-by-side attribute table · links to the cited region on each side
  - Done when: mismatches, missing values and post-approval changes have distinct styles and labels.

- [ ] **RG-075 · Review queue**
  - Branch: `feat/web-review-queue` · Depends: RG-072
  - Commits (3): list of `needs_human` items with the evidence requested · resolve flow (attach a document or record an answer) · re-running the verdict after a resolve
  - Done when: resolving the XFMR-2 lead-time basis re-runs the verdict and updates the board.
  - Preview: role and deadline filters and filtered CSV export are available on `feat/web-review-brief`. Live resolution and reruns remain in scope for RG-075.

- [ ] **RG-076 · Judge sandbox**
  - Branch: `feat/web-sandbox` · Depends: RG-075, RG-063
  - Commits (3): drag-and-drop upload into a new sandbox project · live ingestion progress · verdicts with cost and latency shown
  - Done when: a judge can upload their own documents and get verdicts without any setup.

- [ ] **RG-077 · Priority list and timeline**
  - Branch: `feat/web-priority-timeline` · Depends: RG-071
  - Commits (3): ranked priority table with next actions · document timeline · verdict changes shown on the timeline
  - Done when: the table order matches `rank_release_priority` exactly.

- [ ] **RG-078 · Run metrics page**
  - Branch: `feat/web-run-metrics` · Depends: RG-067, RG-070
  - Commits (2): cost and latency charts per run · model mix breakdown
  - Done when: the numbers match `/v1/runs/{id}/usage`.

- [ ] **RG-079 · Policy and authority viewer**
  - Branch: `feat/web-policy-viewer` · Depends: RG-070
  - Commits (2): read-only policy view · authority matrix and delegation view, with expiry highlighting
  - Done when: everything the rules use from policy and authority is visible. Editing comes in RG-114.

- [ ] **RG-080 · Accessibility and responsive pass**
  - Branch: `feat/web-a11y` · Depends: RG-071 to RG-079
  - Commits (2): keyboard navigation, focus order and labels · axe checks in CI, plus phone-width layouts
  - Done when: axe reports no serious or critical issues, and the board is usable at 375 px width.

- [ ] **RG-081 · End-to-end tests**
  - Branch: `test/web-e2e` · Depends: RG-080
  - Commits (2): Playwright tests for the board, detail, evidence and review flows · the sandbox upload flow, run in CI against the Compose stack
  - Done when: the end-to-end suite passes in CI.

- [x] **RG-123 · Interface preview on preview envelopes**
  - Branch: `feat/web-scaffold` · Depends: RG-022
  - Commits (26): Next.js scaffold, envelope types, tokens and themes · Alpha preview envelopes cited to rendered pages · overview page with a 3D switchgear hero, split-flap board, pinned proof trace, window, hand-off and envelope sections · app shell · board · evidence viewer · package page · review queue · priority · policy · web CI job · docs
  - Builds: the web app ahead of the API. Every view reads hand-written `releasegate/1.0` envelopes for Project Alpha in `apps/web/src/preview`, each quote and box taken from the committed Alpha documents and every page labeled as preview data.
  - Done when: `pnpm lint`, `pnpm typecheck` and `pnpm build` pass in CI, every preview citation's quote lies inside its box in the committed PDF, and the preview notice shows on every app page.
  - Note: added during M6 so the interface could be built and reviewed before RG-064. RG-070 stays open for the typed API client and shadcn/ui. RG-071 to RG-079 stay open until their views read live envelopes and add the flows that need the API (resolve, re-run, delegations).

- [x] **RG-125 · Evidence register**
  - Branch: `feat/web-evidence-register` · Depends: RG-123
  - Commits (2): search and filter cited documents with links to the source · document the evidence index
  - Done when: a buyer can find a citation by filename, quoted text, rule, or package and open its cited page, row, or email.

- [x] **RG-126 · Analytics view**
  - Branch: `feat/web-analytics` · Depends: RG-123
  - Commits (7): portfolio figures from envelopes · corpus manifests · chart panels, tooltips and tables · runway, rule, exposure and corpus charts · page and navigation · Render build filter · docs
  - Done when: every figure on `/analytics` is computed by code from the envelopes, the policy or the manifests, each chart names its source and has a table view, and the page works in both themes from 375 px wide.
  - Note: reads the preview envelopes until RG-064, like the other views. RG-119 (portfolio analytics from the event log) stays open.

## M7 · Evaluation lab (Fri 4 – Sun 6 Dec)

- [x] **RG-082 · Evaluation runner**
  - Branch: `eval/runner` · Depends: RG-025, RG-055
  - Commits (3): case loader by split · runner that calls the real service functions (no shortcuts) · per-case result records, with full envelopes stored
  - Done when: `uv run python -m eval.run --split dev` runs every dev case.

- [x] **RG-083 · Evaluation metrics**
  - Branch: `eval/metrics` · Depends: RG-082
  - Commits (3): decision accuracy, false-ready count, coverage and hand-off rate · citation accuracy (does the cited region contain the value?) and release-date error · calibration by confidence bin, plus cost and latency percentiles
  - Done when: each metric has a unit test with a hand-computed example.

- [x] **RG-084 · Evaluation reports**
  - Branch: `eval/reports` · Depends: RG-083
  - Commits (2): Markdown, JSON and HTML reports, listing misses · `eval/CHANGELOG.md` for key corrections
  - Done when: every miss in a report links to its case and envelope.

- [ ] **RG-085 · Evaluation gate in CI**
  - Branch: `ci/eval-gate` · Depends: RG-084, RG-028
  - Commits (2): pull-request gate on the dev split using cassettes · nightly live run against the API, with the report uploaded as an artifact
  - Done when: a pull request that adds a false-ready result fails the gate.
  - Status (6 Dec, partial, PR #71): CI runs the dev split on every pull request and fails on a false ready against a frozen key, with the reports and envelopes uploaded. Still open: frozen dev keys (so the gate has something to score) and the nightly live run.

- [ ] **RG-086 · First frozen held-out run**
  - Branch: `eval/heldout-run-1` · Depends: RG-085 and all of M2 to M4
  - Commits (2): held-out run with the report committed under `eval/reports/` · `docs/EVAL.md` with the results, misses included
  - Done when: the report is committed unedited, and its hash is recorded.

- [ ] **RG-087 · Failure-cluster fixes**
  - Branch: `fix/<cluster>` · Depends: RG-086
  - Commits (2 or more per cluster): one pull request per failure cluster (for example RG-087a, b, c), each adding a dev-split regression case before the fix
  - Done when: each cluster's dev cases pass. Never tune on held-out cases.

- [ ] **RG-088 · Second held-out run and comparison**
  - Branch: `eval/heldout-run-2` · Depends: RG-087
  - Commits (2): second run report · comparison table added to `docs/EVAL.md`
  - Done when: both runs are published side by side.

## M8 · Deployment and security (Sat 5 Dec)

- [ ] **RG-089 · Container images**
  - Branch: `build/dockerfiles` · Depends: RG-065, RG-070
  - Commits (3): multi-stage Dockerfiles for api, mcp and worker, running as non-root · web Dockerfile · image build in CI, with size and vulnerability scanning (Trivy)
  - Done when: the images build in CI, and none has critical vulnerabilities.
  - Status (6 Dec, partial): the API, MCP and web images are multi-stage and non-root, CI builds them and fails on a fixable critical vulnerability, and the API and MCP images carry Tesseract. Still open: a worker image, which waits for RG-063.

- [x] **RG-090 · One-command stack**
  - Branch: `build/compose-full` · Depends: RG-089, RG-069
  - Commits (2): the full Compose stack, with migrations and seeding on first start · `just up` and a README quick start, tested on a clean machine
  - Done when: `docker compose up` gives a seeded, working app at `localhost:3000`.

- [ ] **RG-091 · Cloud deployment**
  - Branch: `deploy/cloud` · Depends: RG-090
  - Commits (3): API, MCP and worker on Fly.io (or Render or Cloud Run), with Neon Postgres and R2 · web on Render, from the `render.yaml` Blueprint that already serves the preview · deploy workflow triggered on merges to `main`, with a smoke test
  - Done when: a public URL and a public MCP endpoint work, and the README lists them.

- [ ] **RG-092 · Upload and API hardening**
  - Branch: `feat/security-hardening` · Depends: RG-062
  - Commits (3): size limits and MIME sniffing · PDF parsing in a subprocess with time and memory limits · rate limits, CORS and security headers
  - Done when: malformed, oversized and zip-bomb inputs are rejected safely, and each has a test.

- [ ] **RG-093 · Prompt-injection defense**
  - Branch: `feat/security-prompt-injection` · Depends: RG-043, RG-082
  - Commits (3): documents passed to models as delimited data, with extraction schemas only · red-team evaluation cases (instructions hidden in PDFs, emails and spreadsheets) · a check that injected text never changes a verdict
  - Done when: every red-team case produces the same verdict as its clean twin.

## M9 · Submission (Sun 6 Dec)

- [ ] **RG-094 · Final README**
  - Branch: `docs/readme-final` · Depends: RG-088, RG-091
  - Commits (2): setup, cloud URL, MCP connection, and measured models, cost and latency · data sources, evaluation summary, credits and license
  - Done when: every item in [SPEC §22](SPEC.md#22-submission-checklist-round-1) that the README covers is present.

- [ ] **RG-095 · Architecture document**
  - Branch: `docs/architecture` · Depends: RG-091
  - Commits (1): `docs/ARCHITECTURE.md` with diagrams of the services, data flow and decision flow
  - Done when: the document matches the deployed system.

- [ ] **RG-096 · Submission materials**
  - Branch: `docs/submission` · Depends: RG-094
  - Commits (2): `docs/SUBMISSION.md` with the Devpost text and team fields · video script and the 8–10 slide deck outline
  - Done when: the owner can paste the text into Devpost without editing.

- [ ] **RG-097 · Demo scenario**
  - Branch: `feat/demo-scenario` · Depends: RG-090
  - Commits (2): demo seed and reset command · scripted walkthrough that checks every step of the demo script
  - Done when: the demo runs start to finish in under five minutes.

- [ ] **RG-098 · Release v1.0.0**
  - Branch: `chore/release-1-0-0` · Depends: everything above
  - Commits (1): `CHANGELOG.md` and the version bump, then tag `v1.0.0` and a GitHub release after merging
  - Done when: the tag is on `main`, and the release notes link the evaluation report.

---

## R2 · Round 2 (7–17 Dec)

Start these only when M0–M9 are merged. Round 2 judging rewards improvement, so measure every item with the evaluation lab.

- [x] **RG-101 · `draft_actions` engine**
  - Branch: `feat/actions-drafts` · Depends: RG-055
  - Commits (3): templates for the release letter, resubmittal request, EOR approval request and RFI · drafts filled from findings, every claim cited · MCP tool and REST route, with **no sending capability at all**
  - Done when: a test proves that no network call leaves the service when a draft is created.
  - Status (5 Dec, built before RG-055, see [ADR 0007](decisions/0007-draft-actions.md)): it takes envelopes from tools 2 to 8, so a tool 6 verdict needs no change here. Until RG-055 serves real verdicts, the release letter is tested only on verdicts built in the tests.

- [x] **RG-102 · Draft review UI**
  - Branch: `feat/web-drafts` · Depends: RG-101
  - Commits (2): draft list and editor · approve, copy and download (.docx or .eml), done by a person
  - Done when: drafts can be edited and exported, and never sent.
  - Status (5 Dec): `/drafts` exports `.eml` (opened as an unsent draft) and `.txt`; `.docx` was left out. Approvals live in the browser's local storage until user accounts exist (RG-062).

- [ ] **RG-103 · Dependency graph**
  - Branch: `feat/watch-dependency-graph` · Depends: RG-011
  - Commits (3): links from each verdict to the facts and documents it used · reverse lookup from a new document to the verdicts it affects · tests on revision and closure arrivals
  - Done when: a new PO revision marks exactly the right verdicts as stale.

- [ ] **RG-104 · `watch_changes`**
  - Branch: `feat/watch-changes` · Depends: RG-103, RG-063
  - Commits (3): event consumer · invalidation and re-run jobs · MCP tool returning invalidated and updated verdicts
  - Done when: dropping a new revision into a project re-runs only the affected packages.

- [ ] **RG-105 · Verdict history and alerts**
  - Branch: `feat/web-verdict-history` · Depends: RG-104
  - Commits (2): verdict version diff view · in-app alerts for status changes
  - Done when: every verdict version and its cause are visible.

- [ ] **RG-106 · Outgoing webhooks**
  - Branch: `feat/integrations-webhooks` · Depends: RG-104
  - Commits (2): signed webhook delivery, with retries · subscription management API
  - Done when: signatures verify, and failed deliveries retry with backoff.

- [ ] **RG-107 · Slack digest**
  - Branch: `feat/integrations-slack` · Depends: RG-106
  - Commits (2): daily digest builder · Slack app delivery to a configured channel
  - Done when: the digest lists the priority top five, with links.

- [ ] **RG-108 · Procore connector**
  - Branch: `feat/connectors-procore` · Depends: RG-043
  - Commits (3): connector interface, with `MockProcoreAdapter` using sample payloads · OAuth and the real submittals and commitments API against a developer sandbox · incremental sync
  - Done when: the sandbox project syncs, and the mock is clearly labeled.

- [ ] **RG-109 · Autodesk ACC connector**
  - Branch: `feat/connectors-acc` · Depends: RG-108
  - Commits (3): `MockAccAdapter` · real ACC API · incremental sync
  - Done when: as for RG-108.

- [ ] **RG-110 · IMAP inbox connector**
  - Branch: `feat/connectors-imap` · Depends: RG-033, RG-063
  - Commits (2): IMAP polling with a folder filter · deduplication by Message-ID and hash
  - Done when: new emails are ingested once each.

- [x] **RG-111 · Private model provider**
  - Branch: `feat/private-provider` · Depends: RG-028
  - Commits (3): Ollama and vLLM provider in the model router · open-weight model choice documented in an ADR · cassette support
  - Done when: extraction runs fully locally.
  - Status (8 Dec): done with Ollama. `RG_LLM_PROVIDER=ollama` sends the fallback extraction to a local model (`granite4:micro` by default) with the same prompt, schema and grounding guard, and recordings work unchanged. vLLM was left out: it needs a GPU server the team cannot test on. See [ADR 0014](decisions/0014-private-model-provider.md).

- [x] **RG-112 · Air-gapped profile**
  - Branch: `build/airgapped-profile` · Depends: RG-111, RG-090
  - Commits (2): Compose profile with no egress network · a test proving that no outbound connection is attempted
  - Done when: the test passes with the network blocked.
  - Status (8 Dec): done. `deploy/docker-compose.offline.yml` puts every service on an internal network behind one gateway (`just offline`). `tests/test_no_egress.py` guards every socket call and finds no attempt while each Alpha package is assessed, and `scripts/offline_check.sh` (`just offline-check`, the `offline` workflow) shows that no container of the running stack can connect or resolve outside it. The optional model container is defined but is not part of the check.

- [ ] **RG-113 · Private versus cloud accuracy report**
  - Branch: `eval/private-vs-cloud` · Depends: RG-112, RG-085
  - Commits (2): evaluation runs in both modes · comparison published in `docs/EVAL.md`
  - Done when: the accuracy gap, cost and latency are published.

- [ ] **RG-114 · Policy and authority editor**
  - Branch: `feat/web-policy-editor` · Depends: RG-079
  - Commits (3): validated policy editing · authority and delegation editing · every edit recorded as an event, with affected verdicts re-run
  - Done when: an edit changes verdicts only through the event log.

- [ ] **RG-115 · Single sign-on and roles**
  - Branch: `feat/auth-oidc` · Depends: RG-061
  - Commits (3): OIDC login (Keycloak in Compose) · role administration UI · role checks in the web app
  - Done when: each role sees only what it is allowed to.

- [ ] **RG-116 · Audit log export**
  - Branch: `feat/audit-export` · Depends: RG-011
  - Commits (2): audit export API (CSV and JSON) · tamper-evident hash chain over the events
  - Done when: altering an exported record breaks the chain check.

- [ ] **RG-117 · Helm chart**
  - Branch: `deploy/helm` · Depends: RG-089
  - Commits (3): chart for api, mcp, worker and web · values for managed Postgres, Redis and S3 · `helm lint` and a kind cluster test in CI
  - Done when: the chart installs on kind and passes the smoke test.

- [ ] **RG-118 · Evidence graph view**
  - Branch: `feat/graph-neo4j` · Depends: RG-103
  - Commits (3): Neo4j projection of packages, documents, facts and verdicts · sync job · graph view in the web app
  - Done when: a verdict's full evidence graph can be explored visually.
  - Progress (2026-12-05, `feat/graph-neo4j`): `packages/graph` projects documents, packages, PO revisions and supersession, vendors and email threads into Neo4j with a safe re-runnable sync; the API serves `/v1/graph`; Render runs Neo4j as a private service synced on each API deploy; `/graph` in the web app explores it, with a snapshot fallback. See [ADR 0004](decisions/0004-evidence-graph-neo4j.md). Still open: facts and verdicts in the graph, which wait for RG-064, so the item stays unticked.

- [ ] **RG-119 · Portfolio analytics**
  - Branch: `feat/web-portfolio` · Depends: RG-059
  - Commits (2): cross-project metrics (blocked days, approval cycle times) · portfolio dashboard
  - Done when: the metrics are computed from the event log and cite their sources.

- [ ] **RG-120 · Ask Amber panel**
  - Branch: `feat/web-ask-amber` · Depends: RG-065
  - Commits (3): chat panel backed by an agent that may only call MCP tools · answers that show every tool call and citation · refusal when no tool answers the question
  - Done when: every factual sentence in an answer traces back to a tool result.

- [ ] **RG-121 · Fresh sealed evaluation set**
  - Branch: `eval/sealed-set-2` · Depends: RG-088
  - Commits (2): new cases written by a new author, then frozen · Round 1 versus Round 2 improvement report
  - Done when: the improvement report is published, misses included.

- [ ] **RG-122 · Load and cost test**
  - Branch: `perf/load-test` · Depends: RG-091
  - Commits (2): load test with k6 or Locust for ingestion and readiness · caching and concurrency tuning, with before and after numbers
  - Done when: p95 latency and cost per package are published for 50 concurrent packages.

---

## Expansion (`RG-201` onward)

Add items here as they are taken from [`EXPANSION.md`](EXPANSION.md), using the same format.

- [x] **RG-201 · Hand-off translation (E-21)**
  - Branch: `feat/handoff-translate` · Depends: RG-060, RG-123
  - Commits (8): Sarvam client · translate routes with the value guard and OpenAPI · tests · one API base URL in the web app · web translate control on hand-offs · Render and env settings · ADR · docs
  - Done when: a hand-off's reason, evidence needed and draft question can be read in ten Indian languages beside the English; the answer is labelled machine translation; any number, date or tag the translation lost is named; quotes are never sent; and without `RG_SARVAM_API_KEY` the routes answer 503 and the web app says so.
  - Note: tested against a stand-in for Sarvam; no live Sarvam call was made, because no key was available. See [ADR 0005](decisions/0005-handoff-translation.md).

- [x] **RG-202 · Vendor delivery-risk scorecard (E-22)**
  - Branch: `feat/vendor-scorecard` · Depends: RG-118 (graph, partial), RG-065
  - Commits (13): PO status and signature text on the graph · scorecard counting with tests · Neo4j answer · snapshot index and regenerated snapshot · revision taken from the REVISION_OF link · API route and OpenAPI · MCP tool · graph deep links · `/vendors` page · snapshot contract test · ADR · docs
  - Done when: each vendor shows how many PO revisions were reissued, held, cancelled or left unsigned, and how many review comments and submittals sit on packages only it supplies; every count lists its documents with sha256 and printed text; there is no score; Neo4j, the API, MCP and the snapshot give the same answer. See [ADR 0008](decisions/0008-vendor-scorecard.md).

- [x] **RG-203 · Release calendar feed (E-12)**
  - Branch: `feat/calendar-feed` · Depends: RG-101, RG-065, RG-123
  - Commits (13): icalendar as a test-only parser · calendar models and schemas · calendar engine and ICS writer · API routes and OpenAPI · MCP tool · hand-off citation fallback · export command · ICS kept byte for byte · snapshot, feed and contract test · web calendar types · `/calendar` page · ADR · docs
  - Done when: every hand-off due date and every window's latest and optimistic release date is an all-day event that cites its evidence; identical hand-offs merge into one event; a window with no date is listed and never guessed; the ICS parses with no errors in an independent parser, folds at 75 octets and escapes text; a UID stays the same when a date moves; the API, MCP and the web feed serve the same events. See [ADR 0009](decisions/0009-release-calendar.md).

- [x] **RG-204 · Cited revision comparison preview (E-23)**
  - Branch: `feat/revision-comparison` · Depends on RG-045 and RG-065 (partial)
  - Changes include the comparison model and schemas, deterministic view, opt-in REST and MCP entry points, and development case tests.
  - Done when: the two transports accept controlling-record envelopes from distinct times for the same package, show cited before-and-after values and retain unknowns and hand-offs. Identical document hashes do not look like new revisions. The preview defaults to off. See [ADR 0010](decisions/0010-revision-comparison.md).

- [x] **RG-205 · Weekly executive release brief preview (E-10)**
  - Branch: `feat/executive-brief` · Depends on RG-203 and RG-065 (partial)
  - Changes include the briefing model, schemas, deterministic report and plain-text rendering, and opt-in REST and MCP entry points.
  - Done when: the brief uses the latest supplied verdict per package, keeps its original source, findings and hand-offs, reports cited deadlines against the seven-day reporting period, and keeps missing dates unknown. Partial release scope remains visible in the email-ready copy. The preview defaults to off. See [ADR 0011](decisions/0011-executive-brief.md).

- [x] **RG-206 · Release evidence packet preview (E-24)**
  - Branch: `feat/release-evidence-packet` · Depends on RG-204 and RG-065 (partial)
  - Includes JSON, printable HTML, MCP and tests of the supplied-verdict export.
  - Done when: the packet keeps the verdict, digest, citation locations and quotes, required hand-offs and optional matching controlling revisions. Document versions stay distinct and a later supplied verdict marks the packet superseded. The preview defaults to off. Live freshness and replay remain part of the stored-verdict work. See [ADR 0012](decisions/0012-release-evidence-packet.md).

- [x] **RG-207 · Sample packages in the sandbox**
  - Branch: `feat/try-sample-packages` · Depends on the `/try` sandbox and `POST /v1/assess`
  - Commits (3): sample list and file routes with OpenAPI and tests · sample picker and removable file list on `/try` · docs
  - Done when: a visitor with no documents loads a synthetic package of Project Alpha, Beta or Gamma into the sandbox in one click, removes or adds files, and gets the decision from `POST /v1/assess`; the API serves only files named in a project's manifest whose bytes match its sha256; and neither the list nor the page states an expected decision.

- [x] **RG-208 · Lead-time ranges from past quotes**
  - Branch: `feat/lead-time-ranges` · Depends on RG-040 (quote extractor), RG-057, RG-060 and RG-065
  - Commits (10): models and JSON Schemas · the range engine with unit and property tests · REST route with OpenAPI · MCP tool · folder run from the command line · method-factor test · back-test · back-test command · project hold-out in the back-test · docs and ADR
  - Done when: `estimate_lead_time` returns, for each equipment type and basis, a range whose every point is a value a cited quote prints; fewer than five quotes give `needs_human` and a hand-off, never a number; a quote with no clear basis is skipped with the reason; a target package's own quote is compared and never replaced; and the specialist runs over the six synthetic projects from their PDFs with no hand edits. See [ADR 0015](decisions/0015-lead-time-ranges.md).

- [x] **RG-209 · Track 03 coverage map in the README**
  - Branch: `docs/track-coverage` · Depends on RG-112 and RG-208
  - Commits (3): coverage map and requirement checklist in the README · the extended Round 1 deadline in the working documents · backlog, progress and a correction to the research note
  - Done when: the README states, for each specialist the Track 03 brief lists, whether ReleaseGate builds it, in part or not at all, with the tools that do it and the limit of each; every line of "what every specialist must do" links to where a reader can check it; and the tool count is the one the default MCP server lists.

- [x] **RG-210 · Lead-time ranges page**
  - Branch: `feat/web-lead-times` · Depends on RG-208
  - Commits (6): abbreviations in capitals in the engine's text · committed snapshot with its export recipe and test · generated types and the page library · the page, navigation and command menu entry · docs · the day's pull requests in the progress log
  - Done when: `/lead-times` shows every range of the committed `estimate_lead_time` snapshot with the quote line, page and file hash behind each number, the bases with too few quotes and their hand-offs, the quotes left out with the reason, and the compared quote; the page computes no lead time of its own; and a test checks that every citation is a file of the project it names and that every point is a number its citation prints.
