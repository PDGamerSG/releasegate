# 0004 · Evidence graph in Neo4j, with a snapshot fallback

- **Status** Accepted
- **Date** 2026-12-05
- **Backlog item** RG-118

## Context

A release decision rests on links between records: which document is a revision of which purchase order, which revision supersedes which, which vendor an order goes to, and which emails carry which attachments. The views so far show one package at a time, so a buyer cannot see that one vendor supplies packages on four projects, or what else a superseded revision touches. SPEC §10 planned an evidence graph view in Postgres, with Neo4j optional in Round 2.

The decision endpoints (RG-064) do not exist yet, so verdicts cannot be stored in any graph today. Documents, PO revisions, vendors and email threads can: the docai classifier, PO extractor and email parser already produce them with no model call.

## Decision

Project every synthetic project folder into a property graph with deterministic code (`packages/graph`), store it in Neo4j 2025 Community, and serve it read-only under `/v1/graph`. The web app reads the API when it answers and otherwise reads a JSON snapshot exported by the same projection, and it says which source it shows. On Render, Neo4j runs as a private service with a disk, and every API deploy syncs the synthetic projects into it before going live. (Amended on 5 December 2026: the cloud graph moved to Neo4j AuraDB; see the amendment below.)

## Options considered

- **Recursive queries in Postgres.** No new service, but two-link reach, shared vendors and thread walks become recursive CTEs over an edge table, and there is no graph to browse while the document API is unbuilt.
- **A graph built only in the browser.** No service at all, but no shared store for the API, MCP tools or later verdicts, and nothing for the stated Neo4j goal.
- **Neo4j Aura.** Managed, but a second vendor account and network path. A private Render service stays on the same private network as the API, under the same paid plan rules.

## Consequences

- The graph holds only what code read and grounded: document types, PO numbers, revisions, status and execution, vendors and email headers. Values that fail grounding are dropped by the extractors and never reach the graph.
- Labels and relationship types are closed enums; every value is a query parameter.
- Each sync tags what it wrote and removes what the previous sync left, so re-running it is safe and the graph never keeps stale documents.
- A false `ready` cannot come from the graph: it stores no decisions. The Alpha decisions on the page are the labelled preview envelopes, matched to documents by sha256.
- One more service to run. If it is down the API answers `503 graph-unavailable`, the readiness check is unaffected, and the web app falls back to the snapshot.

## Evaluation

- The store tests check that Neo4j answers (stats, vendor exposure, people, subgraphs) equal the in-memory functions on the same graph.
- The live API and the committed snapshot were compared field by field for all six projects and matched exactly (608 nodes, 818 edges).
- When verdicts join the graph (RG-064), a verdict's cited documents must all be reachable from its package node.

## Amendment, 5 December 2026: the cloud graph moves to Neo4j AuraDB

**What happened.** The Render private service never started. Render generates base64 secrets, so `NEO4J_PASSWORD` can contain `/`. The Neo4j image reads `NEO4J_AUTH` as `user/password`, rejects any value with a second `/`, and exits. Every API deploy since #61 then waited five minutes in its pre-deploy graph sync, failed, and left the API on the deploy before #61.

**Decision.** On the owner's instruction, the cloud graph now lives in a Neo4j AuraDB Free instance (`c83b5229`, Neo4j 5.27). The API and the MCP server reach it over TLS (`neo4j+s://`), with the instance's own user and database. The password is set in the Render dashboard on both services and is never committed. The Render private service and its disk are removed from the Blueprint. Docker Compose and CI still run Neo4j Community from `deploy/neo4j`, where the password is fixed and has no `/`.

**The pre-deploy sync no longer blocks a deploy.** A failed migration still stops the deploy. A failed graph sync only prints a warning, and `/v1/graph` answers `503 graph-unavailable` until a later sync reaches the graph. This keeps the original consequence: the graph is optional, and its outage never holds back the rest of the API.

**What changes.**
- **No private network.** The graph is now reached over the public internet with TLS and a password.
- **Free-tier limits.** Aura Free allows 200,000 nodes and 400,000 relationships, and the six synthetic projects use 608 and 818. An instance pauses after a period without activity. Each API deploy writes to the graph, and a paused instance gives the same 503 as an outage.
- **Same results.** The same projection was synced into the instance from a developer machine, and it gave the same 608 nodes and 818 edges.
