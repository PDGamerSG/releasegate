import type { Decision, Evidence } from "@/lib/releasegate/view";
import type { Role } from "@/lib/releasegate/envelope";
import snapshot from "@/preview/brief.json";
import packets from "../../public/packets/index.json";

/*
  The weekly release brief and the printable evidence packets. Both are built by
  `releasegate_actions` from the preview envelopes (`just views-export`): the brief takes
  each package's latest readiness verdict and release window, and each packet indexes a
  verdict's citations by document version, with the verdict's SHA-256 digest. Code
  assembles both; no model writes or summarizes anything here.
*/

export interface BriefHandoff {
  role: Role;
  reason: string;
  evidence_needed: string;
  question?: string | null;
  due_date?: string | null;
  rule?: string | null;
}

export interface BriefWindow {
  run_id: string;
  as_of: string;
  latest_release: string;
  days_left: number;
  due_this_week: boolean;
  citations: Evidence[];
}

export interface BriefPackage {
  project_id: string;
  package_id: string;
  run_id: string;
  as_of: string;
  status: Decision;
  synthetic_data: boolean;
  summary: string;
  handoffs: BriefHandoff[];
  window: BriefWindow | null;
}

export interface ExecutiveBrief {
  week_starts: string;
  week_ends: string;
  synthetic_data: boolean;
  packages: BriefPackage[];
}

export interface BriefSnapshot {
  brief: ExecutiveBrief;
  text: string;
}

export interface PacketEntry {
  project_id: string;
  package_id: string;
  status: Decision;
  run_id: string;
  verdict_sha256: string;
  documents: number;
  file: string;
}

export function snapshotBrief(): BriefSnapshot {
  return snapshot as unknown as BriefSnapshot;
}

export function evidencePackets(): PacketEntry[] {
  return packets as unknown as PacketEntry[];
}

/** Where the site serves the printable packet of one package. */
export function packetHref(entry: PacketEntry): string {
  return `/packets/${entry.file}`;
}

export function packetFor(projectId: string, packageId: string): PacketEntry | undefined {
  return evidencePackets().find((p) => p.project_id === projectId && p.package_id === packageId);
}
