# Shortlist packet: three candidate entries

These are three candidate designs for the Kaya AI Grand Challenge (Edition 2). Each must meet every mandatory entry rule in the brief:
- an MCP server
- structured JSON output
- a source for every answer
- a confidence score, with hand-off to a human when unsure
- no fabrication
- easy setup
- named models, with cost and latency per run

The designs are presented in no particular order. Build time should be treated as unlimited, and all data rules still apply: public data, or synthetic data the team creates and labels as synthetic.

---

## Candidate X: Staging Check (Track 02, Contextual Intelligence)

**Problem chosen.** Verify that every separately shipped piece needed for a scheduled installation can actually be picked from storage before a crew is committed. The pieces include switchgear shipping splits, splice kits and accessories.

**User.** A superintendent makes the staging call. A materials coordinator resolves any exception.

**Input.** Amber calls `assess_staging` with these items:
- project ID, work-package ID and an "as of" time
- the current PO
- the schedule activity
- the approved packing-list revision (CSV, JSON, or a supplier PDF with tables)
- the valid pick zones
- the site freshness policy
- phone photos, with capture time and the zone marker in view

**Output.** One of three dispositions:
- `verified_for_pick`: the complete current set has fresh evidence in permitted zones. The result carries an expiry time.
- `blocked`: an authoritative record proves a blocker.
- `needs_human`: the role, the evidence needed and the affected activity are named. Example: "retake the accessory label with its zone marker in view."

Every unit is cited to its manifest row (file hash, page, table, row) and to a photo crop.

**How it works.**
- **Expected set.** The agent builds the expected set from the controlling records, extracting native PDF text and using OCR for scans. A required unit is kept separate from the container that holds it.
- **Local perception.** Barcodes are read with ZXing-C++, fixed zone markers with AprilTag, and labels with PaddleOCR PP-OCRv5. Uncertain readings are kept as candidates.
- **Location history.** An append-only log of observations records where each unit was seen and when, using GS1 EPCIS concepts such as object events and aggregation. A duplicate scan of the same unit counts once.
- **Global assignment.** An OR-Tools CP-SAT model matches manifest lines to physical units, with constraints on cardinality, container membership, zone and freshness. The solver also checks whether a different feasible assignment would change the answer. If one would, the agent asks for the single photo that settles it.
- **Calibration.** Confidence is calibrated on a separate set. Conformal risk control is considered for setting thresholds.
- **Runtime.** It runs locally in a pinned container at about $0 in model API cost. The latency target is 5–30 s for 10 photos.

**Data.** There is no public joined dataset of packing lists, crate photos and storage moves. The team creates synthetic packing lists, POs and schedules, and photographs real cardboard props carrying those synthetic identities. Public references:
- ABB MNS-SG installation manual: shipping splits and checking against packing lists
- an India GeM tender spec that requires a packing break-up
- GS1 EPCIS JSON examples
- the ParcelBar barcode images

**Evaluation.**
- Sealed cases are written by independent authors, with the first run frozen.
- Example accuracy bar: 115 correct, 5 appropriate hand-offs and 0 wrong out of 120 independent cases, which gives about a 91.4% one-sided lower bound.
- A practitioner time comparison.
- Judges can bring their own photos or move a carton between zones live.

**Overlap.** Bankai and Amber Lens already check nameplates, gate deliveries, partial shipments and equipment-to-room location. Bankai explicitly excludes storage lookup. PASSAGE models move-in logistics.

---

## Candidate Y: Release Check (Track 03, Vertical Agents)

**Job.** Decide whether the buyer can request release to manufacture for an equipment package. This means verifying the prerequisites first: the current PO revision, the exact approved submittal revision and configuration, the scope, and that the person who approved it had the authority to do so.

**User.** The buyer or procurement manager. A project engineer signs off.

**Input.** The PO and its revisions. Submittal transmittals with their stamped dispositions ("approved", "approved as noted", "revise and resubmit"). Spec sections. Project addenda. An authority matrix stating who can approve what.

**Output.** A list of prerequisites, each marked satisfied or unresolved, with the version that controls it. A disposition of ready to request release, blocked, or needs human. The conditions a buyer and an engineer must sign off.

**How it works.** An evidence graph links the exact configuration to the approval version and the PO version, with explicit supersession and signed dispositions. Contract clauses such as FAR 52.236-21 on shop drawings feed the rules. Deterministic checks are run against the authority matrix.

**Data.** Public contract wording and real addenda are available, such as Pennsylvania DGS and Tuscaloosa switchgear and generator addenda. Normalized approval histories and paired PO versions have to be authored by the team as synthetic data.

**Overlap.** Several Track 03 suites (Keystone, BidBench, Amber Procurement Specialists) check submittals against specs. None decides release to manufacture from revision and authority evidence.

---

## Candidate Z: Vendor and commercial risk desk (Track 03, Vertical Agents)

**Job.** Answer "can we invite or trust this vendor, and is the price risk acceptable?" for a real, named company. The answer is a pre-qualification scorecard of pass, flag or fail per criterion. Every fact cites an authoritative public record, with its ID, URL and retrieval date.

**User.** The procurement manager, or a GC's pre-qualification and safety team.

**Specialists.** Each specialist is an MCP tool with a shared schema.

| Specialist | What it does | Public sources |
|---|---|---|
| `resolve_entity` | Matches a name and location to registry identifiers. Ambiguous matches return candidates for a person to choose. | OSHA establishment ID, SAM UEI, USAspending recipient, SEC CIK, EPA ECHO ID, state license number |
| `safety_record` | Computes the actual TRIR/DART per establishment and year from OSHA 300A filings, compares them with the BLS SOII benchmark for the same NAICS code, and lists OSHA inspections, citations (serious, willful, repeat) and penalties. | OSHA Injury Tracking Application public CSVs, DOL enforcement data / DOL Open Data Portal v4, BLS SOII |
| `integrity_check` | Checks for active federal exclusion or debarment, wage-and-hour violations and EPA compliance problems. | SAM.gov Exclusions API and public extract, DOL WHD data, EPA ECHO |
| `license_and_bond` | Checks license status, classification, expiry, contractor bond and workers' compensation, and whether the surety is Treasury-listed. | CSLB master list (free CSV with bond and WC fields), Texas TDLR license data, Treasury Circular 570 |
| `financial_signal` | Ratios and revenue trend for public companies from XBRL company facts. For private firms, federal award history as evidence of capacity. | SEC EDGAR API, USAspending API |
| `discover_vendors` | Ranks real firms by NAICS code and region, each with sources. | OSHA establishments, SAM entities, USAspending, CSLB lists by classification and county |
| `escalation_exposure` | Extracts metal-adder and price-index clauses from quotes, then computes exposure ranges from public index series. | BLS PPI, FRED |

**Rules.** A company missing from a dataset is never reported as "safe". Thresholds for pass, flag and fail come from a policy the user can edit. Coverage gaps are stated, for example: OSHA ITA covers only establishments above certain size thresholds, and state license data starts with CA and TX.

**Data.** All facts come from public government registries, cached locally from bulk downloads for reproducibility. The SAM personal API key is limited to 10 requests a day, so the public extract is used instead.

**Overlap.** Visible Track 03 pre-qualification tools work from synthetic vendor packets or registries the team supplies. One repository uses USAspending for discovery. Generic OSHA and SAM MCP tools exist commercially, for example on Apify, but none is built for construction pre-qualification.
