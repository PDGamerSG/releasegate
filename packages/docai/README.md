# releasegate-docai

Turns project documents into typed, cited records. It covers native PDF text, OCR for scans, spreadsheets, email, document classification, field extraction and the grounding guard that drops any value not found in the source.

Models read documents here. They never decide whether a package is ready.

## Pages and words

`releasegate_docai.pages.read_pdf(data)` returns one `Page` per PDF page with its words in reading order. Each `Word` has a bounding box in PDF points with the origin at the top-left (the `BBox` convention of citations), a line number and a confidence (1.0 for a text layer). Words are grouped into lines by vertical overlap, so a label and a value drawn separately still share a line. A page without words has no text layer and is routed to OCR.

`releasegate_docai.images.PageImageCache(root).image(data, page, dpi)` renders a page to PNG once and keeps it under the document's sha256, page and resolution.

PyMuPDF (AGPL-3.0) does the PDF work, behind the small typed module `releasegate_docai.pdf`.
