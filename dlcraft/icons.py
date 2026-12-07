"""Original icons drawn in code with anti-aliased distance fields, returned as PNG bytes."""
import base64
import math

from . import pngenc


def _clamp(v):
    return 0.0 if v < 0 else 1.0 if v > 1 else v


def _hex(c, a=255):
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), a)


# ---- distance functions ---------------------------------------------------------
def circle(cx, cy, r):
    return lambda x, y: math.hypot(x - cx, y - cy) - r


def ellipse(cx, cy, rx, ry):
    m = min(rx, ry)
    return lambda x, y: (math.hypot((x - cx) / rx, (y - cy) / ry) - 1.0) * m


def ring(sdf, w):
    return lambda x, y: abs(sdf(x, y)) - w / 2.0


def rrect(x0, y0, x1, y1, r=0.0):
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hx, hy = (x1 - x0) / 2 - r, (y1 - y0) / 2 - r

    def f(x, y):
        qx, qy = abs(x - cx) - hx, abs(y - cy) - hy
        return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r
    return f


def rbox(cx, cy, w, h, ang, r=0.0):
    ca, sa = math.cos(-ang), math.sin(-ang)
    base = rrect(-w / 2, -h / 2, w / 2, h / 2, r)
    return lambda x, y: base((x - cx) * ca - (y - cy) * sa, (x - cx) * sa + (y - cy) * ca)


def capsule(ax, ay, bx, by, r):
    dx, dy = bx - ax, by - ay
    ll = dx * dx + dy * dy or 1e-9

    def f(x, y):
        px, py = x - ax, y - ay
        h = _clamp((px * dx + py * dy) / ll)
        return math.hypot(px - dx * h, py - dy * h) - r
    return f


def poly(pts):
    n = len(pts)

    def f(x, y):
        d = (x - pts[0][0]) ** 2 + (y - pts[0][1]) ** 2
        s = 1.0
        j = n - 1
        for i in range(n):
            vi, vj = pts[i], pts[j]
            ex, ey = vj[0] - vi[0], vj[1] - vi[1]
            wx, wy = x - vi[0], y - vi[1]
            ll = ex * ex + ey * ey or 1e-9
            h = _clamp((wx * ex + wy * ey) / ll)
            bx, by = wx - ex * h, wy - ey * h
            d = min(d, bx * bx + by * by)
            c1 = y >= vi[1]
            c2 = y < vj[1]
            c3 = ex * wy > ey * wx
            if (c1 and c2 and c3) or (not c1 and not c2 and not c3):
                s = -s
            j = i
        return s * math.sqrt(d)
    return f


def union(*fs):
    return lambda x, y: min(f(x, y) for f in fs)


def sub(a, b):
    return lambda x, y: max(a(x, y), -b(x, y))


def inter(a, b):
    return lambda x, y: max(a(x, y), b(x, y))


def vgrad(c0, c1, y0, y1):
    a, b = _hex(c0) if isinstance(c0, str) else c0, _hex(c1) if isinstance(c1, str) else c1

    def f(x, y):
        t = _clamp((y - y0) / ((y1 - y0) or 1))
        return tuple(a[i] + (b[i] - a[i]) * t for i in range(4))
    return f


class Painter:
    def __init__(self, w, h=None):
        self.w = w
        self.h = h or w
        self.buf = [0.0] * (self.w * self.h * 4)

    def fill(self, sdf, color, bbox=None, alpha=1.0):
        if isinstance(color, str):
            color = _hex(color)
        x0, y0, x1, y1 = bbox or (0, 0, self.w, self.h)
        x0, y0 = max(0, int(x0) - 1), max(0, int(y0) - 1)
        x1, y1 = min(self.w, int(math.ceil(x1)) + 1), min(self.h, int(math.ceil(y1)) + 1)
        buf, w = self.buf, self.w
        for py in range(y0, y1):
            fy = py + 0.5
            for px in range(x0, x1):
                fx = px + 0.5
                cov = 0.5 - sdf(fx, fy)
                if cov <= 0:
                    continue
                if cov > 1:
                    cov = 1.0
                col = color(fx, fy) if callable(color) else color
                a = cov * col[3] / 255.0 * alpha
                i = (py * w + px) * 4
                da = buf[i + 3]
                oa = a + da * (1 - a)
                if oa <= 0:
                    continue
                for k in range(3):
                    buf[i + k] = (col[k] / 255.0 * a + buf[i + k] * da * (1 - a)) / oa
                buf[i + 3] = oa

    def rgba(self):
        out = bytearray(self.w * self.h * 4)
        for i, v in enumerate(self.buf):
            out[i] = int(_clamp(v) * 255 + 0.5)
        return bytes(out)

    def png(self, gray=False):
        out = bytearray(self.w * self.h * 4)
        b = self.buf
        for i in range(0, len(b), 4):
            r, g, bl, a = b[i], b[i + 1], b[i + 2], b[i + 3]
            if gray:
                l = 0.3 * r + 0.59 * g + 0.11 * bl
                l = 0.55 + l * 0.4
                r = g = bl = l
                a *= 0.55
            out[i] = int(_clamp(r) * 255 + 0.5)
            out[i + 1] = int(_clamp(g) * 255 + 0.5)
            out[i + 2] = int(_clamp(bl) * 255 + 0.5)
            out[i + 3] = int(_clamp(a) * 255 + 0.5)
        return pngenc.encode(self.w, self.h, out, 4)


