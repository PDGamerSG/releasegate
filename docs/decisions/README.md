# Architecture decision records

Every design choice that the spec does not settle gets a short record here. Records keep later sessions from undoing a decision by accident, and they show judges how the product was reasoned about.

## Rules

- Name files `NNNN-short-title.md`, numbered in order. Never renumber or delete a record.
- To change a decision, write a new record that supersedes the old one, and set the old one's status to `Superseded by NNNN`.
- Add the record in the same pull request as the code that depends on it.

## Template

```markdown
# NNNN · Title

- Status: Proposed | Accepted | Superseded by NNNN
- Date: YYYY-MM-DD
- Backlog items: RG-...

## Context

What problem or question forced a decision. Facts only.

## Decision

What we chose, stated in one or two sentences.

## Options considered

- Option A: why rejected
- Option B: why rejected

## Consequences

What becomes easier, what becomes harder, and the effect on accuracy and trust.

## Evaluation

The cases or measurements that will show the decision was right, or wrong.
```

## Index

| Number | Title | Status |
|---|---|---|
| [0001](0001-core-architecture.md) | Core architecture: models read, code decides | Accepted |
| [0002](0002-table-extraction.md) | Table extraction with PyMuPDF and word alignment, not Docling | Accepted |
| [0003](0003-evidence-register.md) | Index cited documents across the project | Accepted |
| [0004](0004-evidence-graph-neo4j.md) | Evidence graph in Neo4j, with a snapshot fallback | Accepted |
| [0005](0005-handoff-translation.md) | Hand-off translation through Sarvam, with a value guard | Accepted |
| [0006](0006-mcp-server.md) | An MCP server on the official SDK, read-only, serving what exists today | Accepted |
| [0007](0007-draft-actions.md) | Drafts from envelopes, by fixed templates, with no way to send | Accepted |
| [0008](0008-vendor-scorecard.md) | A vendor scorecard of cited counts, with no score | Accepted |
| [0009](0009-release-calendar.md) | A release calendar of cited dates, as JSON and as an ICS feed | Accepted |
| [0010](0010-revision-comparison.md) | Cited revision comparison | Accepted |
| [0011](0011-executive-brief.md) | Weekly executive release brief | Accepted |
| [0012](0012-release-evidence-packet.md) | Release evidence packet | Accepted |
| [0013](0013-ocr-tesseract.md) | OCR through Tesseract, not PaddleOCR | Accepted |
| [0014](0014-private-model-provider.md) | A local model provider through Ollama | Accepted |
| [0015](0015-lead-time-ranges.md) | Lead-time ranges from past quotes, as cited order statistics | Accepted |
