# releasegate-synth

Generates the **synthetic** projects, documents and generator labels used to develop and evaluate ReleaseGate. Every vendor, person, project and document it creates is fictional and marked synthetic.

Product code (`packages/core`, `docai`, `rules`, `schedule`, `connectors` and `apps/*`) must never import this package or read the labels it writes. A test in the repository root enforces that.

## The synthetic world

`releasegate_synth.world.generate_world(seed)` builds the fictional organizations, people and projects every synthetic document draws on:

- eight manufacturers, each with two sales engineers;
- for each of the projects Alpha, Beta, Gamma, Delta, Epsilon and Zeta, an owner (two owner's representatives and a project manager), a general contractor (buyer, procurement manager, project manager, project engineer, contracts manager, document controller and scheduler) and an engineering firm (two engineers of record and a project engineer).

Every entity has `synthetic: true`. Names are drawn from neutral word lists and checked against a deny-list of real manufacturers, contractors, engineers, data center owners and the challenge host (`releasegate_synth.denylist`). Email addresses and domains use the reserved `.example` top-level domain, so no generated address can reach a real mailbox.

The same seed always gives the same world. The default seed's fingerprint is pinned in the tests, so a change that reshuffles the committed projects is noticed.

```bash
uv run python -m releasegate_synth.world --seed 20261206 > world.json
```

## Purchase orders

`releasegate_synth.documents.po.PurchaseOrder` is one revision of one PO: header, parties, line items, the release-critical attributes as printed (catalog key plus wording), the revision history, the execution status (executed, unsigned, on hold, cancelled) and the signature.

`releasegate_synth.documents.po_render.render_po(order, layout)` draws it as a PDF with a real text layer:

| Layout | Style |
|---|---|
| A | Contractor form on Letter: sans-serif, boxed header, ruled tables, ISO dates, "Revision 2", catalog labels, status banners and a diagonal stamp for holds and cancellations |
| B | Legal-style amendment on A4: serif, "Amendment No. 02", long dates, a Schedule A of equipment data under synonym labels, frame and trip on one "Main circuit breaker" row |

`releasegate_synth.documents.po_series.revision_series(original, changes)` builds a revision history from a list of `RevisionChange` steps, including unsigned revisions, holds, releases and cancellations. The change summary on each revision is generated from the attribute differences.

Rendering is deterministic: reportlab's invariant mode fixes the creation date and document id, so the same order gives the same bytes and the same sha256. Every page carries the footer "SYNTHETIC DOCUMENT generated for ReleaseGate evaluation. All names are fictional." and the PDF metadata keywords include "synthetic".

`releasegate_synth.presets` holds typical attribute values for each package type, which scenarios start from.

## Submittals, transmittals and review stamps

`releasegate_synth.documents.submittal.Submittal` is one revision of a shop drawing or product data package. Its sheets carry attribute values as printed, and revisions may be letters (A, B, C) or numbers (0, 1, 2). `submittal_render.render_submittal(submittal, layout, stamp)` draws it:

| Layout | Style |
|---|---|
| A | Landscape shop drawing set: border, a title block on every page naming the sheet, submittal and revision, a cover with sheet index, deviation statement and revision history, and a front elevation sketch |
| B | Portrait product data package under a vendor header band, with a box reserved for the reviewer's stamp |

`transmittal.Transmittal` is a cover sheet listing what was sent, by whom, to whom, when, why, and the reviewer's action on returned items. Layout A is a letter of transmittal form with tick boxes, and layout B is an A4 memo.

`stamp.ReviewStamp` is a vector review stamp naming the firm, disposition, reviewer, role, date, submittal number and the revision it applies to. That revision may differ from the sheet's revision, which is how scenarios test that a stamp is only valid for the revision it names. Checkbox stamps list all five dispositions with one ticked, and single stamps print only the chosen wording. Every wording in `stamp.WORDINGS` parses back to its disposition with `Disposition.parse`.

## Degraded scans, phone photos and handwriting

`releasegate_synth.scans` turns a rendered PDF into the kinds of copies that arrive in practice, with the text layer removed:

| Variant | Output | What changes |
|---|---|---|
| `scan_pdf(..., ScanKind.FLATBED, ...)` | image-only PDF | resolution, skew, blur, Gaussian noise, speckle, JPEG loss |
| `scan_pdf(..., ScanKind.FAX, ...)` | image-only PDF | fax resolution, black and white, speckle |
| `photograph(...)` | JPEG | perspective and rotation on a desk, uneven light, blur, noise, JPEG loss |

Each variant comes in three severities. The generator label (`ScanLabel`) records the parameters and the expected outcome: `readable` for mild, `degraded` for moderate, and `needs_human` for severe, where no value read from the page should be trusted. Labels are generator output and are never visible to product code.

`releasegate_synth.handwriting` draws initials, dates, revisions and tick marks as seeded vector strokes in neat, messy or scribbled styles. A `ReviewStamp` with `handwriting` set is filled in by hand, so its reviewer, date, revision and (on checkbox stamps) the chosen disposition have no text layer.

## Authority, delegations, contracts and addenda

- `documents.authority.AuthorityMatrix` lists who may approve which package types, for which actions, up to which value and between which dates. `render_authority_xlsx` writes it as a workbook with fixed timestamps.
- `documents.authority.Delegation` hands a role's authority to another person for a stated scope and period. It renders as a signed letter (`render_delegation_pdf`) or an email (`render_delegation_eml`). `delegation_for_case` builds valid, expired (by default the day before the act), future-dated, out-of-scope and over-value delegations relative to the act they will be tested against.
- `documents.contract` renders contract excerpts with precedence, shop drawing, deviation and early-release clauses in two wordings, and addenda that change requirements. Clauses that follow FAR 52.236-21 cite it.
- `documents.office` writes deterministic office files: `normalize_zip` fixes zip timestamps in xlsx files, and `render_eml` writes RFC 5322 messages on `.example` addresses with an `X-Synthetic-Data: true` header and a synthetic footer.

## Quotes and emails

- `documents.quote.Quote` renders supplier quotations (layout A: form with a commercial terms table; layout B: A4 letter). Its `LeadTime` has a range, a clock basis (receipt of order, drawing approval, release to manufacture, or unstated) and a week type, each with three wordings, for example "38-44 calendar weeks ARO" or "Estimated 38 to 44 wks". Transit time can be stated or left silent.
- `documents.emails.build_thread` links messages into a thread with `Re:` subjects, `In-Reply-To` and `References` headers, quoted previous messages and attachments.
- `documents.scenario_emails` writes note closures (and notes discussed but not closed), early release authorizations with a scope and validity window, and emails that state a submittal return date, each in three wordings.

Every message parses with the standard library `email` package, uses `.example` addresses, and carries `X-Synthetic-Data: true`.

## Schedules

`releasegate_synth.schedule` models the slice of a master schedule the release window needs: activities with working-day durations, finish-to-start relationships with lags, a working calendar with holidays, and "finish on or before" constraints at each package's required-on-site (ROS) date. `package_schedule` builds a chain per long-lead package (submit, engineer review, release to manufacture, manufacture, ship, delivered to site, install) followed by commissioning and energization.

`compute_cpm` is the generator's own critical path calculation: a forward pass, then a backward pass that honours the ROS constraints, so total float goes negative when a lead time cannot meet its ROS date. `dated` turns working-day indexes into dates and times (work runs from 08:00 in two shifts; milestones sit at the end of the previous working day).

The same schedule exports in three formats, each carrying the generator's dates and float:

| Writer | Output | Notes |
|---|---|---|
| `documents.xer.render_xer` | Primavera P6 XER (cp1252) | calendars with shifts and holiday exceptions, project, scheduling options, WBS, activities, relationships; ROS as `CS_MEOB` constraints |
| `documents.msp.render_msp_xml` | Microsoft Project XML (MSPDI) | slack and lag in tenths of a minute; ROS as "finish no later than"; activity code in Text1 aliased "Activity ID" |
| `documents.pd_log.render_pd_log` | P&D log workbook | package log with float to ROS, activity sheet with predecessors, calendar sheet; title rows above each header |

Tests read the XER back with `xerparser` (a test-only dependency) and check every activity's float, dates and constraint against `compute_cpm`, including a Hypothesis property over random networks.

## Scenarios

A scenario file describes one package's history in YAML; a project file lists the scenarios and holds what they share. Render a project with:

```bash
uv run python -m releasegate_synth.scenario path/to/project.yaml \
  --documents <documents root> --labels <labels root>
```

`packages/synth/tests/scenarios/` has a worked example that uses every section.

**Project file** (`schema: releasegate-project/1`): the project code, the as-of date (the schedule data date), the time zone for email times, the contract (clause wordings and whether early release is allowed), the authority matrix entries, the site and factory calendars, and the list of package scenario files.

**Package scenario** (`schema: releasegate-scenario/1`):

| Section | What it describes |
|---|---|
| `package` | tag, type, short description, spec section, submittal number, vendor (index into the world's manufacturers), OFCI flag, attribute changes from the type's presets, price, and the schedule chain (ROS date and working-day durations) |
| `purchase_order` | number, layout, status, signer, and each revision's date, attribute changes and status |
| `submittals` | each revision with its attribute differences, deviations and transmittal, and an optional review: reviewer, date, disposition, stamp (style, wording, ink, the revision it names, handwriting), numbered comments with categories, and the return transmittal |
| `quote` | lead-time range, clock basis, week type and wording, transit time, terms |
| `threads` | email threads of note closures, early release authorizations, return-date claims and free messages, with attachments taken from the scenario's own documents |
| `delegations` | delegations built relative to the act they will be tested against (valid, expired, future-dated, out of scope, over value), as a letter, an email or both |
| `addenda` | requirement changes issued after the fact |
| `duplicates` | the same document uploaded again under another name |

People are named by party references, `<side>.<role>[.<n>]`, for example `engineer.engineer_of_record.2` or `contractor.document_controller`, so a scenario works with any generated world. Any document can come in several copies: `native`, or `flatbed-`, `fax-` or `photo-` with `mild`, `moderate` or `severe`.

Documents have ids that attachments and duplicates refer to: `po-rev<n>`, `transmittal-<rev>`, `submittal-<rev>`, `return-<rev>`, `comments-<rev>`, `quote`, `delegation-<reference>`, `delegation-<reference>-email`, `addendum-<n>` and `<thread>-<n>`, with revision letters in lower case.

**Output.** Documents go to `<documents root>/<PROJECT>/<TAG>/` and `<documents root>/<PROJECT>/project/`, with a `manifest.json` that lists file names, sizes and hashes only. Generator labels go to `<labels root>/<PROJECT>.json`; the two roots may not overlap. Each label gives a file's document type, package, copy kind, expected readability, the original of a duplicate, and the facts the document prints (`attribute.<key>` for package attributes, `note.<n>.category` for review comments, and so on). Labels never state a release decision; answer keys are written separately.
