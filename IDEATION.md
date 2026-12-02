# Kaya AI Grand Challenge: research and project ideas

Prepared 2 December 2026. This covers research and ideas only, with no code yet. We pick one idea before building starts on 3 December.

The official brief, copied verbatim from the Devpost page, is in [research/challenge_brief.md](research/challenge_brief.md).

---

## 1. The challenge in one page

**Name:** "The Dawn of Superintelligence | Kaya AI Grand Challenge" (Edition 2). Host: Kaya AI.

**Hard deadline:** Round 1 closes on **Sunday 6 December 2026 at 23:45 IST**. If we start on 3 December, we have about 3.5 build days.

| Date | Event |
|---|---|
| 9 Nov | Problem statements released (most competitors started then) |
| **6 Dec, 23:45 IST** | **Round 1 submission deadline** |
| 12 Dec | Top 10 announced; Round 2 starts (agents taken "closer to how Amber works") |
| 17 Dec | Live finale and demo in Mumbai; winners announced |
| 18 Dec | Winners attend The Chainsmokers concert in Mumbai |

**Prizes:** $1,500 for the Students division winner and $1,500 for the Professionals division winner. Finalists get travel and hotel. In Edition 1, at least one team said they were later offered an internship.

**Team rules:** 2 to 4 members, no solo entries. A team with any working professional enters the Professionals division. India only. Edition 1 top-10 finalists cannot enter.

**Context:** Amber is Kaya's procurement agent. It hands each job to the specialist agent best suited to it. "In The Grand Challenge, you build one of those agents. Not a standalone app: an agent Amber can rely on."

### Tracks

| Track | Focus | What it asks for |
|---|---|---|
| 01: Amber General Intelligence | Breadth | "Amber Computer, Devin for construction." 1.1 any job end to end · 1.2 conductor of specialist agents · 1.3 work that takes days (restarts, late replies, never acting twice) |
| 02: Contextual Intelligence | Awareness | No fixed problem. Joining what the site shows (camera, voice) with what the systems know. Directions: right thing in the right place; what was decided; where is it; what happens next |
| 03: Vertical Agents | Depth | A suite of procurement specialists: bid leveling, delivery risk, spec compliance, product discovery, lead time, vendor discovery, pre-qualification, private deployment, or new ones |

### Judging (Round 1, from the Resources page)

| Criterion | Weight | What judges check |
|---|---|---|
| **Accuracy** | **40%** | Does it get the job right on realistic examples? **The Kaya team and Edition 1's winning teams try each agent themselves.** |
| Customer value | 30% | Would a procurement manager or superintendent use it tomorrow, as a product? |
| Trustworthiness | 20% | Sources cited, sensible confidence, nothing made up |
| Build quality | 10% | Easy to run, cost and speed per run, code quality |

> "An agent that says 'not sure, check with a human' scores better than one that confidently gives a wrong answer."

### Requirements for every entry (failing one is a real risk)

- Structured JSON output.
- **Runs as an MCP server** so Amber can call it.
- A source for every answer: document, page, row, photo, recording or website.
- A confidence score, and a hand-off to a human when unsure.
- Nothing invented. Made-up vendors, products, model numbers or sources are heavily penalized. Synthetic data must be clearly labeled as synthetic.
- A README with simple setup. Name the models used, with cost and response time per run.
- Submission: repo link, demo video of 5 minutes or less, an 8 to 10 slide deck, and team names with affiliations. "Without a working repo and a demo video" an entry is ineligible.

The brief adds: "Go deeper than an API call." That means long-running memory, real tool use, multimodal input, document understanding beyond OCR, honest forecast ranges, and linking records. It also says: "The biggest advantage often comes from a technique nobody else thought to apply."

---

## 2. What Kaya actually sells (the judges' world)

Sources: usekaya.ai product pages, case studies and press.

