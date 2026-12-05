/*
  The evidence graph, as `releasegate_graph` projects it from the project documents.

  The explorer asks the API (`/v1/graph`, backed by Neo4j) when NEXT_PUBLIC_RG_API_URL is
  set and the API answers. Otherwise it reads the snapshot in /public/graph, which
  `python -m releasegate_graph export` writes from the same projection code.
*/

import { API_URL } from "@/lib/api";

export type NodeLabel = "Project" | "Package" | "Document" | "PurchaseOrder" | "Vendor" | "Person";

export type EdgeType =
  | "HAS_PACKAGE"
  | "FILED_UNDER"
  | "REVISION_OF"
  | "SUPERSEDES"
  | "SUPPLIED_BY"
  | "ORDERED_FOR"
  | "SENT"
  | "SENT_TO"
  | "REPLIES_TO"
  | "ATTACHES";

export type PropValue = string | number | boolean | string[];

export interface GraphNode {
  id: string;
  label: NodeLabel;
  name: string;
  props: Record<string, PropValue>;
}

export interface GraphEdge {
  source: string;
  target: string;
  type: EdgeType;
  props: Record<string, PropValue>;
}

export interface Graph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface VendorExposure {
  vendor_id: string;
  name: string;
  projects: string[];
  packages: string[];
  orders: number;
  revisions: number;
}

export interface PersonActivity {
  person_id: string;
  name: string;
  address: string;
  domain: string | null;
  sent: number;
  received: number;
  projects: string[];
  packages: string[];
}

export interface GraphStats {
  nodes: Record<string, number>;
  edges: Record<string, number>;
}

/** What the vendor scorecard counts (`releasegate_graph.insights.SignalKey`). */
export type SignalKey = "po_reissue" | "po_hold" | "po_cancelled" | "po_unsigned" | "review_comments" | "submittal";

export interface CitedDocument {
  doc_id: string;
  file: string;
  sha256: string | null;
  project: string | null;
  package: string | null;
  doc_type: string | null;
  po_number: string | null;
  revision: string | null;
  revision_date: string | null;
  /** The verbatim text the signal was read from, when the reader kept it. */
  quote: string | null;
}

export interface VendorSignal {
  key: SignalKey;
  count: number;
  documents: CitedDocument[];
}

/** A vendor's delivery-risk signals: counts of cited documents, with no score. */
export interface VendorScorecard {
  vendor_id: string;
  name: string;
  projects: string[];
  packages: string[];
  /** Packages that also have another supplier; their documents count for no vendor. */
  shared_packages: string[];
  orders: number;
  signals: VendorSignal[];
}

export type GraphSource = "neo4j" | "snapshot";

export interface GraphIndex {
  source: GraphSource;
  stats: GraphStats;
  projects: string[];
  vendors: VendorExposure[];
  people: PersonActivity[];
}

interface SnapshotIndex {
  schema: string;
  stats: GraphStats;
  projects: { project: string }[];
  vendors: VendorExposure[];
  scorecard: VendorScorecard[];
  people: PersonActivity[];
}

const API = API_URL;
const TIMEOUT_MS = 6000;

