"use client";

import Link from "next/link";
import type { Overlay } from "@/lib/graph-overlay";
import { docTypeLabel, EDGE_LABEL, FAMILY_COLOR, familyOf, list, reach, text, type Graph, type GraphIndex, type GraphNode, type neighbors } from "@/lib/graph";
import { cn, shortHash } from "@/lib/format";
import { RULE_STATUS } from "@/lib/status";

const LABEL_NAME: Record<GraphNode["label"], string> = {
  Project: "Project",
  Package: "Equipment package",
  Document: "Document",
  PurchaseOrder: "Purchase order",
  Vendor: "Vendor",
  Person: "Person",
};

function Row({ label, value, mono }: { label: string; value: React.ReactNode; mono?: boolean }) {
  return (
    <div className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-3 py-1.5 text-[13px]">
      <dt className="text-text-3">{label}</dt>
      <dd className={cn("min-w-0 break-words text-text", mono && "font-mono text-[12px]")}>{value}</dd>
    </div>
  );
}

const REACH_NOUNS: [GraphNode["label"], string, string][] = [
  ["Package", "package", "packages"],
  ["Document", "document", "documents"],
  ["PurchaseOrder", "order", "orders"],
  ["Vendor", "vendor", "vendors"],
  ["Person", "person", "people"],
];

function reachSentence(what: string, count: (label: GraphNode["label"]) => number): string {
  const parts = REACH_NOUNS.flatMap(([label, one, many]) => {
    const n = count(label);
    return n > 0 ? [`${n} ${n === 1 ? one : many}`] : [];
  });
  if (parts.length === 0) return `Nothing else sits within two links of this ${what}.`;
  const list = parts.length === 1 ? parts[0] : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
  return `A change to this ${what} reaches ${list}.`;
}

function bytes(n: number): string {
  return n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;
}

