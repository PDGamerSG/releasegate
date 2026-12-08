# ReleaseGate

**Team members**

- Pallab Das ([@pallab4586das](https://devpost.com/pallab4586das))
- Hydra Of Malice ([@mr-aditya30112003](https://devpost.com/mr-aditya30112003))
- Sriram X Gen-Z IITian . ([@pay-sriram](https://devpost.com/pay-sriram))

Live link: [releasegate.pallabdas.me](https://releasegate.pallabdas.me/)

**ReleaseGate helps data center procurement teams decide when to release long-lead electrical equipment to manufacturing.**

For each package, it checks purchase orders, reviewed submittals, approval records, supplier quotes and schedules. It shows what can go to the factory, what is blocked, who needs to act and when the release window closes. Findings cite the source document, page or row, and hand-offs identify the missing evidence.

The repository contains a release board, a deterministic rules engine, a REST API and MCP tools that Kaya AI's procurement agent, Amber, can call. In the synthetic demo, a switchgear order is blocked after a revised purchase order raises the main breaker rating from the approved 3,200 A to 4,000 A.

[Try your own package](https://releasegate.pallabdas.me/try) · [Open the release board](https://releasegate.pallabdas.me/board) · [Judge guide](#for-judges-test-it-on-your-own-package) · [Quick start](#quick-start) · [MCP setup](apps/mcp/README.md) · [Track 03 coverage](#track-03-coverage) · [Accuracy](#accuracy)

[![ci](https://github.com/PDGamerSG/releasegate/actions/workflows/ci.yml/badge.svg)](https://github.com/PDGamerSG/releasegate/actions/workflows/ci.yml)
[![attribution](https://github.com/PDGamerSG/releasegate/actions/workflows/attribution.yml/badge.svg)](https://github.com/PDGamerSG/releasegate/actions/workflows/attribution.yml)

<p align="center">
  <img src="docs/images/hero.png" width="760" alt="ReleaseGate overview with the SWGR-A switchgear lineup and the purchase order change that blocks release">
</p>

## For judges: test it on your own package

Use any of these four paths to ask *"What changed, can I release it, and which pages prove it?"*

1. **In the browser.** Open [Try your own package](https://releasegate.pallabdas.me/try), pick a project policy, give the package tag and upload the package's files with its project's files (contract, authority matrix, schedule). With no documents to hand, choose a synthetic sample package and press **Load sample files**, then remove a file, such as the latest purchase order revision or the reviewed submittal, and decide again. The page shows the decision, every failing or unresolved rule with the quoted text and page that prove it, who must act, the release window and the drafted requests. Nothing is stored or sent. The hosted API sleeps when idle, so the first upload can take about a minute.
2. **From a local folder.** Run this command from the repository root with `uv` installed.

   ```bash
   uv run releasegate check data/synthetic/ALPHA/SWGR-A --project-id ALPHA --package-id SWGR-A --as-of 2026-12-07
   ```

   The sample returns `blocked` with the R5 citations, the hand-off to the engineer of record, the release window and unsent drafts. For your own package, supply its folder and put any shared contract, authority or schedule files in a sibling `project/` folder, or include them directly in the package folder. Omit `--as-of` to use today. Add `--json` for the full assessment, `--package-type` if the equipment type needs to be specified, or `--synthetic-data` to label copied sample files. `just check` accepts the same arguments. The exit code is 0 for `ready` with a firm release window, 1 for any other assessment result (including a provisional window), and 2 for a usage error.
3. **Through MCP, with one command.** `just demo` (or `uv run python scripts/demo_switchgear.py`) starts the MCP server over stdio and calls `assess_package` three times on switchgear SWGR-A. Expected output, abridged:

   ```text
   [approved] PO Rev 0 to Rev 2 match the approved 3200 A submittal
     decision: READY  (expected ready)  model cost: $0.0000
     release window: Provisional deadline 16 December 2026 for SWGR-A. Quote Q-SG-2231 was valid until 10 July 2026, so its lead time is no longer confirmed.
   [changed] PO Rev 3 raises the rating to 4000 A after approval
     decision: BLOCKED  (expected blocked)  time: 749 ms  model cost: $0.0000
     R5 fail: Main bus ampacity changed from 3200 A to 4000 A by PO Rev 3 after the 2026-08-14 approval; ...
         cites PO-ALPHA-1001_rev2.pdf p.1: "3200 A"
         cites PO-ALPHA-1001_rev3.pdf p.1: "4000 A"
         cites 262300-003_RevB_reviewed.pdf p.2: "3200 A"
     hand-off to engineer_of_record: An approved resubmittal showing main bus ampacity 4000 A as PO Rev 3 requires, ...
     drafted (not sent): resubmittal_request to supplier, approval_request to engineer_of_record, ...
   [unreviewed] The reviewed submittals and review transmittals are removed
     decision: NEEDS_HUMAN  (expected needs_human)  time: 453 ms  model cost: $0.0000
     R2 unresolved: No submittal for the package is on file as of 2026-12-07.
     hand-off to document_controller: Every revision of the submittal, with its review stamp and transmittal.
   SYNTHETIC DATA. 3/3 decisions as expected
   ```

   The script sends the files unchanged, except that it leaves out the scanned duplicate of submittal Rev B (the native copy is sent), and exits 1 if any decision differs. A test runs it in CI.
4. **From your own agent.** Call the MCP tool `assess_package` (or `POST /v1/assess`) with `project_id`, `package_id`, `as_of` and the files. It returns the decision and the `releasegate/1.0` envelopes for ingestion, readiness, configuration match, release window and drafts. To use the hosted MCP endpoint, ask the team for a bearer token; or run `docker compose -f deploy/docker-compose.yml up` and use `http://localhost:8001/mcp` with the local development token (see [Quick start](#quick-start)).

   Set `owner_furnished` for OFCI equipment (`--owner-furnished` with `releasegate check`). If omitted, the assessment looks for OFCI or owner-furnished wording in the package's purchase orders, submittals and tagged quotes and cites the wording it uses.

A package is decided under its project's policy in [`policies/`](policies). Uploads for a project with no policy are refused rather than judged under a default.

### What is live, preview or planned

| Capability | Status | Where |
|---|---|---|
| Read PDFs (text layer and Tesseract OCR), emails, spreadsheets, P6 and MS Project schedules, with cited values | Live | `assess_package`, `ingest_documents`, `/try` |
| Release decision from files: controlling revisions, configuration match, signer authority, review notes, rules R1 to R10 | Live | `assess_package`, `POST /v1/assess` |
| Release window and priority ranking | Live | `compute_release_window`, `rank_release_priority`, `POST /v1/assess` |
| Lead-time ranges by equipment type from past quotes, each number a value a cited quote prints; a new quote is checked against them | Live | `/lead-times`, `estimate_lead_time`, `POST /v1/lead-time`, `releasegate_worker lead-times` |
| Cited drafts (resubmittal, approval request, RFI, release letter) for a person to send | Live | `draft_actions`, `/drafts` |
| Release board, package review, evidence viewer, calendar, analytics | Live, on the engine's own output for synthetic Project Alpha | `/board`, `/packages/swgr-a` |
| Evidence graph and vendor scorecard | Live | `/graph`, `/vendors`, graph MCP tools |
| Revision comparison, weekly brief, evidence packet | Preview, off unless enabled | `RG_*_ENABLED` flags |
| Model fallback for fields the deterministic readers miss on unfamiliar layouts; each value is kept only if the grounding guard finds it on the page | Live with `RG_LLM_MODE=live`; off in replay mode and on the hosted API | `ingest_documents`, `assess_package`, `releasegate check` |
| Private deployment: the whole stack on a network with no route out, and an open-weight model on the same machine for the fallback | Live | `just offline`, `just offline-check`, `RG_LLM_PROVIDER=ollama` |
| Stored decisions per project and automatic re-run when a revision arrives | Planned | RG-064, Round 2 |
| Procore and Autodesk ACC connectors | Planned | Round 2 |

## Why this fits Amber

Kaya's OFCI workflow tracks owner-furnished, contractor-installed equipment from procurement through delivery. Kaya lets teams link submittals to the corresponding entries in their procurement and delivery (P&D) log. Amber could use that link to pass the reviewed submittal, current purchase order, approval records and schedule for one package to ReleaseGate over MCP. ReleaseGate returns a cited release decision, who needs to act and when the release window closes if the source documents support a date. [Kaya OFCI](https://usekaya.ai/products/ofci) · [Kaya Visual Linking](https://usekaya.ai/)

The Track 01 brief gives Amber the goal of getting the 480 V switchgear package for Project Alpha ordered by 2027-03-15 within budget X. ReleaseGate is a Track 03 specialist for the release-to-manufacture step in that workflow. In the synthetic SWGR-A example, PO Rev 3 raises the main breaker rating from the approved 3,200 A to 4,000 A. ReleaseGate cites both records, holds the release and asks the engineer of record for an approved resubmittal. [Challenge brief](research/challenge_brief.md) · [SWGR-A case](eval/reports/dev/ALPHA/SWGR-A.json)

## Track 03 coverage

The Track 03 brief lists eight specialists and asks for a suite in which each one is built deep. ReleaseGate covers the release-to-manufacture step in depth, and this table says what it leaves out.

| Specialist in the brief | Status | What ReleaseGate does | Where |
|---|---|---|---|
| Spec and submittal compliance | Built | Finds the controlling purchase order and the reviewed submittal. Marks each release-critical attribute as match, mismatch or missing, with a citation on both sides. Checks the signer's authority on the approval date and the open review notes, then decides under rules R1 to R10. It compares the submittal with the purchase order, not with a full specification section. | `assess_package`, `resolve_controlling_records`, `match_configuration`, `check_authority`, `track_review_notes`, `check_release_readiness` |
| Schedule and delivery risk | Built | Computes the latest safe release date from the quote's lead time, the required-on-site date, transit and buffers. Ranks packages across projects by readiness, days left and schedule impact, and names the next action, its owner and its due date. | `compute_release_window`, `rank_release_priority`, `calendar_events`, `draft_actions` |
| Lead time prediction | Built from the quotes on file | Gives the shortest, typical, plan-for and longest quoted lead time for an equipment type. Each number is a value a cited quote prints. The result states what the range rests on: the event that starts the clock, the kind of week, and the number of quotes, suppliers and projects. A new quote that is shorter than nine in ten past ones is flagged. It does not model market drivers such as factory load. | `estimate_lead_time`, [`/lead-times`](https://releasegate.pallabdas.me/lead-times) |
| Private deployment | Built | One command starts the whole stack on a network with no route out. A check proves that the containers cannot reach an outside address and that a package is still decided. The model fallback can use an open-weight model on the same machine. The local model was checked on one synthetic quote, not on the evaluation splits. | `just offline`, `just offline-check`, `RG_LLM_PROVIDER=ollama` |
| Vendor pre-qualification | Partial | Counts each vendor's delivery-risk signals from the project's own documents, with citations and no score. It does not check licensing, safety, finances or legal history, and gives no pass, flag or fail. | `graph_vendor_scorecard`, `graph_vendors` |
| Bid leveling | Not built | | |
| Product discovery | Not built | | |
| Vendor and subcontractor discovery | Not built | | |

The brief also lists what every specialist must do. Each line below points to where a reader can check it.

| The brief asks | What ReleaseGate does | Where to check |
|---|---|---|
| Callable by another agent | An MCP server over stdio and streamable HTTP with 21 tools, and 3 more behind preview flags. The same specialists are served over REST. | [`apps/mcp`](apps/mcp/README.md), [`apps/api/openapi.json`](apps/api/openapi.json) |
| Structured input and output | Pydantic models at every boundary, with 23 committed JSON Schemas. Decisions return the `releasegate/1.0` envelope. | [`packages/core/schemas/releasegate-1.0`](packages/core/schemas/releasegate-1.0), [SPEC §8](docs/SPEC.md#8-shared-output-envelope-releasegate10) |
| Sources for every answer | Each finding carries the document id, its SHA-256, the page, the box or row, and the quoted text. | Citation counts under [Accuracy](#accuracy), [citation tamper report](eval/reports/tamper.md) |
| A confidence score, and a hand-off when unsure | Confidence is computed from grounding, agreement between readers, rule determinism and completeness, never from a model's opinion of itself. A `needs_human` or `blocked` result names the role that must act, the reason and the evidence needed. | [SPEC §6](docs/SPEC.md#6-release-decision-rules) |
| Never make things up | A value is kept only if the page prints it. The decision, the comparisons and the date arithmetic are code, not a model. | [`grounding`](packages/docai/src/releasegate_docai/grounding), [citation tamper report](eval/reports/tamper.md) |
| No built-in answers | Product code cannot import the data generator or read the answer keys, and a test enforces it. Anyone can upload a package the engine has not seen. | [`tests/test_product_boundaries.py`](tests/test_product_boundaries.py), [browser sandbox](https://releasegate.pallabdas.me/try) |
| Easy to run | One Docker Compose command, with no key needed. | [Quick start](#quick-start) |
| Models, cost and response time | The model for each task, and the measured cost and latency of the published runs. | [Models, cost and latency](#models-cost-and-latency) |
| Shared data formats | Every tool reads the same `PackageRecords` snapshot and returns the same envelope, so one output feeds the next: ingestion, controlling records, the three checks, readiness, window, priority, drafts. | [`apps/mcp`](apps/mcp/README.md), [SPEC §5](docs/SPEC.md#5-specialist-suite-mcp-tools) |

## Features

| Feature | What it does |
|---|---|
| Document ingestion | Reads native and scanned PDFs, emails, spreadsheets and schedule files. Extracted values carry a citation to the source. |
| Revision and configuration checks | Finds the controlling purchase order and reviewed submittal. Compares release-critical attributes and flags changes made after approval. |
| Approval and review checks | Verifies a signer's authority on the date of approval and finds open review notes that block release. |
| Release decisions | Runs rules R1–R10 and returns `ready`, `ready_partial`, `blocked` or `needs_human` with a proof trace. For a block or unresolved check, it identifies who must act and the evidence they need. |
| Release dates and priority | Calculates the latest safe and optimistic release dates from supplier lead times and site requirements. Ranks packages by readiness, days left and schedule impact. |
| Lead-time ranges | Pools past supplier quotes by equipment type, clock basis and week type. Each number of a range is a value a cited quote prints, and fewer than five quotes give a hand-off, not a number. Flags a new quote that is shorter than nine in ten past ones. |
| Private deployment | Runs the whole stack on a network with no route out, with one command and a check that proves it. The model fallback can use an open-weight model served on the same machine. |
| Evidence viewer and graph | Opens highlighted source passages from the release board and traces document revisions, vendors and correspondence across the synthetic projects. |
| Drafts and calendar | Prepares cited release letters, approval requests, resubmittal requests and RFIs for human review. Publishes release and follow-up dates as an iCalendar feed. |

## How it works

Document readers extract facts with citations. Python rules check readiness, and schedule calculations produce the release window and priority.

```mermaid
flowchart TB
  files["Project files<br/>PDF, email, spreadsheet, schedule"]
  subgraph engine["Release engine"]
    ingest["Read and cite records<br/>packages/docai"]
    rules["Check release readiness<br/>packages/rules"]
    window["Calculate dates and rank packages<br/>packages/schedule"]
    ingest --> rules --> window
  end
  files --> ingest
  window -.-> snapshot["Engine exports<br/>Project Alpha"]
  snapshot --> web["Release board and evidence viewer<br/>apps/web"]
  browser["Browser"] --> web
  web --> api["REST API<br/>apps/api"]
  amber["Amber or another MCP client"] --> mcp["MCP server<br/>apps/mcp"]
  mcp --> ingest
  mcp --> rules
  mcp --> window
  api --> evidence_db[("Evidence graph<br/>Neo4j")]
  mcp --> evidence_db
```

The web app in this checkout reads engine exports for Project Alpha. The graph view queries Neo4j through the REST API and falls back to a bundled snapshot. MCP clients call `assess_package` for a readiness verdict from source files and can also call the document and scheduling tools individually. The snapshot-only readiness endpoint and tool ask for the original files. See the [architecture specification](docs/SPEC.md#10-architecture) and [MCP tool reference](apps/mcp/README.md#tools).

## Screenshots

The overview above and these 1440 × 900 browser views show synthetic Project Alpha.

| Release board | Package review |
|---|---|
| [![Release board with package priorities, decisions and release windows](docs/images/release-board.png)](https://releasegate.pallabdas.me/board) | [![SWGR-A review with the configuration mismatch and evidence the engineer must provide](docs/images/package-review.png)](https://releasegate.pallabdas.me/packages/swgr-a) |

## Tech stack

| Component | Purpose | License |
|---|---|---|
| Next.js, React and Tailwind CSS | Release board and evidence viewer | MIT |
| FastAPI and the MCP Python SDK | REST endpoints and tools for Amber | MIT |
| Pydantic | Document records, tool inputs and release envelopes | MIT |
| Postgres and Neo4j Community Edition | Relational storage and evidence graph | PostgreSQL License and GPL-3.0 |

See [Third-party software](#third-party-software) for the full dependency credits.

## Challenge entry

| | |
|---|---|
| Challenge | [The Dawn of Superintelligence · Kaya AI Grand Challenge](https://kaya-ai-grand-challenge.devpost.com/) (Edition 2) |
| Track | **Track 03, Vertical Agents** (a suite of Amber specialists). See [Track 03 coverage](#track-03-coverage). |
| Round 1 deadline | 8 December 2026, 11:59 PM, extended from 6 December ([Devpost update](https://kaya-ai-grand-challenge.devpost.com/updates)). Top 10 are announced on 12 December. The live finale is in Mumbai on 17 December. |
| Judging (Round 1) | Accuracy 40%, Customer value 30%, Trustworthiness 20%, Build quality 10%. Judges test with their own realistic inputs. |
| Full brief | [`research/challenge_brief.md`](research/challenge_brief.md) |

## Web app

The web app runs on its own, with no API or key. Its views in this checkout read a committed snapshot of the engine's output for synthetic Project Alpha. `just engine-export` runs ingestion, rules R1 to R10, the configuration match, the release window and the priority ranking over every Alpha package folder, writes the envelopes to `apps/web/src/preview/engine/`, and renders each cited page for the evidence viewer. `just web-snapshots` also rebuilds the drafts, the calendar, the weekly brief and the evidence packets from that run.

The engine export defaults to 7 December 2026. Run `just engine-export as_of=YYYY-MM-DD` to regenerate the board for another date.

```bash
pnpm --dir apps/web install
pnpm --dir apps/web dev          # http://localhost:3000
```

- `/` is the overview: the SWGR-A hold, its proof trace on the cited pages, the release window, the hand-offs and the envelope Amber reads.
- `/board`, `/packages/swgr-a`, `/review`, `/drafts`, `/priority`, `/analytics`, `/documents` and `/policy` are the app views. `/drafts` shows the cited drafts `draft_actions` writes, for a person to edit, approve and send themselves. Any citation opens its page in the evidence viewer.
- Every hand-off, on the package page and in the review queue, can be read in ten Indian languages through Sarvam when the API has a Sarvam key. The English stays on screen, and the page names any number, date or tag the translation lost.
- `/graph` is the evidence graph: all six synthetic projects as documents, packages, purchase order revisions, vendors and email, read from Neo4j through the API, or from a committed snapshot when the API does not answer.
- `/vendors` is the vendor scorecard: for each vendor, the purchase orders reissued, held, cancelled or unsigned, and the review comments and submittals on its packages, each count listing the documents behind it. It has no score.
- `/lead-times` shows the lead-time ranges of the six synthetic projects: for each equipment type and basis, the shortest, typical, plan-for and longest quoted lead time, each with the quote line, page and file hash it comes from. It lists the bases with too few quotes and their hand-offs, the quotes left out with the reason, and how the SWGR-A quote compares with the others. It is a committed snapshot of `estimate_lead_time` (`just lead-times-export`).
- `/calendar` is the release calendar: every hand-off due date and every package's latest and optimistic release dates, each cited. "Download .ics" saves it, and "Subscribe" adds the site's `/calendar/alpha.ics` feed to any calendar application, so later runs move the same entries.

## Quick start

You need Docker with Compose v2. Nothing else: no Python, Node or API key. From the repository root:

```bash
docker compose -f deploy/docker-compose.yml up --build    # or: just up
```

The first build takes a few minutes. When the API logs `Uvicorn running`, open:

- Web app: <http://localhost:3000>
- REST API and docs: <http://localhost:8000/docs> (probes at `/healthz` and `/readyz`)
- MCP over streamable HTTP: `http://localhost:8001/mcp`, with the header `Authorization: Bearer releasegate-dev-only`
- Neo4j Browser: <http://localhost:57474> (user `neo4j`, password `releasegate-dev-only`)

On every start the API applies the database migrations, then loads the six synthetic projects in `data/synthetic` into the evidence graph, then serves. Model calls replay recorded responses, so no key is needed. Every password and token in [`deploy/docker-compose.yml`](deploy/docker-compose.yml) is a local development default, and every port listens on `127.0.0.1` only. To turn on live extraction or hand-off translation, set `RG_LLM_MODE=live` with `ANTHROPIC_API_KEY`, or `RG_SARVAM_API_KEY`, in your shell before `up`.

`just down` stops the stack and keeps its data. `docker compose -f deploy/docker-compose.yml down -v` also deletes the database, graph and uploads, so the next start seeds from scratch.

Each service also builds on its own, from the repository root: `docker build -f apps/api/Dockerfile .`, and the same for `apps/mcp` and `apps/web`. The images run as unprivileged users. CI builds all three and fails on any critical vulnerability with a fix ([`.github/workflows/images.yml`](.github/workflows/images.yml)).

MCP over stdio, for Claude Desktop or Amber, runs from source: `uv run releasegate-mcp` (the tools and a Claude Desktop config are in [`apps/mcp`](apps/mcp/README.md)).

```bash
uv sync
uv run pytest
uv run python -m eval.run --split dev
```

### Private deployment

Some owners cannot send project documents to a public cloud. The same stack runs with no route to any outside address:

```bash
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.offline.yml up --build    # or: just offline
```

- **No route out.** Every service and store sits on one Docker network marked `internal`. Docker gives that network no gateway, so a container on it cannot connect to an outside address or resolve an outside name. The services publish no ports. One nginx container forwards ports 3000, 8000 and 8001 from `127.0.0.1` to the web app, the API and the MCP server, and nothing else. The Claude and Sarvam keys are emptied. See [`deploy/docker-compose.offline.yml`](deploy/docker-compose.offline.yml).
- **Proof.** `just offline-check` starts the stack, shows that the API, MCP and web containers can neither connect to `1.1.1.1:443` nor resolve `example.com`, runs the same probe from the gateway as a control, and then decides synthetic package SWGR-A through the gateway. [`tests/test_no_egress.py`](tests/test_no_egress.py) runs in CI on every pull request: it assesses each Project Alpha package with every socket call guarded and asserts that no connection was attempted.
- **No model needed.** The decision is code over the text layer and local OCR, so the stack decides a package with no model at all.
- **Local model, optional.** The model fallback for unfamiliar layouts can run on an open-weight model inside the same network. While online, `just offline-model` downloads `granite4:micro` (Apache-2.0, 2.1 GB) into a volume. Then start the stack with `RG_LLM_MODE=live` and `--profile local-model`. Every value the model proposes still passes the grounding guard. To use an Ollama server you already run, outside Docker, set `RG_LLM_PROVIDER=ollama` and `RG_OLLAMA_URL` for `releasegate check` or the API. See [ADR 0014](docs/decisions/0014-private-model-provider.md).

Build or load the images while online. After that the stack starts with the network cable out.

### Checks

Every pull request runs these checks in CI, and each one is required before merging:

| Check | Command | What it enforces |
|---|---|---|
| Lint | `just lint` | `ruff check` and `ruff format --check` over the Python workspace |
| Type check | `just typecheck` | `pyright`, strict for everything under `packages/` |
| Test | `just test` | `pytest`, including property tests |
| Web | `pnpm --dir apps/web lint`, `typecheck` and `build` | ESLint, strict TypeScript and a production build of the web app |
| No AI attribution | `scripts/check_attribution.sh` | No commit, pull request text or added line credits an AI tool |

Run the same checks locally before pushing:

```bash
uv sync
just lint && just typecheck && just test
```

Database and S3 tests need Postgres and MinIO. Start them with Docker and run the full suite:

```bash
just infra-up      # Postgres 16 on 55432, Redis on 56379, MinIO on 59000
just test-infra    # every test, including database and object-storage tests
just infra-down
```

### Deploy

Render hosts the [public demo](https://releasegate.pallabdas.me/), the [REST API](https://releasegate-api.onrender.com/docs), the token-protected MCP endpoint at `https://releasegate-mcp.onrender.com/mcp` and a private Postgres 16 database. The API and MCP server read a shared Neo4j AuraDB instance over TLS. [`render.yaml`](render.yaml) defines the deployment. Render deploys from `main` after CI passes when a service's files or its Blueprint change. The API runs migrations and syncs the evidence graph before deployment.

## Accuracy

The engine's decisions are scored against 43 frozen answer keys: every case of the dev split (25 packages of Projects Alpha, Beta and Delta, native PDFs) and of the calibration split (18 packages of Projects Gamma and Epsilon, mostly scans and faxes). Each key states the expected decision, the rules that fail or stay unresolved and the role that must act.

| Split | Cases | Decision accuracy | False `ready` | Sent to a person | Hand-off to the right role | Citations found where they point |
|---|---:|---:|---:|---:|---:|---:|
| [dev](eval/reports/dev.md) | 25 | **100.0%** (25/25) | **0** | 3 (12.0%) | 100.0% | 2,391 / 2,391 |
| [calibration](eval/reports/calibration.md) | 18 | **83.3%** (15/18) | **0** | 5 (27.8%) | 100.0% | 1,540 / 1,540 |

**976/976 tampered values stopped** in a separate Project Alpha benchmark. The verifier also found all 976 original citations at their cited locations. Rerun it with `uv run python -m eval.tamper`. [Citation tamper report](eval/reports/tamper.md)

What the numbers do and do not show:
- **Five calibration cases differ from the keys.** Four returned `needs_human` (GEN-E105, GEN-E106, UPS-E111 and XFMR-E109). SWGR-E101 returned `blocked` on R4 where the key expected `ready`. Both splits recorded zero false `ready` results.
- **Dev was used to fix the engine.** The first keyed dev run scored 92.0% and calibration 66.7%. Two false blocks on Beta (an uncategorised review note, and a partial release that covers a differently named part) and three reading faults were fixed, each with tests. The calibration cases were not tuned one by one.
- **The keys are not independent.** They were written from each case's documents and the outcome its story states in [SPEC §18](docs/SPEC.md) and [`data/README.md`](data/README.md), and frozen before the first scored run, by the ReleaseGate team, which also writes the rules code. See [`eval/CHANGELOG.md`](eval/CHANGELOG.md).
- **The held-out split is still sealed.** Project Zeta has no keys yet. They must be written by someone who has not written rules code, and its first run will be published as it is, misses included.

Rerun any split with `uv run python -m eval.run --split dev` (or `calibration`). CI runs the dev split on every pull request and fails on a false `ready`.

## Models, cost and latency

The document model router defaults to `claude-haiku-5-5` for classification, `claude-sonnet-5-5` for extraction and `claude-opus-5-5` for conflict adjudication. The local Docker setup uses replay mode.

No model ran in the published runs or the demo: classification, extraction and every decision are deterministic code over the text layer and OCR, so the measured model cost is $0.0000. The model client meters every call into `model_usage` when live extraction is switched on with `RG_LLM_MODE=live`.

With `RG_LLM_MODE=live`, ingestion asks `claude-sonnet-5-5` for purchase order, submittal, stamp, transmittal and quote fields that the deterministic readers left empty. The model may only point at printed lines. The grounding guard checks each one against the page, keeps it with the `model_extracted` method and lower confidence, and drops anything not printed there, so the rule stays unresolved and the package goes to a person. A live check on 6 December, on a synthetic one-page quote with labels the readers do not know, recovered the week type and clock start with citations for $0.0032 and about 2.5 s. It left an unusually labelled lead time empty, so that package still needs a person. See [`packages/docai/README.md`](packages/docai/README.md#model-extraction-fallback).

With `RG_LLM_PROVIDER=ollama`, the same fallback goes to an open-weight model served by Ollama on the operator's machine, and the Claude API is never contacted. The default is `granite4:micro` (3.4B parameters, Apache-2.0). A check on 8 December on the same kind of synthetic quote, on an Apple Silicon laptop with no GPU server, recovered the lead time and the clock start with citations in about 1.4 s at $0 API cost, and left the week type empty. That is one probe, not an evaluation: a small model finds fewer fields than `claude-sonnet-5-5`, a field it misses stays empty, and the package goes to a person. See [ADR 0014](docs/decisions/0014-private-model-provider.md).

Measured on the demo path (`just demo` on a developer Mac): each SWGR-A variant is decided in under 2 s, and the whole demo, including the MCP server start, takes about 6 s. With the scanned copy of submittal Rev B included, OCR adds about 15 s the first time that page is read; on a heavily loaded machine Tesseract can hit its 60 s page limit, and the engine then answers `needs_human` for the unread page rather than guessing.

Per-case latency in the dev run was 382 ms at p50 and 19,447 ms at p95. The calibration run took 4,777 ms at p50 and 15,640 ms at p95. Scanned pages are read twice by Tesseract (see [OCR](packages/docai/README.md#ocr-releasegate_docaiocr)), so cases with scans take longer. See [Accuracy](#accuracy) for the scores.

## Data

- All project data in this repository is **synthetic**, created by the team, and labeled `synthetic_data: true`.
- The team cites public references, such as contract clauses, where it uses them.
- [Data and provenance](docs/DATA.md) describes how the team generates documents and keeps answer keys independent.
- Synthetic documents are generated by `packages/synth`. Every organization, person and project in them is fictional, checked against a deny-list of real company names, and every page carries a synthetic-document footer.
- Rendered sets, their scenario files and their generator labels live under `data/`; see [`data/README.md`](data/README.md).

## Third-party software

ReleaseGate is built on these open-source projects:

| Project | Used for | License |
|---|---|---|
| [Pydantic](https://docs.pydantic.dev) | models, validation, JSON Schemas | MIT |
| [SQLAlchemy](https://www.sqlalchemy.org) and [Alembic](https://alembic.sqlalchemy.org) | database access and migrations | MIT |
| [psycopg](https://www.psycopg.org) | Postgres driver | LGPL-3.0 |
| [PyYAML](https://pyyaml.org) | policies and catalogs | MIT |
| [boto3](https://github.com/boto/boto3) | S3-compatible object storage | Apache-2.0 |
| [reportlab](https://www.reportlab.com/opensource/) | rendering synthetic PDFs | BSD |
| [PyMuPDF](https://pymupdf.readthedocs.io) | reading PDF text layers | AGPL-3.0 |
| [openpyxl](https://openpyxl.readthedocs.io) | writing synthetic xlsx workbooks | MIT |
| [xerparser](https://github.com/jjCode01/xerparser) | reading synthetic P6 XER files in tests | GPL-3.0 |
| [pytest](https://pytest.org) and [Hypothesis](https://hypothesis.readthedocs.io) | unit and property tests | MIT, MPL-2.0 |
| [Ruff](https://docs.astral.sh/ruff/), [Pyright](https://github.com/microsoft/pyright) and [uv](https://docs.astral.sh/uv/) | linting, type checking and packaging | MIT, MIT, MIT or Apache-2.0 |
| [Next.js](https://nextjs.org), [React](https://react.dev) and [Tailwind CSS](https://tailwindcss.com) | web app | MIT |
| [GSAP](https://gsap.com) | scroll and text animation on the overview | GSAP standard no-charge license |
| [Lenis](https://lenis.darkroom.engineering) | smooth scrolling on the overview | MIT |
| [three.js](https://threejs.org), [React Three Fiber](https://r3f.docs.pmnd.rs) and [drei](https://github.com/pmndrs/drei) | the 3D switchgear lineup | MIT |
| [Neo4j](https://neo4j.com) Community Edition and the [Neo4j Python driver](https://github.com/neo4j/neo4j-python-driver) | evidence graph store | GPL-3.0 (server), Apache-2.0 (driver) |
| [d3-force](https://d3js.org/d3-force) | evidence graph layout | ISC |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [Starlette](https://www.starlette.io) and [Uvicorn](https://www.uvicorn.org) | the MCP server and its HTTP transport | MIT, BSD-3-Clause, BSD-3-Clause |
| [yaml](https://eemeli.org/yaml/) | reading policies in the web app | ISC |
| [json-schema-to-typescript](https://github.com/bcherny/json-schema-to-typescript) | envelope types for the web app | MIT |
| [Inter](https://rsms.me/inter/), [Newsreader](https://github.com/productiontype/Newsreader) and [Geist Mono](https://github.com/vercel/geist-font) | typefaces | SIL Open Font License 1.1 |

Hand-off translation calls [Sarvam](https://www.sarvam.ai)'s hosted translation API (`mayura:v1`) when `RG_SARVAM_API_KEY` is set.

Two web components are adapted from community components on [21st.dev](https://21st.dev) and restyled with the project's own tokens: the command menu from "Command Palette" by ebnsina, and the panel meter digits from "Segmented LCD Number Ticker" by shadcnspace.

## Repository map

```text
README.md            this file
HANDOFF.md           start here when taking over: state, first actions, kickoff prompt
AGENTS.md            working rules for people and coding agents
CLAUDE.md            points Claude Code to AGENTS.md
IDEATION.md          research and idea selection history
docs/SPEC.md         full product and build specification
docs/BUILD_GUIDE.md  how to build: pull request loop, commits, quality bar
docs/BACKLOG.md      every feature as a numbered pull request
docs/PROGRESS.md     where work stopped; updated every pull request
docs/EXPANSION.md    how to grow the product, with ranked ideas
docs/decisions/      architecture decision records
research/            official brief, independent reviews, competitor research
apps/web/            Next.js release board, evidence viewer and demo snapshots
scripts/             repository tooling (attribution check)
.githooks/           commit-msg hook (enable with git config core.hooksPath .githooks)
.github/             pull request template and CI workflows
.claude/settings.json  Claude Code project settings (attribution off)
```

See the [workspace layout](docs/SPEC.md#12-repository-layout) for the service and package breakdown.

## Documentation

### Start here

- [Product specification](docs/SPEC.md) covers the release rules, architecture, APIs and build plan.
- [MCP setup and tool reference](apps/mcp/README.md) covers tool inputs, outputs and connection options.
- [REST API reference](apps/api/README.md) covers endpoints, request limits and settings.
- [Data and provenance](docs/DATA.md) covers the synthetic corpus and independent answer keys.
- [Evaluation guide](eval/README.md) explains how to run and interpret an evaluation.
- [Build guide](docs/BUILD_GUIDE.md), [backlog](docs/BACKLOG.md) and [work log](docs/PROGRESS.md) record repository conventions and development progress.
- [Contributor handoff](HANDOFF.md) and [repository instructions](AGENTS.md) cover how to resume work.
- [Roadmap](docs/EXPANSION.md) describes future work, and [challenge notes](IDEATION.md) explain the choice of problem.

## Known limits

- **Simulated data.** The bundled demo and evaluation use fictional project documents. The ReleaseGate team wrote both the frozen dev and calibration answer keys and the rules they score.
- **Replay mode.** The local Docker stack defaults to replay mode, and the hosted API is configured to use it. In this mode, model calls use recorded responses and the model fallback for missing fields is off. The published scores and demo used deterministic text and OCR readers and made zero model calls.
- The release board shows bundled engine results for synthetic Project Alpha. Assessments from `releasegate check`, the browser sandbox, `POST /v1/assess` and the MCP tool `assess_package` run from the supplied files and return their result directly. [Browser sandbox](https://releasegate.pallabdas.me/try)
- A scan with no text layer is read by Tesseract OCR. A badly degraded page or stamp goes to `needs_human` rather than being guessed.
- **Private deployment.** The air-gapped profile is proven for the decision path, which calls no model. The local model was checked on one synthetic quote, not on an evaluation split, and its container (`--profile local-model`) is not part of `just offline-check`.
- Automatic re-evaluation on document changes and live Procore and Autodesk ACC integrations are on the [Round 2 roadmap](docs/SPEC.md#25-round-2-roadmap-top-10-1217-december).

## License

The project license is pending. See [Third-party software](#third-party-software) for dependency licenses.
