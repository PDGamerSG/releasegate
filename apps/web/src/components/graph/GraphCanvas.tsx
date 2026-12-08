"use client";

import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type SimulationLinkDatum, type SimulationNodeDatum } from "d3-force";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { OverlayPackage } from "@/lib/graph-overlay";
import { FAMILY_COLOR, familyOf, type EdgeType, type Graph, type GraphEdge, type GraphNode } from "@/lib/graph";
import { cn } from "@/lib/format";

interface SimNode extends SimulationNodeDatum {
  id: string;
  node: GraphNode;
  r: number;
}

interface SimLink extends SimulationLinkDatum<SimNode> {
  edge: GraphEdge;
}

interface View {
  x: number;
  y: number;
  k: number;
}

/** Canvas height: tall on a desktop, shorter on a phone where the graph is narrow anyway. */
function heightFor(width: number): number {
  return width < 640 ? 440 : 640;
}

const DISTANCE: Record<EdgeType, number> = {
  HAS_PACKAGE: 120,
  FILED_UNDER: 34,
  REVISION_OF: 26,
  SUPERSEDES: 22,
  SUPPLIED_BY: 70,
  ORDERED_FOR: 56,
  SENT: 48,
  SENT_TO: 52,
  REPLIES_TO: 30,
  ATTACHES: 30,
};

function radius(node: GraphNode): number {
  switch (node.label) {
    case "Project":
      return 16;
    case "Package":
      return 14;
    case "PurchaseOrder":
      return 8;
    case "Vendor":
      return 7;
    case "Person":
      return 6;
    default:
      return 5;
  }
}

/** A static force layout, computed once per graph so the picture does not wander. */
function layout(graph: Graph): { nodes: SimNode[]; links: SimLink[] } {
  const nodes: SimNode[] = graph.nodes.map((node) => ({ id: node.id, node, r: radius(node) }));
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const links: SimLink[] = graph.edges.filter((e) => byId.has(e.source) && byId.has(e.target)).map((edge) => ({ source: edge.source, target: edge.target, edge }));
  const simulation = forceSimulation(nodes)
    .force(
      "link",
      forceLink<SimNode, SimLink>(links)
        .id((n) => n.id)
        .distance((l) => DISTANCE[l.edge.type])
        .strength((l) => (l.edge.type === "HAS_PACKAGE" ? 0.35 : 0.8)),
    )
    .force("charge", forceManyBody<SimNode>().strength((n) => (n.node.label === "Document" ? -26 : n.node.label === "Person" ? -40 : -160)))
    .force("collide", forceCollide<SimNode>().radius((n) => n.r + (n.node.label === "Package" ? 22 : 5)))
    .force("x", forceX<SimNode>(0).strength(0.045))
    .force("y", forceY<SimNode>(0).strength(0.06))
    .stop();
  simulation.tick(420);
  return { nodes, links };
}

function placed(nodes: SimNode[]): Map<string, { x: number; y: number }> {
  return new Map(nodes.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]));
}

/** How far a node's drawing reaches to its right, counting a name that may be written beside it. */
function rightEdge(n: SimNode): number {
  if (n.node.label === "Package") return plateWidth(n.node.name) / 2;
  if (n.node.label === "Document" || n.node.label === "Person") return n.r;
  return n.r + 6 + Math.min(n.node.name.length, 42) * 6.2;
}

function fit(nodes: SimNode[], width: number): View {
  const height = heightFor(width);
  if (nodes.length === 0) return { x: width / 2, y: height / 2, k: 1 };
  const minX = Math.min(...nodes.map((n) => (n.x ?? 0) - (n.node.label === "Package" ? plateWidth(n.node.name) / 2 : n.r)));
  const maxX = Math.max(...nodes.map((n) => (n.x ?? 0) + rightEdge(n)));
  const ys = nodes.map((n) => n.y ?? 0);
  const [minY, maxY] = [Math.min(...ys), Math.max(...ys)];
  const pad = 36;
  const k = Math.min(2, Math.max(0.2, Math.min(width / (maxX - minX + pad * 2), height / (maxY - minY + pad * 2))));
  return { k, x: width / 2 - ((minX + maxX) / 2) * k, y: height / 2 - ((minY + maxY) / 2) * k };
}

