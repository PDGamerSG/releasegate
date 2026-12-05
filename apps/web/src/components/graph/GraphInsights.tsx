"use client";

import { list, text, type Graph, type GraphIndex, type GraphNode } from "@/lib/graph";

function Panel({ id, title, lead, source, children }: { id: string; title: string; lead: string; source: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="flex flex-col rounded-xl border border-line bg-surface p-5">
      <h2 id={id} className="type-title text-[17px] font-semibold">
        {title}
      </h2>
      <p className="mt-1 text-[13.5px] leading-relaxed text-text-2">{lead}</p>
      <div className="mt-4 flex-1">{children}</div>
      <p className="mt-4 border-t border-line pt-3 text-[12px] text-text-3">{source}</p>
    </section>
  );
}

function revisionKey(r: string): [number, number, string] {
  return /^\d+$/.test(r) ? [0, Number(r), ""] : [1, 0, r];
}

interface Chain {
  order: GraphNode;
  vendor: string | null;
  revisions: { revision: string; status: string | null; executed: boolean | null; file: string }[];
}

function chains(graph: Graph): Chain[] {
  const byId = new Map(graph.nodes.map((n) => [n.id, n]));
  const out: Chain[] = [];
  for (const order of graph.nodes.filter((n) => n.label === "PurchaseOrder")) {
    const revisions = graph.edges
      .filter((e) => e.type === "REVISION_OF" && e.target === order.id)
      .flatMap((e) => {
        const doc = byId.get(e.source);
        return doc ? [{ revision: String(e.props.revision ?? text(doc, "revision") ?? "?"), status: text(doc, "po_status"), executed: typeof doc.props.executed === "boolean" ? doc.props.executed : null, file: doc.name }] : [];
      })
      .sort((a, b) => {
        const [x, y] = [revisionKey(a.revision), revisionKey(b.revision)];
        return x[0] - y[0] || x[1] - y[1] || x[2].localeCompare(y[2]);
      });
    const vendorEdge = graph.edges.find((e) => e.type === "SUPPLIED_BY" && e.source === order.id);
    out.push({ order, vendor: vendorEdge ? (byId.get(vendorEdge.target)?.name ?? null) : null, revisions });
  }
  return out.sort((a, b) => b.revisions.length - a.revisions.length || a.order.name.localeCompare(b.order.name));
}

export function GraphInsights({ index, graph, project }: { index: GraphIndex; graph: Graph; project: string }) {
  const vendors = index.vendors;
  const maxOrders = Math.max(1, ...vendors.map((v) => v.orders));
  const people = index.people.slice(0, 8);
  const poChains = chains(graph).slice(0, 8);
  const copies = graph.nodes.filter((n) => n.label === "Document" && Number(n.props.copies ?? 1) > 1);
  const source = index.source === "neo4j" ? "Cypher over the live graph in Neo4j." : "Computed from the graph snapshot by the same functions the API tests check against Neo4j.";
  const name = project.charAt(0) + project.slice(1).toLowerCase();

  return (
    <div className="mt-6 grid gap-5 lg:grid-cols-2">
      <Panel id="vendors-title" title="Vendor exposure across projects" lead="Every vendor named on a purchase order, with the packages it supplies in all six projects. One late factory can hold several sites." source={source}>
        <ul className="space-y-2.5">
          {vendors.map((v) => (
            <li key={v.vendor_id} className="grid grid-cols-[minmax(0,12rem)_minmax(0,1fr)] items-center gap-3">
              <span className="min-w-0">
                <span className="block truncate text-[13px] text-text">{v.name}</span>
                <span className="block truncate text-[11.5px] text-text-3">{v.projects.map((p) => p.charAt(0) + p.slice(1).toLowerCase()).join(", ")}</span>
              </span>
              <span className="flex items-center gap-2" title={v.packages.join(", ")}>
                <span className="h-3 rounded-r-[4px] bg-[var(--series-1)]" style={{ width: `calc(${(v.orders / maxOrders) * 100}% - 6rem)`, minWidth: 4 }} />
                <span className="whitespace-nowrap text-[12.5px] font-medium tabular text-text-2">
                  {v.orders} {v.orders === 1 ? "order" : "orders"}
                </span>
              </span>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel id="people-title" title="Who carries the email" lead="People on project correspondence across all projects, busiest first. A reviewer who sits on every thread is a single point of delay." source={source}>
        <table className="w-full text-left text-[12.5px]">
          <caption className="sr-only">People by emails sent and received</caption>
          <thead>
            <tr className="border-b border-line text-text-3">
              <th scope="col" className="py-1.5 pr-3 font-medium">
                Person
              </th>
              <th scope="col" className="py-1.5 pr-3 font-medium">
                Sent
              </th>
              <th scope="col" className="py-1.5 pr-3 font-medium">
                Received
              </th>
              <th scope="col" className="py-1.5 font-medium">
                Packages
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {people.map((p) => (
              <tr key={p.person_id}>
                <td className="py-1.5 pr-3">
                  <span className="block text-text">{p.name}</span>
                  <span className="block font-mono text-[11px] text-text-3">{p.domain}</span>
                </td>
                <td className="py-1.5 pr-3 tabular text-text-2">{p.sent}</td>
                <td className="py-1.5 pr-3 tabular text-text-2">{p.received}</td>
                <td className="py-1.5 tabular text-text-2">{p.packages.length}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>

      <Panel id="chains-title" title={`Purchase order revisions in ${name}`} lead="Each order with the revisions read from its documents, oldest first. Status and execution come from the PO extractor and are grounded in each document." source="REVISION_OF and SUPERSEDES links in the project graph.">
        <ul className="space-y-3">
          {poChains.map((c) => (
            <li key={c.order.id}>
              <p className="flex flex-wrap items-baseline gap-x-2 text-[13px]">
                <span className="font-mono font-semibold">{c.order.name}</span>
                <span className="text-text-3">{[text(c.order, "package"), c.vendor].filter(Boolean).join(" · ")}</span>
              </p>
              <ol className="mt-1.5 flex flex-wrap items-center gap-1.5">
                {c.revisions.map((r, i) => (
                  <li key={`${r.revision}-${r.file}`} className="flex items-center gap-1.5">
                    {i > 0 && (
                      <span aria-hidden className="text-copper">
                        →
                      </span>
                    )}
                    <span className="rounded-md border border-line px-2 py-0.5 text-[12px]" title={r.file}>
                      Rev {r.revision}
                      <span className="text-text-3">
                        {r.status ? ` · ${r.status}` : ""}
                        {r.executed === true ? ", executed" : r.executed === false ? ", unsigned" : ""}
                      </span>
                    </span>
                  </li>
                ))}
              </ol>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel
        id="copies-title"
        title={`Identical copies in ${name}`}
        lead="Files with the same sha256 under different names. The graph keeps one document for both, so a renamed copy can never count as a second, newer revision."
        source="Content addressing in the projection: one node per sha256."
      >
        {copies.length === 0 ? (
          <p className="text-[13px] text-text-3">No duplicate files in this project.</p>
        ) : (
          <ul className="space-y-2">
            {copies.map((d) => (
              <li key={d.id} className="rounded-lg border border-line p-2.5 text-[12.5px]">
                <span className="font-medium text-text">{list(d, "paths").length} files, one document</span>
                <ul className="mt-1 space-y-0.5 font-mono text-[11.5px] text-text-2">
                  {list(d, "paths").map((p) => (
                    <li key={p}>{p}</li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
