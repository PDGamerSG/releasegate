# Working in this repository

These instructions are for anyone writing code here, whether a person or a coding agent such as Claude Code, Codex or Cursor. Read them before your first change. They take precedence over general habits.

## 1. Orientation

- **Documents to read, in order:**
  1. [`docs/SPEC.md`](docs/SPEC.md): what to build.
  2. [`docs/BUILD_GUIDE.md`](docs/BUILD_GUIDE.md): how to build it, covering the pull request loop, commit rules, the quality bar and the no-attribution rule.
  3. [`docs/BACKLOG.md`](docs/BACKLOG.md): every feature as a numbered pull request, in order.
  4. [`docs/PROGRESS.md`](docs/PROGRESS.md): where the last session stopped. Read it at the start of every session.
  5. [`docs/EXPANSION.md`](docs/EXPANSION.md): how to grow the product once the core is built.
- **[`docs/SPEC.md`](docs/SPEC.md) is the source of truth.** Read it in full before writing code. If your change conflicts with the spec, either follow the spec or update the spec in the same change and say why in the commit message. Never let them drift apart silently.
- **The deadline is fixed.** Round 1 closes on **8 December 2026 at 11:59 PM** (extended from 6 December; the Devpost update gives no time zone). Plan to submit by 20:00 IST. Work follows the day plan in [SPEC §20](docs/SPEC.md#20-build-plan). Finish the current day's items before starting later ones.
- **Do not start a later item while an earlier item is broken.** If time runs short, cut features in the order given in SPEC §20. Never cut these:
  - the rules engine
  - citations
  - the evaluation run
  - the MCP server
  - one-command setup
  - the cloud URL
- **Scoring.** Judges score Accuracy at 40% and test with their own documents. A narrow feature that is correct beats a broad feature that is sometimes wrong.

## 2. Product principles (never break these)

1. **The model reads, the code decides.** LLMs classify, extract and explain. Rules, comparisons, unit conversions, date arithmetic and ranking are deterministic Python with tests. Never ask a model whether a package is ready.
2. **A false `ready` is the worst possible error.** When evidence is missing, ambiguous or unreadable, the answer is `needs_human`, never `ready`. No code path may default to `ready`.
3. **Cite everything.** Every finding carries evidence: `doc_id`, `sha256`, `page`, `bbox` or `row`, and a verbatim `quote`. Policy defaults are labeled as `assumption` with their policy source.
4. **Grounding guard.** An extracted value is kept only if it appears in the source text layer or OCR span. Otherwise it is dropped, and the affected rule becomes `unresolved`.
5. **Hand off precisely.** Every `needs_human` and every `blocked` result names the role that must act, the reason, and the exact evidence needed.
6. **Confidence comes from evidence.** Compute it from grounding, extraction agreement, rule determinism and completeness, as described in SPEC §6. Never use a model's opinion of itself.
7. **Never fabricate.** No invented vendors, model numbers, people or sources. Everything synthetic is labeled synthetic.
8. **The envelope is a contract.** Every tool returns `releasegate/1.0` (SPEC §8). Changing its shape needs a new schema version, updated JSON Schemas, and updated tests.

## 3. Data and evaluation rules

- **Use only public or synthetic data.** No real client documents, no real personal data and no confidential information. Synthetic records set `synthetic_data: true`, and the UI shows a "Synthetic" label.
- **No built-in answers.** Never hard-code outputs for known cases. Never let code under `packages/` or `apps/` read `data/answer_keys/` or `eval/`.
- **Keep the answer keys independent.** Answer keys are written by someone who did not write the rules engine, before the run, and then frozen. Do not edit a frozen key to make a test pass. If a key is wrong, record the correction and the reason in `eval/CHANGELOG.md`.
- **The held-out split is sealed.** Do not tune prompts, rules or thresholds on held-out cases. Use the dev and calibration splits for that. Publish the first held-out run as it is, misses included.
- **Run the evaluation before merging** any change to `packages/docai`, `packages/rules` or `packages/schedule`, or to prompts. CI blocks a merge if the false-ready count rises or decision accuracy falls.

## 4. Engineering conventions

| Area | Convention |
|---|---|
| Python | 3.12. Managed with `uv` workspaces. Format and lint with `ruff`. Type-check with `pyright` in strict mode for `packages/`. Use Pydantic v2 models at every boundary. |
| TypeScript | `pnpm`. Next.js with strict TypeScript, ESLint, Tailwind and shadcn/ui. |
| Tests | `pytest`. **Write tests first** for every rule (R1–R10), date calculations, unit normalization and priority ordering. Use `hypothesis` for property tests on date maths. Playwright covers the main web flows. |
| Database | Postgres 16 with SQLAlchemy 2 and Alembic migrations. Facts and events are append-only. Verdicts are versioned and store the hash of their input snapshot. |
| Config | Environment variables only. Keep `.env.example` current. **Never commit secrets** or `.env` files. |
| Logging | Structured JSON logs and OpenTelemetry spans. Never log document contents or API keys. |
| Models | `claude-haiku-5-5` for classification, `claude-sonnet-5-5` for extraction, and `claude-opus-5-5` only to settle conflicts. Record model, tokens, cost and latency for every call in the envelope's `model_usage`. |
| Dependencies | Prefer well-known, maintained libraries. Credit third-party code and models in the README. |

**Planned commands.** Keep them working once they exist:

```bash
uv sync                                        # install Python workspace
uv run pytest                                  # unit and property tests
uv run python -m eval.run --split dev          # evaluation on the dev split
docker compose -f deploy/docker-compose.yml up # whole stack locally
pnpm --dir apps/web dev                        # web app only
```

## 5. Definition of done for a specialist

A specialist (MCP tool) is done when **all** of the following are true:

1. Its input and output are Pydantic models, with generated JSON Schemas committed under `packages/core/schemas/`.
2. It returns the `releasegate/1.0` envelope, with findings, evidence, confidence, confidence basis, a hand-off when needed, and model usage.
3. It is registered on the MCP server with a description clear enough for Amber to choose it, and it is exposed over REST.
4. Unit tests cover success, failure and abstention paths, including at least two of the adversarial cases in SPEC §18 that apply to it.
5. It runs on synthetic project Alpha with no hand edits, and the evaluation harness scores it.
6. Its cost and latency appear in the run metrics.

## 6. Git workflow

The full rules are in [BUILD_GUIDE §5–§7](docs/BUILD_GUIDE.md#5-the-work-loop-one-backlog-item--one-pull-request). In short:

- **One backlog item makes one pull request.** Use the branch name given in [`docs/BACKLOG.md`](docs/BACKLOG.md). `main` must always build and pass its tests.
- **Small, real commits.** Each commit does one logical thing and passes the tests on its own. The owner wants more than 150 commits on `main`, and the backlog plans about 250 for Round 1. Never pad the count with empty, whitespace-only or churn commits.
- **Conventional Commits with a scope,** for example `feat(rules): add R5 configuration match rule`.
- **Merge with a merge commit** (`gh pr merge --merge --delete-branch`). Never squash, because squashing collapses the commit history.
- **No AI attribution anywhere.** That means no `Co-Authored-By` trailers for AI tools, no "Generated with" lines in pull requests, and no AI credits in code comments. [`.claude/settings.json`](.claude/settings.json), the commit hook in `.githooks/` and the `attribution` CI workflow enforce this. Run `git config core.hooksPath .githooks` once per clone.
- Never force-push to `main`. Never commit generated data larger than 10 MB. Put large artifacts in object storage or a release asset.

## 7. Things to never do

- Default any decision to `ready`, or treat a missing value as a pass.
- Let a model make the final release decision or perform date arithmetic.
- Show a citation that does not contain the quoted value.
- Send email, post messages, or contact anyone from the product. `draft_actions` writes drafts only.
- Commit API keys, `.env` files, real client documents, or personal data.
- Edit frozen answer keys or tune on the held-out split.
- Change the `releasegate/1.0` envelope without a schema version bump.
- Credit an AI tool in a commit, pull request, comment or file.
- Squash-merge a pull request, or batch several backlog items into one pull request.
- Tick a backlog item that is only partly done.

## 8. Where things live

| Path | Contents |
|---|---|
| `docs/SPEC.md` | Product and build specification |
| `docs/BUILD_GUIDE.md`, `docs/BACKLOG.md`, `docs/PROGRESS.md`, `docs/EXPANSION.md` | How to build, what to build next, where work stopped, and how to grow |
| `docs/decisions/` | Architecture decision records |
| `research/` | Official brief and the research behind the idea. Read only; do not edit except to add new research. |
| `apps/api`, `apps/mcp`, `apps/worker`, `apps/web` | Services (planned) |
| `packages/core`, `docai`, `rules`, `schedule`, `connectors` | Domain libraries (planned) |
| `policies/` | Per-project release policies in YAML (planned) |
| `data/synthetic`, `data/answer_keys` | Generated projects and frozen keys (planned) |
| `eval/` | Evaluation harness, cases and reports (planned) |
| `deploy/` | Docker Compose, cloud configs, Helm chart (planned) |
