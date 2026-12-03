# releasegate-synth

Generates the **synthetic** projects, documents and generator labels used to develop and evaluate ReleaseGate. Every vendor, person, project and document it creates is fictional and marked synthetic.

Product code (`packages/core`, `docai`, `rules`, `schedule`, `connectors` and `apps/*`) must never import this package or read the labels it writes. A test in the repository root enforces that.
