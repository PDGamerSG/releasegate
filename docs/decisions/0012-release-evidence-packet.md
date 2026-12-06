# 0012 · Release evidence packet

- Status: Accepted
- Date: 2026-12-05
- Backlog item: RG-206

## Context

A reviewer needs a single record of what a release decision rested on, including the exact document versions and the evidence still needed. A verdict envelope already preserves the decision and its citations. Stored verdict and replay endpoints are still pending.

## Decision

Build a portable JSON index and printable HTML from one supplied readiness verdict. Preserve the original envelope and its canonical SHA-256 digest. Group citations by document ID and full hash, preserving the run, rule, location and quote for each reference. Include a controlling-record result only when its scope and time match the verdict. Keep policy and assumption citations labeled in the original findings.

A later readiness verdict for the same package may accompany the export. Mark the earlier packet as superseded by that supplied run. Otherwise report freshness as unverified. A digest can check the serialized envelope against the packet, and official freshness and replay depend on stored verdict records.

Serve the packet through `POST /v1/release-evidence`, the printable view at `/v1/release-evidence/print`, and MCP `release_evidence_packet`. The preview defaults to off. Enable it with `RG_RELEASE_EVIDENCE_ENABLED=true`.

## Evaluation

Check that a synthetic blocked verdict retains its status, open hand-off and document evidence, and that two files with the same document ID but different hashes stay distinct. Check the envelope digest and an explicitly superseded run. Reject mismatched scope and dates. Verify the printable view escapes source text.
