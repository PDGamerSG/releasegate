# releasegate-rules

The decision engine. It resolves controlling records, matches configuration, checks approver authority, tracks review notes, and evaluates rules R1 to R10 against a project policy to produce a `ready`, `ready_partial`, `blocked` or `needs_human` verdict with a proof trace.

All checks in this package run deterministically.

## Rule framework

| Module | Contents |
|---|---|
| `result.py` | `RuleResult`, built only through `passed`, `failed` or `unresolved`. Pass and fail take `NonEmptyEvidence` (a tuple with at least one citation), so pyright rejects an uncited decision, and a validator rejects it at runtime too. Each result has a stable code such as `R5.attribute_mismatch`, an optional subject, the inputs examined, and a `HandoffHint` for the hand-off builder. `to_finding()` gives the envelope `Finding`. |
| `context.py` | `RuleContext`: the `PackageRecords`, the project `Policy`, and typed slots for the outputs of tools 2 to 5. `ctx.setting("commercial.require_deposit")` returns a policy value and the policy citation (file and line), so every configured decision cites the policy that made it. |
| `rule.py` | `Rule`, the base class: an `id`, a `title` and `evaluate(ctx) -> list[RuleResult]`. A rule may return several results, one per attribute or note. |
| `registry.py` | `RuleRegistry.evaluate(ctx)` runs R1 to R10 in order. A rule that is not registered, raises, returns nothing or returns another rule's results becomes `unresolved`. Exceptions are logged by type only, never with document text. |
| `trace.py` | `ProofTrace`, one `TraceEntry` per rule in order, with helpers for the status of each rule and the envelope findings. |

Rules never load a policy themselves; it is injected through the context, so one run decides under one policy. There is no switch that turns a rule off: a policy-optional check such as R8 passes only with a citation of the policy setting that makes it optional.

## Purchase order and submittal checks (R1 to R3)

| Rule | What it checks |
|---|---|
| R1 | The latest PO revision has an explicit execution status or cited signatures from both the buyer and supplier. An explicitly unsigned, held or cancelled revision blocks release. |
| R2 | The review names the latest submittal revision. A confirmed review of an older revision blocks release after supersession. Ambiguous revision evidence needs clarification. |
| R3 | The stamp's disposition permits fabrication. Unreadable stamps require a clearer copy. A transmittal dated on or before the decision can surface a discrepancy. |

Register `ControllingPoExecuted`, `ControllingSubmittalIdentified` and `DispositionPermitsFabrication` from `releasegate_rules.checks` to include the checks in a `ProofTrace`. The checks use the controlling-record result supplied in `RuleContext`, or resolve the same package records directly when that result is absent.

## Notes, configuration and authority checks (R4 to R6)

Each rule reads one specialist's output from `RuleContext` when the orchestrator supplies it, and otherwise computes the same output from the records and the policy (`checks/inputs.py`). An output for another project, package or `as_of` raises `StaleOutputError`, and one of the wrong type raises `TypeError`. The registry records either as `Rn.rule_error`, `unresolved`.

| Rule | Class | Reads | Results |
|---|---|---|---|
| R4 | `ReviewNotesClosed` | tool 5, `track_review_notes` | One per note on the reviewed revision. |
| R5 | `ConfigurationMatches` | tool 3, `match_configuration` | One per release-critical attribute stated on either side, and one per PO change after approval. |
| R6 | `ApproverAuthorized` | tool 4, `check_authority` | One per approval of the reviewed revision, and one per role the policy requires. |

A value read below `confidence.min_ocr_confidence` never decides a pass or a fail: the result is unresolved with a `low_confidence` code, and asks the document controller for a clear copy.

**R4 codes.**

| Status | Codes |
|---|---|
| `fail` | `R4.note_open`: a release-blocking note has no valid closure, or the latest reply keeps it open. |
| `unresolved` | `R4.no_review`, `R4.notes_missing` (Approved as Noted, but no notes on file), `R4.note_unplaced`, `R4.closure_ambiguous`, `R4.closer_authority_unknown`, `R4.note_low_confidence`, `R4.closure_low_confidence` |
| `pass` | `R4.note_closed`, `R4.note_not_blocking` (cites the policy line), `R4.no_notes` (cites the stamp) |

**R5 codes.**

