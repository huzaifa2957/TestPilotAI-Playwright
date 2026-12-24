import { useLayoutEffect, useRef } from "react";
import {
  COLORS,
  DUR,
  EDGES,
  EDGE_GEOMS,
  FAIL_TIMES,
  H,
  NH,
  NODES,
  NODE_BY_KEY,
  NODE_R,
  NW,
  PULSES,
  ROWS,
  ROW_NODE,
  W,
  type NodeKey,
  bezPt,
  ease,
  edgeEnergy,
  failEnergy,
  mixHex,
  nodeEnergy,
  resetFade,
  seg,
} from "./heroScene";

// Landing page M00 hero (Prompt 22, UI only, no FR): a live SVG illustration of a TestPilot AI
// run against the demo bookstore API. Values come from heroScene.ts (= docs/design/hero/scene.py).
// The static layer below is frame t = 0 and is painted with the page; one requestAnimationFrame
// clock then updates SVG attributes through refs (no React state per frame, no animation library).
// Every verdict tag carries a PASS / FAIL text label (UI-7).

const MONO = '"Geist Mono", ui-monospace, monospace';
const SANS = '"Geist", system-ui, sans-serif';
const ARIA =
  "Illustration of a TestPilot AI test run: operations execute in dependency order, four pass and two planted bugs fail";
const TRAIL = 14;
/** Frame shown, still, to prefers-reduced-motion users: all tags visible, failing cards red. */
const REDUCED_T = 5.0;

/** Width estimate before fonts are ready (Geist Mono advance is 0.6 em). */
const estMono = (s: string, size: number) => s.length * size * 0.6;
const estSans = (s: string, size: number) => s.length * size * 0.66;

const FAIL_NODES = Object.keys(FAIL_TIMES) as NodeKey[];
const RIPPLE_DELAYS = [0, 0.18];

interface Els {
  edgePath: SVGPathElement[];
  edgeArrow: SVGPathElement[];
  edgePill: SVGRectElement[];
  edgeText: SVGTextElement[];
  pulse: SVGGElement[];
  trail: SVGCircleElement[][];
  pulseGlow: SVGCircleElement[];
  pulseHead: SVGCircleElement[];
  spark: SVGPathElement[];
  nodeGlow: SVGCircleElement[];
  nodeFail: SVGCircleElement[];
  nodeCard: SVGRectElement[];
  methodPill: SVGRectElement[];
  methodText: SVGTextElement[];
  ripple: SVGRectElement[][];
  tag: SVGGElement[];
  tagPill: SVGRectElement[];
  tagVerdict: SVGTextElement[];
  tagLatency: SVGTextElement[];
}

const emptyEls = (): Els => ({
  edgePath: [],
  edgeArrow: [],
  edgePill: [],
  edgeText: [],
  pulse: [],
  trail: PULSES.map(() => []),
  pulseGlow: [],
  pulseHead: [],
  spark: [],
  nodeGlow: [],
  nodeFail: [],
  nodeCard: [],
  methodPill: [],
  methodText: [],
  ripple: FAIL_NODES.map(() => []),
  tag: [],
  tagPill: [],
  tagVerdict: [],
  tagLatency: [],
});

/** Static tag geometry (before the slide-up transform). */
function tagLayout(i: number, vw: number, lw: number) {
  const n = NODE_BY_KEY[ROW_NODE[i]];
  const tw = 12 + vw + 10 + lw + 12;
  const tx = n.x + NW / 2 - tw;
  const ty = n.y - NH / 2 - 40;
  return { tw, tx, ty, vx: tx + 12, lx: tx + 12 + vw + 10, by: ty + 19 };
}

// Attribute writes are skipped when the value did not change, so idle frames touch nothing.
const cache = new WeakMap<Element, Record<string, string>>();
function setA(el: Element | undefined, name: string, value: string | number) {
  if (!el) return;
  const v = typeof value === "number" ? String(Math.round(value * 1000) / 1000) : value;
  let c = cache.get(el);
  if (!c) cache.set(el, (c = {}));
  if (c[name] === v) return;
  c[name] = v;
  el.setAttribute(name, v);
}