# ---- glossy helpers --------------------------------------------------------------
def _shadow(p, sdf, s):
    p.fill(lambda x, y: sdf(x - s * 0.03, y - s * 0.05) - s * 0.02, (0, 0, 0, 60))


def _gloss_circle(p, cx, cy, r, c_top, c_bot, edge):
    _shadow(p, circle(cx, cy, r), p.w)
    p.fill(circle(cx, cy, r), edge, (cx - r, cy - r, cx + r, cy + r))
    p.fill(circle(cx, cy, r - p.w * 0.035), vgrad(c_top, c_bot, cy - r, cy + r), (cx - r, cy - r, cx + r, cy + r))
    p.fill(inter(circle(cx, cy, r * 0.86), ellipse(cx, cy - r * 0.42, r * 0.78, r * 0.5)),
           vgrad((255, 255, 255, 150), (255, 255, 255, 10), cy - r, cy))


def _gloss_rect(p, x0, y0, x1, y1, rad, c_top, c_bot, edge):
    _shadow(p, rrect(x0, y0, x1, y1, rad), p.w)
    p.fill(rrect(x0, y0, x1, y1, rad), edge)
    e = p.w * 0.035
    p.fill(rrect(x0 + e, y0 + e, x1 - e, y1 - e, rad - e), vgrad(c_top, c_bot, y0, y1))
    p.fill(rrect(x0 + e * 2, y0 + e * 2, x1 - e * 2, (y0 + y1) / 2, rad - e),
           vgrad((255, 255, 255, 130), (255, 255, 255, 15), y0, (y0 + y1) / 2))


def _plus(p, cx, cy, r, color="#ffffff"):
    t = r * 0.28
    p.fill(union(rrect(cx - r, cy - t, cx + r, cy + t, t * 0.4), rrect(cx - t, cy - r, cx + t, cy + r, t * 0.4)), color)


def _play(p, cx, cy, r, color="#ffffff"):
    p.fill(poly([(cx - r * 0.55, cy - r), (cx + r, cy), (cx - r * 0.55, cy + r)]), color)


def _down_arrow(p, cx, cy, s, c_top, c_bot, edge):
    pts = [(cx - s * 0.22, cy - s * 0.5), (cx + s * 0.22, cy - s * 0.5), (cx + s * 0.22, cy),
           (cx + s * 0.5, cy), (cx, cy + s * 0.5), (cx - s * 0.5, cy), (cx - s * 0.22, cy)]
    _shadow(p, poly(pts), p.w)
    p.fill(lambda x, y: poly(pts)(x, y) - p.w * 0.02, edge)
    p.fill(poly(pts), vgrad(c_top, c_bot, cy - s * 0.5, cy + s * 0.5))


def _lines(p, x0, y0, x1, n, gap, th, color="#4a5a70"):
    for i in range(n):
        y = y0 + i * gap
        p.fill(rrect(x0, y, x1, y + th, th / 2), color)


