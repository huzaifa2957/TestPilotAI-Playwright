"""TestPilot AI hero animation: dark 'electric' API-testing loop, drawn with cairo."""
import math
import subprocess
import sys

import cairocffi as cairo

W, H, FPS, DUR = 1600, 900, 30, 10.0

BG = (0x0F, 0x13, 0x11)
CARD = (0x16, 0x1C, 0x19)
TEXT = (0xF5, 0xF5, 0xF4)
TEXT2 = (0x9A, 0xA3, 0x9C)
TEAL = (0x1F, 0x6A, 0x75)
TEAL_HI = (0x5F, 0xD4, 0xE0)
PASS = (0x34, 0xC7, 0x7B)
FAIL = (0xFF, 0x6B, 0x5B)


def rgb(c, a=1.0):
    return (c[0] / 255, c[1] / 255, c[2] / 255, a)


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def seg(t, a, b):
    return clamp((t - a) / (b - a))


NODES = {
    "login": ("POST", "/auth/login", 300, 510),
    "books": ("POST", "/books", 630, 330),
    "book": ("GET", "/books/{bookId}", 970, 210),
    "orders": ("POST", "/orders", 970, 510),
    "order": ("GET", "/orders/{orderId}", 1300, 380),
    "delete": ("DELETE", "/orders/{orderId}", 1300, 680),
}
NW, NH = 214, 78

EDGES = [  # (src, dst, kind, label)
    ("login", "books", "auth", "token"),
    ("login", "orders", "auth", "token"),
    ("books", "book", "data", "0.90"),
    ("books", "orders", "data", "0.90"),
    ("orders", "order", "data", "0.90"),
    ("orders", "delete", "data", "0.90"),
]

# pulse schedule: (edge index, start, duration)
PULSES = [(0, 2.0, 0.7), (3, 2.75, 0.7), (4, 3.5, 0.7), (2, 2.75, 0.8), (5, 3.5, 0.8),
          (1, 2.0, 1.0)]

# result rows: (time, method, path, verdict, reason, node that sparks)
ROWS = [  # (time the step finishes executing, method, path, verdict, latency, failing node)
    (2.05, "POST", "/auth/login", "PASS", "14 ms", None),
    (2.70, "POST", "/books", "PASS", "19 ms", None),
    (3.45, "POST", "/orders", "FAIL", "22 ms", "orders"),
    (3.55, "GET", "/books/{bookId}", "PASS", "9 ms", None),
    (4.20, "GET", "/orders/{orderId}", "FAIL", "12 ms", "order"),
    (4.30, "DELETE", "/orders/{orderId}", "PASS", "11 ms", None),
]
ROW_NODE = ["login", "books", "orders", "book", "order", "delete"]


def node_anchor(key, side):
    _, _, x, y = NODES[key]
    return (x + NW / 2, y) if side == "out" else (x - NW / 2, y)


def bez(p0, p3):
    dx = (p3[0] - p0[0]) * 0.5
    return p0, (p0[0] + dx, p0[1]), (p3[0] - dx, p3[1]), p3


def bez_pt(b, u):
    p0, p1, p2, p3 = b
    m = 1 - u
    x = m ** 3 * p0[0] + 3 * m * m * u * p1[0] + 3 * m * u * u * p2[0] + u ** 3 * p3[0]
    y = m ** 3 * p0[1] + 3 * m * m * u * p1[1] + 3 * m * u * u * p2[1] + u ** 3 * p3[1]
    return x, y


def font(ctx, family, size, bold=False):
    ctx.select_font_face(family, cairo.FONT_SLANT_NORMAL,
                         cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)


def text(ctx, s, x, y, color, family="Geist", size=16, bold=False, align="left"):
    font(ctx, family, size, bold)
    w = ctx.text_extents(s)[4]
    if align == "center":
        x -= w / 2
    elif align == "right":
        x -= w
    ctx.set_source_rgba(*color)
    ctx.move_to(x, y)
    ctx.show_text(s)
    return w


def rrect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def glow(ctx, x, y, r, color, a):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *rgb(color, a))
    g.add_color_stop_rgba(1, *rgb(color, 0))
    ctx.set_source(g)
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.fill()


def reset_fade(t):
    """1 while the run is shown, fading to 0 in the last second (loop back to frame 0)."""
    return 1 - ease(seg(t, 8.9, 9.8))