| Status | Codes |
|---|---|
| `fail` | `R5.attribute_mismatch`; `R5.changed_after_approval`, a release-critical PO change after the approval date that the approved submittal does not show. The change is cited on both PO revisions, the submittal and the stamp date, and replaces the plain mismatch for that attribute. |
| `unresolved` | `R5.no_executed_po`, `R5.no_approved_submittal`, `R5.attribute_missing`, `R5.attribute_unreadable`, `R5.attribute_review`, `R5.low_confidence`, `R5.not_compared` |
| `pass` | `R5.attribute_match` (both sides cited), `R5.change_covered`, `R5.change_not_critical` |

**R6 codes.**

| Status | Codes |
|---|---|
| `fail` | `R6.signer_not_authorized` (for example, a delegation that ended the day before); `R6.role_missing` (cites the policy line) |
| `unresolved` | `R6.no_approval`, `R6.no_matrix`, `R6.identity_unclear`, `R6.signer_unreadable`, `R6.date_unknown`, `R6.value_unknown`, `R6.actions_unstated`, `R6.window_unstated`, `R6.delegator_unclear`, `R6.low_confidence`, `R6.role_unconfirmed` |
| `pass` | `R6.signer_authorized` (cites the stamp and the matrix row or delegation), `R6.role_approved` |

Every `fail` and `unresolved` code listed above carries a hand-off hint. A closer or signer whose authority tool 4 could not confirm goes to the role that can supply the missing fact: the project manager for a missing matrix, the document controller for an unclear name or date, and the buyer for the order value.

## Addenda, commercial, early release and completeness checks (R7 to R10)

| Rule | Class | What it checks |
|---|---|---|
| R7 | `NoLaterAddenda` | No relevant addendum is dated after the approval (the earliest stamp date on the reviewed revision). |
| R8 | `CommercialPrerequisitesMet` | A confirmed price and a paid deposit, each only when the policy requires it. |
| R9 | `EarlyReleaseException` | A written early or partial release is valid, in force and exactly scoped. |
| R10 | `EvidenceComplete` | Every prerequisite the other rules depend on has a source document. |

**R7 relevance** comes from what the addendum states. An addendum that names package types is relevant to those types, unless every change it makes is to an attribute that is not release-critical (catalog plus `configuration.critical_overrides`). An addendum that names no type is relevant when it changes a release-critical attribute of this package type. Anything else, such as an addendum with neither types nor structured changes, is unclear.

| R7 code | Status | When |
|---|---|---|
| `R7.no_addenda` | pass | No addendum is known as of `as_of`. Cites the approval it would be checked against. |
| `R7.no_later_addenda` | pass | Every addendum predates the approval or is not relevant. Cites each one. |
| `R7.addendum_after_approval` | fail | A relevant addendum is dated after the approval. The engineer of record must review again. |
| `R7.addendum_same_day` | unresolved | A relevant addendum is dated the same day as the approval. |
| `R7.relevance_unclear` | unresolved | An addendum on or after the approval does not say what it affects. |
| `R7.addendum_date_unknown` | unresolved | A relevant addendum's issue date is missing or below the OCR threshold. |
| `R7.approval_date_unknown` | unresolved | A stamp date on the reviewed revision cannot be read, and it matters. |
| `R7.not_reviewed` | unresolved | A relevant addendum exists and no revision has been reviewed yet. |

**R8** gives one result per prerequisite, with subject `price` or `deposit`, read from `commercial.require_confirmed_price` and `commercial.require_deposit`. It is never unresolved, as the SPEC says. A confirmation read below the OCR threshold counts as missing, so it fails safe.

| R8 code (`price_*` or `deposit_*`) | Status | When |
|---|---|---|
| `R8.price_not_required` | pass | The policy does not require it. Cites the policy line. |
| `R8.price_confirmed`, `R8.deposit_paid` | pass | Required and shown. Cites the commercial record and the policy line. |
| `R8.price_missing` | fail | Required, and no commercial record states it. Hand-off to the buyer. |
| `R8.price_not_confirmed`, `R8.deposit_not_paid` | fail | Required, and the record says it is not met. |
| `R8.price_unverified` | fail | Required, and the record was read below the OCR threshold. Hand-off to the document controller. |

**R9** checks every written release authorization on file for the package that was signed by `as_of`. One that names another package is ignored. Each authorization gives its own results, with its `doc_id` as subject. The signer's authority comes from tool 4 (`check_authority`), read from `RuleContext` or computed from the same records. The role the signer held must also be one of `early_release.authorized_roles`.

