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

## Controlling records (tool 2, `resolve_controlling_records`)

`resolve_controlling_records(records, policy)` says which purchase order and submittal revisions control a package as of `records.as_of`. `controlling_envelope(...)` wraps the answer in the `releasegate/1.0` envelope: `ok` when both chains resolve, otherwise `needs_human` with one hand-off per ambiguity or missing record.

**Order of a revision chain** (`revisions.py`), strongest signal first:
1. explicit supersession ("supersedes Rev 2"), when the links form a single line;
2. revision labels (`Rev 03` = `3`; `A < B < … < Z < AA`), only when every label has the same kind;
3. revision dates, when the labels cannot be compared and every date is distinct.

Dates always check the order. When a later revision is dated before an earlier one, the chain is ambiguous. So are two documents claiming the same revision, and mixed labels without dates.

**Purchase order.**
- The *latest* revision is the last in order.
- The *controlling* revision is the latest *executed* one (SPEC §4.2). When the latest revision is unsigned, an earlier revision controls and R1 fails. When the latest revision's signature could not be read, the chain is ambiguous.
- Revisions dated after `as_of` are not known yet.
- Two live PO numbers for one package are ambiguous. A fully cancelled PO does not compete.
- `stopped` reports `on_hold` or `cancelled`.

**Submittal.**
- The *reviewed* revision is the latest one that a stamp names. A stamp counts only for its own revision and submittal number.
- `superseded_without_review` is set when a newer revision has no review. This is the "stamp on Rev B while Rev C controls" case, and it makes R2 fail.
- A stamp that names no revision on file is ambiguous and goes to the engineer of record.

**Precedence.** The policy's contract order of precedence is returned with its policy citation, for the tools that settle conflicts between documents.
