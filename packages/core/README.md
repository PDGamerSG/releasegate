# releasegate-core

Shared domain library for ReleaseGate. It holds the identifiers and enums, the `releasegate/1.0` envelope and evidence models, unit and electrical-notation parsing, the release-critical attribute catalogs, the project policy schema, the database models and content-addressed storage.

Every other package depends on this one. Nothing here calls a language model.

## The `releasegate/1.0` envelope

Every specialist returns an `Envelope` (`releasegate_core.envelope`). Its JSON Schemas are committed under [`schemas/releasegate-1.0/`](schemas/releasegate-1.0/). Regenerate them with `just schemas` after changing a public model; a test fails while they are stale.

Validation enforces the rules that can be checked from the envelope alone:

| Rule | Why |
|---|---|
| A `pass` or `fail` finding must cite evidence | Every decisive reason is cited (AGENTS.md principle 3) |
| Document evidence needs `doc_id`, a sha256 and a location (page, row or locator) | A citation must be checkable |
| Assumption and policy evidence must name their source | Policy defaults are never mistaken for document facts |
| `blocked` and `needs_human` must carry a hand-off | Hand-offs are precise (principle 5) |
| A readiness verdict of `ready` or `ready_partial` needs R1 to R10 all passing | A false `ready` is the worst error (principle 2) |
| `as_of` must be timezone-aware, and `run_id` a `run_` ULID | Replayable, ordered runs |
