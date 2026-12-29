"""Shop drawings of the superstructure, A1 landscape, made from the bar layout (rebar_layout.py).

make_sheets(inp, res) returns the list of drafting.Sheet; use drafting.to_pdf / to_svg / to_dxf to write them.
"""
import datetime
import math

try:
    from . import detailing as DT
    from . import barrier as BR
    from .drafting import BAR_LAYER, LAYERS, Iso, Sheet, View, wrap
except ImportError:
    import detailing as DT
    import barrier as BR
    from drafting import BAR_LAYER, LAYERS, Iso, Sheet, View, wrap

SCALES = (4, 5, 10, 12.5, 15, 20, 25, 30, 40, 50, 60, 75, 100, 125, 150)
CON, GREY = "#efefec", "#d9d9d4"
STATUS = "FOR REVIEW - NOT FOR CONSTRUCTION UNTIL CHECKED AND SIGNED"
STATUS_FAIL = "DESIGN CHECKS NOT MET - DO NOT BUILD FROM THIS DRAWING"
X0, X1, Y0, Y1 = 20.0, 831.0, 48.0, 584.0               # drawing area inside the frame


# view: (number, sheet), and the view on which its cut or detail box is marked
VIEWS = {"plan": (1, 1), "long": (2, 1), "deck": (3, 1), "iso_a": (1, 2), "iso_b": (2, 2), "iso_end": (3, 2),
         "botplan": (1, 3), "topplan": (2, 3), "slab": (3, 3), "edge": (1, 4), "r_edge": (2, 4), "over": (3, 4), "r_over": (4, 4),
         "elev": (1, 5), "apart": (2, 5), "s1": (1, 6), "s2": (2, 6), "s3": (3, 6), "bottom": (4, 6), "links": (5, 6), "r_mid": (6, 6),
         "end": (1, 7), "r_end": (2, 7), "cg": (1, 8), "cgsec": (2, 8), "iso_junc": (3, 8), "junc": (1, 9), "r_junc": (2, 9),
         "bsec": (1, 10), "r_bar": (2, 10), "belev": (3, 10), "bjoint": (4, 10)}
SRC = {"long": "plan", "deck": "plan", "iso_end": "iso_a", "slab": "topplan", "edge": "slab", "r_edge": "slab", "over": "slab", "r_over": "slab",
       "elev": "plan", "s1": "elev", "s2": "elev", "s3": "elev", "bottom": "s3", "r_mid": "elev", "end": "elev", "r_end": "elev",
       "cg": "plan", "cgsec": "cg", "iso_junc": "iso_b", "junc": "cg", "r_junc": "cg", "bsec": "slab", "belev": "plan", "r_bar": "belev", "bjoint": "belev"}
# the set in the order a site reads and builds it: (part of the structure, title)
SHEETS = [("General arrangement", "General arrangement: plan, long section and cross-section"),
          ("General arrangement", "General arrangement: 3D views of the whole deck"),
          ("Deck slab", "Deck slab: bottom and top reinforcement"),
          ("Deck slab", "Deck slab: edge and girder details, sections with 3D views"),
          ("Main girder", "Main girder: reinforcement elevation, bar lengths and splices"),
          ("Main girder", "Main girder: cross-sections, links and mid-span 3D view"),
          ("Main girder", "Main girder: end at bearing, section with 3D view"),
          ("Cross girder", "Cross girder: elevation, section and bar shapes"),
          ("Cross girder", "Cross girder: junction with the main girder, section with 3D view"),
          ("Crash barrier", "Crash barrier: section, 3D view, elevation, joint and bar shapes"),
          ("Schedule", "Bar bending schedule, general notes and HOLD list")]
SHOWS = ["Plan, long section, cross-section, sizes, how to read the marks", "Deck from above and below, end part without crash barriers",
         "Bottom steel plan, top steel plan, slab section", "Deck edge and slab over an inner girder, each in 2D and 3D",
         "Elevation, bar lengths and joints", "Three sections, bar positions, link shapes, mid-span in 3D",
         "Bearing end in 2D and 3D", "Elevation, section, junction of the concrete from below", "Bars at the junction in 2D and 3D",
         "Section and 3D view with bars, panel elevation, joint, bar shapes",
         "Every bar with its shape, notes, HOLD list"]

def vt(sh, key, x, y, title, scale):
    """Numbered view title, with the view it is taken from."""
    src = SRC.get(key)
    sh.view_title(x, y, title, scale, VIEWS[key], "VIEW {} / SHEET {}".format(*VIEWS[src]) if src else None)


def row_out(xs, gap=11.0):
    """Push bubble positions apart so that neighbours are at least gap apart, keeping their order."""
    o = sorted(range(len(xs)), key=lambda i: xs[i])
    p = [xs[i] for i in o]
    for _ in range(60):
        for a in range(len(p) - 1):
            d = gap - (p[a + 1] - p[a])
            if d > 1e-6:
                p[a] -= d / 2; p[a + 1] += d / 2
    out = [0.0] * len(xs)
    for i, v in zip(o, p):
        out[i] = v
    return out


def fit(metres, paper):
    """Smallest standard scale at which a length fits the paper width (mm)."""
    return next((s for s in SCALES if metres * 1000 / s <= paper), SCALES[-1])


class Ctx:
    def __init__(self, inp, res):
        self.inp, self.res = inp, res
        self.d = res["detailing"]
        self.G, self.bars = self.d["geo"], self.d["bars"]
        self.rows = {r["Mark"]: r for r in self.d["schedule"]}
        self.base = {}
        for r in self.d["schedule"]:
            self.base.setdefault(r["Mark"].rstrip("abcdefgh"), []).append(r)
        self.M = self.G["marks"]
        self.zones = zones_3d(self)

    def dia(self, m):
        return self.base[m][0]["Bar (mm)"]

    def sp(self, m):
        return self.base[m][0]["Spacing (mm)"]

    def cut(self, axis, at, tol=0.0, girder=None, layers=None):
        """Bars (not links) crossing the plane axis=at: list of (other two coordinates, bar)."""
        o = [i for i in range(3) if i != axis]
        out = []
        for b in self.bars:
            if b["geom"]["type"] == "link" or (girder is not None and b["girder"] not in (None, girder)) or (layers and b["layer"] not in layers):
                continue
            for p, q in zip(b["pts"][:-1], b["pts"][1:]):
                lo, hi = min(p[axis], q[axis]), max(p[axis], q[axis])
                if hi - lo > 1e-6 and lo - 1e-9 <= at < hi:
                    f = (at - p[axis]) / (q[axis] - p[axis])
                    out.append((tuple(p[i] + f * (q[i] - p[i]) for i in o), b))
        return out


def frame(sh, ctx, n_total):
    W, H = sh.size
    inp = ctx.inp
    sh.rect(5, 5, W - 5, H - 5, "THIN")
    sh.rect(15, 10, W - 10, H - 10, "FRAME", w=0.7)
    y0, y1 = 10, 42
    sh.line([(15, y1), (W - 10, y1)], "FRAME")
    xs = [15, 215, 395, 535, 640, 735, W - 10]
    for x in xs[1:-1]:
        sh.line([(x, y0), (x, y1)], "FRAME", w=0.35)
    lab = lambda x, y, s: sh.text(x + 2, y, s, 1.8, layer="DIM")
    lab(xs[0], 39, "PROJECT")
    sh.text(xs[0] + 2, 33.5, (inp.name or "RCC T-girder bridge").upper()[:52], 3.6, bold=True)
    sh.text(xs[0] + 2, 26.5, f"Simply supported RCC T-girder deck, {inp.span:g} m span, {inp.n_girders} girders", 2.5)
    sh.text(xs[0] + 2, 21, f"Carriageway {inp.carriageway:g} m, deck width {inp.overall_width:g} m, superstructure only", 2.5)
    sh.text(xs[0] + 2, 14.5, "All dimensions in mm unless noted. Do not scale from the drawing.", 2.3)
    lab(xs[1], 39, "DRAWING TITLE")
    for i, t in enumerate(wrap(sh.title.upper(), 4, xs[2] - xs[1] - 6)[:3]):
        sh.text(xs[1] + 2, 32.5 - 7 * i, t, 4, bold=True)
    lab(xs[2], 39, "MATERIALS AND CODES")
    for i, t in enumerate([f"Concrete M{inp.fck:.0f}, max aggregate {inp.aggregate_mm:.0f} mm", f"Steel Fe {inp.fyk:.0f}, IS 1786:2008",
                           "Design: IRC 112:2020, IRC 6:2017, IRC 5:2024", "Bending: IS 2502; site work: MoRTH Sec. 1600"]):
        sh.text(xs[2] + 2, 33.5 - 5.6 * i, t, 2.3)
    lab(xs[3], 39, "DRAWN")
    sh.text(xs[3] + 2, 34.5, "Bridge design tool v1", 2.3)
    for i, t in enumerate(("CHECKED", "APPROVED")):
        sh.line([(xs[3], 31 - 10.5 * i), (xs[4], 31 - 10.5 * i)], "THIN")
        lab(xs[3], 28.5 - 10.5 * i, t + "  (name, sign, date)")
    lab(xs[4], 39, "STATUS")
    for i, t in enumerate(wrap(ctx.status, 2.6, xs[5] - xs[4] - 5)):
        sh.text(xs[4] + 2, 33.5 - 5 * i, t, 2.6, bold=True, layer="HOLD")
    lab(xs[5], 39, "DRAWING No.")
    sh.text(xs[5] + 2, 31.5, f"BT-SUP-{sh.no:02d}", 5.5, bold=True)
    sh.line([(xs[5], 25), (xs[6], 25)], "THIN")
    lab(xs[5], 22.5, "SHEET"); sh.text(xs[5] + 2, 15.5, f"{sh.no} of {n_total}", 3.2, bold=True)
    lab(xs[5] + 34, 22.5, "REV"); sh.text(xs[5] + 36, 15.5, "P4", 3.2, bold=True)
    lab(xs[5] + 56, 22.5, "DATE"); sh.text(xs[5] + 58, 15.5, datetime.date.today().strftime("%d-%m-%Y"), 2.5, bold=True)


def deck_profile(ctx):
    """Outline of the deck cross-section (y, z), without crash barriers."""
    G, inp = ctx.G, ctx.inp
    D, t, bw, W, hc, ys, t0 = G["D"], G["t"], G["bw"], G["W"], G["haunch"], G["ys"], inp.cantilever_root_thickness
    P = [(-W, D), (W, D), (W, D - t), (ys[-1] + bw / 2, D - t0)]
    for i in range(len(ys) - 1, -1, -1):
        y = ys[i]
        P += [(y + bw / 2, 0), (y - bw / 2, 0)]
        if i:
            P += [(y - bw / 2, D - t - hc), (y - bw / 2 - hc, D - t), (ys[i - 1] + bw / 2 + hc, D - t), (ys[i - 1] + bw / 2, D - t - hc)]
    return P + [(ys[0] - bw / 2, D - t0), (-W, D - t)]


def barriers(ctx, V, fill=CON):
    """Crash barrier outlines on a cross-section."""
    for sg in (-1, 1):
        V.line([(sg * (ctx.G["W"] - u), ctx.G["D"] + z) for u, z in BR.profile(ctx.inp)], "CONCRETE", close=True, fill=fill)


def runs(xs):
    """Group positions into runs of equal pitch: [(x_start, x_end, n, pitch mm)]."""
    out = []
    for p, q in zip(xs[:-1], xs[1:]):
        s = round((q - p) * 1000)
        if out and out[-1][3] == s:
            out[-1] = (out[-1][0], q, out[-1][2] + 1, s)
        else:
            out.append((p, q, 1, s))
    return out


def cut_mark(V, x, z0, z1, key, drop=9.0):
    """Vertical section line on an elevation or plan: head below, tail above. Cross-sections are seen towards x = 0."""
    a, b = V(x, z0), V(x, z1)
    V.sh.section_line((a[0], a[1] - drop), (b[0], b[1] + 7), (-1, 0), VIEWS[key])


ORANGE = "#f08a1d"


def key_view(ctx, sh, x, y, w, h, show, text="", zones=(), cuts=(), title=True, colours=None):
    """Small picture of the whole deck: members of this sheet solid orange, the rest transparent.
    show: subset of girders, cross, slab. zones: (number, (x0, x1, y0, y1, z0, z1)). cuts: (number, x) section planes."""
    G, inp = ctx.G, ctx.inp
    D, t, bw, W, ys, L, e = G["D"], G["t"], G["bw"], G["W"], G["ys"], G["L"], G["e"]
    sh.rect(x, y, x + w, y + h, "FRAME", w=0.35, fill="#ffffff")
    top = 0
    if title:
        top = 6.5
        sh.rect(x, y + h - 6.5, x + w, y + h, "FRAME", w=0.35, fill="#e4e9f0")
        sh.text(x + 2, y + h - 3.25, "KEY VIEW", 2.5, bold=True)
    lines = wrap(text, 2.1, w - 4) if text else []
    for i, ln in enumerate(lines):
        sh.text(x + 2, y + 2.6 + (len(lines) - 1 - i) * 3.6, ln, 2.1)
    lo = 3.6 * len(lines) + 1.5
    I = Iso(el=30)
    pen = ("THIN", 0.1)
    on = lambda k: dict(alpha=None, pen=("CONCRETE", 0.18)) if k in show else dict(alpha=0.13, pen=pen)
    col = lambda k: (colours or {}).get(k, ORANGE) if k in show else "#8d99a6"
    t0 = inp.cantilever_root_thickness
    I.prism([(-W, D), (W, D), (W, D - t), (ys[-1] + bw / 2, D - t0), (ys[-1] - bw / 2, D - t), (ys[0] + bw / 2, D - t), (ys[0] - bw / 2, D - t0), (-W, D - t)],
            -e, L + e, col("slab"), **on("slab"))
    for y0 in ys:
        I.box(-e, L + e, y0 - bw / 2, y0 + bw / 2, 0, D - t, col("girders"), **on("girders"))
    for xc in G["cg"]:
        for p, q in zip(ys[:-1], ys[1:]):
            I.box(xc - G["cgw"] / 2, xc + G["cgw"] / 2, p + bw / 2, q - bw / 2, D - G["Dc"], D - t, col("cross"), **on("cross"))
    if "barrier" in show:
        for sg in (-1, 1):
            I.prism([(sg * (W - u), D + z) for u, z in BR.profile(inp)], -e, L + e, ORANGE, pen=("CONCRETE", 0.18))
    for _, z in zones:
        I.box(*z, ORANGE, alpha=0.45, pen=("HOLD", 0.3))
    for _, xc in cuts:
        I.box(xc - 0.01, xc + 0.01, -W - 0.3, W + 0.3, -0.3, D + 0.4, "#c00000", alpha=0.10, pen=("HOLD", 0.22))
    I.render(sh, x + 7, y + lo + 4, w - 14, h - lo - top - 8, dpi=200)
    for n, z in zones:
        px, py = I.at(((z[0] + z[1]) / 2, z[2], z[5]))
        if len(zones) > 1 or n:
            sh.circle(px, py, 2.0, "HOLD", fill="#ffffff", w=0.25); sh.text(px, py, str(n), 2.0, "m", bold=True, layer="HOLD")
    for n, xc in cuts:
        px, py = I.at((xc, -W - 0.3, -0.3))
        sh.circle(px, py - 2, 2.0, "HOLD", fill="#ffffff", w=0.25); sh.text(px, py - 2, str(n), 2.0, "m", bold=True, layer="HOLD")
    if title:
        px, py = I.at((-e, ys[0], 0)); sh.text(px - 1, py - 2.2, "MG1", 1.9, "r", bold=True)
        px, py = I.at((-e, ys[-1], 0)); sh.text(px - 1, py - 1.5, f"MG{len(ys)}", 1.9, "r", bold=True)
    return I


KX, KY, KW, KH = 727.0, 42.0, 104.0, 66.0                  # place of the key view: above the drawing number


