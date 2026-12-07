# releasegate-docai

Turns project documents into typed, cited records. It covers native PDF text, OCR for scans, spreadsheets, email, document classification, field extraction and the grounding guard that drops any value not found in the source.

Models read documents here. They never decide whether a package is ready.

## Pages and words

`releasegate_docai.pages.read_pdf(data)` returns one `Page` per PDF page with its words in reading order. Each `Word` has a bounding box in PDF points with the origin at the top-left (the `BBox` convention of citations), a line number and a confidence (1.0 for a text layer). Words are grouped into lines by vertical overlap, so a label and a value drawn separately still share a line. A word more than three times the page's median height (a diagonal ON HOLD watermark) gets a line of its own, so it never merges the lines it crosses. A page without words has no text layer and is routed to OCR.

`releasegate_docai.images.PageImageCache(root).image(data, page, dpi)` renders a page to PNG once and keeps it under the document's sha256, page and resolution.

PyMuPDF (AGPL-3.0) does the PDF work, behind the small typed module `releasegate_docai.pdf`.

## OCR (`releasegate_docai.ocr`)

A page with no text layer (a scan, a fax, a photo saved as PDF) is rendered at 300 dpi and read by the Tesseract command-line tool ([ADR 0013](../../docs/decisions/0013-ocr-tesseract.md)). Its words enter the same `Page` model as a text layer, each with its box and Tesseract's confidence (0 to 1), and the extraction method `ocr`, so every extractor, the grounding guard and every citation work on them unchanged. The rules refuse to decide on a value read below the policy's `confidence.min_ocr_confidence`. Each page is read twice: with automatic page segmentation (`--psm 3`), which gives the words, boxes and reading order, and again as one block of text (`--psm 6`). A word's confidence rises to the second reading's only when that reading covers the same box with exactly the same text; a disagreement changes nothing. A fax that confuses one segmentation and not the other is no longer held for a value both readings print.

Tesseract runs when its binary is on the `PATH` or named by `RG_TESSERACT`; `RG_OCR=off` turns OCR off. When OCR is off, missing or fails, the page keeps no words: the document is classified `unknown` and R10 holds the package (`R10.document_unread`) until a person supplies a legible copy. OCR never makes a page look more certain than it is. Readings of one field that disagree because of OCR noise are set aside, never averaged. The API and MCP images and CI install `tesseract-ocr`.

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

## Document classifier

`releasegate_docai.classify.Classifier().classify(name, data)` returns a `Classification`: the `DocType`, a confidence computed from evidence, the method (`format`, `cues`, `model` or `none`), the verbatim text that identified the type, and a reason when the answer is `unknown`.

1. **Format.** Primavera P6 XER and Microsoft Project XML files are schedules.
2. **Cues.** Weighted heading cues in the title zone (the first twelve lines, an email's subject, a workbook's sheet names and first rows) and vocabulary cues in the body. Confidence is the best type's strength (score over 8, capped at 1) times its lead over the runner-up. An email stays an email unless the cues for an early-release authorization or a delegation reach 6; quoted earlier messages are ignored.
3. **Model.** With a `ModelClient` and the `classify` prompt, weak cues go to Haiku, which must quote the words that show the type. The answer is kept only if the quote is in the text, at 0.85 when the cues agree and 0.65 when they do not.

Anything below 0.6 is `unknown`, never forced into a type. A file with no readable text (a scan or photo before OCR) is `unknown` too. On the dev and calibration sets, every one of the 323 documents with readable text is classified correctly, none is given a wrong type, and without OCR the 15 scans and photos are `unknown`. With OCR on, their recognized words go through the same classifier.

## Model extraction fallback

After deterministic extraction, ingestion can ask the extraction model for missing fields in classified PDFs. It covers purchase order identity, execution and critical configuration, submittal identity and review stamps, transmittal details, and quote duration, clock start and week type. The model receives page text or OCR and returns the printed spans it found. The grounding guard verifies each span and produces a page, bounding box and verbatim quote. Kept values carry the `model_extracted` method and lower confidence. Rejected values appear in extraction issues, and model usage appears in the ingestion envelope.

