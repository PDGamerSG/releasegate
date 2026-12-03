# 0001 · Core architecture: models read, code decides

- Status: Accepted
- Date: 2026-12-02
- Backlog items: RG-044 to RG-055, RG-034

## Context

Judges test the agent with their own realistic documents, and accuracy is worth 40% of the score. The costliest mistake is telling a buyer a package is ready when it is not: the factory builds the wrong configuration. Language models extract well from varied documents, but they cannot be trusted to apply release rules or do date arithmetic consistently.

## Decision

Language models only classify documents, extract fields and write explanations. Every release decision, comparison, unit conversion, date calculation and ranking is deterministic, tested code driven by a per-project policy. Every extracted value must be found in the source before the rules may use it.

## Options considered

- **End-to-end model decision** (the model reads everything and decides). Rejected. It cannot be replayed, it is hard to test, and it can fabricate a reason.
- **Model decision with rule checks afterwards.** Rejected. It is still model-first, and the rules would only catch some errors.
- **Rules only, with hand-written parsers and no models.** Rejected. It is too brittle for documents the judges bring.

## Consequences

- Decisions are replayable from stored inputs, and every reason has a citation.
- Missing or unreadable evidence becomes `needs_human`, so decisive coverage is lower than a model-first design would report. Correctness is higher.
- Rules need explicit, versioned policies, which adds policy-authoring work for each project.

## Evaluation

- False-ready count on the held-out split must be 0.
- Replaying every verdict must reproduce it exactly (RG-055).
- The invariant test in RG-052 must hold for at least 10,000 generated inputs.