export function GraphInspector({
  graph,
  adjacency,
  node,
  index,
  overlay,
  onSelect,
  blast,
  onBlast,
}: {
  graph: Graph;
  adjacency: ReturnType<typeof neighbors>;
  node: GraphNode | null;
  index: GraphIndex | null;
  overlay: Overlay;
  onSelect: (id: string) => void;
  blast: boolean;
  onBlast: (on: boolean) => void;
}) {
  if (!node) {
    return (
      <div className="rounded-xl border border-dashed border-line-strong p-5 text-[14px] leading-relaxed text-text-2">
        <p className="font-medium text-text">Pick a node</p>
        <p className="mt-1">
          Click any package, document, order, vendor or person to see what it is, what it links to, and which other records a change to it would reach.
        </p>
      </div>
    );
  }

  const byId = new Map(graph.nodes.map((n) => [n.id, n]));
  const links = adjacency.get(node.id) ?? [];
  const groups = new Map<string, GraphNode[]>();
  for (const { edge, other, outgoing } of links) {
    const label = EDGE_LABEL[edge.type][outgoing ? 0 : 1];
    const target = byId.get(other);
    if (!target) continue;
    const list = groups.get(label) ?? [];
    if (!list.some((n) => n.id === target.id)) list.push(target);
    groups.set(label, list);
  }

  const reached = reach(adjacency, node.id, 2);
  const within = [...reached.entries()].filter(([id]) => id !== node.id).map(([id, hop]) => ({ node: byId.get(id), hop }));
  const count = (label: GraphNode["label"]) => within.filter((w) => w.node?.label === label).length;

  const sha = text(node, "sha256");
  const citations = sha ? (overlay.citations[sha] ?? []) : [];
  const decision = node.label === "Package" && text(node, "project") === overlay.project ? overlay.packages[node.name] : undefined;
  const vendor = node.label === "Vendor" ? index?.vendors.find((v) => v.vendor_id === node.id) : undefined;
  const person = node.label === "Person" ? index?.people.find((p) => p.person_id === node.id) : undefined;

  return (
    <div className="space-y-5">
      <div>
        <p className="text-[12px] font-medium uppercase tracking-[0.08em] text-text-3">{LABEL_NAME[node.label]}</p>
        <h3 className="mt-1 break-words text-[19px] font-semibold leading-snug tracking-[-0.02em]">{node.name}</h3>
        {node.label === "Document" && (
          <p className="mt-1.5 flex items-center gap-2 text-[13px] text-text-2">
            <span aria-hidden className="h-2.5 w-2.5 rounded-full" style={{ background: FAMILY_COLOR[familyOf(node)] }} />
            {docTypeLabel(text(node, "doc_type"))}
            {text(node, "type_confidence") && <span className="text-text-3">· confidence {Number(text(node, "type_confidence")).toFixed(2)}</span>}
          </p>
        )}
      </div>

      {decision && (
        <div className="rounded-lg border border-line bg-bg/40 p-3">
          <p className="flex items-center gap-2 text-[13px] font-semibold" style={{ color: decision.color }}>
            <span className="lamp lamp-sm" style={{ "--lamp": decision.lamp } as React.CSSProperties} aria-hidden />
            {decision.label}
            <span className="font-normal text-text-3">· preview envelope</span>
          </p>
          <p className="mt-1.5 text-[13px] leading-relaxed text-text-2">{decision.summary}</p>
          <Link href={decision.href} className="mt-2 inline-block text-[13px] font-medium text-accent-text hover:underline">
            Open the proof trace
          </Link>
        </div>
      )}

      <dl className="divide-y divide-line border-y border-line">
        {node.label === "Document" && (
          <>
            <Row label="Filed under" value={text(node, "package") ?? "Project documents"} />
            <Row label="Format" value={`${(text(node, "format") ?? "").toUpperCase()} · ${bytes(Number(node.props.bytes ?? 0))}`} />
            {text(node, "type_evidence") && <Row label="Typed from" value={<q className="text-text-2">{text(node, "type_evidence")}</q>} />}
            {text(node, "po_number") && <Row label="PO revision" value={`${text(node, "po_number")} rev ${text(node, "revision")}`} />}
            {text(node, "po_status") && <Row label="PO status" value={`${text(node, "po_status")}${node.props.executed === true ? ", executed" : node.props.executed === false ? ", not executed" : ""}`} />}
            {text(node, "total_value") && <Row label="Order total" value={Number(text(node, "total_value")).toLocaleString("en-US", { maximumFractionDigits: 2 })} />}
            {text(node, "revision_date") && <Row label="Revision date" value={text(node, "revision_date")} />}
            {text(node, "subject") && <Row label="Subject" value={text(node, "subject")} />}
            {text(node, "sent") && <Row label="Sent" value={text(node, "sent")?.replace("T", " ")} />}
            {Number(node.props.copies ?? 1) > 1 && <Row label="Copies" value={`${list(node, "paths").length} identical files: ${list(node, "paths").join(", ")}`} />}
            <Row label="sha256" value={shortHash(sha)} mono />
          </>
        )}
        {node.label === "Person" && (
          <>
            <Row label="Address" value={text(node, "address")} mono />
            {person && <Row label="Email" value={`${person.sent} sent · ${person.received} received`} />}
            {person && <Row label="Projects" value={person.projects.join(", ")} />}
          </>
        )}
        {node.label === "Vendor" && vendor && (
          <>
            <Row label="Orders" value={`${vendor.orders} across ${vendor.projects.length} ${vendor.projects.length === 1 ? "project" : "projects"}`} />
            <Row label="Packages" value={vendor.packages.join(", ")} />
            <Row label="PO revisions" value={vendor.revisions} />
          </>
        )}
        {(node.label === "Package" || node.label === "PurchaseOrder" || node.label === "Project") && (
          <>
            <Row label="Project" value={text(node, "project")} />
            {text(node, "as_of") && <Row label="As of" value={text(node, "as_of")} />}
          </>
        )}
      </dl>

      {citations.length > 0 && (
        <div>
          <h4 className="text-[13px] font-semibold">Cited by {citations.length === 1 ? "one finding" : `${citations.length} findings`}</h4>
          <p className="mt-0.5 text-[12px] text-text-3">From the Alpha preview envelopes, matched by sha256.</p>
          <ul className="mt-2 space-y-2">
            {citations.map((c, i) => (
              <li key={i} className="rounded-lg border border-line p-2.5 text-[12.5px] leading-snug">
                <span className="font-mono font-semibold">{c.tag} · {c.rule}</span>{" "}
                <span className="font-semibold" style={{ color: RULE_STATUS[c.status].color }}>
                  {RULE_STATUS[c.status].label}
                </span>
                <q className="mt-1 block text-text-2">{c.quote}</q>
                {c.href && (
                  <Link href={c.href} className="mt-1 inline-block font-medium text-accent-text hover:underline">
                    Open at the citation
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="rounded-lg border border-line p-3">
        <div className="flex items-center justify-between gap-3">
          <h4 className="text-[13px] font-semibold">Within two links</h4>
          <button
            type="button"
            onClick={() => onBlast(!blast)}
            aria-pressed={blast}
            className={cn("rounded-full border px-2.5 py-0.5 text-[12px] font-medium transition-colors", blast ? "border-accent bg-accent text-white" : "border-line text-text-2 hover:text-text")}
          >
            {blast ? "Showing on graph" : "Show on graph"}
          </button>
        </div>
        <p className="mt-1 text-[12.5px] leading-relaxed text-text-2">{reachSentence(LABEL_NAME[node.label].toLowerCase(), count)}</p>
      </div>

      <div className="space-y-3">
        {[...groups.entries()].map(([label, items]) => (
          <div key={label}>
            <h4 className="text-[12px] font-medium text-text-3">
              {label} <span className="tabular">({items.length})</span>
            </h4>
            <ul className="mt-1 flex flex-wrap gap-1.5">
              {items.slice(0, 24).map((n) => (
                <li key={n.id}>
                  <button
                    type="button"
                    onClick={() => onSelect(n.id)}
                    className="max-w-[16rem] truncate rounded-md border border-line bg-bg/40 px-2 py-0.5 text-left text-[12px] text-text-2 hover:border-line-strong hover:text-text"
                    title={n.name}
                  >
                    {n.name}
                  </button>
                </li>
              ))}
              {items.length > 24 && <li className="px-1 text-[12px] text-text-3">and {items.length - 24} more</li>}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}
