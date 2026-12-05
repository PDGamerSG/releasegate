/*
  SYNTHETIC PREVIEW DATA. Project Alpha is a fictional 96 MW data center campus.

  These are hand-written `releasegate/1.0` envelopes that show the interface what the
  engine will return for the Alpha document set. They are NOT engine output: the rules
  engine (M3) and the decision endpoints (RG-064) do not exist yet. Quotes, pages and
  boxes are read from the generated Alpha PDFs, and release windows follow SPEC §7.1.
  Once RG-064 lands, the app reads live envelopes and this file goes away.
*/
import type {
  ConfigRow,
  Evidence,
  Finding,
  Handoff,
  PackageView,
  ProjectView,
  WindowResult,
} from "@/lib/releasegate/view";
import { documents } from "./documents";

const AS_OF = "2026-12-07T09:00:00+05:30";

function sha(docId: string): string {
  const doc = documents[docId];
  if (!doc) throw new Error(`Unknown preview document ${docId}`);
  return doc.sha256;
}

/** A citation to a region of a PDF page. */
function pdf(docId: string, page: number, bbox: [number, number, number, number], quote: string, method: Evidence["method"] = "native_text"): Evidence {
  return { kind: "document", doc_id: docId, sha256: sha(docId), page, bbox, quote, method };
}

/** A citation to the body of an email. */
function mail(docId: string, quote: string): Evidence {
  return { kind: "document", doc_id: docId, sha256: sha(docId), locator: "body", quote, method: "email" };
}

/** A citation to a spreadsheet row. */
function row(docId: string, sheet: string, rowNumber: number, column: string, quote: string): Evidence {
  return { kind: "document", doc_id: docId, sha256: sha(docId), sheet, row: rowNumber, column, quote, method: "spreadsheet" };
}

function policy(source: string, quote: string): Evidence {
  return { kind: "policy", source: `policies/alpha.yaml, ${source}`, quote };
}

function input(source: string, quote: string): Evidence {
  return { kind: "input", source, quote };
}

/** Preview packages in a fixed order, which numbers their run ids. */
const RUN_ORDER = ["SWGR-A", "SWBD-1", "XFMR-2", "SWGR-B", "GEN-1", "UPS-1"];

/**
  A fixed `run_<ULID>` id for one preview envelope, so every envelope meets the
  `releasegate/1.0` contract and can be sent to the API as it is.
*/
function runId(kind: "readiness" | "window", tag: string): string {
  const n = RUN_ORDER.indexOf(tag);
  if (n < 0) throw new Error(`Unknown preview package ${tag}`);
  return `run_01KC00SYNTHPREV000000000${kind === "readiness" ? "R" : "W"}${n}`;
}

const EOR_AUTHORITY = row("authority-matrix", "Authority matrix", 7, "Approve submittals", "Bram Zielinski");
const NO_ADDENDA = input("Alpha document set index", "No addendum documents in the set");
const ALL_CITED = input("Proof trace", "Every applied rule cites a source");
const NO_EARLY_RELEASE = input("Alpha document set index", "No early release authorization in the set for this package");
/** R9 on a full release: no exception is claimed, so the rule passes on the document index. */
const FULL_RELEASE: Finding = { rule: "R9", status: "pass", detail: "No early or partial release is claimed: the package is released in full.", evidence: [NO_EARLY_RELEASE] };
const BUFFER = policy("window.site_buffer_days", "site_buffer_days: 14");

function windowEnvelope(
  tag: string,
  result: WindowResult,
  summary: string,
  findings: Finding[],
  status: "ok" | "needs_human" = "ok",
  handoff: Handoff | null = null,
): PackageView["window"] {
  return {
    schema: "releasegate/1.0",
    tool: "compute_release_window",
    run_id: runId("window", tag),
    as_of: AS_OF,
    project_id: "ALPHA",
    package_id: tag,
    synthetic_data: true,
    status,
    confidence: status === "ok" ? 0.95 : 0.4,
    confidence_basis: status === "ok" ? ["grounded_all_fields", "deterministic_rules"] : ["missing_clock_basis"],
    summary,
    findings,
    handoff,
    model_usage: [],
    result,
  };
}

function cfg(
  attribute: string,
  label: string,
  po: [string | null, Evidence?],
  submittal: [string | null, Evidence?],
  state: ConfigRow["state"],
  critical = true,
  note?: string,
): ConfigRow {
  return {
    attribute,
    label,
    critical,
    po: { value: po[0], evidence: po[1] },
    submittal: { value: submittal[0], evidence: submittal[1] },
    state,
    note,
  };
}

/* ------------------------------------------------------------------ SWGR-A */

