import assert from "node:assert/strict";
import { test } from "node:test";
import { boardCsv } from "./boardCsv";
import type { Envelope, PackageView } from "./releasegate/view";

const envelope = {
  as_of: "2026-12-07",
  confidence: 1,
  run_id: "synthetic-run",
  summary: "Synthetic fixture",
  synthetic_data: true,
} satisfies Partial<Envelope>;

const pkg: PackageView = {
  tag: "SWGR-A",
  type: "Switchgear",
  description: "Synthetic package",
  spec_section: "",
  supplier: "",
  po: "",
  submittal: "",
  ofci: false,
  config: [],
  timeline: [],
  readiness: {
    ...envelope,
    tool: "check_release_readiness",
    status: "blocked",
    findings: [
      { rule: "R1", status: "pass", detail: "Synthetic passing finding" },
      { rule: "R5", status: "fail", detail: "Synthetic blocking finding" },
      { rule: "R5", status: "fail", detail: "Same rule, second finding" },
      { rule: "R10", status: "unresolved", detail: "Synthetic missing evidence" },
    ],
  },
  priority: {
    rank: 2,
    owner_role: "engineer_of_record",
    next_action: 'Confirm "Rev B", then request approval',
    due_date: "2026-12-07",
    primary_citation: { document: "Synthetic, Rev B.pdf", page: 3, quote: 'Main rated "3200 A"\nSee table, row 4.' },
  },
  window: {
    ...envelope,
    tool: "compute_release_window",
    status: "ok",
    result: {
      clock_basis: "from_release",
      week_type: "calendar",
      lead_time_weeks: null,
      ros_date: null,
      transit_days: null,
      transit_source: "unknown",
      site_buffer_days: 0,
      latest_release: "2026-12-01",
      optimistic_release: null,
      slack_days: -6,
      optimistic_slack_days: null,
    },
  },
};

const header =
  '"Rank","Project","Package","Decision","Failing/unresolved rules","Hand-off role",' +
  '"Action","Due date","Latest release date","Slack days","Document","Page","Quote"\r\n';

test("writes ranked actions and citations with CSV escaping", () => {
  assert.equal(
    boardCsv([pkg], "ALPHA"),
    header +
      '"2","ALPHA","SWGR-A","blocked","R5, R10","engineer_of_record",' +
      '"Confirm ""Rev B"", then request approval","2026-12-07","2026-12-01","-6",' +
      '"Synthetic, Rev B.pdf","3","Main rated ""3200 A""\nSee table, row 4."\r\n',
  );
});

test("preserves rank order, blank cells and zero slack", () => {
  const unknown: PackageView = {
    ...pkg,
    tag: "XFMR-2",
    readiness: { ...pkg.readiness, status: "needs_human", findings: undefined },
    priority: { rank: 4, owner_role: "buyer", next_action: "Ask the supplier", due_date: null },
    window: { ...pkg.window, result: { ...pkg.window.result, latest_release: null, slack_days: null } },
  };
  const dueToday: PackageView = {
    ...pkg,
    priority: { ...pkg.priority, primary_citation: { document: "schedule.xer", quote: "Synthetic schedule row" } },
    window: { ...pkg.window, result: { ...pkg.window.result, latest_release: "2026-12-07", slack_days: 0 } },
  };
  const csv = boardCsv([dueToday, unknown], "ALPHA");
  assert.match(csv, /"2","ALPHA","SWGR-A".*,"0","schedule\.xer","","Synthetic schedule row"\r\n/);
  assert.ok(csv.endsWith('"4","ALPHA","XFMR-2","needs_human","","buyer","Ask the supplier","","","","","",""\r\n'));
  assert.equal(boardCsv([], "ALPHA"), header);
});