# ------------------------------------------------------------------ sheets --
def sheet_ga(ctx, no):
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, SHEETS[no - 1][1])
    L, e, W, D, ys, bw, t = G["L"], G["e"], G["W"], G["D"], G["ys"], G["bw"], G["t"]
    sc = max(fit(L + 2 * e, 420), fit(2 * W, 275))
    ox = X0 + 38 + e * 1000 / sc
    hp2 = W * 1000 / sc
    yp = Y1 - 34 - hp2
    bub = []
    # plan
    V = View(sh, ox, yp, sc)
    V.box(-e, -W, L + e, W, "CONCRETE", fill="#fafaf8")
    for sg in (-1, 1):
        for u in (BR.WIDTH, BR.EDGE_GAP):
            V.line([(-e, sg * (W - u)), (L + e, sg * (W - u))], "CONCRETE", w=0.25)
        for xj in G["bar_joints"][1:-1]:
            V.line([(xj, sg * (W - BR.EDGE_GAP)), (xj, sg * (W - BR.WIDTH))], "CONCRETE", w=0.25)
        x, y = V(sum(G["bar_joints"][-2:]) / 2, sg * (W - 0.325)); sh.text(x, y, "CRASH BARRIER", 2.2, "m")
    for i, y in enumerate(ys):
        for a in (-bw / 2, bw / 2):
            V.line([(-e, y + a), (L + e, y + a)], "HIDDEN")
        V.line([(-e - 0.1, y), (L + e + 0.3, y)], "CENTRE")
        px, py = V(L + e + 0.3, y); bub.append((px + 4, py, f"MG{i + 1}"))
    for i, x in enumerate(G["cg"]):
        for a, b in zip(ys[:-1], ys[1:]):
            for dx in (-G["cgw"] / 2, G["cgw"] / 2):
                V.line([(x + dx, a + bw / 2), (x + dx, b - bw / 2)], "HIDDEN")
        V.line([(x, ys[0] - 0.4), (x, W + 0.35)], "CENTRE")
        px, py = V(x, W + 0.35); bub.append((px, py + 4, f"CG{i + 1}"))
    bl = inp.bearing_length
    for x in (0, L):
        for y in ys:
            V.box(x - bl / 2, y - bw / 2, x + bl / 2, y + bw / 2, "HIDDEN", dash=(1, 0.6))
    for p, q in zip(G["cg"][:-1], G["cg"][1:]):
        V.dim((p, W), (q, W), 14 + 4)
    V.dim((-e, W), (L + e, W), 26, f"{(L + 2 * e) * 1000:.0f} OVERALL")
    lv = [-W, -W + inp.edge_width, W - inp.edge_width, W]
    for p, q in zip(lv[:-1], lv[1:]):
        V.dim((-e, p), (-e, q), -9)
    V.dim((-e, -W), (-e, W), -18)
    gl = [-W] + ys + [W]
    for p, q in zip(gl[:-1], gl[1:]):
        V.dim((L + e, p), (L + e, q), 22)
    sh.text(*V(L * 0.625, (ys[0] + ys[1]) / 2), "CARRIAGEWAY", 3, "m")
    for px, py, nm in bub:
        sh.circle(px, py, 4, "TEXT", w=0.25, fill="#ffffff"); sh.text(px, py, nm, 2, "m", bold=True)
    # section lines and detail boxes, bubbles in one row below the deck
    xd = L / 2 - (G["cg"][1] - G["cg"][0]) * 0.65
    xc2 = G["cg"][min(1, len(G["cg"]) - 1)]
    Z = ctx.zones
    items = [("deck", xd), ("cg", xc2), ("r_end", (Z["r_end"][0] + Z["r_end"][1]) / 2), ("r_junc", Z["r_junc"][1]), ("r_edge", (Z["r_edge"][0] + Z["r_edge"][1]) / 2)]
    pos = row_out([V(x, 0)[0] for _, x in items], 12)
    yb = V(0, -W)[1] - 11
    for (key, x), px in zip(items, pos):
        if key in ("deck", "cg"):
            top_ = V(x, W if key == "deck" else ys[-1] + 0.7)
            a = V(x, -W if key == "deck" else ys[0] - 0.7)
            if abs(px - a[0]) > 0.5:
                sh.line([(px, yb), (a[0], a[1] - 3)], "TEXT", w=0.22)
                sh.line([(a[0], a[1] - 3), top_], "TEXT", w=0.22, dash=(9, 1.5, 1.5, 1.5)); sh.section_head(px, yb, (-1, 0), VIEWS[key])
                sh.line([(top_[0], top_[1] - 4), top_, (top_[0] - 5, top_[1])], "TEXT", w=0.7)
            else:
                sh.section_line((a[0], yb), (top_[0], top_[1] + (4 if key == "deck" else 0)), (-1, 0), VIEWS[key])
        else:
            z = Z[key]
            a, b = V(z[0], max(z[2], -W - 0.05)), V(z[1], z[3])
            sh.detail_box(a[0], a[1], b[0], b[1], px, yb, VIEWS[key])
    z = Z["r_mid"]; a, b = V(z[0], z[2]), V(z[1], z[3])
    sh.detail_box(a[0], a[1], b[0], b[1], b[0] + 11, b[1] + 6, VIEWS["r_mid"])
    for key, y in (("belev", -W + BR.WIDTH + 0.05), ("elev", ys[0] - bw / 2 - 0.12), ("long", ys[-1])):
        p, q = V(-e, y), V(L + e, y)
        sh.section_line((p[0] - (36 if key == "belev" and (W - BR.WIDTH - 0.05 + ys[0] - bw / 2 - 0.12) * 1000 / sc < 11 else 27), p[1]), (q[0] + 4, q[1]), (0, -1 if key == "belev" else 1), VIEWS[key], tail=4)
    vt(sh, "plan", V(L / 2, 0)[0], V(0, -W)[1] - 27, "PLAN OF DECK (girders below shown dashed)", sc)
    # long section
    h_plan = 2 * W * 1000 / sc
    zy = yp - h_plan / 2 - 27 - 34 - (D + inp.edge_height) * 1000 / sc
    V = View(sh, ox, zy, sc)
    V.box(-e, 0, L + e, D, "CONCRETE", fill=CON)
    V.box(-e, D, L + e, D + inp.edge_height, "CONCRETE", fill="#fafaf8", w=0.25)
    V.line([(-e, D - t), (L + e, D - t)], "HIDDEN")
    for x in G["cg"]:
        V.box(x - G["cgw"] / 2, D - G["Dc"], x + G["cgw"] / 2, D - t, "HIDDEN", fill=GREY)
    for x in (0, L):
        V.box(x - bl / 2, -0.06, x + bl / 2, 0, "CONCRETE", fill="#2f3a45")
        V.line([(x, -0.4), (x, D + inp.edge_height + 0.3)], "CENTRE")
    V.dim((-e, -0.06), (0, -0.06), -14); V.dim((0, -0.06), (L, -0.06), -14, f"{L * 1000:.0f} c/c OF BEARINGS"); V.dim((L, -0.06), (L + e, -0.06), -14)
    V.dim((-e, 0), (-e, D), -8); V.dim((L + e, D), (L + e, D + inp.edge_height), 7); V.dim((L + e, D - t), (L + e, D), 15); V.dim((L + e, 0), (L + e, D), 24)
    cut_mark(V, xd, -0.06, D + inp.edge_height, "deck", 23)
    vt(sh, "long", V(L / 2, 0)[0], V(0, -0.06)[1] - 40, f"LONG SECTION THROUGH GIRDER MG{len(ys)}", sc)
    # cross-section
    s2 = fit(2 * W, 292)
    cxx = 660
    V = View(sh, cxx, Y1 - 34 - (D + inp.edge_height) * 1000 / s2, s2)
    V.line(deck_profile(ctx), "CONCRETE", close=True, fill=CON, w=0.5)
    for a, b in zip(ys[:-1], ys[1:]):
        V.box(a + bw / 2, D - G["Dc"], b - bw / 2, D - t - G["haunch"], "HIDDEN", fill="#f8f8f6")
        px, py = V((a + b) / 2, D * 0.33); sh.text(px, py, "CROSS GIRDER", 2.3, "m"); sh.text(px, py - 4, "BEYOND", 2.3, "m")
    barriers(ctx, V)
    cw = inp.carriageway / 2
    V.box(-cw, D, cw, D + inp.wearing_coat, "THIN", fill="#8a8a8a")
    for i, y in enumerate(ys):
        V.box(y - bw / 2 - 0.02, -0.06, y + bw / 2 + 0.02, 0, "CONCRETE", fill="#2f3a45")
        V.line([(y, -0.25), (y, D + 0.25)], "CENTRE")
        px, py = V(y, -0.06); sh.text(px, py - 21, f"MG{i + 1}", 2.6, "m", bold=True)
    zt = D + inp.edge_height
    lv = [-W, -cw, cw, W]
    for p, q in zip(lv[:-1], lv[1:]):
        V.dim((p, zt), (q, zt), 9, f"{(q - p) * 1000:.0f}" + (" CARRIAGEWAY" if p == -cw else ""))
    V.dim((-W, zt), (W, zt), 17)
    for p, q in zip(gl[:-1], gl[1:]):
        V.dim((p, -0.06), (q, -0.06), -16)
    V.dim((ys[0] - bw / 2, -0.06), (ys[0] + bw / 2, -0.06), -8)
    V.dim((-W, 0), (-W, D), -8); V.dim((-W, D), (-W, zt), -8)
    V.dim((W, D - t), (W, D), 7)
    yr = ys[0] - bw / 2
    V.dim((yr - 0.02, D - inp.cantilever_root_thickness), (yr - 0.02, D), -4)
    if G["haunch"]:
        x, y = V(ys[0] + bw / 2 + G["haunch"] / 2, D - t - G["haunch"] / 2)
        sh.note(x, y, x + 12, y - 14, f"Fillet {G['haunch'] * 1000:.0f} x {G['haunch'] * 1000:.0f}")
    x, y = V(cw * 0.45, D + inp.wearing_coat * 0.6)
    sh.note(x, y, x + 14, y + 9, f"Wearing coat {inp.wearing_coat * 1000:.0f}")
    vt(sh, "deck", cxx, V(0, -0.06)[1] - 33, "CROSS-SECTION OF THE DECK", s2)
    # tables
    yy = V(0, 0)[1] - 64
    vol_g = len(ys) * bw * (D - t) * (L + 2 * e) + len(ys) * 0
    vol_s = (2 * W * t + 2 * (W - ys[-1] - bw / 2) * (inp.cantilever_root_thickness - t) / 2 + (len(ys) - 1) * G["haunch"] ** 2) * (L + 2 * e)
    vol_c = len(G["cg"]) * (len(ys) - 1) * (ys[1] - ys[0] - bw) * G["cgw"] * (G["Dc"] - t)
    vol_k = 2 * ctx.res["barrier"]["area"] * (L + 2 * e)
    sh.text(505, yy + 5, "MEMBER SIZES", 3, bold=True)
    y2 = sh.table(505, yy, [42, 30, 30, 30, 22], [
        ["<Member", "Width", "Depth", "Length", "No."],
        ["<Main girder MG", f"{bw * 1000:.0f}", f"{D * 1000:.0f}", f"{(L + 2 * e) * 1000:.0f}", len(ys)],
        ["<Cross girder CG", f"{G['cgw'] * 1000:.0f}", f"{G['Dc'] * 1000:.0f}", f"{(ys[1] - ys[0] - bw) * 1000:.0f} clear", f"{len(G['cg'])} lines"],
        ["<Deck slab", f"{2 * W * 1000:.0f}", f"{t * 1000:.0f}", f"{(L + 2 * e) * 1000:.0f}", 1],
        ["<Crash barrier", f"{BR.BASE * 1000:.0f}", f"{inp.edge_height * 1000:.0f}", f"{(L + 2 * e) * 1000:.0f}", 2]])
    sh.text(670, yy + 5, "CONCRETE QUANTITY (net, m³)", 3, bold=True)
    tot = vol_g + vol_s + vol_c + vol_k
    sh.table(670, yy, [90, 36], [["<Item", "m³"], ["<Main girders below slab", f"{vol_g:.2f}"], ["<Deck slab with fillets and cantilever taper", f"{vol_s:.2f}"],
                                 ["<Cross girders below slab", f"{vol_c:.2f}"], [f"<Crash barriers, M{BR.FCK:.0f}", f"{vol_k:.2f}"], ["<TOTAL", f"{tot:.2f}"]])
    y2 -= 14
    sh.text(505, y2, "NOTES", 3, bold=True); y2 -= 6
    for i, n in enumerate(["Read with the reinforcement drawings and the bar bending schedule (last sheet).",
                           "Deck shown level: crossfall, camber and road levels to be given by the engineer before formwork is set.",
                           "Bearings are shown for position only; type, size and pedestals are not part of this design.",
                           "HOLD items on the last sheet must be closed before concreting."], 1):
        y2 = sh.para(505, y2, n, 300, 2.5, bullet=f"{i}.") - 1
    y2 -= 6
    sh.text(505, y2, "HOW TO READ THE MARKS", 3, bold=True); y2 -= 10
    sh.section_head(512, y2, (-1, 0), VIEWS["deck"]); sh.para(524, y2 + 2, "Section: the black pointer shows the direction of view. Top number: view. Bottom number: sheet.", 180, 2.4); y2 -= 14
    sh.detail_box(507, y2 - 4, 517, y2 + 4, 527, y2, VIEWS["r_mid"]); sh.para(536, y2 + 2, "Dashed box: this part is drawn larger in the view and sheet given in the bubble.", 168, 2.4); y2 -= 12
    sh.break_line((512, y2 - 4), (512, y2 + 4), 1.5, 1.5); sh.para(524, y2 + 1, "Break line: the member continues beyond it.", 180, 2.4)
    kh = min(118.0, y2 - 12 - KY)
    key_view(ctx, sh, X1 - max(KW, kh * 1.55), KY, max(KW, kh * 1.55), kh, {"girders", "cross"}, "Whole superstructure. Orange: main girders MG. Blue: cross girders CG. Clear: deck slab.", colours={"cross": "#2f7fc1"})
    return sh


