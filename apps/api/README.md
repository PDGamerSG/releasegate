# releasegate-api

FastAPI service exposing projects, documents, readiness, release windows, priority, verdicts and run metrics over REST. The OpenAPI document is generated from the code and committed as [`openapi.json`](openapi.json).

## Run it

```bash
docker compose -f deploy/docker-compose.yml up -d postgres   # database on localhost:55432
uv run python -m releasegate_core.db.migrate upgrade
uv run python -m releasegate_api            # add --reload while developing
```

The interactive documentation is served at `http://localhost:8000/docs`.

## Endpoints so far

| Route | Purpose |
|---|---|
| `GET /healthz` | Liveness. Answers while the process can serve requests; checks no dependency. |
| `GET /readyz` | Readiness. Runs `SELECT 1` on the database and writes a probe to the object store (or `HeadBucket` on S3), each bounded by `RG_READINESS_TIMEOUT_S`. Answers 503 with the failed checks when either fails. |
| `GET /docs`, `GET /openapi.json` | Interactive documentation and the OpenAPI document. |
| `POST /v1/ingest` | `ingest_documents` (tool 1, RG-043): a multipart upload of one package's files and its project's files (`files`, `project_id`, `package_id`, `as_of`, optional `package_type` and `synthetic_data`), at most 100 files, 20 MB each and 60 MB together. Returns the `releasegate/1.0` envelope and the cited `PackageRecords` snapshot. Nothing is stored and no model is called. 422 `package-type-unknown` when neither the tag nor the documents name the type; 413 `upload-too-large`. |
| `POST /v1/assess` | Multipart upload of the package's and project's files. Returns the grounded readiness verdict, the configuration comparison, release window and draft requests. Accepts optional `package_type`, `synthetic_data` and `owner_furnished`. |
| `GET /v1/samples`, `GET /v1/samples/{project}/{folder}/{file}` | The synthetic packages of Projects Alpha, Beta and Gamma for the sandbox (RG-207): each sample lists its package's files and its project's shared files with size and sha256, and the second route serves one of them. Only files named in a project's `manifest.json` are served, and only while their bytes match its sha256. The list states no expected decision. Reads `RG_CORPUS_DIR` (`data/synthetic`). |
| `POST /v1/readiness` | Caller-supplied `PackageRecords` snapshot. Returns a `needs_human` envelope directing the document controller to supply source files to `POST /v1/assess`. Returns 404 `policy-not-found` when the project has no policy file. |
| `GET /v1/graph/...` | The evidence graph in Neo4j (RG-118). 503 without Neo4j. |
| `POST /v1/translate`, `GET /v1/translate/languages` | Hand-off wording in ten Indian languages through Sarvam, each text beside its English with any lost number, date or tag named (RG-201). 503 without `RG_SARVAM_API_KEY`. |
| `POST /v1/revision-comparison` | Cited differences between two `resolve_controlling_records` envelopes for the same package (RG-204). Enable with `RG_REVISION_COMPARISON_ENABLED=true`. See [input and output examples](../../packages/actions/README.md#revision-comparison). |
| `POST /v1/executive-brief`, `POST /v1/executive-brief/text` | Weekly summary of supplied readiness and release-window runs (RG-205), as JSON or email-ready plain text. Enable with `RG_EXECUTIVE_BRIEF_ENABLED=true`. See [example input](../../packages/actions/README.md#executive-brief). |
| `POST /v1/release-evidence`, `POST /v1/release-evidence/print` | A supplied readiness verdict with its indexed evidence, as JSON or printable HTML (RG-206). Enable with `RG_RELEASE_EVIDENCE_ENABLED=true`. See [example input](../../packages/actions/README.md#release-evidence-packet). |
| `POST /v1/lead-time` | Lead-time ranges from past quotes (RG-208). Takes up to 200 `PackageRecords` snapshots of any projects, `as_of`, and optionally `package_type` and `target`. Returns a `LeadTimeResult`: one range per equipment type and basis whose points are values cited quotes print, `needs_human` with a hand-off under five quotes, the skipped quotes with reasons, and the target package's own quote compared with the others. A target that is not among the records is a `lead-time-input` problem. See [ADR 0015](../../docs/decisions/0015-lead-time-ranges.md). |

More `/v1` routes join as their backlog items land (RG-062 documents, RG-064 decisions, RG-067 run metrics).

## Conventions

- **Request ids.** Every response carries `X-Request-ID`. A caller may send its own; it is kept when it is at most 128 characters of `A-Z a-z 0-9 . _ : -`, and replaced by a new `req_` id otherwise, so a header cannot inject text into logs.
- **Errors.** Every error is an RFC 9457 problem document (`application/problem+json`) with `type`, `title`, `status`, `detail`, `instance` and `request_id`, plus `errors` for invalid input. An unexpected failure answers 500 with a generic detail. The application logs the request ID, route template and exception class. Routes raise `ProblemError(status, slug, detail)` for a specific problem type.
- **Settings.** Environment variables with the `RG_` prefix (see [`.env.example`](../../.env.example)): `RG_API_HOST`, `RG_API_PORT`, `RG_CORS_ORIGINS` (comma-separated), `RG_LOG_LEVEL`, `RG_POLICIES_DIR` (`policies`), `RG_CORPUS_DIR` (`data/synthetic`), `RG_READINESS_TIMEOUT_S`, `RG_SARVAM_API_KEY`, `RG_SARVAM_MODEL` (`mayura:v1`), `RG_SARVAM_BASE_URL` and `RG_SARVAM_TIMEOUT_S`, plus the Neo4j settings and the database and storage settings shared with the worker and MCP server.

## OpenAPI document

```bash
uv run python -m releasegate_api.openapi           # regenerate apps/api/openapi.json
uv run python -m releasegate_api.openapi --check   # fail if it is stale
```

A test fails when the committed document differs from the app, so a route cannot change without its document.
