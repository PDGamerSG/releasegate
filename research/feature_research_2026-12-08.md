# Feature research: the extended deadline, Edition 1 and what to add on the last day

- **Date:** 8 December 2026 (IST)
- **Question:** with one more day before Round 1 closes, what should ReleaseGate add, judged against the live brief, what is known of Edition 1, and the services the team already has (Claude API, Sarvam, Neo4j AuraDB, Render)?
- **Method:** the live Devpost pages read in a browser, web search, vendor documentation, and the repository's own backlog. Every claim names its source. What could not be confirmed is marked.

This note follows [`feature_research_2026-12-05.md`](feature_research_2026-12-05.md) and does not repeat it.

## 1. What changed on the challenge pages

- **Deadline.** Round 1 now closes on **Tuesday 8 December 2026, 11:59 PM** ([Devpost update](https://kaya-ai-grand-challenge.devpost.com/updates)). The page gives no time zone. The top 10 are still announced on 12 December and the finale is on 17 December ([rules](https://kaya-ai-grand-challenge.devpost.com/rules)).
- **Who tests.** "The Kaya team, together with Edition 1's winning teams, tries each agent on realistic examples for its challenge." The same page gives the weights (Accuracy 40%, Customer value 30%, Trustworthiness 20%, Build quality 10%) and says an agent that answers "not sure, check with a human" scores better than one that is confidently wrong ([resources](https://kaya-ai-grand-challenge.devpost.com/resources)).
- **Round 2.** Finalists get extra weight on how much the agent improved during Round 2 ([resources](https://kaya-ai-grand-challenge.devpost.com/resources)).
- **Eligibility.** A submission without a working repository and a demo video is ineligible, and teams have 2 to 4 members ([rules](https://kaya-ai-grand-challenge.devpost.com/rules)).

## 2. Edition 1: still no public winners list

- Kaya announced Edition 1 results on its Discord server, not on Devpost ([forum post](https://kaya-ai-iit-hackathon-2026.devpost.com/forum_topics/44506-kaya-ai-hackathon-2026-round-1-results-released)). The project gallery is still unpublished ([gallery](https://kaya-ai-iit-hackathon-2026.devpost.com/project-gallery)).
- One team describes itself as a top-10 finalist: a smart-glasses safety assistant with a supervisor dashboard ([GitHub profile](https://github.com/abhi-0404/abhi-0404)). This is the team's own claim.
- The Edition 1 entries that can be read share these traits. Their placings are unknown, so the traits are not tied to winning.
  - A model reads the documents and deterministic code makes the decision ([Reckon](https://devpost.com/software/rekon), [Drishti](https://devpost.com/software/drishti-o9j01g)).
  - Uncertainty is measured and reported, for example conformal intervals with stated coverage, and a retracted metric is explained ([NirmanAI](https://github.com/Abhishekdhama/NirmanAI)).
  - A person confirms every action that moves money, and limits are stated openly ([Drishti](https://github.com/VedantMoghe16/KayaAI_Drishti)).
  - Each pitch says how it plugs into Kaya's own agent.

ReleaseGate already works this way. The gap is not in the approach. It is in how fast a judge can see it work.

## 3. Kaya's product, from its own pages

- Amber Computer builds the RFP, coordinates RFIs, levels bids and recommends the award, and "Nothing goes out without your approval" ([Amber Computer](https://usekaya.ai/drafts/amber-computer)).
- The procurement page cites lead times of 160 weeks for transformers and 44 weeks for switchgear ([procurement](https://usekaya.ai/products/procurement)).
- The OFCI page lists integrations with Procore, Autodesk ACC, Trimble, SAP and PeopleSoft ([OFCI](https://usekaya.ai/products/ofci)).
- A Kaya engineering post argues for one agent with a good harness and every tool it needs ([post](https://usekaya.ai/drafts/design-engineer-blog/agents)). A specialist is then judged as a tool: by its description, its schema and whether its answer can be relied on without a second check.

## 4. Gaps against the brief on 8 December

| Brief item | State on `main` after #77 | Gap |
|---|---|---|
| Judges try each agent on realistic examples | `/try`, `releasegate check`, `POST /v1/assess`, MCP `assess_package` | A judge with no documents to hand must clone the repository to find a package. |
| Track 03 "Private deployment": fully offline, open-weight models served locally, close in accuracy, one command | The published runs call no model, but the README lists air-gapped deployment as planned. The fallback extraction can only call the Claude API. | No offline profile, no proof that nothing leaves the machine, no local model provider (RG-111 to RG-113). |
| Track 03 "Lead time prediction": honest ranges with what drives them | The release window uses the package's own quote range. | No range across past quotes for an equipment type (E-05). |
| "State which models it uses with a rough cost and response time per run" | README section "Models, cost and latency" | Met. |
| Suite coverage "as complete as you can make it" | 16 MCP tools across reading, checking, deciding, scheduling and drafting | The README does not map the suite to the brief's list of specialists, so a reader must work the coverage out. |

## 5. Services the team has, and what each is good for here

| Service | Fact | Use |
|---|---|---|
| Ollama | `format` takes a JSON schema on `/api/chat`, and vision models accept it ([structured outputs](https://docs.ollama.com/capabilities/structured-outputs)) | A local provider for the fallback extraction. The grounding guard still checks every value. |
| Claude API | Citations and structured outputs cannot be combined in one request ([citations](https://platform.claude.com/docs/en/build-with-claude/citations)) | Keep the present design: structured output, then the grounding guard finds the printed span. |
| MCP | The current revision is 2026-07-28. The Python SDK serves it and 2025-11-25 clients from one server, and a tool advertises `outputSchema` only when asked ([spec](https://modelcontextprotocol.io/specification/latest), [SDK notes](https://py.sdk.modelcontextprotocol.io/whats-new/)) | Check that every tool advertises its output schema. |
| Sarvam | Document parsing returns block-level boxes only, at ₹0.50 a page ([parse API](https://docs.sarvam.ai/api/api-guides-tutorials/document-intelligence/how-to/parse)) | Not a replacement for word-level OCR boxes. A possible second reading of a scanned block after Round 1. |
| Neo4j AuraDB Free | 200,000 nodes and 400,000 relationships ([limits](https://neo4j.com/docs/aura/quotas-and-limits/)) | The evidence graph uses 608 nodes. No change needed. |
| OnnxTR | Apache-2.0, word boxes, runs on CPU without PyTorch ([repository](https://github.com/felixdittrich92/OnnxTR)) | A candidate second OCR engine for the three calibration misses. It needs an evaluation run and a larger image, so it waits for Round 2. |

## 6. What to build today, in order

Value is judged against the weights. Each item is one pull request.

| Rank | Item | Why | Accuracy control |
|---|---|---|---|
| 1 | **Sample packages in the sandbox** (RG-207) | A judge sees a cited decision in one click, then removes a file and sees it change. | The page states no expected answer. The decision comes from `POST /v1/assess`. |
| 2 | **Local model provider** (RG-111) | The fallback extraction can run on an open-weight model on the same machine. | Same prompt, same schema, same grounding guard. A reply that fails validation is dropped. |
| 3 | **Air-gapped profile** (RG-112) | Proves the Track 03 private deployment claim: one command, no route out. | A test blocks every socket outside the loopback interface and runs the assessment. |
| 4 | **Lead-time ranges from past quotes** (E-05) | A listed Track 03 specialist, and "honest ranges, not single guesses". | Ranges only, every quote cited, sample size shown, `needs_human` below five quotes. It never overrides a package's own quote. |
| 5 | **README: suite coverage and requirement checklist** (RG-094) | A judge reads the first screen. Each requirement of the brief links to its proof. | Documentation only. |

Left for Round 2: a second OCR engine, stored verdicts with automatic re-runs (RG-064, RG-103 to RG-105), and the Procore and Autodesk connectors.

## Correction, 8 December (later the same day)

- Section 4 counts 16 MCP tools. The default server listed 20 tools that day, with 3 more behind preview flags. With `estimate_lead_time` it lists 21.
- Item 5 of the list above was built as RG-209, not RG-094. RG-094 (final README) covers more than the coverage map and stays open.
