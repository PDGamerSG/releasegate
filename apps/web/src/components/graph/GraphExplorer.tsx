"use client";

import { useEffect, useMemo, useState } from "react";
import { GraphCanvas } from "@/components/graph/GraphCanvas";
import { GraphInspector } from "@/components/graph/GraphInspector";
import { GraphInsights } from "@/components/graph/GraphInsights";
import type { Overlay } from "@/lib/graph-overlay";
import {
  DOC_FAMILIES,
  FAMILY_COLOR,
  loadIndex,
  loadProject,
  neighbors,
  reach,
  text,
  type Graph,
  type GraphIndex,
  type GraphNode,
} from "@/lib/graph";
import { cn } from "@/lib/format";

interface Layers {
  people: boolean;
  orders: boolean;
}

const SHARED = new Set<GraphNode["label"]>(["Person", "Vendor"]);

/** The part of a project graph to draw: one package or all, with the chosen layers. */
function visibleGraph(graph: Graph, pkg: string, layers: Layers): Graph {
  const allowed = (n: GraphNode) => (layers.people || n.label !== "Person") && (layers.orders || (n.label !== "PurchaseOrder" && n.label !== "Vendor"));
  const keep = new Set(graph.nodes.filter((n) => allowed(n) && (pkg === "all" ? true : n.label === "Project" || n.props.package === pkg) && (pkg === "all" || !SHARED.has(n.label))).map((n) => n.id));
  if (pkg !== "all") {
    const byId = new Map(graph.nodes.map((n) => [n.id, n]));
    for (const e of graph.edges) {
      for (const [here, there] of [
        [e.source, e.target],
        [e.target, e.source],
      ]) {
        const other = byId.get(there);
        if (keep.has(here) && other && SHARED.has(other.label) && allowed(other)) keep.add(there);
      }
    }
  }
  return { nodes: graph.nodes.filter((n) => keep.has(n.id)), edges: graph.edges.filter((e) => keep.has(e.source) && keep.has(e.target)) };
}

function Toggle({ on, onChange, children }: { on: boolean; onChange: (on: boolean) => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={() => onChange(!on)}
      className={cn("inline-flex h-[34px] items-center gap-2 rounded-lg border px-3 text-[13px] font-medium transition-colors duration-150", on ? "border-line-strong bg-surface text-text shadow-[var(--shadow-card)]" : "border-line border-dashed text-text-3 hover:text-text-2")}
    >
      <span aria-hidden className={cn("h-2 w-2 rounded-full", on ? "bg-accent" : "bg-line-strong")} />
      {children}
    </button>
  );
}

function Legend() {
  const shape = "inline-block shrink-0";
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[12.5px] text-text-2">
      <span className="inline-flex items-center gap-1.5">
        <span className={cn(shape, "h-3 w-3 rounded-full border-2 border-text")} aria-hidden />
        Project
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className={cn(shape, "nameplate h-3.5 w-6")} aria-hidden />
        Package
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className={cn(shape, "h-2.5 w-2.5 rotate-45 rounded-[2px] bg-copper")} aria-hidden />
        Purchase order
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className={cn(shape, "h-2.5 w-2.5 rounded-[2px] bg-text-2")} aria-hidden />
        Vendor
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className={cn(shape, "h-2.5 w-2.5 rounded-full border-2 border-accent")} aria-hidden />
        Person
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className={cn(shape, "h-3 w-3 rounded-full border-[1.75px] border-[var(--highlight-line)]")} aria-hidden />
        Cited by a finding
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className={cn(shape, "h-0.5 w-4 bg-copper")} aria-hidden />
        Supersedes
      </span>
      <span className="basis-full" />
      {DOC_FAMILIES.map((f) => (
        <span key={f} className="inline-flex items-center gap-1.5">
          <span className={cn(shape, "h-2.5 w-2.5 rounded-full")} style={{ background: FAMILY_COLOR[f] }} aria-hidden />
          {f}
        </span>
      ))}
    </div>
  );
}