The scope is exact when the extractor read section numbers, or when the text names a specific component ("power modules and battery cabinets only"). Either way it must contain no hedging word ("as needed", "some", "etc.", "or"). "Partial release", "two sections" and "the items listed below" are not exact.

| R9 code | Status | When |
|---|---|---|
| `R9.not_requested` | pass | No authorization is on file. Cites `early_release.allowed`. |
| `R9.partial_release` | pass | The authorization is valid. `inputs["scope"]` is the scope as printed and `inputs["sections"]` the sections, such as `"1,2"`, or `""` for a component scope. `released_scope(result)` reads them back. The aggregator makes this `ready_partial` at best, never `ready`. |
| `R9.not_allowed` | fail | The policy sets `early_release.allowed: false`. |
| `R9.signer_not_authorized` | fail | Tool 4 refuses the signer, for example a delegation that excludes the package type (adversarial case 6). |
| `R9.role_not_permitted` | fail | The signer's role is not in `early_release.authorized_roles`. |
| `R9.expired`, `R9.not_yet_valid` | fail | The window ended before `as_of` or starts after it. |
| `R9.out_of_scope` | fail | It releases a section number beyond the PO's `number_of_sections`. |
| `R9.scope_ambiguous` | unresolved | The scope wording is not exact. |
| `R9.package_unclear` | unresolved | It does not name its package. |
| `R9.signer_authority_unknown`, `R9.signer_role_unknown` | unresolved | Tool 4 cannot confirm the signer, or the role held is not stated. |
| `R9.window_unstated` | unresolved | No end date. |
| `R9.low_confidence` | unresolved | The scope, window, tag, signer or date was read below the OCR threshold. |
| `R9.authority_unchecked` | unresolved | Tool 4 has no result for the authorization. |

**R10** never fails. Each missing source gives its own `unresolved` result, with the prerequisite as subject and a hand-off to whoever holds the document. A prerequisite that depends on a missing one is not reported again. It also reports extraction issues on a field a rule decides on: a value the document prints but the extractor could not keep. Several rules read an absent value permissively (an unread value limit looks like "no limit"), so R10 is what stops a dropped value from passing silently. Issues with reason `missing` or `empty`, and issues on duplicates, superseded stamps, other package types' addenda and other packages' releases, are skipped. Commercial prerequisites are left to R8.

| R10 code | Status | When |
|---|---|---|
| `R10.complete` | pass | Every prerequisite has a source. `inputs["present"]` lists them; the evidence cites one source each. |
| `R10.po_missing`, `R10.submittal_missing` | unresolved | No PO revision or no submittal revision is on file. |
| `R10.review_missing` | unresolved | No review stamp names a submittal revision on file. |
| `R10.authority_matrix_missing` | unresolved | No authority matrix is on file. Hand-off to the project manager. |
| `R10.po_signature_unread` | unresolved | The latest PO revision's signature block was not read. |
| `R10.po_configuration_missing`, `R10.submittal_configuration_missing` | unresolved | The controlling PO, or the reviewed submittal revision, states no release-critical attribute. |
| `R10.disposition_unread`, `R10.review_date_unread`, `R10.reviewer_unread` | unresolved | A stamp on the reviewed revision has no readable disposition, date or reviewer. Asks for a rescan (adversarial case 10). |
| `R10.extraction_issue` | unresolved | A decisive field was printed but not kept. Subject is `doc_id:field`. |
| `R10.document_unread` | unresolved | A file of the package could not be read at all: a scan with no text layer and no OCR, a corrupt or encrypted file, or a document classified `unknown`. What it says is not known and may change the decision, so the document controller is asked for a legible copy. A duplicate, or a scan set aside for its text-layer original, is not reported. |
| `R10.lead_time_basis_unstated` | unresolved | A quote on file does not state its lead-time basis or week type, so the latest release date cannot be computed. The quote's own ambiguities and the supplier question are repeated in the detail. |
| `R10.no_sources` | unresolved | No prerequisite of the release rules could be cited at all. |

## Controlling records (tool 2, `resolve_controlling_records`)

`resolve_controlling_records(records, policy)` says which purchase order and submittal revisions control a package as of `records.as_of`. `controlling_envelope(...)` wraps the answer in the `releasegate/1.0` envelope: `ok` when both chains resolve, otherwise `needs_human` with one hand-off per ambiguity or missing record.

