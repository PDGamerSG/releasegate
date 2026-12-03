# releasegate-synth

Generates the **synthetic** projects, documents and generator labels used to develop and evaluate ReleaseGate. Every vendor, person, project and document it creates is fictional and marked synthetic.

Product code (`packages/core`, `docai`, `rules`, `schedule`, `connectors` and `apps/*`) must never import this package or read the labels it writes. A test in the repository root enforces that.

## The synthetic world

`releasegate_synth.world.generate_world(seed)` builds the fictional organizations, people and projects every synthetic document draws on:

- eight manufacturers, each with two sales engineers;
- for each of the projects Alpha, Beta and Gamma, an owner (two owner's representatives and a project manager), a general contractor (buyer, procurement manager, project manager, project engineer, contracts manager, document controller and scheduler) and an engineering firm (two engineers of record and a project engineer).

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
