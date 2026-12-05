# 0011 · Weekly executive release brief

- Status: Accepted
- Date: 2026-12-05
- Backlog item: RG-205

## Context

A project leader needs one short weekly summary of release risks, owners and due dates. The inputs already exist as readiness and release-window envelopes. The feature can be tested with synthetic snapshots while the live readiness service is being built.

## Decision

Use the newest readiness verdict and optional release window for each project and package. Each included package needs a readiness verdict. Different runs for the same package, tool and timestamp are ambiguous and cause an input error. Preserve the verdict's status, summary, findings and hand-offs. Use the existing calendar view for cited latest release dates. The briefing covers the seven calendar days from the newest selected run in UTC and reports both overdue and upcoming actions. An absent or uncited window leaves the date unknown.

The REST API returns JSON at `POST /v1/executive-brief` and email-ready plain text at `/v1/executive-brief/text`. The read-only MCP tool `executive_brief` returns the same structured brief. Set `RG_EXECUTIVE_BRIEF_ENABLED=true` to enable the preview during evaluation.

## Consequences

The brief is built in memory from the supplied run snapshots. Each package and deadline names its own source run. The plain-text version can be pasted into an email by a person. It makes no model calls and sends no messages. A portal, scheduled dispatch and independent interpretation of portfolio priorities are outside this slice.

## Evaluation

Verify the brief against a synthetic blocked case, the original hand-off and a separately cited window. Test a superseded verdict, a missing deadline, conflicting runs and the week boundary. Check that the plain-text version contains each source run and that the feature is off by default.