export function GraphExplorer({ overlay }: { overlay: Overlay }) {
  const [index, setIndex] = useState<GraphIndex | null>(null);
  const [project, setProject] = useState(overlay.project);
  const [loaded, setLoaded] = useState<{ project: string; graph: Graph } | null>(null);
  const [pkg, setPkg] = useState("all");
  const [layers, setLayers] = useState<Layers>({ people: true, orders: true });
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [blast, setBlast] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadIndex()
      .then((found) => {
        // `/graph?project=BETA&node=doc:…` opens one project with one node selected.
        const params = new URLSearchParams(window.location.search);
        const wanted = params.get("project")?.toUpperCase();
        if (wanted && found.projects.includes(wanted)) setProject(wanted);
        const node = params.get("node");
        if (node) setSelected(node);
        setIndex(found);
      })
      .catch(() => setError("The graph could not be loaded."));
  }, []);

  useEffect(() => {
    if (!index) return;
    let live = true;
    loadProject(project, index.source)
      .then((graph) => {
        if (live) setLoaded({ project, graph });
      })
      .catch(() => live && setError(`Project ${project} could not be loaded.`));
    return () => {
      live = false;
    };
  }, [index, project]);

  const full = loaded?.project === project ? loaded.graph : null;
  const graph = useMemo(() => (full ? visibleGraph(full, pkg, layers) : { nodes: [], edges: [] }), [full, pkg, layers]);
  const adjacency = useMemo(() => neighbors(graph), [graph]);
  const packages = useMemo(() => (full ? full.nodes.filter((n) => n.label === "Package").map((n) => n.name).sort() : []), [full]);
  const selectedNode = graph.nodes.find((n) => n.id === selected) ?? null;
  const cited = useMemo(() => new Set(project === overlay.project ? Object.keys(overlay.citations) : []), [overlay, project]);
  const decisions = project === overlay.project ? overlay.packages : {};

  const marked = useMemo(() => {
    if (blast && selected && adjacency.has(selected)) return new Set(reach(adjacency, selected, 2).keys());
    const q = query.trim().toLowerCase();
    if (q.length >= 2) return new Set(graph.nodes.filter((n) => n.name.toLowerCase().includes(q) || (text(n, "subject") ?? "").toLowerCase().includes(q)).map((n) => n.id));
    return new Set<string>();
  }, [blast, selected, adjacency, query, graph]);

  const select = (id: string | null) => {
    setSelected(id);
    if (!id) setBlast(false);
  };

  const live = index?.source === "neo4j";

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-2.5">
        <label className="sr-only" htmlFor="graph-project">
          Project
        </label>
        <select
          id="graph-project"
          value={project}
          onChange={(e) => {
            setProject(e.target.value);
            setSelected(null);
            setPkg("all");
            setBlast(false);
          }}
          className="field field-sm w-auto font-medium"
        >
          {(index?.projects ?? [project]).map((p) => (
            <option key={p} value={p}>
              Project {p.charAt(0) + p.slice(1).toLowerCase()}
            </option>
          ))}
        </select>
        <label className="sr-only" htmlFor="graph-package">
          Package
        </label>
        <select id="graph-package" value={pkg} onChange={(e) => setPkg(e.target.value)} className="field field-sm w-auto">
          <option value="all">All packages</option>
          {packages.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <Toggle on={layers.orders} onChange={(orders) => setLayers((l) => ({ ...l, orders }))}>
          Orders and vendors
        </Toggle>
        <Toggle on={layers.people} onChange={(people) => setLayers((l) => ({ ...l, people }))}>
          People
        </Toggle>
        <label className="relative ml-auto min-w-[13rem] flex-1 sm:max-w-[18rem]">
          <span className="sr-only">Find in the graph</span>
          <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-text-3">
            <circle cx="7" cy="7" r="4.75" />
            <path d="m10.5 10.5 3.25 3.25" />
          </svg>
          <input
            type="search"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setBlast(false);
            }}
            placeholder="Find a file, order, vendor or person"
            className="field field-sm pl-9"
          />
        </label>
        <span
          className={cn("inline-flex h-[34px] items-center gap-2 rounded-lg border px-3 text-[12.5px] font-medium", live ? "border-line text-text" : "border-dashed border-line-strong text-text-2")}
          title={live ? "Read from Neo4j through the ReleaseGate API" : "Read from the snapshot that the same projection code writes; the API or Neo4j did not answer"}
        >
          <span className="lamp lamp-sm" style={{ "--lamp": live ? "#3fcf8e" : "#f2a93b" } as React.CSSProperties} aria-hidden />
          {index ? (live ? "Live from Neo4j" : "Snapshot") : "Connecting"}
        </span>
      </div>

      {error && (
        <p role="alert" className="mb-4 rounded-lg border border-line bg-[var(--st-blocked-bg)] px-4 py-3 text-[14px] text-st-blocked">
          {error}
        </p>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0">
          {full ? (
            <GraphCanvas graph={graph} selected={selected} onSelect={select} marked={marked} decisions={decisions} cited={cited} />
          ) : (
            <div className="flex h-[440px] items-center sm:h-[640px] justify-center card text-[14px] text-text-3">Projecting the graph…</div>
          )}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <Legend />
          </div>
          {marked.size > 0 && (
            <p className="mt-2 text-[12.5px] text-text-3" aria-live="polite">
              {blast ? `${marked.size - 1} nodes within two links of the selection are lit.` : `${marked.size} ${marked.size === 1 ? "match" : "matches"} lit.`}
            </p>
          )}
        </div>
        <aside aria-label="Selected node" className="min-w-0 xl:max-h-[640px] xl:overflow-y-auto xl:pr-1">
          {full && <GraphInspector graph={graph} adjacency={adjacency} node={selectedNode} index={index} overlay={overlay} onSelect={select} blast={blast} onBlast={setBlast} />}
        </aside>
      </div>

      {full && (
        <details className="mt-4 card px-4 py-3">
          <summary className="cursor-pointer text-[13px] font-medium text-text-2 hover:text-text">Browse the graph as a list</summary>
          <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {(["Package", "PurchaseOrder", "Vendor", "Person", "Document"] as const).map((label) => {
              const items = graph.nodes.filter((n) => n.label === label);
              if (items.length === 0) return null;
              return (
                <div key={label}>
                  <h3 className="text-[12px] font-medium text-text-3">
                    {label === "PurchaseOrder" ? "Purchase orders" : `${label}s`} ({items.length})
                  </h3>
                  <ul className="mt-1 max-h-48 space-y-0.5 overflow-y-auto">
                    {items.map((n) => (
                      <li key={n.id}>
                        <button type="button" onClick={() => select(n.id)} className={cn("w-full truncate rounded px-1.5 py-0.5 text-left text-[12.5px] hover:bg-surface-2", n.id === selected ? "bg-surface-2 text-text" : "text-text-2")}>
                          {n.name}
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>
        </details>
      )}

      {index && full && <GraphInsights index={index} graph={full} project={project} />}
    </div>
  );
}
