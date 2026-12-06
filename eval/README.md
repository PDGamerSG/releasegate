# Evaluation lab

Answer keys, splits and, in later milestones, the runner, metrics and reports. Product code under `packages/` and `apps/` never imports this folder or reads the keys ([AGENTS.md §3](../AGENTS.md#3-data-and-evaluation-rules)).

## Answer keys

A key states what a person who read a case's documents expects: the release status, the rules that fail or stay unresolved, the role that must act, and the range of acceptable latest release dates. The schema is `AnswerKey` in [`keys.py`](keys.py). Keys live in `data/answer_keys/<PROJECT>/<TAG>.json`.

Write a key with the authoring command. It shows only the files the documents manifest lists for the package and the project, never the generator's scenario or label files:

```bash
uv run python -m eval.author --documents data/synthetic --project ALPHA --tag SWGR-A \
  --author author-b --print-emails
```

### Keys on file

| Split | Keys | Author | Source of each expected outcome |
|---|---|---|---|
| dev | 25 (Alpha, Beta, Delta) | ReleaseGate team (`author-b`) | The case's documents, and the outcome SPEC §18 and `data/README.md` state for its story |
| calibration | 18 (Gamma, Epsilon) | ReleaseGate team (`author-b`) | Same |
| held_out | 0 (Zeta) | — | Not written yet |

The dev and calibration keys were written by the ReleaseGate team, under the shared author id `author-b`, on 6 December 2026. Each expected outcome comes from what the case's documents show and the outcome its story states, never from an engine run, and every key was frozen before the first scored run. The same team also writes the rules code, so these keys are not independent in the sense of SPEC §18. The held-out Zeta keys must come from a person who has not written rules code (keys from any id in `rules_authors` are refused), and only then is the held-out split run and published.

## Splits

[`splits.yaml`](splits.yaml) assigns each project to one split:

| Split | Projects | Use |
|---|---|---|
| dev | Alpha, Beta, Delta | Build and debug; regression cases for fixes |
| calibration | Gamma, Epsilon | Fit confidence bins and thresholds |
| held_out | Zeta | Sealed until the published run, misses included |

Held-out keys must be written by someone who does not write rules code; the check rejects a held-out key whose author is listed in `rules_authors`. Never tune prompts, rules or thresholds on held-out cases.

## Running an evaluation

```bash
uv run python -m eval.run --split dev                          # every dev case
uv run python -m eval.run --split dev --project ALPHA --package GEN-1
uv run python -m eval.run --split held_out --publish           # sealed: published as it is
```

The runner runs the whole engine on every package of the split's projects, exactly as an upload is run (`releasegate_worker.batch`), as of the key's date or the project manifest's `as_of`. It then scores what the engine returned:

- against the frozen key of each case that has one: decision accuracy, false readies, hand-off role, release-date error and calibration;
- on every case: whether each cited quote is printed where the citation points, the decisions returned, the share decided without a person, and cost and latency.

A case with no key is never counted right or wrong, and the report says how many cases had a key. Reports go to `eval/reports/<split>.json`, `.md` and `.html`; each case's full envelopes go to `eval/reports/<split>/<project>/<package>.json`, and every case and miss in the reports links to that file. The command exits 1 when any keyed case is a false `ready`.

## Freezing

```bash
uv run python -m eval.freeze verify --all-frozen   # fails on any problem
uv run python -m eval.freeze freeze                # freeze keys that are not frozen yet
uv run python -m eval.freeze correct ALPHA/SWGR-A --reason "..."
```

`verify` fails when a frozen key changed or disappeared, a key sits outside every split, a held-out key comes from a rules author, a key is misplaced, or a document a key cites has changed since the key was written. A wrong frozen key is fixed only with `correct`, which re-freezes it and records the old hash, the new hash and the reason in `eval/CHANGELOG.md`. A test runs `verify --all-frozen` on the committed keys, so CI fails on any change to a frozen key.
