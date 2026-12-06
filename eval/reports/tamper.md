# Citation tamper benchmark

**976/976 tampered values stopped.** Original citations verified: 976/976.

SYNTHETIC DATA. The run ingests all six Project Alpha dev packages and their shared
files. It checks one corruption for each distinct citation retained in the extracted
records. Shared citations count once. Ingestion retains one copy of duplicate
schedule activities and prefers native text to duplicate scanned revisions.

The verifier checks the changed printed text at its original document and location.
The score measures detection of these changes to the quoted text.

| Mutation | Stopped | Attempted |
|---|---:|---:|
| Digit changed | 402 | 402 |
| Invented text | 302 | 302 |
| Synthetic model substituted for identifier | 71 | 71 |
| Unit changed | 201 | 201 |

The model substitution inserts a fictional model identifier. A separate test swaps
two model numbers between pages of a synthetic PDF.

Rerun with `uv run python -m eval.tamper`.
