# Claude's parallel topic research

2 December 2026. Written while Sol was working on the same question. It uses the same scoring standard given to Sol:
- **Accuracy ≥ 9** means at least 90% correct on inputs the judges choose themselves, with the agent abstaining rather than answering wrongly on the rest.
- Build time is not counted.
- Every data and entry rule from the brief still applies.

## The key insight from the OneLine review

Accuracy carries 40% of the score, and the judges choose the test inputs. That means the idea that can score highest is one where **the right answer to whatever a judge asks comes from authoritative public sources**, so the agent can check every answer instead of guessing. This rules out:
- ideas that depend on data we cannot get, such as real data center drawings;
- ideas where judges' inputs could vary without limit, such as an agent that handles any job.

## New candidates

### M1. Vetted: vendor intelligence from authoritative public registries (Track 03)

**Job.** The user names a real company: "Can we invite Acme Electric to bid the 480 V switchgear install in Texas?" The agent returns a pre-qualification scorecard with **pass, flag or fail** on each criterion. Every fact links to the government record it came from, with the retrieval date.

**Specialists in the suite (all MCP tools, one shared schema):**

| Specialist | What it does | Authoritative public data it uses |
|---|---|---|
| `resolve_entity` | Matches a company name and location to the same business in each registry. Ambiguous matches go to a person to choose. | Registry identifiers: OSHA establishment ID, SAM UEI, USAspending recipient, SEC EDGAR CIK, EPA ECHO facility ID, state license number |
| `safety_record` | Computes the actual TRIR/DART per establishment and year from OSHA 300A filings, compares it with the BLS industry benchmark for the same NAICS code, and lists OSHA citations (serious, willful, repeat) and penalties | [OSHA ITA establishment data](https://www.osha.gov/Establishment-Specific-Injury-and-Illness-Data) (CSV), DOL enforcement data / DOL Open Data Portal v4 (free key), [BLS SOII](https://www.bls.gov/news.release/osh.htm) |
| `integrity_check` | Checks for active federal debarment or exclusion, wage-and-hour violations and environmental violations | [SAM.gov Exclusions API](https://open.gsa.gov/api/exclusions-api) plus the public bulk extract, DOL WHD data, EPA ECHO |
| `license_and_bond` | Checks license status, classification, expiry, contractor bond and workers' compensation, and whether the surety appears on the Treasury list | [CSLB master list](https://www.cslb.ca.gov/OnlineServices/DataPortal/ContractorList) (free CSV with bond and WC fields), the Texas TDLR license data, [Treasury Circular 570](https://www.fiscal.treasury.gov/surety-bonds/list-certified-companies.html) |
| `financial_signal` | Liquidity, leverage and revenue trend for public companies. For private firms it shows federal contract history as evidence of capacity. | SEC EDGAR XBRL company facts API, USAspending API |
| `discover_vendors` | Finds real firms by NAICS code and region and ranks them, citing a source for each | OSHA establishments by NAICS and county, SAM entities, USAspending recipients, CSLB lists by classification and county |
| `monitor` (Round 2) | Watches for new citations, new exclusions and license lapses on vendors already approved | The same registries, checked on a schedule |

**Why accuracy can reach 9 or higher.** A judge can type any real vendor. Every fact is a lookup in an authoritative registry, not something the model infers. The model's only job is entity resolution, meaning deciding which registry record is the same company, and wording the reasons. When a match is ambiguous, the agent abstains with a list of candidates.

**Why trust can reach 9.5.** Every row cites a registry record with its URL, ID and retrieval date. The agent states that a company missing from a dataset does not mean it is safe, a caution OSHA itself publishes.

**Customer value is about 8 to 8.5.** Before inviting a firm to bid, GCs (Kaya's customers, such as Turner and Suffolk) and data center owners check licensing, safety, finances and legal history. That takes days of manual registry lookups, and the brief lists this exact job. The limit is that it is not Kaya's core equipment workflow.

**Differentiation is about 8.5.** Pre-qualification in visible competitor repos uses synthetic vendor documents or registries the team supplied (Amber Procurement Specialists, Pharos, Amber-Veritas). One repo uses USAspending for discovery only. None computes TRIR from OSHA 300A filings or checks real debarment, license, bond or surety records. Generic OSHA and SAM MCP actors exist on Apify, but none is built for construction pre-qualification.

**Risks.**
- SAM's personal API key allows 10 requests a day. The public bulk extract avoids this.
- OSHA ITA covers only establishments above certain size thresholds. Gaps are reported, never filled in.
- Entity resolution is the main source of error. It uses scored candidates, and anything below the threshold goes to a person to choose.
- State license coverage starts with CA and TX.

**Estimate:** accuracy 9.0, customer value 8.0, trust 9.5, build 9.0. **Weighted 8.80.**

### M2. LinkLog: build the P&D log from systems that never talk to each other (Track 03, new specialist)

**Job.** Take messy exports: P6 XER or MS Project schedule, a submittal log in xlsx, a PO log, delivery emails and spec sections. Link each long-lead item across all of them, and produce Kaya-style procurement and delivery (P&D) log rows. Each link carries match evidence. Gaps get flagged, for example: "AHU-3 has a schedule activity but no PO."

**Score.** Customer value is 9.5, since it automates the Suffolk case-study workflow directly, and differentiation is high. Accuracy is the problem: judges' own exports are messy and varied, and the only realistic training and test data is synthetic. Public XER datasets exist (Virginia Tech, Cambridge, Mendeley) but have no matching POs or submittals. **Accuracy 7.5, customer value 9.5, trust 9, build 8.5. Weighted 8.4.**

### M3. Escalation Watch: price-adjustment exposure from metal adders and PPI indices (Track 03, new specialist)

**Job.** Read the escalation and metal-adder clauses in vendor quotes ("copper adder based on COMEX at ship date", "price subject to PPI 1175"). Compute the exposure from public index series (BLS PPI, FRED) as an honest range, and compare each vendor's escalation terms.

**Score.** The arithmetic is deterministic and the index data is authoritative. Clause extraction from text PDFs is a strength of current LLMs. The job is narrow. **Accuracy 9.0, customer value 7.5, trust 9.0, build 9.0. Weighted 8.55.**

### M4. Combination: "Vendor and commercial risk desk" = M1 + M3 (Track 03 suite)

Every other team covers bids, compliance, lead time and delivery risk with synthetic data. This suite covers the other half of a buying decision, **whether to trust this vendor and this price**, using authoritative public data. It also feeds other teams' bid-leveling outputs, because the shared schema accepts their vendor IDs. Breadth plus depth, both on real data, is what the brief asks of a Track 03 suite.

**Estimate:** accuracy 9.0, customer value 8.5, trust 9.5, build 8.5. **Weighted 8.90.** This is the strongest of my candidates. It reaches 9 only if customer value reaches 9. That would take a Kaya-specific hook: a pre-qualification gate built into Amber's RFQ step, plus a demo on real data-center-relevant firms (electrical contractors and switchgear manufacturers).

## Ideas considered and dropped

| Idea | Reason |
|---|---|
| Quote intake with lead-time basis normalizer (ARO, after approved drawings, ex-works) | Valuable, but overlaps heavily with existing bid-leveling repos (Keystone, BidBench, Pharos) |
| Tariff and Buy America (BABA) exposure | HTS classification is disputed even among experts, so ≥90% accuracy is not credible |
| Lead-time nowcasting from public signals | Public figures conflict (switchgear 44 versus 52–80 weeks, GSU transformers above 160 weeks), and there is no ground truth for a calibrated range |
| Install readiness from site photos | Accuracy depends on photo conditions. Crowded by Bankai and Amber Lens. |
| Conductor that orchestrates other teams' MCP servers | Licensing of their code is unclear, and the "original work" rule applies |

## Sources checked today

- OSHA ITA data: https://www.osha.gov/Establishment-Specific-Injury-and-Illness-Data
- DOL enforcement data and API status: https://enforcedata.dol.gov/views/faq.php
- SAM Exclusions API: https://open.gsa.gov/api/exclusions-api
- SAM Entity API: https://open.gsa.gov/api/entity-api
- CSLB master list: https://www.cslb.ca.gov/OnlineServices/DataPortal/ContractorList
- Treasury Circular 570: https://www.fiscal.treasury.gov/surety-bonds/list-certified-companies.html
- BLS SOII: https://www.bls.gov/news.release/osh.htm
- Competitor vendor code paths, checked through the GitHub API: `amber/vendors.py` (Amaan-Khan-09), `src/amber_agents/vendor_discovery.py` (pavanchowdary-2612), `pharos/vendors.py` (kittu181707), `src/specialists/vendor_risk.py` (ojha2iitian)
- Public schedule datasets: https://data.lib.vt.edu/articles/dataset/Primavera_P6_Schedules/14099552, https://data.mendeley.com/datasets/9g5ntn3n4f/1
- Lead-time context: https://pv-magazine-usa.com/2026/05/11/u-s-transformer-market/, https://www.industrialsage.com/switchgear-lead-times-2026/
