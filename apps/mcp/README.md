# releasegate-mcp

The MCP server. It exposes the ReleaseGate specialists as tools so that Amber, Claude Desktop or any MCP client can call them one at a time or chained. It serves both stdio and streamable HTTP.

It is built on the official MCP Python SDK 2.x (`MCPServer`, formerly FastMCP).

Ask `assess_package` first: it takes a package's files and returns the release decision, both sides of any cited mismatch, who must act, the release window and the drafted requests. The other tools run one step each.

Every tool is read-only:
- No tool writes, sends or contacts anyone.
- No model is called. The classifier and the document readers run deterministic rules over the text layer.

## Tools

| Tool | Input | Output |
|---|---|---|
| `classify_document` | `file_name`, `content_base64` | Document type, confidence, the words that decided it, sha256 and `doc_id`. `needs_human` when the type is unknown or the confidence is below 0.6. |
| `extract_purchase_order` | `file_name`, `content_base64`, optional `package_type` | A `PoRevision` record. Every value cites page, box and quote, and values not printed in the document are dropped and listed as issues. `needs_human` when the number or revision cannot be read. |
| `assess_package` | `project_id`, `package_id`, `as_of` (with a zone), `files` (as for `ingest_documents`), optional `package_type`, `synthetic_data` and `owner_furnished` | **Start here.** One call from the files to the answer: `decision` (`ready`, `ready_partial`, `blocked` or `needs_human`), the `ingest`, `readiness`, `configuration`, `window` and `drafts` envelopes, the files it could not read, `timing_ms` and `model_cost_usd`. |
| `ingest_documents` (tool 1) | `project_id`, `package_id`, `as_of` (with a zone), `files` (1 to 100, each `file_name` and `content_base64`, 60 MB together), optional `package_type` and `synthetic_data` | `envelope` (a `releasegate/1.0` envelope, `needs_human` with a hand-off to the document controller when a file cannot be classified) and `result`: the `PackageRecords` snapshot, one report per file (type, the words that decided it, readers run, record counts, `duplicate_of`), every extraction issue and the unknown files. See [`packages/docai`](../../packages/docai/README.md#ingestion-pipeline-releasegate_docaiingest). |
| `resolve_controlling_records` (tool 2) | `records`: a `PackageRecords` snapshot | A `releasegate/1.0` envelope |
| `match_configuration` (tool 3) | `records` | A `releasegate/1.0` envelope |
| `check_authority` (tool 4) | `records` | A `releasegate/1.0` envelope |
| `track_review_notes` (tool 5) | `records` | A `releasegate/1.0` envelope |
| `check_release_readiness` (tool 6) | `records` | A `needs_human` envelope asking the document controller to provide source files through `assess_package`. |
| `compute_release_window` (tool 7) | `records`, optional `readiness`: the package's `check_release_readiness` envelope | A `releasegate/1.0` envelope whose `result` gives `latest_release`, `optimistic_release`, `slack_days`, the binding event, the package's schedule float and delay cost, and every input with its source. `needs_human` with the supplier's question when the quote's clock basis or week type is missing or ambiguous. See [`packages/schedule`](../../packages/schedule/README.md). |
| `rank_release_priority` (tool 8) | `envelopes`: up to 400 readiness and window envelopes of any packages and projects | A `releasegate/1.0` envelope whose `result.rows` rank the packages by SPEC §7.2, each with `next_action`, `owner_role`, `due_date` and evidence |
| `estimate_lead_time` | `records`: 1 to 200 `PackageRecords` snapshots of any projects, `as_of` (with a zone), optional `package_type` and `target` (`project_id`, `package_id`) | A `LeadTimeResult`: for each equipment type and basis, the shortest, typical, plan-for and longest quoted lead times, each a value a cited quote prints; `needs_human` with a hand-off under five quotes; quotes with no clear basis in `skipped`; and the target package's own quote compared with the others. See [ADR 0015](../../docs/decisions/0015-lead-time-ranges.md). |
| `draft_actions` (tool 9) | `envelopes`: 1 to 20 envelopes from the tools above, for one package | A `releasegate/1.0` envelope whose `result.drafts` are cited requests and RFIs, and a release letter only from a ready verdict. Nothing is sent. See [`packages/actions`](../../packages/actions/README.md). |
| `calendar_events` | `envelopes`: 1 to 200 envelopes from any packages of a project | A `CalendarResult`: each hand-off due date and each window's latest and optimistic release date as a cited all-day event, earliest first, and the windows that gave no date. See [ADR 0009](../../docs/decisions/0009-release-calendar.md). |
| `compare_revisions` (preview) | `snapshots` with two `resolve_controlling_records` envelopes for one package | A `RevisionComparison` with cited before-and-after values, unknowns and both runs' original hand-offs. Set `RG_REVISION_COMPARISON_ENABLED=true` to register the tool. See [ADR 0010](../../docs/decisions/0010-revision-comparison.md). |
| `executive_brief` (preview) | `envelopes` with readiness verdicts and optional release-window results | A seven-day `ExecutiveBrief` with source runs, findings, hand-offs and cited dates. Set `RG_EXECUTIVE_BRIEF_ENABLED=true` to register the tool. See [ADR 0011](../../docs/decisions/0011-executive-brief.md). |
| `release_evidence_packet` (preview) | `verdict` plus optional matching `controlling_records` and a `newer_verdict` | A `ReleaseEvidencePacket` that retains the supplied decision, document versions, citations and hand-offs. Set `RG_RELEASE_EVIDENCE_ENABLED=true` to register the tool. See [ADR 0012](../../docs/decisions/0012-release-evidence-packet.md). |
| `graph_overview` | none | The projects and node and link counts of the evidence graph, and which source answered |
| `graph_project` | `project`, optional `package` | One project's documents, orders, packages, vendors and people, with their links |
| `graph_neighborhood` | `node_id`, `depth` (1 or 2), `limit` | A node and what lies within one or two links of it |
| `graph_search` | `text`, `limit` | Nodes whose name contains the text |
| `graph_vendors` | none | Each vendor's projects, packages, orders and revisions |
| `graph_vendor_scorecard` | none | Each vendor's delivery-risk signals, counted and cited, with no score |
| `graph_people` | none | People on project email, busiest first |

How the package tools work:
- Each tool loads the project's policy from `policies/<project>.yaml` and resolves the controlling records first. The envelope it returns is the same one the rules package builds and tests; the server adds only the run id and `timing_ms`.
- A project with no policy file is refused with a tool error. The server never falls back to a default policy.
- The tools take a records snapshot because the stored records and the decision endpoints (RG-064) do not exist yet. When they do, the tools will also accept `project_id`, `package_id` and `as_of`.
- `assess_package` checks rules R1 to R10 on server-ingested files. Its readiness envelope answers `ready` only when all ten rules pass with cited evidence.
- `compute_release_window` uses the same policy and accepts a readiness verdict from the same assessment inputs. An expired or undated quote gives the buyer a reconfirmation hand-off and makes its calculated dates provisional.

The graph tools read Neo4j when `RG_NEO4J_URI` or `RG_NEO4J_HOST` is set. Otherwise they project the folders under `RG_CORPUS_DIR` in memory, with the same projection that fills Neo4j. That projection starts in the background when the server starts and takes about 7 seconds.

## Run

```bash
uv run python -m releasegate_mcp                     # stdio, for a desktop client
uv run python -m releasegate_mcp --transport http    # streamable HTTP at http://127.0.0.1:8001/mcp
```

HTTP access rules:
- Over HTTP, every request except `GET /healthz` must carry `Authorization: Bearer $RG_MCP_TOKEN` once a token is set.
- The server refuses to bind an address other than localhost without a token.
- On localhost, the SDK's DNS-rebinding protection checks the `Host` and `Origin` headers.

| Variable | Default | Meaning |
|---|---|---|
| `RG_MCP_HOST` | `127.0.0.1` | Interface the HTTP transport binds. Containers set `0.0.0.0`. |
| `RG_MCP_PORT` | `8001` | HTTP port |
| `RG_MCP_TOKEN` | unset | Bearer token for HTTP. Required off localhost. |
| `RG_POLICIES_DIR` | `policies` | Per-project release policies |
| `RG_CORPUS_DIR` | `data/synthetic` | Project folders for the graph tools when no Neo4j is set |
| `RG_NEO4J_*` | unset | The evidence graph, as in [`packages/graph`](../../packages/graph/README.md) |

Relative paths resolve against the working directory, so start the server from the repository root.

## Claude Desktop

Add this to `claude_desktop_config.json`, with the path of your clone:

```json
{
  "mcpServers": {
    "releasegate": {
      "command": "uv",
      "args": ["--directory", "/path/to/releasegate", "run", "python", "-m", "releasegate_mcp"]
    }
  }
}
```

To reach the cloud server instead, give a client that supports streamable HTTP the URL `https://releasegate-mcp.onrender.com/mcp` and the header `Authorization: Bearer <token>`. The owner holds the token.

A chained call takes three steps:
1. Call `extract_purchase_order` on each PO revision PDF.
2. Put the records into `PackageRecords.po_revisions`.
3. Call `resolve_controlling_records`.

The tests do exactly that with the Alpha SWGR-A revisions.

## Tests

`uv run pytest apps/mcp` calls every tool over an in-memory MCP session, including the error paths:
- bad base64
- a file that is not a PDF
- a project with no policy, or a policy filed under another project
- a project id containing a path
- a graph database that does not answer
- missing project folders

It also checks the token gate.