# ---- toolbar icons ---------------------------------------------------------------
def _tb_add(p, s):
    cx, cy, r = s * 0.44, s * 0.44, s * 0.36
    _gloss_circle(p, cx, cy, r, "#7cc4ff", "#1257b8", "#0d3f86")
    col = (255, 255, 255, 120)
    p.fill(ring(ellipse(cx, cy, r * 0.42, r * 0.92), s * 0.035), col)
    p.fill(rrect(cx - r * 0.95, cy - s * 0.016, cx + r * 0.95, cy + s * 0.016), col)
    p.fill(ring(ellipse(cx, cy - r * 1.05, r * 0.9, r * 0.6), s * 0.03), col, alpha=0.8)
    _gloss_circle(p, s * 0.74, s * 0.74, s * 0.2, "#7fe07a", "#1f9a22", "#146b16")
    _plus(p, s * 0.74, s * 0.74, s * 0.12)


def _tb_resume(p, s):
    _down_arrow(p, s * 0.42, s * 0.42, s * 0.7, "#8fd0ff", "#1462c4", "#0c3f80")
    _gloss_circle(p, s * 0.72, s * 0.72, s * 0.21, "#7fe07a", "#1f9a22", "#146b16")
    _play(p, s * 0.735, s * 0.72, s * 0.1)


def _tb_stop(p, s):
    _down_arrow(p, s * 0.42, s * 0.42, s * 0.7, "#8fd0ff", "#1462c4", "#0c3f80")
    _gloss_circle(p, s * 0.72, s * 0.72, s * 0.21, "#ff8a7a", "#c81e14", "#8a120c")
    q = s * 0.085
    p.fill(rrect(s * 0.72 - q, s * 0.72 - q, s * 0.72 + q, s * 0.72 + q, s * 0.015), "#ffffff")


def _tb_stop_all(p, s):
    _gloss_rect(p, s * 0.3, s * 0.12, s * 0.88, s * 0.7, s * 0.1, "#ff9a8a", "#b0180f", "#7a0f0a")
    _gloss_rect(p, s * 0.12, s * 0.3, s * 0.7, s * 0.88, s * 0.1, "#ff8a7a", "#c81e14", "#8a120c")
    q = s * 0.13
    p.fill(rrect(s * 0.41 - q, s * 0.59 - q, s * 0.41 + q, s * 0.59 + q, s * 0.02), "#ffffff")


def _tb_delete(p, s):
    a, b = s * 0.2, s * 0.8
    x = union(capsule(a, a, b, b, s * 0.1), capsule(b, a, a, b, s * 0.1))
    _shadow(p, x, s)
    p.fill(lambda X, Y: x(X, Y) - s * 0.03, "#7a0f0a")
    p.fill(x, vgrad("#ff7d6b", "#c0170e", a, b))
    p.fill(union(capsule(a + s * 0.04, a + s * 0.02, s * 0.5, s * 0.48, s * 0.03)), (255, 255, 255, 110))


def _page(p, x0, y0, x1, y1, fold, s):
    pts = [(x0, y0), (x1 - fold, y0), (x1, y0 + fold), (x1, y1), (x0, y1)]
    _shadow(p, poly(pts), s)
    p.fill(lambda x, y: poly(pts)(x, y) - s * 0.02, "#7d8796")
    p.fill(poly(pts), vgrad("#ffffff", "#e4e9f0", y0, y1))
    p.fill(poly([(x1 - fold, y0), (x1, y0 + fold), (x1 - fold, y0 + fold)]), "#c4ccd8")


def _tb_delete_completed(p, s):
    _page(p, s * 0.16, s * 0.08, s * 0.7, s * 0.86, s * 0.16, s)
    _lines(p, s * 0.25, s * 0.3, s * 0.6, 4, s * 0.11, s * 0.04, "#9aa6b8")
    ck = union(capsule(s * 0.28, s * 0.5, s * 0.4, s * 0.64, s * 0.06), capsule(s * 0.4, s * 0.64, s * 0.62, s * 0.3, s * 0.06))
    p.fill(lambda x, y: ck(x, y) - s * 0.025, "#0f6b12")
    p.fill(ck, vgrad("#7fe07a", "#1f9a22", s * 0.3, s * 0.64))
    _gloss_circle(p, s * 0.74, s * 0.74, s * 0.19, "#ff8a7a", "#c81e14", "#8a120c")
    c = s * 0.74
    p.fill(union(capsule(c - s * 0.07, c - s * 0.07, c + s * 0.07, c + s * 0.07, s * 0.03),
                 capsule(c + s * 0.07, c - s * 0.07, c - s * 0.07, c + s * 0.07, s * 0.03)), "#ffffff")


