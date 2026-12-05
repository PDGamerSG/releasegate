# 0010 · Cited revision comparison

- Status: Accepted
- Date: 2026-12-05
- Backlog item: RG-204

## Context

Buyers can see the controlling records for a package at one point in time. Comparing two runs should show which document revision or extracted value changed and which missing records still need a person. [The feasibility check](../../research/releasegate_feature_priorities_2026-12-05.md#first-independent-build) found the citations needed for this in existing specialist outputs.

## Decision

Compare two `resolve_controlling_records` envelopes for the same project and package at distinct times. Order by `as_of`. Show cited changes to the latest and controlling PO and the latest and reviewed submittal. Also show differences in grounded attribute values on the controlling PO and reviewed submittal. Treat an absent or ambiguous observation as unknown. Carry forward each run's status, findings and hand-offs. Match records by document hash and cited revision so an identical copy does not look like a new revision.

Serve the same deterministic view through `POST /v1/revision-comparison` and the read-only MCP tool `compare_revisions`. The input envelope stays at `releasegate/1.0`. Use `RG_REVISION_COMPARISON_ENABLED=true` to enable the preview in each service. The flag defaults to off during evaluation.

## Consequences

The comparison requires two existing results, and requires neither storage nor model calls. It reports observed value differences, including formatting differences, without assigning their release criticality. Calculation of a new verdict or date and automatic invalidation belong to the readiness, scheduling and change-watcher work.

## Evaluation

Use development cases with a new PO revision, an unchanged document hash, an unresolved chain and missing fields. Check citations against the two source files. Reject different packages, mismatched inner scope or malformed results, and snapshots that cannot be ordered. Verify the REST and MCP entry points and the default-off behavior.