const swgrA: PackageView = {
  tag: "SWGR-A",
  type: "Switchgear",
  description: "480 V main switchgear lineup, six sections",
  spec_section: "26 23 00",
  supplier: "Thornbury Cross Energy Apparatus",
  po: "PO-ALPHA-1001 Rev 3",
  submittal: "26 23 00-003 Rev B",
  ofci: false,
  readiness: {
    schema: "releasegate/1.0",
    tool: "check_release_readiness",
    run_id: runId("readiness", "SWGR-A"),
    as_of: AS_OF,
    project_id: "ALPHA",
    package_id: "SWGR-A",
    synthetic_data: true,
    status: "blocked",
    confidence: 0.93,
    confidence_basis: ["grounded_all_fields", "native_text_layer", "deterministic_rules"],
    summary:
      "PO Rev 3 raised the main bus and main breaker to 4000 A after Rev B was approved at 3200 A. The Engineer of Record must approve a resubmittal before release.",
    findings: [
      {
        rule: "R1",
        status: "pass",
        detail: "PO-ALPHA-1001 Rev 3, issued 2026-10-19, is executed and supersedes Revs 0 to 2.",
        evidence: [
          pdf("po-alpha-1001-r3", 1, [500, 79, 555, 94], "Revision 3"),
          pdf("po-alpha-1001-r3", 1, [424, 127, 459, 139], "Executed"),
          pdf("po-alpha-1001-r3", 2, [51, 349, 402, 361], "Authorized signature: /s/ Carys Yardley, Procurement Manager, signed 2026-10-19"),
        ],
      },
      {
        rule: "R2",
        status: "pass",
        detail: "Rev B is the latest revision of submittal 26 23 00-003 and carries its own review stamp.",
        evidence: [pdf("sub-262300-003-rb", 1, [506, 152, 614, 161], "Submittal No. 26 23 00-003  Rev B")],
      },
      {
        rule: "R3",
        status: "pass",
        detail: "Rev B was stamped No Exceptions Taken by the Engineer of Record on 2026-08-14.",
        evidence: [
          pdf("sub-262300-003-rb", 1, [506, 71, 607, 82], "[X] NO EXCEPTIONS TAKEN"),
          pdf("sub-262300-003-rb", 1, [506, 142, 560, 152], "Date: 2026-08-14"),
        ],
      },
      {
        rule: "R4",
        status: "pass",
        detail: "Rev B was approved without exceptions, so no review notes are open on the controlling revision.",
        evidence: [pdf("sub-262300-003-rb", 1, [506, 71, 607, 82], "[X] NO EXCEPTIONS TAKEN")],
      },
      {
        rule: "R5",
        status: "fail",
        code: "main_bus_ampacity",
        detail: "Main bus ampacity: PO Rev 3 = 4000 A; approved submittal Rev B = 3200 A. The PO changed on 2026-10-19, after approval on 2026-08-14.",
        evidence: [
          pdf("po-alpha-1001-r3", 1, [54, 558, 247, 569], "Main bus ampacity 4000 A"),
          pdf("sub-262300-003-rb", 2, [43, 131, 207, 142], "Main bus ampacity 3200 A"),
          pdf("po-alpha-1001-r3", 2, [51, 242, 252, 254], "- Main bus ampacity changed from 3200 A to 4000 A."),
        ],
      },
      {
        rule: "R5",
        status: "fail",
        code: "main_breaker_frame",
        detail: "Main breaker frame: PO Rev 3 = 4000AF; approved submittal Rev B = 3200AF.",
        evidence: [
          pdf("po-alpha-1001-r3", 1, [54, 591, 250, 603], "Main breaker frame 4000AF"),
          pdf("sub-262300-003-rb", 2, [43, 164, 210, 176], "Main breaker frame 3200AF"),
        ],
      },
      {
        rule: "R5",
        status: "fail",
        code: "main_breaker_trip",
        detail: "Main breaker trip: PO Rev 3 = 4000AT; approved submittal Rev B = 3200AT.",
        evidence: [
          pdf("po-alpha-1001-r3", 1, [54, 608, 250, 619], "Main breaker trip 4000AT"),
          pdf("sub-262300-003-rb", 2, [43, 181, 210, 192], "Main breaker trip 3200AT"),
        ],
      },
      {
        rule: "R6",
        status: "pass",
        detail: "Bram Zielinski signed as Engineer of Record and holds submittal approval authority from 2026-03-16, with no value limit.",
        evidence: [pdf("sub-262300-003-rb", 1, [506, 123, 594, 132], "Reviewed by: Bram Zielinski"), EOR_AUTHORITY],
      },
      { rule: "R7", status: "pass", detail: "No addendum in the document set is dated after the 2026-08-14 approval.", evidence: [NO_ADDENDA] },
      {
        rule: "R8",
        status: "pass",
        detail: "The executed PO confirms the price, as the Alpha policy requires.",
        evidence: [pdf("po-alpha-1001-r3", 1, [92, 449, 545, 460], "Order total USD 1,268,500.00"), policy("commercial.require_confirmed_price", "require_confirmed_price: true")],
      },
      { rule: "R10", status: "pass", detail: "Every applied rule cites a source document.", evidence: [ALL_CITED] },
    ],
    handoff: {
      role: "engineer_of_record",
      rule: "R5",
      reason: "PO Rev 3 raised the main bus and main breaker to 4000 A after Rev B was approved at 3200 A.",
      evidence_needed:
        "An approved resubmittal of 26 23 00-003 that shows the PO Rev 3 configuration: 4000 A main bus, 4000AF frame and 4000AT trip.",
      question: "Can you review a Rev C resubmittal showing the 4000 A main bus and main breaker before 14 December?",
      due_date: "2026-12-14",
    },
    model_usage: [],
  },
  window: windowEnvelope(
    "SWGR-A",
    {
      clock_basis: "from_release",
      week_type: "calendar",
      lead_time_weeks: [38, 44],
      ros_date: "2027-11-15",
      transit_days: 12,
      transit_source: "quote",
      site_buffer_days: 14,
      latest_release: "2026-12-16",
      optimistic_release: "2027-01-27",
      slack_days: 9,
      optimistic_slack_days: 51,
    },
    "Latest safe release is 16 December 2026, 9 days from now.",
    [
      { rule: "lead_time", status: "pass", detail: "38 to 44 calendar weeks after release to manufacture.", evidence: [pdf("quote-q-sg-2231", 1, [182, 295, 385, 307], "38-44 calendar weeks after release to manufacture")] },
      { rule: "transit", status: "pass", detail: "12 calendar days, from the quote.", evidence: [pdf("quote-q-sg-2231", 1, [182, 329, 250, 341], "12 calendar days")] },
      { rule: "ros", status: "pass", detail: "Required on site 15 November 2027.", evidence: [pdf("po-alpha-1001-r3", 1, [341, 171, 467, 183], "Required on site 2027-11-15")] },
      { rule: "site_buffer", status: "pass", detail: "14 days for receiving and inspection, from policy.", evidence: [BUFFER] },
    ],
  ),
  config: [
    cfg("system_voltage", "System voltage", ["480Y/277V", pdf("po-alpha-1001-r3", 1, [54, 508, 262, 520], "System voltage 480Y/277V")], ["480Y/277V", pdf("sub-262300-003-rb", 2, [43, 81, 222, 93], "System voltage 480Y/277V")], "match"),
    cfg("main_bus_ampacity", "Main bus ampacity", ["4000 A", pdf("po-alpha-1001-r3", 1, [54, 558, 247, 569], "Main bus ampacity 4000 A")], ["3200 A", pdf("sub-262300-003-rb", 2, [43, 131, 207, 142], "Main bus ampacity 3200 A")], "changed_after_approval", true, "Changed by PO Rev 3 on 2026-10-19"),
    cfg("bus_material", "Bus material", ["Silver-plated copper", pdf("po-alpha-1001-r3", 1, [54, 574, 295, 586], "Bus material Silver-plated copper")], ["Silver-plated copper", pdf("sub-262300-003-rb", 2, [43, 147, 256, 159], "Bus material Silver-plated copper")], "match"),
    cfg("main_breaker_frame", "Main breaker frame", ["4000AF", pdf("po-alpha-1001-r3", 1, [54, 591, 250, 603], "Main breaker frame 4000AF")], ["3200AF", pdf("sub-262300-003-rb", 2, [43, 164, 210, 176], "Main breaker frame 3200AF")], "changed_after_approval", true, "Changed by PO Rev 3 on 2026-10-19"),
    cfg("main_breaker_trip", "Main breaker trip", ["4000AT", pdf("po-alpha-1001-r3", 1, [54, 608, 250, 619], "Main breaker trip 4000AT")], ["3200AT", pdf("sub-262300-003-rb", 2, [43, 181, 210, 192], "Main breaker trip 3200AT")], "changed_after_approval", true, "Changed by PO Rev 3 on 2026-10-19"),
    cfg("interrupting_rating", "Interrupting rating", ["65 kAIC", pdf("po-alpha-1001-r3", 1, [54, 641, 250, 653], "Interrupting rating 65 kAIC")], ["65 kAIC", pdf("sub-262300-003-rb", 2, [43, 214, 211, 226], "Interrupting rating 65 kAIC")], "match"),
    cfg("sccr", "Short-circuit current rating", ["65 kA SCCR", pdf("po-alpha-1001-r3", 1, [54, 657, 268, 669], "Short-circuit current rating 65 kA SCCR")], ["65 kA SCCR", pdf("sub-262300-003-rb", 2, [43, 231, 229, 242], "Short-circuit current rating 65 kA SCCR")], "match"),
    cfg("number_of_sections", "Number of sections", ["6", pdf("po-alpha-1001-r3", 1, [54, 691, 224, 702], "Number of sections 6")], ["6", pdf("sub-262300-003-rb", 3, [43, 81, 185, 93], "Number of sections 6")], "match"),
    cfg("enclosure", "Enclosure", ["NEMA 1", pdf("po-alpha-1001-r3", 2, [54, 70, 251, 82], "Enclosure NEMA 1")], ["NEMA 1", pdf("sub-262300-003-rb", 3, [43, 125, 212, 136], "Enclosure NEMA 1")], "match"),
    cfg("ul_listing", "UL listing", ["UL 1558", pdf("po-alpha-1001-r3", 2, [54, 87, 252, 98], "UL listing UL 1558")], ["UL 1558", pdf("sub-262300-003-rb", 3, [43, 141, 212, 153], "UL listing UL 1558")], "match"),
    cfg("ship_to", "Ship to", ["North laydown yard, gate 5", pdf("po-alpha-1001-r3", 2, [54, 170, 321, 181], "Ship to North laydown yard, gate 5")], ["Laydown yard, gate 3", pdf("sub-262300-003-rb", 3, [43, 225, 262, 236], "Ship to Laydown yard, gate 3")], "mismatch", false, "Not release-critical"),
    cfg("documentation", "Documentation", ["Four sets of O&M manuals", pdf("po-alpha-1001-r3", 2, [54, 203, 321, 215], "Documentation Four sets of O&M manuals")], ["Three sets of O&M manuals", pdf("sub-262300-003-rb", 3, [43, 258, 286, 269], "Documentation Three sets of O&M manuals")], "mismatch", false, "Not release-critical"),
  ],
  priority: { rank: 1, next_action: "Get an approved resubmittal for the 4000 A configuration", owner_role: "engineer_of_record", due_date: "2026-12-14" },
  timeline: [
    { date: "2026-04-10", label: "Quote Q-SG-2231 received", doc_id: "quote-q-sg-2231" },
    { date: "2026-05-04", label: "PO-ALPHA-1001 Rev 0 issued" },
    { date: "2026-06-22", label: "Submittal Rev A issued" },
    { date: "2026-07-06", label: "Rev A returned Revise and Resubmit" },
    { date: "2026-07-27", label: "Submittal Rev B issued" },
    { date: "2026-08-14", label: "Rev B stamped No Exceptions Taken", doc_id: "sub-262300-003-rb", effect: "Release allowed" },
    { date: "2026-10-19", label: "PO Rev 3 raises main bus and breaker to 4000 A", doc_id: "po-alpha-1001-r3", effect: "Ready became blocked (R5)" },
  ],
};

