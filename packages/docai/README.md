# releasegate-docai

Turns project documents into typed, cited records. It covers native PDF text, OCR for scans, spreadsheets, email, document classification, field extraction and the grounding guard that drops any value not found in the source.

Models read documents here. They never decide whether a package is ready.

## Pages and words

`releasegate_docai.pages.read_pdf(data)` returns one `Page` per PDF page with its words in reading order. Each `Word` has a bounding box in PDF points with the origin at the top-left (the `BBox` convention of citations), a line number and a confidence (1.0 for a text layer). Words are grouped into lines by vertical overlap, so a label and a value drawn separately still share a line. A page without words has no text layer and is routed to OCR.

`releasegate_docai.images.PageImageCache(root).image(data, page, dpi)` renders a page to PNG once and keeps it under the document's sha256, page and resolution.

PyMuPDF (AGPL-3.0) does the PDF work, behind the small typed module `releasegate_docai.pdf`.

## Model client

Every model call goes through `releasegate_docai.llm.client.ModelClient`:

```python
client = ModelClient()  # settings from RG_* environment variables
prompts = PromptRegistry()  # packages/docai/prompts, checked against prompts.lock
result = client.call(
    prompts.get("classify"),
    content=[text_block(page_text)],
    output=Classification,  # a Pydantic model
)
result.data  # a validated Classification
result.usage  # a ModelUsage record: model, tokens, cost, latency, prompt id, version, hash
```

- **Prompts.** A call always names a registered prompt (see [`prompts/README.md`](prompts/README.md)). The prompt is the system prompt, its task picks the model, and its id, version and hash go into the usage record. Editing a released prompt without raising its version fails the check and CI.
- **Routing.** `classify` uses `RG_MODEL_CLASSIFY` (Haiku), `extract` uses `RG_MODEL_EXTRACT` (Sonnet) and `adjudicate` uses `RG_MODEL_ADJUDICATE` (Opus).
- **Structured output.** The request carries the output model's JSON schema in `output_config.format`, and the reply is validated against the same model. This replaces the forced tool call named in the backlog: the current Sonnet and Opus models reject a forced `tool_choice`. No temperature is sent.
- **Failures.** A refusal, a reply cut off at `max_tokens`, a reply that fails validation, or an API error raises `ModelError`. Callers turn it into an unresolved value; nothing is guessed.
- **Timeouts and retries.** `RG_LLM_TIMEOUT_S` and `RG_LLM_MAX_RETRIES` go to the SDK, which retries rate limits and server errors with exponential backoff.
- **Metering.** Every call, including one whose reply is unusable, adds a `ModelUsage` record to the client's `UsageMeter`. Cost comes from the price table (`RG_PRICE_TABLE`, or the built-in published prices).
- **Record and replay.** `RG_LLM_MODE=replay` (the default) answers from cassettes under `RG_CASSETTE_DIR` and never calls the API; a missing cassette is an error. `record` calls the API and saves each response; `live` calls without saving. A cassette is named by the sha256 of the exact request, so a changed prompt, document or schema needs a new recording. Replayed usage keeps the cost and latency measured when it was recorded, marked `cached`.
