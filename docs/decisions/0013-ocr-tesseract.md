# 0013 · OCR through Tesseract, not PaddleOCR

- Status: Accepted
- Date: 2026-12-06
- Backlog items: RG-038, RG-039

## Context

SPEC §4 and §11 name PaddleOCR PP-OCRv5 for scanned and faxed pages. Those pages have no text layer, so without OCR the package can only be held under R10 until a person supplies a legible copy. OCR words must enter the same page model as a text layer, each with a box and a confidence, so that the extractors, the grounding guard and the citations work on them unchanged.

PaddleOCR installs PaddlePaddle and downloads detection and recognition models. That adds several hundred megabytes to the API and MCP images, minutes to every CI run, and a model load to each service start.

## Decision

Read pages that have no text layer through the Tesseract command-line tool (`releasegate_docai.ocr`), run as a subprocess on a 300 dpi render, with its TSV output mapped to the page model's words and their confidence.

## Options considered

- **PaddleOCR PP-OCRv5.** Rejected for Round 1 for the size and CI cost above. The OCR module returns a plain word list, so it can be added later as a second engine.
- **A vision model reading the whole page.** Rejected. A model's reading has no word boxes and no recognizer confidence, so the grounding guard could not check it and a citation could not point at it.
- **No OCR.** Rejected. Scanned and faxed copies are common in real packages, and judges test with their own documents.

## Consequences

- The API and MCP images and CI install `tesseract-ocr` and its English data from Debian and Ubuntu, a few tens of megabytes.
- Each OCR word carries Tesseract's confidence. The rules refuse to decide on a value read below the policy's `min_ocr_confidence`, so a poor scan gives `needs_human`, never a guessed value.
- When the binary is missing, turned off (`RG_OCR=off`) or fails, the page keeps no words: the document is classified `unknown` and R10 holds the package. OCR never makes a page look more certain than it is.
- Stamp ticks and handwritten initials are not reliably read by Tesseract. The vision stamp reader (RG-039) is still open.

## Evaluation

Scanned and faxed variants in the synthetic sets: OCR words must ground the same values as the native copy, and a scan that disagrees with its native copy must be set aside for the original, never decided on its own.
