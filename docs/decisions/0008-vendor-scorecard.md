# 0008 · A vendor scorecard of cited counts, with no score

- **Status** Accepted
- **Date** 2026-12-05
- **Backlog item** RG-202

## Context

One late factory can hold several sites. A buyer deciding where to chase first wants to know which vendors keep reissuing purchase orders, which have orders on hold or cancelled, and whose packages keep coming back with review comments. The research note of 5 December ranked this seventh, because Edition 1 rewarded delivery-risk work (see `research/feature_research_2026-12-05.md`).

The evidence graph (ADR 0004) already links every purchase order revision to its order and vendor, and every document to the package folder it was filed in. The `/graph` page shows each vendor's orders and projects, but nothing about what those orders went through.

A delivery-risk score is tempting, and it is the wrong thing to build. A weighted score would be a prediction with no answer key behind it. A low score would read as "safe" when it only means that no such document is on file.

## Decision

Add `vendor_scorecard` to `releasegate_graph.insights`. For each vendor it counts six signals, and each count is the list of documents it rests on:

| Signal | Counted from |
|---|---|
| PO revisions reissued | Revisions of the vendor's orders on file after each order's first revision on file. Copies of one revision count once. |
| PO revisions on hold | Revisions that print the status *on hold* |
| PO revisions cancelled | Revisions that print the status *cancelled* |
| PO revisions not executed | Revisions whose signature block was read as not executed |
| Review comment documents | Documents classified as review comments, filed under a package that only this vendor supplies |
| Submittal documents | Documents classified as submittals, filed under such a package |

- **What is cited.** Each counted document carries its `doc_id`, file name, sha256, project, package and, for a PO signal, the purchase order number, the revision and the text it was read from. The projection now keeps the status and signature text (`status_quote`, `executed_quote`) beside the revision text it already kept.
- **No score.** The output has counts and documents only. Vendors are listed with the most orders first, as the exposure panel lists them. A test fails if a field named like a score, a risk, a rank or a weight is added.
- **Shared packages.** A package with an order from another vendor, or from a supplier that could not be read, is listed as shared. Its documents count for no vendor, because the graph cannot say whose submittal it is.
- **One way of counting.** Neo4j answers by reading the part of the graph the scorecard needs (vendors, orders, packages, PO revision documents and the counted package documents) and running the same function. The store test checks that both give the same answer.

**Where it is served.** `GET /v1/graph/vendors/scorecard` in the API, the read-only `graph_vendor_scorecard` MCP tool, the `scorecard` list of the graph snapshot, and a new `/vendors` page. The page has totals for each signal, a table that can be sorted by any column, and each vendor's cited documents, with a link that opens each one in the evidence graph. The graph page now accepts `?project=` and `?node=`.

## Options considered

- **A weighted delivery-risk score, as Edition 1 entries showed.** It was rejected. There is no answer key for it, and AGENTS.md asks for confidence from evidence and never from opinion. The counts are what a score would be built from, and a person can weigh them.
- **Lead-time and slip prediction from dates.** The synthetic projects have no promised and actual delivery dates to learn from. Lead-time ranges from quotes are a separate item (rank 6, which needs the quote extractor, RG-040).
- **Counting every document under a vendor's packages.** Transmittals and schedules say little about a vendor's delivery. Review comments and submittals show review cycles, so only those are counted.
- **Counting shared packages for every vendor on them.** It would double-count. Leaving them out undercounts instead, and the page names the packages that were left out.

## Consequences

- No verdict reads the scorecard, so it cannot make a package less safe. It needs no evaluation cases and no feature flag, unlike an expansion that influences a decision (EXPANSION, "How to take on an idea").
- A zero is "none on file", and the page says so. A vendor whose holds arrived by email, not on a PO revision, shows no hold until that email is projected.
- The counts are only as good as the readers. A PO status that the extractor could not ground is left off the graph, so it is not counted. A misclassified document is counted under the wrong type, but it is listed, so a person can see it.
- The snapshot must be regenerated (`just graph-export`) whenever the projection or `data/synthetic` changes. A test checks that every document the snapshot cites is in its project snapshot, with the same sha256 and the same printed text.

## Evaluation

- 11 scorecard tests on a hand-built graph and on Alpha and Beta. They cover:
  - reissues, with copies counted once;
  - an order whose first revision on file is not 0;
  - holds, cancellations and unsigned revisions, each citing its printed text;
  - shared packages and an unread supplier;
  - zero counts;
  - the refusal of a count that differs from its documents;
  - the absence of any score field;
  - Alpha's three SWGR-A reissues;
  - every citation traced back to its graph node.
- The Neo4j store gives the same scorecard as the in-memory function, checked against a live database.
- The API, the MCP tool and the snapshot each have tests. The page was checked in the browser at desktop and phone widths: sorting, selecting a vendor, `?vendor=`, and opening a cited document in the graph.
- On the six synthetic projects: 7 PO reissues across 4 vendors, 21 review comment documents and 60 submittal documents. No hold, cancellation or unsigned revision is printed on any synthetic PO that the graph reads.
