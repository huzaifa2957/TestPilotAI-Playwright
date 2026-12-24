// Dependency Map edge that follows ELK's orthogonal bend points (M09, FR5.1; Prompt 23).
// Primary data edges are solid teal, alternatives dashed light teal, auth edges dashed grey.
// The confidence label sits on the last straight segment before the target port (UI-10).
import { BaseEdge, EdgeLabelRenderer } from "@xyflow/react";
import type { Edge, EdgeProps } from "@xyflow/react";
import type { EdgeRole, DependencyKind } from "../../api/types";
import type { XY } from "../../lib/elkLayout";

export const EDGE_DATA = "#1F6A75"; // accent teal
export const EDGE_AUTH = "#838A84"; // grey
export const EDGE_SELECTED = "#0B0E0E"; // ink

export type ElkEdgeData = {
  points: XY[];
  role: EdgeRole;
  kind: DependencyKind;
  confidence: number;
  showLabel: boolean;
  /** Index among visible edges entering the same port: labels shift left so they never stack. */
  labelSlot: number;
  dim: boolean;
  selected: boolean;
};
export type ElkFlowEdge = Edge<ElkEdgeData, "elk">;

/** SVG path through the points with rounded corners of radius ``r``. */
export function roundedPath(points: XY[], r = 8): string {
  if (points.length === 0) return "";
  let d = `M ${points[0].x} ${points[0].y}`;
  for (let i = 1; i < points.length - 1; i++) {
    const [a, b, c] = [points[i - 1], points[i], points[i + 1]];
    const d1 = Math.hypot(b.x - a.x, b.y - a.y);
    const d2 = Math.hypot(c.x - b.x, c.y - b.y);
    const k = Math.min(r, d1 / 2, d2 / 2);
    if (k <= 0) {
      d += ` L ${b.x} ${b.y}`;
      continue;
    }
    const p1 = { x: b.x + ((a.x - b.x) / d1) * k, y: b.y + ((a.y - b.y) / d1) * k };
    const p2 = { x: b.x + ((c.x - b.x) / d2) * k, y: b.y + ((c.y - b.y) / d2) * k };
    d += ` L ${p1.x} ${p1.y} Q ${b.x} ${b.y} ${p2.x} ${p2.y}`;
  }
  const last = points[points.length - 1];
  return `${d} L ${last.x} ${last.y}`;
}

export function edgeStyle(role: EdgeRole, kind: DependencyKind, selected: boolean) {
  if (selected) return { stroke: EDGE_SELECTED, strokeWidth: 2.5, strokeDasharray: undefined, opacity: 1 };
  if (kind === "auth") return { stroke: EDGE_AUTH, strokeWidth: 1.25, strokeDasharray: "6 4", opacity: 0.9 };
  if (role === "alternative") return { stroke: EDGE_DATA, strokeWidth: 1, strokeDasharray: "5 4", opacity: 0.4 };
  return { stroke: EDGE_DATA, strokeWidth: 1.5, strokeDasharray: undefined, opacity: 1 };
}

export function ElkEdge({ id, data, markerEnd, interactionWidth }: EdgeProps<ElkFlowEdge>) {
  if (!data || data.points.length < 2) return null;
  const { points, role, kind, confidence, showLabel, labelSlot, dim, selected } = data;
  const style = edgeStyle(role, kind, selected);
  const end = points[points.length - 1];
  const prev = points[points.length - 2];
  // Last straight segment before the target: label centred on it, shifted per slot.
  const segment = Math.abs(end.x - prev.x);
  const lx = end.x - Math.max(22, Math.min(segment / 2, 60)) - labelSlot * 40;
  const ly = end.y;
  return (
    <>
      <BaseEdge
        id={id}
        path={roundedPath(points)}
        markerEnd={markerEnd}
        interactionWidth={interactionWidth ?? 12}
        style={{ ...style, opacity: dim ? 0.15 * style.opacity : style.opacity, transition: "opacity 120ms" }}
      />
      {showLabel && !dim && (
        <EdgeLabelRenderer>
          <div
            className="nodrag nopan pointer-events-none absolute rounded border px-1 font-mono text-[10px] leading-4"
            style={{
              transform: `translate(-50%, -50%) translate(${lx}px, ${ly}px)`,
              zIndex: 1001, // above elevated (zIndex > 0) edge layers
              background: selected ? EDGE_SELECTED : "#FFFFFF",
              color: selected ? "#FFFFFF" : "#151916",
              borderColor: "rgba(0,0,0,0.10)",
              opacity: role === "alternative" && !selected ? 0.75 : 1,
            }}
          >
            {confidence.toFixed(2)}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}
