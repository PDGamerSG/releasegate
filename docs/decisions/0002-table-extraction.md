# 0002 · Table extraction with PyMuPDF and word alignment, not Docling

- Status: Accepted
- Date: 2026-12-04
- Backlog items: RG-031, RG-035, RG-036

## Context

SPEC §11 names Docling for layout and tables. Purchase order line tables, attribute tables and submittal sheet indexes must be recovered with a box for every cell, so that each extracted value can be cited by the words that print it. The tables come in two kinds: ruled tables (drawn cell borders) and borderless tables aligned by columns, and scans and photos arrive as OCR words with no vector graphics at all.

Docling installs PyTorch and downloads layout and table-structure models of several hundred megabytes. That would add minutes to every CI run, make the API and worker images several gigabytes, and not fit the free cloud plan the demo runs on.

## Decision

Use two engines behind one `Table` model in `releasegate_docai.tables`:

- **Ruled:** PyMuPDF's `find_tables` with the `lines` strategy and its learned layout analyzer switched off, so the grid comes only from what is drawn.
- **Aligned:** borderless tables rebuilt from the page's own words by column alignment (`table_align.py`). The same code reads OCR pages.

Cells are built from the page's `Word` objects, never from re-extracted text, so cell text, quotes and boxes agree with every other citation. Headings are normalized to column roles, and attribute labels are mapped to the catalog by its synonyms (`table_pairs.py`); unknown headings and labels are reported, never guessed.

## Options considered

- **Docling.** Rejected for Round 1 for the size and CI cost above. The `Table` model leaves room to add it as a third engine.
- **Camelot or pdfplumber.** Rejected. Camelot needs Ghostscript and handles neither OCR pages nor our coordinate model; pdfplumber would add a second PDF parser beside PyMuPDF.
- **PyMuPDF only.** Rejected. Its line strategy misses borderless tables, and its text strategy merges neighbouring columns.

## Consequences

- On the synthetic sets every PO of both layouts yields its line table and its attribute or key-value table, every cell box holds its words, and 571 of 571 labelled attributes on native Alpha and Beta POs and submittals reach a catalog key.
- Tables with merged cells across columns, or rotated tables, are recovered as ruled grids only when they are drawn; borderless ones may need the model extraction path in RG-035 and RG-036.
- Measure: the field accuracy of the PO and submittal extractors, which read through these tables.