def _gear(cx, cy, r_out, r_in, teeth, tw):
    parts = [circle(cx, cy, r_in)]
    for i in range(teeth):
        a = 2 * math.pi * i / teeth
        rm = (r_in + r_out) / 2
        parts.append(rbox(cx + math.cos(a) * rm, cy + math.sin(a) * rm, (r_out - r_in) * 2, tw, a, tw * 0.2))
    return union(*parts)


def _tb_options(p, s):
    g = _gear(s * 0.5, s * 0.5, s * 0.44, s * 0.32, 8, s * 0.17)
    _shadow(p, g, s)
    p.fill(lambda x, y: g(x, y) - s * 0.025, "#3a4656")
    p.fill(g, vgrad("#d9e2ee", "#7c8aa0", s * 0.08, s * 0.92))
    p.fill(circle(s * 0.5, s * 0.5, s * 0.15), "#3a4656")
    p.fill(circle(s * 0.5, s * 0.5, s * 0.11), vgrad("#5aa8ff", "#1d5fb8", s * 0.4, s * 0.6))


def _tb_scheduler(p, s):
    cx = cy = s * 0.5
    r = s * 0.42
    _gloss_circle(p, cx, cy, r, "#6fb6ff", "#1450a8", "#0c3f80")
    p.fill(circle(cx, cy, r * 0.78), vgrad("#ffffff", "#e6edf6", cy - r, cy + r))
    for i in range(12):
        a = 2 * math.pi * i / 12
        ln = r * (0.12 if i % 3 else 0.2)
        p.fill(capsule(cx + math.cos(a) * r * 0.66, cy + math.sin(a) * r * 0.66,
                       cx + math.cos(a) * (r * 0.66 - ln), cy + math.sin(a) * (r * 0.66 - ln), s * 0.012), "#4b5a70")
    p.fill(capsule(cx, cy, cx, cy - r * 0.5, s * 0.03), "#1f2a38")
    p.fill(capsule(cx, cy, cx + r * 0.38, cy + r * 0.12, s * 0.03), "#1f2a38")
    p.fill(circle(cx, cy, s * 0.04), "#c81e14")


def _list_box(p, s):
    _gloss_rect(p, s * 0.08, s * 0.1, s * 0.72, s * 0.86, s * 0.06, "#ffffff", "#dfe6ef", "#6b7890")
    for i in range(4):
        y = s * (0.24 + i * 0.15)
        p.fill(rrect(s * 0.16, y, s * 0.24, y + s * 0.07, s * 0.015), "#2d7be0")
        p.fill(rrect(s * 0.3, y + s * 0.01, s * 0.62, y + s * 0.06, s * 0.02), "#8b97a8")


def _tb_start_queue(p, s):
    _list_box(p, s)
    _gloss_circle(p, s * 0.72, s * 0.72, s * 0.21, "#7fe07a", "#1f9a22", "#146b16")
    _play(p, s * 0.735, s * 0.72, s * 0.1)


def _tb_stop_queue(p, s):
    _list_box(p, s)
    _gloss_circle(p, s * 0.72, s * 0.72, s * 0.21, "#ff8a7a", "#c81e14", "#8a120c")
    q = s * 0.085
    p.fill(rrect(s * 0.72 - q, s * 0.72 - q, s * 0.72 + q, s * 0.72 + q, s * 0.015), "#ffffff")


def _tb_grabber(p, s):
    cx, cy, r = s * 0.42, s * 0.42, s * 0.28
    hd = capsule(cx + r * 0.75, cy + r * 0.75, s * 0.86, s * 0.86, s * 0.075)
    _shadow(p, hd, s)
    p.fill(lambda x, y: hd(x, y) - s * 0.02, "#3a2410")
    p.fill(hd, vgrad("#c98a4a", "#7a4a1c", s * 0.6, s * 0.9))
    _shadow(p, circle(cx, cy, r + s * 0.06), s)
    p.fill(circle(cx, cy, r + s * 0.07), "#2f3a48")
    p.fill(circle(cx, cy, r + s * 0.04), vgrad("#cfd8e4", "#6c7a90", cy - r, cy + r))
    p.fill(circle(cx, cy, r), vgrad("#d8f0ff", "#7fbfff", cy - r, cy + r))
    col = (20, 90, 180, 150)
    p.fill(ring(ellipse(cx, cy, r * 0.45, r * 0.95), s * 0.025), col)
    p.fill(rrect(cx - r, cy - s * 0.012, cx + r, cy + s * 0.012), col)
    p.fill(inter(circle(cx, cy, r * 0.9), ellipse(cx - r * 0.2, cy - r * 0.45, r * 0.6, r * 0.35)), (255, 255, 255, 140))


