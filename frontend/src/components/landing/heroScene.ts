// Hero animation scene data for the landing page M00 (Prompt 22, UI only, no FR).
// Every value is copied from docs/design/hero/scene.py (the reference that rendered
// hero-loop.mp4); do not change a value here without changing it there.
// The latencies are illustrative: this is an illustration of a run against the demo bookstore API.

export const W = 1600;
export const H = 900;
/** Loop duration in seconds. */
export const DUR = 10;

export const COLORS = {
  bg: "#0F1311",
  card: "#161C19",
  text: "#F5F5F4",
  text2: "#9AA39C",
  teal: "#1F6A75",
  tealHi: "#5FD4E0",
  authEdge: "#3A5558",
  pass: "#34C77B",
  fail: "#FF6B5B",
} as const;

export type NodeKey = "login" | "books" | "book" | "orders" | "order" | "delete";

export interface SceneNode {
  key: NodeKey;
  method: string;
  path: string;
  /** Card centre x. */
  x: number;
  /** Card centre y. */
  y: number;
}

/** Same order as the NODES dict in scene.py (it is also the draw order). */
export const NODES: SceneNode[] = [
  { key: "login", method: "POST", path: "/auth/login", x: 300, y: 510 },
  { key: "books", method: "POST", path: "/books", x: 630, y: 330 },
  { key: "book", method: "GET", path: "/books/{bookId}", x: 970, y: 210 },
  { key: "orders", method: "POST", path: "/orders", x: 970, y: 510 },
  { key: "order", method: "GET", path: "/orders/{orderId}", x: 1300, y: 380 },
  { key: "delete", method: "DELETE", path: "/orders/{orderId}", x: 1300, y: 680 },
];
export const NODE_BY_KEY: Record<NodeKey, SceneNode> = Object.fromEntries(NODES.map((n) => [n.key, n])) as Record<
  NodeKey,
  SceneNode
>;

export const NW = 214;
export const NH = 78;
export const NODE_R = 12;

export interface SceneEdge {
  src: NodeKey;
  dst: NodeKey;
  kind: "data" | "auth";
  label: string;
}

export const EDGES: SceneEdge[] = [
  { src: "login", dst: "books", kind: "auth", label: "token" },
  { src: "login", dst: "orders", kind: "auth", label: "token" },
  { src: "books", dst: "book", kind: "data", label: "0.90" },
  { src: "books", dst: "orders", kind: "data", label: "0.90" },
  { src: "orders", dst: "order", kind: "data", label: "0.90" },
  { src: "orders", dst: "delete", kind: "data", label: "0.90" },
];

/** Pulse schedule: [edge index, start s, duration s]. */
export const PULSES: [number, number, number][] = [
  [0, 2.0, 0.7],
  [3, 2.75, 0.7],
  [4, 3.5, 0.7],
  [2, 2.75, 0.8],
  [5, 3.5, 0.8],
  [1, 2.0, 1.0],
];

export interface SceneRow {
  /** Time (s) the step finishes executing; its verdict tag pops up then. */
  time: number;
  method: string;
  path: string;
  verdict: "PASS" | "FAIL";
  latency: string;
  /** Node that fails (BUG-03 on POST /orders, BUG-04 on GET /orders/{orderId}), else null. */
  failNode: NodeKey | null;
}

export const ROWS: SceneRow[] = [
  { time: 2.05, method: "POST", path: "/auth/login", verdict: "PASS", latency: "14 ms", failNode: null },
  { time: 2.7, method: "POST", path: "/books", verdict: "PASS", latency: "19 ms", failNode: null },
  { time: 3.45, method: "POST", path: "/orders", verdict: "FAIL", latency: "22 ms", failNode: "orders" },
  { time: 3.55, method: "GET", path: "/books/{bookId}", verdict: "PASS", latency: "9 ms", failNode: null },
  { time: 4.2, method: "GET", path: "/orders/{orderId}", verdict: "FAIL", latency: "12 ms", failNode: "order" },
  { time: 4.3, method: "DELETE", path: "/orders/{orderId}", verdict: "PASS", latency: "11 ms", failNode: null },
];
export const ROW_NODE: NodeKey[] = ["login", "books", "orders", "book", "order", "delete"];

/** Failing node -> time its step finishes. */
export const FAIL_TIMES: Partial<Record<NodeKey, number>> = Object.fromEntries(
  ROWS.filter((r) => r.failNode).map((r) => [r.failNode, r.time]),
);

// ---------------------------------------------------------------- timing helpers

/** Clamp x to [a, b]. */
export function clamp(x: number, a = 0, b = 1): number {
  return Math.max(a, Math.min(b, x));
}

