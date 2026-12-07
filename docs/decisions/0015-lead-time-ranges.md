# 0015 · Lead-time ranges from past quotes, as cited order statistics

- **Status** Accepted
- **Date** 2026-12-08
- **Backlog item** RG-208

## Context

The Track 03 brief lists lead-time prediction among the specialists. ReleaseGate already reads each supplier quote: the lead-time range, the event that starts the clock, the kind of week, each with its page and box. Until now it used a quote only for its own package's release window. Two questions went unanswered:

- Before a package has a quote, how long do suppliers quote for this kind of equipment?
- When a quote arrives, is it short against the quotes already on file?

EXPANSION lists this as E-05 and names the risk: it can look like advice. It asks that the answer be labeled as historical, show the sample size and never override a quote.

## Decision

Add a specialist, `estimate_lead_time`, as deterministic code in `releasegate_schedule.lead_time`. It reads package records that `ingest_documents` returned and calls no model. It is served as an MCP tool, at `POST /v1/lead-time`, and from the command line (`python -m releasegate_worker lead-times`).

**What is pooled.**
- One quote counts per package: its only quote, or the latest when several differ, as the release window chooses. Quotes dated after `as_of` are left out.
- Quotes are pooled only when they share the equipment type, the event that starts the clock, and the kind of week. Thirty working weeks after receipt of order and thirty calendar weeks from release are different promises.
- A quote that does not state its basis, states it ambiguously, gives no longest lead time or belongs to a package with no equipment type is listed in `skipped` with the reason and its citations. No policy default is applied here. A default is acceptable for one package's window, where it is labeled an assumption, but it would hide a mixed basis inside a range.

**What a range says.** Five points, each a value that one of the pooled quotes prints, with that quote's citation:

| Point | Meaning |
|---|---|
| `shortest` | The shortest lead time any quote offers |
| `typical_low`, `typical_high` | The middle quote's shortest and longest lead times (nearest-rank median) |
| `plan_for` | The longest lead time at the nearest-rank 90th percentile |
| `longest` | The longest lead time any quote states |

Nearest rank picks an observed value, so nothing is averaged or interpolated, and a reader can open the page behind each number.

**When it abstains.** Fewer than five quotes on one basis give `needs_human`: the quotes are listed, no point is given, and the hand-off asks the procurement manager for the number of quotes still missing. Five matches the floor EXPANSION sets for small samples.

**A package's own quote.** With `target`, that package's quote is left out of every range and compared with the others on its basis. When at least nine in ten of them state a longer longest lead time, the result is `shorter_than_history` with a hand-off to the buyer, who asks the supplier to confirm the lead time and what makes it achievable. The comparison is advice. The release window is still computed from the package's own quote.

**Confidence.** It is computed from the evidence: the lowest reading confidence of the values used, times the factor of the least certain extraction method (the factors readiness uses), times `(n - 1) / (n + 1)` for `n` quotes. That last factor is a lower bound, for any distribution, on the chance that one more quote from the same population falls between the shortest and the longest: a new quote sets a new minimum with probability `1 / (n + 1)` and a new maximum with the same probability. The product is rounded down to two decimals. The bound holds when a new quote is as likely as any past one to be the shortest or the longest. Quotes from a project unlike the past ones break that, which is why the back-test below holds out whole projects.

**Not an envelope.** Like the release calendar ([ADR 0009](0009-release-calendar.md)), the result is a view over records the specialists returned, and `ToolName` stays closed at the ten tools of SPEC §5. A new tool name would change the `releasegate/1.0` envelope schema. Each range still carries its status, citations, confidence with its basis, and a hand-off when a person must act. The JSON Schemas are `lead_time_request` and `lead_time_result`.

## Options considered

- **A model's estimate.** Rejected. The model reads, the code decides. A model cannot cite a number it made up.
- **Mean and standard deviation.** Rejected. An average of 36.4 weeks is printed in no quote, and a handful of quotes does not support a distribution.
- **Interpolated percentiles.** Rejected for the same reason: the value may be printed nowhere.
- **Convert every quote to calendar weeks from release.** Rejected. Converting working weeks needs a factory calendar, and converting a clock basis needs dates the quote does not give. The window does both for one package with that package's dates. A range has no such dates.
- **A new `ToolName` and a full envelope.** Rejected for Round 1, as above.
- **Read the quotes from the evidence graph.** Left for later. The graph does not hold lead-time values today.