def _tb_batch(p, s):
    for i, off in enumerate((0.0, 0.1, 0.2)):
        _page(p, s * (0.08 + off), s * (0.04 + off), s * (0.52 + off), s * (0.62 + off), s * 0.12, s)
    _lines(p, s * 0.37, s * 0.42, s * 0.62, 3, s * 0.08, s * 0.03, "#9aa6b8")
    _gloss_circle(p, s * 0.74, s * 0.74, s * 0.2, "#8fd0ff", "#1462c4", "#0c3f80")
    c = s * 0.74
    p.fill(poly([(c - s * 0.1, c - s * 0.02), (c + s * 0.1, c - s * 0.02), (c, c + s * 0.1)]), "#ffffff")
    p.fill(rrect(c - s * 0.035, c - s * 0.11, c + s * 0.035, c, s * 0.01), "#ffffff")


def _app_logo(p, s):
    """The application icon: blue rounded tile, white download arrow over a green progress bar."""
    m = s * 0.04
    tile = rrect(m, m, s - m, s - m, s * 0.2)
    p.fill(lambda x, y: tile(x, y) - s * 0.01, "#0a3a80")
    p.fill(rrect(m + s * 0.03, m + s * 0.03, s - m - s * 0.03, s - m - s * 0.03, s * 0.17),
           vgrad("#4aa8ff", "#0e4fb5", m, s - m))
    p.fill(inter(rrect(m + s * 0.03, m + s * 0.03, s - m - s * 0.03, s - m - s * 0.03, s * 0.17),
                 ellipse(s * 0.5, s * 0.12, s * 0.62, s * 0.4)), (255, 255, 255, 60))
    cx = s * 0.5
    arrow = poly([(cx - s * 0.12, s * 0.16), (cx + s * 0.12, s * 0.16), (cx + s * 0.12, s * 0.42),
                  (cx + s * 0.27, s * 0.42), (cx, s * 0.68), (cx - s * 0.27, s * 0.42), (cx - s * 0.12, s * 0.42)])
    p.fill(lambda x, y: arrow(x, y) - s * 0.025, (6, 40, 100, 120))
    p.fill(arrow, "#ffffff")
    p.fill(rrect(s * 0.18, s * 0.74, s * 0.82, s * 0.85, s * 0.05), (6, 40, 100, 170))
    p.fill(rrect(s * 0.19, s * 0.75, s * 0.62, s * 0.84, s * 0.04), vgrad("#9df07f", "#2fb42a", s * 0.75, s * 0.84))


def _tb_history(p, s):
    _page(p, s * 0.12, s * 0.06, s * 0.66, s * 0.84, s * 0.14, s)
    _lines(p, s * 0.21, s * 0.3, s * 0.55, 4, s * 0.12, s * 0.04, "#9aa6b8")
    cx = cy = s * 0.7
    r = s * 0.24
    _gloss_circle(p, cx, cy, r, "#6fb6ff", "#1450a8", "#0c3f80")
    p.fill(circle(cx, cy, r * 0.74), vgrad("#ffffff", "#e6edf6", cy - r, cy + r))
    p.fill(capsule(cx, cy, cx, cy - r * 0.5, s * 0.025), "#1f2a38")
    p.fill(capsule(cx, cy, cx + r * 0.4, cy + r * 0.1, s * 0.025), "#1f2a38")
    p.fill(poly([(cx - r * 1.05, cy - r * 0.15), (cx - r * 0.72, cy - r * 0.15), (cx - r * 0.88, cy + r * 0.2)]),
           "#2fb42a")


TOOLBAR = {
    "app_logo": _app_logo,
    "history": _tb_history,
    "add": _tb_add, "resume": _tb_resume, "stop": _tb_stop, "stop_all": _tb_stop_all,
    "delete": _tb_delete, "delete_completed": _tb_delete_completed, "options": _tb_options,
    "scheduler": _tb_scheduler, "start_queue": _tb_start_queue, "stop_queue": _tb_stop_queue,
    "grabber": _tb_grabber, "batch": _tb_batch,
}


