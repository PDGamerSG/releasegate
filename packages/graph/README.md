# releasegate-graph

The evidence graph: every document of a project folder, what product code read from it, and how the documents link to each other. The graph is projected by deterministic Python, stored in Neo4j, and read by the API (`/v1/graph`) and the web app (`/graph`).

No language model is called. Document types come from the docai classifier's filename and structure rules; purchase order fields come from the PO extractor and keep only grounded values; email threads come from the email parser.

## Model (`releasegate_graph.model`)

| Node label | Id | Made from |
|---|---|---|
| `Project` | `project:ALPHA` | the folder's `manifest.json` |
| `Package` | `package:ALPHA/SWGR-A` | a package folder in the manifest |
| `Document` | `doc:<sha256>` | one node per distinct file content, so identical copies under different names are one document |
| `PurchaseOrder` | `po:ALPHA/PO-ALPHA-1001` | a PO number read from a purchase order document |
| `Vendor` | `vendor:<slug>` | the supplier named on a purchase order |
| `Person` | `person:<address>` | an address on a project email |

| Relationship | From, to | Meaning |
|---|---|---|
| `HAS_PACKAGE` | Project, Package | the package belongs to the project |
| `FILED_UNDER` | Document, Package or Project | where the file sits in the folder |
| `REVISION_OF` | Document, PurchaseOrder | the document is a revision of the order (`revision` on the link) |
| `SUPERSEDES` | Document, Document | a later PO revision replaces an earlier one (`basis`: `stated` when the document says so, `revision_order` otherwise) |
| `SUPPLIED_BY` | PurchaseOrder, Vendor | the order's supplier |
| `ORDERED_FOR` | PurchaseOrder, Package | the package the order buys |
| `SENT`, `SENT_TO` | Person, Document; Document, Person | email sender and recipients |
| `REPLIES_TO` | Document, Document | an email replies to an earlier one, as the email parser threads them |
| `ATTACHES` | Document, Document | an email carries an attachment that is also a project file |

`GraphBuilder` drops `None` properties, merges repeated nodes (earlier values win), and refuses an edge to an unknown node. Labels and relationship types are closed enums, so they are the only text ever formatted into Cypher; every value is a query parameter.

## Projection (`releasegate_graph.project`)

`project_folder(folder)` projects one synthetic project; `project_corpus(root)` projects every project under `data/synthetic`. Projecting all six projects (444 files) takes about 7 seconds. Code here never reads `data/answer_keys/`, `eval/` or labels.

## In-memory answers (`releasegate_graph.insights`)

`stats`, `vendor_exposure`, `vendor_scorecard`, `people_activity` and `subgraph` answer the same questions as the store, over a `Graph` in memory. The store tests check that Neo4j gives the same answers.

`vendor_scorecard` counts each vendor's delivery-risk signals: PO revisions reissued, on hold, cancelled or not executed, and the review comments and submittals filed under packages that only it supplies. Each count is the list of documents it rests on, with sha256 and printed text. There is no score; see [ADR 0008](../../docs/decisions/0008-vendor-scorecard.md).

## Store (`releasegate_graph.store`)

`GraphStore.from_settings(settings)` opens the Neo4j driver from `RG_NEO4J_*` and returns `None` when no graph is configured.

- `write(graph)` upserts nodes and links with `UNWIND … MERGE` under a unique `Entity.id` constraint, tags them with a sync id, then removes what the previous sync left behind. Re-running a sync is safe.
- `stats`, `projects`, `subgraph`, `neighborhood`, `search`, `vendors`, `vendor_scorecard`, `people` are read queries routed to readers. `vendor_scorecard` reads the part of the graph it needs and counts it with the in-memory function, so both sources count the same way.

| Variable | Default | Meaning |
|---|---|---|
| `RG_NEO4J_URI` | unset | full URI, for example `bolt://localhost:57687` |
| `RG_NEO4J_HOST`, `RG_NEO4J_PORT` | unset, `7687` | host and port, used when no URI is set (Render gives the host) |
| `RG_NEO4J_USER` | `neo4j` | user |
| `RG_NEO4J_PASSWORD` | unset | password |
| `RG_NEO4J_DATABASE` | `neo4j` | database name |

## Commands

```bash
uv run python -m releasegate_graph sync data/synthetic --wait 60          # project and write to Neo4j
uv run python -m releasegate_graph export data/synthetic --out-dir apps/web/public/graph   # web snapshot
```

`sync` exits with code 2 when no Neo4j is configured. `export` writes `index.json` (schema `releasegate-graph/1`: stats, projects, vendors, people) and one file per project, the same shapes the API returns.

## Tests

`uv run pytest packages/graph` runs the model, projection, insight and CLI tests. The store tests need a Neo4j and run when `RG_TEST_NEO4J_URI` is set (`just test-infra`, and the Neo4j service in CI).

## Not yet in the graph

Verdicts, findings and extracted facts. They join when the decision endpoints exist (RG-064). Until then the web app overlays the labelled Alpha preview envelopes, matched by sha256.
