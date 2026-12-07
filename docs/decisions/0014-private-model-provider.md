# 0014 · A local model provider through Ollama

- Status: Accepted
- Date: 2026-12-08
- Backlog items: RG-111, RG-112, RG-113

## Context

The Track 03 brief lists private deployment as a specialist: the agents run inside the owner's own environment, on open-weight models served locally, so that no data, prompt or output leaves it.

ReleaseGate decides with code. The published evaluation runs and the demo call no model, so they already run with no network. One part can call a model: the fallback extraction (`releasegate_docai.extract.fallback`), which asks for fields that the deterministic readers left empty on an unfamiliar layout. Until now it could only call the Claude API, so a private deployment had to leave it off.

The fallback sends page text and a JSON schema, and gets back printed spans. The grounding guard keeps a span only when the page prints it. So the model's quality affects how many fields are recovered. It cannot add a value that is not on the page.

## Decision

Add a second provider to the model client. With `RG_LLM_PROVIDER=ollama`, every model call goes to Ollama's `/api/chat` at `RG_OLLAMA_URL`, with the registered prompt, the same text and the same JSON schema in `format`. The default model is `granite4:micro` (`RG_MODEL_LOCAL`). The Claude transport is never built in this mode.

## Options considered

- **Ollama's Anthropic-compatible endpoint, through the Anthropic SDK.** Rejected. Ollama documents JSON-schema output for its own `/api/chat` (`format`). For the compatible endpoint it documents tools, images and streaming, and not the structured output setting the client relies on.
- **vLLM.** Left out. RG-111 named it beside Ollama. It needs a GPU server to be useful, and the team has none to test on. Ollama runs on a laptop CPU and on a GPU workstation, which covers the hardware the brief names. A vLLM transport can be added behind the same `Transport` protocol.
- **A larger default model.** Rejected as the default. The model must fit a laptop with no GPU, because the brief says Kaya provides no hardware. `RG_MODEL_LOCAL` takes any Ollama tag, so an operator with a GPU can choose a larger one.
- **An HTTP client library.** Rejected. The transport is one JSON POST, and the standard library does it, so the private path adds no dependency.

## Model choice

Checked on 8 December 2026 on an Apple Silicon laptop with Ollama 0.40.4, using the synthetic one-page quote from `packages/docai/tests/test_model_fallback.py`, whose labels the deterministic reader does not know. Three fields were asked for: lead time, week type and clock start.

| Model | Size | Licence | Fields returned | Time for the call |
|---|---|---|---|---|
| `granite4:micro` (3.4B, Q4_K_M) | 2.1 GB | Apache-2.0 | 2 of 3 (lead time, clock start) | 1.4 s |
| `qwen3:4b`, thinking off | 2.5 GB | Apache-2.0 | 0 of 3 | 0.9 s |
| `qwen3:4b`, thinking on | 2.5 GB | Apache-2.0 | 1 of 3 (clock start) | 90 s |

`granite4:micro` returned the most fields in the least time, so it is the default. Through ingestion, both of its spans passed the grounding guard and were kept as `model_extracted` with a page, a box and the printed line. On a purchase order probe it proposed a span for the order number that the grounding guard did not find on the page. The guard dropped it, and the document went to a person.

This is one probe, not an evaluation. It shows that the path works and that the guard holds. It does not show how often a small model finds a field.

## Consequences

- A private deployment can use the fallback extraction with no data leaving the machine. The usage record names the model as `ollama/<tag>` at a cost of $0, so a local run is told from a cloud run in `model_usage`.
- A local model recovers fewer fields than `claude-sonnet-5-5`. A field it misses stays empty, the rule stays unresolved, and the package goes to a person. It cannot cause a false `ready`, because every value still passes the grounding guard and the rules.
- The transport sends text only. A request with an image is refused. The fallback sends only text today.
- The context window asked of the model is `RG_OLLAMA_NUM_CTX` (16,384 tokens). A longer document needs a larger value and more memory.
- Recordings work as before: the request hash includes the model tag, so local and cloud cassettes never collide.

## Evaluation

- Unit tests run the transport against a loopback HTTP server that answers like `/api/chat`, and check the request body, the usage record, a cut-off reply, a server error and a stopped server.
- An ingestion test checks that a printed span is kept and an unprinted one is dropped.
- RG-113 runs the dev and calibration splits with no network and compares them with the published runs.