**Order of a revision chain** (`revisions.py`), strongest signal first:
1. explicit supersession ("supersedes Rev 2"), when the links form a single line;
2. revision labels (`Rev 03` = `3`; `A < B < … < Z < AA`), only when every label has the same kind;
3. revision dates, when the labels cannot be compared and every date is distinct.

Dates always check the order. When a later revision is dated before an earlier one, the chain is ambiguous. So are two documents claiming the same revision, and mixed labels without dates.

**Purchase order.**
- The *latest* revision is the last in order.
- The *controlling* revision is the latest executed revision in force (SPEC §4.2). A future date excludes a revision as of the review date. An ambiguous or missing date on a revision that could govern release goes to the buyer for confirmation. An older revision with no date can stay in the history when a later dated revision controls.
- When the latest revision is unsigned, an earlier executed revision may control and R1 fails. When execution cannot be established, the chain is ambiguous.
- Revisions dated after `as_of` are not known yet.
- Two live PO numbers for one package are ambiguous. A fully cancelled PO does not compete.
- `stopped` reports `on_hold` or `cancelled`.

**Submittal.**
- The *reviewed* revision is the latest one that a stamp names. A stamp counts only for its own revision and submittal number.
- `superseded_without_review` is set when a newer revision has no review. This is the "stamp on Rev B while Rev C controls" case, and it makes R2 fail.
- A stamp that names no revision on file is ambiguous and goes to the engineer of record.

**Precedence.** The policy's contract order of precedence is returned with its policy citation, for the tools that settle conflicts between documents.

## Configuration match (tool 3, `match_configuration`)