/* ------------------------------------------------------------------ XFMR-2 */

/** XFMR-2 waits on the supplier: the quote gives no clock basis, so neither the decision nor the window can close. */
const XFMR2_QUOTE: Handoff = {
  role: "supplier",
  rule: "R10",
  reason: "Quote Q-7731 does not state the lead-time clock basis, the week type or the transit time.",
  evidence_needed:
    "A written quote revision from Rowanbrae Energy Apparatus that states what starts the 30 to 36 week clock, whether the weeks are calendar or working weeks, and the transit time to site.",
  question:
    "For quote Q-7731, does the 30–36 week lead time start at purchase order, at drawing approval, or at release to manufacture? Are these calendar or working weeks, and what transit time should we plan from your factory to Fernhallow Data Park?",
  due_date: "2026-12-09",
};

const xfmr2: PackageView = {
  tag: "XFMR-2",
  type: "Transformer",
  description: "2500 kVA pad-mounted transformer",
  spec_section: "26 12 19",
  supplier: "Rowanbrae Energy Apparatus",
  po: "PO-ALPHA-1007 Amendment 00",
  submittal: "26 12 19-002 Rev A",
  ofci: false,
  readiness: {
    schema: "releasegate/1.0",
    tool: "check_release_readiness",
    run_id: runId("readiness", "XFMR-2"),
    as_of: AS_OF,
    project_id: "ALPHA",
    package_id: "XFMR-2",
    synthetic_data: true,
    status: "needs_human",
    confidence: 0.62,
    confidence_basis: ["grounded_all_fields", "native_text_layer", "missing_clock_basis"],
    summary:
      "Approvals and configuration are in order, but quote Q-7731 does not say what starts the 30 to 36 week clock. The release window cannot be computed until the supplier answers.",
    findings: [
      { rule: "R1", status: "pass", detail: "PO-ALPHA-1007 Amendment 00 is executed.", evidence: [pdf("po-alpha-1007-r0", 1, [150, 113, 445, 127], "Order No. PO-ALPHA-1007 Amendment No. 00 Dated May 18, 2026"), pdf("po-alpha-1007-r0", 2, [455, 59, 492, 73], "Executed")] },
      { rule: "R2", status: "pass", detail: "Rev A is the only revision of 26 12 19-002.", evidence: [pdf("sub-261219-002-ra", 1, [320, 177, 428, 187], "Submittal No. 26 12 19-002  Rev A")] },
      { rule: "R3", status: "pass", detail: "Stamped No Exceptions Taken on 17 July 2026.", evidence: [pdf("sub-261219-002-ra", 1, [371, 122, 502, 137], "NO EXCEPTIONS TAKEN"), pdf("sub-261219-002-ra", 1, [320, 168, 378, 177], "Date: 17 JUL 2026")] },
      { rule: "R4", status: "pass", detail: "Approved without exceptions, so there are no review notes.", evidence: [pdf("sub-261219-002-ra", 1, [371, 122, 502, 137], "NO EXCEPTIONS TAKEN")] },
      { rule: "R5", status: "pass", detail: "All six release-critical attributes match, including 2500 kVA, 13.8 kV delta primary and 5.75% impedance.", evidence: [pdf("po-alpha-1007-r0", 1, [60, 293, 270, 306], "Rating 2500 kVA"), pdf("sub-261219-002-ra", 1, [48, 307, 306, 320], "kVA rating 2500 kVA")] },
      { rule: "R6", status: "pass", detail: "Signed by Bram Zielinski, Engineer of Record, as the authority matrix allows.", evidence: [pdf("sub-261219-002-ra", 1, [320, 148, 408, 158], "Reviewed by: Bram Zielinski"), EOR_AUTHORITY] },
      { rule: "R7", status: "pass", detail: "No addendum in the document set is dated after the approval.", evidence: [NO_ADDENDA] },
      { rule: "R8", status: "pass", detail: "The executed PO confirms the price.", evidence: [pdf("po-alpha-1007-r0", 1, [108, 711, 489, 724], "Total order value USD 428,500.00")] },
      {
        rule: "R10",
        status: "unresolved",
        detail:
          "The quote gives 30 to 36 weeks but does not say whether the clock starts at order, at drawing approval or at release, or whether the weeks are calendar or working weeks. Transit time is not stated.",
        evidence: [pdf("quote-q-7731", 1, [62, 246, 523, 273], "Delivery: Approximately 30–36 weeks, subject to factory loading. Freight is excluded and transit time will be confirmed at order.")],
      },
    ],
    handoff: XFMR2_QUOTE,
    model_usage: [],
  },
  window: windowEnvelope(
    "XFMR-2",
    {
      clock_basis: "unstated",
      week_type: "unstated",
      lead_time_weeks: [30, 36],
      ros_date: "2027-09-15",
      transit_days: null,
      transit_source: "unknown",
      site_buffer_days: 14,
      latest_release: null,
      optimistic_release: null,
      slack_days: null,
      optimistic_slack_days: null,
    },
    "No window: the quote does not say what starts the clock. Ask the supplier.",
    [
      { rule: "lead_time", status: "unresolved", detail: "30 to 36 weeks with no clock basis and no week type.", evidence: [pdf("quote-q-7731", 1, [62, 246, 523, 260], "Delivery: Approximately 30–36 weeks, subject to factory loading. Freight is excluded and transit time will be")] },
      { rule: "ros", status: "pass", detail: "Required on site 15 September 2027.", evidence: [pdf("po-alpha-1007-r0", 1, [60, 245, 285, 258], "Delivery required by: September 15, 2027")] },
    ],
    "needs_human",
    XFMR2_QUOTE,
  ),
  config: [
    cfg("kva_rating", "kVA rating", ["2500 kVA", pdf("po-alpha-1007-r0", 1, [60, 293, 270, 306], "Rating 2500 kVA")], ["2500 kVA", pdf("sub-261219-002-ra", 1, [48, 307, 306, 320], "kVA rating 2500 kVA")], "match"),
    cfg("primary_voltage", "Primary voltage", ["13.8 kV delta", pdf("po-alpha-1007-r0", 1, [60, 311, 283, 325], "Primary 13.8 kV delta")], ["13.8 kV delta", pdf("sub-261219-002-ra", 1, [267, 325, 320, 337], "13.8 kV delta")], "match"),
    cfg("secondary_voltage", "Secondary voltage", ["480Y/277V", pdf("po-alpha-1007-r0", 1, [60, 330, 276, 343], "Secondary 480Y/277V")], ["480Y/277V", pdf("sub-261219-002-ra", 1, [267, 342, 312, 354], "480Y/277V")], "match"),
    cfg("winding", "Winding configuration", ["Dyn1", pdf("po-alpha-1007-r0", 1, [60, 348, 251, 362], "Winding Dyn1")], ["Dyn1", pdf("sub-261219-002-ra", 1, [267, 359, 288, 371], "Dyn1")], "match"),
    cfg("impedance", "Impedance", ["5.75%", pdf("po-alpha-1007-r0", 1, [60, 367, 254, 380], "Percent impedance 5.75%")], ["5.75%", pdf("sub-261219-002-ra", 1, [48, 376, 293, 389], "Impedance 5.75%")], "match"),
    cfg("frequency", "Frequency", ["60 Hz", pdf("po-alpha-1007-r0", 1, [60, 385, 253, 399], "Rated frequency 60 Hz")], ["60 Hz"], "match"),
  ],
  priority: { rank: 3, next_action: "Ask the supplier what starts the 30–36 week clock", owner_role: "buyer", due_date: "2026-12-09" },
  timeline: [
    { date: "2026-04-27", label: "Quote Q-7731 received", doc_id: "quote-q-7731" },
    { date: "2026-05-18", label: "PO-ALPHA-1007 Amendment 00 issued", doc_id: "po-alpha-1007-r0" },
    { date: "2026-06-29", label: "Submittal Rev A issued" },
    { date: "2026-07-17", label: "Rev A stamped No Exceptions Taken", doc_id: "sub-261219-002-ra", effect: "Needs a person: lead-time basis unknown" },
  ],
};