def sheet_girder(ctx, no):
    inp, G, M = ctx.inp, ctx.G, ctx.M
    sh = Sheet(no, SHEETS[no - 1][1])
    L, e, D, bw, t = G["L"], G["e"], G["D"], G["bw"], G["t"]
    sc = fit(L + 2 * e, 700)
    ox = X0 + 62 + e * 1000 / sc
    V = View(sh, ox, Y1 - 40 - D * 1000 / sc, sc)
    V.box(-e, 0, L + e, D, "CONCRETE", fill="#fbfbf9", w=0.5)
    V.line([(-e, D - t), (L + e, D - t)], "HIDDEN")
    for i, x in enumerate(G["cg"]):
        V.box(x - G["cgw"] / 2, D - G["Dc"], x + G["cgw"] / 2, D - t, "HIDDEN")
        px, py = V(x, D); sh.text(px, py + 3, f"CG{i + 1}", 2.3, "m", bold=True)
    for x in (0, L):
        V.box(x - inp.bearing_length / 2, -0.06, x + inp.bearing_length / 2, 0, "CONCRETE", fill="#2f3a45")
        V.line([(x, -0.35), (x, D + 0.05)], "CENTRE")
    for x in G["xl"]:
        V.bar([(x, G["zl0"]), (x, G["zl1"])], inp.stirrup_bar_mm, "RB-LINK", 0.15)
    seen = set()
    for b in ctx.bars:
        if b["girder"] == 0 and b["geom"]["type"] == "bar":
            pts = [(p[0], p[2]) for p in b["pts"]]
            key = tuple(round(v, 3) for p in pts for v in p)
            if key not in seen:
                seen.add(key); V.bar(pts, b["dia"], BAR_LAYER[b["layer"]], 0.25)
    # link spacing chain above
    for a, b, n, s in runs(G["xl"]):
        V.dim((a, D), (b, D), 13, f"{n} x {s} = {n * s}" if n > 1 else f"{s}", ext=True)
    sh.text(ox - e * 1000 / sc - 3, V(0, D)[1] + 13, "LINK SPACING", 2.3, "r", bold=True)
    V.dim((-e, 0), (0, 0), -21); V.dim((0, 0), (L, 0), -21, f"{L * 1000:.0f} c/c OF BEARINGS"); V.dim((L, 0), (L + e, 0), -21)
    V.dim((L + e, 0), (L + e, D), 8)
    # callouts on the elevation
    y_top = V(0, D)[1] + 27
    xm = L * 0.60
    sh.callout([V(xm, G["z_h"])], V(xm, 0)[0] + 8, y_top, M["top"], f"{ctx_n(ctx, M['top'])}-Ø12 hanger bars", "RB-SIDE")
    if M["side"]:
        x = L * 0.78
        sh.callout([V(x, z) for z in G["zside"]], V(x, 0)[0] + 8, y_top, M["side"],
                   f"{len(G['zside'])}-Ø{ctx.d['side']['dia']} each face @ {ctx.sp(M['side'])}", "RB-SIDE")
    x = G["xl"][len(G["xl"]) // 4]
    sh.callout([V(x, D * 0.62)], V(x, 0)[0] + 8, y_top, M["outer"], f"Ø{inp.stirrup_bar_mm:.0f} outer links, {len(G['xl'])} per girder", "RB-LINK")
    if M["inner"]:
        sh.callout([V(x, D * 0.5)], V(x, 0)[0] + 80, y_top, M["inner"], f"Ø{inp.stirrup_bar_mm:.0f} inner links, {len(G['xl'])} per girder", "RB-LINK")
    y_b = V(0, 0)[1] - 31
    nr = len(G["rows"])
    for r in range(nr):
        st_ = min(0.17, 0.72 / nr)
        x = L * (0.40 + 0.32 * st_ * r)
        sh.callout([V(x, G["zrow"][r])], V(L * (0.12 + (0.08 if nr < 5 else 0) + st_ * r), 0)[0], y_b, G["rowmark"][r], f"Row {r + 1}: {G['rows'][r]}-Ø{inp.girder_bar_mm:.0f}", "RB-MAIN")
    cut = [("1", 0.45 if L > 4 else 0), ("2", None), ("3", L / 2 + 0.3)]
    sp = next((G["seps"][m] for m in G["rowmark"] if m in G["seps"]), None)
    x2 = sp["A" if sp["A"][0] < sp["B"][0] else "B"][0] if sp else L / 4
    ctx.cuts = {"1": 0.45, "2": x2 - 0.01, "3": L / 2 + 0.3}
    for k, x in ctx.cuts.items():
        cut_mark(V, x, 0.0, D, "s" + k, 11)
    a, b = V(-e - 0.06, -0.10), V(0.95, min(D * 0.92, 1.05))
    sh.detail_box(a[0], a[1], b[0], b[1], a[0] - 9, (a[1] + b[1]) / 2, VIEWS["end"])
    z = ctx.zones["r_end"]; p, q = V(-e - 0.10, -0.14), V(z[1], D + 0.02)            # the same end in 3D, a little more of it
    sh.detail_box(p[0], p[1], q[0], q[1], a[0] - 9, max(q[1] - 5, (a[1] + b[1]) / 2 + 11), VIEWS["r_end"])
    z = ctx.zones["r_mid"]; p, q = V(z[0], -0.10), V(z[1], D + 0.02)
    sh.detail_box(p[0], p[1], q[0], q[1], q[0] - 1.5, V(0, D)[1] + 34, VIEWS["r_mid"])
    vt(sh, "elev", V(L / 2, 0)[0], y_b - 11, "GIRDER ELEVATION, MG1 (all girders alike)", sc)
    # bars drawn apart
    y = y_b - 30
    vt(sh, "apart", V(L / 2, 0)[0], y, "GIRDER BARS DRAWN APART", sc)
    sh.text(X0, y, "Bars stand directly below their place in the elevation.", 2.3); sh.text(X0, y - 4.5, "L = cutting length. Positions are from the girder end.", 2.3)
    y -= 18
    key_view(ctx, sh, KX, KY, KW, KH, {"girders"}, "Orange: main girders. 1, 2, 3: sections on sheet {}".format(VIEWS["s1"][1]), cuts=[(k, x) for k, x in ctx.cuts.items()])
    tick = lambda px, py: sh.line([(px, py - 1.6), (px, py + 1.6)], "THIN", w=0.3)
    entries = [(m, G["rows"][r], f"Row {r + 1}") for r, m in enumerate(G["rowmark"])] + [(M["top"], None, "Hangers")] + ([(M["side"], None, "Side face")] if M["side"] else [])
    avail_h = y - (KY + KH + 2) if V(L + e, 0)[0] > KX - 4 else y - (Y0 + 4)
    lines = sum(2 if (m in G["seps"]) else 1 for m, _, _ in entries)
    pitch = min(26.0, avail_h / max(lines, 1))
    for ie, (m, cnt, nm) in enumerate(entries):
        lay = "RB-MAIN" if cnt else "RB-SIDE"
        bs = [b for b in ctx.bars if b["base"] == m and b["girder"] == 0 and (not cnt or b["row"] == ie)]
        ends = {}
        full = []
        # rebuild whole bar lines: group pieces by their start order
        cur = []
        for b in bs:
            xs = [p[0] for p in b["pts"]]
            if cur and min(xs) < cur[-1][1] - 1e-6 and min(xs) <= cur[0][0] + 1e-6:
                full.append(cur); cur = []
            cur.append((min(xs), max(xs), b))
        if cur:
            full.append(cur)
        for c in full:
            ends.setdefault(tuple((round(a, 3), round(b_, 3)) for a, b_, _ in c), []).append(c)
        first = True
        for j, (key, group) in enumerate(ends.items()):
            c = group[0]
            if first:
                sh.mark(X0 + 5, y, m, lay)
                sh.text(X0 + 10.5, y + (2 if len(ends) > 1 else 0), nm, 2.5, bold=True)
                if len(ends) > 1:
                    sh.text(X0 + 10.5, y - 2, "two sets", 2.2)
                first = False
            sh.text(V(-e, 0)[0] - 4, y, f"{len(group)} no.", 2.4, "r")
            for i, (a, b_, bar) in enumerate(c):
                yy = y + (1.8 if (i % 2 and G["seps"].get(m, {}).get("type") == "lap") else 0)
                pa, pb = V(a, 0)[0], V(b_, 0)[0]
                pts = [(pa, yy), (pb, yy)]
                if bar["geom"].get("legs") and bar["geom"]["legs"][0]:
                    both = bar["geom"]["legs"][1]
                    if i == 0:
                        pts = [(pa, yy + 4)] + pts
                    if i == len(c) - 1 or both:
                        pts = pts + [(pb, yy + 4)]
                sh.line(pts, lay, w=0.7, dash=())
                sh.text((pa + pb) / 2, yy + 2.6, f"{bar['mark']}   L = {bar['cut']:.0f}" + (f"  (leg {bar['geom']['legs'][0][1]})" if bar["geom"]["legs"][0] else ""), 2.3, "m")
            sp_ = G["seps"].get(f"{m}:{ie}" if cnt else m)
            if sp_:
                for x in sp_["A"] + sp_["B"]:
                    if any(abs((c[i][1] + c[i + 1][0]) / 2 - x) < 1e-3 for i in range(len(c) - 1)):
                        px = V(x, 0)[0]
                        if sp_["type"] == "coupler":
                            sh.rect(px - 2, y - 1.3, px + 2, y + 1.3, "TEXT", fill="#222222")
                            sh.text(px, y - 3.6, f"coupler at {(x + e) * 1000:.0f}", 2.2, "m")
                        else:
                            sh.text(px, y - 3.2, f"lap {sp_['ls'] * 1000:.0f}, centre at {(x + e) * 1000:.0f}", 2.2, "m")
            a, b_ = c[0][0], c[-1][1]
            if a > G["xa"] + 0.2:
                sh.text(V(a, 0)[0] - 2, y, f"stops {(a + e) * 1000:.0f} from end", 2.2, "r")
            y -= pitch
    return sh


def ctx_n(ctx, mark):
    """Bars of one mark across one girder section."""
    return len([1 for (_, b) in ctx.cut(0, ctx.G["L"] / 2 + 0.013, girder=0) if b["base"] == mark])


def girder_section(ctx, sh, V, x, name, half, sc, key):
    """Section of an inner girder at x with every bar that is there."""
    inp, G, M = ctx.inp, ctx.G, ctx.M
    D, t, bw, hc = G["D"], G["t"], G["bw"], G["haunch"]
    g = 1 if len(G["ys"]) > 2 else 0
    y0 = G["ys"][g]
    P = [(-half, D), (half, D), (half, D - t), (bw / 2 + hc, D - t), (bw / 2, D - t - hc), (bw / 2, 0), (-bw / 2, 0), (-bw / 2, D - t - hc), (-bw / 2 - hc, D - t), (-half, D - t)]
    V.line(P, "CONCRETE", close=True, fill=CON, w=0.5, stroke=False)
    V.line(P[2:], "CONCRETE", w=0.5); V.line(P[:2], "CONCRETE", w=0.5)
    for sg in (-1, 1):
        sh.break_line(V(sg * half, D - t), V(sg * half, D), 4, 2)
    # transverse slab bars as lines
    V.bar([(-half, G["z_b1"]), (half, G["z_b1"])], inp.slab_bar_mm, "RB-SLAB-BOT")
    if ctx.G["x_S4"]:
        hw = min(half, bw / 2 + 0.3 * inp.girder_spacing)
        V.bar([(-hw, G["z_t1"]), (hw, G["z_t1"])], inp.slab_bar_mm, "RB-SLAB-TOP")
    # links
    a, z0, z1 = G["a_out"], G["zl0"], G["zl1"]
    dl = G["hook"] / math.sqrt(2)
    for w_ in ([a] if not G["a_in"] else [a, G["a_in"]]):
        V.bar([(-w_ + dl, z1 - dl), (-w_, z1), (-w_, z0), (w_, z0), (w_, z1), (-w_, z1), (-w_ + dl + 0.012, z1 - dl + 0.012)], inp.stirrup_bar_mm, "RB-LINK")
    pts = {}
    for (y, z), b in ctx.cut(0, x):
        if b["girder"] in (None, g) and abs(y - y0) <= half:
            V.dot(y - y0, z, b["dia"], BAR_LAYER[b["layer"]])
            pts.setdefault(b["base"], []).append((y - y0, z))
    if G["splice"] == "coupler":
        try:
            from .model3d import coupler_points
        except ImportError:
            from model3d import coupler_points
        for (px, py, pz) in coupler_points(G):
            if abs(px - x) < 0.02 and abs(py - y0) < bw / 2:
                cx, cy = V(py - y0, pz); sh.circle(cx, cy, 0.8 * inp.girder_bar_mm / 1000 * V.k, "RB-MAIN", w=0.3)
    # callouts: main rows to the right, the rest to the left and right
    xr = V(half, 0)[0] - 8
    for r, mk in enumerate(G["rowmark"]):
        q = [p for p in pts.get(mk, []) if abs(p[1] - G["zrow"][r]) < 0.002]
        if q:
            q = max(q)
            sh.callout([V(*q)], V(bw / 2, 0)[0] + 14, V(0, 0)[1] + 3 + 10.5 * r, mk, f"{len([p for p in pts[mk] if abs(p[1] - G['zrow'][r]) < 0.002])}-Ø{inp.girder_bar_mm:.0f} row {r + 1}", "RB-MAIN")
        else:
            sh.text(V(bw / 2, 0)[0] + 11, V(0, 0)[1] + 3 + 10.5 * r, f"({mk} stopped)", 2.2)
    if M["side"] in pts:
        z = sorted({round(p[1], 3) for p in pts[M["side"]]})
        ym = max(p[0] for p in pts[M["side"]])
        sh.callout([V(ym, q) for q in z], V(bw / 2, 0)[0] + 20, V(0, z[len(z) // 2])[1] + 3, M["side"], f"{len(z)}-Ø{ctx.dia(M['side'])} each face\n@ {ctx.sp(M['side'])}", "RB-SIDE")
        for p, q in zip(z[:-1], z[1:]):
            V.dim((-bw / 2, p), (-bw / 2, q), -7, ext=False)
    zl = V(0, D * 0.62)[1]
    sh.callout([V(-a, D * 0.52)], V(-bw / 2, 0)[0] - 20, zl, M["outer"], "", "RB-LINK")
    if M["inner"]:
        sh.callout([V(-G["a_in"], D * 0.44)], V(-bw / 2, 0)[0] - 20, zl - 10, M["inner"], "", "RB-LINK")
    lsp = next((s for p, q, n, s in runs(G["xl"]) if p - 1e-6 <= x <= q + 1e-6), ctx.sp(M["outer"]))
    sh.text(V(-bw / 2, 0)[0] - 25, zl, f"Ø{inp.stirrup_bar_mm:.0f} @ {lsp}", 2.4, "r"); sh.text(V(-bw / 2, 0)[0] - 25, zl - 10, f"Ø{inp.stirrup_bar_mm:.0f} @ {lsp}", 2.4, "r")
    ty = V(0, D)[1] + 9
    hx = sorted(pts.get(M["top"], []))
    if hx:
        sh.callout([V(*p) for p in hx], V(-0.1, 0)[0], ty + 6, M["top"], f"{ctx_n(ctx, M['top'])}-Ø12" + (" and laps" if len(hx) > ctx_n(ctx, M["top"]) else ""), "RB-SIDE")
    if ctx.G["x_S4"]:
        sh.callout([V(half * 0.62, G["z_t1"])], V(half * 0.5, 0)[0], ty + 6, "S4", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S4')}", "RB-SLAB-TOP")
    if pts.get("S5"):
        sh.callout([V(*min(pts["S5"]))], V(-half * 0.85, 0)[0], ty + 6, "S5", f"Ø10 @ {ctx.sp('S5')}", "RB-SLAB-TOP")
    yb = V(0, D - t)[1] - 14
    sh.callout([V(half * 0.86, G["z_b1"])], V(half * 0.72, 0)[0], yb, "S1", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S1')}", "RB-SLAB-BOT")
    if pts.get("S2"):
        sh.callout([V(*min(pts["S2"]))], V(-half * 0.95, 0)[0], yb, "S2", f"Ø10 @ {ctx.sp('S2')}", "RB-SLAB-BOT")
    V.dim((-bw / 2, 0), (bw / 2, 0), -7)
    V.dim((-half, D - t), (-half, D), -8)
    V.dim((-half, 0), (-half, D), -16)
    c = G["cov"] * 1000
    sh.note(*V(-bw / 2 + G["cov"] / 2, G["zl0"] + 0.12), V(-bw / 2, 0)[0] - 10, V(0, 0)[1] + 4, f"Cover {c:.0f}\nto links", "l")
    if key == "s3":
        zt_ = G["zrow"][-1] + 0.07
        a_, b_ = V(-bw / 2 - 0.02, -0.02), V(bw / 2 + 0.02, zt_)
        sh.detail_box(a_[0], a_[1], b_[0], b_[1], a_[0] - 24, b_[1] + 7, VIEWS["bottom"])
    vt(sh, key, V(0, 0)[0], V(0, 0)[1] - 17, name, sc)


def sheet_girder_sections(ctx, no):
    inp, G, M = ctx.inp, ctx.G, ctx.M
    sh = Sheet(no, SHEETS[no - 1][1])
    D, bw = G["D"], G["bw"]
    sc = 10 if D <= 1.75 else 12.5 if D <= 2.2 else 15
    half = min(0.85, inp.girder_spacing / 2 - 0.05)
    half = min(half, 0.085 * sc)
    yo = Y1 - 26 - D * 1000 / sc
    names = {"1": "SECTION NEAR SUPPORT", "2": "SECTION AT BAR JOINTS" if G["seps"].get(G["rowmark"][0]) else "SECTION AT QUARTER SPAN", "3": "SECTION AT MID-SPAN"}
    for i, k in enumerate(("1", "2", "3")):
        girder_section(ctx, sh, View(sh, X0 + 138 + i * 268, yo, sc), ctx.cuts[k], names[k], half, sc, "s" + k)
    # bar position detail 1:5
    low = yo - 32 - Y0                                       # height left for the lower row of details
    top = G["zrow"][-1] + 0.07
    s5 = max(fit(bw, 125), fit(top, low - 45))
    V = View(sh, X0 + 100, Y0 + 32, s5)
    V.box(-bw / 2, 0, bw / 2, top, "CONCRETE", fill=CON, stroke=False)
    V.line([(-bw / 2, top), (-bw / 2, 0), (bw / 2, 0), (bw / 2, top)], "CONCRETE", w=0.5)
    rows_y = [(-G["avail"] / 2 + (G["avail"] * q / (G["rows"][0] - 1) if G["rows"][0] > 1 else G["avail"] / 2)) for q in range(G["rows"][0])]
    for w_ in ([G["a_out"]] + ([G["a_in"]] if G["a_in"] else [])):
        V.bar([(-w_, top), (-w_, G["zl0"]), (w_, G["zl0"]), (w_, top)], inp.stirrup_bar_mm, "RB-LINK")
    for r, n in enumerate(G["rows"]):
        for q in range(n):
            y = G["ycol"][r][q]
            V.dot(y, G["zrow"][r], inp.girder_bar_mm, "RB-MAIN")
    sh.break_line(V(-bw / 2, top), V(bw / 2, top), 4, 2.2)
    if abs(G["z_c1"] - G["zrow"][0]) < 0.4:
        V.bar([(-bw / 2 + 0.005, G["z_c1"]), (bw / 2 + 0.03, G["z_c1"])], inp.cross_girder_bar_mm, "RB-CROSS")
        px, py = V(bw / 2 + 0.03, G["z_c1"]); sh.callout([(px - 2, py)], px + 9, py + 4, "C1", "passes between\nrows (at CG only)", "RB-CROSS")
    lv = [-bw / 2] + rows_y + [bw / 2]
    for p, q in zip(lv[:-1], lv[1:]):
        V.dim((p, 0), (q, 0), -7)
    zv = [0] + G["zrow"]
    for p, q in zip(zv[:-1], zv[1:]):
        V.dim((-bw / 2, p), (-bw / 2, q), -8)
    vt(sh, "bottom", V(0, 0)[0], V(0, 0)[1] - 17, "BAR POSITIONS, GIRDER BOTTOM", V.scale)
    # link shapes
    sl = max(10, fit(G["zl1"] - G["zl0"], low - 60))
    x = X0 + 245
    for mk, a in ((M["outer"], G["a_out"]), (M["inner"], G["a_in"])):
        if not mk:
            continue
        r = ctx.base[mk][0]
        V = View(sh, x, Y0 + 34, sl)
        h = G["zl1"] - G["zl0"]; d_ = G["hook"] / math.sqrt(2)
        V.bar([(-a + d_, h - d_), (-a, h), (-a, 0), (a, 0), (a, h), (-a, h), (-a + d_ + 0.03, h - d_ + 0.03)], 14, "RB-LINK")
        V.dim((-a, 0), (a, 0), -6, f"{2 * a * 1000:.0f}"); V.dim((-a, 0), (-a, h), -6)
        sh.mark(x, V(0, h)[1] + 7, mk, "RB-LINK")
        for i, tx in enumerate((f"Ø{r['Bar (mm)']}, {r['No.']} no.", f"Cut {r['Cutting length (m)'] * 1000:.0f}", f"Hooks 135°,", f"{G['hook'] * 1000:.0f} long", f"Mandrel Ø{DT.mandrel(r['Bar (mm)']):.0f}")):
            sh.text(V(a, 0)[0] + 5, V(0, h * 0.72)[1] - 4.4 * i, tx, 2.4)
        x += 62
    vt(sh, "links", X0 + 282, Y0 + 17, "LINK SHAPES (centre-line sizes)", sl)
    bars_3d(ctx, sh, "r_mid", (X0 + 352, 46, 723, min(330.0, yo - 34)))
    # notes
    x, y = 729, yo - 42
    sh.text(x, y, "FIXING NOTES", 3.5, bold=True); y -= 8
    notes = [f"Cover to links: {inp.girder_clear_cover_mm:.0f} mm. Use concrete cover blocks of the same grade, at 1 m centres or closer.",
             f"Clear gap between main bars: {G['pitch'] * 1000 - inp.girder_bar_mm:.0f} mm across, {ctx.res['girders']['gap']:.0f} mm between rows. Hold rows apart with Ø{max(25, int(ctx.res['girders']['gap'] // 1)) if ctx.res['girders']['gap'] <= 32 else 32} spacer bars at 1.5 m.",
             f"Spacer bars between rows must be {ctx.res['girders']['gap']:.0f} mm thick (cut bar or concrete block).",
             "Place links with the hooks at alternate top corners.",
             "Where a link meets a cross girder bar or a slab bar, move the link along the girder by not more than 20 mm.",
             "Inner links are tied beside the outer links."]
    notes[1] = f"Clear gap between main bars: {G['pitch'] * 1000 - inp.girder_bar_mm:.0f} mm across, {ctx.res['girders']['gap']:.0f} mm between rows."
    if G["splice"] == "coupler" and G["seps"]:
        notes.append(f"Main bars longer than {inp.stock_length_m:g} m are joined by mechanical couplers to IS 16172 (circles in view 2 / sheet 5): only alternate bars at one section. Laps are not used: a lapped pair would leave {max(0, (G['pitch'] * 1000 - 2 * inp.girder_bar_mm)):.0f} mm to the next bar; {ctx.res['girders']['gap']:.0f} mm is needed.")
    elif G["seps"].get(G["rowmark"][0]):
        gapl = G["pitch"] * 1000 - 2 * inp.girder_bar_mm
        notes.append(f"Main bars are lapped {G['ls_g'] * 1000:.0f} mm, alternate bars at different places; links at 150 mm over laps.")
        if gapl < ctx.res["girders"]["gap"] - 0.5:
            notes.insert(0, f"HOLD: clear gap beside a lapped pair is {gapl:.0f} mm, less than {ctx.res['girders']['gap']:.0f} mm. Use couplers.")
    if notes[0].startswith("HOLD"):
        for ln in wrap(notes.pop(0), 2.8, X1 - x - 6):
            sh.text(x, y, ln, 2.6, bold=True, layer="HOLD"); y -= 4.2
        y -= 2
    for i, n in enumerate(notes, 1):
        y = sh.para(x, y, n, X1 - x - 3, 2.5, bullet=f"{i}.") - 1.6
    key_view(ctx, sh, KX, KY, KW, KH, {"girders"}, "Orange: main girders. 1, 2, 3: where views 1 to 3 are cut", cuts=[(k, x_) for k, x_ in ctx.cuts.items()])
    return sh


def pair_page(ctx, sh, key, y, notes, zones_text, show):
    """Right: 3D view key. Below the section on the left: notes. Used where one part has a sheet of its own."""
    bars_3d(ctx, sh, key, (X0 + 312, 112, X1, 584))
    sh.text(X0 + 4, y, "FIXING NOTES", 3.5, bold=True); y -= 8
    for i, n in enumerate(notes, 1):
        y = sh.para(X0 + 4, y, n, 262, 2.8, bullet=f"{i}.") - 2.2
    n = VIEWS[key][0]
    key_view(ctx, sh, KX, KY, KW, KH, show, zones_text, zones=[(str(n), ctx.zones[key])])


def sheet_girder_end(ctx, no):
    """End of a main girder: section along the girder beside the 3D view of the same end."""
    inp, G = ctx.inp, ctx.G
    D = G["D"]
    sh = Sheet(no, SHEETS[no - 1][1])
    xe, ztop = 0.95, min(D, 1.05)
    sd = max(fit(xe + G["e"], 245), fit(ztop, 215))
    V = View(sh, X0 + 36 + G["e"] * 1000 / sd, Y1 - 26 - ztop * 1000 / sd, sd)
    V.box(-G["e"], 0, xe, ztop, "CONCRETE", fill=CON, stroke=False)
    V.line([(xe, 0), (-G["e"], 0), (-G["e"], ztop)], "CONCRETE", w=0.5)
    V.box(-inp.bearing_length / 2, -0.06, inp.bearing_length / 2, 0, "CONCRETE", fill="#2f3a45")
    V.line([(0, -0.12), (0, ztop)], "CENTRE")
    sh.break_line(V(xe, 0), V(xe, ztop), 4, 2.4); sh.break_line(V(-G["e"], ztop), V(xe, ztop), 4, 2.4)
    for xl in G["xl"]:
        if xl < xe:
            V.bar([(xl, G["zl0"]), (xl, ztop)], inp.stirrup_bar_mm, "RB-LINK")
    for r in range(len(G["rows"])):
        a, _ = G["extent"][r]
        if a < xe:
            p = [(a, G["zrow"][r]), (xe, G["zrow"][r])]
            if G["leg"] and G["rowmark"][r] == "G1":
                p = [(a, G["zrow"][r] + G["leg"])] + p
            V.bar(p, inp.girder_bar_mm, "RB-MAIN")
    for z in G["zside"]:
        if z < ztop:
            V.bar([(G["xa"], z), (xe, z)], ctx.d["side"]["dia"], "RB-SIDE")
    V.dim((-G["e"], 0), (0, 0), -19); V.dim((0, 0), (inp.bearing_length / 2, 0), -19)
    if G["leg"]:
        V.dim((G["xa"], G["zrow"][0]), (G["xa"], G["zrow"][0] + G["leg"]), -12, f"{G['leg'] * 1000:.0f}")
        px, py = V(G["xa"] + 0.03, G["zrow"][0] + 0.02)
        sh.note(px, py, px + 20, V(0, ztop)[1] + 11, f"G1 bent up 90°, mandrel Ø{DT.mandrel(inp.girder_bar_mm):.0f}")
    sh.note(*V(G["extent"][min(1, len(G["rows"]) - 1)][0], G["zrow"][min(1, len(G["rows"]) - 1)]), V(0.4, 0)[0], V(0, ztop)[1] - 8, "Upper rows stop 50 mm clear\nof the bent-up legs" if inp.girder_bar_mm == 25 else "Upper rows stop clear\nof the bent-up legs", bg=True) if G["back"] and len(G["rows"]) > 1 else None
    vt(sh, "end", V(0.36, 0)[0], V(0, 0)[1] - 34, "GIRDER END AT BEARING, SECTION ALONG MG1", sd)
    dm = f"Ø{inp.girder_bar_mm:.0f}"
    seen = {}
    for r, (mk, n) in enumerate(zip(G["rowmark"], G["rows"])):
        if G["extent"][r][0] < xe:
            seen.setdefault(mk, [r, 0]); seen[mk][1] += n
    y0 = V(0, 0)[1]
    for i, (mk, (r, n)) in enumerate(seen.items()):
        sh.callout([V(xe - 0.03, G["zrow"][r])], V(xe, 0)[0] + 9, y0 + 4 + 11 * i, mk, f"{n}-{dm}", "RB-MAIN")
    zs = [z for z in G["zside"] if z < ztop]
    if zs:
        sh.callout([V(xe - 0.03, z) for z in zs[-2:]], V(xe, 0)[0] + 9, V(0, zs[-1])[1] + 8, ctx.M["side"], "each face", "RB-SIDE")
    xl = [x for x in G["xl"] if x < xe]
    if xl:
        sh.callout([V(xl[-1], ztop - 0.06)], V(xl[-1], 0)[0] - 14, V(0, ztop)[1] + 11, ctx.M["outer"], f"links @ {ctx.sp(ctx.M['outer'])}", "RB-LINK")
    notes = ["View 1 and view 2 show the same end of the girder. All girder ends are alike.",
             f"Set the bent-up ends of G1 first, with {inp.girder_clear_cover_mm:.0f} mm cover to the links and to the end face." if G["leg"] else "Set the row 1 bars first, against the end cover.",
             "Place the first link at the end of the girder as shown, then work towards mid-span.",
             "Check the bearing position from the girder end before the side shutters are closed.",
             "Compact the concrete well at the bent-up bars and above the bearing: this is the most crowded place."]
    pair_page(ctx, sh, "r_end", V(0, 0)[1] - 60, notes, "Orange: main girders. Box: the end shown here", {"girders"})
    return sh


def sheet_slab(ctx, no):
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, SHEETS[no - 1][1])
    L, e, W, D, ys, bw, t = G["L"], G["e"], G["W"], G["D"], G["ys"], G["bw"], G["t"]
    sc = max(fit(L + 2 * e, 345), fit(2 * W, 205))
    hp = 2 * W * 1000 / sc
    yc = Y1 - 25 - hp / 2
    for k, (ttl, marks) in enumerate((("BOTTOM STEEL PLAN", ("S1", "S2")), ("TOP STEEL PLAN", ("S3", "S4", "S5")))):
        V = View(sh, X0 + 30 + k * 405 + e * 1000 / sc, yc, sc)
        V.box(-e, -W, L + e, W, "CONCRETE", fill="#fdfdfc")
        for y in ys:
            for a in (-bw / 2, bw / 2):
                V.line([(-e, y + a), (L + e, y + a)], "HIDDEN")
        for b in ctx.bars:
            if b["base"] in marks:
                p = [(q[0], q[1]) for q in b["pts"]]
                p = [p[0]] + [q for i, q in enumerate(p[1:]) if q != p[i]]
                V.bar(p, 1, BAR_LAYER[b["layer"]], 0.13)
        # heavier typical bars with their marks
        for j, m in enumerate(marks):
            bs = [b for b in ctx.bars if b["base"] == m]
            if not bs:
                continue
            b = bs[len(bs) * (2 + 3 * j) // 14]
            if m in ("S2", "S5"):
                yt = b["pts"][0][1]
                line = [c for c in bs if abs(c["pts"][0][1] - yt) < 0.02]
                for c in line:
                    V.bar([(q[0], q[1]) for q in c["pts"]], 1, BAR_LAYER[b["layer"]], 0.6)
                tgt = V(L * (0.62 if k == 0 else 0.7), yt)
            else:
                same = [c for c in bs if abs(c["pts"][-1][0] - b["pts"][-1][0]) < 0.002]
                for c in same:
                    V.bar([(q[0], q[1]) for q in c["pts"]], 1, BAR_LAYER[b["layer"]], 0.6)
                q = same[0]["pts"]
                tgt = V(q[-1][0], (q[-1][1] + q[-2][1]) / 2)
            px = (X0 + 40 + k * 405 + j * 85) if len(marks) < 3 else (X0 + 34 + k * 405 + (0, 70, 215)[j])
            xs_ = V(L / 2 + 0.03, 0)[0]                     # keep the label off the section bubble
            if px - 6 < xs_ + 6 and px + 26 > xs_ - 6:
                px = xs_ + 13
            sh.callout([tgt], px, yc - hp / 2 - 12, m, f"Ø{ctx.dia(m)} @ {ctx.sp(m)}, {sum(r['No.'] for r in ctx.base[m] if r['Mark'][-1] in m + 'a')} lines" if False else f"Ø{ctx.dia(m)} @ {ctx.sp(m)}", BAR_LAYER[b["layer"]])
        for m in ("S2",) if k == 0 else ("S5",):
            sp = G["seps"].get(m)
            if sp:
                yt = V(0, W)[1]
                for x in sp["A"] + sp["B"]:
                    sh.rect(V(x - sp["ls"] / 2, W)[0], yt + 1.5, V(x + sp["ls"] / 2, W)[0], yt + 4.5, "THIN", fill="#ffd9a8" if k == 0 else "#bfe5cf")
                at = lambda q: ", ".join(f"{(x + e) * 1000:.0f}" for x in q)
                sh.text(V(-e, W)[0], yt + 8, f"{m} laps {sp['ls'] * 1000:.0f} long. Lap centres from the slab end: {at(sp['A'])} for one bar, {at(sp['B'])} for the next.", 2.4)
        V.dim((-e, -W), (-e, W), -8)
        xs_ = L / 2 + 0.03
        a, b = V(xs_, -W), V(xs_, W)
        sh.section_line((a[0], a[1] - 11), (b[0], b[1] + (13 if G["seps"].get("S2") else 4)), (-1, 0), VIEWS["slab"], tail=4)
        vt(sh, "botplan" if k == 0 else "topplan", V(L / 2, 0)[0], yc - hp / 2 - 27, ttl, sc)
    # cross-section with all slab bars
    s2 = fit(2 * W, 660)
    yo = yc - hp / 2 - 24 - max(72, 26 + inp.edge_height * 1000 / s2) - 0.35 * 1000 / s2
    V = View(sh, (X0 + X1) / 2, yo - (D - t) * 1000 / s2 + 0, s2)
    zcut = D - t - 0.30
    P = [p for p in deck_profile(ctx)]
    Q = [(y, max(z, zcut)) for y, z in P]
    V.line(Q, "CONCRETE", close=True, fill=CON, w=0.45)
    barriers(ctx, V, "#f6f6f3")
    xcut = L / 2 + 0.03
    for (y, z), b in ctx.cut(0, xcut, layers=("Deck slab bottom bars", "Deck slab top bars")):
        V.dot(y, z, b["dia"], BAR_LAYER[b["layer"]])
    V.bar([(-W + G["sc"], G["z_b1"]), (W - G["sc"], G["z_b1"])], inp.slab_bar_mm, "RB-SLAB-BOT")
    inner = ys[-1] - bw / 2 - G["reach"]
    if G["x_S3"]:
        for sg in (-1, 1):
            V.bar([(sg * (W - G["sc"]), G["z_t1"] - G["s3leg"]), (sg * (W - G["sc"]), G["z_t1"]), (sg * inner, G["z_t1"])], inp.slab_bar_mm, "RB-SLAB-TOP")
    if G["x_S4"]:
        hw = bw / 2 + 0.3 * inp.girder_spacing
        for y in ys[1:-1]:
            V.bar([(y - hw, G["z_t1"]), (y + hw, G["z_t1"])], inp.slab_bar_mm, "RB-SLAB-TOP")
    for y in ys:                                          # webs carry on downwards
        sh.break_line(V(y - bw / 2, zcut), V(y + bw / 2, zcut), 3, 1.6)
    a, b = V(W - 0.80, D - t - 0.04), V(W + 0.03, D + inp.edge_height + 0.03)
    sh.detail_box(a[0], a[1], b[0], b[1], b[0] + 12, b[1] + 6, VIEWS["edge"])
    sh.detail_box(a[0], a[1], b[0], b[1], b[0] + 12, b[1] - 8, VIEWS["bsec"])
    z = ctx.zones["r_edge"]; a, b = V(z[2] - 0.03, zcut - 0.05), V(z[3], D + inp.edge_height + 0.03)
    sh.detail_box(a[0], a[1], b[0], b[1], a[0] - 12, b[1] + 6, VIEWS["r_edge"])
    z = ctx.zones["r_over"]; a, b = V(z[2], zcut - 0.05), V(z[3], D + 0.05)
    yk = V(0, D + 0.30)[1] + 16
    sh.detail_box(a[0], a[1], b[0], b[1], a[0], yk, VIEWS["over"]); sh.detail_box(a[0], a[1], b[0], b[1], b[0], yk, VIEWS["r_over"])
    yt = V(0, D + 0.30)[1] + 6
    dt = V(0, D)[1] + 8
    if G["x_S3"]:
        V.dim((-W, D), (-inner, D), yt - V(0, D)[1], f"S3: {(W - inner) * 1000:.0f} from the deck edge")
        x = -W + inp.edge_width + 0.35
        sh.callout([V(x, G["z_t1"])], V(x, 0)[0], dt + 1, "S3", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S3')}", "RB-SLAB-TOP")
    if G["x_S4"]:
        y = ys[1]
        V.dim((y - hw, D), (y + hw, D), yt - V(0, D)[1], f"S4: {2 * hw * 1000:.0f}")
        sh.callout([V(y, G["z_t1"])], V(y, 0)[0] - 6, dt + 1, "S4", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S4')}", "RB-SLAB-TOP")
    c5 = [p for p, b in ctx.cut(0, xcut) if b["base"] == "S5"]
    c2 = [p for p, b in ctx.cut(0, xcut) if b["base"] == "S2"]
    a = min(c5, key=lambda p: abs(p[0] - (ys[-1] - 0.9))); sh.callout([V(*a)], V(a[0], 0)[0], dt + 1, "S5", f"Ø10 @ {ctx.sp('S5')}", "RB-SLAB-TOP")
    yb = V(0, zcut)[1] + 2
    mid = (ys[0] + ys[1]) / 2
    sh.callout([V(mid - 0.05, G["z_b1"])], V(mid - 0.12, 0)[0], yb, "S1", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S1')}", "RB-SLAB-BOT")
    mid = (ys[-2] + ys[-1]) / 2
    a = min(c2, key=lambda p: abs(p[0] - mid)); sh.callout([V(*a)], V(mid - 0.35, 0)[0], yb, "S2", f"Ø10 @ {ctx.sp('S2')}", "RB-SLAB-BOT")
    for p, q in zip([-W] + ys, ys + [W]):
        V.dim((p, zcut), (q, zcut), -9)
    V.dim((W, D - t), (W, D), 8)
    vt(sh, "slab", V(0, 0)[0], V(0, zcut)[1] - 21, "SLAB SECTION AT MID-SPAN", s2)
    # notes
    y = Y0 + 72
    sh.text(X0 + 4, y, "FIXING NOTES", 3.5, bold=True); y -= 8
    y0 = y
    N = ["Order of fixing: S1 at the bottom, S2 on S1; S5 below S3 and S4 at the top.",
         f"Support the top steel on chairs of height {(G['z_t2'] - 0.005 - G['z_b2'] - 0.005) * 1000:.0f} mm (S2 to S5), about 1 per m². Chairs are not in the schedule.",
         "Start bars not more than 50 mm plus half a spacing from the slab end. Share any left-over length equally between both ends.",
         f"Laps: S2 and S5 {G['ls_10'] * 1000:.0f} mm; alternate bars are turned end for end so that only half the bars lap at one place.",
         "Do not walk on the top steel: a drop of 20 mm in the cantilever bars S3 lowers their strength by about " + f"{2000 / ctx.res['cantilever']['d']:.0f}%.",
         f"Fix the crash barrier bars K1, K2 and K3 (sheet {VIEWS['bsec'][1]}) with the slab steel. Leave drainage spouts and expansion joint recesses as per the HOLD list."]
    for i, n in enumerate(N, 1):
        if i == 4:
            y = y0
        y = sh.para(X0 + 4 + (300 if i >= 4 else 0), y, n, 280, 2.8, bullet=f"{i}.") - 2
    key_view(ctx, sh, KX, KY, KW, KH, {"slab"}, "Orange: deck slab. 3: where view 3 is cut", cuts=[("3", L / 2 + 0.03)])
    return sh


def sheet_slab_details(ctx, no):
    """Deck edge and slab over an inner girder: the section above, the 3D view of the same part below."""
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, SHEETS[no - 1][1])
    L, W, D, ys, bw, t, hc = G["L"], G["W"], G["D"], G["ys"], G["bw"], G["t"], G["haunch"]
    xcut = L / 2 + 0.03
    slab_layers = ("Deck slab bottom bars", "Deck slab top bars")
    # edge detail
    sd = 5
    V = View(sh, X0 + 232, Y1 - 34 - (D + 0.40) * 1000 / sd, sd)
    y1 = W - 0.80
    slope = (inp.cantilever_root_thickness - t) / max(W - ys[-1] - bw / 2, 0.01)
    zb = lambda y: D - t - slope * (W - y)
    V.line([(y1 - W, D), (0, D), (0, D - t), (y1 - W, zb(y1))], "CONCRETE", close=True, fill=CON, stroke=False)
    V.line([(y1 - W, D), (0, D), (0, D - t), (y1 - W, zb(y1))], "CONCRETE", w=0.5)
    V.line([(y1 - W, D), (y1 - W, zb(y1))], "CONCRETE", w=0.6, stroke=False)
    sh.break_line(V(y1 - W, zb(y1)), V(y1 - W, D), 5, 2.6)
    zk = 0.40                                              # the barrier is cut off here; its own sheet shows all of it
    Pb = [(-u, D + min(z, zk)) for u, z in BR.profile(inp)]
    f_ = (inp.wearing_coat + BR.KINK - zk) / 0.25 if zk < inp.wearing_coat + BR.KINK else 0
    Pb = [(-0.10, D), (-0.55, D), (-0.55, D + inp.wearing_coat + BR.TOE), (-0.375 - 0.175 * f_, D + zk), (-BR.u_outer(inp, zk), D + zk)]
    V.line(Pb, "CONCRETE", close=True, fill="#f6f6f3", stroke=False); V.line(Pb[1:4], "CONCRETE", w=0.5); V.line([Pb[4], Pb[0]], "CONCRETE", w=0.5)
    sh.break_line(V(*Pb[3]), V(*Pb[4]), 5, 2.6)
    barrier_bars_2d(ctx, V, zk)
    x, y = V(-0.10, D + zk)
    sh.para(x + 14, y - 2, f"Crash barrier and its bars: view {VIEWS['bsec'][0]} / sheet {VIEWS['bsec'][1]}", 50, 2.3)
    V.bar([(y1 - W, G["z_b1"]), (-G["sc"], G["z_b1"])], inp.slab_bar_mm, "RB-SLAB-BOT")
    V.bar([(-G["sc"], G["z_t1"] - G["s3leg"]), (-G["sc"], G["z_t1"]), (y1 - W, G["z_t1"])], inp.slab_bar_mm, "RB-SLAB-TOP")
    for (yy, z), b in ctx.cut(0, xcut, layers=slab_layers):
        if yy > y1:
            V.dot(yy - W, z, b["dia"], BAR_LAYER[b["layer"]])
    V.dim((0, D - t), (0, D), 7); V.dim((0, G["z_t1"] - G["s3leg"]), (0, G["z_t1"]), 15, f"{G['s3leg'] * 1000:.0f}")
    V.dim((-BR.WIDTH, D + zk), (-BR.EDGE_GAP, D + zk), 7, "450"); V.dim((-BR.EDGE_GAP, D + zk), (0, D + zk), 7, "100")
    V.dim((-0.655, G["z_t1"] + inp.slab_bar_mm / 2000), (-0.655, D), -3, f"cover {inp.slab_cover_mm:.0f}")
    for m_, a_, z_, l_ in (("S3", -0.27, G["z_t1"], "RB-SLAB-TOP"), ("S1", -0.50, G["z_b1"], "RB-SLAB-BOT")):
        sh.callout([V(a_, z_)], V(a_, 0)[0] + 6, V(0, D - t / 2)[1], m_, "", l_) if m_ == "S3" else sh.callout([V(a_ - 0.15, z_)], V(a_ - 0.15, 0)[0] + 6, V(0, D - t / 2)[1], m_, "", l_)
    vt(sh, "edge", V(-0.42, 0)[0], V(0, zb(y1))[1] - 14, "DECK EDGE, SECTION", sd)
    # slab over the inner girder
    half = min(0.75, inp.girder_spacing / 2 - 0.05)
    so = max(fit(2 * half, 300), 5)
    zc = D - t - hc - 0.14
    V = View(sh, X0 + 520, Y1 - 62 - D * 1000 / so, so)
    P = [(-half, D), (half, D), (half, D - t), (bw / 2 + hc, D - t), (bw / 2, D - t - hc), (bw / 2, zc), (-bw / 2, zc), (-bw / 2, D - t - hc), (-bw / 2 - hc, D - t), (-half, D - t)]
    V.line(P, "CONCRETE", close=True, fill=CON, stroke=False)
    V.line(P[:2], "CONCRETE", w=0.5); V.line(P[2:6], "CONCRETE", w=0.5); V.line(P[6:], "CONCRETE", w=0.5)
    for sg in (-1, 1):
        sh.break_line(V(sg * half, D - t), V(sg * half, D), 5, 2.6)
    sh.break_line(V(-bw / 2, zc), V(bw / 2, zc), 5, 2.6)
    a_, z1 = G["a_out"], G["zl1"]
    for w_ in ([a_] if not G["a_in"] else [a_, G["a_in"]]):
        V.bar([(-w_, zc), (-w_, z1), (w_, z1), (w_, zc)], inp.stirrup_bar_mm, "RB-LINK")
    V.bar([(-half, G["z_b1"]), (half, G["z_b1"])], inp.slab_bar_mm, "RB-SLAB-BOT")
    hw = bw / 2 + 0.3 * inp.girder_spacing
    if G["x_S4"]:
        V.bar([(-min(hw, half), G["z_t1"]), (min(hw, half), G["z_t1"])], inp.slab_bar_mm, "RB-SLAB-TOP")
    pts = {}
    for (y, z), b in ctx.cut(0, xcut, girder=1):
        if abs(y - ys[1]) < half and z > zc and not b["layer"].startswith("Cross"):
            V.dot(y - ys[1], z, b["dia"], BAR_LAYER[b["layer"]]); pts.setdefault(b["base"], []).append((y - ys[1], z))
    up, dn = V(0, D)[1] + 11, V(0, D - t)[1] - 16
    if G["x_S4"]:
        sh.callout([V(-half * 0.55, G["z_t1"])], V(-half * 0.62, 0)[0], up, "S4", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S4')}, {2 * hw * 1000:.0f} wide", "RB-SLAB-TOP")
    if pts.get(ctx.M["top"]):
        sh.callout([V(*p) for p in sorted(pts[ctx.M["top"]])], V(-0.06, 0)[0], up, ctx.M["top"], "hangers", "RB-SIDE")
    if pts.get("S5"):
        sh.callout([V(*max(pts["S5"]))], V(half * 0.66, 0)[0], up, "S5", f"Ø10 @ {ctx.sp('S5')}", "RB-SLAB-TOP")
    sh.callout([V(-half * 0.8, G["z_b1"])], V(-half * 0.92, 0)[0], dn, "S1", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S1')}", "RB-SLAB-BOT")
    if pts.get("S2"):
        sh.callout([V(*max(pts["S2"]))], V(half * 0.62, 0)[0], dn, "S2", f"Ø10 @ {ctx.sp('S2')}", "RB-SLAB-BOT")
    sh.callout([V(a_, D - t - hc * 0.6)], V(bw / 2, 0)[0] + 14, V(0, zc)[1] + 2, ctx.M["outer"], "links", "RB-LINK")
    V.dim((half, D - t), (half, D), 9)
    V.dim((-half + 0.14, G["z_t1"] + inp.slab_bar_mm / 2000), (-half + 0.14, D), -2, f"cover {inp.slab_cover_mm:.0f}")
    V.dim((-bw / 2, zc), (bw / 2, zc), -9)
    if hc:
        V.dim((-bw / 2 - hc, D - t - hc), (-bw / 2 - hc, D - t), -4)
    vt(sh, "over", V(0, 0)[0], V(0, zc)[1] - 22, "SLAB OVER INNER GIRDER MG2, SECTION", so)
    bars_3d(ctx, sh, "r_edge", (X0, 46, X0 + 349, 338))
    bars_3d(ctx, sh, "r_over", (X0 + 353, 46, 723, 338))
    x, y = 729, Y1 - 12
    sh.text(x, y, "FIXING NOTES", 3.5, bold=True); y -= 8
    chair = (G["z_t2"] - 0.005 - G["z_b2"] - 0.005) * 1000
    for i, n in enumerate(["Each 3D view stands below the section of the same part.",
                           "Both deck edges are alike.",
                           "S3 hooks down at the deck edge. Keep the full cover at the edge face.",
                           "S5 bars lie below S3 and S4. S2 bars lie on S1.",
                           f"Keep the top steel up on chairs {chair:.0f} mm high.",
                           "The top of the girder links and the hanger bars lie inside the slab. Fix the girder cage before the slab steel.",
                           "Barrier bars K1, K2 and K3 must be tied in before the slab is cast."], 1):
        y = sh.para(x, y, n, X1 - x - 3, 2.6, bullet=f"{i}.") - 2
    key_view(ctx, sh, KX, KY, KW, KH, {"slab"}, "Orange: deck slab. 2, 4: parts shown in 3D", zones=[("2", ctx.zones["r_edge"]), ("4", ctx.zones["r_over"])])
    return sh


def sheet_cross(ctx, no):
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, SHEETS[no - 1][1])
    D, t, bw, ys, Dc, cgw = G["D"], G["t"], G["bw"], G["ys"], G["Dc"], G["cgw"]
    w = ys[-1] - ys[0] + bw
    sc = fit(w + 0.6, 480)
    zs = D - Dc
    yb0 = Y1 - 34 - D * 1000 / sc
    V = View(sh, X0 + 30 + (w / 2 + 0.3) * 1000 / sc, yb0, sc)
    a, b = ys[0] - bw / 2, ys[-1] + bw / 2
    V.box(a, zs, b, D, "CONCRETE", fill=CON, w=0.5)
    for y in ys:
        V.box(y - bw / 2, 0, y + bw / 2, D, "CONCRETE", fill=GREY, w=0.35)
        V.line([(y, -0.1), (y, D + 0.1)], "CENTRE")
    for p, q in ((a - 0.3, a), (b, b + 0.3)):                # deck slab carries on both sides
        V.box(p, D - t, q, D, "CONCRETE", fill=CON, stroke=False)
    V.line([(a - 0.3, D), (b + 0.3, D)], "CONCRETE", w=0.5)
    V.line([(a - 0.3, D - t), (a, D - t)], "CONCRETE", w=0.5); V.line([(b, D - t), (b + 0.3, D - t)], "CONCRETE", w=0.5)
    V.line([(a, D - t), (b, D - t)], "HIDDEN")
    for q in (a - 0.3, b + 0.3):
        sh.break_line(V(q, D - t), V(q, D), 4, 2)
    x0 = G["cg"][min(1, len(G["cg"]) - 1)]
    for m in ("C1", "C2"):
        bs = [q for q in ctx.bars if q["base"] == m and abs(q["pts"][0][0] - x0) < cgw]
        seen = set()
        for q in bs:
            p = [(r[1], r[2]) for r in q["pts"]]
            if tuple(p) not in seen:
                seen.add(tuple(p)); V.bar(p, inp.cross_girder_bar_mm, "RB-CROSS")
    for y in G["y_cl"]:
        V.bar([(y, G["zcl"][0]), (y, G["zcl"][1])], 10, "RB-LINK")
    for y0 in ys:
        for r, n in enumerate(G["rows"]):
            for q in range(n):
                V.dot(y0 + G["ycol"][r][q], G["zrow"][r], inp.girder_bar_mm, "RB-MAIN")
        for z in G["zside"]:
            for sg in (-1, 1):
                V.dot(y0 + sg * (bw / 2 - G["cov"] - G["pv"] - ctx.d["side"]["dia"] / 2000), z, ctx.d["side"]["dia"], "RB-SIDE")
    for p, q in zip(ys[:-1], ys[1:]):
        seg = [y for y in G["y_cl"] if p < y < q]
        ch = [(p + bw / 2, seg[0])] + [(seg[0], seg[-1])] + [(seg[-1], q - bw / 2)] if seg else []
        for i, (u, v) in enumerate(ch):
            V.dim((u, zs), (v, zs), -8, f"{len(seg) - 1} x {(seg[1] - seg[0]) * 1000:.0f}" if i == 1 and len(seg) > 1 else None)
        V.dim((p, 0), (q, 0), -17)
    V.dim((a, 0), (b, 0), -25)
    V.dim((a - 0.3, zs), (a - 0.3, D), -9); V.dim((b + 0.3, D - t), (b + 0.3, D), 8)
    ty = V(0, D)[1] + 14
    n = ctx.res["cross"]["nbar"]
    d = f"{inp.cross_girder_bar_mm:.0f}"
    mid = (ys[0] + ys[1]) / 2
    sh.callout([V(mid, G["z_c2"])], V(mid, 0)[0], ty, "C2", f"{n}-Ø{d} top", "RB-CROSS")
    sh.callout([V(mid + 0.35, G["z_c1"])], V(mid + 0.1, 0)[0], V(0, D * 0.42)[1], "C1", f"{n}-Ø{d} bottom", "RB-CROSS")
    if G["y_cl"]:
        yl = G["y_cl"][-2]
        sh.callout([V(yl, D * 0.55)], V(yl, 0)[0] - 12, ty, "C3", f"Ø10 links @ {ctx.sp('C3')}, {len(G['y_cl'])} per cross girder", "RB-LINK")
    p, q = V(mid - 0.45, 0), V(mid - 0.45, D)                # seen in the direction of +y, to the right here
    sh.section_line((p[0], p[1] - 33), (q[0], q[1] + 5), (1, 0), VIEWS["cgsec"], tail=4)
    zj = G["zrow"][0] + G["ph"] / 2 + 0.008
    p, q = V(ys[0] - bw / 2 - 0.05, zj), V(ys[0] + bw / 2 + 0.25, zj)
    sh.section_line((p[0] - 9, p[1]), (q[0] + 2, q[1]), (0, -1), VIEWS["junc"], tail=4)
    z = ctx.zones["r_junc"]; p, q = V(z[2], -0.02), V(z[3], D + 0.06)
    sh.detail_box(p[0], p[1], q[0], q[1], p[0] + 3, ty + 1, VIEWS["r_junc"])
    vt(sh, "cg", V(0, 0)[0], V(0, 0)[1] - 44, f"CROSS GIRDER SECTION-ELEVATION, CG2 ({len(G['cg'])} lines, all alike)", sc)
    # section B-B
    s2 = 10 if Dc <= 1.75 else 12.5
    V = View(sh, X0 + 660, Y1 - 24 - D * 1000 / s2, s2)
    hs = 0.55
    V.line([(-hs, D), (hs, D), (hs, D - t), (cgw / 2, D - t), (cgw / 2, zs), (-cgw / 2, zs), (-cgw / 2, D - t), (-hs, D - t)], "CONCRETE", close=True, fill=CON, stroke=False)
    V.line([(-hs, D), (hs, D)], "CONCRETE", w=0.5); V.line([(hs, D - t), (cgw / 2, D - t), (cgw / 2, zs), (-cgw / 2, zs), (-cgw / 2, D - t), (-hs, D - t)], "CONCRETE", w=0.5)
    for sg in (-1, 1):
        sh.break_line(V(sg * hs, D - t), V(sg * hs, D), 4, 2)
    a_ = cgw / 2 - 0.045; h0, h1 = G["zcl"]; dl = 0.1 / math.sqrt(2)
    V.bar([(-a_ + dl, h1 - dl), (-a_, h1), (-a_, h0), (a_, h0), (a_, h1), (-a_, h1), (-a_ + dl + 0.012, h1 - dl + 0.012)], 10, "RB-LINK")
    for dx in G["cg_dx"]:
        V.dot(dx, G["z_c1"], inp.cross_girder_bar_mm, "RB-CROSS"); V.dot(dx, G["z_c2"], inp.cross_girder_bar_mm, "RB-CROSS")
    xr = V(cgw / 2, 0)[0]
    sh.callout([V(max(G["cg_dx"]), G["z_c1"])], xr + 14, V(0, G["z_c1"])[1] + 6, "C1", f"{n}-Ø{d}", "RB-CROSS")
    sh.callout([V(max(G["cg_dx"]), G["z_c2"])], xr + 14, V(0, G["z_c2"])[1] - 8, "C2", f"{n}-Ø{d}", "RB-CROSS")
    sh.callout([V(a_, D * 0.55)], xr + 14, V(0, D * 0.55)[1] + 5, "C3", f"Ø10 @ {ctx.sp('C3')}", "RB-LINK")
    V.dim((-cgw / 2, zs), (cgw / 2, zs), -7); V.dim((-hs, zs), (-hs, D), -14); V.dim((-hs, D - t), (-hs, D), -6)
    V.dim((-cgw / 2, zs), (-cgw / 2, G["z_c1"]), -8, f"{(G['z_c1'] - zs) * 1000:.0f} to C1", inside=True)
    vt(sh, "cgsec", V(0, 0)[0], V(0, zs)[1] - 18, "SECTION OF CROSS GIRDER", s2)
    V0_ = V(0, zs)[1]
    x0 = G["cg"][min(1, len(G["cg"]) - 1)]
    junction_concrete(ctx, sh, (X0 + 20, Y0 + 26, 270, 215))
    # shapes
    x = X0 + 345
    y = Y0 + 150
    sh.text(x, y + 12, "BAR SHAPES (not to scale)", 3, bold=True)
    for m, up in (("C1", 1), ("C2", -1)):
        r = ctx.base[m][0]; g = r["geom"]
        sh.mark(x + 4, y, m, "RB-CROSS")
        a0, b0 = x + 25, x + 125
        yb = y - 4 * up
        sh.line([(a0, yb + 9 * up), (a0, yb), (b0, yb), (b0, yb + 9 * up)], "RB-CROSS", w=0.8)
        sh.text((a0 + b0) / 2, yb + 3.2, f"{g['a']}", 2.4, "m"); sh.text(a0 - 2, yb + 5 * up, f"{g['legs'][0][1]}", 2.4, "r"); sh.text(b0 + 2, yb + 5 * up, f"{g['legs'][0][1]}", 2.4)
        sh.text(x + 142, y, f"Ø{r['Bar (mm)']}, {r['No.']} no., cut {r['Cutting length (m)'] * 1000:.0f}", 2.4)
        y -= 24
    if "C3" in ctx.base:
        r = ctx.base["C3"][0]; g = r["geom"]
        sh.mark(x + 4, y - 8, "C3", "RB-LINK")
        sh.line([(x + 34, y + 3), (x + 28, y + 9), (x + 28, y - 21), (x + 40, y - 21), (x + 40, y + 9), (x + 28, y + 9), (x + 36, y + 4)], "RB-LINK", w=0.7)
        sh.text(x + 34, y - 24.5, f"{g['a']}", 2.4, "m"); sh.text(x + 43, y - 6, f"{g['b']}", 2.4)
        sh.text(x + 60, y - 6, f"Ø10, {r['No.']} no., cut {r['Cutting length (m)'] * 1000:.0f}, 135° hooks {g['hook']} long", 2.4)
    x, y = X0 + 560, min(V0_ - 34, Y0 + 285)
    sh.text(x, y, "FIXING NOTES", 3.5, bold=True); y -= 8
    raised = G["z_c1"] - (zs + 0.05 + G["pc"] / 2)
    N = ["Fix the girder cage first, then thread C1 and C2 through the inner girders and turn the ends inside the outer girders.",
         "If the bent ends cannot be threaded, supply C1 and C2 in two lengths joined by couplers between girders. Do not cut or bend them on site.",
         "Move girder links by up to 20 mm along the girder to pass C1 and C2.",
         "C3 links are not placed inside the main girder width.",
         "Cast the cross girders together with the main girders and the slab, or leave a rough, clean construction joint approved by the engineer."]
    if raised > 0.001:
        N.insert(2, f"C1 is {raised * 1000:.0f} mm higher than its cover needs, so that it passes clear of the girder bars. The design has been checked for this level.")
    for i, s in enumerate(N, 1):
        y = sh.para(x, y, s, X1 - x - 4, 2.9, bullet=f"{i}.") - 2.5
    key_view(ctx, sh, KX, KY, KW, KH, {"cross"}, "Orange: cross girders. View 1 is drawn at CG2", zones=[("1", (x0 - 0.02, x0 + 0.02, a - 0.3, b + 0.3, -0.2, D + 0.3))])
    return sh


def sheet_junction(ctx, no):
    """Cross girder bars passing into the outer main girder: plan section beside the 3D view of the same place."""
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, SHEETS[no - 1][1])
    D, bw, cgw = G["D"], G["bw"], G["cgw"]
    x0 = G["cg"][min(1, len(G["cg"]) - 1)]
    # junction: plan section just above row 1, and end anchorage at outer girder
    s3 = 5
    V = View(sh, X0 + 142, Y1 - 60 - (bw / 2 + 0.22) * 250, 4)
    s3 = 4
    y0 = 0.0
    X = 0.42
    V.box(-X, -bw / 2, X, bw / 2, "CONCRETE", fill=GREY, stroke=False)
    V.line([(-X, -bw / 2), (X, -bw / 2)], "CONCRETE", w=0.5)
    V.line([(-X, bw / 2), (-cgw / 2, bw / 2), (-cgw / 2, bw / 2 + 0.22)], "CONCRETE", w=0.5)
    V.line([(X, bw / 2), (cgw / 2, bw / 2), (cgw / 2, bw / 2 + 0.22)], "CONCRETE", w=0.5)
    V.box(-cgw / 2, bw / 2, cgw / 2, bw / 2 + 0.22, "CONCRETE", fill=CON, stroke=False)
    n0 = G["rows"][0]
    for q in range(n0):
        yy = -G["avail"] / 2 + (G["avail"] * q / (n0 - 1) if n0 > 1 else G["avail"] / 2)
        V.bar([(-X, yy), (X, yy)], inp.girder_bar_mm, "RB-MAIN")
    lk = [x for x in G["xl"] if abs(x - x0) < X]
    for x in lk:
        V.bar([(x - x0, -G["a_out"]), (x - x0, G["a_out"])], 10, "RB-LINK")
    for dx in G["cg_dx"]:
        V.bar([(dx, -bw / 2 + G["cg_off"]), (dx, bw / 2 + 0.22)], inp.cross_girder_bar_mm, "RB-CROSS")
        px, py = V(dx, -bw / 2 + G["cg_off"]); sh.circle(px, py, inp.cross_girder_bar_mm / 2 / s3, "RB-CROSS", fill="#ffffff", w=0.4)
    V.dim((-X, -bw / 2), (-X, bw / 2), -10); V.dim((X, -bw / 2), (X, -bw / 2 + G["cg_off"]), 10)
    V.dim((-cgw / 2, bw / 2 + 0.22), (cgw / 2, bw / 2 + 0.22), 10)
    sh.callout([V(G["cg_dx"][-1], bw / 2 + 0.12)], V(X, 0)[0] - 30, V(0, bw / 2 + 0.16)[1], "C1", "between row 1 and row 2,\nends turned up inside the outer girder", "RB-CROSS")
    for sg in (-1, 1):
        sh.break_line(V(sg * X, -bw / 2), V(sg * X, bw / 2), 4, 2.4)
    sh.break_line(V(-cgw / 2, bw / 2 + 0.22), V(cgw / 2, bw / 2 + 0.22), 4, 2.4)
    vt(sh, "junc", V(0, 0)[0], V(0, -bw / 2)[1] - 24, "PLAN SECTION AT OUTER GIRDER, ABOVE BAR ROW 1", s3)
    sh.callout([V(-X + 0.02, -G["avail"] / 2)], V(-X, 0)[0] + 4, V(0, bw / 2 + 0.12)[1], G["rowmark"][0], f"{n0}-Ø{inp.girder_bar_mm:.0f}, row 1", "RB-MAIN")
    if lk:
        sh.callout([V(lk[-1] - x0, bw / 2 - 0.03)], V(X, 0)[0] - 30, V(0, bw / 2 + 0.06)[1], ctx.M["outer"], "links", "RB-LINK")
    notes = ["View 1 looks down on the girder just above its first bar row. View 2 shows the same junction in 3D, seen from inside the deck.",
             "Order: main girder cage, then C1 between bar rows 1 and 2, then C2, then the C3 links.",
             f"The bent ends of C1 and C2 stand inside the outer girder, {G['cg_off'] * 1000:.0f} mm from its outer face.",
             "Do not cut a girder link to pass C1 or C2. Move it by up to 20 mm along the girder.",
             "C1 and C2 run straight through the inner girders.",
             "All junctions of cross girders with the two outer girders are alike."]
    pair_page(ctx, sh, "r_junc", V(0, -bw / 2)[1] - 52, notes, "Orange: cross girders. Box: the junction shown here", {"cross"})
    return sh


def barrier_bars_2d(ctx, V, zmax=9.0, w=None):
    """Barrier bars on a section with the deck edge at y = 0 and the deck to the left (y = -u)."""
    G, D = ctx.G, ctx.G["D"]
    b = ctx.res["barrier"]
    for m, dia in (("K1", b["dia"]), ("K2", b["dia_o"]), ("K3", b["dia_f"])):
        P = []
        for p, q in zip(G["bar_paths"][m][:-1], G["bar_paths"][m][1:]):
            if p[1] >= zmax:
                break
            P.append(p) if not P else None
            f = 1.0 if q[1] <= zmax else (zmax - p[1]) / (q[1] - p[1])
            P.append((p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1])))
        V.bar([(-u, D + z) for u, z in P], dia, "RB-BARRIER")
    for u, z in G["bar_k4"] + G["bar_k5"]:
        if z < zmax - 0.01:
            V.dot(-u, D + z, b["dia_l"], "RB-BARRIER")


def sheet_barrier(ctx, no):
    """Crash barrier: section with bars, 3D view at a joint, elevation of a panel, joint and bar shapes."""
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, SHEETS[no - 1][1])
    b = ctx.res["barrier"]
    W, D, t, ys, bw = G["W"], G["D"], G["t"], G["ys"], G["bw"]
    wc, h, cv = inp.wearing_coat, b["H"], BR.cover(inp)
    # section
    sd = 5
    V = View(sh, X0 + 200, Y1 - 34 - (D + h) * 1000 / sd, sd)
    y1 = 0.88
    slope = (inp.cantilever_root_thickness - t) / max(W - ys[-1] - bw / 2, 0.01)
    zb = D - t - slope * y1
    V.line([(-y1, D), (0, D), (0, D - t), (-y1, zb)], "CONCRETE", close=True, fill=CON, stroke=False)
    V.line([(-y1, D), (0, D), (0, D - t), (-y1, zb)], "CONCRETE", w=0.5)
    V.box(-y1, D, -BR.WIDTH, D + wc, "THIN", fill="#c9c9c9")
    sh.break_line(V(-y1, zb), V(-y1, D), 5, 2.6)
    V.line([(-u, D + z) for u, z in BR.profile(inp)], "CONCRETE", close=True, fill="#f6f6f3", w=0.5)
    sb = inp.slab_bar_mm
    V.bar([(-y1, G["z_b1"]), (-G["sc"], G["z_b1"])], sb, "RB-SLAB-BOT")
    V.bar([(-G["sc"], G["z_t1"] - G["s3leg"]), (-G["sc"], G["z_t1"]), (-y1, G["z_t1"])], sb, "RB-SLAB-TOP")
    for (yy, z), q in ctx.cut(0, inp.span / 2 + 0.03, layers=("Deck slab bottom bars", "Deck slab top bars")):
        if yy > W - y1:
            V.dot(yy - W, z, q["dia"], BAR_LAYER[q["layer"]])
    barrier_bars_2d(ctx, V)
    xr = V(0, 0)[0]
    K = G["bar_paths"]
    co = lambda tg, x, y, m, ds, l="RB-BARRIER", side="r": sh.callout(tg, x, y, m, ds, l, side)
    k2 = lambda z: -BR.u_outer(inp, z, b["dia_o"], cv)
    k1 = lambda z: -BR.u_main(inp, z, b["dia"])
    co([V(k2(0.95), D + 0.95)], xr + 34, V(0, D + 1.02)[1], "K2", f"Ø{b['dia_o']} @ {b['s']:.0f}")
    out4 = [p for p in G["bar_k4"] if p[0] < 0.25][1:3]
    co([V(-u, D + z) for u, z in out4], xr + 34, V(0, D + 0.62)[1], "K4", f"Ø{b['dia_l']} @ {ctx.sp('K4')}\neach face")
    co([V(-u, D + z) for u, z in G["bar_k5"]], xr + 34, V(0, D + 0.17)[1], "K5", f"3-Ø{b['dia_l']}, below\nthe joint")
    xl = V(-0.80, 0)[0]
    co([V(k1(0.80), D + 0.80)], xl, V(0, D + 0.92)[1], "K1", f"Ø{b['dia']} @ {b['s']:.0f}", side="l")
    z3 = K["K3"][2][1] + 0.12
    co([V(-(K["K3"][2][0] - 0.7 * 0.12), D + z3)], xl, V(0, D + 0.52)[1], "K3", f"Ø{b['dia_f']} @ {b['s']:.0f}", side="l")
    co([V(-0.72, G["z_t1"])], V(-0.72, 0)[0], V(0, D + 0.24)[1], "S3", "", "RB-SLAB-TOP")
    co([V(-0.66, G["z_b1"])], V(-0.66, 0)[0] + 6, V(0, zb)[1] - 11, "S1", "", "RB-SLAB-BOT")
    zt = D + h
    V.dim((-0.325, zt), (-0.15, zt), 7, "175")
    V.dim((-BR.WIDTH, D - t), (-BR.EDGE_GAP, D - t), -20, "450"); V.dim((-BR.EDGE_GAP, D - t), (0, D - t), -20, "100")
    V.dim((0, D - t), (0, D), 7); V.dim((0, D), (0, D + wc), 7, f"{wc * 1000:.0f}"); V.dim((0, D + wc), (0, zt), 14, "1100 above the road")
    V.dim((-BR.WIDTH, D + wc), (-BR.WIDTH, D + wc + 0.10), -5, "100"); V.dim((-BR.WIDTH, D + wc + 0.10), (-BR.WIDTH, D + wc + 0.35), -5, "250"); V.dim((-BR.WIDTH, D + wc + 0.35), (-BR.WIDTH, zt), -5, "750")
    zf = K["K1"][0][1]
    V.dim((-0.02, D + zf), (-0.02, D), -7, f"{-zf * 1000:.0f}")
    vt(sh, "bsec", V(-0.42, 0)[0], V(0, zb)[1] - 33, "CRASH BARRIER, SECTION", sd)
    # 3D
    bars_3d(ctx, sh, "r_bar", (X0 + 296, 262, X1, 584))
    # elevation of one panel, seen from the road
    J = G["bar_joints"]
    i = max(1, len(J) // 2 - 1) if len(J) > 3 else 1
    ja, jb = J[i], J[i + 1]
    xa, xb = ja - 0.38, jb + 0.38
    se = fit(xb - xa, 215)
    V = View(sh, X0 + 40 - xa * 1000 / se + 0, Y0 + 62 - D * 1000 / se, se)
    zj = D + wc + BR.JOINT_ABOVE_ROAD
    V.box(xa, D - t, xb, D, "CONCRETE", fill=CON, stroke=False); V.line([(xa, D), (xb, D)], "CONCRETE", w=0.35); V.line([(xa, D - t), (xb, D - t)], "CONCRETE", w=0.5)
    V.box(xa, D, xb, zt, "CONCRETE", fill="#f6f6f3", stroke=False); V.line([(xa, zt), (xb, zt)], "CONCRETE", w=0.5)
    for z_ in (wc + BR.TOE, wc + BR.KINK):
        V.line([(xa, D + z_), (xb, D + z_)], "THIN")
    V.line([(xa, D + wc), (xb, D + wc)], "CENTRE")
    for q in (xa, xb):
        sh.break_line(V(q, D - t), V(q, zt), 4, 2.2)
    for q in (ja, jb):
        V.box(q - 0.01, zj, q + 0.01, zt, "CONCRETE", fill="#ffffff", w=0.4)
    for q in ctx.bars:
        if q["layer"] == "Crash barrier bars" and q["pts"][0][1] < 0:
            if q["geom"]["type"] == "path":
                if q["base"] == "K1" and xa < q["pts"][0][0] < xb:
                    V.bar([(q["pts"][0][0], q["pts"][1][2]), (q["pts"][0][0], q["pts"][-1][2])], q["dia"], "RB-BARRIER", 0.25)
            elif max(q["pts"][0][0], xa) < min(q["pts"][1][0], xb) and (q["pts"][0][1] + W > 0.24 or q["base"] == "K5"):
                V.bar([(max(q["pts"][0][0], xa), q["pts"][0][2]), (min(q["pts"][1][0], xb), q["pts"][0][2])], q["dia"], "RB-BARRIER", 0.2)
    V.dim((ja, zt), (jb, zt), 9, f"{(jb - ja) * 1000:.0f} PANEL ({b['n_panels']} panels each side)")
    ins = [x for x in G["bar_sets"] if ja < x < jb]
    V.dim((ins[0], D - t), (ins[-1], D - t), -8, f"{len(ins)} sets of K1, K2, K3 @ {b['s']:.0f} max" if len(ins) > 1 else None)
    V.dim((ja, D - t), (ins[0], D - t), -8); V.dim((ins[-1], D - t), (jb, D - t), -8)
    p, q = V(ja - 0.30, D - t + 0.02), V(ja + 0.30, zt + 0.04)
    z_ = ctx.zones["r_bar"]
    p, q = V(jb - 0.30, D - t - 0.03), V(jb + 0.30, zt + 0.05)
    sh.detail_box(p[0], p[1], q[0], q[1], q[0] + 10, q[1] + 4, VIEWS["r_bar"])
    p, q = V(ja - 0.22, D + 0.85), V(ja + 0.20, D + 0.85)
    sh.section_line((p[0] - 12, p[1]), (q[0] + 2, q[1]), (0, -1), VIEWS["bjoint"], tail=3)
    vt(sh, "belev", V((ja + jb) / 2, 0)[0], V(0, D - t)[1] - 25, "ELEVATION OF A PANEL, TRAFFIC FACE", se)
    # joint, cut 0.85 m above the slab, seen from above
    sj = 5
    V = View(sh, X0 + 362, Y0 + 84, sj)
    zc = 0.85
    uo, ui = BR.u_outer(inp, zc), BR.u_main(inp, zc, 0) + cv * math.hypot(1, 0.0667)
    for sg in (-1, 1):
        a_, b_ = sorted((sg * 0.01, sg * 0.30))
        V.box(a_, uo, b_, ui, "CONCRETE", fill="#f6f6f3", stroke=False)
        V.line([(sg * 0.30, uo), (sg * 0.01, uo), (sg * 0.01, ui), (sg * 0.30, ui)], "CONCRETE", w=0.5)
        sh.break_line(V(sg * 0.30, uo), V(sg * 0.30, ui), 5, 2.4)
        for u, dia in ((-k1(zc) - (b["dia"] + b["dia_l"]) / 2000 - 0.001, b["dia_l"]), (-k2(zc) + (b["dia_o"] + b["dia_l"]) / 2000 + 0.001, b["dia_l"])):
            V.bar([(sg * (0.01 + cv), u), (sg * 0.30, u)], dia, "RB-BARRIER")
    V.box(-0.01, uo, 0.01, ui, "THIN", fill="#8a8a8a")
    j0 = J[len(J) // 2]
    for x in G["bar_sets"]:
        if abs(x - j0) < 0.30:
            sn = 1 if x < inp.span / 2 else -1
            V.dot(x - j0 + sn * 0.015, -k1(zc), b["dia"], "RB-BARRIER"); V.dot(x - j0 - sn * 0.014, -k2(zc), b["dia_o"], "RB-BARRIER")
    V.dim((-0.01, ui), (0.01, ui), 14, "20")
    x_, y_ = V(0, (uo + ui) / 2)
    sh.note(x_, y_, x_ + 16, V(0, uo)[1] - 9, "Soft joint filler, sealed at the faces")
    V.dim((0.01, ui), (0.01 + cv, ui), 7, f"{cv * 1000:.0f}")
    vt(sh, "bjoint", V(0, 0)[0], V(0, uo)[1] - 25, "JOINT, SEEN FROM ABOVE", sj)
    sh.para(X0 + 306, Y0 + 178, "The joint goes from the top down to 25 mm above the road. The strip below it is cast solid along the whole bridge.", 118, 2.3)
    # bar shapes to scale
    x0, yb, sb_ = X0 + 446, Y0 + 72, 12.5
    sh.text(x0 - 4, 250, "BAR SHAPES (centre lines, scale 1:12.5)", 3, bold=True)
    for m, dx in (("K1", 30), ("K2", 112), ("K3", 178)):
        P, r = K[m], ctx.base[m][0]
        um = P[1][0]
        Q = [(x0 + dx - (u - um) * 1000 / sb_, yb + z * 1000 / sb_) for u, z in P]
        sh.line(Q, "RB-BARRIER", w=0.8)
        for k, (p, q) in enumerate(zip(Q[:-1], Q[1:])):
            xm, ym = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            sh.text(xm + (0 if k == 0 else 4), ym - 3.5 if k == 0 else ym, str(r["geom"]["seg"][k]), 2.4, "m" if k == 0 else "l")
        sh.mark(x0 + dx - 8, yb - 32, m, "RB-BARRIER")
        sh.text(x0 + dx - 2, yb - 30, f"Ø{r['Bar (mm)']}, {r['No.']} no.", 2.3); sh.text(x0 + dx - 2, yb - 34.5, f"cut {r['Cutting length (m)'] * 1000:.0f}", 2.3)
    # notes
    x, y = 729, 252
    sh.text(x, y, "FIXING NOTES", 3.2, bold=True); y -= 6.5
    for i, n in enumerate([f"Concrete M{BR.FCK:.0f} for the barrier, cover {cv * 1000:.0f}.",
                           "Tie K1 with K3 on one side of an S3 bar and K2 on the other side, before the slab is cast. Feet rest on the bottom mat.",
                           "Do not cut or bend these bars to suit the slab pour. Hold them with a template.",
                           "Roughen and clean the slab under the barrier. Cast the barrier after the slab staging is removed.",
                           "K4 stops 40 from every joint. K5 runs through.",
                           "At the abutments leave the same gap as the deck expansion joint."], 1):
        y = sh.para(x, y, n, X1 - x - 3, 2.35, bullet=f"{i}.") - 1.3
    key_view(ctx, sh, KX, KY, KW, KH, {"barrier"}, "Orange: crash barriers. 2: joint shown in 3D", zones=[("2", ctx.zones["r_bar"])])
    return sh


def junction_concrete(ctx, sh, area):
    """The concrete where a cross girder meets two main girders, seen from below."""
    G = ctx.G
    D, ys, bw = G["D"], G["ys"], G["bw"]
    cg = G["cg"][min(1, len(G["cg"]) - 1)]
    K = Iso(below=True)
    yy0, yy1 = ys[0], ys[1]
    xa, xb = cg - 1.0, cg + 1.0
    K.prism([(yy0 - bw / 2, 0), (yy0 + bw / 2, 0), (yy0 + bw / 2, D - G["t"] - G["haunch"]), (yy0 + bw / 2 + G["haunch"], D - G["t"]), (yy1 - bw / 2 - G["haunch"], D - G["t"]),
             (yy1 - bw / 2, D - G["t"] - G["haunch"]), (yy1 - bw / 2, 0), (yy1 + bw / 2, 0), (yy1 + bw / 2, D), (yy0 - bw / 2, D)], xa, xb, "#d9d8d2")
    K.box(cg - G["cgw"] / 2, cg + G["cgw"] / 2, yy0 + bw / 2, yy1 - bw / 2, D - G["Dc"], D - G["t"], "#cfcdc4")
    K.render(sh, *area)
    vt(sh, "iso_junc", area[0] + area[2] / 2 + 10, Y0 + 14, "GIRDER AND CROSS GIRDER JUNCTION FROM BELOW", "NOT TO SCALE")
    n = lambda I, p, dx, dy, s, side="r": sh.note(*I.at(p), I.at(p)[0] + dx, I.at(p)[1] + dy, s, side, bg=True)
    n(K, (xa, yy0, D * 0.45), -22, -12, "MG1", "l")
    n(K, (cg - G["cgw"] / 2, (yy0 + yy1) / 2, D - G["Dc"] * 0.7), -14, -16, "CG2", "l")
    n(K, (xa, yy0 + bw / 2 + G["haunch"] / 2, D - G["t"] - G["haunch"] / 2), -45, 14, f"Fillet {G['haunch'] * 1000:.0f} x {G['haunch'] * 1000:.0f}", "l")


def _deck_solid(ctx, iso, xa, xb, col="#d9d8d2", slab=True):
    G, inp = ctx.G, ctx.inp
    P = deck_profile(ctx)
    iso.prism(P, xa, xb, col)
    if slab:
        for sg in (-1, 1):
            pr = [(sg * (G["W"] - u), G["D"] + z) for u, z in BR.profile(inp)]
            cuts = [xa] + [v for q in G["bar_joints"][1:-1] for v in (q - 0.01, q + 0.01) if xa < v < xb] + [xb]
            for p, q in zip(cuts[::2], cuts[1::2]):
                iso.prism(pr, p, q, "#e6e5df")
        c = inp.carriageway / 2
        iso.box(xa, xb, -c, c, G["D"], G["D"] + inp.wearing_coat, "#77777a")
    for x in G["cg"]:
        if xa - 0.2 <= x <= xb + 0.2:
            for p, q in zip(G["ys"][:-1], G["ys"][1:]):
                iso.box(max(x - G["cgw"] / 2, xa), min(x + G["cgw"] / 2, xb), p + G["bw"] / 2, q - G["bw"] / 2, G["D"] - G["Dc"], G["D"] - G["t"], col)


def sheet_iso(ctx, no):
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, SHEETS[no - 1][1])
    L, e, W, D, ys, bw = G["L"], G["e"], G["W"], G["D"], G["ys"], G["bw"]
    A = Iso(); _deck_solid(ctx, A, -e, L + e)
    B = Iso(below=True); _deck_solid(ctx, B, -e, L + e)
    for I in (A, B):
        for x in (0, L):
            for y in ys:
                I.box(x - inp.bearing_length / 2, x + inp.bearing_length / 2, y - bw / 2, y + bw / 2, -0.06, 0, "#3c4a58")
    A.render(sh, X0 + 5, 310, 385, 225); B.render(sh, X0 + 415, 310, 385, 225)
    vt(sh, "iso_a", X0 + 245, 302, "ISOMETRIC FROM ABOVE", "NOT TO SCALE"); vt(sh, "iso_b", X0 + 607, 302, "ISOMETRIC FROM BELOW", "NOT TO SCALE")
    n = lambda I, p, dx, dy, s, side="r": sh.note(*I.at(p), I.at(p)[0] + dx, I.at(p)[1] + dy, s, side, bg=True)
    n(A, (L * 0.45, -W + 0.23, D + inp.edge_height), 25, -52, "Crash barrier, 1100 above the road,\nin panels with 20 mm joints")
    n(A, (L * 0.55, 0, D + inp.wearing_coat), -30, 25, f"Wearing coat {inp.wearing_coat * 1000:.0f}\non slab {G['t'] * 1000:.0f} thick", "l")
    n(A, (-e, ys[0], D * 0.35), -34, 6, f"Main girder MG1\n{bw * 1000:.0f} x {D * 1000:.0f}", "l")
    n(B, (-e, ys[0], D * 0.3), 18, -8, f"Main girders {bw * 1000:.0f} x {D * 1000:.0f}")
    cg = G["cg"][1] if len(G["cg"]) > 1 else 0
    n(B, (cg - G["cgw"] / 2, (ys[0] + ys[1]) / 2, D - G["Dc"]), -20, -34, f"Cross girder {G['cgw'] * 1000:.0f} x {G['Dc'] * 1000:.0f}", "l")
    # cut-away: first bay stepped open
    x1 = G["cg"][1] + 0.9 if len(G["cg"]) > 1 else 3
    C = Iso()
    P = deck_profile(ctx)
    C.prism(P, -e + 0.0, x1, "#d9d8d2")
    _deck_solid(ctx, C, x1, min(L + e, x1 + 2.6))
    C.render(sh, X0 + 5, Y0 + 26, 385, 205)
    vt(sh, "iso_end", X0 + 197, Y0 + 14, "END PART WITHOUT BARRIERS AND WEARING COAT", "NOT TO SCALE")
    cz = [A.at((x_, y_, z_)) for x_ in (-e, x1) for y_, z_ in ((-W, D - G["t"]), (W, D - G["t"]), (-W, D + inp.edge_height), (W, D + inp.edge_height))] + [A.at((-e, ys[0] - bw / 2, -0.06))]
    a = (min(p[0] for p in cz) - 2, min(p[1] for p in cz) - 2, max(p[0] for p in cz) + 2, max(p[1] for p in cz) + 2)
    sh.detail_box(*a, a[0] + 12, a[3] + 9, VIEWS["iso_end"])
    n(C, (x1 * 0.4, 0, D), -20, 32, "Top of structural concrete", "l")
    n(C, (x1, -W + 0.30, D + inp.edge_height * 0.5), -40, 22, "Barrier cast after the slab", "l")
    yy0, yy1 = ys[0], ys[1]
    xa, xb = cg - 1.0, cg + 1.0
    cz = [B.at((x_, y_, z_)) for x_ in (xa, xb) for y_ in (yy0 - bw / 2, yy1 + bw / 2) for z_ in (0, D)]
    a = (min(p[0] for p in cz) - 1, min(p[1] for p in cz) - 1, max(p[0] for p in cz) + 1, max(p[1] for p in cz) + 1)
    sh.detail_box(*a, a[2] + 12, a[1] - 6, VIEWS["iso_junc"])
    key_view(ctx, sh, KX, KY, KW, KH, set(), "3: end part, view 3", zones=[("3", (-e, x1, -W, W, D - G["t"], D))])
    sh.text(X0 + 420, 268, "LIST OF DRAWINGS", 3.5, bold=True)
    sh.table(X0 + 420, 262, [14, 48, 214], [["<No.", "<Part", "<What it shows"]] + [[f"<{i}", "<" + p, "<" + w] for i, ((p, _), w) in enumerate(zip(SHEETS, SHOWS), 1)], h=2.8, rh=8)
    return sh


def _iso_bars(ctx, iso, keep):
    n = 0
    try:
        from .model3d import _round_corners
    except ImportError:
        from model3d import _round_corners
    for b in ctx.bars:
        pts = keep(b)
        if pts:
            R = (DT.mandrel(b["dia"]) / 2 + b["dia"] / 2) / 1000
            q = _round_corners(pts, R) if len(pts) > 2 else pts
            iso.bar([tuple(float(v) for v in p) for p in q], b["dia"], LAYERS[BAR_LAYER[b["layer"]]][0]); n += 1
    return n


def _clip(pts, ax, lo, hi):
    """Part of a polyline with lo <= coordinate ax <= hi (single piece)."""
    out = []
    for p, q in zip(pts[:-1], pts[1:]):
        a, b = p[ax], q[ax]
        if max(a, b) < lo or min(a, b) > hi:
            continue
        f = lambda v: tuple(p[i] + (q[i] - p[i]) * ((v - a) / (b - a)) for i in range(3))
        s = p if lo <= a <= hi else f(min(max(a, lo), hi))
        t = q if lo <= b <= hi else f(min(max(b, lo), hi))
        if not out:
            out.append(s)
        out.append(t)
    return out if len(out) > 1 else None


def _pieces(pts, box):
    """Parts of a bar inside the box (x0, x1, y0, y1, z0, z1)."""
    out = []
    for p, q in zip(pts[:-1], pts[1:]):
        t0, t1 = 0.0, 1.0
        for i in range(3):
            lo, hi, d = box[2 * i], box[2 * i + 1], q[i] - p[i]
            if abs(d) < 1e-9:
                if not lo - 1e-9 <= p[i] <= hi + 1e-9:
                    t1 = -1
                continue
            a, b = sorted(((lo - p[i]) / d, (hi - p[i]) / d))
            t0, t1 = max(t0, a), min(t1, b)
        if t1 - t0 > 1e-6:
            f = lambda t: tuple(p[i] + (q[i] - p[i]) * t for i in range(3))
            a, b = f(t0), f(t1)
            if out and max(abs(u - v) for u, v in zip(out[-1][-1], a)) < 1e-6:
                out[-1].append(b)
            else:
                out.append([a, b])
    return out


def _host(ctx, iso, box, slab_y=None):
    """Transparent concrete of the deck inside the box, cut clean at its faces."""
    G = ctx.G
    x0, x1, y0, y1, z0, _ = box
    P = [(y, max(z, z0)) for y, z in deck_profile(ctx)]
    for lim, sg in ((y0, 1), (y1, -1)):                                  # clip the outline across the deck
        Q = []
        for a, b in zip(P, P[1:] + P[:1]):
            ia, ib = sg * (a[0] - lim) >= -1e-9, sg * (b[0] - lim) >= -1e-9
            if ia:
                Q.append(a)
            if ia != ib:
                f = (lim - a[0]) / (b[0] - a[0]); Q.append((lim, a[1] + f * (b[1] - a[1])))
        P = [p for i, p in enumerate(Q) if max(abs(p[0] - Q[i - 1][0]), abs(p[1] - Q[i - 1][1])) > 1e-6]
    pen = ("CONCRETE", 0.35)
    iso.prism(P, x0, x1, "#9fb2c4", alpha=0.17, pen=pen)
    if box[5] > G["D"] + 0.05:                                           # crash barrier on the edge y = -W, in panels
        inp = ctx.inp
        pr = [(-G["W"] + u, G["D"] + z) for u, z in BR.profile(inp)]
        cuts = [x0] + [v for q in G["bar_joints"][1:-1] for v in (q - 0.01, q + 0.01) if x0 < v < x1] + [x1]
        for p, q in zip(cuts[::2], cuts[1::2]):
            iso.prism(pr, p, q, "#9fb2c4", alpha=0.17, pen=pen)
        for p, q in zip(cuts[1:-1:2], cuts[2:-1:2]):
            iso.box(p, q, -G["W"] + 0.10, -G["W"] + 0.55, G["D"], G["D"] + inp.wearing_coat + 0.025, "#9fb2c4", alpha=0.17, pen=pen)
    for x in G["cg"]:
        a, b = max(x - G["cgw"] / 2, x0), min(x + G["cgw"] / 2, x1)
        if b - a > 0.02:
            for p, q in zip(G["ys"][:-1], G["ys"][1:]):
                u, v = max(p + G["bw"] / 2, y0), min(q - G["bw"] / 2, y1)
                if v - u > 0.02:
                    iso.box(a, b, u, v, max(G["D"] - G["Dc"], z0), G["D"] - G["t"], "#9fb2c4", alpha=0.17, pen=pen, caps=(True, True))
    return P


def _zigzag(sh, iso, p, q, d):
    """Break line in space from p to q, zigzag in direction d; the ends run past the concrete."""
    n = math.dist(p, q); u = [(b - a) / n for a, b in zip(p, q)]
    ex, z = 0.06, min(0.07, n / 6)
    at = lambda s, t: tuple(p[i] + u[i] * s + d[i] * t for i in range(3))
    sh.line([iso.at(v) for v in (at(-ex, 0), at(n / 2 - z / 2, 0), at(n / 2 - z / 4, z), at(n / 2 + z / 4, -z), at(n / 2 + z / 2, 0), at(n + ex, 0))], "TEXT", w=0.45, dash=())


def zones_3d(ctx):
    """The parts of the deck drawn in 3D with their bars: (x0, x1, y0, y1, z0, z1)."""
    G, inp = ctx.G, ctx.inp
    L, e, W, D, ys, bw = G["L"], G["e"], G["W"], G["D"], G["ys"], G["bw"]
    cg = G["cg"][min(1, len(G["cg"]) - 1)]
    g = 1 if len(ys) > 2 else 0
    m = min(0.30, (inp.girder_spacing - bw) / 3)
    xm = min((c for c in [L / 2 + 0.25 * k for k in range(-8, 9)]), key=lambda c: abs(c - L / 2) if all(abs(c - q) > 0.80 + G["cgw"] / 2 for q in G["cg"]) else 9)
    J = G["bar_joints"]
    xj = J[len(J) // 2]
    return {"r_bar": (xj - 0.55, xj + 0.55, -W, -W + 0.95, D - G["t"], D + inp.edge_height),
            "r_end": (-e, 1.6, ys[0] - bw / 2 - m, ys[0] + bw / 2 + m, 0, D),
            "r_edge": (xm - 0.75, xm + 0.75, -W, ys[0] + bw / 2 + 0.75, D - G["t"] - 0.45, D),
            "r_over": (xm - 0.60, xm + 0.60, ys[1] - min(0.75, inp.girder_spacing / 2 - 0.05), ys[1] + min(0.75, inp.girder_spacing / 2 - 0.05), D - G["t"] - G["haunch"] - 0.14, D),
            "r_junc": (cg - 0.65, cg + 0.65, ys[0] - bw / 2 - 0.10, ys[0] + bw / 2 + 0.95, 0, D),
            "r_mid": (xm - 0.55, xm + 0.55, ys[g] - bw / 2 - 0.55, ys[g] + bw / 2 + 0.55, 0, D)}


def bars_3d(ctx, sh, key, cell):
    """One 3D detail with its bars inside see-through concrete, in the frame cell = (x0, y0, x1, y1)."""
    inp, G, M = ctx.inp, ctx.G, ctx.M
    D, ys, bw, t, L = G["D"], G["ys"], G["bw"], G["t"], G["L"]
    cg = G["cg"][min(1, len(G["cg"]) - 1)]
    g = 1 if len(ys) > 2 else 0
    try:
        from .model3d import _round_corners, coupler_points
    except ImportError:
        from model3d import _round_corners, coupler_points
    girder = {"Girder main bars", "Girder top & side bars", "Links"}
    fd = lambda m: f"Ø{ctx.dia(m)}" + (f" @ {ctx.sp(m)}" if ctx.sp(m) else "")
    dm = f"Ø{inp.girder_bar_mm:.0f}"
    spec = {
        "r_end": dict(title="GIRDER END AT BEARING, MG1, 3D", az=52, el=24, skip=lambda b: b["layer"].startswith("Deck"),
                      where="MG1 at bearing line CG1", brk="x1", foot="Slab bars and cross girder bars not shown"),
        "r_edge": dict(title="DECK EDGE AND SLAB OVER MG1, 3D", az=38, el=32, skip=lambda b: b["layer"].startswith("Cross"), where="Deck edge beside MG1, near mid-span", brk="x0x1y1",
                       foot=f"Crash barrier above the slab: sheet {VIEWS['bsec'][1]}"),
        "r_bar": dict(title="CRASH BARRIER AT A PANEL JOINT, 3D", az=-140, el=24, skip=lambda b: b["layer"].startswith(("Cross", "Girder", "Links")), where="Deck edge at a panel joint", brk="x0x1y1",
                      foot="Seen from the road side. All bars shown"),
        "r_over": dict(title="SLAB OVER INNER GIRDER MG2, 3D", az=52, el=34, skip=lambda b: b["layer"].startswith("Cross"),
                       where="Slab over MG2, near mid-span", brk="x0x1y0y1", foot="Girder cut off below the slab"),
        "r_junc": dict(title="OUTER GIRDER MG1 WITH CROSS GIRDER CG2, 3D", az=-38, el=26, skip=lambda b: b["layer"].startswith("Deck"),
                       where="Junction of MG1 and CG2", brk="x0x1y1", foot="Seen from inside the deck. Slab bars not shown"),
        "r_mid": dict(title=f"INNER GIRDER MG{g + 1} WITH SLAB, MID-SPAN, 3D", az=60, el=22, skip=lambda b: b["layer"].startswith("Cross"),
                      where=f"MG{g + 1} near mid-span", brk="x0x1y0y1", foot="All bars shown")}
    a, b, c, d = cell
    n = VIEWS[key][0]
    sp, box = spec[key], ctx.zones[key]
    x0, x1, y0, y1, z0, z1 = box
    sh.rect(a, b, c, d, "THIN", w=0.25)
    I = Iso(az=sp["az"], el=sp["el"])
    _host(ctx, I, box)
    seen = {}
    eps = 0.004
    clip = (x0 + eps, x1 - eps, y0 + eps, y1 - eps, z0 + eps, z1 - eps)
    for br in ctx.bars:
        if sp["skip"](br):
            continue
        if br["layer"] in girder and br["girder"] != (g if key in ("r_mid", "r_over") else 0):
            continue
        if key == "r_end" and br["layer"].startswith("Cross"):
            continue
        pts = br["pts"]
        if min(p[0] for p in pts) > x1 or max(p[0] for p in pts) < x0:
            continue
        R = (DT.mandrel(br["dia"]) / 2 + br["dia"] / 2) / 1000
        q = [tuple(float(v) for v in p) for p in (_round_corners(pts, R) if len(pts) > 2 else pts)]
        for piece in _pieces(q, clip):
            I.bar(piece, br["dia"], LAYERS[BAR_LAYER[br["layer"]]][0])
            seen.setdefault(br["base"], []).append(piece)
    if G["splice"] == "coupler":
        for p in coupler_points(G):
            if x0 < p[0] < x1 and y0 < p[1] < y1:
                I.bar([(p[0] - 0.035, p[1], p[2]), (p[0] + 0.035, p[1], p[2])], inp.girder_bar_mm * 1.6, "#222222")
    if key == "r_end":
        I.box(-inp.bearing_length / 2, inp.bearing_length / 2, ys[0] - bw / 2, ys[0] + bw / 2, -0.06, 0, "#3c4a58")
    I.render(sh, a + 78, b + 24, c - a - 150, d - b - 34, dpi=190 if c - a < 450 else 140)
    # break lines where the concrete has been cut
    zb_ = D if key == "r_bar" else z1                                      # level of the slab top
    if "x0" in sp["brk"]:
        _zigzag(sh, I, (x0 - 0.03, y0, zb_), (x0 - 0.03, y1, zb_), (1, 0, 0))
    if "x1" in sp["brk"]:
        _zigzag(sh, I, (x1 + 0.03, y0, zb_), (x1 + 0.03, y1, zb_), (1, 0, 0))
    if "y0" in sp["brk"]:
        _zigzag(sh, I, (x0, y0 - 0.03, zb_), (x1, y0 - 0.03, zb_), (0, 1, 0))
    if "y1" in sp["brk"]:
        _zigzag(sh, I, (x0, y1 + 0.03, zb_), (x1, y1 + 0.03, zb_), (0, 1, 0))
    # labels: bar marks and concrete members, in columns at the sides
    txt = {"S1": "slab bottom, across", "S2": "slab bottom, along", "S3": "top, deck edge", "S4": "top, over girder", "S5": "top, along",
           "C1": "bottom, ends up", "C2": "top, ends down", "C3": "cross girder links", M["top"]: "hanger bars", M["side"]: "side face", M["outer"]: "outer link", M["inner"]: "inner link",
           "K1": "main, traffic face", "K2": "outer face", "K3": "sloping foot", "K4": "along the panel", "K5": "below the joint"}
    lab = []
    for base, pcs in seen.items():
        isg = base in G["rowmark"]
        rows = [r for r, m in enumerate(G["rowmark"]) if m == base]
        # end of the bar nearest the viewer, best seen
        ends = [p for pc in pcs for p in (pc[0], pc[len(pc) // 2], pc[-1])]
        near = sorted(ends, key=lambda p: I._uv(p)[2])[:max(3, len(ends) // 2)]                      # the half nearest the viewer
        tgt = (I.at(min(near, key=lambda p: I._uv(p)[0])), I.at(max(near, key=lambda p: I._uv(p)[0])))
        desc = (f"{sum(G['rows'][r] for r in rows)}-{dm}\nrow " + ", ".join(str(r + 1) for r in rows)) if isg else fd(base) + "\n" + txt.get(base, "")
        lay = next(br for br in ctx.bars if br["base"] == base)
        lab.append((tgt, base, desc, "RB-LINK" if lay["geom"]["type"] == "link" else BAR_LAYER[lay["layer"]]))
    if key == "r_end" and G["leg"]:
        q = (G["xa"], ys[0] - G["avail"] / 2, G["zrow"][0] + G["leg"] * 0.8)
        lab.append(((I.at(q), I.at(q)), "G1", f"end bent up\n{G['leg'] * 1000:.0f}", "RB-MAIN"))
    lab.sort(key=lambda v: (v[0][0][0] - (a + 60)) - ((c - 56) - v[0][1][0]))          # shorter leader wins
    half = len(lab) // 2
    left, right = [(v[0][0],) + v[1:] for v in lab[:half]], [(v[0][1],) + v[1:] for v in lab[half:]]
    for col, xb, side, top, bot in ((left, a + 60, "l", d - 66, b + 28), (right, c - 56, "r", d - 14, b + 28)):
        col.sort(key=lambda v: -v[0][1])
        m = len(col)
        ys_ = [min(max(v[0][1], bot), top) for v in col]
        gap = min(17.0, (top - bot) / max(m - 1, 1))
        for _ in range(80):
            for i in range(m - 1):
                k = gap - (ys_[i] - ys_[i + 1])
                if k > 1e-6:
                    ys_[i] += k / 2; ys_[i + 1] -= k / 2
            if m:
                ys_[0] = min(ys_[0], top); ys_[-1] = max(ys_[-1], bot)
        for (tp, mk, ds, ly), yy in zip(col, ys_):
            sh.callout([tp], xb, yy, mk, ds, ly, side)
    tags = {"r_end": [((0.9, y0, D - t / 2), "SLAB (cut back)"), ((0.8, ys[0] - bw / 2, D * 0.45), "MG1")],
            "r_edge": [((x0, ys[0], z0 + 0.12), "MG1"), ((x0, -G["W"] + 0.45, D - t / 2), f"SLAB {t * 1000:.0f}")],
            "r_junc": [((x0 + 0.25, ys[0] + bw / 2, D * 0.55), "MG1"), ((cg - G["cgw"] / 2, y1 - 0.12, D * 0.45), "CG2")],
            "r_over": [((x0, ys[1], z0 + 0.10), "MG2"), ((x0, y0 + 0.2, D - t / 2), f"SLAB {t * 1000:.0f}")],
            "r_bar": [((x1, -G["W"] + 0.25, D + 0.95), "PANEL"), ((x1, -G["W"] + 0.78, D - t / 2), f"SLAB {t * 1000:.0f}")],
            "r_mid": [((x0, ys[g], D * 0.42), f"MG{g + 1}"), ((x0, y1 - 0.25, D - t / 2), "SLAB")]}[key]
    from_w = lambda s_: 1.9 * len(s_) + 3
    for p, s_ in tags:
        px, py = I.at(p); wd = from_w(s_)
        sh.rect(px - wd / 2, py - 2.2, px + wd / 2, py + 2.2, "THIN", fill="#ffffff", w=0.2); sh.text(px, py, s_, 2.4, "m", bold=True)
    z = (x0, x1, y0, y1, z0, z1)
    key_view(ctx, sh, a, d - 52, 74, 52, set(), "", zones=[(n, z)], title=False)
    sh.text(a + 2, d - 55.5, "WHERE: " + sp["where"], 2.1, bold=True)
    vt(sh, key, (a + c) / 2, b + 13, sp["title"], "NOT TO SCALE")
    sh.text(c - 3, b + 4, sp["foot"], 2.2, "r")


def draw_shape(sh, x0, y0, w, h, g, lay):
    """Bar shape sketch in a cell (not to scale)."""
    cy = y0 + h / 2
    if g["type"] == "link":
        a, b = x0 + w * 0.36, x0 + w * 0.48
        yb, yt = y0 + 3.6, y0 + h - 1.3
        sh.line([(a + 3, yt - 3), (a, yt), (a, yb), (b, yb), (b, yt), (a, yt), (a + 3.8, yt - 2.4)], lay, w=0.5)
        sh.text((a + b) / 2, yb - 1.8, str(g["a"]), 1.9, "m"); sh.text(b + 1.5, (yb + yt) / 2 - 1, str(g["b"]), 1.9); sh.text(b + 13, (yb + yt) / 2 - 1, f"hooks {g['hook']}", 1.7)
        return
    if g["type"] == "path":                                 # turned on its side: the upright part runs across the cell
        Q = [(z, u) for u, z in g["pts"]]
        x_, y_ = [q[0] for q in Q], [q[1] for q in Q]
        P = [(x0 + 14 + (p - min(x_)) / (max(x_) - min(x_)) * (w - 24), y0 + 4 + (max(y_) - q) / (max(y_) - min(y_)) * (h - 8)) for p, q in Q]
        sh.line(P, lay, w=0.6)
        for i, (p, q) in enumerate(zip(P[:-1], P[1:])):
            xm, ym = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            sh.text(xm - 1.5 if i == 0 else xm, ym if i == 0 else ym + 2.2, str(g["seg"][i]), 1.8, "r" if i == 0 else "m")
        return
    a, b = x0 + 12, x0 + w - 12
    L, R = g["legs"]
    s = 1 if (L or R or ["up"])[0] == "up" else -1
    yb = cy - (2.6 * s if L or R else 0.8)
    P = [(a, yb), (b, yb)]
    if L:
        P = [(a, yb + 5 * s)] + P; sh.text(a - 1.2, yb + 3 * s, str(L[1]), 1.9, "r")
    if R:
        P = P + [(b, yb + 5 * s)]; sh.text(b + 1.2, yb + 3 * s, str(R[1]), 1.9)
    sh.line(P, lay, w=0.6)
    sh.text((a + b) / 2, yb + 2.2, str(g["a"]), 1.9, "m")


def sheet_bbs(ctx, no):
    sh = Sheet(no, SHEETS[no - 1][1])
    d = ctx.d
    W_ = [12, 14, 58, 14, 68, 20, 16, 24, 18, 26, 24, 24]
    head = ["Sl. No.", "Mark", "<Member", "Bar Ø", "Shape (mm, not to scale)", "Spacing", "No.", "Cut length", "Lap", "Total length (m)", "Mass (kg/m)", "Weight (kg)"]
    n = len(d["schedule"]); k = len(d["sections"])
    x, y = X0, Y1 - 12
    sh.text(x, y + 6, "BAR BENDING SCHEDULE, WHOLE SUPERSTRUCTURE (dimensions in mm)", 4, bold=True)
    rh = min(19.0, (y - Y0 - 8 - 8 - k * 13 - 8) / n)
    y = sh.table(x, y, W_, [head], 2.2, 8)
    lay = {b["mark"]: "RB-LINK" if b["geom"]["type"] == "link" else BAR_LAYER[b["layer"]] for b in ctx.bars}
    tw = sum(W_)
    for sec in d["sections"]:
        sh.rect(x, y - 6.5, x + tw, y, "THIN", fill="#cfd9e6"); sh.text(x + 2, y - 3.25, f"{sec['name'].upper()}  ({len(sec['rows'])} bar marks)", 2.6, bold=True); y -= 6.5
        for r in sec["rows"]:
            vals = [r["Sl. No."], r["Mark"], "<" + r["Member"], r["Bar (mm)"], "", r["Spacing (mm)"] or "–", r["No."], f"{r['Cutting length (m)'] * 1000:.0f}",
                    r["Lap (mm)"] or "–", f"{r['Total length (m)']:.1f}", f"{r['Unit mass (kg/m)']:.3f}", f"{r['Weight (kg)']:.1f}"]
            sh.table(x, y, W_, [vals], 2.2, rh, head=False)
            sl = lay[r["Mark"]]
            draw_shape(sh, x + sum(W_[:4]), y - rh, W_[4], rh, r["geom"], sl)
            y -= rh
        sh.rect(x, y - 6.5, x + tw, y, "THIN", fill="#eef2f7"); sh.text(x + 28, y - 3.25, f"Subtotal, {sec['name'].lower()}", 2.4, bold=True)
        sh.text(x + tw - 12, y - 3.25, f"{sec['kg']:.1f}", 2.4, "m", bold=True); y -= 6.5
    sh.rect(x, y - 8, x + tw, y, "THIN", fill="#cfd9e6"); sh.text(x + 28, y - 4, "TOTAL REINFORCEMENT", 2.8, bold=True); sh.text(x + tw - 12, y - 4, f"{d['total_kg']:.1f}", 2.8, "m", bold=True)
    notes_columns(ctx, sh, X0 + tw + 12)
    return sh


HOLDS = [("Bearings and pedestals", "Type, size, levels and fixing bolts; bearing zone (bursting) steel."),
         ("Jacking points", "Positions for lifting the deck to replace bearings; end cross girder check for jacking."),
         ("Expansion joints", "Joint type, recess size and anchor steel at both ends; barrier gap at the abutments."),
         ("Drainage", "Spout size, spacing and trimming steel; waterproofing."),
         ("Levels", "Crossfall, camber, long gradient and formwork levels."),
         ("Seismic restraints", "Stoppers and holding-down devices, if the zone needs them."),
         ("Construction sequence", "Staging design, pour sequence, construction joints, stripping time."),
         ("Substructure", "Piers, abutments and foundations are not part of this set.")]


def notes_columns(ctx, sh, xl):
    """Quantities, general notes, hold list and standard details, in two columns from xl to the frame."""
    inp, G, d = ctx.inp, ctx.G, ctx.d
    w = (X1 - xl - 14) / 2
    head = lambda x, y, s, layer="TEXT": sh.text(x, y, s, 3, bold=True, layer=layer)
    x, y = xl, Y1 - 6
    head(x, y, "HOLD LIST: engineer to close before construction", "HOLD"); y -= 4
    y = sh.table(x, y, [8, 47, w - 55], [["No.", "<Item", "<What is missing"]] + [[i, "<" + a, "<" + b] for i, (a, b) in enumerate(HOLDS, 1)], 2.1, 6.2) - 9
    head(x, y, "GENERAL NOTES"); y -= 6
    N = ["All dimensions are in mm unless noted. Work to written dimensions.",
         "These drawings cover the reinforced concrete superstructure only.",
         f"Concrete M{inp.fck:.0f}, crash barriers M{BR.FCK:.0f}. Reinforcement Fe {inp.fyk:.0f} deformed bars to IS 1786:2008, tested before use.",
         f"Clear cover: girders {inp.girder_clear_cover_mm:.0f} to links, slab {inp.slab_cover_mm:.0f} top and bottom, crash barrier {BR.cover(inp) * 1000:.0f}, bar ends 50 (IRC 112 Table 14.2).",
         "Bend bars cold and slowly round the mandrels in the table. Do not rebend or straighten bars on site.",
         "Laps and couplers only where shown. Any other splice needs the engineer's approval.",
         "Tie every crossing at the edges and at least alternate crossings elsewhere, wire ends turned inwards.",
         "Placing tolerances, cover blocks and inspection: MoRTH Specifications (5th revision) Section 1600.",
         f"The gaps at the bottom of the girders are {ctx.res['girders']['gap']:.0f} mm: use a 25 mm needle vibrator and form vibrators.",
         "The engineer inspects and signs for steel, cover and embedded items before every pour."]
    for i, s in enumerate(N, 1):
        y = sh.para(x, y, s, w, 2.3, bullet=f"{i}.") - 1
    y -= 6
    head(x, y, "NOTES ON THE SCHEDULE"); y -= 6
    N = ["Shape sizes are between bar centre lines at bends and link corners.",
         "Cutting lengths include the hook and bend allowances of IS 2502 and are rounded up to 25 mm.",
         f"Marks a, b are the pieces of one bar line (longest {inp.stock_length_m:g} m); alternate lines are turned end for end.",
         "Not included: chairs, spacers, binding wire, wastage and the steel on the HOLD list.",
         "Bend one trial bar of each shape and check it before bending the rest."]
    for i, s in enumerate(N, 1):
        y = sh.para(x, y, s, w, 2.3, bullet=f"{i}.") - 1
    y -= 6
    bad = [c for c in d["checks"] if not c["ok"]]
    head(x, y, "DETAILING CHECKS", "HOLD" if bad else "TEXT"); y -= 6
    plain = lambda t: t.replace("≤", "max").replace("≥", "min").replace("φ", "Ø").replace("α₁", "a1")
    if not bad:
        y = sh.para(x, y, f"All {len(d['checks'])} detailing checks of the design tool are met.", w, 2.3)
    for c in bad:
        y = sh.para(x, y, f"NOT MET: {c['Element']}, {plain(c['Check'])}: {c['demand']:.0f} against {c['capacity']:.0f} {c['unit']}", w, 2.3, bullet="!", layer="HOLD") - 1
    y -= 6
    head(x, y, "INSPECTION BEFORE CONCRETING"); y -= 4
    sh.table(x, y, [8, w - 78, 30, 40], [["No.", "<Check", "Tolerance", "Signed, date"]] + [[i, "<" + a, b, ""] for i, (a, b) in enumerate([
        ("Bar size, number and mark against the schedule", "none"), ("Cover at soffit, sides and top", "MoRTH 1600"), ("Spacing of links and slab bars", "MoRTH 1600"),
        ("Splice positions and type", "as drawn"), ("Clear gaps between girder bars", f"min {ctx.res['girders']['gap']:.0f}"),
        ("Height of top slab steel on chairs", "MoRTH 1600"), ("Barrier bars K1 to K3 tied in, embedded items", "as drawn"), ("Forms clean, tight and at level", "HOLD list")], 1)], 2.1, 6)
    # second column
    x, y = xl + w + 12, Y1 - 6
    head(x, y, "STEEL BY BAR SIZE"); y -= 4
    y = sh.table(x, y, [w * 0.25, w * 0.35, w * 0.4], [["Bar Ø", "Weight (kg)", "12 m bars, no wastage"]] +
                 [[k_, f"{v:.0f}", math.ceil(v / DT.mass(k_) / 12)] for k_, v in d["by_dia"].items()] + [["Total", f"{d['total_kg']:.0f}", ""]], 2.1, 5) - 4
    if d["couplers"]:
        sh.text(x, y, f"Couplers to IS 16172:2023 for {inp.girder_bar_mm:.0f} mm bars: {d['couplers']} no.", 2.4, bold=True); y -= 4
    y -= 7
    head(x, y, "LAP AND ANCHORAGE LENGTHS (IRC 112 Cl. 15.2)"); y -= 4
    rows = [["<Bars", "Ø", "Bond", "Anchorage", "Lap"]]
    for a in d["anchorage"]:
        if a["Bar"].startswith("Cross"):
            continue                                                      # these bars are not lapped
        cp = a["Bar"] == "Girder bottom bars" and G["splice"] == "coupler" and d["couplers"]
        rows.append(["<" + a["Bar"], f"{a['φ (mm)']:.0f}", "good" if a["Bond"].startswith("fav") else "poor, x 1.43", f"{a['l_b,net (mm)']:.0f}",
                     "coupler" if cp else f"{a['Lap l_s (mm)']:.0f}"])
    rows.append(["<Slab long bars S2, S5", "10", "good", "–", f"{G['ls_10'] * 1000:.0f}"])
    y = sh.table(x, y, [w * 0.34, w * 0.1, w * 0.2, w * 0.18, w * 0.18], rows, 2.1, 5.2) - 9
    head(x, y, "MANDRELS AND BENDS (IRC 112 Table 15.2, IS 2502)"); y -= 4
    ds = sorted({r["Bar (mm)"] for r in d["schedule"]})
    y = sh.table(x, y, [w * 0.2, w * 0.26, w * 0.27, w * 0.27], [["Bar Ø", "Mandrel Ø", "Hook allowance", "Bend allowance"]] +
                 [[q, f"{DT.mandrel(q):.0f}", f"{DT.allowances(q)[0]:.0f}", f"{DT.allowances(q)[1]:.0f}"] for q in ds], 2.1, 5.2) - 22
    sh.line([(x + 34, y - 6), (x + 22, y + 6), (x + 22, y - 30)], "RB-LINK", w=1.6); sh.line([(x + 22, y + 6), (x + 80, y + 6), (x + 80, y - 30)], "RB-LINK", w=1.6)
    sh.line([(x + 39, y - 3), (x + 28, y + 8), (x + 80, y + 8)], "RB-LINK", w=1.6)
    sh.circle(x + 27, y + 1.5, 2.2, "RB-SIDE", fill=LAYERS["RB-SIDE"][0])
    sh.note(x + 34, y - 6, x + 44, y - 16, f"135° hook, {G['hook'] * 1000:.0f} long\n(10 x link Ø, min 75)")
    sh.note(x + 27, y + 1.5, x + 90, y - 4, "Bar in every\nlink corner")
    sh.view_title(x + 51, y - 38, "STANDARD LINK HOOK", "NOT TO SCALE")
    y -= 58
    head(x, y, "STAGGERED LAPS (slab, hanger and side-face bars)"); y -= 17
    for i in range(4):
        yy = y - 6 * i; c = 65 if i % 2 == 0 else 145
        sh.line([(x, yy), (x + c + 14, yy)], "RB-SLAB-BOT", w=0.7); sh.line([(x + c - 14, yy + 1.4), (x + w - 5, yy + 1.4)], "RB-SLAB-BOT", w=0.7)
    sh.dim((x + 51, y + 1), (x + 79, y + 1), 5, "lap"); sh.dim((x + 65, y - 18), (x + 145, y - 18), -8, "min 1.3 x lap")
    y -= 40
    if G["splice"] == "coupler" and d["couplers"]:
        head(x, y, "STAGGERED COUPLERS (girder main bars)"); y -= 8
        for i in range(4):
            yy = y - 6 * i; c = 65 if i % 2 == 0 else 150
            sh.line([(x, yy), (x + w - 5, yy)], "RB-MAIN", w=1.0); sh.rect(x + c - 7, yy - 1.6, x + c + 7, yy + 1.6, "TEXT", fill="#222222")
        y -= 26
        sp = next(s for s in G["seps"].values() if s["type"] == "coupler")
        y = sh.para(x, y, f"Alternate bars only, {sp['sep']:.1f} m or more apart. Coupler tests and fitting to IS 16172:2023 and the maker's instructions. "
                          f"Outside diameter not more than {1.6 * inp.girder_bar_mm:.0f} mm, or the gaps must be checked again.", w, 2.3)
        y -= 5
    head(x, y, "COLOURS"); y -= 6
    for i, (n, l) in enumerate((("Girder main bars", "RB-MAIN"), ("Links", "RB-LINK"), ("Hanger and side-face bars", "RB-SIDE"), ("Slab bottom bars", "RB-SLAB-BOT"), ("Slab top bars", "RB-SLAB-TOP"), ("Cross girder bars", "RB-CROSS"), ("Crash barrier bars", "RB-BARRIER"))):
        xx, yy = x + (i % 2) * 85, y - 6 * (i // 2)
        sh.line([(xx, yy), (xx + 14, yy)], l, w=1.0); sh.text(xx + 17, yy, n, 2.3)


def make_sheets(inp, res, failed=0):
    """All shop drawings, in order. failed: number of design checks not met (stamped on every sheet)."""
    ctx = Ctx(inp, res)
    ctx.status = STATUS_FAIL if failed or any(not c["ok"] for c in ctx.d["checks"]) else STATUS
    if not res.get("barrier"):
        raise ValueError("The crash barrier could not be designed: the cantilever slab is too thin at the girder. Increase its thickness.")
    if not ctx.G["xl"]:
        raise ValueError("The girder web fails in shear, so there are no links to draw. Use a wider web, a deeper girder or stronger concrete.")
    fns = [sheet_ga, sheet_iso, sheet_slab, sheet_slab_details, sheet_girder, sheet_girder_sections, sheet_girder_end,
           sheet_cross, sheet_junction, sheet_barrier, sheet_bbs]
    out = [f(ctx, i) for i, f in enumerate(fns, 1)]
    for sh in out:
        frame(sh, ctx, len(out))
    return out