- **Amber** is an "AI knowledge worker for construction": a chat and voice agent that covers procurement, supply chain and last-mile delivery. Example requests: "I want to buy switchgear", "When is my diesel generator delivery?", "Show me where all my switchgear is."
- **Atlas** is a managed data center equipment service. Kaya reads **single-line diagrams (SLDs), specs and equipment schedules**, builds the **equipment takeoff**, places factory orders early enough to hold the energization date, stores the equipment, and delivers it to the pad in install order. They advertise **"SLD analysis in 5 days."** Today that work is done by a service team, not by software.
- **OFCI Command Center** manages owner-furnished equipment from PO to site: RFP drafting, bid leveling and smart timelines.
- **Last Mile Delivery:** a delivery calendar, supplier and driver confirmations, site readiness checks and alerts.
- **Voice Agent:** calls suppliers for status updates.
- **Case studies:** Suffolk creates **P&D (procurement and delivery) logs** 10 times faster. Turner cut manual delivery follow-ups by 50% and spots delivery risks 2 to 4 weeks earlier.
- **Integrations:** Procore, Autodesk ACC, Trimble, SAP and PeopleSoft. Models from OpenAI, Anthropic, Grok and Cohere, with routing between them.
- **Team:** CEO Ojonimi Bako. CTO Mukesh Jain led Amazon Rufus and scaled Amazon's product knowledge graph to more than 10 billion entities, so graph-based approaches will resonate with him.

**Takeaway:** Kaya makes money from long-lead electrical equipment for data centers (switchgear, transformers, generators, UPS). An entry that removes manual work from that flow is something they would use and pay for.

---

## 3. Previous edition and winners

