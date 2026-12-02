# Kaya AI Grand Challenge — blind rescore

*2 December 2026 · Round 1*

**X ranks first as designed. Y has the clearest route above 9.0, and pairing it with a focused release-priority specialist raises the projected score to 9.17.** All three designs score below 9.0. Y’s revised 9.10 and the variant’s 9.17 are credible design forecasts if ordinary project records expose the controlling revisions and approval authority, and the finished agents demonstrate their results on judge-like inputs.

| Rank as designed | Candidate | Accuracy | Customer value | Trust | Build | Differentiation | Weighted | Weighted after changes |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | X · Staging Check | 8.4 | 8.8 | 8.7 | 8.2 | 8.3 | **8.56** | **8.97** |
| 2 | Y · Release Check | 8.1 | 9.2 | 8.4 | 7.8 | 8.2 | **8.46** | **9.10** |
| 3 | Z · Vendor and commercial risk desk | 7.0 | 7.6 | 8.0 | 7.3 | 7.2 | **7.41** | **8.26** |

Weighted score = 0.4 × Accuracy + 0.3 × Customer value + 0.2 × Trust + 0.1 × Build. Differentiation is unweighted. I assume a strong team and unlimited build time. I judge the expected finished designs against independent tests chosen by Kaya and the Edition 1 winners. I credit supported ready and blocked decisions as decisive answers and count appropriate hand-offs separately from decisive coverage. A 9.0 in Accuracy requires at least 90% of cases answered correctly, with appropriate hand-offs on the remainder. The scores are forecasts from the two supplied files and public checks. The 0.10 gap between X and Y is a close judgment call. [Challenge brief](challenge_brief.md) · [Shortlist packet](shortlist_packet.md)

## X · Staging Check