/** Smoothstep ease on [0, 1]. */
export function ease(x: number): number {
  const c = clamp(x);
  return c * c * (3 - 2 * c);
}

/** Progress of t through the segment [a, b], clamped to [0, 1]. */
export function seg(t: number, a: number, b: number): number {
  return clamp((t - a) / (b - a));
}

/** 1 while the run is shown, fading to 0 between 8.9 s and 9.8 s, so frame 10 s equals frame 0 s. */
export function resetFade(t: number): number {
  return 1 - ease(seg(t, 8.9, 9.8));
}

/** Brightness of edge i at time t (0..1), as edge_energy() in scene.py. */
export function edgeEnergy(i: number, t: number): number {
  let e = 0;
  for (const [ei, start, dur] of PULSES) {
    if (ei !== i || start > t) continue;
    e = Math.max(e, t >= start + dur * 0.2 ? Math.exp(-Math.max(0, t - (start + dur)) * 1.2) : 0.6);
  }
  return e * resetFade(t);
}

/** Teal glow of a node at time t (0..1), as node_energy() in scene.py. */
export function nodeEnergy(key: NodeKey, t: number): number {
  let e = 0;
  for (const [ei, start, dur] of PULSES) {
    const edge = EDGES[ei];
    if (edge.dst === key || (edge.src === key && key === "login")) {
      const arrive = edge.dst === key ? start + dur : start;
      if (t >= arrive) e = Math.max(e, Math.exp(-(t - arrive) * 2.0));
    }
  }
  return e * resetFade(t);
}

/** Red glow of a failing node at time t (0..1), as fail_e in draw() of scene.py. */
export function failEnergy(key: NodeKey, t: number): number {
  const tf = FAIL_TIMES[key];
  if (tf === undefined || t < tf) return 0;
  const rf = resetFade(t);
  return Math.max(Math.exp(-(t - tf) * 1.1) * rf, 0.35 * rf);
}

// ---------------------------------------------------------------- geometry

export type Pt = [number, number];
export type Bezier = [Pt, Pt, Pt, Pt];

/** Right edge centre ("out") or left edge centre ("in") of a card. */
export function nodeAnchor(key: NodeKey, side: "out" | "in"): Pt {
  const n = NODE_BY_KEY[key];
  return side === "out" ? [n.x + NW / 2, n.y] : [n.x - NW / 2, n.y];
}

/** Cubic Bezier with control points offset horizontally by half the x-distance (bez() in scene.py). */
export function bez(p0: Pt, p3: Pt): Bezier {
  const dx = (p3[0] - p0[0]) * 0.5;
  return [p0, [p0[0] + dx, p0[1]], [p3[0] - dx, p3[1]], p3];
}

/** Point at parameter u of a cubic Bezier (bez_pt() in scene.py). */
export function bezPt(b: Bezier, u: number): Pt {
  const [p0, p1, p2, p3] = b;
  const m = 1 - u;
  const x = m ** 3 * p0[0] + 3 * m * m * u * p1[0] + 3 * m * u * u * p2[0] + u ** 3 * p3[0];
  const y = m ** 3 * p0[1] + 3 * m * m * u * p1[1] + 3 * m * u * u * p2[1] + u ** 3 * p3[1];
  return [x, y];
}

export interface EdgeGeom {
  bez: Bezier;
  /** SVG path data of the curve. */
  d: string;
  /** SVG path data of the arrow head at the target. */
  arrow: string;
  /** Label pill centre (curve midpoint). */
  mid: Pt;
}

/** Precomputed geometry of edge i. */
export function edgeGeom(i: number): EdgeGeom {
  const e = EDGES[i];
  const b = bez(nodeAnchor(e.src, "out"), nodeAnchor(e.dst, "in"));
  const [p0, p1, p2, p3] = b;
  const [x3, y3] = p3;
  return {
    bez: b,
    d: `M${p0[0]},${p0[1]} C${p1[0]},${p1[1]} ${p2[0]},${p2[1]} ${x3},${y3}`,
    arrow: `M${x3},${y3} L${x3 - 9},${y3 - 5} L${x3 - 9},${y3 + 5} Z`,
    mid: bezPt(b, 0.5),
  };
}

export const EDGE_GEOMS: EdgeGeom[] = EDGES.map((_, i) => edgeGeom(i));

// ---------------------------------------------------------------- colour

function hexToRgb(h: string): [number, number, number] {
  const n = parseInt(h.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** Linear mix of two #RRGGBB colours, k in [0, 1]; returns rgb(). */
export function mixHex(a: string, b: string, k: number): string {
  const ca = hexToRgb(a);
  const cb = hexToRgb(b);
  const c = ca.map((v, i) => Math.round(v + (cb[i] - v) * k));
  return `rgb(${c[0]},${c[1]},${c[2]})`;
}
