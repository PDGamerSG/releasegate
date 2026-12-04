# Data

Everything here is **synthetic**. Every organization, person, project and document was generated for ReleaseGate evaluation, and every document says so.

| Folder | Contents | Who reads it |
|---|---|---|
| `scenarios/<project>/` | Scenario files: one project file and one YAML file per package history | the generator |
| `synthetic/<PROJECT>/` | Rendered documents, one folder per package plus `project/`, and a `manifest.json` of file names and hashes | the product, as uploads |
| `labels/<PROJECT>.json` | Generator labels: each file's document type, package, copy kind, expected readability and printed facts | the evaluation harness only |
| `answer_keys/<PROJECT>/<TAG>.json` | Answer keys written from the documents alone, and `FROZEN.sha256`, the hashes of the frozen keys | the evaluation harness only |

The product never reads `labels/` or `answer_keys/` (a test in `tests/test_product_boundaries.py` enforces this). Labels describe what the generator made; they are not answer keys and never state a release decision.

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

## Adversarial case catalog

Projects Delta, Epsilon and Zeta hold the twelve adversarial cases of [SPEC §18](../docs/SPEC.md#18-data-and-evaluation-lab), each in at least three formats:

| Project | Format | Time zone |
|---|---|---|
| Delta | Native PDFs and emails, every generator in layout A | America/Chicago |
| Epsilon | Scanned and faxed copies of the key documents, layout B, prices in INR | Asia/Kolkata |
| Zeta | Phone photos of the key documents, mixed layouts, delegations as letter and email | Australia/Sydney |

Each package folder is one case. Its scenario file starts with the case it tests, and its one-line description goes to the labels, never to a document. The three projects share one baseline policy, so each case keeps the outcome SPEC §18 gives it. Case 6 has two folders per project: one release by the owner's representative, and one by a second representative acting under a delegation that is out of scope (Delta), valid (Epsilon) or not yet in force (Zeta). Folder numbers are shuffled, so a tag says nothing about its case.

| Case | Folder | What it tests |
|---|---|---|
| 1 | `DELTA/SWGR-D107` | PO Rev 1, issued after Rev A was approved, changes a release-critical rating (main bus and main breaker increased to 4000 a). |
| 1 | `EPSILON/XFMR-E113` | PO Rev 1, issued after Rev A was approved, changes a release-critical rating (transformer rating increased to 3000 kva for the added cooling load). |
| 1 | `ZETA/UPS-Z109` | PO Rev 1, issued after Rev A was approved, changes a release-critical rating (ups rating increased to 1000 kva with a fourth power module). |
| 2 | `DELTA/SWBD-D103` | PO Rev 1, issued after Rev A was approved, changes only non-critical terms (delivery point moved to electrical room 2.03). |
| 2 | `EPSILON/GEN-E105` | PO Rev 1, issued after Rev A was approved, changes only non-critical terms (delivery point changed to the east gate of the generator yard). |
| 2 | `ZETA/SWGR-Z106` | PO Rev 1, issued after Rev A was approved, changes only non-critical terms (four sets of O&M manuals, and delivery to gate 7). |
| 3 | `DELTA/UPS-D106` | Rev A is approved as noted with one release-blocking comment, which the engineer of record later closes by email. |
| 3 | `EPSILON/SWGR-E101` | Rev A is approved as noted with one release-blocking comment, which the engineer of record later closes by email. |
| 3 | `ZETA/XFMR-Z112` | Rev A is approved as noted with one release-blocking comment, which the engineer of record later closes by email. |
| 4 | `DELTA/XFMR-D111` | Rev B carries the approval stamp, but the supplier later issued Rev C, which has not been reviewed and is the controlling revision. |
| 4 | `EPSILON/SWBD-E103` | The approval stamp on the Rev C submittal names Rev B, so it does not apply to the controlling revision. |
| 4 | `ZETA/GEN-Z110` | Rev 1 carries the approval stamp, but the supplier later issued Rev 2, which has not been reviewed and is the controlling revision. |
| 5 | `DELTA/GEN-D105` | The engineering project engineer stamped Rev A under a delegation from the engineer of record that ended the day before. |
| 5 | `EPSILON/UPS-E111` | The engineering project engineer stamped Rev A under a delegation from the engineer of record that ended the day before. |
| 5 | `ZETA/SWBD-Z103` | The engineering project engineer stamped Rev A under a delegation from the engineer of record that ended the day before. |
| 6 | `DELTA/ATS-D108` | Rev B is under review; a second owner's representative releases the enclosure early by email under a delegation that excludes the package type. |
| 6 | `DELTA/SWGR-D101` | Rev B is under review; the owner's representative, who holds early-release authority, releases the sections 1-2 early by email. |
| 6 | `EPSILON/SWGR-E102` | Rev B is under review; a second owner's representative releases the sections 1-2 early by email under a valid delegation. |
| 6 | `EPSILON/XFMR-E104` | Rev B is under review; the owner's representative, who holds early-release authority, releases the core and coil assembly early by email. |
| 6 | `ZETA/UPS-Z101` | Rev B is under review; the owner's representative, who holds early-release authority, releases the power modules 1-3 early by email. |
| 6 | `ZETA/XFMR-Z102` | Rev B is under review; a second owner's representative releases the core and coil assembly early by email under a delegation not yet in force. |
| 7 | `DELTA/SWBD-D113` | Rev A was approved at 42 kAIC; a later addendum raises the required interrupting rating to 65 kAIC. |
| 7 | `EPSILON/SWGR-E110` | Rev A was approved at 50 kA; a later addendum raises the required interrupting rating to 65 kA. |
| 7 | `ZETA/UPS-Z104` | Rev A was approved at 65 kAIC; a later addendum raises the required interrupting rating to 100 kAIC. |
| 8 | `DELTA/XFMR-D110` | The quote gives a lead time in weeks but does not say what event starts the clock. |
| 8 | `EPSILON/ATS-E108` | The quote gives a lead time in weeks but does not say what event starts the clock. |
| 8 | `ZETA/GEN-Z107` | The quote gives a lead time in weeks but does not say what event starts the clock. |
| 9 | `DELTA/SWGR-D112` | The return transmittal is dated 2026-07-23, but an email from the engineer says Rev A was returned on 2026-07-29. |
| 9 | `EPSILON/GEN-E106` | The return transmittal is dated 2026-07-26, but an email from the engineer says Rev A was returned on 2026-07-22. |
| 9 | `ZETA/ATS-Z111` | The return transmittal is dated 2026-07-29, but an email from the engineer says Rev A was returned on 2026-08-07. |
| 10 | `DELTA/GEN-D109` | The only copy of the stamped Rev A return is a badly degraded scan, so the disposition and reviewer cannot be read. |
| 10 | `EPSILON/SWBD-E112` | The only copy of the stamped Rev A return is a badly degraded fax, so the disposition and reviewer cannot be read. |
| 10 | `ZETA/SWGR-Z113` | The only copy of the stamped Rev A return is a badly degraded phone photo, so the disposition and reviewer cannot be read. |
| 11 | `DELTA/UPS-D104` | Everything is in order, but the latest release date for the required-on-site date passed before the as-of date. |
| 11 | `EPSILON/XFMR-E109` | Everything is in order, but the latest release date for the required-on-site date passed before the as-of date. |
| 11 | `ZETA/SWBD-Z108` | Everything is in order, but the latest release date for the required-on-site date passed before the as-of date. |
| 12 | `DELTA/ATS-D102` | Everything is in order; the purchase order was uploaded twice under different file names. |
| 12 | `EPSILON/UPS-E107` | Everything is in order; the quote was uploaded twice under different file names. |
| 12 | `ZETA/XFMR-Z105` | Everything is in order; the supplier's acknowledgement email was uploaded twice under different file names. |

The scenario files were written with a one-off script and then committed. Edit them directly; `packages/synth/tests/test_case_catalog.py` checks that every case appears in at least three formats, where a format is the set of layouts, copy kinds and file types a reader meets.
