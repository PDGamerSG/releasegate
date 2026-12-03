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
