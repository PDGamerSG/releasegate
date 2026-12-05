# ReleaseGate feature priorities for Round 1 and beyond

5 December 2026, IST. This is a bounded review of the current repository, the public Kaya challenge and product pages, and workflow documentation from Procore and Autodesk. The ranking is a product and engineering judgment. No buyer interviews or outcome data were collected.

## What to build first

**Complete one judge-run release decision and publish an independent evaluation.** The demo should start with an unfamiliar public or synthetic package and finish with a cited decision, the next action and its owner, plus measured time and cost. Route the same result through MCP and REST. The first evaluation should publish false-ready count, decision accuracy, coverage, citation accuracy, release-date error, and measured latency and cost. Keep the document and decision-engine lanes on this work. [Official Kaya challenge, Track 03 and judging criteria](https://kaya-ai-grand-challenge.devpost.com/)

On `main` at `6f72fd4`, ReleaseGate has 15 deployed MCP tools, a graph, vendor scorecard, drafts, translation and a calendar. Tools 2–5 accept a `PackageRecords` snapshot. The web app uses labeled preview envelopes for verdicts, and Render's extraction settings use replay mode. The judge sandbox (RG-076), readiness service (RG-055) and evaluation runner and reports (RG-082–086) are open in the backlog. The main tree has key-authoring and freeze tooling and a freeze manifest, with zero committed answer-key JSON files. PRs #56 and #57 were still drafts and GitHub reported both as conflicting with `main` when checked. [Progress log](../docs/PROGRESS.md) · [Backlog](../docs/BACKLOG.md) · [Evaluation protocol](../eval/README.md) · [Submittal extraction PR](https://github.com/PDGamerSG/releasegate/pull/56) · [Rules PR](https://github.com/PDGamerSG/releasegate/pull/57)

For Round 1, rehearse with a fresh synthetic dev case without using generator labels as input. Show one critical change, one ambiguous input that produces a hand-off, and what happens when corrected evidence arrives. Run and publish the held-out evaluation once the readiness path and independently authored keys are ready. Report replay and live results separately. Keep Zeta sealed and publish the first run with its misses. [Evaluation protocol](../eval/README.md)

## Ranked additions

| Rank | Addition | First useful slice | Acceptance and dependencies |
|---|---|---|---|
| 1 | **Cited revision comparison** | Show what changed between two runs for the same package. Start with the controlling PO, reviewed submittal, and the release-critical attributes already surfaced by tools 2 and 3. Add an explanation of what a new document does to the decision and dates as the real readiness and schedule outputs become available. | The first slice can run read-only from existing envelopes. Both sides link to the exact source. Reject mismatched project or package inputs and surface ambiguous runs. Test a critical change, an editorial change, and an unreadable or duplicate revision. Build automatic invalidation and re-runs under RG-103–105. |
| 2 | **Project-specific submittal response mapping** | Let the project policy explicitly map customer response codes and stamp wording to review dispositions, with the original wording visible. A buyer can see why a custom response permits or blocks review under that project policy. | Extend the existing policy and disposition path in the decision-engine lane. An unmapped label, conflicting mapping or unclear stamp must produce `needs_human`. Test the same label under two policies, an ambiguous scan, and an approval bound to an older revision. Run on dev before any rules or extraction merge. |
| 3 | **Release evidence packet** | Export a single run as an evidence index with verdict and scope, controlling document hashes and revisions, rule citations, hand-offs, and run and policy identifiers when available. Start with JSON and a printable view. | Every included source traces to the input run. Historical exports show their as-of time, and a known superseded run is marked stale. Pending or partial evidence stays visible. Reuse the existing drafts separately for communications. Readiness and replay are needed before shipping this as a live decision record. |
| 4 | **Supplier-confirmed factory slot** (E-04) | Show a written supplier reservation with its package scope and expiry beside the computed release window. Surface the earlier action deadline when both dates are evidenced. | Keep slot status and fabrication eligibility separate. Test expiry, conflicting confirmations, changed scope, and a reservation without a usable date. Requires grounded quote or email extraction and the release-window service. [Kaya procurement](https://usekaya.ai/products/procurement) |
| 5 | **Executive briefing** (E-10) | Produce a weekly page from existing envelopes with open blockers, days left, named roles and source links. | A small independent feature after revision comparison. No model call or new ranking logic. Each line traces to a source run and preview data carries a visible label. Keep mobile review and `.docx` draft export behind this until people are using the live workflow. [Expansion candidates](../docs/EXPANSION.md) |

## First independent build

Build the **read-only revision comparison** if the document and rules lanes have capacity to continue independently. For the first release, accept two explicit `resolve_controlling_records` envelopes for the same project and package, identify the older and newer `as_of` values, and show the cited revision changes. Use `match_configuration` results for criticality when a compatible result is supplied. Show missing inputs as unknown. Keep the comparison deterministic and keep the `releasegate/1.0` envelope contract. A comparison between source snapshots supplies no new fabrication decision, and date movement requires both cited window results.

**Feasibility check.** The existing PO extractor read the actual synthetic SWGR-A PO PDFs. I submitted the extracted records to `resolve_controlling_records` via the in-memory MCP client with cutoffs of 10 August and 19 October 2026. The controlling PO moved from Rev 2 to Rev 3. The parsed main-bus ratings were `3200 A` and `4000 A`, each grounded on page 1 of its PDF. Both calls returned `needs_human` because this test supplied only POs. This confirms the current tools supply data for a cited before-and-after view. It does not validate a complete release verdict or a change in the release deadline. [MCP fixture](../apps/mcp/tests/conftest.py) · [Controlling-record tool](../packages/rules/src/releasegate_rules/controlling.py)

## Evidence behind the ranking

| Primary source and location | Observed capability or expectation | What it suggests for ReleaseGate |
|---|---|---|
| [Kaya challenge](https://kaya-ai-grand-challenge.devpost.com/), Track 03, What Every Entry Must Do and Judging Criteria | Chained procurement specialists, MCP access, structured results, sources, confidence, hand-offs, simple setup and per-run model/cost/time reporting. | A reproducible, scored procurement decision is the strongest near-term improvement. The public criteria I reviewed do not show numeric weights. |
| [Kaya procurement](https://usekaya.ai/products/procurement), Data Center use case | Kaya describes tracking long-lead equipment and vendor commitments. | Slot-confirmation evidence and revision-driven changes fit the workflow. Public product copy leaves open how Kaya handles revision-specific fabrication eligibility. |
| [Autodesk Evaluation Agent](https://help.autodesk.com/cloudhelp/ENU/Build-Submittals/files/work-submittals/Submittal_AI_Evaluation.html), How it works and Read the results | Autodesk documents requirement-level spec checks with paired source pages and a human workflow decision. | Generic cited spec checking is already available. Connect the result to the controlling PO, reviewed revision, authority and release window. |
| [Autodesk Compare Sheets](https://help.autodesk.com/cloudhelp/ENU/Build-Sheets/files/Compare_Sheets.html), View Sheet Comparison, and [Procore scheduling](https://en-ca.support.procore.com/products/online/user-guide/project-level/submittals/tutorials/set-up-submittal-schedule-calculations), Steps | Autodesk shows drawing version differences. Procore calculates milestones from entered dates and durations. | A useful comparison tells a buyer which evidence changed and whether the already-computed schedule outputs changed. These documents establish examples of existing functionality and leave the broader market unassessed. |
| [Procore response customization](https://support.procore.com/faq/how-do-i-customize-submittal-responses), Examples | Admins can configure wording to suit contracts, stamps or abbreviations. | Explicit agreement on project terminology is a safer path to unseen inputs than globally expanding synonym matching. |
| [Autodesk submittal exports](https://help.autodesk.com/cloudhelp/ENG/Build-Submittals/files/work-submittals/Export_Submittals.html), Single and Multiple Submittal Export | Users can export submittal details, references and attachments. | A ReleaseGate export should explain one specific fabrication decision and let a reviewer trace the governing evidence. |

## Search log

Public web search, 5 December 2026 IST. The source links above are the pages opened and used. The official rules page and Atlas equipment explorer were also opened. Neither established the rubric percentages or a documented fabrication-eligibility workflow. Speculative search results and vendor marketing statistics were excluded from the ranking.

```text
Kaya AI Grand Challenge edition 2 2026 Vertical Agents Track 03 Accuracy 40 judging Amber Kaya AI
site:usekaya.ai Amber Kaya procurement approvals lead times manufacturing Atlas project changes
site:support.procore.com submittal revisions compare superseded approved as noted procurement long lead
site:help.autodesk.com construction cloud submittals revision responses revise resubmit status compare versions submittal
site:usekaya.ai products atlas material delivery approved submittals fabrication lead time critical path
site:support.procore.com create submittal schedule required on site lead time planned return date calculated
site:help.autodesk.com review compare versions sheets drawings Autodesk Build compare versions highlight
site:acquisition.gov 52.236-21 shop drawings variations approval work before approval
site:usekaya.ai "release" manufacturers Atlas fabrication procurement
site:oracle.com primavera risk pre fabrication long lead procurement thresholds project schedule procurement
site:help.autodesk.com construction approvals report export review report audit trail submittal report PDF official
```