Set `RG_LLM_MODE=live` and `ANTHROPIC_API_KEY` to enable calls. Use only public or synthetic documents. The default `replay` mode uses an exact matching cassette from `RG_CASSETTE_DIR` when available. Without one, ingestion uses its deterministic results at zero model cost. A timeout or unusable model reply leaves those results in place.

### A local model instead of the Claude API

For a private deployment, serve an open-weight model with [Ollama](https://ollama.com) and point the same fallback at it:

```bash
ollama pull granite4:micro
RG_LLM_MODE=live RG_LLM_PROVIDER=ollama uv run releasegate check <folder> --project-id <id> --package-id <tag>
```

`RG_OLLAMA_URL` (default `http://127.0.0.1:11434`) names the server, `RG_MODEL_LOCAL` (default `granite4:micro`) the model tag used for every task, and `RG_OLLAMA_NUM_CTX` (default 16384) the context window. The request carries the same prompt, text and JSON schema, the reply is validated against the same model, and the grounding guard checks every span as before. The Claude API is never contacted in this mode and no key is read. Usage records name the model `ollama/<tag>` at a cost of $0.

A small local model recovers fewer fields than `claude-sonnet-5-5`. A field it misses stays empty and its rule stays unresolved. On 8 December 2026, on a laptop, `granite4:micro` recovered the lead time and the clock start of the synthetic quote probe in 1.4 s, and its ungrounded span on a purchase order probe was dropped. See [ADR 0014](../../docs/decisions/0014-private-model-provider.md).

## Spreadsheets (`releasegate_docai.sheets`)

`read_spreadsheet(name, data, doc_id=...)` reads `.xlsx`/`.xlsm` with openpyxl (values, not formulas) and `.csv`/`.tsv` (delimiter sniffed, UTF-8 with or without BOM) into a `Spreadsheet` of `Sheet`s of `Cell`s. Each cell keeps its document, sheet, 1-based row, column letter and the text it displays, rendered from its number format as Excel shows it. `cell.evidence()` gives an `Evidence` with `sheet`, `row`, `column` and the displayed text as the quote. Merged cells cite their anchor. A formula with no cached result is `CellKind.FORMULA` and is never read as a value; Excel errors are `CellKind.ERROR`. Legacy `.xls` is not read.

`find_table(sheet, expected=[...])` finds the header row below any title rows (the row matching most expected labels, or the first row with at least two labels followed by data) and returns a `SheetTable` whose rows map normalized header labels (`normalize_header`) to cells, up to the first blank row.

Typed reads return a `Grounded[T]` citing the cell, an `ExtractionIssue` naming it, or `None` for a blank cell:

| Function | Reads | Issue when |
|---|---|---|
| `read_text` | trimmed displayed text | formula without result, error cell |
| `read_decimal` | numbers with thousands separators, currency or a unit word | more than one number (`38-44`), not a number (`No limit`) |
| `read_int` | whole numbers | as above, or a fraction (never rounded) |
| `read_date` | date cells, ISO dates, `16/03/2026`, `16 Mar 2026`, `March 16, 2026` | day and month could swap (`03/04/2026`), not a calendar date |
| `read_bool` | Y/N, yes/no, true/false, x, a tick | anything else; blank is `None`, never `False` |

## Email (`releasegate_docai.mail`)

`parse_mail(data, file_name=..., doc_id=...)` reads an `.eml` (standard library parser) or an Outlook `.msg` (python-oxmsg) into a `MailMessage`; `parse_eml` and `parse_msg` read one format each. Named `mail` so it never shadows the standard library's `email`.

- **Headers.** Message id, `In-Reply-To`, `References`, subject, sender, `To` and `Cc` are decoded from RFC 2047 and unfolded. `headers` keeps the cited header values verbatim, so a citation can quote them with the locator `header:<name>`. An `.msg` that crossed SMTP is read from the internet headers it kept, so both formats give the same fields; otherwise its MAPI properties are used under the same names.
- **Dates.** `sent` keeps the UTC offset it was written with. A date with no zone, the `-0000` unknown-zone marker or a zone name that is not defined (`IST` could be India, Israel or Ireland) leaves `sent` empty with an issue, because a guessed zone can reorder a thread or move a delegation window.
- **New text only.** `body.new_spans` are the character ranges the message wrote itself. Quoted `>` lines, reply and forward headers (`On ... wrote:`, `-----Original Message-----`, an Outlook `From:`/`Sent:` block) and everything after a signature delimiter are outside them. `body.in_new_text(start, end)` checks a citation range. HTML-only bodies are converted to text with `<blockquote>` content marked by `>`, so the same rule applies. On all 46 synthetic emails no new span contains quoted text.
- **Attachments.** Each `MailAttachment` keeps its bytes, sha256 and `parent_doc_id`; the ingestion pipeline (RG-043) routes it like any other file. An attached message (`message/rfc822`, `.eml` or `.msg`) is parsed too, with `parent_id` set, up to five levels deep; deeper nesting is an issue.
- **Threads.** `build_threads(messages)` joins messages by `In-Reply-To` and `References`. A message with no known parent joins by subject only when its subject says it is a reply (`Re:`, `FW:`, `AW:`, `[EXTERNAL]` tags ignored) and exactly one thread has that subject. A reply always follows its parent; otherwise messages run in UTC send order. An undated message and a reply dated before its parent are reported as issues.

Unreadable values are `None` with an `ExtractionIssue`, never a guess.

## Tables (`releasegate_docai.tables`)

`extract_tables(pdf_bytes, pages=None)` returns every table as a `Table` of `TableCell`s on the page model (ADR 0002). Ruled tables come from PyMuPDF's grid of drawn rules; borderless ones are rebuilt from the words by column alignment, which also works on OCR pages. Each cell holds the page's own words, so `table.evidence(cell, doc_id=..., sha256=...)` cites the exact printed text with the box around it.

The first row is a header when it reads as headings. Headings normalize to a `ColumnRole` (`line`, `description`, `quantity`, `unit`, `unit_price`, `amount`, `attribute`, `value`, `po_value`, `submittal_value`, `revision`, `date`, `status`, `sheet`, `title`, ...), and the table gets a `TableKind`: `po_lines`, `attributes`, `revisions`, `sheet_index`, `key_value` (no header, label and value columns side by side) or `other`. Unknown headings keep their text and are listed in `unknown_headers`.

`table_pairs.label_pairs(tables)` reads attribute and key-value tables into label/value cell pairs, and `attribute_pairs(tables, catalog)` maps each label to catalog attribute keys through the synonyms. A label shared by attributes of different kinds (a "main breaker" carries frame and trip) maps to all of them, and an unknown label to none.

## Field extraction (`releasegate_docai.extract`)

Extractors find fields by the labels forms print, never by position on one known layout, so a buyer's own form is read the same way as the synthetic ones.

- **Labels** (`extract.labels`). `DocumentText` finds a value beside its label in a table (`PO Number | PO-ALPHA-1001`), below a heading (`Vendor` over an address block), or in a running line (`Order No. PO-BETA-2001 Amendment No. 00 Dated May 26, 2026`). Labels compare after `normalize_label` (case and punctuation ignored), never approximately. Column headings of a table with a header row name a column, not one value, and are skipped.
- **Reader** (`extract.reader`). `FieldReader.agreed(name, signals)` keeps a value only when every signal for the field prints the same value; `keep` sends it through the grounding guard inside the region it was found in. A missing, conflicting or unprinted value is an `ExtractionIssue`.
- **Attributes** (`extract.attributes`). `read_attributes(reader, catalog)` maps attribute and key-value tables to catalog keys. A label several attributes share (`Main circuit breaker: 3000AF / 2500AT`) is split by what each part prints; when that is unclear, or one key is printed with two values, it is reported and dropped. `choose_catalog(tables, context)` picks the catalog whose labels match best, breaking a switchgear and switchboard tie by the package words.

### Purchase orders (`extract.po`)

`read_purchase_order(data, doc_id=..., sha256=..., package_type=None)` returns a `PoExtraction`: a `PoRevision` (or `None` when the PO number or revision cannot be read), the issues and the grounding counts.

| Field | Read from |
|---|---|
| `po_number`, `revision` | `PO Number`, `Order No.`, `Purchase Order No.`; `Revision`, `Rev.`, `Amendment No.` (`00` is revision `0`). Two different values leave no record. |
| `revision_date` | `Date issued`, `Dated`, `Issue date`; ambiguous dates such as `03/04/2026` are not read |
| `status` | the status field, this revision's row of the revision history, and hold or cancellation notices; they must agree |
| `executed` | a signature (`/s/ Name`) or "Executed" against "not signed", "unsigned draft", "NOT EXECUTED" or "Issued unsigned"; both kinds leave it `None` |
| `supersedes` | an explicit "Supersedes revision 1" only |
| `change_summary` | this revision's row of the revision history |
| `supplier_name`, `package_tag`, `total_value` | `Vendor`/`Seller`/`Supplier`, `Package`/`Equipment`, `Order total`/`Total order value` (with its currency) |
| `lines` | numbered rows of line item tables, with description and quantity and unit |
| `attributes` | catalog attributes, as above |

Rows of earlier revisions in the history never count as signals for this one. On the 53 native POs of the dev and calibration projects, all 255 header fields and 884 attributes match their printed facts with no issue, and revision series with unsigned, held, released and cancelled revisions read correctly in both layouts. Scanned POs need the OCR path (RG-038).

### Submittals and transmittals

- `extract.submittal.read_submittal` reads the submittal and PO references, revision, sheet index, and catalog attributes. It returns a `SubmittalExtraction` with the typed record and any missing or ambiguous fields.
- `extract.transmittal.read_transmittal` reads the transmittal number, sent date, parties, referenced submittal revision, and any stated disposition. Conflicting actions leave the disposition unresolved.
- `extract.stamp.read_stamp` reads the reviewer's name, role, date, and the revision printed on the stamp. A checkbox stamp requires exactly one selected disposition. A single-disposition stamp must state one recognized disposition. Native PDF lines keep rotated stamp text together so each citation points to the words that support the field.

The regression suite covers both native PDF layouts, 46 submittals, 101 transmittals, and all five disposition values across the document fixtures and targeted tests. Scanned stamps are read through OCR; visual recognition of ticked boxes and handwritten initials (RG-039) is still open.

### Letters, emails and other documents

Each reader below finds facts by their wording, keeps only what the document prints, cites every value where it is printed, and reports what it could not keep as an `ExtractionIssue`. Letters and emails are read through `extract.prose.Prose`, which searches only the new text of an email, never a quoted reply or a signature.

| Module | Reads | Never |
|---|---|---|
| `review_notes` | Numbered notes from comment logs and memoranda, one `ReviewNote` each, with the submittal and revision from the header. | Decides whether a note blocks release: the policy does (`releasegate_rules.notes.classify`), unless the document prints a Blocking or Hold column. |
| `closures` | Sentences that close a note, keep it open, or close it on a condition, with who wrote them and when. | Treats a request or a question as a closure, or decides whether the closer may close the note. |
| `quote` | Lead-time range, week type and clock basis, validity, transit and Incoterms. | Assigns a basis when the quote names none, a vague one or two: the wording goes to `ambiguities` and `supplier_question` says what to ask. |
| `authority` | Authority matrix rows, one `AuthorityEntry` per person, cited by cell; columns found by heading. | Widens a grant: a row with an unreadable package list, limit or date is dropped with an issue. |
| `delegation` | Delegation letters and out-of-office emails: delegator, delegate, role, actions, package types, value limit and date window. | Keeps a delegation whose package words, delegator or wording (a revocation) is unclear. |
| `early_release` | Early or partial release authorizations: package, scope, period, signer and role. | Treats a quoted request or a question as an authorization. Whether it is valid is R9's to decide. |
| `commercial` | A price confirmed by an executed purchase order that prints its total. | Reports `price_confirmed=False` from a missing signature, or a deposit as paid. |
| `deposit` | Deposit confirmations naming the purchase order, amount and date. | Counts a request, a reminder or a deposit still owed; ingestion drops a confirmation for another package's order. |
| `addendum` | Addendum number, issue date, the package types it applies to, and its table of changed requirements mapped to catalog attributes. | Guesses the package types: an unknown word leaves them unstated, and R7 decides relevance from the changes. |
| `written_approval` | An owner's or engineer's written approval of a submittal revision, read as a stamp with `method = email`, so R6 checks the signer's authority on that date. | Counts an approval that is withheld, conditioned or deferred, or a question. |
| `contract_release` | Explicit withholding in contracts and stop, hold or cancellation notices in new email text. R10 asks the buyer for confirmation when the notice or its thread names the package or controlling PO. | Ignores email directives in quoted replies, forwarded text and signatures identified by the mail parser. |
| `schedule` | P6 XER and Microsoft Project XML schedules into the same activity records, with every value citing the field it was read from. | Keeps a conversion or a lag that is not whole days: it is dropped with an issue. |

## Ingestion pipeline (`releasegate_docai.ingest`)

`ingest_package(files, ...)` and `ingest_folder(folder, project, package, as_of)` turn a package's files into one `PackageRecords`:

1. **Hash.** The sha256 gives the content id (`doc_` and its first 24 hex digits). A file whose bytes were already seen is listed with `duplicate_of` and read no further.
2. **Classify.** Rules only, unless a model client is passed. An `unknown` document is listed and reported, never forced into a type.
3. **Route.** The readers registered for the type run (`readers.py`); an email also runs every email reader, and its attachments are queued as files of their own. A type with no reader gets a `no_reader` issue, so a missing reader is never mistaken for a document that says nothing.
4. **Extract and ground.** Each reader keeps only values the document prints.
5. **Assemble.** A purchase order or submittal with a different printed package tag is left out with an issue. Tag matching ignores case, whitespace, hyphens, and en dashes. A document with no readable tag stays in the package's records. A PO scan and a native copy of the same revision are both kept when their grounded status, execution, or configuration readings differ. Otherwise, the scan is set aside with an issue naming the native copy. For submittal copies, the scan's stamp is dropped only if the original reads the same disposition. A deposit confirmation for another order is dropped with an issue.

The package type comes from the caller, else from the package tag, else from the attribute catalogs the orders and submittals matched; when none settles it, `PackageTypeError` is raised rather than a guess. Ingesting the same files twice gives identical records. Nothing here logs document contents.

When schedule exports give an activity ID different required-on-site dates, ingestion keeps the earliest date for planning. Its unresolved finding cites the dates in the exports and asks the scheduler to confirm the governing date.

```bash
uv run python -m releasegate_docai.ingest data/synthetic/ALPHA/SWGR-A \
  --project ALPHA --package SWGR-A --as-of 2026-12-07
```

## Grounding guard (`releasegate_docai.grounding`)

Every value an extractor proposes, from a parser or a model, passes through the guard before it is kept (AGENTS.md principle 4).

```python
source = SourcePages(doc_id, sha256, pages)
result = ground(
    Decimal(4000), "4000 A", source, "main_bus_ampacity", unit="A", near="Main bus ampacity"
)
# Grounded[Decimal] citing the printed words, or ExtractionIssue(reason="not_grounded")
```

- **Matching.** The printed text is tokenized (`tokens.py`): case, whitespace, dash and slash variants and thousands separators are normalized; digits are never matched approximately, so `3200` never grounds `3300`. A span must start and end at a segment edge, so revision `A` never matches inside `SWGR-A`. Spans are searched in the reader's order and block by block, so a value wrapped inside a table cell is still found.
- **Units.** A quantity also matches when a printed quantity is equal after conversion: a proposed `65 kA` is grounded by a printed `65,000 A`, and the quote shows `65,000 A`.
- **Citation.** The evidence quotes the matched words exactly as printed, with the page, the union box of the matched words (covering every line a wrapped span is on) and the extraction method (`native_text` or `ocr`). `Grounded.confidence` is the lowest word confidence: 1.0 on a text layer, the recognizer's score on OCR.
- **Repeated values.** `near="Revision"` cites the occurrence that follows that label on the same row, then the rows below; otherwise the first occurrence in reading order.
- **Plain text.** `ground_text(...)` applies the same rules to a text source such as the new text of an email and cites it by `locator`.
- **Metrics.** A `GroundingReport` counts proposed, kept and dropped values per field. `is_grounded_in(evidence, pages)` checks an existing citation, which the evaluation uses for citation accuracy.