## Consequences

- A range is history, not a promise. The result says so in `method`, shows the sample size, the number of suppliers and the projects, and lists every quote.
- Small samples are common. On the six synthetic projects, 7 of 12 bases have fewer than five quotes and give no number.
- The ranges are only as good as the quote reader. A quote whose basis the reader cannot find is skipped, which lowers the sample but never bends a range.
- The request carries whole package records, which is large for many packages. The command-line form reads folders instead.

## Evaluation

- Unit tests cover the range, the citations, the abstention, pooling by basis, each skip reason, quote selection, confidence, the comparison and the refused inputs. Property tests check that the five points are ordered, are printed values and do not depend on input order, and that adding a quote never lowers confidence.
- On the six synthetic projects (56 packages, read from their PDFs with no hand edits, 8 December 2026): five ranges, seven bases with too few quotes, and five quotes skipped (four with ambiguous wording, one package with no quote).

| Equipment, calendar weeks from release | Quotes | Suppliers | Projects | Shortest | Typical | Plan for | Longest | Confidence |
|---|---|---|---|---|---|---|---|---|
| Switchgear | 12 | 6 | 6 | 24 | 30 to 36 | 44 | 52 | 0.84 |
| UPS | 9 | 6 | 5 | 22 | 28 to 34 | 40 | 40 | 0.80 |
| Generator | 7 | 6 | 5 | 24 | 34 to 38 | 56 | 56 | 0.75 |
| Switchboard | 7 | 4 | 4 | 26 | 28 to 34 | 42 | 42 | 0.75 |
| Transformer | 7 | 5 | 3 | 26 | 30 to 34 | 40 | 40 | 0.75 |

- With Alpha's SWGR-A as the target, its quote of 38 to 44 weeks is compared with the 11 other switchgear quotes: `within_history`, and 1 of the 11 states a longer longest lead time.
- These quotes are synthetic. The table shows that the specialist runs on documents, not what real suppliers quote.
- The six projects include Zeta, whose release decisions are the held-out split. The run reads Zeta's quotes as the evidence graph does, uses no answer key, and scores no decision. The five-quote floor and the nine-in-ten share were fixed before the first run, and no constant was set from these results.

**Back-test.** `back_test` holds each project out in turn, builds the range from the quotes of the other projects, and checks every held-out quote against it. Holding out one quote at a time would prove nothing: a range built from the others in the same project already contains quotes written the same way. A quote is not tested when the other projects hold fewer than five quotes on its basis. On the same six projects (`python -m releasegate_worker lead-times data/synthetic --as-of 2026-12-07 --back-test`):

| Equipment | Quotes tested | Inside shortest to longest | At or under plan-for | Floor the method states | Not tested |
|---|---|---|---|---|---|
| Switchgear | 12 | 8 | 10 | 0.81 | 0 |
| UPS | 9 | 7 | 8 | 0.74 | 0 |
| Generator | 7 | 5 | 6 | 0.68 | 0 |
| Switchboard | 7 | 5 | 5 | 0.67 | 0 |
| Transformer | 1 | 1 | 1 | 0.71 | 6 |
| All | 36 | 26 (0.72) | 30 (0.83) | | 6 |

- The floor is `(m - 1) / (m + 1)` for the `m` quotes the other projects hold, averaged over the held-out quotes. The floors add up to 26.5 of the 36 quotes, and 26 were inside. UPS, generator and switchboard are above their floor. Switchgear is below it: 8 of 12 against 0.81.
- Thirty-six quotes can neither confirm nor refute the floor. The result is recorded as measured, and the confidence formula was not changed after seeing it.
- Limit: quotes from one project are not independent of each other, and the six projects come from one generator. Counting projects in place of quotes would state a lower, safer floor (0.50 for the transformer range, from three projects). That change needs more projects than six to check, and is left open.