def edge_energy(i, t):
    e = 0.0
    for ei, start, dur in PULSES:
        if ei != i:
            continue
        if start <= t:
            e = max(e, math.exp(-max(0, t - (start + dur)) * 1.2) if t >= start + dur * 0.2 else 0.6)
    return e * reset_fade(t)


def node_energy(key, t):
    e = 0.0
    for ei, start, dur in PULSES:
        if EDGES[ei][1] == key or (EDGES[ei][0] == key and key == "login"):
            arrive = start + dur if EDGES[ei][1] == key else start
            if t >= arrive:
                e = max(e, math.exp(-(t - arrive) * 2.0))
    return e * reset_fade(t)


def draw(ctx, t):
    ctx.set_source_rgba(*rgb(BG))
    ctx.paint()

    # soft vignette glow behind the graph
    glow(ctx, 800, 420, 820, TEAL, 0.11)

    # dotted grid
    ctx.set_source_rgba(1, 1, 1, 0.055)
    for gx in range(14, W, 28):
        for gy in range(14, H, 28):
            ctx.rectangle(gx, gy, 1.6, 1.6)
    ctx.fill()

    # edges
    for i, (a, b, kind, label) in enumerate(EDGES):
        bz = bez(node_anchor(a, "out"), node_anchor(b, "in"))
        en = edge_energy(i, t)
        ctx.set_line_width(2.0 + en * 1.2)
        base = TEAL if kind == "data" else (0x3A, 0x55, 0x58)
        mix = tuple(base[k] + (TEAL_HI[k] - base[k]) * en for k in range(3))
        ctx.set_source_rgba(*rgb(mix, 0.85))
        if kind == "auth":
            ctx.set_dash([7, 7])
        ctx.move_to(*bz[0])
        ctx.curve_to(*bz[1], *bz[2], *bz[3])
        ctx.stroke()
        ctx.set_dash([])
        # arrow head
        x3, y3 = bz[3]
        ctx.move_to(x3, y3)
        ctx.line_to(x3 - 9, y3 - 5)
        ctx.line_to(x3 - 9, y3 + 5)
        ctx.close_path()
        ctx.fill()
        # label pill
        mx, my = bez_pt(bz, 0.5)
        font(ctx, "Geist Mono", 13)
        tw = ctx.text_extents(label)[4]
        rrect(ctx, mx - tw / 2 - 8, my - 12, tw + 16, 24, 12)
        ctx.set_source_rgba(*rgb(BG))
        ctx.fill_preserve()
        ctx.set_source_rgba(*rgb(mix, 0.9))
        ctx.set_line_width(1)
        ctx.stroke()
        text(ctx, label, mx, my + 4.5, rgb(TEXT2 if en < 0.3 else TEAL_HI), "Geist Mono", 13,
             align="center")

    # pulses (electric heads with trails)
    for ei, start, dur in PULSES:
        u = (t - start) / dur
        if not (0 <= u <= 1):
            continue
        a, b, kind, _ = EDGES[ei]
        bz = bez(node_anchor(a, "out"), node_anchor(b, "in"))
        for k in range(14):
            uu = u - k * 0.022
            if uu < 0:
                break
            px, py = bez_pt(bz, ease(uu))
            glow(ctx, px, py, 16 - k * 0.8, TEAL_HI, 0.55 * (1 - k / 14))
        px, py = bez_pt(bz, ease(u))
        glow(ctx, px, py, 34, TEAL_HI, 0.45)
        ctx.set_source_rgba(1, 1, 1, 0.95)
        ctx.arc(px, py, 4.2, 0, 2 * math.pi)
        ctx.fill()
        # tiny electric sparks around the head
        for s in range(4):
            ang = (t * 37 + s * 1.7 + ei) % (2 * math.pi)
            r1, r2 = 7, 13 + 4 * math.sin(t * 50 + s)
            ctx.move_to(px + r1 * math.cos(ang), py + r1 * math.sin(ang))
            ctx.line_to(px + r2 * math.cos(ang + 0.3), py + r2 * math.sin(ang + 0.3))
        ctx.set_source_rgba(*rgb(TEAL_HI, 0.8))
        ctx.set_line_width(1.2)
        ctx.stroke()

    # nodes
    fails = {r[5]: r[0] for r in ROWS if r[5]}
    for key, (method, path, x, y) in NODES.items():
        en = node_energy(key, t)
        fail_e = 0.0
        if key in fails and t >= fails[key]:
            fail_e = math.exp(-(t - fails[key]) * 1.1) * reset_fade(t)
            fail_e = max(fail_e, 0.35 * reset_fade(t))
        if en > 0.02:
            glow(ctx, x, y, 150, TEAL_HI, 0.22 * en)
        if fail_e > 0.02:
            glow(ctx, x, y, 140, FAIL, 0.25 * fail_e)
        rrect(ctx, x - NW / 2, y - NH / 2, NW, NH, 12)
        ctx.set_source_rgba(*rgb(CARD))
        ctx.fill_preserve()
        border = FAIL if fail_e > en else TEAL_HI
        ctx.set_source_rgba(*rgb(border, 0.12 + 0.75 * max(en, fail_e)))
        ctx.set_line_width(1.4)
        ctx.stroke()
        # method tag
        font(ctx, "Geist Mono", 13, True)
        mw = ctx.text_extents(method)[4]
        rrect(ctx, x - NW / 2 + 14, y - 28, mw + 14, 22, 6)
        ctx.set_source_rgba(1, 1, 1, 0.07)
        ctx.fill()
        text(ctx, method, x - NW / 2 + 21, y - 12.5, rgb(TEAL_HI), "Geist Mono", 13, True)
        text(ctx, path, x - NW / 2 + 14, y + 24, rgb(TEXT), "Geist Mono", 17)

    # failure ripple: the card outline expands outward and fades (two rings)
    for _, m, p, verdict, _, nk in ROWS:
        if not nk:
            continue
        tf = fails[nk]
        x, y = NODES[nk][2], NODES[nk][3]
        for d in (0.0, 0.18):
            k = seg(t, tf + d, tf + d + 0.7)
            if 0 < k < 1:
                g = 4 + 26 * ease(k)
                rrect(ctx, x - NW / 2 - g, y - NH / 2 - g, NW + 2 * g, NH + 2 * g, 12 + g * 0.5)
                ctx.set_source_rgba(*rgb(FAIL, 0.75 * (1 - k)))
                ctx.set_line_width(2)
                ctx.stroke()

    # verdict tags: pop up above each card the moment that step finishes executing
    rf = reset_fade(t)
    for (tr, method, path, verdict, latency, _), key in zip(ROWS, ROW_NODE):
        a = ease(seg(t, tr, tr + 0.25)) * rf
        if a <= 0:
            continue
        x, y = NODES[key][2], NODES[key][3]
        col = PASS if verdict == "PASS" else FAIL
        font(ctx, "Geist", 14, True)
        vw = ctx.text_extents(verdict)[4]
        font(ctx, "Geist Mono", 13)
        lw = ctx.text_extents(latency)[4]
        tw = 12 + vw + 10 + lw + 12
        tx = x + NW / 2 - tw
        ty = y - NH / 2 - 40 + (1 - a) * 8
        rrect(ctx, tx, ty, tw, 28, 14)
        ctx.set_source_rgba(*rgb(BG, a))
        ctx.fill_preserve()
        ctx.set_source_rgba(*rgb(col, 0.7 * a))
        ctx.set_line_width(1.2)
        ctx.stroke()
        text(ctx, verdict, tx + 12, ty + 19, rgb(col, a), "Geist", 14, True)
        text(ctx, latency, tx + 12 + vw + 10, ty + 19, rgb(TEXT2, a), "Geist Mono", 13)


def render(out, t0, t1, size=(W, H)):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    tmp = out + ".part.mp4" if out.endswith(".mp4") else out + ".part.webm"
    if out.endswith(".mp4"):
        enc = ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart"]
    else:
        enc = ["-c:v", "libvpx-vp9", "-crf", "36", "-b:v", "0", "-row-mt", "1",
               "-deadline", "good", "-cpu-used", "4", "-pix_fmt", "yuv420p"]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo",
                           "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           *enc, "-an", tmp], stdin=subprocess.PIPE)
    nframes = int(round((t1 - t0) * FPS))
    for f in range(nframes):
        draw(ctx, t0 + f / FPS)
        surf.flush()
        ff.stdin.write(bytes(surf.get_data()))
    ff.stdin.close()
    if ff.wait() == 0:
        import os
        os.replace(tmp, out)


def still(out, t):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    draw(ctx, t)
    surf.write_to_png(out)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        still(sys.argv[2], float(sys.argv[3]))
    else:
        render(sys.argv[2], float(sys.argv[3]), float(sys.argv[4]))