async function getJson<T>(url: string): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(url, { signal: controller.signal, headers: { accept: "application/json" } });
    if (!response.ok) throw new Error(`${response.status} from ${url}`);
    return (await response.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

async function liveIndex(): Promise<GraphIndex> {
  const [stats, projects, vendors, people] = await Promise.all([
    getJson<GraphStats>(`${API}/v1/graph/stats`),
    getJson<string[]>(`${API}/v1/graph/projects`),
    getJson<VendorExposure[]>(`${API}/v1/graph/vendors`),
    getJson<PersonActivity[]>(`${API}/v1/graph/people`),
  ]);
  if (projects.length === 0) throw new Error("the live graph is empty");
  return { source: "neo4j", stats, projects, vendors, people };
}

async function snapshotIndex(): Promise<GraphIndex> {
  const index = await getJson<SnapshotIndex>("/graph/index.json");
  return { source: "snapshot", stats: index.stats, projects: index.projects.map((p) => p.project), vendors: index.vendors, people: index.people };
}

/** The graph's index: live from Neo4j through the API when it answers, else the snapshot. */
export async function loadIndex(): Promise<GraphIndex> {
  if (API) {
    try {
      return await liveIndex();
    } catch {
      // Fall through to the snapshot; the explorer says which source it shows.
    }
  }
  return snapshotIndex();
}

/** The vendor scorecard: live from Neo4j through the API when it answers, else the snapshot. */
export async function loadScorecard(): Promise<{ source: GraphSource; cards: VendorScorecard[] }> {
  if (API) {
    try {
      const cards = await getJson<VendorScorecard[]>(`${API}/v1/graph/vendors/scorecard`);
      if (cards.length > 0) return { source: "neo4j", cards };
    } catch {
      // Fall through to the snapshot; the page says which source it shows.
    }
  }
  const index = await getJson<SnapshotIndex>("/graph/index.json");
  return { source: "snapshot", cards: index.scorecard };
}

/** The evidence graph page with one node of one project selected. */
export function graphHref(project: string, nodeId: string): string {
  return `/graph?${new URLSearchParams({ project, node: nodeId }).toString()}`;
}

export async function loadProject(project: string, source: GraphSource): Promise<Graph> {
  if (source === "neo4j") return getJson<Graph>(`${API}/v1/graph/projects/${encodeURIComponent(project)}`);
  return getJson<Graph>(`/graph/${encodeURIComponent(project)}.json`);
}

/* ------------------------------------------------------------- reading helpers */

export function text(node: GraphNode, key: string): string | null {
  const v = node.props[key];
  return typeof v === "string" ? v : typeof v === "number" ? String(v) : null;
}

export function list(node: GraphNode, key: string): string[] {
  const v = node.props[key];
  return Array.isArray(v) ? v : [];
}

/** Document families, each with a fixed series colour. */
export type DocFamily = "Orders and quotes" | "Engineering review" | "Correspondence" | "Contract and authority" | "Schedules and logs" | "Unclassified";

export const DOC_FAMILIES: DocFamily[] = ["Orders and quotes", "Engineering review", "Correspondence", "Contract and authority", "Schedules and logs", "Unclassified"];

export const FAMILY_COLOR: Record<DocFamily, string> = {
  "Orders and quotes": "var(--series-1)",
  "Engineering review": "var(--series-3)",
  Correspondence: "var(--series-2)",
  "Contract and authority": "var(--series-5)",
  "Schedules and logs": "var(--series-4)",
  Unclassified: "var(--text-3)",
};

const FAMILY_OF: Record<string, DocFamily> = {
  purchase_order: "Orders and quotes",
  quote: "Orders and quotes",
  submittal: "Engineering review",
  transmittal: "Engineering review",
  review_comments: "Engineering review",
  email: "Correspondence",
  delegation: "Correspondence",
  early_release: "Correspondence",
  rfi: "Correspondence",
  contract: "Contract and authority",
  addendum: "Contract and authority",
  authority_matrix: "Contract and authority",
  schedule: "Schedules and logs",
  pd_log: "Schedules and logs",
};

export function familyOf(node: GraphNode): DocFamily {
  return FAMILY_OF[text(node, "doc_type") ?? ""] ?? "Unclassified";
}

/** "purchase_order" -> "Purchase order" */
export function docTypeLabel(type: string | null): string {
  if (!type) return "Unclassified";
  const s = type.replace(/_/g, " ");
  return s === "pd log" ? "P&D log" : s === "rfi" ? "RFI" : s.charAt(0).toUpperCase() + s.slice(1);
}

export const EDGE_LABEL: Record<EdgeType, [forward: string, backward: string]> = {
  HAS_PACKAGE: ["Has package", "In project"],
  FILED_UNDER: ["Filed under", "Holds"],
  REVISION_OF: ["Revision of", "Revisions"],
  SUPERSEDES: ["Supersedes", "Superseded by"],
  SUPPLIED_BY: ["Supplied by", "Supplies"],
  ORDERED_FOR: ["Ordered for", "Ordered by"],
  SENT: ["Sent", "Sent by"],
  SENT_TO: ["Sent to", "Received"],
  REPLIES_TO: ["Replies to", "Answered by"],
  ATTACHES: ["Attaches", "Attached to"],
};

/** Adjacency over a loaded graph. */
export function neighbors(graph: Graph): Map<string, { edge: GraphEdge; other: string; outgoing: boolean }[]> {
  const out = new Map<string, { edge: GraphEdge; other: string; outgoing: boolean }[]>();
  for (const n of graph.nodes) out.set(n.id, []);
  for (const e of graph.edges) {
    out.get(e.source)?.push({ edge: e, other: e.target, outgoing: true });
    out.get(e.target)?.push({ edge: e, other: e.source, outgoing: false });
  }
  return out;
}

/**
  Nodes within `depth` hops of `start`, with the hop count, nearest first. The walk never
  passes through a project node it did not start from: every package hangs off its
  project, so a path through it would make each package "reach" all the others.
*/
export function reach(adjacency: ReturnType<typeof neighbors>, start: string, depth: number): Map<string, number> {
  const seen = new Map<string, number>([[start, 0]]);
  let frontier = [start];
  for (let hop = 1; hop <= depth; hop++) {
    const next: string[] = [];
    for (const id of frontier) {
      for (const { other } of adjacency.get(id) ?? []) {
        if (!seen.has(other)) {
          seen.set(other, hop);
          if (!other.startsWith("project:")) next.push(other);
        }
      }
    }
    frontier = next;
  }
  return seen;
}