# ---- small icons (16 px design) --------------------------------------------------
def _sm_folder(p, s, accent=None):
    p.fill(rrect(s * 0.06, s * 0.16, s * 0.48, s * 0.34, s * 0.05), "#c99a2e")
    body = rrect(s * 0.06, s * 0.26, s * 0.94, s * 0.86, s * 0.06)
    p.fill(lambda x, y: body(x, y) - s * 0.04, "#b9862a")
    p.fill(body, vgrad("#ffe08a", "#f2b83c", s * 0.26, s * 0.86))
    if accent == "check":
        ck = union(capsule(s * 0.42, s * 0.62, s * 0.56, s * 0.78, s * 0.07), capsule(s * 0.56, s * 0.78, s * 0.9, s * 0.42, s * 0.07))
        p.fill(lambda x, y: ck(x, y) - s * 0.05, "#ffffff")
        p.fill(ck, "#1f9a22")
    elif accent == "arrow":
        pts = [(s * 0.6, s * 0.36), (s * 0.78, s * 0.36), (s * 0.78, s * 0.6), (s * 0.94, s * 0.6),
               (s * 0.69, s * 0.92), (s * 0.44, s * 0.6), (s * 0.6, s * 0.6)]
        p.fill(lambda x, y: poly(pts)(x, y) - s * 0.05, "#ffffff")
        p.fill(poly(pts), vgrad("#5aa8ff", "#1450a8", s * 0.36, s * 0.92))
    elif accent == "all":
        p.fill(rrect(s * 0.1, s * 0.05, s * 0.9, s * 0.2, s * 0.03), "#d8a43a", alpha=0.7)


def _sm_page(p, s, band=None):
    pts = [(s * 0.16, s * 0.04), (s * 0.62, s * 0.04), (s * 0.86, s * 0.28), (s * 0.86, s * 0.96), (s * 0.16, s * 0.96)]
    p.fill(lambda x, y: poly(pts)(x, y) - s * 0.045, "#7d8796")
    p.fill(poly(pts), vgrad("#ffffff", "#e8edf3", 0, s))
    p.fill(poly([(s * 0.62, s * 0.04), (s * 0.86, s * 0.28), (s * 0.62, s * 0.28)]), "#c4ccd8")
    if band:
        p.fill(rrect(s * 0.16, s * 0.5, s * 0.86, s * 0.84), band)


def _sm_zip(p, s):
    _sm_page(p, s, None)
    p.fill(rrect(s * 0.16, s * 0.38, s * 0.86, s * 0.7), vgrad("#b07cf0", "#6a2fc0", s * 0.38, s * 0.7))
    for i in range(4):
        y = s * (0.1 + i * 0.07)
        p.fill(rrect(s * 0.42, y, s * 0.52, y + s * 0.04), "#555555")
    p.fill(rrect(s * 0.4, s * 0.4, s * 0.56, s * 0.6, s * 0.02), "#e8e8e8")


def _sm_doc(p, s):
    _sm_page(p, s)
    for i in range(5):
        y = s * (0.34 + i * 0.11)
        p.fill(rrect(s * 0.28, y, s * (0.74 if i % 2 == 0 else 0.62), y + s * 0.05), "#2d6fd0")


def _sm_music(p, s):
    p.fill(circle(s * 0.5, s * 0.5, s * 0.46), vgrad("#ffb35c", "#e0640a", 0, s))
    p.fill(circle(s * 0.4, s * 0.68, s * 0.12), "#ffffff")
    p.fill(rrect(s * 0.46, s * 0.22, s * 0.53, s * 0.68), "#ffffff")
    p.fill(poly([(s * 0.46, s * 0.22), (s * 0.72, s * 0.32), (s * 0.72, s * 0.42), (s * 0.5, s * 0.34)]), "#ffffff")


def _sm_video(p, s):
    p.fill(rrect(s * 0.04, s * 0.14, s * 0.96, s * 0.86, s * 0.08), vgrad("#4a5870", "#1d2533", 0, s))
    for i in range(4):
        x = s * (0.12 + i * 0.22)
        p.fill(rrect(x, s * 0.19, x + s * 0.1, s * 0.27), "#e8edf3")
        p.fill(rrect(x, s * 0.73, x + s * 0.1, s * 0.81), "#e8edf3")
    p.fill(rrect(s * 0.1, s * 0.32, s * 0.9, s * 0.68), vgrad("#62b6ff", "#1f64c8", s * 0.32, s * 0.68))
    _play(p, s * 0.52, s * 0.5, s * 0.13)


