// Column layout of the Operation Dependency Graph with ELK "layered" (M09, FR5.1, FR5.3; Prompt 23).
// Each operation is an ELK node with field ports (west = inputs, east = outputs) at fixed
// positions that match the card rows; the API "layer" pins each node to its column through
// ELK partitioning. ELK runs in a Web Worker; results are cached per spec + visible edge set.
import ElkConstructor from "elkjs/lib/elk-api";
import type { ELK, ElkExtendedEdge, ElkNode } from "elkjs/lib/elk-api";
import elkWorkerUrl from "elkjs/lib/elk-worker.min.js?url";
import type { GraphEdgeOut, GraphNodeOut } from "../api/types";

export const CARD_WIDTH = 240;
export const CARD_HEADER = 36;
export const CARD_ROW = 22;
export const CARD_PAD_BOTTOM = 8;
export const AUTH_FIELD = "Authorization";

export type XY = { x: number; y: number };
export type NodeBox = { x: number; y: number; width: number; height: number };
export type LayoutResult = {
  nodes: Record<string, NodeBox>;
  /** Start point, bend points and end point of each edge (by edge id). */
  edges: Record<string, XY[]>;
  ms: number;
};

/** Protected cards give the Authorization input a full-width first row; outputs start below it. */
export function outputOffset(n: GraphNodeOut): number {
  return n.inputs[0]?.field === AUTH_FIELD && n.inputs[0]?.location === "header" ? 1 : 0;
}

export function cardHeight(n: GraphNodeOut): number {
  const rows = Math.max(n.inputs.length, n.outputs.length + outputOffset(n), 1);
  return CARD_HEADER + rows * CARD_ROW + CARD_PAD_BOTTOM;
}

/** Y of the i-th row centre inside a card (the port dot). */
export function rowY(i: number): number {
  return CARD_HEADER + i * CARD_ROW + CARD_ROW / 2;
}

export const inPortId = (node: string, location: string, field: string) => `${node}::in:${location}:${field}`;
export const outPortId = (node: string, field: string) => `${node}::out:${field}`;

/** Source and target port ids of an edge; auth edges enter the "Authorization" row. */
export function edgePorts(e: GraphEdgeOut): { source: string; target: string } {
  const target =
    e.kind === "auth"
      ? inPortId(e.target, "header", AUTH_FIELD)
      : inPortId(e.target, e.consumer_location ?? "", e.consumer_field ?? "");
  return { source: outPortId(e.source, e.producer_field ?? ""), target };
}

const ROOT_OPTIONS: Record<string, string> = {
  "elk.algorithm": "layered",
  "elk.direction": "RIGHT",
  "elk.partitioning.activate": "true",
  // Partitions only apply inside one component: lay out all operations as one graph so that
  // unconnected operations still land in their column.
  "elk.separateConnectedComponents": "false",
  "elk.layered.crossingMinimization.strategy": "LAYER_SWEEP",
  "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",
  "elk.layered.spacing.nodeNodeBetweenLayers": "140",
  "elk.spacing.nodeNode": "36",
  "elk.edgeRouting": "ORTHOGONAL",
  "elk.layered.spacing.edgeNodeBetweenLayers": "24",
  "elk.spacing.edgeEdge": "10",
  "elk.layered.considerModelOrder.strategy": "NODES_AND_EDGES",
  "elk.padding": "[top=56,left=24,bottom=24,right=24]",
};

/** Above this many visible edges NETWORK_SIMPLEX gets slow (Petstore, all alternatives: ~8 s). */
export const DENSE_EDGE_LIMIT = 40;

/**
 * Fast profile for dense views (e.g. "Show alternatives" on Petstore): Brandes-Koepf placement,
 * thoroughness 1, no greedy switch, no model order. Measured ~0.4 s instead of ~8 s for 183 edges.
 */
const DENSE_OPTIONS: Record<string, string> = {
  "elk.layered.nodePlacement.strategy": "BRANDES_KOEPF",
  "elk.layered.thoroughness": "1",
  "elk.layered.crossingMinimization.greedySwitch.type": "OFF",
  "elk.layered.considerModelOrder.strategy": "NONE",
};