/** Apply the scene at time t (seconds, 0..DUR) to the SVG elements. Attribute updates only. */
function renderFrame(els: Els, t: number) {
  // edges: brighten after a pulse passes, then decay
  EDGES.forEach((e, i) => {
    const en = edgeEnergy(i, t);
    const base = e.kind === "data" ? COLORS.teal : COLORS.authEdge;
    const mix = mixHex(base, COLORS.tealHi, en);
    setA(els.edgePath[i], "stroke", mix);
    setA(els.edgePath[i], "stroke-width", 2 + en * 1.2);
    setA(els.edgeArrow[i], "fill", mix);
    setA(els.edgePill[i], "stroke", mix);
    setA(els.edgeText[i], "fill", en < 0.3 ? COLORS.text2 : COLORS.tealHi);
  });

  // pulses: head + glow + fading trail + flickering sparks
  PULSES.forEach(([ei, start, dur], p) => {
    const u = (t - start) / dur;
    const on = u >= 0 && u <= 1;
    setA(els.pulse[p], "display", on ? "inline" : "none");
    if (!on) return;
    const b = EDGE_GEOMS[ei].bez;
    for (let k = 0; k < TRAIL; k++) {
      const uu = u - k * 0.022;
      const c = els.trail[p][k];
      if (uu < 0) {
        setA(c, "visibility", "hidden");
        continue;
      }
      const [x, y] = bezPt(b, ease(uu));
      setA(c, "visibility", "visible");
      setA(c, "cx", x);
      setA(c, "cy", y);
    }
    const [px, py] = bezPt(b, ease(u));
    setA(els.pulseGlow[p], "cx", px);
    setA(els.pulseGlow[p], "cy", py);
    setA(els.pulseHead[p], "cx", px);
    setA(els.pulseHead[p], "cy", py);
    let d = "";
    for (let s = 0; s < 4; s++) {
      const ang = (t * 37 + s * 1.7 + ei) % (2 * Math.PI);
      const r1 = 7;
      const r2 = 13 + 4 * Math.sin(t * 50 + s);
      d += `M${(px + r1 * Math.cos(ang)).toFixed(1)},${(py + r1 * Math.sin(ang)).toFixed(1)}L${(
        px +
        r2 * Math.cos(ang + 0.3)
      ).toFixed(1)},${(py + r2 * Math.sin(ang + 0.3)).toFixed(1)}`;
    }
    setA(els.spark[p], "d", d);
  });

  // nodes: teal glow when a pulse arrives, red glow and border on failing steps
  NODES.forEach((n, i) => {
    const en = nodeEnergy(n.key, t);
    const fe = failEnergy(n.key, t);
    setA(els.nodeGlow[i], "opacity", en > 0.02 ? 0.22 * en : 0);
    setA(els.nodeFail[i], "opacity", fe > 0.02 ? 0.25 * fe : 0);
    setA(els.nodeCard[i], "stroke", fe > en ? COLORS.fail : COLORS.tealHi);
    setA(els.nodeCard[i], "stroke-opacity", 0.12 + 0.75 * Math.max(en, fe));
  });

  // failure ripple: the card outline expands 4 -> 30 px and fades (two rings, 0.18 s apart)
  FAIL_NODES.forEach((key, f) => {
    const tf = FAIL_TIMES[key] as number;
    const n = NODE_BY_KEY[key];
    RIPPLE_DELAYS.forEach((dl, r) => {
      const el = els.ripple[f][r];
      const k = seg(t, tf + dl, tf + dl + 0.7);
      if (!(k > 0 && k < 1)) {
        setA(el, "visibility", "hidden");
        return;
      }
      const g = 4 + 26 * ease(k);
      setA(el, "visibility", "visible");
      setA(el, "x", n.x - NW / 2 - g);
      setA(el, "y", n.y - NH / 2 - g);
      setA(el, "width", NW + 2 * g);
      setA(el, "height", NH + 2 * g);
      setA(el, "rx", NODE_R + g * 0.5);
      setA(el, "stroke-opacity", 0.75 * (1 - k));
    });
  });

  // verdict tags: fade in and slide up 8 px over 0.25 s when the step finishes
  const rf = resetFade(t);
  ROWS.forEach((row, i) => {
    const a = ease(seg(t, row.time, row.time + 0.25)) * rf;
    setA(els.tag[i], "opacity", a);
    setA(els.tag[i], "transform", `translate(0 ${((1 - a) * 8).toFixed(2)})`);
  });
}

