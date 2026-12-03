# releasegate-rules

The decision engine. It resolves controlling records, matches configuration, checks approver authority, tracks review notes, and evaluates rules R1 to R10 against a project policy to produce a `ready`, `ready_partial`, `blocked` or `needs_human` verdict with a proof trace.

All logic here is deterministic and tested. No language model is called.
