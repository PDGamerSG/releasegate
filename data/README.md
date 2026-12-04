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

Rendering is deterministic: the same scenario files and world seed give byte-identical files. A test re-renders each committed set and fails if the committed files or labels are out of date, so regenerate and commit after changing a scenario or a generator. Phone photos are the one exception to byte-identical output: their perspective warp uses floating-point maths that differs slightly between platforms, so the test compares photos by pixel values within a small tolerance. The text-fixing hooks skip `synthetic/` and `labels/`, and `.gitattributes` turns off line-ending conversion there, so the bytes stay exactly as generated.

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

## Project Beta

A colocation hall expansion in Arizona with six packages, as of 7 December 2026, on three manufacturers that Alpha does not use. Its policy ([`policies/beta.yaml`](../policies/beta.yaml)) differs from Alpha's: For Record Only permits release, generators also need the project manager's approval, every order needs a confirmed deposit, dimensional comments are non-blocking, and the owner's project manager may authorize early release.

| Package | Story |
|---|---|
| SWBD-B1 | Returned "Reviewed for general conformance", which Beta treats as permitting release; the deposit is confirmed |
| GEN-B1 | The engineer approved it, but the project manager approval that Beta requires for generators is missing |
| XFMR-B1 | Approved at 5.75 % impedance before Addendum 3 required 6.5 %; the quote's weeks are not called calendar or working weeks |
| SWGR-B1 | Approved as noted with dimensional and editorial comments, both non-blocking in Beta; the stamped return was also faxed |
| UPS-B1 | Rev 0 came back revise and resubmit and Rev 1 is under review; the owner's project manager releases part of the order early |
| ATS-B1 | Approved and in order, but there is no evidence of the deposit Beta requires |

## Project Gamma

An owner-furnished critical power build in Ireland with five packages, as of 7 December 2026. The owner buys every package, so the purchase orders and quotes are addressed to the owner. Its policy ([`policies/gamma.yaml`](../policies/gamma.yaml)) requires both the engineer of record and the owner's representative, treats documentation comments as blocking, and lets only the owner's representative close notes alongside the engineer or authorize early release.

| Package | Story |
|---|---|
| SWGR-G1 | Approved by the engineer of record and, in writing, by the owner's representative |
| XFMR-G1 | The engineer approved it; the owner's approval is missing |
| UPS-G1 | A documentation comment, blocking in Gamma, is closed in writing by the owner's representative, who also approves |
| GEN-G1 | The only copy of the stamped submittal is a badly degraded scan |
| ATS-G1 | The owner approval was signed under a delegation that ended the day before |

## Layouts

Every generator has two layouts. Alpha uses layout A for purchase orders, submittals, transmittals, review comments and quotes; Beta and Gamma use layout B for all of them, so a reader tuned on Alpha meets new layouts on the other projects. A test enforces this. The contract excerpt, authority matrix, delegation letter and addendum each have a single layout, which all three projects share.
