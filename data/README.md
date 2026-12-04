# Data

Everything here is **synthetic**. Every organization, person, project and document was generated for ReleaseGate evaluation, and every document says so.

| Folder | Contents | Who reads it |
|---|---|---|
| `scenarios/<project>/` | Scenario files: one project file and one YAML file per package history | the generator |
| `synthetic/<PROJECT>/` | Rendered documents, one folder per package plus `project/`, and a `manifest.json` of file names and hashes | the product, as uploads |
| `labels/<PROJECT>.json` | Generator labels: each file's document type, package, copy kind, expected readability and printed facts | the evaluation harness only |

The product never reads `labels/` (a test in `tests/test_product_boundaries.py` enforces this). Labels describe what the generator made; they are not answer keys and never state a release decision.

## Regenerating a set

```bash
uv run python -m releasegate_synth.scenario data/scenarios/alpha/project.yaml \
  --documents data/synthetic --labels data/labels
```

Rendering is deterministic: the same scenario files and world seed give byte-identical files. A test re-renders each committed set and fails if the committed files or labels are out of date, so regenerate and commit after changing a scenario or a generator. The text-fixing hooks skip `synthetic/` and `labels/`, and `.gitattributes` turns off line-ending conversion there, so the bytes stay exactly as generated.

## Project Alpha

A 96 MW data center campus with six long-lead packages, as of 7 December 2026. It follows the demo script in [SPEC §23](../docs/SPEC.md#23-demo-script-5-minutes-or-less):

| Package | Story |
|---|---|
| SWGR-A | PO Rev 3 raises the main bus to 4000 A after Rev B of the submittal was approved at 3200 A |
| XFMR-2 | The quote does not say what starts the lead-time clock |
| UPS-1 | Approved as noted with non-blocking comments; the only PO change after approval is the delivery point; the revised PO was uploaded twice |
| SWGR-B | Rev B is still under review; the owner's representative releases sections 1 and 2 early |
| SWBD-1 | A release-blocking comment is still open |
| GEN-1 | Everything is in order, but the release window closed six days before the as-of date |
