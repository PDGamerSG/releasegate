# Expanding ReleaseGate

ReleaseGate is meant to keep growing after the Round 1 scope is built. This file explains how to expand it safely, and lists the ideas already worth building. The base product is in [`SPEC.md`](SPEC.md). The planned pull requests are in [`BACKLOG.md`](BACKLOG.md).

## When to expand

Start on these ideas only when one of the following is true:
- milestones M0–M9 are merged and Round 1 is submitted, or
- you are clearly ahead of the [time budget](BUILD_GUIDE.md#3-time-budget), the current milestone is fully merged, and its evaluation results are published.

Round 2 items (RG-101 to RG-122) come before these ideas, unless the owner says otherwise.

## How to take on an idea

1. **Write an ADR first.** Add `docs/decisions/NNNN-<idea>.md` using the template in [`decisions/README.md`](decisions/README.md). It states:
   - the problem
   - the customer and the decision the idea helps them make
   - the design
   - the accuracy risk
   - the evaluation cases needed
2. **Add backlog items.** Add one or more items to `BACKLOG.md`, from `RG-201` upward, in the usual format. Plan one pull request per reviewable step.
3. **Add evaluation cases before the feature.** Every expansion that makes or influences a decision needs dev-split cases first, and later held-out cases written by someone else.
4. **Put it behind a feature flag.** The flag stays off by default until the feature's evaluation results are published.
5. **Hold the safety line.** The false-ready count must not rise. An expansion that makes any verdict less safe is reverted, whatever else it adds.

You may add ideas of your own to the table below. Give each one its value, its risk, and the evaluation cases it needs.

## Ideas

Ranked roughly by value to a Kaya buyer, highest first. "Size" is a rough count of pull requests.

| ID | Idea | Why it matters | Accuracy risk and how to control it | Evaluation needed | Size |
|---|---|---|---|---|---|
| E-01 | **Specialist interoperability.** Accept outputs from other Track 03 specialists (spec compliance, bid leveling) as evidence. | Amber can chain agents. A compliance failure from another agent blocks release here. | Foreign outputs may lack citations. Accept them only with citations, and otherwise treat them as `unresolved`. | Cases with valid and invalid foreign envelopes | 3 |
| E-02 | **Change-order impact simulator.** "What happens if we issue PO Rev 4 with these changes?" | Buyers see before issuing a change that it will force re-approval and cost N days. | It is a simulation and must be labeled as one. It reuses the rules, so there is no new decision logic. | Paired real and simulated revision cases | 3 |
| E-03 | **Submittal package completeness check.** Before a submittal goes out, check that it contains every sheet and data item the spec requires. | Fewer revise-and-resubmit cycles, so earlier release | Spec reading is harder than PO reading. Abstain on any requirement that is not clearly stated. | Specs with explicit requirement lists, plus missing-sheet cases | 4 |
| E-04 | **Factory slot tracker.** Record the factory slot or production week a supplier offers, and the date it is held until. | Release windows become concrete: "slot held until 18 Dec". | It depends on supplier statements. Cite them, and expire stale ones. | Expired and conflicting slot confirmations | 3 |
| E-05 | **Lead-time intelligence.** Learn typical lead-time ranges per equipment type from the project's own past quotes. Taken as RG-208. | Catches quotes that are far off the norm, and fills planning gaps with an `assumption`. | It can look like advice. Always label it as historical, show the sample size, and never override a quote. | Calibration of ranges against held-out quotes | 3 |
| E-06 | **Approval cycle-time forecasting.** Predict when the EOR is likely to return a submittal, from past turnaround times. | Release windows can include realistic review time. | Small samples mislead. Show intervals and sample size, and abstain under N=5. | Back-tests on synthetic history | 3 |
| E-07 | **Learning from resolutions.** Use human resolutions in the review queue to improve extraction prompts and calibration. | The product improves with use, which is good for the Round 2 improvement story. | Risk of overfitting. Feed only the dev and calibration splits, and never the held-out split. | Before and after calibration curves | 3 |
| E-08 | **OFCI owner portal.** A restricted view where the owner's representative sees and approves owner-side items. | It removes the slowest hand-off on owner-furnished equipment. | Approvals are recorded as evidence. The decision is still made by the rules. | Owner approval and delegation cases | 3 |
| E-09 | **Supplier portal.** Suppliers upload quotes, revised drawings and slot confirmations directly. | Faster evidence, with less email searching | The upload is untrusted input. It goes through the same ingestion and grounding, with injection defense. | Red-team uploads | 4 |
| E-10 | **Executive briefing.** An email-ready weekly summary of portfolio release risk. Taken as RG-205. | Project leaders get the release picture in two minutes. | Status and scope come from a readiness verdict. Any deadline comes from a cited release-window run. | A check that each package and date traces to its run | 1 |
| E-11 | **Voice briefing.** A spoken daily summary for superintendents, matching Kaya's voice agent. | Field users get updates hands-free. | Text-to-speech of the executive briefing only, with no new claims | Same as E-10 | 2 |
| E-12 | **Calendar export.** An ICS feed of release deadlines and approval due dates. Taken as RG-203. | Deadlines appear in the tools people already use. | Derived from verdicts, and updated on invalidation | ICS validation, and an update after re-runs | 1 |
| E-13 | **Contract clause library.** Retrieval over contract clauses, so rules can cite the exact clause that applies. | Stronger citations for precedence and early-release rules | Retrieval can miss. A clause that cannot be found gives `unresolved`, never "no clause". | Clause retrieval precision and recall | 3 |
| E-14 | **Multi-language documents.** Support quotes and drawings in other languages from overseas factories. | Many long-lead factories are abroad. | OCR and translation errors. Ground the values in the original language text. | Translated variants of existing cases | 3 |
| E-15 | **More schedule formats.** Asta Powerproject, and Primavera Cloud through its API. | It meets more customers' tools. | Parser correctness. Test round trips against the existing importers. | Same network in every format | 2 |
| E-16 | **Delivery and storage hand-off.** After release, track factory test, shipping and storage readiness, linking to Kaya's last-mile products. | It covers the next step in the equipment's journey. | It is a new decision domain, so it needs its own rules and evaluation set. | A new case set | 6 |
| E-17 | **Fault-current sanity check.** Compare the specified kAIC and SCCR against the available fault current stated in project documents. | Catches unsafe configurations before release | It is an engineering judgment. Flag discrepancies for the EOR only, and never block on it automatically. | Cases with stated fault current values | 3 |
| E-18 | **Mobile review queue.** A progressive web app for approving and resolving items on site. | Engineers clear blockers from the field. | UI only, with the same API and rules | End-to-end tests at phone width | 2 |
| E-19 | **Tenant data residency.** Choose the storage and model region for each organization. | Needed by enterprise customers | Configuration only. Test that data never leaves the chosen region. | Residency tests | 2 |
| E-21 | **Hand-offs in Indian languages.** Show the reason, the evidence needed and the draft question of a hand-off in Hindi, Tamil and eight more languages through Sarvam. Taken as RG-201. | Site and factory staff who must act read their own language faster and with fewer misreadings. | Machine translation can change numbers and tags. Keep the English as the record, never translate quotes, and check in code that every number, date and tag survives. | Value-survival tests, and a native speaker review of sample hand-offs | 1 |
| E-22 | **Vendor delivery-risk scorecard.** For each vendor, count the PO revisions reissued, held, cancelled or unsigned, and the review comments and submittals on its packages, from the evidence graph. Taken as RG-202. | A buyer sees which supplier keeps reissuing or stalling, across every project it supplies. | A score would be a prediction with no answer key. Show counts only, each with the documents it rests on, and say that a zero means none on file. | Counting tests on hand-built and synthetic graphs, and a check that Neo4j and the in-memory count agree | 1 |
| E-23 | **Cited revision comparison.** Compare the latest and controlling records from two package runs. Taken as RG-204. | A buyer sees which evidence changed and which record is still missing. | Compare cited observations from the existing runs. Leave ambiguous fields unknown. | Critical PO change, repeat run, ambiguous signature, invalid scope | 1 |
| E-24 | **Release evidence packet.** Export one verdict with a printable evidence index. Taken as RG-206. | A reviewer can trace the decision to the exact file versions, rule outcomes and missing evidence. | Preserve the original verdict and mark freshness unverified unless a newer related result is supplied. | Original verdict preserved, document versions distinct, stale mark and scope checks | 1 |
| E-20 | **Public benchmark release.** Publish the synthetic dataset and evaluation harness as an open benchmark for release-readiness agents. | It builds credibility and lets judges reproduce the results. | Labels must stay correct. Publish the freeze hashes. | Reproducibility check from a clean clone | 2 |

## Ideas that were considered and rejected

Keep this list, so the same ideas are not proposed again without new reasons:
- **Automatic sending of release letters or emails.** Rejected. The brief requires human control, and a wrong release is the most expensive error. Drafts only (RG-101).
- **Having a model make the final release decision.** Rejected. Code decides, and models read.
- **Full drawing reconstruction from single-line diagrams.** Rejected for this product. Reviews scored it far below the release-readiness scope. See [`../research/sol_review_oneline.md`](../research/sol_review_oneline.md).