/* ------------------------------------------------------------------- UPS-1 */

const ups1: PackageView = {
  tag: "UPS-1",
  type: "UPS",
  description: "1250 kVA modular UPS",
  spec_section: "26 33 53",
  supplier: "Oakhaven Critical Power",
  po: "PO-ALPHA-1012 Rev 1",
  submittal: "26 33 53-001 Rev A",
  ofci: false,
  readiness: {
    schema: "releasegate/1.0",
    tool: "check_release_readiness",
    run_id: runId("readiness", "UPS-1"),
    as_of: AS_OF,
    project_id: "ALPHA",
    package_id: "UPS-1",
    synthetic_data: true,
    status: "ready",
    confidence: 0.95,
    confidence_basis: ["grounded_all_fields", "native_text_layer", "deterministic_rules"],
    summary:
      "Ready to release. Both review notes are non-blocking, and PO Rev 1 changed only the delivery point, which is not release-critical.",
    findings: [
      { rule: "R1", status: "pass", detail: "PO-ALPHA-1012 Rev 1 is executed. A second upload of the same file was recognized by its hash and ignored.", evidence: [pdf("po-alpha-1012-r1", 1, [500, 79, 555, 94], "Revision 1"), pdf("po-alpha-1012-r1", 1, [424, 127, 459, 139], "Executed")] },
      { rule: "R2", status: "pass", detail: "Rev A is the only revision of 26 33 53-001.", evidence: [pdf("sub-263353-001-ra", 1, [421, 544, 603, 554], "Submittal: 26 33 53-001    Rev: A    Date: 2026-07-06")] },
      { rule: "R3", status: "pass", detail: "Stamped “Furnish as corrected”, read as Approved as Noted, on 2026-07-24.", evidence: [pdf("sub-263353-001-ra", 1, [506, 82, 613, 92], "[X] FURNISH AS CORRECTED"), pdf("sub-263353-001-ra", 1, [506, 142, 560, 152], "Date: 2026-07-24")] },
      {
        rule: "R4",
        status: "pass",
        detail: "Two notes, both non-blocking under the Alpha policy: an editorial correction and a nameplate legend.",
        evidence: [
          pdf("comments-263353-001-ra", 1, [222, 228, 445, 252], "The project name is misspelled in the title block of every sheet."),
          pdf("comments-263353-001-ra", 1, [222, 257, 424, 269], "Nameplate legend should read UPS-1, not UPS-A."),
          policy("notes.categories.non_blocking", "non_blocking: [documentation, editorial, nameplate]"),
        ],
      },
      { rule: "R5", status: "pass", detail: "PO Rev 1 changed only the ship-to point. Every release-critical attribute still matches the approved submittal.", evidence: [pdf("po-alpha-1012-r1", 2, [51, 65, 328, 77], "- Ship to changed from UPS room 1.06, level 1 to UPS room 2.06, level 2."), pdf("po-alpha-1012-r1", 1, [54, 475, 257, 486], "kVA rating 1250 kVA")] },
      { rule: "R6", status: "pass", detail: "Reviewed by Bram Zielinski, Engineer of Record, as the authority matrix allows.", evidence: [pdf("sub-263353-001-ra", 1, [506, 123, 594, 132], "Reviewed by: Bram Zielinski"), EOR_AUTHORITY] },
      { rule: "R7", status: "pass", detail: "No addendum in the document set is dated after the approval.", evidence: [NO_ADDENDA] },
      { rule: "R8", status: "pass", detail: "The executed PO confirms the price.", evidence: [pdf("po-alpha-1012-r1", 1, [92, 415, 538, 427], "Order total USD 998,500.00")] },
      FULL_RELEASE,
      { rule: "R10", status: "pass", detail: "Every applied rule cites a source document.", evidence: [ALL_CITED] },
    ],
    handoff: null,
    model_usage: [],
  },
  window: windowEnvelope(
    "UPS-1",
    {
      clock_basis: "from_release",
      week_type: "calendar",
      lead_time_weeks: [24, 28],
      ros_date: "2027-08-11",
      transit_days: 7,
      transit_source: "quote",
      site_buffer_days: 14,
      latest_release: "2027-01-06",
      optimistic_release: "2027-02-03",
      slack_days: 30,
      optimistic_slack_days: 58,
    },
    "Latest safe release is 6 January 2027, 30 days from now.",
    [
      { rule: "lead_time", status: "pass", detail: "24 to 28 calendar weeks from written release.", evidence: [pdf("quote-q-ups-0418", 1, [182, 283, 418, 296], "24 to 28 calendar weeks from written release for fabrication")] },
      { rule: "transit", status: "pass", detail: "7 calendar days, from the quote.", evidence: [pdf("quote-q-ups-0418", 1, [182, 318, 245, 330], "7 calendar days")] },
      { rule: "site_buffer", status: "pass", detail: "14 days for receiving and inspection, from policy.", evidence: [BUFFER] },
    ],
  ),
  config: [
    cfg("kva_rating", "kVA rating", ["1250 kVA", pdf("po-alpha-1012-r1", 1, [54, 475, 257, 486], "kVA rating 1250 kVA")], ["1250 kVA"], "match"),
    cfg("kw_rating", "kW rating", ["1250 kW", pdf("po-alpha-1012-r1", 1, [54, 491, 253, 503], "1250 kW")], ["1250 kW"], "match"),
    cfg("ship_to", "Ship to", ["UPS room 2.06, level 2", pdf("po-alpha-1012-r1", 1, [54, 691, 307, 702], "UPS room 2.06, level 2")], ["UPS room 1.06, level 1"], "changed_after_approval", false, "Changed by PO Rev 1; not release-critical"),
  ],
  priority: { rank: 6, next_action: "Release to manufacture", owner_role: "buyer", due_date: "2027-01-04" },
  timeline: [
    { date: "2026-05-12", label: "Quote Q-UPS-0418 received", doc_id: "quote-q-ups-0418" },
    { date: "2026-06-01", label: "PO-ALPHA-1012 Rev 0 issued" },
    { date: "2026-07-06", label: "Submittal Rev A issued" },
    { date: "2026-07-24", label: "Rev A stamped Furnish as Corrected", doc_id: "sub-263353-001-ra", effect: "Release allowed" },
    { date: "2026-09-21", label: "PO Rev 1 moves the delivery point", doc_id: "po-alpha-1012-r1", effect: "Re-checked: still ready" },
    { date: "2026-09-21", label: "Same PO uploaded again under another name; same hash, ignored" },
  ],
};