def _sm_program(p, s):
    p.fill(rrect(s * 0.04, s * 0.1, s * 0.96, s * 0.9, s * 0.08), "#5d6b80")
    p.fill(rrect(s * 0.1, s * 0.3, s * 0.9, s * 0.84, s * 0.04), "#ffffff")
    p.fill(rrect(s * 0.1, s * 0.14, s * 0.9, s * 0.28), vgrad("#5aa8ff", "#1450a8", s * 0.14, s * 0.28))
    p.fill(rbox(s * 0.5, s * 0.58, s * 0.26, s * 0.26, 0.6, s * 0.03), vgrad("#7fe07a", "#1f9a22", s * 0.4, s * 0.75))


def _sm_image(p, s):
    p.fill(rrect(s * 0.04, s * 0.12, s * 0.96, s * 0.88, s * 0.08), "#4f6a8a")
    p.fill(rrect(s * 0.1, s * 0.18, s * 0.9, s * 0.82, s * 0.04), vgrad("#9fd4ff", "#e6f4ff", s * 0.18, s * 0.82))
    p.fill(circle(s * 0.7, s * 0.36, s * 0.09), "#ffc93c")
    p.fill(inter(rrect(s * 0.1, s * 0.18, s * 0.9, s * 0.82, s * 0.04),
                 poly([(s * 0.1, s * 0.82), (s * 0.38, s * 0.42), (s * 0.6, s * 0.82)])), "#3f9a3a")
    p.fill(inter(rrect(s * 0.1, s * 0.18, s * 0.9, s * 0.82, s * 0.04),
                 poly([(s * 0.42, s * 0.82), (s * 0.66, s * 0.54), (s * 0.92, s * 0.82)])), "#2c7a2a")


def _sm_general(p, s):
    _sm_page(p, s)
    p.fill(circle(s * 0.5, s * 0.62, s * 0.18), vgrad("#8fd0ff", "#1462c4", s * 0.44, s * 0.8))


def _sm_queue(p, s):
    p.fill(rrect(s * 0.06, s * 0.06, s * 0.82, s * 0.94, s * 0.08), "#6b7890")
    p.fill(rrect(s * 0.12, s * 0.12, s * 0.76, s * 0.88, s * 0.04), "#ffffff")
    for i in range(4):
        y = s * (0.2 + i * 0.17)
        p.fill(rrect(s * 0.2, y, s * 0.3, y + s * 0.09), "#2d7be0")
        p.fill(rrect(s * 0.36, y + s * 0.02, s * 0.66, y + s * 0.07), "#8b97a8")
    p.fill(circle(s * 0.74, s * 0.74, s * 0.22), "#ffffff")
    p.fill(circle(s * 0.74, s * 0.74, s * 0.18), vgrad("#7fe07a", "#1f9a22", s * 0.56, s * 0.92))
    p.fill(capsule(s * 0.74, s * 0.74, s * 0.74, s * 0.62, s * 0.025), "#ffffff")
    p.fill(capsule(s * 0.74, s * 0.74, s * 0.84, s * 0.76, s * 0.025), "#ffffff")


def _sm_grabber(p, s):
    p.fill(capsule(s * 0.6, s * 0.6, s * 0.9, s * 0.9, s * 0.1), "#7a4a1c")
    p.fill(circle(s * 0.42, s * 0.42, s * 0.36), "#2f3a48")
    p.fill(circle(s * 0.42, s * 0.42, s * 0.28), vgrad("#d8f0ff", "#7fbfff", s * 0.1, s * 0.7))


def _sm_dot(color):
    def f(p, s):
        p.fill(circle(s * 0.5, s * 0.5, s * 0.3), color)
    return f


SMALL = {
    "folder": lambda p, s: _sm_folder(p, s), "folder_all": lambda p, s: _sm_folder(p, s, "all"),
    "folder_done": lambda p, s: _sm_folder(p, s, "check"), "folder_unfinished": lambda p, s: _sm_folder(p, s, "arrow"),
    "Compressed": _sm_zip, "Documents": _sm_doc, "Images": _sm_image, "Music": _sm_music, "Video": _sm_video,
    "Programs": _sm_program, "General": _sm_general, "queue": _sm_queue, "grabber": _sm_grabber,
}


def render(fn, size, gray=False):
    p = Painter(size)
    fn(p, float(size))
    return p.png(gray)


def render_rgba(fn, size):
    p = Painter(size)
    fn(p, float(size))
    return p.rgba()


def to_b64(png_bytes):
    return base64.b64encode(png_bytes)
