# releasegate-rules

The decision engine. It resolves controlling records, matches configuration, checks approver authority, tracks review notes, and evaluates rules R1 to R10 against a project policy to produce a `ready`, `ready_partial`, `blocked` or `needs_human` verdict with a proof trace.

All logic here is deterministic and tested. No language model is called.

## Rule framework

| Module | Contents |
|---|---|
| `result.py` | `RuleResult`, built only through `passed`, `failed` or `unresolved`. Pass and fail take `NonEmptyEvidence` (a tuple with at least one citation), so pyright rejects an uncited decision, and a validator rejects it at runtime too. Each result has a stable code such as `R5.attribute_mismatch`, an optional subject, the inputs examined, and a `HandoffHint` for the hand-off builder. `to_finding()` gives the envelope `Finding`. |
| `context.py` | `RuleContext`: the `PackageRecords`, the project `Policy`, and typed slots for the outputs of tools 2 to 5. `ctx.setting("commercial.require_deposit")` returns a policy value and the policy citation (file and line), so every configured decision cites the policy that made it. |
| `rule.py` | `Rule`, the base class: an `id`, a `title` and `evaluate(ctx) -> list[RuleResult]`. A rule may return several results, one per attribute or note. |
| `registry.py` | `RuleRegistry.evaluate(ctx)` runs R1 to R10 in order. A rule that is not registered, raises, returns nothing or returns another rule's results becomes `unresolved`. Exceptions are logged by type only, never with document text. |
| `trace.py` | `ProofTrace`, one `TraceEntry` per rule in order, with helpers for the status of each rule and the envelope findings. |

Rules never load a policy themselves; it is injected through the context, so one run decides under one policy. There is no switch that turns a rule off: a policy-optional check such as R8 passes only with a citation of the policy setting that makes it optional.
