// Node-editor style operation card of the Dependency Map (M09, FR5.1; Prompt 23).
// Header: method + path, AUTH tag, "Step N" when a sequence is highlighted. Body: one row per
// input field (port dot on the left edge) and per output field (port dot on the right edge).
import { Handle, Position } from "@xyflow/react";
import type { Node, NodeProps } from "@xyflow/react";
import type { GraphNodeOut } from "../../api/types";
import {
  AUTH_FIELD,
  CARD_HEADER,
  CARD_ROW,
  CARD_WIDTH,
  cardHeight,
  inPortId,
  outPortId,
  outputOffset,
} from "../../lib/elkLayout";

export type CardData = {
  op: GraphNodeOut;
  /** Producer of the Authorization token (primary auth edge), if inferred. */
  authSource: string | null;
  step: number | null;
  dim: boolean;
  emphasis: boolean;
  selected: boolean;
};
export type CardNode = Node<CardData, "operation">;

const HANDLE_STYLE = { width: 1, height: 1, minWidth: 0, minHeight: 0, opacity: 0, border: 0 };

function PortDot({ side, y }: { side: "left" | "right"; y: number }) {
  return (
    <span
      aria-hidden
      className="absolute h-2 w-2 rounded-full border border-surface bg-teal"
      style={{ top: y - 4, [side]: -4 }}
    />
  );
}

export function OperationCard({ data }: NodeProps<CardNode>) {
  const { op, authSource, step, dim, emphasis, selected } = data;
  const offset = outputOffset(op);
  const ring = selected ? "border-ink ring-2 ring-ink/20" : emphasis ? "border-teal" : "border-line-strong";
  return (
    <div
      className={`relative rounded-ctl border bg-surface shadow-sm transition-opacity ${ring}`}
      style={{ width: CARD_WIDTH, height: cardHeight(op), opacity: dim ? 0.15 : 1 }}
    >
      <div
        className="flex items-center gap-1.5 border-b border-line bg-subtle/60 px-2"
        style={{ height: CARD_HEADER }}
      >
        <span className="font-mono text-[10.5px] font-semibold tracking-wide text-fg">{op.method}</span>
        <span className="min-w-0 flex-1 truncate font-mono text-[11.5px] text-fg" title={op.id}>
          {op.path}
        </span>
        {op.protected && (
          <span className="rounded bg-warning-tint px-1 font-mono text-[9.5px] font-semibold text-warning-fg">AUTH</span>
        )}
        {step != null && (
          <span className="rounded bg-ink px-1.5 font-mono text-[9.5px] font-semibold text-white">Step {step}</span>
        )}
      </div>

      {op.inputs.map((p, i) => {
        const isAuth = p.field === AUTH_FIELD && p.location === "header";
        const text = isAuth
          ? authSource
            ? `Auth token from ${authSource}`
            : "Auth token (no producer inferred)"
          : `${p.location} ${p.field}`;
        const outputBeside = op.outputs[i - offset] != null && !isAuth;
        return (
          <div
            key={`in-${p.location}-${p.field}`}
            className="absolute left-0 flex items-center pl-2.5 pr-1 font-mono text-[10.5px]"
            style={{ top: CARD_HEADER + i * CARD_ROW, height: CARD_ROW, width: outputBeside ? CARD_WIDTH / 2 : CARD_WIDTH - 8 }}
            title={isAuth ? `Authorization header: ${text}` : text}
          >
            <span className={`truncate ${isAuth ? "text-fg-muted" : "text-fg-2"}`}>{text}</span>
            <PortDot side="left" y={CARD_ROW / 2} />
            <Handle
              id={inPortId(op.id, p.location, p.field)}
              type="target"
              position={Position.Left}
              isConnectable={false}
              style={{ ...HANDLE_STYLE, top: CARD_ROW / 2 }}
            />
          </div>
        );
      })}

      {op.outputs.map((f, i) => (
        <div
          key={`out-${f}`}
          className="absolute right-0 flex items-center justify-end pl-1 pr-2.5 font-mono text-[10.5px] text-fg-2"
          style={{ top: CARD_HEADER + (i + offset) * CARD_ROW, height: CARD_ROW, width: CARD_WIDTH / 2 }}
          title={f}
        >
          <span className="truncate">{f}</span>
          <PortDot side="right" y={CARD_ROW / 2} />
          <Handle
            id={outPortId(op.id, f)}
            type="source"
            position={Position.Right}
            isConnectable={false}
            style={{ ...HANDLE_STYLE, top: CARD_ROW / 2 }}
          />
        </div>
      ))}
    </div>
  );
}

export type ColumnData = { label: string };
export type ColumnNode = Node<ColumnData, "column">;

/** Column header above each layer: "Independent", "Step 1 - Authentication", "Step 2", ... */
export function ColumnHeader({ data }: NodeProps<ColumnNode>) {
  return (
    <div
      className="pointer-events-none border-b border-line-strong pb-1 text-[11px] font-medium uppercase tracking-wide text-fg-muted"
      style={{ width: CARD_WIDTH }}
    >
      {data.label}
    </div>
  );
}
