# 0007 · Drafts from envelopes, by fixed templates, with no way to send

- **Status** Accepted
- **Date** 2026-12-05
- **Backlog item** RG-101

## Context

Specialist 9, `draft_actions`, turns a verdict into the letter or request that someone on the job site would act on the next day. The research note of 5 December ranked it fourth, because it turns each hand-off into something that can be sent. SPEC §5 sets two limits:
- it never sends anything;
- a person approves every draft.

The brief adds a third: every claim in a draft must be cited.

RG-101 depends on RG-055, the `check_release_readiness` service, which is still open. Specialists 2 to 5 already return `releasegate/1.0` envelopes with findings, citations and hand-offs, over MCP since RG-065. Those envelopes carry everything a resubmittal request, an approval request or an RFI needs.

## Decision

Build `draft_actions` now, in a new package, `packages/actions`.

**Input.** It takes envelopes rather than a verdict id. The input is 1 to 20 `releasegate/1.0` envelopes from tools 2 to 8, all for one project and one package. A readiness verdict from tool 6 is one such envelope, so the tool needs no change when RG-055 lands.

**The four kinds of draft.** Code chooses each one from the input.

| Draft | To | When |
|---|---|---|
| Release letter | supplier | During `assess_package`, using its own `ready` or `ready_partial` verdict and firm window for the same assessment inputs, when every check passes. |
| Resubmittal request | supplier | For each failing configuration (R5) or disposition (R3) finding |
| Approval request | the approving role a hand-off names | When the hand-off asks for an approval |
| RFI | the role a hand-off names | For every other hand-off |

**Grouping.** Drafts are grouped by kind and recipient. A hand-off raised by several tools becomes one point that lists every source.

**Wording.** The wording is fixed, in `templates.py`:
- A template holds only text that is true of every draft of its kind.
- The only fields are the project and the package.
- Every fact is copied from a finding or a hand-off: its detail, the evidence it needs and its question.
- No model is called.

**Citations.** Each point keeps its sources: the run, tool, rule and status. Its `cites` are numbers into the draft's deduplicated citations. The plain-text body:
- shows those numbers in brackets;
- ends with each source's document, location, verbatim quote and sha256 prefix;
- opens with "DRAFT. Not sent.", and with a synthetic-data line when that applies.

**No sending.** `Draft.status` is the literal `draft`, so no other state can be represented. The package imports no network, process or mail library, and a test checks that. The output envelope's hand-offs name the role that reviews and sends each draft.

**Where it is served.** The MCP `draft_actions` tool and `POST /v1/drafts` return requests and RFIs from supplied envelopes. Release letters require assessment of the source files through `assess_package` or `POST /v1/assess`. The models, `Draft`, `DraftRequest` and `DraftActionsResult`, are in `releasegate_core.drafts`, and their JSON Schemas are committed with the others.

## Options considered

- **Wait for RG-055 and take a verdict id.** Drafts would then exist only after the rules engine and the decision endpoints. But the hand-offs that the drafts are built from exist today, so this option was rejected. Reading stored verdicts by id can be added with RG-064.
- **Write drafts with a language model.** Letters would read more naturally, but a model can add a date, a value or a promise that no document supports. A false statement in a release letter is close to a false `ready`. Fixed templates around cited text cannot add one. A model may later polish the wording if a value guard like the one in [ADR 0005](0005-handoff-translation.md) checks its output.
- **Put the engine in `packages/rules`.** Drafting reads envelopes and depends on nothing in the rules engine, and a change to `packages/rules` needs an evaluation run. A separate package keeps the dependency one-way, from `actions` to `core`.
- **Export to .eml or .docx here.** That belongs to the draft review UI (RG-102), where a person edits and approves the draft first.

## Consequences

- Release-letter tests assess synthetic source files and check that supplied envelopes cannot trigger a letter through either public draft interface.
- The sender is the buyer, who runs the release board. A request addressed to the buyer comes from the project manager. Names of people and companies never appear unless a cited quote contains them, so the person sending fills in the addressee.
- A hand-off's wording appears as the rules engine wrote it. Better wording in the rules improves the drafts with no change here.

## Evaluation

- `packages/actions` has 26 tests. They cover:
  - which draft each input yields, and to whom;
  - withholding the release letter when a check is open or two verdicts are given;
  - the partial-release scope;
  - repeated hand-offs merged into one point;
  - refused inputs;
  - a check that every citation in every draft comes from the inputs, and that its quote appears in the body.
- **No network.** Socket connect, resolve and send are replaced with functions that fail the test, and every scenario is drafted under them. The same check runs through MCP and through `POST /v1/drafts`.
- **Real input over MCP.** The MCP test reads the four synthetic PO revisions of Alpha SWGR-A, runs tools 2 to 5 and drafts from their envelopes. The result is one RFI to the document controller, and no release letter.
