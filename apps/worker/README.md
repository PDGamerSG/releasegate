# releasegate-worker

Runs the engine outside the request path.

## Batch engine run (today)

`python -m releasegate_worker run <project folder>` runs the whole engine over every package folder of one project, the way a user's uploads would be read: ingestion (classification, extraction, the grounding guard, OCR for pages with no text layer), `check_release_readiness` with rules R1 to R10, `match_configuration`, `compute_release_window` with the readiness verdict, and then `rank_release_priority` across the project. It prints one JSON document with every `releasegate/1.0` envelope and how each file was read.

```bash
uv run python -m releasegate_worker run data/synthetic/ALPHA --as-of 2026-12-07
uv run python -m releasegate_worker run data/synthetic/ALPHA --as-of 2026-12-07 --package SWGR-A
```

`--as-of` takes a date (noon UTC that day) or a date and time with its offset. The policy comes from `policies/<project>.yaml` (`--policies-dir` to change). A line per package goes to standard error with its decision and time.

## Web snapshot

`python -m releasegate_worker web-export` runs the same batch and writes what the web app shows: each package's readiness, configuration and window envelopes, the priority rows, and an index of every cited document, with a render of each cited PDF page for the evidence viewer. `just engine-export` runs it for Project Alpha; `just web-snapshots` also rebuilds the drafts, the calendar, the brief and the evidence packets.

Neither command reads `data/answer_keys`, `data/labels` or `eval`, and neither sends anything anywhere.

## Queue workers (planned)

Background job workers on a Redis queue will run document parsing, OCR and model extraction for uploads, with idempotency keys and retries (RG-063).
