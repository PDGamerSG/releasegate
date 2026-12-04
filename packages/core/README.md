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

## Units and electrical notation

`releasegate_core.units` parses quantities into exact `Decimal` values in base units (A, V, VA, W, %, Hz, weeks, days), so "65 kA" equals "65000 A". Unknown or missing units raise `UnitError`. Weeks and days are not converted here, because a week is five working days or seven calendar days depending on the quote; the schedule engine decides.

`releasegate_core.notation` finds equipment notation in free text: breaker frame and trip (`4000AF/3200AT`), interrupting rating (kAIC), SCCR and bus withstand as **separate** fields, voltage systems (`480Y/277V`), phases and wires (`3PH 4W`), NEMA enclosure types, UL standards, conductor material, impedance and winding configuration. A bare "65 kA" is not read as any rating, and two different values for the same thing raise `AmbiguousNotationError`.

## Domain records

`releasegate_core.records` holds the typed records that extraction produces and the decision engine reads: PO revisions and lines, submittal revisions, transmittals, stamps, review notes and closures, authority entries, delegations, contract clauses, addenda, release authorizations, commercial status, quotes and schedule activities, gathered per package in `PackageRecords`.

Every decidable value is a `Grounded[T]`: the value, an optional unit, a reading confidence and the `Evidence` that prints it. A value that could not be read or grounded is `None`, which the rules treat as missing evidence (`unresolved`), never as a pass. Dropped values are kept as `ExtractionIssue` entries for evidence completeness (R10) and confidence. Attribute maps are keyed by catalog attribute key and hold the text as printed; normalization and comparison happen in the decision engine.

## Attribute catalogs

`releasegate_core.catalog` loads one YAML catalog per equipment type from [`src/releasegate_core/catalogs/`](src/releasegate_core/catalogs/): switchgear, switchboard, transformer, generator, UPS, PDU and ATS. Each attribute declares:

| Field | Meaning |
|---|---|
| `kind` | How the raw text is read: `current`, `voltage_system`, `breaker_frame`, `interrupting`, `sccr`, `standards`, `enum`, `text` and others |
| `mode` | `exact`, `at_least` (ratings), `at_most`, `set_equal` (listings) or `tolerance` (impedance) |
| `release_critical` | Whether a difference between the PO and the approved submittal blocks release (R5) |
| `synonyms` | Labels the attribute appears under in documents. A label may be shared only by attributes of different kinds, such as "main breaker" for frame and trip. |

The loader rejects unknown modes and kinds, modes that cannot apply to a kind (for example `at_least` on text), and ambiguous labels. Projects can change which attributes are release-critical in their policy file.

## Database

SQLAlchemy 2 models live in `releasegate_core.db`, with Alembic migrations inside the package (`releasegate_core.db:migrations`).

```bash
just migrate                 # upgrade to head, using RG_DATABASE_URL
just migrate downgrade base  # remove every table
```

Database tests run when `RG_TEST_DATABASE_URL` points at a Postgres 16 database (CI provides one as a service container). They check that every migration upgrades and downgrades cleanly, and that the migrations match the models exactly.

| Table | Purpose |
|---|---|
| `organizations`, `users`, `memberships` | Tenancy and access roles |
| `projects`, `packages` | Projects (with time zone and policy source) and their equipment packages |
| `documents` | One row per distinct file, keyed by its content id (`doc_` + sha256 prefix) |
| `project_documents` | Which project a document was uploaded to, under which file name |
| `document_pages` | Page sizes, text layer and OCR flags |
| `purchase_orders`, `po_revisions`, `po_lines` | PO revisions with execution status and configuration attributes |
| `submittals`, `submittal_revisions`, `transmittals`, `stamps` | Submittal revisions and the review stamps that apply to them |
| `review_notes`, `note_closures` | Approved-as-noted notes, their blocking status and closure evidence |
| `authority_entries`, `delegations`, `contract_clauses`, `addenda` | Who may approve what, and the contract terms that apply |
| `release_authorizations`, `commercial_status`, `quotes` | Early-release scope, commercial prerequisites and lead-time quotes |
| `calendars`, `schedule_activities` | Working calendars, ROS dates and float |
| `extractions` | Every value read from a document, with its location, quote and method |

Fact tables are append-only: a correction is a new row. Each fact names its source document and stores its evidence as JSONB. Unknown values (an unsigned-or-not PO revision, an unreadable disposition) are stored as `NULL`, never as a default.

## Events, verdicts and replay

- `events` is append-only. A database trigger rejects `UPDATE`, `DELETE` and `TRUNCATE`, so history cannot be rewritten.
- `runs` records each specialist call with its tokens, cost, latency and model usage.
- `verdicts` are versioned per package and tool. Each stores its canonical input snapshot (`releasegate_core.snapshot`), the snapshot's sha256, the full envelope, the version it supersedes and the cause of the new version.
- `releasegate_core.replay.replay` re-runs a decision on the stored snapshot and reports any difference, ignoring only the run id, timing and model usage. `verdict_store.replay_verdict` does the same for a stored verdict id.

## Object storage

`releasegate_core.storage` stores files by the sha256 of their bytes. `put()` returns the content id (`doc_` + digest prefix) and whether the object was new, so the same document uploaded under another name is stored once (SPEC §18 case 12). Reads verify the digest.

| Backend | Setting | Notes |
|---|---|---|
| Local directory | `RG_STORAGE_BACKEND=local`, `RG_STORAGE_DIR` | Atomic writes under `ab/cd/<sha256>` |
| S3-compatible (MinIO, S3, R2) | `RG_STORAGE_BACKEND=s3`, `RG_S3_*` | Path-style addressing, SHA-256 checksums on upload |

S3 tests run against MinIO when `RG_TEST_S3_ENDPOINT` is set.
