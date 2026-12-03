## Backlog item

RG-___ · <title from docs/BACKLOG.md>

## What this changes

<!-- The behavior added or changed, in a few sentences. -->

## Why

<!-- The problem this solves, with a link to the SPEC section or ADR. -->

## How it was tested

- [ ] `just lint`, `just typecheck` and `just test` pass locally
- [ ] Dev-split evaluation run (required if `docai`, `rules`, `schedule` or prompts changed)
  - False-ready count: before → after
  - Decision accuracy: before → after

## Evidence

<!-- Screenshots for UI changes, sample envelopes for tool changes, evaluation report links. -->

## Checklist (docs/BUILD_GUIDE.md section 8)

- [ ] Every "Done when" line of the backlog item is met and covered by a test
- [ ] No hard-coded outputs for known cases, and synthetic data stays labeled
- [ ] `docs/BACKLOG.md` ticked, a line added to `docs/PROGRESS.md`, and docs or ADRs updated
- [ ] Commits are small, real steps that each pass the tests
- [ ] No AI attribution in the commits, this description or the code
- [ ] Will merge with a merge commit, not squash
