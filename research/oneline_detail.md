# OneLine: detailed concept (Idea A)

This adds detail to the summary of Idea A in `IDEATION.md`.

## Track

Track 03: Vertical Agents (Amber sub-agents). OneLine is a suite of specialists, and the brief explicitly invites teams to "add specialists we haven't listed". It also matches the brief's "document understanding: reading specs, drawings ... beyond basic OCR" item.

| OneLine specialist | Listed in the brief? |
|---|---|
| SLD takeoff (drawing to equipment graph) | New |
| Electrical consistency check (catches drawing errors) | New |
| Spec compliance of the takeoff against the Division 26 spec (for example, the spec says 65 kAIC but the drawing says 42 kAIC, citing both documents) | Listed (spec compliance) |
| Lead time prediction (P10/P50/P90) | Listed |
| Schedule and delivery risk (order-by dates, items already late) | Listed |
| Revision diff (a drawing revision change that needs a change order) | New, stretch goal |

## Input and output

**Input:** SLD sheets as a PDF. Optionally the equipment schedule and the Division 26 spec. The energization date.

**Output:**
1. **Equipment graph.** Each node and edge carries attributes, and each attribute is cited with a page, a bounding box and a crop of the drawing.
2. **Takeoff.** Procurement packages with quantities and key ratings.
3. **Drawing error flags** from physics checks. Example: T-2 is 3000 kVA with a 480 V secondary, so FLA = 3000·1000 / (√3·480) ≈ 3608 A. It feeds SWBD-2, whose main bus is 3000 A. The bus is undersized, so the item goes to engineer review before ordering.
4. **Lead-time ranges.** P10, P50 and P90 per package, from cited public market data.
5. **P&D log with order-by dates.** Example: energization 2028-06-30, minus 10 weeks for install and test, minus 2 weeks delivery buffer, minus 4 weeks submittal review, minus 60 weeks P80 lead time, gives an order-by date of 2027-01-15.
6. **Revision diff** (stretch goal).

Example output for one node:
```json
{
  "id": "T-2",
  "type": "transformer",
  "rating_kva": {"value": 3000, "source": {"page": 2, "bbox": [412, 188, 470, 204]}},
  "secondary_v": {"value": 480, "source": {"page": 2, "bbox": [412, 206, 460, 220]}},
  "feeds": ["SWBD-2"],
  "checks": [{"rule": "bus_ampacity", "status": "fail", "detail": "3608 A FLA > 3000 A bus"}],
  "confidence": 0.93,
  "needs_human": true,
  "reason": "drawing conflict, not extraction doubt"
}
```

## How it works: "the model reads, the code decides"

1. **Vector geometry.** PyMuPDF `get_drawings()` returns line segments, and `get_text("dict")` returns text spans with coordinates. Wires and labels come from geometry, not from the model.
2. **Symbol classification.** Geometric primitives are clustered into symbol candidates. A VLM (Claude or Gemini) classifies only the crop, choosing from a closed label set: breaker, transformer, generator, ATS, UPS, PDU, switchgear, busway, meter.
3. **Graph.** Wire segments are snapped together with union-find to form edges. Each label attaches to its nearest symbol by layout.
4. **Physics verifier.** Checks cover the voltage chain across transformers, kVA against amps, breaker trip ≤ frame, bus ampacity against the main, kAIC ≥ available fault current, redundancy patterns, and generator/ATS coverage. A failure means either an extraction error (send to a human) or a real drawing error (a valuable finding).
5. **Confidence from evidence.** Combines geometry-text agreement, agreement between two VLM runs or models, physics pass, and a match against the equipment schedule. It is not the model's self-rating. Low confidence sets `needs_human`.
6. **Forecasting and backward scheduling** produce the P&D log.

Every step is a standalone MCP tool sharing one `oneline/1.0` JSON envelope. The takeoff can feed other teams' bid-leveling and compliance tools.

## Evaluation (accuracy carries 40% of the score)

- **Synthetic SLD generator.** Random but realistic data center power topologies (utility → MV switchgear → transformers → LV switchboards → UPS → PDUs, plus generators and ATS), rendered as vector PDFs in several drawing styles, with exact ground truth.
- **Real drawings.** 3 to 5 public SLDs (utility interconnection filings, government or university bid sets), labeled by hand.
- **Metrics:** equipment precision and recall, rating accuracy, edge F1, abstention rate, ECE, and order-by date error. Misses are published.

## Demo (5 minutes or less)

Drop in a 3-sheet SLD. The graph overlays the drawing. Click T-2 to see its crop, its JSON and the bus-mismatch flag. Open the P&D log, which shows the order-by dates and items already late. Claude Desktop, acting as Amber, calls the MCP tools live. End on the accuracy table from unseen drawings.

## Team and time

- **Build window:** 3 to 6 December 2026, about 3.5 days. The deadline is 6 December, 23:45 IST.
- **Team:** 2 to 4 people. Roles: (1) parser and graph; (2) VLM work and the eval generator; (3) physics checks, lead time, P&D log and the MCP server; (4) UI, video, deck and README.
- **Cut order if time runs short:** revision diff first, then the scan/raster path, then RFQ drafting.

## Known risks

- Real data center SLDs are rarely public.
- Judges (the Kaya team, who run SLD analysis as a paid service, plus Edition 1 winners) may test with their own complex multi-sheet SLDs, IEC versus IEEE symbols, or scans.
- The electrical rules need domain knowledge.
- Competitors started on 9 November.