**Edition 1: WnCC × Kaya AI IIT India Hackathon 2026** ([Devpost](https://kaya-ai-iit-hackathon-2026.devpost.com/))
- Open only to six IITs. 1,455 registrations. Prizes of ₹2,00,000, ₹1,00,000 and ₹50,000.
- Tracks: **Physical AI** (wearables, CV, smart glasses; Kaya shipped hardware to shortlisted teams), **Supply Chain**, **Procurement** and **Open Innovation**.
- Format: Stage 1 proposal and deck, Stage 2 prototype, and a Bengaluru finale on 14 August.
- The rules warned: "A simple chatbot or basic API wrapper may not be competitive."

**Winners:** No official winners list is publicly readable. Devpost blocks automated access, and aggregator sites say no results have been published. What we could verify:
- An AIT Pune LinkedIn post claims 1st place in the Physical AI track and 3rd overall. This is self-reported and unverified.
- Known Edition 1 entries include a smart-glasses construction safety command center (self-described Top 10), *PO-LICE* (bid PDF review with deterministic checks and cited evidence), *FlowSense* (Bayesian delay forecasting with CPM) and *ForeSight* (IIT Kharagpur, wearable site supervision).
- **Why this matters:** Edition 1 winners are now **Round 1 judges**. The winners leaned toward Physical AI and hardware, and Edition 2's Track 02 is described as "the successor to Edition 1's Physical AI track." The judges will recognize generic dashboards and will reward agents that actually work.

*If you open the Devpost project gallery in your own browser, we can confirm the official Edition 1 winners. I can also do this through Claude in Chrome if you want.*

---

## 4. Edition 2 competition we can see (public GitHub repos)

Most teams started on 9 November, so they have a 3 to 4 week head start. The Devpost gallery is not published yet, so this list is incomplete.

| Track | Visible entries | What they cover |
|---|---|---|
| **03 Vertical Agents** | **Crowded, 9 or more:** Keystone, Amber Procurement Specialists (×2–3), Amber-Veritas, AmberCrew, BidBench, Pactline, Pharos | Nearly all do the same four specialists: bid leveling, spec/submittal compliance, lead time, delivery risk. Several are strong (Monte Carlo CPM, Z3 checks, published evals). **None reads drawings.** |
| **02 Contextual Intelligence** | Bankai, Amber Lens, PASSAGE | Nameplate and delivery photo checks against PO and submittals, voice notes turned into claims, and an IFC digital twin. **Bankai explicitly excludes "reading drawings from images, GPS, storage lookup."** |
| **01 AGI** | SiteMind | Challenge 1.3: a LangGraph durable agent with an idempotency ledger and kill-9 recovery, on a deterministic 14-task plan with qwen2.5-3B. Challenge 1.1 ("any job") is uncovered. |

**Pattern among the strongest entries:** "The model reads and explains; code decides." They use deterministic math for every number, gates that drop anything without a citation, published misses, and synthetic data clearly labeled as synthetic. We need to match this standard and then go beyond it.

**Open gaps:** (1) **drawing understanding**, which no team touches even though it is the first step of Kaya's Atlas service; (2) **Track 01, challenge 1.1**, a general agent that handles new kinds of jobs; (3) **"Where is it?"**, meaning spatial and storage awareness on site.

---

## 5. Project ideas

The scores are my own estimates against the official weights: accuracy 40%, customer value 30%, trust 20%, build 10%. "Edge" means how far the idea is from what other teams are visibly building. "Fit" means how well it fits a 3.5-day build.

| # | Idea | Track | Weighted rubric | Edge | Fit for 3.5 days | Overall |
|---|---|---|---|---|---|---|
| **A** | **OneLine: drawings to P&D log** | 03 (new specialist family) | 8.8 | **10** | 8 | **9.2** |
| B | Foreman: Amber Computer | 01 (1.1 + 1.2 + 1.3) | 7.9 | 8 | 6.5 | 8.1 |
| C | Wayfinder: where is it on site | 02 | 7.9 | 9 | 7 | 8.3 |
| D | SaidSo: site decision ledger | 02 | 8.1 | 6.5 | 8 | 7.9 |

---

### Idea A: OneLine. From single-line diagram to order-by dates, with every number cited (recommended)

**One line:** Drop in a project's electrical drawings. In minutes you get the full long-lead equipment takeoff, each rating traced to a box on the drawing, any drawing errors that would cause a wrong order, and a P&D log with order-by dates based on honest lead-time ranges. This is software for what Kaya's Atlas team does by hand in five days.

**User:** A procurement manager or preconstruction engineer on a data center project. Amber calls it through MCP whenever a new drawing set or revision arrives.

**Why it can win**
- **Customer value (30%):** It automates Kaya's own paid workflow ("SLD analysis in 5 days" becomes minutes) and produces the P&D log from the Suffolk case study. A judge can see the dollar value immediately.
- **Edge:** No visible team reads drawings. Every other Track 03 suite starts from bids, but this one starts upstream of bids. Its output feeds their bid leveling and compliance specialists, which fits "agents that hand off cleanly."
- **Trust (20%):** Every node and rating links to a crop of the drawing. Electrical physics rules check the extraction. Anything unreadable becomes `needs_human`, not a guess.
- **"A technique nobody else thought to apply":** Neuro-symbolic graph recovery. Exact geometry comes from vector PDFs, a VLM classifies symbols only, and physics rules verify the result. Recent papers support this split: separating visual extraction from topology reasoning beats end-to-end models on engineering diagrams (LAPSE 2026.0420), and grounding VLM answers in a recovered evidence graph improves faithfulness (NeurIPS 2026 listing). AECV-Bench (2026) shows that VLMs alone still miscount drawing elements, which is why we take counts and connections from geometry, not from the model.

**How it works.** Each step is a standalone MCP tool sharing one `oneline/1.0` JSON envelope.

1. `ingest_drawing`: Split the PDF into pages. For vector PDFs (most CAD exports), PyMuPDF extracts every line segment and every text span with coordinates. For scans, the page is split into tiles and the agent falls back to the VLM, with lower confidence.
2. `extract_topology`: Cluster geometric primitives into symbol candidates. The VLM classifies each crop from a closed set of labels (breaker, transformer, switchgear, generator, ATS, UPS, PDU, busway, meter). Text labels attach to the nearest symbol by layout. Wire segments are snapped together with union-find to form graph edges. **Output:** an equipment graph in which each attribute carries a bounding-box citation.
3. `verify_electrical`: Deterministic checks. The voltage chain must hold across each transformer's primary and secondary. kVA and amps must agree (I = kVA·1000 / (√3·V)). Breaker trip rating must not exceed frame rating, and must be at least the load. Bus rating must be at least the sum of mains, and kAIC at least the available fault current. Redundancy patterns (N+1, 2N) and generator/ATS coverage must be consistent. **Each failure is either an extraction error, which becomes `needs_human`, or a real drawing error that would otherwise become a wrong purchase order.**
4. `build_takeoff`: Group equipment into procurement packages (MV switchgear, transformers, LV switchboards, UPS, PDUs, generators, ATS, busway) with quantities and key ratings. Cross-check against the equipment schedule and the Division 26 spec, and flag any disagreement.
5. `forecast_lead_time`: Give P10, P50 and P90 ranges per package from cited public market data (2025–26 lead-time reports), never a single number. Apply conformal calibration when history data is available.
6. `plan_order_by`: Schedule backward from the energization date, subtracting startup, installation, delivery buffer, P80 lead time and the submittal review cycle. Output the **P&D log** and the items already late.
7. Stretch goal, `diff_revisions`: Compare drawing Rev B with Rev C. Example: "T-3 changed from 2500 kVA to 3000 kVA. PO line 7 is already placed, so a change order is needed." This feature is very strong for Round 2.

**Evaluation:** This carries 40% of the score, so it gets the most effort.
- Write a **synthetic SLD generator** that builds random but realistic data center power topologies (utility → MV gear → transformers → LV switchboards → UPS → PDUs, plus generators and ATS) and renders them as vector PDFs in several drawing styles. It produces exact ground truth for free, so we can claim "works on drawings it has never seen" honestly.
- Hand-label 3 to 5 **real public SLDs**, for example from public bid documents or utility interconnection filings, and cite each one.
- Metrics: equipment precision and recall, rating accuracy, topology edge F1, abstention rate, confidence calibration (ECE), and order-by date error. Publish the misses.

**Demo (5 minutes or less):** Drop in a 3-sheet SLD. The graph lights up over the drawing. Click a transformer to see its crop and JSON. A flag appears: "T-2 secondary 480 V feeds a 415 V board. Drawing conflict, engineer review." The P&D log shows "MV switchgear order-by 8 Jan, 5 weeks from today, P80 lead time 44 weeks." Then Claude Desktop, playing the role of Amber, calls the MCP tools live.

**Stack:** Python, FastMCP, PyMuPDF, networkx, Pydantic schemas, and a Claude or Gemini vision model for crop classification. The UI is a small React drawing viewer with overlays. Optional private mode: a local Qwen-VL served through MLX on a Mac, which also covers the "Private deployment" specialist.

**Risks and mitigations**
- *Scanned or raster drawings:* use the tiled VLM path with lower confidence and abstain when unsure. State plainly in the README that vector PDFs are the primary input.
- *Drawing style variety:* the generator uses several symbol styles. Publish the real-drawing results honestly.
- *Scope:* if time runs short, drop step 7 and the scan path first.

**Build plan:**
- Day 1: schemas, synthetic generator, vector parser and graph builder. Collect real SLDs.
- Day 2: VLM classification, physics verifier, takeoff and MCP server.
- Day 3: lead time and P&D log, overlay UI, eval run, and the cost and latency table.
- Day 4: test on unseen drawings, record the video, build the deck, and submit by 20:00 IST to keep a buffer.

---

### Idea B: Foreman. Amber Computer that takes any job and finishes it over days (Track 01)

**One line:** Hand it a job in plain English, such as "chase every late submittal, update the log, and tell me what is at risk." It plans, uses tools, calls specialists, survives restarts, never acts twice, and asks a person before anything irreversible.

- **The world:** A simulated "Project Alpha" with a mailbox, a file share, the schedule, submittal and PO logs, and LLM-played vendor personas that reply late, change prices or go silent. A clock controller runs simulated days, and a chaos injector causes tool failures and kill -9 restarts.
- **The agent:** The planner writes a typed plan. The executor works through a tool registry (email, sheets, documents, specialists via MCP). An **event-sourced state store with an effect ledger** makes every side effect happen exactly once (an idempotency key from the hashed intent, using the outbox pattern). **MCP elicitation** handles human approvals, and MCP Tasks handle long-running jobs. The specialist conductor cross-checks results and catches disagreements between specialists.
- **Benchmark ("SiteBench"):** About 20 new jobs graded on the final state of the world, in the style of τ-bench. Metrics: task success, a duplicate-action rate of 0, approvals respected, and recovery after restart.
- **Edge:** SiteMind covers 1.3 with a fixed plan. Foreman is general (1.1), conducts specialists (1.2) and is durable (1.3), and it comes with a benchmark. It is the closest fit to the "Superintelligence" theme.
- **Risk:** Very broad for 3.5 days. Judges' own jobs may hit gaps. Model costs are higher. The demo is less visual.

---

### Idea C: Wayfinder. "Where is it, and what is around it?" (Track 02)

**One line:** A phone walk-through of the laydown yard or warehouse turns into a live map of material locations linked to POs and the schedule. You can ask "where are the 4 sections of SWGR-A?", "what is planned for this spot?" or "is everything ready for Tuesday's install?"

- **Pipeline:** Printed AprilTag or QR zone markers placed on the site plan give the location without GPS and without tracking people. A VLM reads crate labels, shipping labels and nameplates. Entity resolution matches tag, model, serial and PO numbers to PO lines. The result is an inventory map with last-seen time and photo evidence. MCP tools: `where_is`, `whats_at`, `pick_list`, `install_readiness`. The agent flags missing items, items stored in the wrong zone, and deliveries scheduled into a zone that is already full.
- **Edge:** The two Track 02 competitors explicitly do not do storage or location. It also fits Atlas's storage step and Amber's "show me where all my switchgear is" example. It makes a strong live demo on stage, using real boxes with printed labels.
- **Risk:** Label OCR on bad photos (the agent abstains and asks for a retake). Recording a convincing dataset takes time.

---

### Idea D: SaidSo. Decisions said out loud become records (Track 02)

**One line:** OAC meetings, site walks and calls, recorded with synthetic voices, become a decision and commitment ledger. Each entry is linked to the PO, drawing or schedule item it affects. Conflicts are caught ("the generator delivery moved to 14 Dec, but the crane is booked for 12 Dec"), proposed record changes go to a person for approval, and broken promises are escalated.

- **Pipeline:** Whisper speech-to-text with diarization, then extraction at the utterance level (decision, commitment, RFI, risk), then entity linking to records, then a constraint and conflict checker, then proposed changes with timestamp citations, then a multi-day commitment tracker.
- **Edge:** Medium. Bankai already turns voice notes into claims. SaidSo would go further with multi-speaker meetings, commitment tracking and conflict detection.
- **Risk:** Lower technical risk, but less unique.

---

## 6. Recommendation

**Build Idea A (OneLine) in Track 03.**

1. It is the only idea with **no visible competitor**, and it sits upstream of what all nine Track 03 teams built, so their work makes it look complementary rather than redundant.
2. It **automates a service Kaya sells today** (Atlas SLD analysis and P&D logs). Customer value is clear to judges who do this work every week.
3. Accuracy is **measurable and defensible**: synthetic ground truth plus real drawings, physics checks, and abstention instead of guessing.
4. It shows document understanding, graph linking, forecasting with ranges, and MCP interoperability, which is most of the brief's "go deeper" list.
5. It has a natural Round 2 path: revision diffs, scanned drawings, multi-sheet cross-references, and Amber orchestration.

**Backup:** Idea C (Wayfinder) if the team is stronger in computer vision than in documents and graphs, or Idea B if the team wants the "AGI" headline and accepts more risk.

**Honest caveat:** Nothing guarantees a win. Competitors have weeks of head start, the judges test with their own examples, and the field is not fully visible. The plan above maximizes the 40% accuracy weight and the uniqueness, which are the two levers we control.

---

## 6b. Independent review by GPT-6.2 Sol (max effort), 2 December

Full text: [research/sol_review_oneline.md](research/sol_review_oneline.md). Verdict: **go with changes, with a hard gate on 3 December.**

- **Sol's score for the full OneLine scope is 5.15/10:** accuracy 4.0, customer value 7.5, trust 4.5, build 4.0, feasibility 3.0. The proposer's score of 9.2 assumed the whole pipeline would work. Sol scored what can realistically be delivered by the deadline.
- **Main risks:**
  - Connectivity on real CAD exports is hard: T-junctions, wires that cross without connecting, and labels attached to the wrong item.
  - No openly downloadable set of real data center SLDs has been secured. Schneider's reference designs sit behind a form.
  - The synthetic generator only works as a regression test. It does not support an accuracy claim.
- **Electrical corrections:**
  - The 3608 A arithmetic is right, but "bus undersized" is not a safe verdict. Report it as "confirm design load and protection before RFQ."
  - kAIC and SCCR are different ratings, so they cannot be compared directly.
  - The P80 lead time needs a stated probability basis. Order-by dates should be based on the milestones in a supplier quote.
- **Narrowed scope:**
  - One MCP tool turns a text-native PDF and a schedule CSV into cited transformer and LV switchboard rows, each marked ready for RFQ or needing engineer review.
  - A second MCP tool takes those rows plus a quote and the required-on-site date, and returns a release date and its blockers.
  - Cut: wire graph, scanned drawings, nine-class VLM classification, probabilistic forecasting, revision diff, and the custom viewer.
- **Gate on 3 December:** secure drawings from two independent sources, and extract about 80% of target rows with citations on the development sheet. If this fails, switch that same day to a narrow Wayfinder: install readiness for a shipment split across storage zones.
- **Sol's odds:**

  | Scope | Top 10 | Division win |
  |---|---|---|
  | Full OneLine | 5–12% | 1–3% |
  | Narrow OneLine, gate passed | 15–30% | 3–7% |

  Sol picks Wayfinder as its default for an unknown team on this deadline.

## 6c. Search for a 9+ idea (2 December, evening)

**Inputs:**
- Sol topic research ([research/sol_topic_research.md](research/sol_topic_research.md)): 16 candidates scored, none credibly at 9 or above, best was Staging Check at 8.77. Verification found that T3 ran 2 of its 5 runs on gpt-6.2-astra, so this report counts as Sol plus Astra, not Sol alone. The ranking had already been written by Sol before those runs.
- Claude's parallel research ([research/claude_topic_research.md](research/claude_topic_research.md)): best was the vendor and commercial risk desk, self-scored 8.9.
- **Blind rescore by Sol at max effort** ([research/blind_rescore.md](research/blind_rescore.md)): a clean run with all three verification checks passing. It scored the shortlist in [research/shortlist_packet.md](research/shortlist_packet.md), which carried no scores and no attribution.

| Candidate | As designed | After the reviewer's changes |
|---|---|---|
| Staging Check (Track 02) | 8.56 | 8.97 |
| Release Check (Track 03) | 8.46 | 9.10 |
| Vendor and commercial risk desk (Track 03) | 7.41 | 8.26 |
| **Variant: Switchgear Release + Priority suite (Track 03)** | — | **9.17** (A 8.9, V 9.6, T 9.2, B 8.9) |

**Result:** the only design projected above 9 is the **Release + Priority suite**, made of two specialists:
1. **Release readiness.** Decides whether the buyer can tell the factory to start building. It checks that the current PO revision matches the approved submittal revision and configuration, that notes are closed, that the signer had authority on that date, and whether any early-release exceptions apply. Every point is cited, and the output is ready, blocked or needs human, with the missing evidence and its owner.
2. **Release priority.** Uses the readiness result, the required-on-site date, the supplier's lead-time basis, transit time and the project calendar to work out the release window. It ranks packages by days remaining and returns the next action and owner.

**Caveats:**
- The reviewer gave no design an Accuracy score of 9.0. The variant clears 9 because of its customer value.
- The score assumes realistic, independently authored records with controlling revisions and an authority matrix.
- The reviewer would revise 9.17 down if blind tests show frequent ambiguity in which approval controls, or missing supplier timing evidence.

## 7. Decisions needed before building

1. Which idea (A, B, C or D)?
2. Team size and skills, and which division (Students or Professionals).
3. Model budget: Claude or Gemini API keys? Is a local GPU or Apple Silicon Mac available for the private mode?

---

## Sources

- Official brief (verbatim copy): [research/challenge_brief.md](research/challenge_brief.md). Original: <https://kaya-ai-grand-challenge.devpost.com/>
- Judging weights and dates, quoted from the Devpost Rules and Resources pages: <https://github.com/madhavzanwar/sitemind/blob/main/docs/RULES_NOTES.md>
- Devpost API listing for both editions: <https://devpost.com/api/hackathons?search=kaya>
- Edition 1 details: <https://internshala.com/competitions/wncc-x-kaya-ai-iit-india-hackathon/>, <https://www.startupgrantsindia.com/wncc-kaya-ai-iit-india-hackathon-2026>
- Edition 2 listing: <https://internshala.com/competitions/the-dawn-of-superintelligence-kaya-ai-grand-challenge-2026/>
- Kaya products: <https://usekaya.ai/>, <https://usekaya.ai/products/atlas>, <https://usekaya.ai/products/voice-agent>, <https://usekaya.ai/case-study/suffolk-case-study>, <https://usekaya.ai/case-study/turner-case-study>, <https://usekaya.ai/about-us/members/mukesh-jain>
- Kaya funding: <https://prnewswire.com/news-releases/kaya-ai-launches-with-5-3m-pre-seed-to-transform-data-center-and-mission-critical-project-supply-chains-with-ai-302356728.html>
- Competitor repos: <https://github.com/OmiChrome/Keystone>, <https://github.com/kittu181707/pharos> (and its competitive review), <https://github.com/Anchal-T/Pactline>, <https://github.com/saikrishnagopalveluri/bidbench>, <https://github.com/ojha2iitian/amber-veritas>, <https://github.com/fo-builds/ambercrew>, <https://github.com/pavanchowdary-2612/amber-procurement-specialists>, <https://github.com/Amaan-Khan-09/amber-procurement-specialists>, <https://github.com/madhavzanwar/sitemind>, <https://github.com/shubhanshu2103/amber-lens>, <https://github.com/Itz-Agasta/bankai>, <https://github.com/Devadathan69/passage>
- Edition 1 entries: <https://github.com/abhi-0404/KayaAi_Dashboard>, <https://github.com/Aparna-Jha-05/kaya-ai>, <https://github.com/krishnavallabha/KAYA-AI>
- Drawing-understanding research: PID2Graph <https://arxiv.org/abs/2411.13929>, AECV-Bench <https://arxiv.org/pdf/2601.04819>, LED-BENCH <https://arxiv.org/pdf/2610.19571>, P&ID to Process Graphs <https://psecommunity.org/LAPSE:2026.0420>, Grounded P&ID reasoning <https://neurips.cc/virtual/2026/165026>
- MCP Tasks and elicitation (2025-11-25 spec): <https://modelcontextprotocol.io/specification/2025-11-25/basic/utilities/tasks.md>
