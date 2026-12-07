# ReleaseGate: product and build specification

**Status:** approved scope, pre-build. Written 2 December 2026.
**Challenge:** "The Dawn of Superintelligence | Kaya AI Grand Challenge" (Edition 2).
**Track:** Track 03, Vertical Agents (Amber sub-agents).
**Round 1 deadline:** **Tuesday 8 December 2026, 11:59 PM** (extended from 6 December; the Devpost update gives no time zone). Plan to submit by 20:00 IST.

This document is the single source of truth for what ReleaseGate is, what it understands, and how to build it. Anyone continuing the work should read it in full before writing code. The research behind the choice is in [`../IDEATION.md`](../IDEATION.md) and [`../research/`](../research/).

---

## Contents

1. [The product in one paragraph](#1-the-product-in-one-paragraph)
2. [Why this project](#2-why-this-project)
3. [Users and the jobs they do](#3-users-and-the-jobs-they-do)
4. [Domain knowledge the product understands](#4-domain-knowledge-the-product-understands)
5. [Specialist suite (MCP tools)](#5-specialist-suite-mcp-tools)
6. [Release decision rules](#6-release-decision-rules)
7. [Release window and priority algorithms](#7-release-window-and-priority-algorithms)
8. [Shared output envelope](#8-shared-output-envelope-releasegate10)
9. [Data model](#9-data-model)
10. [Architecture](#10-architecture)
11. [Technology stack](#11-technology-stack)
12. [Repository layout](#12-repository-layout)
13. [APIs](#13-apis)
14. [Web application](#14-web-application)
15. [Integrations](#15-integrations)
16. [Deployment](#16-deployment)
17. [Observability, security and operations](#17-observability-security-and-operations)
18. [Data and evaluation lab](#18-data-and-evaluation-lab)
19. [Non-negotiable rules](#19-non-negotiable-rules)
20. [Build plan](#20-build-plan)
21. [Team split](#21-team-split)
22. [Submission checklist](#22-submission-checklist-round-1)
23. [Demo script](#23-demo-script-5-minutes-or-less)
24. [Risks and mitigations](#24-risks-and-mitigations)
25. [Round 2 roadmap](#25-round-2-roadmap-top-10-12-17-december)
26. [Glossary](#26-glossary)
27. [Sources](#27-sources)

---

## 1. The product in one paragraph

**ReleaseGate is a release-to-manufacture control tower for long-lead electrical equipment on data center and mission-critical projects.** This means equipment such as switchgear, switchboards, transformers, generators, UPS and PDUs. For every equipment package on every project, it answers the buyer's daily question:

> **"Can I release this package to the factory today? If not, what exactly blocks it, who has to clear it, and how many days do I have before the release window closes?"**

It reads the project's real documents: PO revisions, submittals and stamped transmittals, review notes, the authority matrix, contract clauses, supplier quotes and the schedule. From these it decides **ready / ready_partial / blocked / needs_human**, with every reason cited to the exact page, region or row. It then calculates the latest safe release date and ranks every package by urgency. It runs as a suite of MCP specialists that Kaya's procurement agent, Amber, can call one at a time or chained. It also comes with a full web application, connectors, cloud and private deployments, and its own evaluation lab.

## 2. Why this project

- **Scores.** A blind review by GPT-6.2 Sol at max effort ([`research/blind_rescore.md`](../research/blind_rescore.md)) projected this design at **9.17/10** on the official rubric: Accuracy 8.9, Customer value 9.6, Trust 9.2, Build 8.9. It was the only design projected above 9.
- **Kaya fit.** Kaya's Atlas service promises to get "orders to manufacturers early enough to hold the energization date", and Amber covers procurement end to end. Releasing the wrong configuration, or releasing too late and losing a factory slot, costs months on long-lead gear.
- **Differentiation.** The other visible Track 03 entries do bid leveling, submittal-versus-spec compliance, lead time and delivery risk. None decides whether a package may be released to manufacture based on revision, configuration and authority evidence.
- **Accuracy profile.** The decision comes from explicit records and deterministic rules. Models read documents, and code decides. This is the profile that wins when judges test agents on their own examples.

## 3. Users and the jobs they do

| User | Job ReleaseGate does for them |
|---|---|
| **Buyer / procurement manager** | Daily release board: what can be released, what is blocked, and what to chase first |
| **Project engineer / engineer of record (EOR)** | Precise list of approvals and note closures that only they can provide, with the evidence attached |
| **Project manager** | Which packages threaten energization, and by how many days |
| **Owner's representative** (owner-furnished equipment, OFCI) | Confirmation that owner approvals and early-release authorizations are valid and in scope |
| **Amber** (Kaya's agent) | Callable specialists returning structured, cited verdicts it can act on or route to a person |

## 4. Domain knowledge the product understands

ReleaseGate must model the following concepts explicitly. Definitions are in the [Glossary](#26-glossary).

1. **Equipment packages.** A package is a procurable unit such as "SWGR-A 480 V switchgear lineup, 4 sections". It links to PO lines, submittals, schedule activities and quotes.
2. **Purchase orders and revisions.** Lines carry configuration attributes. Each revision has a date, a change description and execution status (signed or unsigned). The latest executed revision supersedes earlier ones.
3. **Release-critical configuration attributes.** Examples:
   - voltage and system type
   - bus ampacity and material
   - short-circuit ratings (kAIC for devices, SCCR for assemblies; these are **different fields**)
   - breaker frame and trip ratings, and breaker types
   - number of sections and the section layout
   - enclosure (NEMA type)
   - metering and controls options
   - transformer kVA, impedance and winding configuration
   - UL listing standard (UL 891 / UL 1558 / UL 1066)
   - finish and options

   Units are normalized before any comparison.
4. **Submittals and revisions.** Shop drawings and product data, revision letters or numbers, and their sheets.
5. **Transmittals and review stamps.** The dispositions are:
   - No Exceptions Taken / Approved
   - Approved as Noted / Make Corrections Noted
   - Revise and Resubmit
   - Rejected
   - Reviewed for General Conformance / For Record Only

   Each stamp also has a reviewer name and role, a date, and the revision it applies to. **A stamp is only valid for the revision it names.**
6. **Review notes.** Each note on an "approved as noted" submittal is a separate item. Every note is either release-blocking or non-blocking, according to project policy. Its closure evidence can be a revised sheet, an email confirmation or an RFI response.
7. **Authority matrix and delegation.** Who may approve which package types, up to which value, and for which scope. Delegations have start and end dates. Some contracts require a specific role, for example the EOR plus the owner for OFCI.
8. **Contract clauses.** These cover shop drawing approval before fabrication (FAR 52.236-21 style), written disclosure of deviations, the order of precedence between documents, and early or risk release provisions.
9. **Addenda and spec changes.** A change issued after approval that affects the package means it must be reviewed again.
10. **Early or partial release.** A written authorization from an authorized party, limited to a stated scope (for example "sections 1–2 only") and a date window. The result is `ready_partial`, never full `ready`.
11. **Supplier quotes and lead time basis.** Lead time can be given as a range (for example 38–44 weeks). The clock can start at ARO, at drawing approval, or at release to manufacture. The quote also has validity, transit time, Incoterms or FOB terms, and factory calendar notes.
12. **Schedule.** Required-on-site (ROS) dates, activities, total float, critical path, and working and holiday calendars. Sources are P6 XER or MS Project XML import, or a P&D log in a spreadsheet.
13. **Evidence and time.** Every fact is stored with its source and an "as of" timestamp. New documents can supersede facts, and invalidate any verdict that depended on them.

## 5. Specialist suite (MCP tools)

Every specialist meets these requirements:
- It is independently callable.
- It takes structured input and returns the shared [`releasegate/1.0` envelope](#8-shared-output-envelope-releasegate10).
- It cites a source for every finding.
- It reports confidence, and hands off to a person when unsure.
- It never fabricates anything.

| # | Tool | Input | Output | Notes |
|---|---|---|---|---|
| 1 | `ingest_documents` | Files: PDF (native or scanned), image, .eml/.msg, .xlsx/.csv, .xer/.xml | Typed records: PO lines, transmittals, stamps, notes, quotes, schedule rows. Each field carries `{value, unit, doc_id, page, bbox, quote}`. | Uses PyMuPDF for native PDFs and Tesseract OCR for scans ([ADR 0013](decisions/0013-ocr-tesseract.md)). A vision model reads stamp regions: ticked disposition, reviewer and date. The grounding guard rejects any value not found in the source. |
| 2 | `resolve_controlling_records` | `project_id`, `package_id`, `as_of` | The controlling PO revision, the controlling submittal revision, the superseded chain, and the precedence rule applied | Uses explicit supersession first, then executed status and date, then the contract order of precedence. If the answer is ambiguous, returns `needs_human`. |
| 3 | `match_configuration` | Controlling PO revision plus the approved submittal revision | Attribute-by-attribute diff with match / mismatch / missing for each release-critical attribute, each cited on both sides | The model extracts attributes. Code normalizes units and compares them. |
| 4 | `check_authority` | Approvals, authority matrix, delegations, contract role requirements | For each approval: whether the signer was authorized on that date, for that scope and value | Expired or out-of-scope delegation gives `fail`. A missing matrix gives `unresolved`. |
| 5 | `track_review_notes` | The "approved as noted" transmittal plus later documents | Each note with blocking or non-blocking status, open or closed, and its closure evidence | A closure only counts if it comes from an authorized party and covers the full note. |
| 6 | `check_release_readiness` | Outputs of tools 2–5, plus addenda and commercial status | `ready` / `ready_partial` / `blocked` / `needs_human`, with a rule-by-rule proof trace, missing evidence and owner role | The core decision. Rules are listed in [§6](#6-release-decision-rules). |
| 7 | `compute_release_window` | Package, ROS date, quote (lead-time range and basis), transit, buffers, calendars | Latest release date (conservative and optimistic), slack in days, and every assumption cited | Missing basis gives `needs_human`, with the exact question to ask the supplier. |
| 8 | `rank_release_priority` | Readiness and window results for all packages, plus schedule float and delay cost | Ranked list with next action, owner and due date | Spans the whole portfolio, across projects. |
| 9 | `draft_actions` | Envelopes from tools 2–8 for one package | Draft resubmittal request, approval request to the EOR, or RFI. `assess_package` can also draft a release letter from its own `ready` or `ready_partial` verdict and firm window for the same assessment inputs, with every check resolved. Every point cites the findings it comes from. | **Never sends anything.** Drafts need human approval. Fixed templates, no model call ([ADR 0007](decisions/0007-draft-actions.md)). |
| 10 | `watch_changes` (Round 2) | An event stream: new document, new revision, email | Invalidated verdicts, re-run results and alerts | Event-sourced. Each verdict is versioned and can be reopened. |

**Chained flow:** 1 → 2 → (3, 4, 5 in parallel) → 6 → 7 → 8 → (9) → (10).

**Interoperability:** the schema accepts outputs from other teams' Track 03 specialists, such as a spec-compliance result, as additional evidence.

## 6. Release decision rules

The rules are implemented as policy-as-code. Each project has its own configurable policy file, for example `policies/<project>.yaml`. Every rule returns `pass`, `fail` or `unresolved`, together with its evidence.

| ID | Rule | Fails when | Unresolved when |
|---|---|---|---|
| R1 | Controlling PO revision identified and executed | The latest revision is unsigned, or the PO is on hold or cancelled | Revision order or execution status is unclear |
| R2 | Controlling submittal revision identified | The latest submittal was superseded without a new review | Revision chain is ambiguous |
| R3 | Disposition permits fabrication | Revise and Resubmit, Rejected, or For Record Only (if policy requires approval) | Stamp is unreadable, or no disposition is ticked |
| R4 | Approved-as-noted notes closed | Any release-blocking note is open | Closure evidence is ambiguous, or the closer's authority is unknown |
| R5 | Configuration match | Any release-critical attribute differs between the controlling PO and the approved submittal, **including PO changes made after the approval date** | An attribute is missing on either side |
| R6 | Approver authority | Signer not authorized for the role, scope or value on the signature date, or a required role (EOR, owner) is missing | No authority matrix supplied, or the signer's identity is ambiguous |
| R7 | No later addenda or spec changes affecting the package | A relevant addendum is dated after the approval | Relevance is unclear |
| R8 | Commercial prerequisites (policy-optional) | Policy requires a confirmed price or deposit and it is missing | — |
| R9 | Early or partial release exception | Authorization exists but is out of scope, expired, or from an unauthorized signer | Scope wording is ambiguous |
| R10 | Evidence completeness | — | Any prerequisite lacks a source |

**Decision logic:**
- `blocked` if any rule `fail`s on authoritative evidence. List every failing rule, not only the first.
- `needs_human` if no rule fails but any rule is `unresolved`. Name the role, the evidence needed and the question to ask.
- `ready_partial` if every rule passes only through a valid R9 exception. State the released scope exactly.
- `ready` only if every rule passes with evidence.
- **The product never defaults to `ready`.** A false `ready` is the most serious error and is tracked as the primary safety metric.

**Confidence** is built from evidence, not from the model rating itself. It combines extraction agreement (whether the text layer and the vision model agree), grounding success, rule determinism (whether the decision rests on hand-entered or OCR-read values) and record completeness. The basis is reported in `confidence_basis`.

## 7. Release window and priority algorithms

### 7.1 Release window (`compute_release_window`)

Inputs:
- ROS date
- site receiving and inspection buffer (`buffer_site`)
- transit time (`transit`, taken from the quote, otherwise a policy default flagged as an assumption)
- lead time as a range `[LT_min, LT_max]` with a **clock basis**
- factory and site calendars
- the review cycle for any resubmittal still needed

| Clock basis | Formula | Meaning |
|---|---|---|
| `from_release` | `latest_release = ROS − buffer_site − transit − LT_max` | Conservative date |
| `from_release` | `optimistic_release = ROS − buffer_site − transit − LT_min` | Optimistic date |
| `from_drawing_approval` | Same formulas, applied to the **approval** date | If approval is still pending, the approval deadline becomes the binding date. Subtract `review_cycle` when a resubmittal is required. |
| `ARO` (from PO receipt) | Expected ship date = PO date + LT, compared with ROS | If release is still gated by drawings, the agent reports whether the PO-based date can still be met. |

- Weeks are converted with the stated calendar (working weeks or calendar weeks). If the quote does not say which, return `needs_human`.
- `slack_days = latest_release − as_of`. Negative slack means the window has already closed, and the output says by how many days.
- Every input in the output carries its source. Policy defaults are labeled as `assumption`.
- An expired quote or a quote with no confirmed validity makes any calculated date provisional. The window returns `needs_human` with a cited buyer hand-off for written supplier confirmation.
- Conflicting required-on-site dates for the same package activity make the window provisional. Use the earlier date for the estimate, cite the conflicting dates, and ask the scheduler to confirm the current schedule.

### 7.2 Priority (`rank_release_priority`)

Packages are sorted by these keys, in order:
1. Urgency group: `ready` and `ready_partial` with negative slack come first because they can be released today. Then rank by status severity: `blocked` with negative slack, `blocked`, `needs_human`, `ready_partial`, `ready`.
2. `slack_days`, ascending.
3. Total float of the linked schedule activity, ascending. Critical-path items come first.
4. Cost of delay per day, when available (contract liquidated damages or a policy value).

Each row returns `next_action`, `owner_role`, `due_date` (the date the action must be done to keep the window) and `evidence`.
Release actions require a readiness verdict and window computed for the same assessment date, records and policy. If the input hashes do not establish that match, Amber routes a hand-off to rerun `assess_package` with the current source files.
When the assessed quote needs reconfirmation, priority gives the buyer that action and leaves the firm deadline and slack unknown.

## 8. Shared output envelope (`releasegate/1.0`)

Every tool returns this envelope. The schema lives in `packages/core/schemas/` and is versioned.

```json
{
  "schema": "releasegate/1.0",
  "tool": "check_release_readiness",
  "run_id": "run_01J...",
  "as_of": "2026-12-04T10:00:00+05:30",
  "project_id": "ALPHA",
  "package_id": "SWGR-A",
  "synthetic_data": true,
  "status": "blocked",
  "confidence": 0.91,
  "confidence_basis": ["grounded_all_fields", "native_text_layer", "deterministic_rules"],
  "summary": "PO Rev 3 changed breaker frames after Rev 2 submittal approval; re-approval required.",
  "findings": [
    {
      "rule": "R5",
      "status": "fail",
      "detail": "Main breaker frame: PO Rev 3 = 4000 A; approved submittal Rev 2 = 3200 A",
      "evidence": [
        {"doc_id": "po-alpha-swgr-a-r3", "sha256": "…", "page": 2, "bbox": [72, 310, 540, 328], "quote": "Main breaker 4000AF/4000AT"},
        {"doc_id": "sub-swgr-a-r2", "sha256": "…", "page": 5, "bbox": [96, 204, 380, 220], "quote": "MAIN: 3200AF/3200AT"}
      ]
    }
  ],
  "handoff": {
    "role": "engineer_of_record",
    "reason": "Configuration changed after approval",
    "evidence_needed": "Approved resubmittal covering PO Rev 3 configuration"
  },
  "result": {},
  "model_usage": [
    {"model": "claude-sonnet-5-5", "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "latency_ms": 0}
  ],
  "timing_ms": 0
}
```

The example values are illustrative.

## 9. Data model

The database is Postgres. Core tables:

| Area | Tables |
|---|---|
| Tenancy | `organizations`, `users`, `memberships(role)`, `projects` |
| Packages | `packages` (tag, type, description, OFCI flag) |
| Documents | `documents` (sha256, type, source, storage_uri, synthetic flag), `document_pages`, `extractions` (field, value, unit, doc_id, page, bbox, quote, method, confidence) |
| Procurement | `purchase_orders`, `po_revisions` (number, date, executed, change summary), `po_lines` (configuration attributes as JSONB) |
| Submittals | `submittals`, `submittal_revisions`, `transmittals`, `stamps` (disposition, reviewer, role, date, applies_to_revision), `review_notes` (blocking flag), `note_closures` |
| Authority | `authority_entries` (role, package types, value limit, scope), `delegations` (from, to, start, end, scope), `contract_clauses` |
| Commercial | `quotes` (lead time min and max, basis, validity, transit, Incoterms) |
| Schedule | `schedule_activities` (ROS, float, critical), `calendars` |
| Decisions | `events` (append-only), `verdicts` (versioned, as_of, input snapshot hash, status, envelope JSONB), `runs` (model usage, cost, latency) |

All facts are append-only. Verdicts store the hash of the input snapshot, so any decision can be replayed exactly.

## 10. Architecture

```
          Amber / Claude Desktop ──MCP──┐
          Web app (Next.js) ───REST─────┤
          Procore / ACC / Email / P6 ───┤  connectors
                                        ▼
  ┌──────────── API gateway: FastAPI + FastMCP (auth, rate limits) ────────────┐
  │  Specialists 1–10   │  Rules engine (policy as code)  │  Model router      │
  └──────┬──────────────┴───────────────┬─────────────────┴──────┬─────────────┘
         ▼                              ▼                        ▼
  Worker queue (Redis)          Postgres: records, events,     LLMs: Claude Haiku / Sonnet / Opus
  parsing, OCR, VLM jobs        versioned verdicts             or local open-weight (private mode)
         ▼                              ▼
  Object store (MinIO / S3)     Evidence graph: Neo4j, projected from the documents
         └──── OpenTelemetry + Langfuse: traces, cost and latency per run ────┘
```

**Principles:**
- **The model reads, the code decides.** LLMs extract, classify and explain. Rules, comparisons, dates and ranking are deterministic code.
- **Grounding guard.** Any extracted value must be found verbatim in the source text layer or the OCR span. If it is not, the value is dropped and the affected rule becomes `unresolved`.
- **Model routing.** Haiku classifies document types. Sonnet does structured extraction. Opus is used only to settle conflicting extractions. Every call is metered.
- **Idempotent, replayable runs.** The same inputs and policy always produce the same verdict.

## 11. Technology stack

| Layer | Choice |
|---|---|
| Language and tooling | Python 3.12 with `uv` workspaces. TypeScript with `pnpm` for the web app. |
| API | FastAPI, Pydantic v2, SQLAlchemy 2 with Alembic |
| MCP | The official MCP Python SDK 2.x (`MCPServer`, formerly FastMCP; MCP spec 2025-11-25), over both stdio and streamable HTTP ([ADR 0006](decisions/0006-mcp-server.md)) |
| Workers | Redis with Dramatiq (or arq) |
| Storage | Postgres 16, MinIO locally, S3 or R2 in the cloud. Neo4j 2025 Community for the evidence graph ([ADR 0004](decisions/0004-evidence-graph-neo4j.md)). |
| Document AI | PyMuPDF (text and tables, [ADR 0002](decisions/0002-table-extraction.md)), Tesseract OCR (scans, [ADR 0013](decisions/0013-ocr-tesseract.md)), a vision LLM for stamps |
| Schedules | `xerparser` (P6 XER), MS Project XML parser, `numpy.busday` / `workalendar` for calendars |
| Rules | Python rule engine with YAML policies, one per project |
| Models | `claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5`. Private mode uses an open-weight model served by Ollama or vLLM, chosen and measured at build time. |
| Web | Next.js, Tailwind, shadcn/ui, react-pdf (PDF.js) with highlight overlays, TanStack Query |
| Testing | pytest, hypothesis (property tests for date maths and rules), Playwright (end to end) |
| Observability | OpenTelemetry, Langfuse, structured JSON logs |
| CI/CD | GitHub Actions: lint, type-check, test, and an evaluation gate |

## 12. Repository layout

```
releasegate/
├── README.md
├── AGENTS.md                 # instructions for coding agents
├── CLAUDE.md                 # points to AGENTS.md
├── IDEATION.md               # research and idea selection history
├── docs/
│   ├── SPEC.md               # this file
│   ├── ARCHITECTURE.md       # (to write) detailed diagrams
│   ├── DATA.md               # (to write) synthetic data generation and provenance
│   ├── EVAL.md               # (to write) evaluation protocol and results
│   └── SUBMISSION.md         # (to write) Devpost text, video script, deck outline
├── research/                 # challenge brief, reviews, competitor analysis
├── apps/
│   ├── api/                  # FastAPI service
│   ├── mcp/                  # FastMCP server exposing tools 1–10
│   ├── worker/               # background jobs (parsing, OCR, VLM)
│   └── web/                  # Next.js app
├── packages/
│   ├── core/                 # domain models, releasegate/1.0 schemas, envelope
│   ├── docai/                # ingestion, extraction, grounding guard
│   ├── rules/                # policy engine and rules R1–R10
│   ├── actions/              # draft_actions and the release calendar: cited, never sent
│   ├── schedule/             # calendars, release window, priority, XER import
│   ├── graph/                # evidence graph projection, Neo4j store, sync and export
│   └── connectors/           # Procore, ACC, email, P6 adapters (mock and real)
├── policies/                 # per-project YAML policies
├── data/
│   ├── synthetic/            # generated projects (labeled synthetic)
│   └── answer_keys/          # independently authored expected verdicts
├── eval/                     # harness, cases, reports
└── deploy/
    ├── docker-compose.yml
    ├── helm/                 # Round 2
    └── cloud/                # Fly.io / Render / Cloud Run configs
```

## 13. APIs

**MCP tools:** the ten tools in [§5](#5-specialist-suite-mcp-tools). Each has a JSON Schema for its input and output, and a description written so Amber can choose the right tool.

The server in `apps/mcp` ([ADR 0006](decisions/0006-mcp-server.md)) registers each specialist as it lands. Every tool is read-only.
- **Document tools.** `classify_document` and `extract_purchase_order` read one file sent as base64.
- **Specialists 2 to 5.** Until stored records exist (RG-064), they take a `PackageRecords` snapshot instead of `project_id`, `package_id` and `as_of`. Each loads the project's policy from `policies/` and returns the library's own envelope.
- **Readiness.** `assess_package` (MCP) and `POST /v1/assess` (REST) ingest source files before deciding readiness. The `check_release_readiness` tool and `POST /v1/readiness` return `needs_human` for caller-supplied records without server-verifiable ingestion provenance.
- **Drafts.** `draft_actions` takes the envelopes of one package and returns cited requests and RFIs. Submit the source files to `assess_package` for a release letter. Nothing is sent ([ADR 0007](decisions/0007-draft-actions.md)).
- **Calendar.** `calendar_events` takes envelopes from any packages of a project and returns their hand-off due dates and release dates, each cited. It is a view, not a specialist, so it returns a `CalendarResult` rather than an envelope ([ADR 0009](decisions/0009-release-calendar.md)).
- **Revision comparison.** The opt-in `compare_revisions` view compares two `resolve_controlling_records` envelopes for one package. It returns a `RevisionComparison` of cited revision and attribute changes, unknown values and the runs' existing findings and hand-offs. Enable with `RG_REVISION_COMPARISON_ENABLED=true`. [ADR 0010](decisions/0010-revision-comparison.md)
- **Executive briefing.** The opt-in `executive_brief` view summarizes the latest supplied readiness verdict and optional cited release window per package. It identifies the original runs and shows hand-offs and dates for the seven-day reporting period. Enable with `RG_EXECUTIVE_BRIEF_ENABLED=true`. [ADR 0011](decisions/0011-executive-brief.md)
- **Release evidence packet.** The opt-in `release_evidence_packet` view exports one supplied readiness verdict with its canonical digest and an index of document versions and citation references. Enable with `RG_RELEASE_EVIDENCE_ENABLED=true`. [ADR 0012](decisions/0012-release-evidence-packet.md)
- **Graph tools.** `graph_overview`, `graph_project`, `graph_neighborhood`, `graph_search`, `graph_vendors`, `graph_vendor_scorecard` and `graph_people` read Neo4j, or the project folders when no Neo4j is configured.
- **Transports.** stdio, and streamable HTTP at `/mcp` with a bearer token (`RG_MCP_TOKEN`). The server refuses to bind any address other than localhost without a token.

**REST:** OpenAPI is generated automatically.
- `POST /v1/projects` and `GET /v1/projects/{id}`
- `POST /v1/projects/{id}/documents` (upload) and `GET /v1/documents/{id}` (with pages and extractions)
- `POST /v1/packages/{id}/readiness`, `POST /v1/packages/{id}/window` and `GET /v1/projects/{id}/priority`
- `GET /v1/verdicts/{id}` (full envelope) and `GET /v1/verdicts/{id}/replay`
- `GET /v1/runs/{id}/usage` (model usage, cost and latency)
- `POST /v1/drafts` runs `draft_actions` on one package's envelopes for requests and RFIs. Use `POST /v1/assess` with the source files for a release letter. Nothing is sent.
- `POST /v1/calendar` and `POST /v1/calendar/ics`: the release calendar of up to 200 envelopes, as JSON or as an RFC 5545 `text/calendar` file. Each hand-off due date and each window's latest and optimistic release date is an all-day event that cites its evidence. A UID leaves out the date, so a re-run moves the same entry ([ADR 0009](decisions/0009-release-calendar.md)).
- `POST /v1/revision-comparison` compares two controlling-record snapshots and preserves each run's citations and unknowns. Enable with `RG_REVISION_COMPARISON_ENABLED=true`. [ADR 0010](decisions/0010-revision-comparison.md)
- `POST /v1/executive-brief` returns the weekly release brief as JSON. `POST /v1/executive-brief/text` returns the email-ready copy as plain text. Both take the same readiness and release-window envelopes. Enable with `RG_EXECUTIVE_BRIEF_ENABLED=true`. [ADR 0011](decisions/0011-executive-brief.md)
- `POST /v1/release-evidence` exports a supplied readiness verdict as a JSON evidence packet. `POST /v1/release-evidence/print` renders the same supplied decision and its evidence as printable HTML. Enable with `RG_RELEASE_EVIDENCE_ENABLED=true`. [ADR 0012](decisions/0012-release-evidence-packet.md)
- `POST /v1/translate` and `GET /v1/translate/languages`: machine translation of hand-off wording into ten Indian languages through Sarvam, each text beside its English with the numbers, dates and tags it lost. `503 translation-unavailable` without a key.
- `GET /v1/graph/stats`, `/projects`, `/projects/{project}`, `/neighborhood`, `/search`, `/vendors`, `/vendors/scorecard` and `/people`: read-only evidence graph queries over Neo4j. The scorecard counts each vendor's delivery-risk signals and lists the documents behind each count, with no score ([ADR 0008](decisions/0008-vendor-scorecard.md)). `503 graph-unavailable` when no graph is configured or Neo4j does not answer.
- `POST /v1/webhooks` (Round 2)

## 14. Web application

1. **Release board.** One card per package showing status, days left, blocker and owner, sorted by priority, with project and status filters. Download the visible ranked rows as CSV with their next actions and primary citations.
2. **Package detail.** The rule-by-rule proof trace. Clicking any evidence opens the PDF at the highlighted bounding box.
3. **Configuration diff.** The controlling PO and the approved submittal, attribute by attribute.
4. **Review queue.** Every `needs_human` item, with the exact evidence requested and a resolve action. Filter follow-ups by owner and deadline and download the visible set as a CSV review brief with links to the source evidence.
5. **Policy and authority editor.** Authority matrix, delegations, blocking-note rules and contract precedence.
6. **Timeline.** Document events and the verdicts each one invalidated.
7. **Ask Amber panel.** Natural-language questions answered only by calling the MCP tools, for example "What must we release this week?"
8. **Judge sandbox.** Upload your own documents and get a live verdict, with cost and latency shown.
9. **Run metrics.** Cost, latency and model mix per run.
10. **Overview page.** A public page that walks one real decision end to end: the SWGR-A hold, its proof trace on the cited pages, the release window, the hand-offs, and the envelope Amber reads. Until the decision endpoints exist, it and the app views read preview envelopes that are labeled as such.

11. **Evidence register.** Search the project’s cited documents and quoted text, filter by equipment package and file format, and open the exact cited page, row, or email in the originating package.
12. **Analytics.** Portfolio charts counted by code from the envelopes, the policy and the document manifests: the decision mix, days of release runway against the fast end of each quote, rule outcomes per package, cost of delay by the role that must act, decision confidence against the policy floor, how each citation was read, and the synthetic corpus by project and split. Every chart names its source and shows its numbers as a table.
13. **Evidence graph.** Every document of the six synthetic projects as a graph read from Neo4j: packages, documents, purchase order revisions and what supersedes what, the vendor on each order, and who emailed whom. Filter by project, package and layer, search by name, and select a node to see its properties, the findings that cite it, and what lies within two links of it. Panels show vendor exposure across projects, the busiest people on project email, PO revision chains and identical copies. When the API or Neo4j does not answer, the page reads a snapshot written by the same projection code and says so. Alpha packages carry their preview decisions until verdicts are projected into the graph (RG-064).
14. **Drafts.** Every draft `draft_actions` writes for each package: release letters, resubmittal requests, approval requests and RFIs. Edit the subject and the text, see what each point rests on with its citations, and approve the exact text under your name. Copy and download (an unsent `.eml` email draft, or `.txt`) stay off until the text is approved, and any later edit voids the approval. Nothing is ever sent. The page reads a snapshot written by the engine (`just drafts-export`) and can redraft a package live through `POST /v1/drafts`.
15. **Hand-offs in Indian languages.** Every hand-off on the package page and in the review queue can be read in Hindi, Bengali, Gujarati, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil or Telugu. The English stays on screen and stays the record. The translation is labelled machine translation, quotes are never translated, and code names any number, date or tag the translation did not keep ([ADR 0005](decisions/0005-handoff-translation.md)).
16. **Vendor scorecard.** For each vendor across the six synthetic projects, the purchase order revisions reissued, on hold, cancelled or not executed, and the review comments and submittals filed under packages that only it supplies. Totals for each signal, a table sortable by any column, and the documents behind each count with file, sha256 and printed text, each one opening in the evidence graph. There is no score and no prediction; a zero means no such document is on file ([ADR 0008](decisions/0008-vendor-scorecard.md)).
17. **Release calendar.** Every hand-off due date and every package's latest and optimistic release dates, as an agenda by month with the days left or the days since a window closed. Each date opens to show its reason, citations, source runs and calendar UID. Windows that give no date are listed apart and never guessed. "Download .ics" saves the calendar once, and "Subscribe" adds the site's `/calendar/alpha.ics` feed with `webcal://`, so later runs move the same entries. The page and the feed are written by the engine from the preview envelopes (`just calendar-export`) ([ADR 0009](decisions/0009-release-calendar.md)).

## 15. Integrations

| Integration | Round 1 | Round 2 |
|---|---|---|
| File upload (PDF, image, .eml, .xlsx, .xer) | Yes | Yes |
| P6 XER / MS Project XML import | Yes | Yes |
| P&D log export (.xlsx) | Yes | Yes |
| Procore (submittals, POs) | Mock adapter with sample payloads | Real API against a developer sandbox |
| Autodesk ACC | Mock adapter | Real API |
| Email inbox (IMAP / .eml folder) | .eml folder | IMAP |
| Sarvam translation (hand-off wording) | Yes, when a key is set | Yes |
| Slack / email digest | — | Yes |
| Webhooks for Amber | — | Yes |

## 16. Deployment

1. **Local, one command:** `docker compose up` starts api, mcp, worker, web, postgres, redis, minio and neo4j, with seed data loaded.
2. **Cloud demo URL:** web on Render (or Vercel), API, MCP and workers on Fly.io, Render or Cloud Run, Neon Postgres, and R2 or S3. Neo4j runs in a Neo4j AuraDB instance reached over TLS. Each API deploy syncs the synthetic projects into it before going live, and a failed sync does not block the deploy ([ADR 0004](decisions/0004-evidence-graph-neo4j.md)). The MCP endpoint is public, using streamable HTTP with a token: `releasegate-mcp` on Render, reading the same Neo4j.
3. **Private / air-gapped:** local open-weight models through Ollama or vLLM, with no outbound network enforced in compose. This mode includes an accuracy comparison against cloud models, which covers the brief's "Private deployment" specialist.
4. **Kubernetes (Round 2):** a Helm chart.
5. **CI/CD:** GitHub Actions runs lint, types, unit and property tests, end-to-end smoke tests, and the **evaluation gate**. A merge fails if the false-ready count rises or decision accuracy drops.

## 17. Observability, security and operations

- **Observability:** an OpenTelemetry trace for every run, covering each tool call, model call and rule. Langfuse holds LLM traces. A cost and latency dashboard shows p50 and p95.
- **Security:** OIDC-ready auth, organization and project tenancy with row-level checks, and roles (buyer, engineer, pm, owner_rep, viewer). Secrets come from the environment and are never committed. Documents are encrypted at rest in the cloud.
- **Data rules:** only public or synthetic data. Everything synthetic carries `synthetic_data: true` and is labeled as synthetic in the UI. There is no real personal data. People appear only as role IDs and fictional names that are clearly marked.

## 18. Data and evaluation lab

Accuracy is worth 40% of the score, and the judges choose the test inputs, so this lab is as important as the product.

**Synthetic project generator** (`data/synthetic/`):
- At least 3 projects (Alpha, Beta, Gamma), each with 4–8 packages: MV and LV switchgear, transformers, generators, UPS.
- For each package: PO revisions, submittal revisions, stamped transmittals (native **and** scanned or photographed stamps), review notes and closures, authority matrix and delegations, contract clauses, quotes with different lead-time bases, and a schedule (XER and xlsx).
- Varied layouts and vendors, all fictional and labeled synthetic. Real public references such as contract wording and addenda are cited where they are used. See [§27](#27-sources).

**Adversarial cases** (each must appear several times, in different formats):
1. PO revised after the submittal was approved (release-critical change), which should give `blocked`.
2. PO revised after approval with a non-critical change only, which should give `ready`.
3. "Approved as noted" with one open blocking note, then later closed by an authorized email.
4. A stamp that applies to Rev B while Rev C is the controlling revision.
5. An approver whose delegation expired the day before signing.
6. Partial early release by email from the owner's representative, with and without valid delegation.
7. An addendum issued after approval that changes the kAIC requirement.
8. A quote with an ambiguous lead-time basis, which should give `needs_human` and the supplier question.
9. Conflicting dates between the transmittal and an email.
10. Unreadable scanned stamp, which should give `needs_human` with a retake or rescan request.
11. Negative slack: the window has already closed.
12. A duplicate upload of the same document under a different file name (the hash deduplicates it).

**Answer keys** are written by a team member who did not build the rules, before the run, and then frozen.

**Metrics:**
- decision accuracy
- **false-ready count (target 0)**
- decisive coverage
- appropriate hand-off rate
- citation accuracy (does the cited region contain the value?)
- calibration by confidence bin
- release-date error in days
- cost and latency (p50, p95)

**Protocol:**
- Split cases into dev, calibration and held-out sets by project and author.
- **Publish the first run on the held-out set, misses included.**
- Re-run in CI on every merge.

**Judge sandbox:** judges can upload their own documents in the web app or call the MCP server directly.

## 19. Non-negotiable rules

These come from the official brief. Breaking any of them costs points or makes the entry ineligible.

1. Return structured JSON (the envelope), not only free text.
2. Run as an MCP server that Amber can connect to.
3. Cite a source for every answer: document, page, region, row or website.
4. Give a confidence score with every answer, and hand off to a person when unsure.
5. **Never fabricate** vendors, products, model numbers or sources. Every synthetic entity is clearly labeled synthetic.
6. Contain no built-in answers. The agent must work on unseen inputs. Never hard-code case outputs.
7. Be easy to run: README, one-command setup.
8. Name the models used, with a rough cost and response time per run. Publish measured numbers.
9. Use only public data or data we create. No confidential client data.
10. All code must be original work written during the hackathon. Credit third-party libraries.

## 20. Build plan

All dates are in IST. Round 1 work is in priority order. Do not start a later item while an earlier item is broken.

| Day | Deliverables |
|---|---|
| **Thu 3 Dec** | Repo scaffold (uv workspace, compose skeleton). `releasegate/1.0` schemas. Synthetic generator v1 producing project Alpha. Independent answer keys started. `ingest_documents` for native PDFs and xlsx. |
| **Fri 4 Dec** | Tools 2–6 and rules R1–R10, with property and unit tests. Policy YAML. Scanned-stamp path. MCP server exposing tools 1–6. Evaluation harness v1. Projects Beta and Gamma generated. |
| **Sat 5 Dec** | Tools 7–8 (window, priority) and XER import. Web app: release board, package detail with PDF highlights, diff, review queue. `docker compose up` working. Cloud deploy with a public URL. **First frozen held-out evaluation run, published.** |
| **Sun 6 Dec** | Fix the failure clusters found by the evaluation, then re-run the frozen set and report both runs. README with models, cost and latency. Demo video (5 minutes or less). Deck (8–10 slides). **Submit on Devpost by 20:00 IST.** |
| **12–17 Dec** (if top 10) | [Round 2 roadmap](#25-round-2-roadmap-top-10-12-17-december) |

**Cut order** if time runs short, cutting the first item first:
1. Ask Amber panel
2. Policy editor UI (edit the YAML file instead)
3. ACC mock
4. Procore mock
5. Scanned-stamp path (native PDFs only, with scans returning `needs_human`)

**Never cut:**
- the rules engine
- citations
- the evaluation run
- the MCP server
- one-command setup
- the cloud URL

## 21. Team split

| Person | Owns |
|---|---|
| 1. Document AI | `ingest_documents`, the grounding guard, the stamp reader, OCR |
| 2. Decision engine | Tools 2–6, rules R1–R10, policies, the confidence model |
| 3. Schedule and platform | Tools 7–8, XER import, the MCP server, the API, workers, the database |
| 4. Product and delivery | Web app, deployment, the synthetic generator and **independent answer keys**, video, deck |

With 2 people: person A takes 1 and 2, and person B takes 3 and 4. With 3 people: merge 3 and 4, but keep the answer keys with someone who did not write the rules.

## 22. Submission checklist (Round 1)

- [ ] Devpost: Track 03 (Vertical Agents), and the division (Students or Professionals)
- [ ] Public repository link, with a README covering setup and running the agent and MCP server
- [ ] Demo video of 5 minutes or less showing a realistic example from start to finish
- [ ] Pitch deck of 8 to 10 slides
- [ ] Names and affiliations (college or company) of all team members
- [ ] README states the models used, cost per run and response time per run (measured)
- [ ] README states the data sources and how the synthetic data was built
- [ ] Evaluation results published, misses included
- [ ] Every synthetic entity labeled synthetic in the data, UI and video

## 23. Demo script (5 minutes or less)

| Time | What happens |
|---|---|
| 0:00–0:30 | The problem. One wrong release or one missed factory slot on switchgear costs months. |
| 0:30–1:30 | Upload the Alpha document set. The release board fills in: 2 ready, 1 ready_partial, 2 blocked, 1 needs_human. |
| 1:30–2:30 | Open SWGR-A (blocked). The proof trace shows R5 failed: PO Rev 3 has 4000 A against 3200 A in the approved submittal, with both PDFs highlighted. Hand-off goes to the EOR. |
| 2:30–3:15 | Open XFMR-2 (needs_human). The quote's lead-time basis is ambiguous, and the exact supplier question is shown. |
| 3:15–4:00 | The priority list: release windows and slack, with one package already 6 days past its window. |
| 4:00–4:40 | Claude Desktop, acting as Amber, calls the MCP tools live: "What must we release this week?" |
| 4:40–5:00 | Evaluation scorecard (held-out first run, false-ready = 0), plus cost and latency per run. |

## 24. Risks and mitigations

| Risk | Mitigation |
|---|---|
| There is no public dataset linking PO revisions, approvals and authority | An independently authored synthetic set with frozen keys, varied formats, and the provenance documented in `docs/DATA.md` |
| Scanned or photographed stamps | OCR plus a vision model with agreement checks. If they disagree, return `needs_human` with a rescan request. |
| Ambiguity over which record controls | Explicit supersession and precedence rules, otherwise `needs_human`. Never guess. |
| Judge-supplied formats we have not seen | Judge sandbox, generic layout parsing, the grounding guard, and abstention |
| Complexity hurting accuracy | Build order puts the rules engine and evaluation first. The CI evaluation gate blocks regressions. |
| Model cost and latency | Haiku and Sonnet by default, Opus only to settle conflicts, plus caching. Publish the measured numbers. |

## 25. Round 2 roadmap (top 10, 12–17 December)

1. `watch_changes`, with event-driven re-evaluation and versioned verdicts that can be reopened, and the draft review UI (RG-102). `draft_actions` itself was built in Round 1 (RG-101).
2. Real Procore and ACC connectors against developer sandboxes, an IMAP inbox, and Slack digests.
3. Private / air-gapped mode with open-weight models, and a published accuracy comparison against the cloud models.
4. Helm chart, verdicts and facts projected into the Neo4j evidence graph (the graph and its view exist from Round 1), and multi-project portfolio analytics.
5. A fresh sealed evaluation set from a new author, reporting the improvement from Round 1 to Round 2. **Round 2 judging weights improvement.**

## 26. Glossary

| Term | Meaning |
|---|---|
| **Release to manufacture (RTM)** | Authorization for the manufacturer to start fabricating, normally after the shop drawings are approved |
| **Submittal** | Shop drawings, product data or samples sent by the contractor or vendor for review |
| **Transmittal** | The cover document that sends a submittal or its review result |
| **Disposition / review stamp** | The reviewer's verdict on a submittal: approved, approved as noted, revise and resubmit, rejected, or for record |
| **Approved as noted** | Approved provided the noted corrections are made. Notes may block release, depending on policy. |
| **EOR** | Engineer of record, the design engineer responsible for the work |
| **OFCI** | Owner furnished, contractor installed. The owner buys the equipment. |
| **Authority matrix** | Who may approve what, up to which value and scope |
| **Delegation** | A temporary transfer of approval authority, with start and end dates |
| **ROS date** | Required-on-site date |
| **ARO** | After receipt of order: the lead-time clock starts when the PO is received |
| **Lead-time basis** | The event that starts the supplier's lead-time clock |
| **Slack** | Days between today and the latest safe release date |
| **kAIC / SCCR** | Interrupting rating of a device, and short-circuit current rating of an assembly. They are different ratings. |
| **P&D log** | Procurement and delivery log, which tracks each long-lead item from buy to delivery |
| **XER** | Primavera P6 schedule exchange format |

## 27. Sources

- Official challenge brief (verbatim copy): [`research/challenge_brief.md`](../research/challenge_brief.md). Original: <https://kaya-ai-grand-challenge.devpost.com/>
- Judging and rules notes: <https://kaya-ai-grand-challenge.devpost.com/rules>, <https://kaya-ai-grand-challenge.devpost.com/resources>
- Blind rescore that selected this design: [`research/blind_rescore.md`](../research/blind_rescore.md)
- Topic research: [`research/sol_topic_research.md`](../research/sol_topic_research.md) (Sol and Astra mixed run) and [`research/claude_topic_research.md`](../research/claude_topic_research.md)
- Kaya products: <https://usekaya.ai/products/atlas>, <https://usekaya.ai/products/amber>
- FAR 52.236-21 (specifications and drawings for construction, shop drawings): <https://www.acquisition.gov/far/52.236-21>
- Pennsylvania DGS General Conditions 2022 (submittal approval roles and channels): <https://www.pa.gov/content/dam/copapwp-pagov/en/dgs/documents/design-and-construction/construction/documents/general%20conditions%20of%20the%20construction%20contract%202022%20edition.pdf>
- MCP specification 2025-11-25: <https://modelcontextprotocol.io/specification/2025-11-25>