/* ------------------------------------------------------------------ SWGR-B */

const swgrB: PackageView = {
  tag: "SWGR-B",
  type: "Switchgear",
  description: "480 V distribution switchgear, five sections",
  spec_section: "26 23 00",
  supplier: "Thornbury Cross Energy Apparatus",
  po: "PO-ALPHA-1004 Rev 0",
  submittal: "26 23 00-004 Rev B (under review)",
  ofci: false,
  released_scope: "Sections 1 and 2 only, from 1 December 2026 to 15 January 2027",
  readiness: {
    schema: "releasegate/1.0",
    tool: "check_release_readiness",
    run_id: runId("readiness", "SWGR-B"),
    as_of: AS_OF,
    project_id: "ALPHA",
    package_id: "SWGR-B",
    synthetic_data: true,
    status: "ready_partial",
    confidence: 0.88,
    confidence_basis: ["grounded_all_fields", "email_body", "deterministic_rules"],
    summary:
      "Sections 1 and 2 may go to the factory under the Owner's early release, valid until 15 January 2027. Sections 3 to 5 wait for the review of Rev B.",
    findings: [
      { rule: "R1", status: "pass", detail: "PO-ALPHA-1004 Rev 0 is executed.", evidence: [pdf("po-alpha-1004-r0", 1, [500, 79, 555, 94], "Revision 0"), pdf("po-alpha-1004-r0", 1, [424, 127, 459, 139], "Executed")] },
      { rule: "R2", status: "pass", detail: "Rev B, issued 2026-11-09, is the controlling revision. It has no review yet.", evidence: [pdf("sub-262300-004-ra", 1, [506, 152, 614, 161], "Submittal No. 26 23 00-004  Rev A")] },
      { rule: "R3", status: "pass", code: "via_r9", detail: "Passes for sections 1 and 2 only, through the R9 early release. Rev A was returned Revise and Resubmit.", evidence: [pdf("sub-262300-004-ra", 1, [506, 92, 605, 102], "[X] REVISE AND RESUBMIT")] },
      { rule: "R4", status: "pass", code: "via_r9", detail: "The open note on Rev A concerns sections 3 to 5, which are outside the released scope.", evidence: [pdf("comments-262300-004-ra", 1, [222, 228, 415, 252], "The tie breaker arrangement does not match the one-line diagram. Revise sections 3 to 5.")] },
      { rule: "R5", status: "pass", detail: "Sections 1 and 2 match the PO. The section layout is compared again when Rev B is reviewed.", evidence: [pdf("po-alpha-1004-r0", 1, [54, 657, 458, 669], "Section layout Two incoming mains with tie breaker, three distribution sections"), pdf("sub-262300-004-ra", 2, [43, 131, 207, 142], "Main bus ampacity 4000 A")] },
      { rule: "R6", status: "pass", detail: "Rev A was reviewed by the Engineer of Record. The early release was signed by the Owner's Representative, who holds early-release authority.", evidence: [EOR_AUTHORITY, row("authority-matrix", "Authority matrix", 9, "Early release", "Wren Yardley")] },
      { rule: "R7", status: "pass", detail: "No addendum in the document set is dated after the release.", evidence: [NO_ADDENDA] },
      { rule: "R8", status: "pass", detail: "The executed PO confirms the price.", evidence: [pdf("po-alpha-1004-r0", 1, [92, 399, 545, 411], "Order total USD 1,598,500.00")] },
      {
        rule: "R9",
        status: "pass",
        detail: "The Owner's Representative released sections 1 and 2 in writing, from 1 December 2026 to 15 January 2027. On 7 December the release is in force, in scope and properly signed.",
        evidence: [
          mail("swgr-b-early-release-2", "you are authorized to release sections 1-2 of SWGR-B to manufacture, effective December 1, 2026 through January 15, 2027"),
          pdf("contract-alpha-gc-001", 1, [68, 397, 541, 437], "The Owner's Representative may, in writing, authorize release to manufacture of a stated portion of the equipment before final approval of the shop drawings."),
        ],
      },
      { rule: "R10", status: "pass", detail: "Every applied rule cites a source document.", evidence: [ALL_CITED] },
    ],
    handoff: {
      role: "engineer_of_record",
      rule: "R3",
      reason: "Rev B is still under review, so sections 3 to 5 stay on hold.",
      evidence_needed: "A disposition on submittal 26 23 00-004 Rev B that covers sections 3 to 5.",
      question: "When will Rev B of 26 23 00-004 be reviewed? Sections 3 to 5 cannot be released until then.",
      due_date: "2026-12-08",
    },
    model_usage: [],
  },
  window: windowEnvelope(
    "SWGR-B",
    {
      clock_basis: "from_release",
      week_type: "calendar",
      lead_time_weeks: [46, 52],
      ros_date: "2028-01-03",
      transit_days: 11,
      transit_source: "quote",
      site_buffer_days: 14,
      latest_release: "2026-12-10",
      optimistic_release: "2027-01-21",
      slack_days: 3,
      optimistic_slack_days: 45,
    },
    "Latest safe release is 10 December 2026, 3 days from now.",
    [
      { rule: "lead_time", status: "pass", detail: "46 to 52 calendar weeks after release to manufacture.", evidence: [pdf("quote-q-sg-2240", 1, [182, 295, 385, 307], "46-52 calendar weeks after release to manufacture")] },
      { rule: "transit", status: "pass", detail: "11 calendar days, from the quote.", evidence: [pdf("quote-q-sg-2240", 1, [182, 329, 250, 341], "11 calendar days")] },
      { rule: "site_buffer", status: "pass", detail: "14 days for receiving and inspection, from policy.", evidence: [BUFFER] },
    ],
  ),
  config: [
    cfg("number_of_sections", "Number of sections", ["5", pdf("po-alpha-1004-r0", 1, [54, 641, 224, 653], "Number of sections 5")], ["5", pdf("sub-262300-004-ra", 3, [43, 81, 185, 93], "Number of sections 5")], "match"),
    cfg("section_layout", "Section layout", ["Two incoming mains with tie breaker, three distribution sections", pdf("po-alpha-1004-r0", 1, [54, 657, 458, 669], "Section layout Two incoming mains with tie breaker, three distribution sections")], ["Two incoming mains with tie breaker, three distribution sections"], "match", true, "Rev A tie breaker arrangement under revision for sections 3 to 5"),
    cfg("main_bus_ampacity", "Main bus ampacity", ["4000 A"], ["4000 A", pdf("sub-262300-004-ra", 2, [43, 131, 207, 142], "Main bus ampacity 4000 A")], "match"),
    cfg("sccr", "Short-circuit current rating", ["65 kA SCCR", pdf("po-alpha-1004-r0", 1, [220, 608, 268, 619], "65 kA SCCR")], ["65 kA SCCR", pdf("sub-262300-004-ra", 2, [43, 231, 229, 242], "Short-circuit current rating 65 kA SCCR")], "match"),
    cfg("ul_listing", "UL listing", ["UL 1558", pdf("po-alpha-1004-r0", 1, [220, 691, 252, 702], "UL 1558")], ["UL 1558"], "match"),
  ],
  priority: { rank: 4, next_action: "Release sections 1 and 2 to the factory", owner_role: "buyer", due_date: "2026-12-08" },
  timeline: [
    { date: "2026-04-24", label: "Quote Q-SG-2240 received", doc_id: "quote-q-sg-2240" },
    { date: "2026-05-11", label: "PO-ALPHA-1004 Rev 0 issued", doc_id: "po-alpha-1004-r0" },
    { date: "2026-09-07", label: "Submittal Rev A issued" },
    { date: "2026-09-25", label: "Rev A returned Revise and Resubmit", doc_id: "sub-262300-004-ra", effect: "Blocked (R3)" },
    { date: "2026-11-09", label: "Submittal Rev B issued for review" },
    { date: "2026-11-30", label: "Owner releases sections 1 and 2 early", doc_id: "swgr-b-early-release-2", effect: "Blocked became ready for sections 1 and 2" },
  ],
};

