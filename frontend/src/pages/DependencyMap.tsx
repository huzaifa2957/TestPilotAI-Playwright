import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Background, Controls, MarkerType, MiniMap, ReactFlow } from "@xyflow/react";
import type { Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { ApiError } from "../api/client";
import { getDependency, getDependencyGraph, getProject, getSequences } from "../api/endpoints";
import type { DependencyDetailOut, DependencyGraphOut, GraphEdgeOut, SequencesOut } from "../api/types";
import { useSetBreadcrumb } from "../components/AppLayout";
import PageHeader from "../components/PageHeader";
import { Alert, Button, Card, Spinner } from "../components/ui";
import { ColumnHeader, OperationCard } from "../components/depmap/OperationCard";
import type { CardNode, ColumnNode } from "../components/depmap/OperationCard";
import { EDGE_AUTH, EDGE_DATA, ElkEdge, edgeStyle } from "../components/depmap/ElkEdge";
import type { ElkFlowEdge } from "../components/depmap/ElkEdge";
import { CARD_WIDTH, edgePorts, layoutGraph, prewarmElk } from "../lib/elkLayout";
import type { LayoutResult } from "../lib/elkLayout";

const NODE_TYPES = { operation: OperationCard, column: ColumnHeader };
const EDGE_TYPES = { elk: ElkEdge };
/** Confidence labels are always shown when this few edges are visible (Prompt 23). */
const LABEL_LIMIT = 15;
/** "Fit to screen" on load and on the Controls button, with room for the MiniMap. */
const FIT_VIEW = { padding: { top: "24px", left: "24px", right: "24px", bottom: "110px" } } as const;

/** Which edges are drawn: primary data always; auth and alternatives behind toggles (Prompt 23). */
function isVisible(e: GraphEdgeOut, showAuth: boolean, showAlt: boolean, minConf: number): boolean {
  if (e.kind === "auth") return showAuth;
  if (e.role === "primary") return true;
  return showAlt && e.confidence >= minConf - 1e-9;
}

/** Column header text of a layer: "Independent", "Step 1 - Authentication", "Step 2", ... */
function columnLabel(layer: number, hasAuthProducer: boolean): string {
  if (layer < 0) return "Independent";
  return layer === 0 && hasAuthProducer ? "Step 1 - Authentication" : `Step ${layer + 1}`;
}

/** Upstream chain (all ancestors through primary edges, auth included) plus direct consumers. */
function traceSet(focus: string, primary: GraphEdgeOut[], visible: GraphEdgeOut[]): Set<string> {
  const preds = new Map<string, string[]>();
  primary.forEach((e) => preds.set(e.target, [...(preds.get(e.target) ?? []), e.source]));
  const out = new Set<string>([focus]);
  const stack = [focus];
  while (stack.length) {
    for (const p of preds.get(stack.pop()!) ?? []) {
      if (!out.has(p)) {
        out.add(p);
        stack.push(p);
      }
    }
  }
  [...primary, ...visible].forEach((e) => e.source === focus && out.add(e.target));
  return out;
}

/** M09 Dependency Map (FR5.1-FR5.4): column layout with field ports, binding panel, call sequences. */
export default function DependencyMap() {
  const projectId = Number(useParams().id);
  const navigate = useNavigate();
  const setCrumbs = useSetBreadcrumb();

  const [graph, setGraph] = useState<DependencyGraphOut | null>(null);
  const [sequences, setSequences] = useState<SequencesOut | null>(null);
  const [error, setError] = useState<{ message: string; noSpec: boolean } | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<DependencyDetailOut | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  // Prompt 23: visibility toggles, tracing and sequence highlighting.
  const [showAuth, setShowAuth] = useState(false);
  const [showAlt, setShowAlt] = useState(false);
  const [minConf, setMinConf] = useState(0.8);
  const [hoverNode, setHoverNode] = useState<string | null>(null);
  const [hoverEdge, setHoverEdge] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [sequenceId, setSequenceId] = useState<string | null>(null);
  const [layout, setLayout] = useState<LayoutResult | null>(null);
  const [layoutError, setLayoutError] = useState<string | null>(null);
  const [layingOut, setLayingOut] = useState(false);

  useEffect(() => {
    prewarmElk();
    let cancelled = false;
    getProject(projectId)
      .then((p) => !cancelled && setCrumbs([p.name, "Dependency Map"]))
      .catch(() => !cancelled && setCrumbs(["Dependency Map"]));
    setGraph(null);
    setSequences(null);
    setError(null);
    setLayout(null);
    Promise.all([getDependencyGraph(projectId), getSequences(projectId)])
      .then(([g, s]) => {
        if (cancelled) return;
        setGraph(g);
        setSequences(s);
      })
      .catch((err: Error) => {
        if (cancelled) return;
        const noSpec = err instanceof ApiError && err.status === 409;
        setError({ message: noSpec ? "This project has no valid specification yet." : err.message, noSpec });
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, setCrumbs]);

  useEffect(() => {
    if (selected == null) return;
    let cancelled = false;
    setDetail(null);
    setDetailError(null);
    getDependency(projectId, selected)
      .then((d) => !cancelled && setDetail(d))
      .catch((err: Error) => !cancelled && setDetailError(err.message));
    return () => {
      cancelled = true;
    };
  }, [projectId, selected]);

  const visible = useMemo(
    () => (graph ? graph.edges.filter((e) => isVisible(e, showAuth, showAlt, minConf)) : []),
    [graph, showAuth, showAlt, minConf],
  );
  const primary = useMemo(() => (graph ? graph.edges.filter((e) => e.role === "primary") : []), [graph]);
  const counts = useMemo(() => {
    const edges = graph?.edges ?? [];
    return {
      used: edges.filter((e) => e.kind === "data" && e.role === "primary").length,
      alternatives: edges.filter((e) => e.kind === "data" && e.role === "alternative").length,
      auth: edges.filter((e) => e.kind === "auth").length,
    };
  }, [graph]);

  // ELK layout per spec + visible edge set (cached in elkLayout.ts, so toggling back is instant).
  useEffect(() => {
    if (!graph) return;
    let cancelled = false;
    const key = `${graph.specification_id}|auth=${showAuth}|alt=${showAlt ? minConf.toFixed(2) : "off"}`;
    setLayingOut(true);
    layoutGraph(key, graph.nodes, visible)
      .then((r) => {
        if (cancelled) return;
        setLayingOut(false);
        setLayout(r);
        performance.mark("depmap:layout", { detail: { key, ms: r.ms } }); // manual perf check (P23)
        setLayoutError(null);
        if (import.meta.env.DEV) console.debug(`[depmap] ELK layout ${key}: ${r.ms} ms`);
      })
      .catch((err: Error) => {
        if (cancelled) return;
        setLayingOut(false);
        setLayoutError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [graph, visible, showAuth, showAlt, minConf]);

  const steps = useMemo(() => {
    const seq = sequences?.sequences.find((s) => s.id === sequenceId);
    return new Map<string, number>(seq ? seq.steps.map((st, i) => [st.operation, i + 1]) : []);
  }, [sequences, sequenceId]);

  const focus = hoverNode ?? selectedNode;
  const lit = useMemo<Set<string> | null>(() => {
    if (focus) return traceSet(focus, primary, visible);
    if (steps.size) return new Set(steps.keys());
    return null;
  }, [focus, primary, visible, steps]);

  const { nodes, edges } = useMemo(() => {
    if (!graph || !layout) return { nodes: [] as Node[], edges: [] as ElkFlowEdge[] };
    const authSource = new Map<string, string>();
    graph.edges.forEach((e) => e.kind === "auth" && e.role === "primary" && authSource.set(e.target, e.source));
    const authProducers = new Set(graph.edges.filter((e) => e.kind === "auth").map((e) => e.source));

    const cards: CardNode[] = graph.nodes
      .filter((n) => layout.nodes[n.id])
      .map((n) => ({
        id: n.id,
        type: "operation",
        position: { x: layout.nodes[n.id].x, y: layout.nodes[n.id].y },
        // Known size up front, so fitView frames the whole map on the first render.
        width: layout.nodes[n.id].width,
        height: layout.nodes[n.id].height,
        data: {
          op: n,
          authSource: authSource.get(n.id) ?? null,
          step: steps.get(n.id) ?? null,
          dim: lit != null && !lit.has(n.id),
          emphasis: lit != null && lit.has(n.id),
          selected: n.id === selectedNode,
        },
        draggable: false,
        connectable: false,
      }));

    // One header per column, at the left edge of the column's leftmost card.
    const columns = new Map<number, { x: number; auth: boolean }>();
    graph.nodes.forEach((n) => {
      const box = layout.nodes[n.id];
      if (!box) return;
      const col = columns.get(n.layer);
      columns.set(n.layer, {
        x: col ? Math.min(col.x, box.x) : box.x,
        auth: (col?.auth ?? false) || authProducers.has(n.id),
      });
    });
    const top = Math.min(...Object.values(layout.nodes).map((b) => b.y));
    const headers: ColumnNode[] = [...columns.entries()].map(([layer, c]) => ({
      id: `column:${layer}`,
      type: "column",
      position: { x: c.x, y: top - 34 },
      width: CARD_WIDTH,
      height: 22,
      data: { label: columnLabel(layer, c.auth) },
      draggable: false,
      selectable: false,
      connectable: false,
      focusable: false,
    }));

    const showAll = visible.length <= LABEL_LIMIT;
    const slots = new Map<string, number>();
    const flowEdges: ElkFlowEdge[] = visible
      .filter((e) => layout.edges[String(e.id)])
      .map((e) => {
        const { source, target } = edgePorts(e);
        const slot = slots.get(target) ?? 0;
        slots.set(target, slot + 1);
        const isSel = e.id === selected;
        const touchesFocus = focus != null && (e.source === focus || e.target === focus);
        const color = edgeStyle(e.role, e.kind, isSel).stroke;
        return {
          id: String(e.id),
          type: "elk",
          source: e.source,
          target: e.target,
          sourceHandle: source,
          targetHandle: target,
          markerEnd: { type: MarkerType.ArrowClosed, color, width: 14, height: 14 },
          zIndex: isSel ? 10 : e.role === "primary" ? 2 : 1,
          data: {
            points: layout.edges[String(e.id)],
            role: e.role,
            kind: e.kind,
            confidence: e.confidence,
            showLabel: showAll || isSel || hoverEdge === String(e.id) || touchesFocus,
            labelSlot: slot,
            dim: lit != null && !(lit.has(e.source) && lit.has(e.target)),
            selected: isSel,
          },
        };
      });
    return { nodes: [...headers, ...cards] as Node[], edges: flowEdges };
  }, [graph, layout, visible, steps, lit, focus, selected, selectedNode, hoverEdge]);

  const header = (
    <PageHeader
      title="Dependency Map"
      description="Producer-consumer dependencies between operations, the call sequences planned from them and unresolved inputs."
      mockupId="M09"
      action={
        <Button variant="primary" onClick={() => navigate(`/projects/${projectId}/sessions/new`)} disabled={!graph}>
          New test session
        </Button>
      }
    />
  );

  if (error) {
    return (
      <div>
        {header}
        <Alert tone={error.noSpec ? "warning" : "error"}>
          {error.message}{" "}
          {error.noSpec && (
            <Link className="font-medium text-teal underline underline-offset-2" to={`/projects/${projectId}/setup`}>
              Upload a specification in API Setup
            </Link>
          )}
        </Alert>
      </div>
    );
  }

  if (!graph || !sequences) {
    return (
      <div>
        {header}
        <Spinner label="Building the dependency graph…" />
      </div>
    );
  }

  const selectedOp = graph.nodes.find((n) => n.id === selectedNode) ?? null;

  return (
    <div>
      {header}
      <div className="flex gap-4">
        <div className="min-w-0 flex-1 rounded-card border border-line bg-surface">
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b border-line px-4 py-2 text-xs text-fg-muted">
            <span className="flex flex-wrap items-center gap-4">
              <span className="flex items-center gap-1.5">
                <svg width="28" height="6" aria-hidden>
                  <line x1="0" y1="3" x2="28" y2="3" stroke={EDGE_DATA} strokeWidth="1.5" />
                </svg>
                used dependency
              </span>
              <span className="flex items-center gap-1.5">
                <svg width="28" height="6" aria-hidden>
                  <line x1="0" y1="3" x2="28" y2="3" stroke={EDGE_DATA} strokeOpacity="0.4" strokeWidth="1" strokeDasharray="5 4" />
                </svg>
                alternative
              </span>
              <span className="flex items-center gap-1.5">
                <svg width="28" height="6" aria-hidden>
                  <line x1="0" y1="3" x2="28" y2="3" stroke={EDGE_AUTH} strokeWidth="1.25" strokeDasharray="6 4" />
                </svg>
                auth token
              </span>
              <span className="font-mono text-fg-2">
                {counts.used} used · {counts.alternatives} alternatives · {counts.auth} auth
              </span>
              {layingOut && layout && <span className="text-fg-faint">updating layout…</span>}
            </span>
            <span className="flex flex-wrap items-center gap-4">
              <label className="flex cursor-pointer items-center gap-1.5 text-fg-2">
                <input type="checkbox" checked={showAuth} onChange={(e) => setShowAuth(e.target.checked)} />
                Show auth edges
              </label>
              <label className="flex cursor-pointer items-center gap-1.5 text-fg-2">
                <input type="checkbox" checked={showAlt} onChange={(e) => setShowAlt(e.target.checked)} />
                Show alternatives
              </label>
              <label className={`flex items-center gap-1.5 ${showAlt ? "text-fg-2" : "text-fg-faint"}`}>
                min. confidence
                <input
                  type="range"
                  min={0.5}
                  max={1}
                  step={0.01}
                  value={minConf}
                  disabled={!showAlt}
                  onChange={(e) => setMinConf(Number(e.target.value))}
                  aria-label="Minimum confidence of alternative edges"
                  className="w-24 accent-teal"
                />
                <span className="w-8 font-mono">{minConf.toFixed(2)}</span>
              </label>
            </span>
          </div>
          <div className="rounded-b-card bg-page" style={{ height: 600 }} data-layout-ms={layout?.ms}>
            {layoutError && <Alert tone="error">Layout failed: {layoutError}</Alert>}
            {!layout && !layoutError && <Spinner label="Laying out the dependency map…" />}
            {layout && (
              <ReactFlow
                key={graph.specification_id}
                nodes={nodes}
                edges={edges}
                nodeTypes={NODE_TYPES}
                edgeTypes={EDGE_TYPES}
                onEdgeClick={(_, edge) => {
                  setSelectedNode(null);
                  setSelected(Number(edge.id));
                }}
                onEdgeMouseEnter={(_, edge) => setHoverEdge(edge.id)}
                onEdgeMouseLeave={() => setHoverEdge(null)}
                onNodeClick={(_, node) => {
                  if (node.type !== "operation") return;
                  setSelected(null);
                  setSelectedNode((cur) => (cur === node.id ? null : node.id));
                }}
                onNodeMouseEnter={(_, node) => node.type === "operation" && setHoverNode(node.id)}
                onNodeMouseLeave={() => setHoverNode(null)}
                onPaneClick={() => {
                  setSelected(null);
                  setSelectedNode(null);
                }}
                nodesConnectable={false}
                nodesDraggable={false}
                elementsSelectable
                fitView
                fitViewOptions={FIT_VIEW}
                onInit={(rf) => requestAnimationFrame(() => void rf.fitView(FIT_VIEW))}
                forceColorMode="light"
                minZoom={0.15}
                proOptions={{ hideAttribution: true }}
              >
                <Background gap={16} size={1} color="rgba(0,0,0,0.14)" />
                <Controls showInteractive={false} />
                <MiniMap
                  style={{ width: 160, height: 100 }}
                  pannable
                  zoomable
                  nodeColor={(n) => (n.type === "column" ? "transparent" : "#C9CEC8")}
                  nodeStrokeColor={(n) => (n.type === "column" ? "transparent" : "#838A84")}
                  maskColor="rgba(251,251,249,0.7)"
                />
              </ReactFlow>
            )}
          </div>
        </div>

        {selected != null && (
          <aside className="w-80 shrink-0 rounded-card border border-line bg-surface p-5" aria-label="Dependency binding">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-display tracking-display text-lg font-medium">Binding</h2>
              <button className="text-sm text-fg-muted hover:text-fg" onClick={() => setSelected(null)}>
                Close
              </button>
            </div>
            {detailError && <Alert tone="error">{detailError}</Alert>}
            {!detail && !detailError && <Spinner />}
            {detail && (
              <dl className="space-y-3 text-sm">
                <Field label="Producer" value={detail.producer_operation} mono />
                <Field label="Producer field" value={detail.producer_field ?? "-"} mono />
                <Field label="Consumer" value={detail.consumer_operation} mono />
                <Field
                  label="Consumer field"
                  value={detail.consumer_field ? `${detail.consumer_location ?? ""}${detail.consumer_location ? "." : ""}${detail.consumer_field}` : "-"}
                  mono
                />
                <Field label="Kind" value={detail.kind === "auth" ? "auth (dashed)" : "data"} />
                <Field label="Confidence" value={detail.confidence.toFixed(2)} mono />
                <Field label="Reason" value={detail.reason ?? "-"} />
              </dl>
            )}
          </aside>
        )}

        {selected == null && selectedOp && (
          <aside className="w-80 shrink-0 overflow-y-auto rounded-card border border-line bg-surface p-5" style={{ maxHeight: 646 }} aria-label="Operation bindings">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="truncate font-mono text-sm font-medium" title={selectedOp.id}>
                {selectedOp.id}
              </h2>
              <button className="text-sm text-fg-muted hover:text-fg" onClick={() => setSelectedNode(null)}>
                Close
              </button>
            </div>
            <BindingList
              title="Incoming bindings"
              edges={graph.edges.filter((e) => e.target === selectedOp.id)}
              direction="in"
              onSelect={(id) => setSelected(id)}
            />
            <BindingList
              title="Outgoing bindings"
              edges={graph.edges.filter((e) => e.source === selectedOp.id)}
              direction="out"
              onSelect={(id) => setSelected(id)}
            />
          </aside>
        )}
      </div>

      <div className="mt-4 space-y-4">
        <Card title="Valid call sequences" aside={<span className="text-xs text-fg-muted">{sequences.sequences.length} sequences</span>}>
          {sequences.sequences.length === 0 ? (
            <p className="text-sm text-fg-muted">No call sequences.</p>
          ) : (
            <ul className="space-y-3">
              {sequences.sequences.map((s) => (
                <li
                  key={s.id}
                  className={`cursor-pointer rounded-ctl border p-3 ${s.id === sequenceId ? "border-teal bg-teal/5" : "border-line hover:bg-subtle/50"}`}
                  onClick={() => setSequenceId((cur) => (cur === s.id ? null : s.id))}
                  aria-pressed={s.id === sequenceId}
                  title="Highlight this sequence on the map"
                >
                  <div className="mb-2 flex items-center gap-2 text-sm">
                    <span className="font-medium">{s.name}</span>
                    <span className="rounded bg-subtle px-1.5 py-0.5 text-xs text-fg-2">{s.kind}</span>
                    <span className="font-mono text-xs text-fg-muted">{s.id}</span>
                  </div>
                  <ol className="space-y-1">
                    {s.steps.map((step, i) => (
                      <li key={`${s.id}-${i}`} className="flex flex-wrap items-baseline gap-x-3 font-mono text-xs">
                        <span className="w-5 text-right text-fg-muted">{i + 1}.</span>
                        <span className="text-fg">{step.operation}</span>
                        {step.bindings.map((b) => (
                          <span key={`${b.consumer_location}.${b.consumer_field}`} className="text-fg-muted">
                            {b.consumer_location}.{b.consumer_field} ← {b.source}
                          </span>
                        ))}
                      </li>
                    ))}
                  </ol>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="grid grid-cols-2 items-start gap-4">
          <Card title="Broken edges (cycles)">
            {sequences.broken_edges.length === 0 ? (
              <p className="text-sm text-fg-muted">None: the graph is acyclic.</p>
            ) : (
              <ul className="space-y-1 font-mono text-xs">
                {sequences.broken_edges.map((b) => (
                  <li key={`${b.source}->${b.target}`}>
                    {b.source} → {b.target} <span className="text-fg-muted">(confidence {b.confidence.toFixed(2)})</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card title="Unresolved parameters">
            {graph.unresolved_parameters.length === 0 ? (
              <p className="text-sm text-fg-muted">None: every required path parameter has a producer.</p>
            ) : (
              <table className="w-full text-left text-sm">
                <thead className="bg-subtle text-xs text-fg-2">
                  <tr>
                    <th className="py-1 font-medium">Operation</th>
                    <th className="py-1 font-medium">Parameter</th>
                    <th className="py-1 font-medium">Location</th>
                  </tr>
                </thead>
                <tbody>
                  {graph.unresolved_parameters.map((u) => (
                    <tr key={`${u.operation}|${u.parameter}`} className="border-t border-line">
                      <td className="py-1 font-mono text-xs">{u.operation}</td>
                      <td className="py-1 font-mono text-xs">{u.parameter}</td>
                      <td className="py-1 text-xs">{u.location}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}

function consumerLabel(e: GraphEdgeOut): string {
  return e.kind === "auth" ? "Authorization" : `${e.consumer_location}.${e.consumer_field}`;
}

/** Field -> field bindings of one operation, primary first (Prompt 23, FR5.2). */
function BindingList({
  title,
  edges,
  direction,
  onSelect,
}: {
  title: string;
  edges: GraphEdgeOut[];
  direction: "in" | "out";
  onSelect: (id: number) => void;
}) {
  const sorted = [...edges].sort(
    (a, b) => Number(a.role === "alternative") - Number(b.role === "alternative") || b.confidence - a.confidence,
  );
  return (
    <section className="mb-4">
      <h3 className="mb-1.5 text-xs font-medium text-fg-muted">
        {title} ({edges.length})
      </h3>
      {sorted.length === 0 ? (
        <p className="text-xs text-fg-faint">None.</p>
      ) : (
        <ul className="space-y-1.5">
          {sorted.map((e) => (
            <li key={e.id}>
              <button
                className="w-full rounded-ctl border border-line px-2 py-1.5 text-left hover:bg-subtle/60"
                onClick={() => onSelect(e.id)}
                title={e.reason ?? undefined}
              >
                <div className="flex items-center justify-between gap-2 font-mono text-[11px]">
                  <span className="truncate" title={`${e.source}.${e.producer_field} → ${e.target} ${consumerLabel(e)}`}>
                    {direction === "in"
                      ? `${e.source}.${e.producer_field} → ${consumerLabel(e)}`
                      : `${e.producer_field} → ${e.target} ${consumerLabel(e)}`}
                  </span>
                  <span className="shrink-0 text-fg-2">{e.confidence.toFixed(2)}</span>
                </div>
                <div className="mt-0.5 flex gap-2 text-[11px] text-fg-muted">
                  <span className={e.role === "primary" ? "text-teal" : ""}>{e.kind === "auth" ? "auth" : e.role === "primary" ? "used" : "alternative"}</span>
                  <span className="truncate">{e.reason ?? ""}</span>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Field({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <dt className="text-xs text-fg-muted">{label}</dt>
      <dd className={`break-words ${mono ? "font-mono text-xs" : ""}`}>{value}</dd>
    </div>
  );
}