function plateWidth(name: string): number {
  return Math.max(44, name.length * 7.1 + 18);
}

export function GraphCanvas({
  graph,
  selected,
  onSelect,
  marked,
  decisions,
  cited,
}: {
  graph: Graph;
  selected: string | null;
  onSelect: (id: string | null) => void;
  /** Nodes to bring forward, for a search or a blast radius. Empty means no marking. */
  marked: Set<string>;
  decisions: Record<string, OverlayPackage>;
  /** sha256 of documents a preview finding cites. */
  cited: Set<string>;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const svg = useRef<SVGSVGElement>(null);
  const [width, setWidth] = useState(960);
  const { nodes, links } = useMemo(() => layout(graph), [graph]);
  const [laid, setLaid] = useState(nodes);
  const [positions, setPositions] = useState(() => placed(nodes));
  // null means "fit the graph to the frame", so the first view follows the measured width.
  const [view, setView] = useState<View | null>(null);
  const height = heightFor(width);
  const auto = useMemo(() => fit(nodes, width), [nodes, width]);
  const shown = view ?? auto;
  if (laid !== nodes) {
    setLaid(nodes);
    setPositions(placed(nodes));
    setView(null);
  }
  const [hover, setHover] = useState<string | null>(null);
  const drag = useRef<{ kind: "pan" | "node"; id?: string; x: number; y: number; moved: boolean } | null>(null);

  useEffect(() => {
    const el = frame.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(320, Math.round(entry.contentRect.width))));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // Wheel zoom needs a non-passive listener to stop the page from scrolling.
  useEffect(() => {
    const el = svg.current;
    if (!el) return;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const box = el.getBoundingClientRect();
      const px = event.clientX - box.left;
      const py = event.clientY - box.top;
      setView((current) => {
        const v = current ?? auto;
        const k = Math.min(4, Math.max(0.15, v.k * Math.exp(-event.deltaY * 0.0015)));
        return { k, x: px - ((px - v.x) / v.k) * k, y: py - ((py - v.y) / v.k) * k };
      });
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [auto]);

  const adjacency = useMemo(() => {
    const map = new Map<string, Set<string>>();
    for (const l of links) {
      const s = (l.source as SimNode).id;
      const t = (l.target as SimNode).id;
      if (!map.has(s)) map.set(s, new Set());
      if (!map.has(t)) map.set(t, new Set());
      map.get(s)?.add(t);
      map.get(t)?.add(s);
    }
    return map;
  }, [links]);

  const focus = hover ?? selected;
  const lit = useMemo(() => {
    if (marked.size > 0) return marked;
    if (!focus) return null;
    return new Set([focus, ...(adjacency.get(focus) ?? [])]);
  }, [focus, adjacency, marked]);

  const zoomBy = useCallback((factor: number) => {
    setView((current) => {
      const v = current ?? auto;
      const cx = width / 2;
      const cy = height / 2;
      const k = Math.min(4, Math.max(0.15, v.k * factor));
      return { k, x: cx - ((cx - v.x) / v.k) * k, y: cy - ((cy - v.y) / v.k) * k };
    });
  }, [width, height, auto]);

  const onPointerDown = (event: React.PointerEvent, id?: string) => {
    event.stopPropagation();
    (event.currentTarget as Element).setPointerCapture?.(event.pointerId);
    drag.current = { kind: id ? "node" : "pan", id, x: event.clientX, y: event.clientY, moved: false };
  };

  const onPointerMove = (event: React.PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const dx = event.clientX - d.x;
    const dy = event.clientY - d.y;
    if (Math.abs(dx) + Math.abs(dy) > 2) d.moved = true;
    d.x = event.clientX;
    d.y = event.clientY;
    if (d.kind === "pan")
      setView((current) => {
        const v = current ?? auto;
        return { ...v, x: v.x + dx, y: v.y + dy };
      });
    else if (d.id) {
      const id = d.id;
      setPositions((p) => {
        const next = new Map(p);
        const at = next.get(id);
        if (at) next.set(id, { x: at.x + dx / shown.k, y: at.y + dy / shown.k });
        return next;
      });
    }
  };

  const onPointerUp = () => {
    const d = drag.current;
    drag.current = null;
    if (d && !d.moved) onSelect(d.kind === "node" && d.id ? d.id : null);
  };

  const showName = (n: GraphNode) =>
    n.label === "Project" || n.label === "Package" || n.id === focus || (marked.has(n.id) && (marked.size <= 12 || n.label !== "Document")) || (shown.k > 1.1 && (n.label === "PurchaseOrder" || n.label === "Vendor"));

  return (
    <div ref={frame} className="relative overflow-hidden card" style={{ height }}>
      <svg
        ref={svg}
        width={width}
        height={height}
        role="img"
        aria-label={`Evidence graph with ${graph.nodes.length} nodes and ${graph.edges.length} links. Use the list below the graph to browse it by keyboard.`}
        className="block cursor-grab touch-none select-none active:cursor-grabbing"
        onPointerDown={(e) => onPointerDown(e)}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerLeave={() => {
          setHover(null);
        }}
      >
        <defs>
          <pattern id="graph-grid" width="24" height="24" patternUnits="userSpaceOnUse">
            <path d="M24 0H0V24" fill="none" stroke="var(--grid)" strokeWidth="1" />
          </pattern>
          <marker id="arrow-supersedes" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0 8 4 0 8z" fill="var(--copper)" />
          </marker>
        </defs>
        <rect width={width} height={height} fill="url(#graph-grid)" opacity={0.55} />
        <g transform={`translate(${shown.x},${shown.y}) scale(${shown.k})`}>
          <g>
            {links.map((l) => {
              const s = positions.get((l.source as SimNode).id);
              const t = positions.get((l.target as SimNode).id);
              if (!s || !t) return null;
              const type = l.edge.type;
              const on = !lit || (lit.has((l.source as SimNode).id) && lit.has((l.target as SimNode).id));
              const stroke = type === "SUPERSEDES" ? "var(--copper)" : type === "REPLIES_TO" ? "var(--series-2)" : type === "SUPPLIED_BY" || type === "ORDERED_FOR" ? "var(--text-3)" : "var(--line-strong)";
              return (
                <line
                  key={`${l.edge.source}-${type}-${l.edge.target}`}
                  x1={s.x}
                  y1={s.y}
                  x2={t.x}
                  y2={t.y}
                  stroke={stroke}
                  strokeWidth={type === "SUPERSEDES" ? 1.6 : 1}
                  vectorEffect="non-scaling-stroke"
                  markerEnd={type === "SUPERSEDES" ? "url(#arrow-supersedes)" : undefined}
                  opacity={on ? (type === "FILED_UNDER" ? 0.45 : 0.8) : 0.08}
                />
              );
            })}
          </g>
          <g>
            {nodes.map(({ id, node, r }) => {
              const at = positions.get(id);
              if (!at || node.label === "Package") return null;
              const on = !lit || lit.has(id);
              const isSelected = id === selected;
              const sha = node.label === "Document" ? (node.props.sha256 as string | undefined) : undefined;
              return (
                <g
                  key={id}
                  transform={`translate(${at.x},${at.y})`}
                  opacity={on ? 1 : 0.14}
                  className="cursor-pointer"
                  onPointerDown={(e) => onPointerDown(e, id)}
                  onPointerEnter={() => setHover(id)}
                  onPointerLeave={() => setHover((h) => (h === id ? null : h))}
                >
                  {isSelected && <circle r={r + 6} fill="none" stroke="var(--accent)" strokeWidth={2.5} vectorEffect="non-scaling-stroke" />}
                  {node.label === "Project" && (
                    <>
                      <circle r={r} fill="var(--surface)" stroke="var(--text)" strokeWidth={2} />
                      <circle r={5} fill="var(--text)" />
                    </>
                  )}
                  {node.label === "PurchaseOrder" && <rect x={-r} y={-r} width={r * 2} height={r * 2} transform="rotate(45)" rx={1.5} fill="var(--copper)" stroke="var(--surface)" strokeWidth={2} />}
                  {node.label === "Vendor" && <rect x={-r} y={-r} width={r * 2} height={r * 2} rx={2} fill="var(--text-2)" stroke="var(--surface)" strokeWidth={2} />}
                  {node.label === "Person" && <circle r={r} fill="var(--surface)" stroke="var(--accent)" strokeWidth={2} />}
                  {node.label === "Document" && (
                    <>
                      {sha && cited.has(sha) && <circle r={r + 3.5} fill="none" stroke="var(--highlight-line)" strokeWidth={1.75} />}
                      <circle r={r} fill={FAMILY_COLOR[familyOf(node)]} stroke="var(--surface)" strokeWidth={1.5} />
                    </>
                  )}
                </g>
              );
            })}
          </g>
          {/* Names sit on their own layer above every node, so a later node never covers an earlier name. */}
          <g pointerEvents="none">
            {nodes.map(({ id, node, r }) => {
              const at = positions.get(id);
              if (!at || node.label === "Package" || !showName(node)) return null;
              const on = !lit || lit.has(id);
              return (
                <text
                  key={id}
                  x={at.x + r + 6}
                  y={at.y}
                  dy="0.35em"
                  fontSize={11}
                  fill="var(--text)"
                  stroke="var(--surface)"
                  strokeWidth={3.5}
                  strokeLinejoin="round"
                  paintOrder="stroke"
                  opacity={on ? 1 : 0.14}
                  fontWeight={node.label === "Project" ? 600 : 500}
                >
                  {node.name.length > 42 ? `${node.name.slice(0, 40)}…` : node.name}
                </text>
              );
            })}
          </g>
          {/* Package plates last of all: they are the nodes people look for first. */}
          <g>
            {nodes.map(({ id, node }) => {
              const at = positions.get(id);
              if (!at || node.label !== "Package") return null;
              const on = !lit || lit.has(id);
              const isSelected = id === selected;
              const decision = decisions[node.name];
              return (
                <g
                  key={id}
                  transform={`translate(${at.x},${at.y})`}
                  opacity={on ? 1 : 0.14}
                  className="cursor-pointer"
                  onPointerDown={(e) => onPointerDown(e, id)}
                  onPointerEnter={() => setHover(id)}
                  onPointerLeave={() => setHover((h) => (h === id ? null : h))}
                >
                  {isSelected && <circle r={22} fill="none" stroke="var(--accent)" strokeWidth={2.5} vectorEffect="non-scaling-stroke" />}
                  <rect x={-plateWidth(node.name) / 2} y={-11} width={plateWidth(node.name)} height={22} rx={6} fill="var(--surface)" stroke="var(--line-strong)" />
                  {decision && <circle cx={-plateWidth(node.name) / 2 - 8} cy={0} r={4.5} fill={decision.lamp} stroke="var(--surface)" strokeWidth={2} />}
                  <text textAnchor="middle" dy="0.35em" fontSize={11} fontWeight={600} fill="var(--text)" fontFamily="var(--font-mono)">
                    {node.name}
                  </text>
                </g>
              );
            })}
          </g>
        </g>
      </svg>
      <div className="absolute right-3 top-3 flex flex-col overflow-hidden rounded-lg border border-line bg-surface/90 backdrop-blur">
        {[
          { label: "Zoom in", text: "+", act: () => zoomBy(1.3) },
          { label: "Zoom out", text: "−", act: () => zoomBy(1 / 1.3) },
          { label: "Fit the graph", text: "⤢", act: () => setView(fit(nodes.map((n) => ({ ...n, ...positions.get(n.id) })), width)) },
        ].map((b, i) => (
          <button key={b.label} type="button" aria-label={b.label} title={b.label} onClick={b.act} className={cn("h-8 w-8 text-[15px] text-text-2 hover:bg-surface-2 hover:text-text", i > 0 && "border-t border-line")}>
            {b.text}
          </button>
        ))}
      </div>
      <p className="pointer-events-none absolute bottom-3 left-3 rounded-md bg-surface/85 px-2 py-1 text-[11.5px] text-text-3 backdrop-blur">Drag to pan or move a node · scroll to zoom · click for details</p>
    </div>
  );
}