`match_configuration(records, controlling, policy)` compares the controlling PO revision (tool 2's latest executed revision) with the reviewed submittal revision (the latest one a stamp names), attribute by attribute, using the package type's catalog. `configuration_envelope(...)` wraps the result in the `releasegate/1.0` envelope.

**Reading values** (`values.py`). Each catalog kind has one reader built on `releasegate_core.notation` and `releasegate_core.units`:
- `65,000 A` and `65 kA` read the same value.
- `480Y/277V` is a wye system.
- `3200AF/3200AT` carries both a frame and a trip.
- `UL 1558` and `ISO 8528-5` are standards.
- A rating of another kind is a problem, not a value. For example, `65 kA SCCR` given as an interrupting rating.
- Text that states two values is a problem too.

**Comparing.** The catalog's mode decides what agrees:

| Mode | Agrees when |
|---|---|
| `exact` | The normalized values are equal. A voltage system must state every component that the PO states. |
| `at_least` | The submittal's rating is greater than or equal to the PO's. |
| `at_most` | The submittal's value is less than or equal to the PO's. |
| `set_equal` | The two sides list the same set of standards. |
| `tolerance` | The difference is within the catalog's absolute or relative tolerance. |

Free text matches when it is equal after normalizing case, punctuation and word order. Otherwise it needs a person's `review`.

**Statuses.**

| Status | Meaning |
|---|---|
| `match` | The two values agree. |
| `mismatch` | The two values do not agree. |
| `missing` | One side does not state the attribute. |
| `unreadable` | The text cannot be read as its kind, or it states two values. |
| `review` | Free text still differs after normalizing. |
| `not_stated` | Neither side states the attribute. |

Only release-critical attributes decide the outcome. The catalog says which attributes are release-critical, and `configuration.critical_overrides` in the policy can change that. Missing, unreadable and review make the outcome `unresolved`. An attribute that neither side states sets no requirement. The outcome is never `match` unless at least one release-critical attribute was stated on both sides.

**PO revisions are restatements.** An attribute stated in an earlier revision but not in the controlling one is `missing`. The finding names the earlier value, so a person can confirm whether a change-only revision left it unchanged.

**Changes after approval** (adversarial cases 1 and 2):
- The approval date is the earliest date on the stamps that name the reviewed revision.
- The PO revision in effect on that date is the latest executed revision dated on or before it.
- Each attribute that differs between that revision and the controlling one is a change after approval.
- A release-critical change fails unless the approved submittal already shows the new value.
- A non-critical change, such as a new delivery point, is only noted.
- Without a readable stamp date, changes are not checked. The direct comparison still decides.

**Envelope.** Each release-critical attribute is a finding cited on both sides: the PO quote and the submittal quote. Each change after approval is a finding cited on the two PO revisions.
- The envelope is `ok` when every release-critical attribute is decided. Mismatches are `fail` findings, with one hand-off to the engineer of record for an approved resubmittal.
- The envelope is `needs_human` otherwise. Each hand-off names the role that must act:
  - the buyer, for a PO value;
  - the document controller, for a submittal sheet or a legible copy;
  - the engineer of record, for wording that needs judgment.

## Approver authority (tool 4, `check_authority`)

`check_authority(records, controlling, policy)` checks every signature that a release depends on. `authority_envelope(...)` wraps the result in the `releasegate/1.0` envelope.

**What is checked.**
- Every stamp on the reviewed submittal revision is an *approval* (action `approve_submittal`, rule R6).
- Every written early or partial release for the package is a *release* (action `early_release`, rule R9).
- Each act is checked for its signer, its date, the package type, and the controlling PO's total value.

**Matrix rows.** A row authorizes an act when all of these hold:
- it names the signer;
- it allows the action, either from its listed actions or, failing those, from its scope wording such as "approve shop drawings";
- it covers the package type (no listed types means no restriction);
- it is in force on the date (inclusive);
- its value limit is at or above the order value.

**Delegations.** A delegation authorizes an act when all of these hold:
- it names the signer as delegate;
- its window holds the date. The window is inclusive and read in the delegation's time zone, so an email sent at 23:30 in Chicago on the last day still counts;
- it covers the action, the package type and the value;
- the delegator holds that same authority in the matrix. Nobody delegates more than they hold.

**Verdicts.**

| Verdict | When |
|---|---|
| `authorized` | Any path authorizes the act. Matrix authority is preferred over a delegation when both apply. |
| `not_authorized` | Every path refuses the act, and each path's reason is kept. An example is "delegation DEL-D105 ended on 2026-06-16, 1 day before the signature on 2026-06-17" (adversarial case 5). A signer whom no row or delegation names also fails. |
| `unknown` | No path authorizes the act, but one might with a value that could not be read: the date, the order value, the window or the action list. A signer that matches a listed name only loosely ("C. Lindqvist") is `unknown` too, and so is every act when no matrix is on file. |

**Names.** Names match after dropping case, punctuation, honorifics, post-nominals and word order, so "Lindqvist, Carys" matches "Dr. Carys Lindqvist, P.E.". A name that shares a surname and initials but not every word is unclear. A person must confirm it.

**Required roles.** The policy names the roles whose approval a package needs:
- `approvals.required_roles` for every package (by default the engineer of record);
- `approvals.required_roles_ofci` for owner-furnished packages (by default the engineer of record and the owner's representative);
- `approvals.required_roles_by_type` to override the roles for a package type.

A role is covered only by an authorized approval made in that role. That is the role held through the matrix row or the delegation, not the role the stamp prints. A missing role fails, and the finding cites the policy line.

**Envelope.**
- The envelope is `ok` when every signature and every role is decided, authorized or not.
- It is `needs_human` when anything could not be confirmed.
- Each hand-off names the role that must act:

| Situation | Role |
|---|---|
| Unauthorized approval (R6) | Engineer of record |
| Unauthorized release (R9) | Owner's representative |
| Missing matrix, action list or delegation dates | Project manager |
| A signer to confirm or a date to read | Document controller |
| The order value | Buyer |

## Review notes (tool 5, `track_review_notes`)

`track_review_notes(records, controlling, policy)` tracks every review note on the package's submittal and decides rule R4: is every release-blocking note closed? `notes_envelope(...)` wraps the result in the `releasegate/1.0` envelope.

**Which notes.**
- Notes on the reviewed revision (tool 2) are tracked.
- Notes on an earlier revision are `superseded`. The resubmittal answered them, and its own review decides.
- A note that does not say its revision, or names a revision that is not on file, is `unclear`.
- Notes and responses for another submittal number are ignored.

**Blocking.** The project policy decides, never a model. The first match wins:
1. a word or phrase from `notes.blocking_keywords` in the note text blocks;
2. a category in `notes.categories.blocking` blocks;
3. a note the extractor already marked blocking stays blocking;
4. a word from `notes.non_blocking_keywords` does not block;
5. a category in `notes.categories.non_blocking` does not block;
6. anything else blocks, including a note with no category.

Each note reports the policy rule that decided it, for example `notes.categories.blocking: rating`. Policies differ by project: Beta treats dimensional notes as non-blocking.

**Responses.** Emails, revised sheets and RFI answers are linked to a note by note number ("Comment #1" names note 1), revision and submittal number. A response closes the note only when all of these hold:
- it is dated on or after the review and on or before `as_of`. An email's send time is read in the project's time zone;
- it says the note is closed. A reply that says the note is still open keeps it open, whoever sent it;
- it covers the whole note. A response to several notes must say each one is fully resolved;
- its author held a closure role (`notes.closure_roles`, by default the engineer of record) on that date. `check_act` decides this through the authority matrix or a delegation, so a project engineer acting under a delegation of the engineer of record's authority can close a note.

A closure by anyone else, such as the supplier, does not close the note.

**Status.** The latest counted response decides, so a note reopened after a closure is open again.

| Status | When |
|---|---|
| `open` | No response closes it, or the latest response keeps it open. |
| `closed` | The latest counted response is a valid closure. |
| `superseded` | The note is on an earlier revision than the reviewed one. |
| `unclear` | The wording, coverage, date or author's authority cannot be settled; responses on the same day, or undated ones, disagree; or the note cannot be placed. |

R4 fails when a release-blocking note is open. It is unresolved when one is unclear or when no revision has a review stamp. Otherwise it passes.

**Envelope.**
- Each tracked note is a finding (`notes.<revision>.<number>`). A blocking note passes when closed, fails when open, and is unresolved when unclear. A non-blocking note always passes, with the reason it does not block.
- A reviewed revision without notes passes and cites the review stamp.
- The envelope is `ok` when every blocking note is decided, and `needs_human` with confidence 0 when any is unclear.
- Hand-offs for open or unclear notes go to the first closure role. A package with no review goes to the document controller.

## Release decision (tool 6, `check_release_readiness`)

`check_release_readiness(records, policy)` in `readiness.py` decides whether one package may be released to manufacture as of `records.as_of`:
1. It runs tools 2 to 5. A tool that raises is left out and named in `warnings`; the rules that need it then resolve it themselves or stay unresolved. Callers that already have the answers pass them as `outputs`.
2. It evaluates `default_registry()`: one instance of every concrete `Rule` class exported by `releasegate_rules.checks`. A rule exported there takes part with no other change. A rule with no check is `unresolved` (`Rn.not_registered`) and named in `warnings`, so the package cannot be `ready` until all ten rules exist.
3. It aggregates the proof trace (`decide`), computes confidence (`assess_confidence`), holds a ready decision below the policy floor (`hold_for_confidence`) and builds the hand-offs (`build_handoffs`).

The envelope:
- `findings` holds one finding per rule result, R1 to R10 in order, with `rule` set to the rule id (`"R5"`) and `code` to the result code (`"R5.attribute_mismatch"`).
- `handoff` is the action that unblocks the package, and `handoffs` lists every one.
- `result.decision` holds the status, the failing, unresolved and passing rules, the released scope and any confidence hold.
- `result.proof_trace` holds each rule's title, status and results with their inputs and citations.
- `result.specialists` summarizes tools 2 to 5 (status, confidence, summary, finding counts), without run ids.
- `result.rules_registered`, `result.confidence_signals`, `result.input_hash` (sha256 of the canonical records, policy and supplied outputs) and `result.policy_source` are included too.
- `synthetic_data` is true when the records or the policy are synthetic. No model is called, so `model_usage` is empty. The same inputs give the same envelope apart from `run_id` and `timing_ms`, which is what `releasegate_core.replay` checks.

Use MCP `assess_package` or `POST /v1/assess` to run the rules on server-ingested source files. The standalone MCP `check_release_readiness` and `POST /v1/readiness` accept caller snapshots and ask for the original files so the server can verify their citations.

### Decision (`decision.py`)

| Status | When |
|---|---|
| `blocked` | Any rule fails. `failing` lists every failing rule, not only the first. |
| `needs_human` | No rule fails, and a rule is unresolved, or a ready decision was held for low confidence. |
| `ready_partial` | Every rule passes and R9 passes with `R9.partial_release`. `released_scope` repeats the authorization's `scope` and `sections` inputs and cites it. |
| `ready` | Every result of every rule R1 to R10 passes and cites evidence. |

**Partial release coverage** (`partial.py`). A partial release exists so a supplier can work ahead of an incomplete review, so when R9 passes through `R9.partial_release`, `apply_partial_release` passes the failures that only say the review is not complete, within the released scope: `R2.superseded_without_review`, `R3.revise_and_resubmit`, `R3.for_record_only`, and `R4.note_open` in two cases only. A note that names sections is covered when none of them is released. A note that names no section is covered only on a revision that came back revise and resubmit (or for record only), and only when it shares no word with the released scope. Nothing else is covered: a rejected submittal, R5 to R8, R10 and every unresolved result still hold or block the package. A covered result keeps its evidence, adds the authorization's and records the code it replaced (`covered_by_partial_release`), and the decision is `ready_partial` at best.

`Decision` validates these invariants when it is built, so no code path can produce a ready decision the trace does not support. Two `hypothesis` properties check them over 10,000 generated examples each: one over rule outcomes, one over registries with missing, raising, empty and foreign rules.

A `ready` or `ready_partial` decision whose confidence is below `confidence.min_decision_confidence` becomes `needs_human`. It gets a `confidence` finding (`confidence.below_floor`) citing the policy line and the weakest citation, and a hand-off asking the document controller to confirm that citation.

### Confidence (`confidence.py`)

Confidence comes from the evidence the decision rests on: the failing results when `blocked`, the passing results otherwise. It never comes from a model rating itself. It is the product of these factors, rounded down to two decimals:

| Factor | Value |
|---|---|
| Reading | The lowest `Grounded.confidence` of a cited record value: 1.0 for a text layer, the OCR or vision confidence otherwise, lower when two extraction paths disagree. |
| Method | 1.0 for a text layer, spreadsheet, schedule, email or structured input. 0.95 for OCR, vision or an unrecorded method. 0.9 for a hand-entered value. The citation's own method is used first, then its stamp's, then its document's. |
| Ungrounded | 0.9 for each cited document location that matches no grounded value on file. |
| Dropped | 0.95 for each value the grounding guard dropped (`records.issues`) from a cited document. |
| Assumptions | 0.9 for each policy default cited as an `assumption`. |
| Completeness | Rules that reached pass or fail, divided by ten. Not counted when `blocked`. |

Every factor is monotonic, so better evidence never lowers confidence. A property test checks this.

`confidence_basis` codes, in this order:

| Code | Meaning |
|---|---|
| `grounded_all_fields` | Every decisive document citation is a grounded value on file, and no value was dropped from a cited document. |
| `ungrounded_citations` | A decisive citation matches no grounded value on file. |
| `dropped_values` | The grounding guard dropped values from a cited document. |
| `no_document_evidence` | The decision cites no document. |
| `native_text_layer`, `spreadsheet_cells`, `schedule_file`, `email_body`, `structured_input`, `ocr_text`, `vision_read`, `hand_entered` | How the decisive values were read, one code for each method present. |
| `extraction_method_unknown` | How a decisive value was read is not recorded. |
| `below_ocr_threshold` | A decisive value was read below `confidence.min_ocr_confidence`. |
| `policy_settings` | The decision cites the project policy. |
| `policy_assumption` | The decision rests on a policy default labeled as an assumption. |
| `caller_input` | The decision cites a value supplied by the caller. |
| `deterministic_rules` | Every rule ran as deterministic code. |
| `rule_error` | A rule raised, returned nothing or returned another rule's results, so it is unresolved. |
| `decisive_failures` | Blocked: confidence rests on the failing rules alone. |
| `all_rules_decided`, `incomplete_rules` | Whether every rule R1 to R10 reached pass or fail. |
| `rules_not_registered` | At least one rule has no registered check. |
| `below_decision_floor` | Confidence is below `confidence.min_decision_confidence`, so a ready decision was held. |

`BASIS_CODES` in `confidence.py` holds the same list. A test checks that every emitted code is in it.

### Hand-offs (`handoffs.py`)

A failing or unresolved result's own `HandoffHint` becomes its hand-off; a hint without a question gets the rule's question. A result without a hint, such as an unregistered or crashed rule, goes to the rule's default owner:

| Rule | Default role |
|---|---|
| R1 | buyer |
| R2, R10 | document controller |
| R3, R4, R5 | engineer of record |
| R6 | project manager |
| R7 | project engineer |
| R8 | procurement manager |
| R9 | owner's representative |

Each default hand-off asks for the rule's evidence. Its question is filled from the result's inputs, such as the PO number, the submittal number or the reviewed revision. Failing results come first, then unresolved ones, each in rule order. Hand-offs asking the same role for the same evidence with the same question are merged. A due date is set only when the caller passes one, for example from the release window.