- **Accuracy 8.4.** The whole-package assignment is well suited to a known set of uniquely identifiable units, and duplicate observations and decision-changing ambiguities are accounted for. A supplier packing list can omit a separately ordered kit, and a photo or parent label can leave the contents or current location unresolved. I expect strong results with legible labels and reliable movement records, with enough hand-offs on ordinary site evidence to keep Accuracy below 9.
- **Customer value 8.8.** A superintendent can use a package-level verdict to decide whether to commit a crew, and a materials coordinator gets a concrete exception to resolve. The benefit depends on whether the coordinator can collect reliable evidence during normal receiving and moves. Retaking photos and reconciling supplier identifiers can eat into the time saved.
- **Trust 8.7.** Row and photo-crop citations, expiry, and the check for alternative feasible assignments make the verdict inspectable. Confidence also depends on the completeness of the expected set and whether the most recent observation still represents the current site state. The separate calibration set is a good design choice. Calibration on cardboard props alone would leave those risks unmeasured.
- **Build 8.2.** Named OCR and barcode components, a pinned local container, and a frozen first-run evaluation are concrete. The 5–30 second target for ten photos and near-zero model API cost leave cold startup, local compute cost, solver timeouts, and mixed PDF/photo latency to be measured.
- **Differentiation 8.3.** Amber Lens already documents phone-based gate quantities, partial delivery handling, and room checks. X adds a decision before dispatch about the complete pickable set, including separately shipped accessories and evidence after moves. I could verify Amber Lens directly. The Bankai and PASSAGE scope claims remain packet evidence. [Amber Lens README](https://github.com/shubhanshu2103/amber-lens)

### Three likely judge inputs

| Input the judge brings | Expected result |
|---|---|
| A 480 V switchgear work package with three labeled shipping splits and a tagged splice kit, plus a duplicate photo of one split | Likely **verified for pick** if all four unique requirements have fresh evidence in permitted zones. The duplicate must leave the count unchanged. |
| The assemblies are in view, and a continuation page lists an accessory kit inside a sealed carton with an unreadable child label | **Needs human** unless intact, traceable packing evidence establishes the kit in that carton. A cited backorder can support **blocked**. Missing the continuation row during extraction is a false-ready risk. |
| A judge moves a crate out of the pick zone, then submits the new image before an older, still-fresh photo | The newest trustworthy evidence should control. A documented hold supports **blocked**, while unresolved chronology calls for a rescan. An unrecorded move made after the last photo can leave a false-ready window until the next observation or expiry. |

### Public-source checks

- GS1’s EPCIS 2.0 artifacts expose ObjectEvent and AggregationEvent schemas with event times and read/location concepts. ParcelBar’s maintainers describe 844 annotated images from warehouse and delivery settings. These support event modeling and barcode testing. The joined corpus needed to validate X’s work-package decisions remains unverified. [GS1 EPCIS artifacts](https://ref.gs1.org/standards/epcis/artefacts) · [GS1 JSON schema](https://ref.gs1.org/standards/epcis/epcis-json-schema.json) · [ParcelBar publisher](https://github.com/ChommaphatMa/BenchmarkBarcodeDatasets)
- ZXing-C++, AprilTag, PP-OCRv5, and CP-SAT are available components for the proposed tasks. Their documentation establishes the capabilities, and the site accuracy and runtime remain open. I could not retrieve and verify the cited ABB MNS-SG passage or identify the particular GeM tender from the packet’s description. [ZXing-C++](https://github.com/zxing-cpp/zxing-cpp) · [AprilTag](https://github.com/AprilRobotics/apriltag) · [PP-OCRv5](https://www.paddleocr.ai/main/en/version3.x/algorithm/PP-OCRv5/PP-OCRv5.html) · [OR-Tools CP-SAT](https://developers.google.com/optimization/cp/cp_solver)
- The proposed benchmark arithmetic checks out. With 115 decisive correct outcomes out of 120 independent cases, the exact one-sided 95% lower bound is **91.44%**. Zero wrong decisions over 120 still gives a one-sided 95% upper bound of **2.47%** on the error rate. This is a proposed result, and its relevance depends on case independence and how well the inputs represent the judges’ cases.

### Changes with the largest scoring impact

1. Reconcile the packing revision against a job-approved installation parts list and every linked PO, including separate accessories. Require an instance ID or a verified lot quantity and explicit evidence for items inside containers. Route incomplete package scope to the materials coordinator.
2. Give the field team a quick capture flow for receive, move, unpack, and pick events. Invalidate ready verdicts on newer moves, holds, or revised records, and recheck at crew dispatch if movement logging is incomplete. Capture equipment and zone evidence without recording or tracking people.
3. Hold out entire manifest and label families, including unmarked zones, poor lighting, broken seals, and conflicting or stale observations. Report false-ready decisions, decisive coverage, hand-offs, and end-to-end time including recapture against a manual check. Package a one-command run with measured cold and warm latency and stated hardware and cost.

**After changes · 8.97 weighted** (Accuracy 8.8, Value 9.1, Trust 9.1, Build 9.0). Reliable site capture would be the biggest remaining dependency for 9.0.

## Y · Release Check

- **Accuracy 8.1.** Exact linkage between the PO, configuration, approval revision, and delegated authority should catch clear supersession and scope errors. Real records can have conflicting stamps, unclosed notes, date-limited delegation, or a valid early release outside the normal approval flow. The packet needs stronger rules for establishing the controlling record and detecting incomplete history before it can support near-90% decisive coverage.
- **Customer value 9.2.** Buyers can act on a sourced readiness verdict or chase a specific sign-off before a long-lead switchgear package loses time or enters fabrication with the wrong configuration. The output fits Amber’s procurement workflow and preserves the buyer and engineer’s responsibilities. Its usefulness is highest when it consumes approvals from the project’s existing system of record.
- **Trust 8.4.** The evidence graph and deterministic authority checks make a decision auditable. A stamp can be genuine and apply to a different revision, a narrower scope, or a technical review only. The design still needs evidence for the effective authority, applicable contract rule, and status of each approval condition, plus calibration of release and hand-off decisions.
- **Build 7.8.** The graph and rule-based verdict are implementable and testable. The packet leaves document intake, approval-system exports, and the cost and latency of processing a revision history underspecified. Y also offers a narrower Track 03 product than the brief’s suite ambition.
- **Differentiation 8.2.** The public BidBench, Keystone, and Amber Procurement Specialists descriptions already cover specification compliance and package workflows. Y’s specific decision is whether current revision and authority evidence support a release request. I found no dedicated decision of that form in the descriptions checked. [BidBench](https://github.com/saikrishnagopalveluri/bidbench) · [Keystone](https://github.com/OmiChrome/Keystone) · [Amber Procurement Specialists](https://github.com/pavanchowdary-2612/amber-procurement-specialists)

### Three likely judge inputs

| Input the judge brings | Expected result |
|---|---|
| Switchgear PO Rev 3 changes the breaker configuration after the engineer approved the Rev 2 submittal | Likely **blocked** if the supersession and changed configuration are explicit. The useful output cites both revisions and identifies the revised approval needed. |
| The current package is stamped “approved as noted,” with an open bus-rating correction and a later email stating it has been addressed | Likely to find the note. A release-blocking note supports **blocked** while open. If the email’s scope or closure authority is unclear, the agent should return **needs human** and cite the required closure evidence. |
| An owner representative authorizes a partial early release for a switchgear lineup by email, and the project’s delegation record is missing or expired | **Needs human** on the supplied evidence. A current delegation and a contractually valid limited authorization could support readiness for that scope. Applying a universal rule that any unapproved submittal blocks every release would fail this test. |

### Public-source checks

- FAR 52.236-21(e) places work before shop-drawing approval at the contractor’s risk and preserves contractor responsibility after approval. Paragraph (f) requires separate written disclosure of variations and addresses modification after approved variations. This can seed rules for a contract that incorporates the clause. The project’s controlling documents must establish manufacturing-release authority and prerequisites. [Acquisition.gov, FAR 52.236-21(e)–(f)](https://www.acquisition.gov/far/52.236-21)
- Pennsylvania DGS’s 2022 General Conditions §2.8 directs approvals through e-Builder. Article 9 describes the Professional’s submittal approval and the evidence required to accept a specific deviation. These provisions give Y concrete examples of governing channels, roles, and exception evidence. I could verify the published general conditions and Tuscaloosa’s bid portal. The exact equipment addenda and a public corpus pairing controlling PO revisions with approval and delegation histories remain unverified. [Pennsylvania DGS General Conditions](https://www.pa.gov/content/dam/copapwp-pagov/en/dgs/documents/design-and-construction/construction/documents/general%20conditions%20of%20the%20construction%20contract%202022%20edition.pdf) · [Tuscaloosa bid postings](https://www.tuscaloosa.com/bids)

### Changes with the largest scoring impact

1. Read the controlling PO, approved submittal, effective delegation, and contract precedence from a dated, versioned register or export. Require a traceable link from the exact configuration and scope to approval. Show conflicts and missing approvals with the decisive source excerpts and route them to the responsible role.
2. Encode project-specific effects of conditional approval, separately authorized deviations, phased release, and explicit early-release exceptions. Cite the rule, signer, delegation period, approved scope, and closure record for each cleared prerequisite. Give Amber a versioned decision it can reopen when controlling evidence changes.
3. Run a blinded first-pass test with independent authors using multiple contract and transmittal formats, scanned stamps, late changes, and incomplete histories. Measure false-ready rate and decisive coverage on the full input mix. Ship a one-command MCP setup with named models, measured costs and latencies, and a replayable buyer/engineer hand-off.

**After changes · 9.10 weighted** (Accuracy 8.9, Value 9.4, Trust 9.1, Build 9.0). This clears 9.0 on the weighted rubric even with Accuracy below 9. An independent test with ordinary amendment and delegation records is the decisive check on the projection.

## Z · Vendor and commercial risk desk

- **Accuracy 7.0.** Exact matches can produce useful regulatory findings and deterministic index calculations. Entity and site joins become fragile for DBAs, subsidiaries, and common names. Public coverage leaves many private manufacturers, distributors, and subcontractors without the evidence needed for a substantive invitation decision. The Texas and California coverage applies to specific state license types.
- **Customer value 7.6.** An evidence-backed screen can save a buyer time before an invite, and a quote’s escalation exposure is actionable when a buyer can compare it with a budget or cap. Procurement still needs current evidence of package-specific capacity, financial or insurance posture, and authorization to sell or install the equipment. Combining price and qualification in one broad desk leaves the decision less focused than X or Y.
- **Trust 8.0.** Registry IDs, retrieval dates, editable thresholds, and unknowns for missing records are good design choices. A correctly cited record can still refer to the wrong related entity or to a disputed or superseded enforcement finding. “Actual” injury rates and federal awards as evidence of current capacity overstate what the sources establish.
- **Build 7.3.** Shared MCP schemas and local snapshots offer a reproducible path. Source-specific ingestion, refresh, record corrections, identity resolution and quote extraction create several independent points of failure. The design lacks measured setup and per-run performance across those tools.
- **Differentiation 7.2.** Government-record integration and clause arithmetic add depth to a challenge entry. Public-award discovery already appears in Amber Procurement Specialists, and established products offer contractor prequalification. The overlap check supports credit for the depth of the evidence trail, with limited credit for the broad product category. [Amber Procurement Specialists](https://github.com/pavanchowdary-2612/amber-procurement-specialists) · [Avetta contractor prequalification](https://www.avetta.com/clients/solutions/health-and-safety/prequalification)

### Three likely judge inputs

| Input the judge brings | Expected result |
|---|---|
| A named U.S. switchgear supplier whose quote is issued by a subsidiary or authorized distributor of a public OEM such as Eaton | Strong where the contracting entity has exact identifiers. The parent’s filings establish parent-level facts. The agent should flag any unresolved parent/subsidiary relationship or local establishment match before drawing conclusions about the bidder. |
| A named private electrical subcontractor with a DBA and a Texas license, with sparse or zero federal award and injury-filing matches | A correctly matched license can be reported within its class, jurisdiction, and date. The safety, insurance, capacity, and financial gaps require targeted evidence from the buyer or vendor. This yields useful screening findings and an incomplete invitation decision. |
| A quote indexing 25% of base price to BLS steel mill products, with a base month, observation date, and cap | Likely to compute scenario exposure correctly from the cited series and clause. Acceptability depends on buyer policy. An ambiguous series or baseline should trigger clarification before a calculation. |

### Public-source checks

- OSHA lists annual Form 300A establishment downloads, including the 2025 summary CSV, and describes the employer-reported data’s limitations. The reporting rule covers designated establishments with 20–249 employees and recordkeeping establishments with 250 or more for Form 300A. The 200,000-hours rate formula is documented, and the rates should be labeled as derived from reported data. OSHA’s enforcement search warns that cited items can be modified. I verified OSHA’s reference to BLS comparisons by industry and size. Direct access to the current SOII table failed, so exact NAICS/year coverage remains open. [OSHA ITA data and limitations](https://www.osha.gov/itadata) · [29 CFR 1904.41](https://www.osha.gov/laws-regs/regulations/standardnumber/1904/1904.41) · [OSHA rate guidance](https://www.osha.gov/laws-regs/standardinterpretations/2016-08-23) · [OSHA enforcement search](https://www.osha.gov/ords/imis/establishment.html)
- GSA documents the SAM exclusions API and CSV extract capability. The **10 requests/day** limit applies to a non-federal personal key **without a role**. Anonymous automated bulk refresh remains unverified. EPA ECHO documents facility and enforcement downloads. The DOL portal loaded, and the proposed Wage and Hour Division data route and fields in v4 remain unverified. [GSA exclusions documentation](https://open.gsa.gov/api/exclusions-api/) · [EPA ECHO downloads](https://echo.epa.gov/tools/data-downloads) · [DOL open data portal](https://data.dol.gov/)
- California CSLB documents license status, classification, expiration, bond fields, and workers’ compensation information in its master list. Texas TDLR publishes license type, number and expiry, and its list lacks equivalent bond and workers’ compensation fields. Treasury Circular 570 lists acceptable sureties for **federal** bonds. The particular bond and its applicability still require project evidence. [CSLB master list](https://www.cslb.ca.gov/OnlineServices/DataPortal/ContractorList) · [Texas TDLR data](https://data.texas.gov/d/7358-krk7) · [Treasury Circular 570](https://fiscal.treasury.gov/about-us/doing-business-with-fiscal-service/surety-bonds/circular-570)
- SEC Companyfacts returned Eaton Corporation plc’s XBRL facts. USAspending documents federal award and recipient queries, which support past-award evidence. I retrieved observations from BLS series WPU1017 and verified its catalog title, *Steel mill products, not seasonally adjusted*. The BLS check establishes a working source for that series. FRED retrieval timed out. [SEC Companyfacts for Eaton](https://data.sec.gov/api/xbrl/companyfacts/CIK0001551182.json) · [USAspending endpoints](https://api.usaspending.gov/docs/endpoints) · [BLS series catalog](https://data.bls.gov/timeseries/WPU1017) · [BLS series API](https://api.bls.gov/publicAPI/v2/timeseries/data/WPU1017)

### Changes with the largest scoring impact

1. Scope the invitation screen to a named U.S. legal entity, the package and role it will perform, and explicitly supported jurisdictions. Use verified IDs or human-confirmed links before applying findings. Make policy require issue status, applicability, and source freshness, with distinct outputs for a covered clear search, an unsupported check, and a matched adverse record.
2. Turn missing qualification evidence into requests for the required document, such as a current certificate, OEM authorization, surety letter, or audited statement. Use award history as a discovery signal. Label injury rates as reported and compare like establishments and periods when the benchmark exists.
3. Keep quote escalation independently callable and require the named series, vintage or reference period, weight, cap and floor, and buyer policy for the verdict. Benchmark sourcing and disposition accuracy on independently chosen entities and contracts, including namesakes and unsupported markets. Use those cases to calibrate identity and decision confidence. Ship with pinned snapshots, traceable refreshes, and measured cached and uncached runs.

**After changes · 8.26 weighted** (Accuracy 8.0, Value 8.3, Trust 8.7, Build 8.3). The remaining ceiling is how much of real prequalification the available evidence can answer.

## Higher-scoring variant · Switchgear release and priority

Build around Y as a focused Track 03 suite. One callable specialist verifies release readiness and returns the controlling package, configuration, authority, exceptions, and exact missing evidence. A second uses that result with Amber’s required-on-site date, the project calendar, and the supplier’s documented lead time and transit assumptions. It calculates the release window, ranks packages by time remaining, and returns the next action and owner. Borrow X’s as-of evidence and invalidation on revised records. If a supplier date or schedule assumption is missing, Amber can still use the readiness verdict and send the scheduling question to the responsible role.

| Accuracy | Customer value | Trust | Build | Differentiation | Weighted |
|---:|---:|---:|---:|---:|---:|
| 8.9 | 9.6 | 9.2 | 8.9 | 8.6 | **9.17** |

The gain comes from telling buyers which release exception to clear first, with the underlying authority and timing evidence available to Amber independently. The extra schedule integration slightly lowers Build. I would revisit 9.17 if blind tests showed frequent ambiguity in controlling approvals or unavailable supplier timing evidence. At this evidence level, I would give no design a 9.0 **Accuracy** rating.

Public checks were bounded and conducted on 2 December 2026. I used direct publisher and agency documents and searched GitHub for “Kaya AI Grand Challenge,” “amber-lens,” “keystone kaya,” and “BidBench.” ABB manual, GeM packing-breakup, and equipment-addendum searches did not resolve the exact documents cited in the packet. Competitor findings reflect public descriptions, and the judge inputs above are hypothetical.
