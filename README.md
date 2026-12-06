# ReleaseGate

[![ci](https://github.com/PDGamerSG/releasegate/actions/workflows/ci.yml/badge.svg)](https://github.com/PDGamerSG/releasegate/actions/workflows/ci.yml)
[![attribution](https://github.com/PDGamerSG/releasegate/actions/workflows/attribution.yml/badge.svg)](https://github.com/PDGamerSG/releasegate/actions/workflows/attribution.yml)

**A release-to-manufacture control tower for long-lead electrical equipment.** It is built as a suite of MCP specialists for Kaya AI's procurement agent, Amber.

> **Status: specification complete, code not started.** Building starts 3 December 2026. Round 1 closes on **6 December 2026 at 23:45 IST**.
> If you are picking this repository up, read [Start here](#start-here) first.

---

## The question it answers

Data center projects depend on long-lead gear such as switchgear, transformers, generators and UPS. For each package of that equipment, the buyer has to answer one question every day:

> **Can I release this package to the factory today? If not, what exactly blocks it, who has to clear it, and how many days do I have left?**

Getting this wrong is expensive:
- **Releasing too early or wrongly** builds the wrong configuration. One example is a PO revised after the drawings were approved.
- **Releasing too late** loses the factory slot and pushes energization back by months.

ReleaseGate reads the project's own records:
- PO revisions
- submittals and stamped transmittals
- review notes
- the authority matrix and delegations
- contract clauses
- supplier quotes
- the schedule

From them it returns one of four decisions: **ready**, **ready_partial**, **blocked** or **needs_human**. Every reason is cited to a page, region or row. It also calculates the latest safe release date and ranks every package by urgency.

## Challenge entry

| | |
|---|---|
| Challenge | [The Dawn of Superintelligence · Kaya AI Grand Challenge](https://kaya-ai-grand-challenge.devpost.com/) (Edition 2) |
| Track | **Track 03, Vertical Agents** (a suite of Amber specialists) |
| Round 1 deadline | 6 December 2026, 23:45 IST. Top 10 are announced on 12 December. The live finale is in Mumbai on 17 December. |
| Judging (Round 1) | Accuracy 40%, Customer value 30%, Trustworthiness 20%, Build quality 10%. Judges test with their own realistic inputs. |
| Full brief | [`research/challenge_brief.md`](research/challenge_brief.md) |

## What it includes

| # | Specialist (MCP tool) | What it does |
|---|---|---|
| 1 | `ingest_documents` | Turns PDFs (native or scanned), emails, spreadsheets and P6 schedules into typed records, each field grounded to a page and region |
| 2 | `resolve_controlling_records` | Works out which PO revision and which submittal revision control the package |
| 3 | `match_configuration` | Compares the PO and the approved submittal on release-critical attributes |
| 4 | `check_authority` | Checks that each approver had valid authority on the date they signed |
| 5 | `track_review_notes` | Tracks open and closed "approved as noted" items, and which of them block release |
| 6 | `check_release_readiness` | Gives the decision (ready / ready_partial / blocked / needs_human), with a rule-by-rule proof |
| 7 | `compute_release_window` | Calculates the latest safe release date from the required-on-site date, lead time and its clock basis, transit and buffers |
| 8 | `rank_release_priority` | Ranks every package by status, slack, float and cost of delay |
| 9 | `draft_actions` | Drafts release letters, resubmittal requests, approval requests and RFIs, each point cited. It never sends them. |
| 10 | `watch_changes` (Round 2) | Re-runs affected decisions when a new document arrives |

Around the specialists:
- a FastAPI and MCP gateway
- background workers
- Postgres with an append-only event log
- a Next.js web app with a release board and click-to-evidence PDF highlights
- connectors for Procore, ACC, email and P6
- one-command Docker setup, a cloud demo URL and a private, air-gapped mode
- an evaluation lab with independently written answer keys

The full design is in **[`docs/SPEC.md`](docs/SPEC.md)**.

## Start here

Whoever continues this work, person or coding agent, should first read **[`HANDOFF.md`](HANDOFF.md)**. It covers the state of the repository, the first actions, the rules, and a kickoff prompt for a new Claude Code session. Then read in this order:

1. **[`docs/SPEC.md`](docs/SPEC.md):** what the product is, everything it must understand, the rules, the algorithms, the architecture and the day-by-day build plan. It is the source of truth.
2. **[`docs/BUILD_GUIDE.md`](docs/BUILD_GUIDE.md):** how to build it. It covers first-session setup, the one-item-one-pull-request loop, commit rules, the quality bar, and the rule against AI attribution.
3. **[`docs/BACKLOG.md`](docs/BACKLOG.md):** every feature as a numbered pull request, in build order: 98 items and about 250 commits for Round 1, then 22 more for Round 2.
4. **[`docs/PROGRESS.md`](docs/PROGRESS.md):** where the last session stopped. Read it at the start of every session.
5. **[`AGENTS.md`](AGENTS.md):** product principles and what never to do.
6. **[`docs/EXPANSION.md`](docs/EXPANSION.md):** how to grow the product after the core is built, with 20 ranked ideas.
7. **[`research/challenge_brief.md`](research/challenge_brief.md):** the official rules. Breaking a mandatory rule costs the entry.
8. **[`IDEATION.md`](IDEATION.md)** and **[`research/`](research/):** why this idea was chosen, the competitors, and the independent reviews.

**The next action** is the first-session setup in [BUILD_GUIDE §4](docs/BUILD_GUIDE.md#4-first-session-setup), followed by backlog item **RG-001 · Workspace scaffold**.

## Web app

The web app runs on its own, with no API or key. Its views read a committed snapshot of the engine's own output for synthetic Project Alpha: `just engine-export` runs ingestion, rules R1 to R10, the configuration match, the release window and the priority ranking over every Alpha package folder, writes the envelopes to `apps/web/src/preview/engine/`, and renders each cited page for the evidence viewer. `just web-snapshots` also rebuilds the drafts, the calendar, the weekly brief and the evidence packets from that run.

```bash
pnpm --dir apps/web install
pnpm --dir apps/web dev          # http://localhost:3000
```

- `/` is the overview: the SWGR-A hold, its proof trace on the cited pages, the release window, the hand-offs and the envelope Amber reads.
- `/board`, `/packages/swgr-a`, `/review`, `/drafts`, `/priority`, `/analytics`, `/documents` and `/policy` are the app views. `/drafts` shows the cited drafts `draft_actions` writes, for a person to edit, approve and send themselves. Any citation opens its page in the evidence viewer.
- Every hand-off, on the package page and in the review queue, can be read in ten Indian languages through Sarvam when the API has a Sarvam key. The English stays on screen, and the page names any number, date or tag the translation lost.
- `/graph` is the evidence graph: all six synthetic projects as documents, packages, purchase order revisions, vendors and email, read from Neo4j through the API, or from a committed snapshot when the API does not answer.
- `/vendors` is the vendor scorecard: for each vendor, the purchase orders reissued, held, cancelled or unsigned, and the review comments and submittals on its packages, each count listing the documents behind it. It has no score.
- `/calendar` is the release calendar: every hand-off due date and every package's latest and optimistic release dates, each cited. "Download .ics" saves it, and "Subscribe" adds the site's `/calendar/alpha.ics` feed to any calendar application, so later runs move the same entries.

The same preview is deployed at **<https://releasegate.pallabdas.me>** (Render's own address, <https://releasegate-web.onrender.com>, serves the same service). [`render.yaml`](render.yaml) is the Blueprint. Every service runs on a paid plan, so nothing sleeps between visits: the web app on 1 CPU and 2 GB, the API (<https://releasegate-api.onrender.com>, probes at `/healthz` and `/readyz`, documentation at `/docs`) on 2 CPU and 4 GB with a 10 GB disk for uploads, and Postgres 16 on 0.5 CPU and 1 GB, reachable only from Render's private network. The evidence graph lives in a Neo4j AuraDB instance, reached over TLS. Migrations and the evidence graph sync run before each API deploy, and a failed graph sync leaves the graph routes answering 503 without blocking the deploy. Render redeploys a service for each commit on `main` once its CI checks pass, and only when that service's files or the Blueprint changed. The MCP server (<https://releasegate-mcp.onrender.com/mcp>, streamable HTTP with a bearer token that the owner hands out) runs on 1 CPU and 2 GB and reads the same Neo4j AuraDB instance. The worker joins the Blueprint under RG-063.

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
uv run python -m eval.run --split heldout
```

## Checks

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

## Models, cost and latency

The brief requires measured numbers. This table is filled in from the first frozen evaluation run.

| Step | Model | Cost per run | Latency p50 / p95 |
|---|---|---|---|
| Document classification | `claude-haiku-5-5` | measured on 5 Dec | measured on 5 Dec |
| Field extraction | `claude-sonnet-5-5` | measured on 5 Dec | measured on 5 Dec |
| Conflict adjudication (rare) | `claude-opus-5-5` | measured on 5 Dec | measured on 5 Dec |
| Private mode | open-weight via Ollama or vLLM | measured in Round 2 | measured in Round 2 |

## Data

- All project data in this repository is **synthetic**, created by the team, and labeled `synthetic_data: true`.
- No confidential client data is used.
- Public references, such as contract clauses, are cited where they are used.
- How the data is generated, and how the answer keys are kept independent, is documented in `docs/DATA.md`, which is written during the build.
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
| [Geist and Geist Mono](https://github.com/vercel/geist-font) | typefaces | SIL Open Font License 1.1 |

Hand-off translation calls [Sarvam](https://www.sarvam.ai)'s hosted translation API (`mayura:v1`) when `RG_SARVAM_API_KEY` is set.

Two web components are adapted from community components on [21st.dev](https://21st.dev) and restyled with the project's own tokens: the command menu from "Command Palette" by ebnsina, and the panel meter digits from "Segmented LCD Number Ticker" by shadcnspace.

## Repository map

```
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
apps/web/            Next.js web app; reads preview envelopes until the API lands
scripts/             repository tooling (attribution check)
.githooks/           commit-msg hook (enable with git config core.hooksPath .githooks)
.github/             pull request template and CI workflows
.claude/settings.json  Claude Code project settings (attribution off)
```

The planned code layout (`apps/`, `packages/`, `data/`, `eval/`, `deploy/`) is in [SPEC §12](docs/SPEC.md#12-repository-layout).

## Open decisions for the team

These must be settled before submission:
- Division: Students or Professionals.
- Names and affiliations of all 2–4 members.
- A license for the code.
- Who writes the independent answer keys. This must not be the person who writes the rules engine.