/* ------------------------------------------------------------------ SWBD-1 */

const swbd1: PackageView = {
  tag: "SWBD-1",
  type: "Switchboard",
  description: "480 V distribution switchboard",
  spec_section: "26 24 13",
  supplier: "Kestrel Ridge Energy Apparatus",
  po: "PO-ALPHA-1009 Rev 0",
  submittal: "26 24 13-001 Rev A",
  ofci: false,
  readiness: {
    schema: "releasegate/1.0",
    tool: "check_release_readiness",
    run_id: runId("readiness", "SWBD-1"),
    as_of: AS_OF,
    project_id: "ALPHA",
    package_id: "SWBD-1",
    synthetic_data: true,
    status: "blocked",
    confidence: 0.9,
    confidence_basis: ["grounded_all_fields", "native_text_layer", "email_body", "deterministic_rules"],
    summary:
      "Review comment 1, on the main breaker trip rating, is release-blocking and still open. The Engineer of Record confirmed in writing on 24 August that it remains open.",
    findings: [
      { rule: "R1", status: "pass", detail: "PO-ALPHA-1009 Rev 0 is executed.", evidence: [pdf("po-alpha-1009-r0", 1, [500, 79, 555, 94], "Revision 0"), pdf("po-alpha-1009-r0", 1, [424, 127, 459, 139], "Executed")] },
      { rule: "R2", status: "pass", detail: "Rev A is the only revision of 26 24 13-001.", evidence: [pdf("sub-262413-001-ra", 1, [318, 189, 427, 206], "Submittal No. 26 24 13-001  Rev A")] },
      { rule: "R3", status: "pass", detail: "Stamped Make Corrections Noted on 2026-07-31, which permits fabrication once blocking notes close.", evidence: [pdf("sub-262413-001-ra", 1, [323, 119, 443, 138], "[X] MAKE CORRECTIONS NOTED"), pdf("sub-262413-001-ra", 1, [319, 179, 374, 193], "Date: 2026-07-31")] },
      {
        rule: "R4",
        status: "fail",
        code: "note_1",
        detail: "Comment 1 is a rating comment, which the Alpha policy treats as release-blocking. The Engineer of Record wrote on 2026-08-24 that it remains open.",
        evidence: [
          pdf("comments-262413-001-ra", 1, [62, 172, 489, 186], "1. Sheet E-101: Main breaker trip is shown as 2500AT. The panel schedule requires 3000AT. Revise."),
          mail("swbd-1-comment-1-2", "Sheet E-101 does not yet address comment 1 on 26 24 13-001 Rev A. The comment remains open."),
          policy("notes.blocking_keywords", "blocking_keywords: [kaic, sccr, interrupting, ampacity, frame, trip, voltage, bus, section]"),
        ],
      },
      { rule: "R4", status: "pass", code: "note_2", detail: "Comment 2 is a nameplate comment, which the Alpha policy treats as non-blocking.", evidence: [pdf("comments-262413-001-ra", 1, [62, 189, 286, 203], "2. Add the source designation to the main nameplate."), policy("notes.categories.non_blocking", "non_blocking: [documentation, editorial, nameplate]")] },
      { rule: "R5", status: "pass", detail: "The release-critical attributes on the PO and the submittal agree.", evidence: [pdf("po-alpha-1009-r0", 1, [54, 558, 250, 569], "Main breaker trip 2500AT"), pdf("sub-262413-001-ra", 1, [48, 403, 299, 416], "Main breaker trip 2500AT")] },
      { rule: "R6", status: "pass", detail: "Reviewed by Bram Zielinski, Engineer of Record, as the authority matrix allows.", evidence: [pdf("sub-262413-001-ra", 1, [320, 160, 409, 176], "Reviewed by: Bram Zielinski"), EOR_AUTHORITY] },
      { rule: "R7", status: "pass", detail: "No addendum in the document set is dated after the approval.", evidence: [NO_ADDENDA] },
      { rule: "R8", status: "pass", detail: "The executed PO confirms the price.", evidence: [pdf("po-alpha-1009-r0", 1, [92, 399, 538, 411], "Order total USD 383,500.00")] },
      { rule: "R10", status: "pass", detail: "Every applied rule cites a source document.", evidence: [ALL_CITED] },
    ],
    handoff: {
      role: "engineer_of_record",
      rule: "R4",
      reason: "Review comment 1, on the main breaker trip rating, is release-blocking and still open.",
      evidence_needed: "Written closure of comment 1 from the Engineer of Record, or a revised sheet E-101 that the Engineer of Record accepts.",
      question: "What must sheet E-101 show for you to close comment 1 on 26 24 13-001 Rev A?",
      due_date: "2026-12-20",
    },
    model_usage: [],
  },
  window: windowEnvelope(
    "SWBD-1",
    {
      clock_basis: "from_release",
      week_type: "calendar",
      lead_time_weeks: [26, 30],
      ros_date: "2027-08-10",
      transit_days: 7,
      transit_source: "quote",
      site_buffer_days: 14,
      latest_release: "2026-12-22",
      optimistic_release: "2027-01-19",
      slack_days: 15,
      optimistic_slack_days: 43,
    },
    "Latest safe release is 22 December 2026, 15 days from now.",
    [
      { rule: "lead_time", status: "pass", detail: "26 to 30 calendar weeks after release to manufacture.", evidence: [pdf("quote-q-sb-1190", 1, [182, 283, 385, 296], "26-30 calendar weeks after release to manufacture")] },
      { rule: "transit", status: "pass", detail: "7 calendar days, from the quote.", evidence: [pdf("quote-q-sb-1190", 1, [182, 318, 245, 330], "7 calendar days")] },
      { rule: "site_buffer", status: "pass", detail: "14 days for receiving and inspection, from policy.", evidence: [BUFFER] },
    ],
  ),
  config: [
    cfg("main_bus_ampacity", "Main bus ampacity", ["3000 A", pdf("po-alpha-1009-r0", 1, [220, 508, 247, 520], "3000 A")], ["3000 A", pdf("sub-262413-001-ra", 1, [48, 351, 296, 364], "Main bus ampacity 3000 A")], "match"),
    cfg("bus_material", "Bus material", ["Tin-plated aluminum", pdf("po-alpha-1009-r0", 1, [220, 524, 297, 536], "Tin-plated aluminum")], ["Tin-plated aluminum", pdf("sub-262413-001-ra", 1, [48, 369, 349, 381], "Bus material Tin-plated aluminum")], "match"),
    cfg("main_breaker_frame", "Main breaker frame", ["3000AF", pdf("po-alpha-1009-r0", 1, [220, 541, 250, 553], "3000AF")], ["3000AF", pdf("sub-262413-001-ra", 1, [48, 386, 299, 398], "Main breaker frame 3000AF")], "match"),
    cfg("main_breaker_trip", "Main breaker trip", ["2500AT", pdf("po-alpha-1009-r0", 1, [54, 558, 250, 569], "Main breaker trip 2500AT")], ["2500AT", pdf("sub-262413-001-ra", 1, [48, 403, 299, 416], "Main breaker trip 2500AT")], "match", true, "Open review comment 1 asks for 3000AT"),
    cfg("interrupting_rating", "Interrupting rating", ["42 kAIC", pdf("po-alpha-1009-r0", 1, [220, 591, 250, 603], "42 kAIC")], ["42 kAIC", pdf("sub-262413-001-ra", 1, [48, 438, 299, 450], "Interrupting rating 42 kAIC")], "match"),
    cfg("sccr", "Short-circuit current rating", ["42 kA SCCR"], ["42 kA SCCR", pdf("sub-262413-001-ra", 1, [48, 455, 318, 467], "Short-circuit current rating 42 kA SCCR")], "match"),
  ],
  priority: { rank: 2, next_action: "Get comment 1 on the main breaker trip closed", owner_role: "engineer_of_record", due_date: "2026-12-20" },
  timeline: [
    { date: "2026-05-02", label: "Quote Q-SB-1190 received", doc_id: "quote-q-sb-1190" },
    { date: "2026-06-08", label: "PO-ALPHA-1009 Rev 0 issued", doc_id: "po-alpha-1009-r0" },
    { date: "2026-07-13", label: "Submittal Rev A issued" },
    { date: "2026-07-31", label: "Rev A stamped Make Corrections Noted, two comments", doc_id: "comments-262413-001-ra", effect: "Blocked (R4, comment 1)" },
    { date: "2026-08-20", label: "Contractor asks to close comment 1" },
    { date: "2026-08-24", label: "Engineer of Record: comment 1 remains open", doc_id: "swbd-1-comment-1-2", effect: "Still blocked" },
  ],
};