/** Resize label pills, method pills and verdict tags to the measured text widths (after fonts load). */
function measure(els: Els) {
  EDGES.forEach((_, i) => {
    const t = els.edgeText[i];
    if (!t) return;
    const tw = t.getComputedTextLength();
    const [mx] = EDGE_GEOMS[i].mid;
    setA(els.edgePill[i], "x", mx - tw / 2 - 8);
    setA(els.edgePill[i], "width", tw + 16);
  });
  NODES.forEach((_, i) => {
    const t = els.methodText[i];
    if (t) setA(els.methodPill[i], "width", t.getComputedTextLength() + 14);
  });
  ROWS.forEach((_, i) => {
    const v = els.tagVerdict[i];
    const l = els.tagLatency[i];
    if (!v || !l) return;
    const L = tagLayout(i, v.getComputedTextLength(), l.getComputedTextLength());
    setA(els.tagPill[i], "x", L.tx);
    setA(els.tagPill[i], "width", L.tw);
    setA(v, "x", L.vx);
    setA(l, "x", L.lx);
  });
}

/** Live SVG illustration of a test run for the landing hero (M00). */
export default function HeroAnimation() {
  const rootRef = useRef<SVGSVGElement>(null);
  const els = useRef<Els>(emptyEls());
  const E = els.current;

  useLayoutEffect(() => {
    const svg = rootRef.current;
    if (!svg) return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    let reduced = mq.matches;
    let inView = true;
    let raf = 0;
    let last: number | null = null;
    let elapsed = 0;
    let seeking = false;
    let alive = true;

    const tick = (ts: number) => {
      // clamp the step so a throttled or resumed frame never jumps ahead
      if (last !== null) elapsed += Math.min(ts - last, 100) / 1000;
      last = ts;
      renderFrame(E, elapsed % DUR);
      raf = requestAnimationFrame(tick);
    };
    const update = () => {
      const run = inView && !document.hidden && !reduced && !seeking;
      if (run && !raf) {
        last = null;
        raf = requestAnimationFrame(tick);
      } else if (!run && raf) {
        cancelAnimationFrame(raf);
        raf = 0;
      }
      if (reduced && !seeking) renderFrame(E, REDUCED_T);
    };

    renderFrame(E, reduced ? REDUCED_T : 0);

    const io = new IntersectionObserver((entries) => {
      inView = entries.some((e) => e.isIntersecting);
      update();
    });
    io.observe(svg);
    const onVis = () => update();
    document.addEventListener("visibilitychange", onVis);
    const onMq = () => {
      reduced = mq.matches;
      if (!reduced) renderFrame(E, elapsed % DUR);
      update();
    };
    mq.addEventListener("change", onMq);

    document.fonts?.ready.then(() => {
      if (alive) measure(E);
    });

    // Dev-only hook for comparing frames with docs/design/hero/hero-keyframes.png:
    // __heroSeek(4.6) freezes at t = 4.6 s, __heroSeek(null) resumes.
    if (import.meta.env.DEV) {
      (window as unknown as { __heroSeek?: (t: number | null) => void }).__heroSeek = (t) => {
        seeking = t !== null;
        if (t !== null) {
          elapsed = t;
          renderFrame(E, t);
        }
        update();
      };
    }

    update();
    return () => {
      alive = false;
      if (raf) cancelAnimationFrame(raf);
      io.disconnect();
      document.removeEventListener("visibilitychange", onVis);
      mq.removeEventListener("change", onMq);
    };
  }, [E]);

  return (
    <svg
      ref={rootRef}
      viewBox={`0 0 ${W} ${H}`}
      preserveAspectRatio="xMidYMid meet"
      width="100%"
      role="img"
      aria-label={ARIA}
      className="block h-auto"
    >
      <defs>
        <pattern id="hero-dots" width="28" height="28" patternUnits="userSpaceOnUse">
          <rect x="14" y="14" width="1.6" height="1.6" fill="#FFFFFF" fillOpacity="0.055" />
        </pattern>
        {(
          [
            ["hero-g-teal", COLORS.teal],
            ["hero-g-hi", COLORS.tealHi],
            ["hero-g-fail", COLORS.fail],
          ] as const
        ).map(([id, c]) => (
          <radialGradient key={id} id={id}>
            <stop offset="0" stopColor={c} stopOpacity="1" />
            <stop offset="1" stopColor={c} stopOpacity="0" />
          </radialGradient>
        ))}
      </defs>

      {/* background, soft teal glow behind the graph, dotted grid */}
      <rect width={W} height={H} fill={COLORS.bg} />
      <circle cx="800" cy="420" r="820" fill="url(#hero-g-teal)" opacity="0.11" />
      <rect width={W} height={H} fill="url(#hero-dots)" />

      {/* edges with arrow heads and label pills */}
      {EDGES.map((e, i) => {
        const g = EDGE_GEOMS[i];
        const base = e.kind === "data" ? COLORS.teal : COLORS.authEdge;
        const tw = estMono(e.label, 13);
        const [mx, my] = g.mid;
        return (
          <g key={`${e.src}-${e.dst}`}>
            <path
              ref={(el) => {
                if (el) E.edgePath[i] = el;
              }}
              d={g.d}
              fill="none"
              stroke={base}
              strokeOpacity="0.85"
              strokeWidth="2"
              strokeDasharray={e.kind === "auth" ? "7 7" : undefined}
            />
            <path
              ref={(el) => {
                if (el) E.edgeArrow[i] = el;
              }}
              d={g.arrow}
              fill={base}
              fillOpacity="0.85"
            />
            <rect
              ref={(el) => {
                if (el) E.edgePill[i] = el;
              }}
              x={mx - tw / 2 - 8}
              y={my - 12}
              width={tw + 16}
              height="24"
              rx="12"
              fill={COLORS.bg}
              stroke={base}
              strokeOpacity="0.9"
              strokeWidth="1"
            />
            <text
              ref={(el) => {
                if (el) E.edgeText[i] = el;
              }}
              x={mx}
              y={my + 4.5}
              textAnchor="middle"
              fontFamily={MONO}
              fontSize="13"
              fill={COLORS.text2}
            >
              {e.label}
            </text>
          </g>
        );
      })}

      {/* pulses (hidden at t = 0) */}
      {PULSES.map(([ei, start], p) => (
        <g
          key={`${ei}-${start}`}
          ref={(el) => {
            if (el) E.pulse[p] = el;
          }}
          display="none"
        >
          {Array.from({ length: TRAIL }, (_, k) => (
            <circle
              key={k}
              ref={(el) => {
                if (el) E.trail[p][k] = el;
              }}
              r={16 - k * 0.8}
              fill="url(#hero-g-hi)"
              opacity={0.55 * (1 - k / TRAIL)}
            />
          ))}
          <circle
            ref={(el) => {
              if (el) E.pulseGlow[p] = el;
            }}
            r="34"
            fill="url(#hero-g-hi)"
            opacity="0.45"
          />
          <circle
            ref={(el) => {
              if (el) E.pulseHead[p] = el;
            }}
            r="4.2"
            fill="#FFFFFF"
            fillOpacity="0.95"
          />
          <path
            ref={(el) => {
              if (el) E.spark[p] = el;
            }}
            fill="none"
            stroke={COLORS.tealHi}
            strokeOpacity="0.8"
            strokeWidth="1.2"
          />
        </g>
      ))}

      {/* operation cards with their glows */}
      {NODES.map((n, i) => {
        const left = n.x - NW / 2;
        return (
          <g key={n.key}>
            <circle
              ref={(el) => {
                if (el) E.nodeGlow[i] = el;
              }}
              cx={n.x}
              cy={n.y}
              r="150"
              fill="url(#hero-g-hi)"
              opacity="0"
            />
            <circle
              ref={(el) => {
                if (el) E.nodeFail[i] = el;
              }}
              cx={n.x}
              cy={n.y}
              r="140"
              fill="url(#hero-g-fail)"
              opacity="0"
            />
            <rect
              ref={(el) => {
                if (el) E.nodeCard[i] = el;
              }}
              x={left}
              y={n.y - NH / 2}
              width={NW}
              height={NH}
              rx={NODE_R}
              fill={COLORS.card}
              stroke={COLORS.tealHi}
              strokeOpacity="0.12"
              strokeWidth="1.4"
            />
            <rect
              ref={(el) => {
                if (el) E.methodPill[i] = el;
              }}
              x={left + 14}
              y={n.y - 28}
              width={estMono(n.method, 13) + 14}
              height="22"
              rx="6"
              fill="#FFFFFF"
              fillOpacity="0.07"
            />
            <text
              ref={(el) => {
                if (el) E.methodText[i] = el;
              }}
              x={left + 21}
              y={n.y - 12.5}
              fontFamily={MONO}
              fontSize="13"
              fontWeight="700"
              fill={COLORS.tealHi}
            >
              {n.method}
            </text>
            <text x={left + 14} y={n.y + 24} fontFamily={MONO} fontSize="17" fill={COLORS.text}>
              {n.path}
            </text>
          </g>
        );
      })}

      {/* failure ripples (BUG-03 on POST /orders, BUG-04 on GET /orders/{orderId}) */}
      {FAIL_NODES.map((key, f) =>
        RIPPLE_DELAYS.map((dl, r) => (
          <rect
            key={`${key}-${dl}`}
            ref={(el) => {
              if (el) E.ripple[f][r] = el;
            }}
            visibility="hidden"
            fill="none"
            stroke={COLORS.fail}
            strokeWidth="2"
          />
        )),
      )}

      {/* verdict tags (each carries its PASS / FAIL text, UI-7) */}
      {ROWS.map((row, i) => {
        const L = tagLayout(i, estSans(row.verdict, 14), estMono(row.latency, 13));
        const col = row.verdict === "PASS" ? COLORS.pass : COLORS.fail;
        return (
          <g
            key={`${row.method} ${row.path}`}
            ref={(el) => {
              if (el) E.tag[i] = el;
            }}
            opacity="0"
            transform="translate(0 8)"
          >
            <rect
              ref={(el) => {
                if (el) E.tagPill[i] = el;
              }}
              x={L.tx}
              y={L.ty}
              width={L.tw}
              height="28"
              rx="14"
              fill={COLORS.bg}
              stroke={col}
              strokeOpacity="0.7"
              strokeWidth="1.2"
            />
            <text
              ref={(el) => {
                if (el) E.tagVerdict[i] = el;
              }}
              x={L.vx}
              y={L.by}
              fontFamily={SANS}
              fontSize="14"
              fontWeight="600"
              fill={col}
            >
              {row.verdict}
            </text>
            <text
              ref={(el) => {
                if (el) E.tagLatency[i] = el;
              }}
              x={L.lx}
              y={L.by}
              fontFamily={MONO}
              fontSize="13"
              fill={COLORS.text2}
            >
              {row.latency}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