/** Pure: the ELK graph for the given nodes and the currently visible edges. */
export function buildElkGraph(nodes: GraphNodeOut[], visible: GraphEdgeOut[]): ElkNode {
  const ports = new Set<string>();
  const children: ElkNode[] = nodes.map((n) => {
    const inPorts = n.inputs.map((p, i) => {
      const id = inPortId(n.id, p.location, p.field);
      ports.add(id);
      return { id, x: 0, y: rowY(i), width: 0, height: 0, layoutOptions: { "elk.port.side": "WEST" } };
    });
    const offset = outputOffset(n);
    const outPorts = n.outputs.map((f, i) => {
      const id = outPortId(n.id, f);
      ports.add(id);
      return { id, x: CARD_WIDTH, y: rowY(i + offset), width: 0, height: 0, layoutOptions: { "elk.port.side": "EAST" } };
    });
    return {
      id: n.id,
      width: CARD_WIDTH,
      height: cardHeight(n),
      layoutOptions: {
        "elk.portConstraints": "FIXED_POS",
        // Independent nodes (-1) get partition 0, the first column.
        "elk.partitioning.partition": String(n.layer + 1),
      },
      ports: [...inPorts, ...outPorts],
    };
  });
  const edges: ElkExtendedEdge[] = [];
  for (const e of visible) {
    const { source, target } = edgePorts(e);
    if (ports.has(source) && ports.has(target)) edges.push({ id: String(e.id), sources: [source], targets: [target] });
  }
  const layoutOptions = edges.length > DENSE_EDGE_LIMIT ? { ...ROOT_OPTIONS, ...DENSE_OPTIONS } : ROOT_OPTIONS;
  return { id: "root", layoutOptions, children, edges };
}

let elk: ELK | null = null;

async function getElk(): Promise<ELK> {
  if (elk) return elk;
  try {
    elk = new ElkConstructor({ workerFactory: () => new Worker(elkWorkerUrl) });
  } catch {
    // No Web Worker available: run ELK on the main thread (Petstore still lays out in < 1 s).
    const { default: Bundled } = await import("elkjs/lib/elk.bundled.js");
    elk = new Bundled() as ELK;
  }
  return elk;
}

let warmed: Promise<unknown> | null = null;

/**
 * Start the worker and run a tiny layered layout once, so the worker script, ELK's one-off
 * initialisation and the first-run JIT of the layered code are done before the real layout.
 */
export function prewarmElk(): void {
  if (warmed) return;
  const node = (id: string, partition: number): GraphNodeOut => ({
    id, method: "GET", path: `/${id}`, protected: false, layer: partition,
    inputs: [{ field: "x", location: "path" }], outputs: ["x"],
  });
  const nodes = [node("a", 0), node("b", 1), node("c", 2)];
  const edge = (id: number, source: string, target: string): GraphEdgeOut => ({
    id, source, target, kind: "data", confidence: 1, role: "primary",
    producer_field: "x", consumer_field: "x", consumer_location: "path", reason: null,
  });
  warmed = getElk()
    .then((e) => e.layout(buildElkGraph(nodes, [edge(1, "a", "b"), edge(2, "b", "c"), edge(3, "a", "c")])))
    .catch(() => undefined);
}

const cache = new Map<string, LayoutResult>();

/** Lay out (or return the cached layout for) one spec + one visible edge set. */
export async function layoutGraph(
  cacheKey: string,
  nodes: GraphNodeOut[],
  visible: GraphEdgeOut[],
): Promise<LayoutResult> {
  const hit = cache.get(cacheKey);
  if (hit) return hit;
  const t0 = performance.now();
  const engine = await getElk();
  const out = await engine.layout(buildElkGraph(nodes, visible));
  const result: LayoutResult = { nodes: {}, edges: {}, ms: 0 };
  for (const c of out.children ?? []) {
    result.nodes[c.id] = { x: c.x ?? 0, y: c.y ?? 0, width: c.width ?? CARD_WIDTH, height: c.height ?? 0 };
  }
  for (const e of out.edges ?? []) {
    const s = e.sections?.[0];
    if (s) result.edges[e.id] = [s.startPoint, ...(s.bendPoints ?? []), s.endPoint];
  }
  result.ms = Math.round(performance.now() - t0);
  cache.set(cacheKey, result);
  return result;
}