/* ------------------------------------------------------------------- GEN-1 */

const gen1: PackageView = {
  tag: "GEN-1",
  type: "Generator",
  description: "2500 kW standby generator",
  spec_section: "26 32 13",
  supplier: "Wrenfield Critical Power",
  po: "PO-ALPHA-1015 Rev 0",
  submittal: "26 32 13-001 Rev A",
  ofci: false,
  readiness: {
    schema: "releasegate/1.0",
    tool: "check_release_readiness",
    run_id: runId("readiness", "GEN-1"),
    as_of: AS_OF,
    project_id: "ALPHA",
    package_id: "GEN-1",
    synthetic_data: true,
    status: "ready",
    confidence: 0.94,
    confidence_basis: ["grounded_all_fields", "native_text_layer", "email_body", "deterministic_rules"],
    summary:
      "Ready to release. The blocking coordination comment was closed in writing on 8 July. The conservative release window closed on 1 December, so release now.",
    findings: [
      { rule: "R1", status: "pass", detail: "PO-ALPHA-1015 Rev 0 is executed.", evidence: [pdf("po-alpha-1015-r0", 1, [500, 79, 555, 94], "Revision 0"), pdf("po-alpha-1015-r0", 1, [424, 127, 459, 139], "Executed")] },
      { rule: "R2", status: "pass", detail: "Rev A is the only revision of 26 32 13-001.", evidence: [pdf("sub-263213-001-ra", 1, [506, 152, 614, 161], "Submittal No. 26 32 13-001  Rev A")] },
      { rule: "R3", status: "pass", detail: "Stamped Make Corrections Noted on 2026-06-19.", evidence: [pdf("sub-263213-001-ra", 1, [506, 82, 626, 92], "[X] MAKE CORRECTIONS NOTED"), pdf("sub-263213-001-ra", 1, [506, 142, 560, 152], "Date: 2026-06-19")] },
      { rule: "R4", status: "pass", detail: "Comment 1, a blocking coordination comment, was closed in writing by the Engineer of Record on 2026-07-08.", evidence: [mail("gen-1-comment-1-2", "Confirming that review comment 1 on submittal 26 32 13-001 Rev A is closed. The revised sheet E-102 resolves it.")] },
      { rule: "R5", status: "pass", detail: "Release-critical attributes match, including the 2500 kW rating.", evidence: [pdf("po-alpha-1015-r0", 1, [54, 458, 253, 470], "kW rating 2500 kW")] },
      { rule: "R6", status: "pass", detail: "Reviewed and closed by Bram Zielinski, Engineer of Record, as the authority matrix allows.", evidence: [pdf("sub-263213-001-ra", 1, [506, 123, 594, 132], "Reviewed by: Bram Zielinski"), EOR_AUTHORITY] },
      { rule: "R7", status: "pass", detail: "No addendum in the document set is dated after the approval.", evidence: [NO_ADDENDA] },
      { rule: "R8", status: "pass", detail: "The executed PO confirms the price.", evidence: [pdf("po-alpha-1015-r0", 1, [92, 399, 545, 411], "Order total USD 1,138,500.00")] },
      FULL_RELEASE,
      { rule: "R10", status: "pass", detail: "Every applied rule cites a source document.", evidence: [ALL_CITED] },
    ],
    handoff: {
      role: "buyer",
      reason: "The conservative release window closed on 1 December 2026. Only the 50-week end of the quoted range still meets the ROS date.",
      evidence_needed: "Written confirmation from Wrenfield Critical Power that a 50-week production slot is available.",
      question: "If we release GEN-1 today, can you confirm a 50-week production slot so that it reaches site by 25 January 2028?",
      due_date: "2026-12-07",
    },
    model_usage: [],
  },
  window: windowEnvelope(
    "GEN-1",
    {
      clock_basis: "from_release",
      week_type: "calendar",
      lead_time_weeks: [50, 56],
      ros_date: "2028-01-25",
      transit_days: 14,
      transit_source: "quote",
      site_buffer_days: 14,
      latest_release: "2026-12-01",
      optimistic_release: "2027-01-12",
      slack_days: -6,
      optimistic_slack_days: 36,
    },
    "The conservative window closed on 1 December 2026, 6 days ago.",
    [
      { rule: "lead_time", status: "pass", detail: "50 to 56 calendar weeks after release to manufacture.", evidence: [pdf("quote-q-gn-5502", 1, [182, 283, 385, 296], "50-56 calendar weeks after release to manufacture")] },
      { rule: "transit", status: "pass", detail: "14 calendar days, from the quote.", evidence: [pdf("quote-q-gn-5502", 1, [182, 318, 250, 330], "14 calendar days")] },
      { rule: "site_buffer", status: "pass", detail: "14 days for receiving and inspection, from policy.", evidence: [BUFFER] },
    ],
  ),
  config: [
    cfg("kw_rating", "kW rating", ["2500 kW", pdf("po-alpha-1015-r0", 1, [54, 458, 253, 470], "kW rating 2500 kW")], ["2500 kW"], "match"),
    cfg("kva_rating", "kVA rating", ["3125 kVA", pdf("po-alpha-1015-r0", 1, [220, 475, 257, 486], "3125 kVA")], ["3125 kVA"], "match"),
    cfg("duty", "Rating duty", ["Data center continuous", pdf("po-alpha-1015-r0", 1, [220, 491, 307, 503], "Data center continuous")], ["Data center continuous"], "match"),
  ],
  priority: { rank: 5, next_action: "Release today and confirm a 50-week factory slot", owner_role: "buyer", due_date: "2026-12-07" },
  timeline: [
    { date: "2026-03-30", label: "Quote Q-GN-5502 received", doc_id: "quote-q-gn-5502" },
    { date: "2026-04-20", label: "PO-ALPHA-1015 Rev 0 issued", doc_id: "po-alpha-1015-r0" },
    { date: "2026-06-01", label: "Submittal Rev A issued" },
    { date: "2026-06-19", label: "Rev A stamped Make Corrections Noted", doc_id: "sub-263213-001-ra", effect: "Blocked (R4, comment 1)" },
    { date: "2026-07-08", label: "Engineer of Record closes comment 1", doc_id: "gen-1-comment-1-2", effect: "Blocked became ready" },
    { date: "2026-12-01", label: "Conservative release window closes", effect: "Ready, 6 days late" },
  ],
};

export const alpha: ProjectView = {
  project_id: "ALPHA",
  name: "Project Alpha, 96 MW data center campus",
  as_of: AS_OF,
  timezone: "Asia/Kolkata",
  synthetic: true,
  packages: [swgrA, swbd1, xfmr2, swgrB, gen1, ups1],
};

export function getPackage(tag: string): PackageView | undefined {
  return alpha.packages.find((p) => p.tag.toLowerCase() === tag.toLowerCase());
}

/** Packages in `rank_release_priority` order (SPEC §7.2). */
export function byPriority(): PackageView[] {
  return [...alpha.packages].sort((a, b) => a.priority.rank - b.priority.rank);
}
