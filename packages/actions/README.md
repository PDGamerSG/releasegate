# releasegate-actions

`draft_actions`, specialist 9 (SPEC §5). It turns one package's specialist outputs into drafts that a person reviews, edits and sends. **ReleaseGate never sends anything.** This package imports no network library, and a test fails if drafting opens a connection.

No language model is called. The wording of each kind of draft is fixed in `templates.py`. Every fact in a draft is copied from a finding or a hand-off, together with its citation.

## Input and output

- **Input.** A `DraftRequest` holds 1 to 20 `releasegate/1.0` envelopes from tools 2 to 8, all for the same project and package. An earlier `draft_actions` output is refused.
- **Output.** A `releasegate/1.0` envelope from `draft_actions`.
  - Its status is always `ok`, and its `result` is a `DraftActionsResult`, made of the `drafts` and the drafts that were `withheld`, with the reason for each.
  - Its findings are the findings the drafts cite.
  - It has one hand-off per draft, to the role that must review and send it.
  - Its confidence is that of the least confident input.

The models are in `releasegate_core.drafts`. Their JSON Schemas are in `packages/core/schemas/releasegate-1.0/`.

## What is drafted

| Draft | To | Written when |
|---|---|---|
| Release letter | supplier | A `check_release_readiness` verdict is `ready` or `ready_partial`, it is the only verdict given, and no input reports a failing or unresolved check. The envelope contract already refuses a ready verdict unless R1 to R10 all pass with evidence. A partial release letter limits manufacture to the scope cited under R9. |
| Resubmittal request | supplier | A finding fails a submittal check: a disposition (R3) or a configuration attribute (R5, `configuration.*`). There is one point per failing finding, citing both sides. |
| Approval request | the approving role named by the hand-off | A hand-off without a question goes to the engineer of record, or asks for an approval or an authorization (R6, R9) from an approving role. |
| RFI | the role named by the hand-off | Any other hand-off. Its question, if any, is quoted. |

- **Grouping.** Drafts are grouped by kind and recipient, so each recipient gets one request listing everything they must provide.
- **Repeated hand-offs.** When several tools raise the same hand-off, it becomes one point that lists every source.
- **Sender.** The sender is the buyer, who runs the release board. A request addressed to the buyer comes from the project manager instead.

## Citations

Each `DraftPoint` keeps its `sources`, meaning the run, tool, rule and status of every finding or hand-off it comes from. Its `cites` are numbers into the draft's `citations`.

The plain-text `body`:
- opens with "DRAFT. Not sent.", and adds a synthetic-data line when any input is synthetic;
- marks each point with `[n]`;
- ends with a numbered list of sources: document, page, sheet row or locator, the verbatim quote, and the first 12 characters of the sha256.

A point about missing evidence has no citation. Its body line says that no document is on file yet.

## Use

```python
from releasegate_actions.engine import draft_actions
from releasegate_core.drafts import DraftRequest

envelope = draft_actions(DraftRequest(envelopes=[configuration_envelope, notes_envelope]))
```

The MCP server serves it as the `draft_actions` tool, and the API serves it as `POST /v1/drafts`.

From the command line, draft every package of a JSON file of envelopes:

```bash
uv run python -m releasegate_actions envelopes.json --out drafts.json
```

The file holds `{"packages": [{"project_id", "package_id", "envelopes": [...]}]}`, and the output has one `draft_actions` envelope per package. `just drafts-export` uses it to rebuild the web app's draft snapshot from the preview envelopes.

## Tests

```bash
uv run pytest packages/actions
```

- `test_engine.py` covers:
  - which drafts are written and to whom;
  - withholding a release letter;
  - the partial scope;
  - de-duplicating repeated hand-offs;
  - refused inputs;
  - checking that every cited value comes from the inputs.
- `test_no_network.py` blocks sockets and drafts every scenario. It also checks that no module imports a network library.
