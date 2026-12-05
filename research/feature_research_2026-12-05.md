# Feature research: Edition 1, Kaya's product and gaps against the brief

- **Date:** 5 December 2026 (IST), the day before the Round 1 deadline
- **Question:** what else should ReleaseGate add, judged against the Edition 2 brief and against what won Edition 1?
- **Method:** web search (standard and extended), the official brief in [`challenge_brief.md`](challenge_brief.md), and the repository's own backlog. Every claim below names its source. Where a source could not be read, this note says so.

## 1. Edition 1 winners: not verifiable

Edition 1 was the **Kaya AI India Hackathon 2026**, run with IIT Bombay's Web and Coding Club:
- It ran online from 10 June to 13 July 2026, and the Devpost page lists 1,455 participants and ₹3,50,000 in prizes ([Devpost overview](https://kaya-ai-iit-hackathon-2026.devpost.com/)).
- It had a proposal round, a live demo round, and a final for the top 10 in Bengaluru on 14 August 2026 ([Internshala listing](https://internshala.com/competitions/wncc-x-kaya-ai-iit-india-hackathon/), [Devpost resources](https://kaya-ai-iit-hackathon-2026.devpost.com/resources)).
- Its tracks were Physical AI, Supply Chain (material tracking, delay prediction, routing, forecasting) and Procurement (vendor intelligence, contract analysis, bidding, invoices).

Devpost portfolio pages mark the event "Winners announced", but **the winning projects could not be identified**:
- The project gallery sits behind a Cloudflare bot check, which this research did not try to get past.
- Automated fetches of the gallery, the overview and the updates page returned HTTP 403.
- No announcement from Kaya or WnCC was found in search results.

**To close this gap, a team member can open the gallery in a normal browser and add the winners here.**

Edition 1 entries that search does surface are listed below. None of their pages says it won.

| Entry | What it does, per its own page |
|---|---|
| [NirmanAI](https://devpost.com/software/nirmanai) | Supply-chain copilot that predicts delivery risk and estimates real material consumption |
| [DRISHTI](https://devpost.com/software/drishti-o9j01g) | Site ledger through smart glasses (Physical AI track) |
| [Rekon](https://devpost.com/software/rekon) | Verifies materials before payment |
| [ProcureMind](https://devpost.com/software/procuremind-siymg9) | Flags missing scope, contract deviations, pricing inconsistencies and compliance gaps |
| [ConstructProcure AI](https://devpost.com/software/mercatoai) | Voice requisitions, document upload, vendor recommendations and PO generation |

**Why this matters.** The brief says the Kaya team and the Edition 1 winners test each entry on their own realistic examples. Edition 1 rewarded delivery-risk prediction, scope and deviation checks, and verifying records against each other. Those judges will look for the same things in a release decision: checks that link records and catch mismatches, run on their own documents.

## 2. What Kaya's own product emphasises

Trade and press coverage describes Amber and the Kaya platform as follows. These descriptions come from directory and press sources, not product documentation.

- It flags risk across fabrication, shipping and submittal-approval dependencies, and updates project timelines when submittals, bids or deliveries change ([datadrivenaec profile](https://datadrivenaec.com/tools/kaya-ai), [ENR](https://www.enr.com/articles/61022-kaya-brings-ai-to-construction-supply-chains-procurement)).
- It alerts users by text with a new submittal approval date when lead times change ([ENR](https://www.enr.com/articles/61022-kaya-brings-ai-to-construction-supply-chains-procurement)).
- Its scope covers RFP drafting, bid leveling, OFCI equipment tracking and last-mile delivery scheduling ([datadrivenaec profile](https://datadrivenaec.com/tools/kaya-ai)).
- It focuses on data centers and mission-critical projects ([PR Newswire](https://www.prnewswire.com/news-releases/kaya-ai-launches-with-5-3m-pre-seed-to-transform-data-center-and-mission-critical-project-supply-chains-with-ai-302356728.html)).

ReleaseGate already sits on Kaya's critical path: release to manufacture is the step that triggers fabrication. The closest product signal it does not yet use is **"when something changes, say what the change does to the dates"**.

## 3. The brief, line by line, against ReleaseGate today

| Brief requirement or "go deeper" item | State on `main`, 5 Dec |
|---|---|
| Runs as an MCP server Amber can call | **Missing.** `apps/mcp` is an empty package. This is a hard requirement for every entry. |
| Structured output, sources, confidence, human hand-off | Met by tools 2 to 5 (`releasegate/1.0` envelopes). The decision tool (6) waits on rules R1 to R10. |
| Works on inputs it has never seen | The PO extractor and the classifier are merged. Ingestion (RG-043), quotes (RG-040) and the rules are open. |
| Name the models, cost and response time | Planned in the envelope's `model_usage`. No published run yet. |
| Forecasting: honest ranges | The release window uses quote ranges (preview data). There is no learned lead-time range. |
| Linking records | The evidence graph links documents, purchase order revisions, vendors and email (#61). |
| Long-running plans and memory | `watch_changes` is in the Round 2 plan. |
| Document understanding beyond OCR | Purchase orders, submittals (#56 open) and stamps are done. Scans are partial. |
| Multimodal | Not in scope for Track 03. |

## 4. Candidate features, ranked

Value is customer value and judging weight. Risk is accuracy risk. The size is in pull requests.

| Rank | Feature | Why it scores | Accuracy control | Depends on | Size |
|---|---|---|---|---|---|
| 1 | **MCP server with the specialists that exist now** (RG-065, started early): tools 2 to 5, the evidence graph and hand-off translation, over stdio and streamable HTTP | It is a hard requirement, and without it judges cannot call the agent at all | Tools return the same envelopes the tests already check | Nothing new. Tools 1 and 6 to 8 register as they land. | 1 |
| 2 | Judge sandbox (RG-076): upload your own PO and submittal and get a live verdict | Judges test with their own documents | Same pipeline as the evaluation. Unknown layouts give `needs_human`. | RG-043, RG-055 | 2 |
| 3 | Published evaluation run (RG-082 to RG-086) | Accuracy is 40% of the score, and the numbers prove it | Frozen keys, sealed held-out split | Rules engine | 3 |
| 4 | `draft_actions`: release letter, resubmittal request and EOR approval request, drafted from a verdict and never sent | It produces "an output someone on a job site would act on tomorrow" | Templates fill only cited values. Every sentence links to its finding. | Verdicts (preview data now) | 1 |
| 5 | Change impact: a new document or revision reopens the verdicts that cited it, and shows the date effect | It mirrors Kaya's "alert when lead times change" | Graph reach from the changed document, with the dates recomputed by code | RG-064, graph | 2 |
| 6 | Lead-time ranges from past quotes (P10 to P90 by equipment class) | The brief asks for honest ranges, not single guesses | Ranges only, with every quote cited. Too few quotes gives `needs_human`. | RG-040 quote extractor | 2 |
| 7 | Vendor delivery-risk scorecard from the graph: revision churn, holds and cross-project exposure | Edition 1 rewarded delivery-risk work | Counts and cited documents only. No predicted score. | Graph (done) | 1 |
| 8 | Calendar (ICS) feed of release deadlines and hand-off due dates (E-12) | Deadlines appear in tools people already use | Derived from envelopes | Preview envelopes | 1 |

## 5. Recommendation for the last day

1. **Build rank 1 now.** It does not touch the rules or docai lanes, and it turns the existing specialists into something Amber can call.
2. Keep the decision-engine lane on R1 to R10, the aggregator and `check_release_readiness`. Nothing else matters as much for Accuracy.
3. If time remains after the evaluation run, add rank 4 (`draft_actions`, drafts only), then rank 7.
4. Before submitting, a team member opens the Edition 1 gallery in a browser and records the winners in section 1.
