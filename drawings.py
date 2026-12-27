"""Shop drawings of the superstructure, A1 landscape, made from the bar layout (rebar_layout.py).

make_sheets(inp, res) returns the list of drafting.Sheet; use drafting.to_pdf / to_svg / to_dxf to write them.
"""
import datetime
import math

try:
    from . import detailing as DT
    from .drafting import BAR_LAYER, LAYERS, Iso, Sheet, View, wrap
except ImportError:
    import detailing as DT
    from drafting import BAR_LAYER, LAYERS, Iso, Sheet, View, wrap

SCALES = (4, 5, 10, 12.5, 15, 20, 25, 30, 40, 50, 60, 75, 100, 125, 150)
CON, GREY = "#efefec", "#d9d9d4"
STATUS = "FOR REVIEW - NOT FOR CONSTRUCTION UNTIL CHECKED AND SIGNED"
STATUS_FAIL = "DESIGN CHECKS NOT MET - DO NOT BUILD FROM THIS DRAWING"
X0, X1, Y0, Y1 = 20.0, 831.0, 48.0, 584.0               # drawing area inside the frame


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
                           "Design: IRC 112:2020, IRC 6:2017", "Bending: IS 2502; site work: MoRTH Sec. 1600"]):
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
    lab(xs[5] + 34, 22.5, "REV"); sh.text(xs[5] + 36, 15.5, "P1", 3.2, bold=True)
    lab(xs[5] + 56, 22.5, "DATE"); sh.text(xs[5] + 58, 15.5, datetime.date.today().strftime("%d-%m-%Y"), 2.5, bold=True)


def deck_profile(ctx):
    """Outline of the deck cross-section (y, z), without kerbs."""
    G, inp = ctx.G, ctx.inp
    D, t, bw, W, hc, ys, t0 = G["D"], G["t"], G["bw"], G["W"], G["haunch"], G["ys"], inp.cantilever_root_thickness
    P = [(-W, D), (W, D), (W, D - t), (ys[-1] + bw / 2, D - t0)]
    for i in range(len(ys) - 1, -1, -1):
        y = ys[i]
        P += [(y + bw / 2, 0), (y - bw / 2, 0)]
        if i:
            P += [(y - bw / 2, D - t - hc), (y - bw / 2 - hc, D - t), (ys[i - 1] + bw / 2 + hc, D - t), (ys[i - 1] + bw / 2, D - t - hc)]
    return P + [(ys[0] - bw / 2, D - t0), (-W, D - t)]


def kerbs(ctx, V, fill=CON):
    G, inp = ctx.G, ctx.inp
    for sg in (-1, 1):
        a, b = sorted((sg * G["W"], sg * (G["W"] - inp.kerb_width)))
        V.box(a, G["D"], b, G["D"] + inp.kerb_depth, "CONCRETE", fill=fill)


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


def sect_mark(V, x, z0, z1, name):
    for z, d in ((z1, 1), (z0, -1)):
        px, py = V(x, z)
        V.sh.line([(px, py + d * 2), (px, py + d * 9)], "TEXT", w=0.6)
        V.sh.line([(px, py + d * 9), (px + 4, py + d * 9)], "TEXT", w=0.6)
        V.sh.text(px + 6.5, py + d * 9, name, 3.5, "m", bold=True)


# ------------------------------------------------------------------ sheets --
def sheet_ga(ctx, no):
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, "General arrangement: plan, long section and cross-section")
    L, e, W, D, ys, bw, t = G["L"], G["e"], G["W"], G["D"], G["ys"], G["bw"], G["t"]
    sc = max(fit(L + 2 * e, 420), fit(2 * W, 275))
    ox = X0 + 32 + e * 1000 / sc
    hp2 = W * 1000 / sc
    yp = Y1 - 34 - hp2
    bub = []
    # plan
    V = View(sh, ox, yp, sc)
    V.box(-e, -W, L + e, W, "CONCRETE", fill="#fafaf8")
    for sg in (-1, 1):
        V.line([(-e, sg * (W - inp.kerb_width)), (L + e, sg * (W - inp.kerb_width))], "CONCRETE", w=0.25)
        x, y = V(L * 0.36, sg * (W - inp.kerb_width / 2)); sh.text(x, y, f"KERB {inp.kerb_width * 1000:.0f} WIDE", 2.3, "m")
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
    lv = [-W, -W + inp.kerb_width, W - inp.kerb_width, W]
    for p, q in zip(lv[:-1], lv[1:]):
        V.dim((-e, p), (-e, q), -9)
    V.dim((-e, -W), (-e, W), -18)
    gl = [-W] + ys + [W]
    for p, q in zip(gl[:-1], gl[1:]):
        V.dim((L + e, p), (L + e, q), 22)
    sh.text(*V(L * 0.625, (ys[0] + ys[1]) / 2), "CARRIAGEWAY", 3, "m")
    for px, py, nm in bub:
        sh.circle(px, py, 4, "TEXT", w=0.25, fill="#ffffff"); sh.text(px, py, nm, 2, "m", bold=True)
    sh.view_title(V(L / 2, 0)[0], V(0, -W)[1] - 9, "PLAN OF DECK (girders below shown dashed)", sc)
    # long section
    h_plan = 2 * W * 1000 / sc
    zy = yp - h_plan / 2 - 9 - 34 - (D + inp.kerb_depth) * 1000 / sc
    V = View(sh, ox, zy, sc)
    V.box(-e, 0, L + e, D, "CONCRETE", fill=CON)
    V.box(-e, D, L + e, D + inp.kerb_depth, "CONCRETE", fill="#fafaf8", w=0.25)
    V.line([(-e, D - t), (L + e, D - t)], "HIDDEN")
    for x in G["cg"]:
        V.box(x - G["cgw"] / 2, D - G["Dc"], x + G["cgw"] / 2, D - t, "HIDDEN", fill=GREY)
    for x in (0, L):
        V.box(x - bl / 2, -0.06, x + bl / 2, 0, "CONCRETE", fill="#2f3a45")
        V.line([(x, -0.4), (x, D + inp.kerb_depth + 0.3)], "CENTRE")
    V.dim((-e, -0.06), (0, -0.06), -14); V.dim((0, -0.06), (L, -0.06), -14, f"{L * 1000:.0f} c/c OF BEARINGS"); V.dim((L, -0.06), (L + e, -0.06), -14)
    V.dim((-e, 0), (-e, D), -8); V.dim((L + e, D), (L + e, D + inp.kerb_depth), 7); V.dim((L + e, D - t), (L + e, D), 15); V.dim((L + e, 0), (L + e, D), 24)
    sect_mark(V, L / 2 - (G["cg"][1] - G["cg"][0]) * 0.65, 0.0, D + inp.kerb_depth, "A")
    sh.view_title(V(L / 2, 0)[0], V(0, -0.06)[1] - 26, "LONG SECTION ALONG A GIRDER", sc)
    # cross-section
    s2 = fit(2 * W, 292)
    cxx = 660
    V = View(sh, cxx, Y1 - 34 - (D + inp.kerb_depth) * 1000 / s2, s2)
    V.line(deck_profile(ctx), "CONCRETE", close=True, fill=CON, w=0.5)
    for a, b in zip(ys[:-1], ys[1:]):
        V.box(a + bw / 2, D - G["Dc"], b - bw / 2, D - t - G["haunch"], "HIDDEN", fill="#f8f8f6")
        px, py = V((a + b) / 2, D * 0.33); sh.text(px, py, "CROSS GIRDER", 2.3, "m"); sh.text(px, py - 4, "BEYOND", 2.3, "m")
    kerbs(ctx, V)
    cw = inp.carriageway / 2
    V.box(-cw, D, cw, D + inp.wearing_coat, "THIN", fill="#8a8a8a")
    for i, y in enumerate(ys):
        V.box(y - bw / 2 - 0.02, -0.06, y + bw / 2 + 0.02, 0, "CONCRETE", fill="#2f3a45")
        V.line([(y, -0.25), (y, D + 0.25)], "CENTRE")
        px, py = V(y, -0.06); sh.text(px, py - 21, f"MG{i + 1}", 2.6, "m", bold=True)
    zt = D + inp.kerb_depth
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
    sh.view_title(cxx, V(0, -0.06)[1] - 33, "SECTION A-A", s2)
    # tables
    yy = V(0, 0)[1] - 64
    vol_g = len(ys) * bw * (D - t) * (L + 2 * e) + len(ys) * 0
    vol_s = (2 * W * t + 2 * (W - ys[-1] - bw / 2) * (inp.cantilever_root_thickness - t) / 2 + (len(ys) - 1) * G["haunch"] ** 2) * (L + 2 * e)
    vol_c = len(G["cg"]) * (len(ys) - 1) * (ys[1] - ys[0] - bw) * G["cgw"] * (G["Dc"] - t)
    vol_k = 2 * inp.kerb_width * inp.kerb_depth * (L + 2 * e)
    sh.text(505, yy + 5, "MEMBER SIZES", 3, bold=True)
    y2 = sh.table(505, yy, [42, 30, 30, 30, 22], [
        ["<Member", "Width", "Depth", "Length", "No."],
        ["<Main girder MG", f"{bw * 1000:.0f}", f"{D * 1000:.0f}", f"{(L + 2 * e) * 1000:.0f}", len(ys)],
        ["<Cross girder CG", f"{G['cgw'] * 1000:.0f}", f"{G['Dc'] * 1000:.0f}", f"{(ys[1] - ys[0] - bw) * 1000:.0f} clear", f"{len(G['cg'])} lines"],
        ["<Deck slab", f"{2 * W * 1000:.0f}", f"{t * 1000:.0f}", f"{(L + 2 * e) * 1000:.0f}", 1],
        ["<Kerb", f"{inp.kerb_width * 1000:.0f}", f"{inp.kerb_depth * 1000:.0f}", f"{(L + 2 * e) * 1000:.0f}", 2]])
    sh.text(670, yy + 5, "CONCRETE QUANTITY (net, m³)", 3, bold=True)
    tot = vol_g + vol_s + vol_c + vol_k
    sh.table(670, yy, [90, 36], [["<Item", "m³"], ["<Main girders below slab", f"{vol_g:.2f}"], ["<Deck slab with fillets and cantilever taper", f"{vol_s:.2f}"],
                                 ["<Cross girders below slab", f"{vol_c:.2f}"], ["<Kerbs", f"{vol_k:.2f}"], ["<TOTAL", f"{tot:.2f}"]])
    y2 -= 14
    sh.text(505, y2, "NOTES", 3, bold=True); y2 -= 6
    for i, n in enumerate(["Read with the reinforcement drawings and the bar bending schedule (last sheet).",
                           "Deck shown level: crossfall, camber and road levels to be given by the engineer before formwork is set.",
                           "Bearings are shown for position only; type, size and pedestals are not part of this design.",
                           "HOLD items on the last sheet must be closed before concreting."], 1):
        y2 = sh.para(505, y2, n, 300, 2.5, bullet=f"{i}.") - 1
    return sh


def sheet_girder(ctx, no):
    inp, G, M = ctx.inp, ctx.G, ctx.M
    sh = Sheet(no, "Main girder: reinforcement elevation, bar lengths and splices")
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
    V.dim((-e, 0), (0, 0), -17); V.dim((0, 0), (L, 0), -17, f"{L * 1000:.0f} c/c OF BEARINGS"); V.dim((L, 0), (L + e, 0), -17)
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
        sh.callout([V(x, D * 0.5)], V(x, 0)[0] + 90, y_top, M["inner"], f"Ø{inp.stirrup_bar_mm:.0f} inner links, {len(G['xl'])} per girder", "RB-LINK")
    y_b = V(0, 0)[1] - 27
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
        sect_mark(V, x, 0.0, D, k)
    sh.view_title(V(L / 2, 0)[0], y_b - 11, "GIRDER ELEVATION (all girders alike)", sc)
    # bars drawn apart
    y = y_b - 30
    sh.text(X0, y, "BARS DRAWN APART, SAME SCALE AS THE ELEVATION. Lengths are cutting lengths; positions are from the girder end.", 2.6, bold=True)
    y -= 10
    tick = lambda px, py: sh.line([(px, py - 1.6), (px, py + 1.6)], "THIN", w=0.3)
    entries = [(m, G["rows"][r], f"Row {r + 1}") for r, m in enumerate(G["rowmark"])] + [(M["top"], None, "Hangers")] + ([(M["side"], None, "Side face")] if M["side"] else [])
    avail_h = y - (Y0 + 4)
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


def girder_section(ctx, sh, V, x, name, half, sc):
    """Section of an inner girder at x with every bar that is there."""
    inp, G, M = ctx.inp, ctx.G, ctx.M
    D, t, bw, hc = G["D"], G["t"], G["bw"], G["haunch"]
    g = 1 if len(G["ys"]) > 2 else 0
    y0 = G["ys"][g]
    P = [(-half, D), (half, D), (half, D - t), (bw / 2 + hc, D - t), (bw / 2, D - t - hc), (bw / 2, 0), (-bw / 2, 0), (-bw / 2, D - t - hc), (-bw / 2 - hc, D - t), (-half, D - t)]
    V.line(P, "CONCRETE", close=True, fill=CON, w=0.5, stroke=False)
    V.line(P[2:], "CONCRETE", w=0.5); V.line(P[:2], "CONCRETE", w=0.5)
    for sg in (-1, 1):
        V.line([(sg * half, D - t - 0.04), (sg * half, D - t / 2 - 0.03), (sg * half + 0.03, D - t / 2), (sg * half - 0.03, D - t / 2), (sg * half, D - t / 2 + 0.03), (sg * half, D + 0.04)], "THIN")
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
    sh.view_title(V(0, 0)[0], V(0, 0)[1] - 17, name, sc)


def sheet_girder_sections(ctx, no):
    inp, G, M = ctx.inp, ctx.G, ctx.M
    sh = Sheet(no, "Main girder: cross-sections, link shapes and bar positions")
    D, bw = G["D"], G["bw"]
    sc = 10 if D <= 1.75 else 12.5 if D <= 2.2 else 15
    half = min(0.85, inp.girder_spacing / 2 - 0.05)
    half = min(half, 0.085 * sc)
    yo = Y1 - 26 - D * 1000 / sc
    names = {"1": "SECTION 1-1 NEAR SUPPORT", "2": "SECTION 2-2 AT SPLICE" if G["seps"].get(G["rowmark"][0]) else "SECTION 2-2 AT QUARTER SPAN", "3": "SECTION 3-3 AT MID-SPAN"}
    for i, k in enumerate(("1", "2", "3")):
        girder_section(ctx, sh, View(sh, X0 + 138 + i * 268, yo, sc), ctx.cuts[k], names[k], half, sc)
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
    if abs(G["z_c1"] - G["zrow"][0]) < 0.4:
        V.bar([(-bw / 2 + 0.005, G["z_c1"]), (bw / 2 + 0.03, G["z_c1"])], inp.cross_girder_bar_mm, "RB-CROSS")
        px, py = V(bw / 2 + 0.03, G["z_c1"]); sh.callout([(px - 2, py)], px + 9, py + 4, "C1", "passes between\nrows (at CG only)", "RB-CROSS")
    lv = [-bw / 2] + rows_y + [bw / 2]
    for p, q in zip(lv[:-1], lv[1:]):
        V.dim((p, 0), (q, 0), -7)
    zv = [0] + G["zrow"]
    for p, q in zip(zv[:-1], zv[1:]):
        V.dim((-bw / 2, p), (-bw / 2, q), -8)
    sh.view_title(V(0, 0)[0], V(0, 0)[1] - 17, "BAR POSITIONS, GIRDER BOTTOM", V.scale)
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
    sh.view_title(X0 + 285, Y0 + 17, "LINK SHAPES (centre-line sizes)", sl)
    # end detail
    sd = 10
    V = View(sh, X0 + 418, Y0 + 40, sd)
    xe, ztop = 0.95, min(D, 1.05)
    V.box(-G["e"], 0, xe, ztop, "CONCRETE", fill=CON, stroke=False)
    V.line([(xe, 0), (-G["e"], 0), (-G["e"], ztop)], "CONCRETE", w=0.5)
    V.box(-inp.bearing_length / 2, -0.06, inp.bearing_length / 2, 0, "CONCRETE", fill="#2f3a45")
    V.line([(0, -0.12), (0, ztop)], "CENTRE")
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
    V.dim((-G["e"], 0), (0, 0), -13); V.dim((0, 0), (inp.bearing_length / 2, 0), -13)
    if G["leg"]:
        V.dim((G["xa"], G["zrow"][0]), (G["xa"], G["zrow"][0] + G["leg"]), -12, f"{G['leg'] * 1000:.0f}")
        px, py = V(G["xa"] + 0.03, G["zrow"][0] + 0.02)
        sh.note(px, py, px + 20, V(0, ztop)[1] + 5, f"G1 bent up 90°, mandrel Ø{DT.mandrel(inp.girder_bar_mm):.0f}")
    sh.note(*V(G["extent"][min(1, len(G["rows"]) - 1)][0], G["zrow"][min(1, len(G["rows"]) - 1)]), V(0.4, 0)[0], V(0, ztop)[1] - 8, "Upper rows stop 50 mm clear\nof the bent-up legs" if inp.girder_bar_mm == 25 else "Upper rows stop clear\nof the bent-up legs", bg=True) if G["back"] and len(G["rows"]) > 1 else None
    sh.view_title(V(0.4, 0)[0], Y0 + 15, "GIRDER END AT BEARING", sd)
    # notes
    x, y = X0 + 560, Y0 + low - 12
    sh.text(x, y, "FIXING NOTES", 3.5, bold=True); y -= 8
    notes = [f"Cover to links: {inp.girder_clear_cover_mm:.0f} mm. Use concrete cover blocks of the same grade, at 1 m centres or closer.",
             f"Clear gap between main bars: {G['pitch'] * 1000 - inp.girder_bar_mm:.0f} mm across, {ctx.res['girders']['gap']:.0f} mm between rows. Hold rows apart with Ø{max(25, int(ctx.res['girders']['gap'] // 1)) if ctx.res['girders']['gap'] <= 32 else 32} spacer bars at 1.5 m.",
             f"Spacer bars between rows must be {ctx.res['girders']['gap']:.0f} mm thick (cut bar or concrete block).",
             "Place links with the hooks at alternate top corners.",
             "Where a link meets a cross girder bar or a slab bar, move the link along the girder by not more than 20 mm.",
             "Inner links are tied beside the outer links."]
    notes[1] = f"Clear gap between main bars: {G['pitch'] * 1000 - inp.girder_bar_mm:.0f} mm across, {ctx.res['girders']['gap']:.0f} mm between rows."
    if G["splice"] == "coupler" and G["seps"]:
        notes.append(f"Main bars longer than {inp.stock_length_m:g} m are joined by mechanical couplers to IS 16172 (circles in Section 2-2): only alternate bars at one section. Laps are not used: a lapped pair would leave {max(0, (G['pitch'] * 1000 - 2 * inp.girder_bar_mm)):.0f} mm to the next bar; {ctx.res['girders']['gap']:.0f} mm is needed.")
    elif G["seps"].get(G["rowmark"][0]):
        gapl = G["pitch"] * 1000 - 2 * inp.girder_bar_mm
        notes.append(f"Main bars are lapped {G['ls_g'] * 1000:.0f} mm, alternate bars at different places; links at 150 mm over laps.")
        if gapl < ctx.res["girders"]["gap"] - 0.5:
            sh.text(x, Y0 + low - 4, f"HOLD: clear gap beside a lapped pair is {gapl:.0f} mm, less than {ctx.res['girders']['gap']:.0f} mm. Use couplers.", 2.6, bold=True, layer="HOLD")
    for i, n in enumerate(notes, 1):
        y = sh.para(x, y, n, X1 - x - 4, 2.9, bullet=f"{i}.") - 2.5
    return sh


def sheet_slab(ctx, no):
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, "Deck slab: bottom and top reinforcement")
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
            px = X0 + 40 + k * 405 + j * 115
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
        sh.view_title(V(L / 2, 0)[0], yc - hp / 2 - 24, ttl, sc)
    # cross-section with all slab bars
    s2 = fit(2 * W, 540)
    yo = yc - hp / 2 - 24 - 72 - 0.35 * 1000 / s2
    V = View(sh, X0 + 292, yo - (D - t) * 1000 / s2 + 0, s2)
    zcut = D - t - 0.30
    P = [p for p in deck_profile(ctx)]
    Q = [(y, max(z, zcut)) for y, z in P]
    V.line(Q, "CONCRETE", close=True, fill=CON, w=0.45)
    kerbs(ctx, V, "#f6f6f3")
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
    yt = V(0, D + inp.kerb_depth)[1] + 6
    dt = V(0, D)[1] + 8
    if G["x_S3"]:
        V.dim((-W, D), (-inner, D), yt - V(0, D)[1], f"S3: {(W - inner) * 1000:.0f} from the deck edge")
        x = -W + (W - inp.kerb_width) * 0 + inp.kerb_width + 0.35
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
    sh.callout([V(mid - 0.3, G["z_b1"])], V(mid - 0.35, 0)[0], yb, "S1", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S1')}", "RB-SLAB-BOT")
    mid = (ys[-2] + ys[-1]) / 2
    a = min(c2, key=lambda p: abs(p[0] - mid)); sh.callout([V(*a)], V(mid - 0.35, 0)[0], yb, "S2", f"Ø10 @ {ctx.sp('S2')}", "RB-SLAB-BOT")
    for p, q in zip([-W] + ys, ys + [W]):
        V.dim((p, zcut), (q, zcut), -6)
    V.dim((W, D - t), (W, D), 8)
    sh.view_title(V(0, 0)[0], V(0, zcut)[1] - 18, "SLAB SECTION AT MID-SPAN", s2)
    # edge detail
    sd = 5
    V = View(sh, X1 - 32, yo - 45 - (D - t) * 1000 / sd, sd)
    y1 = W - 0.80
    slope = (inp.cantilever_root_thickness - t) / max(W - ys[-1] - bw / 2, 0.01)
    zb = lambda y: D - t - slope * (W - y)
    V.line([(y1 - W, D), (0, D), (0, D - t), (y1 - W, zb(y1))], "CONCRETE", close=True, fill=CON, w=0.5)
    V.box(-inp.kerb_width, D, 0, D + inp.kerb_depth, "CONCRETE", fill="#f6f6f3")
    x, y = V(-inp.kerb_width / 2, D + inp.kerb_depth / 2)
    sh.text(x, y + 2.5, "KERB STEEL: HOLD", 2.4, "m", bold=True, layer="HOLD"); sh.text(x, y - 2.5, "(not designed)", 2.2, "m", layer="HOLD")
    V.bar([(y1 - W, G["z_b1"]), (-G["sc"], G["z_b1"])], inp.slab_bar_mm, "RB-SLAB-BOT")
    V.bar([(-G["sc"], G["z_t1"] - G["s3leg"]), (-G["sc"], G["z_t1"]), (y1 - W, G["z_t1"])], inp.slab_bar_mm, "RB-SLAB-TOP")
    for (yy, z), b in ctx.cut(0, xcut, layers=("Deck slab bottom bars", "Deck slab top bars")):
        if yy > y1:
            V.dot(yy - W, z, b["dia"], BAR_LAYER[b["layer"]])
    V.dim((0, D - t), (0, D), 7); V.dim((0, G["z_t1"] - G["s3leg"]), (0, G["z_t1"]), 15, f"{G['s3leg'] * 1000:.0f}")
    V.dim((-inp.kerb_width, D + inp.kerb_depth), (0, D + inp.kerb_depth), 6)
    V.dim((-0.72, G["z_t1"] + inp.slab_bar_mm / 2000), (-0.72, D), -3, f"cover {inp.slab_cover_mm:.0f}")
    for m_, a_, z_, l_ in (("S3", -0.40, G["z_t1"], "RB-SLAB-TOP"), ("S1", -0.40, G["z_b1"], "RB-SLAB-BOT")):
        sh.callout([V(a_, z_)], V(a_, 0)[0] + 6, V(0, D - t / 2)[1], m_, "", l_) if m_ == "S3" else sh.callout([V(a_ - 0.15, z_)], V(a_ - 0.15, 0)[0] + 6, V(0, D - t / 2)[1], m_, "", l_)
    sh.view_title(V(-0.4, 0)[0], V(0, zb(y1))[1] - 12, "DECK EDGE DETAIL", sd)
    # notes
    y = Y0 + 72
    sh.text(X0 + 4, y, "FIXING NOTES", 3.5, bold=True); y -= 8
    y0 = y
    N = ["Order of fixing: S1 at the bottom, S2 on S1; S5 below S3 and S4 at the top.",
         f"Support the top steel on chairs of height {(G['z_t2'] - 0.005 - G['z_b2'] - 0.005) * 1000:.0f} mm (S2 to S5), about 1 per m². Chairs are not in the schedule.",
         "Start bars not more than 50 mm plus half a spacing from the slab end. Share any left-over length equally between both ends.",
         f"Laps: S2 and S5 {G['ls_10'] * 1000:.0f} mm; alternate bars are turned end for end so that only half the bars lap at one place.",
         "Do not walk on the top steel: a drop of 20 mm in the cantilever bars S3 lowers their strength by about " + f"{2000 / ctx.res['cantilever']['d']:.0f}%.",
         "Leave kerb starter bars, drainage spouts, railing inserts and expansion joint recesses as per the HOLD list before concreting."]
    for i, n in enumerate(N, 1):
        if i == 4:
            y = y0
        y = sh.para(X0 + 4 + (300 if i >= 4 else 0), y, n, 280, 2.8, bullet=f"{i}.") - 2
    return sh


def sheet_cross(ctx, no):
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, "Cross girder: elevation, sections and junction with the main girder")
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
    V.line([(a - 0.3, D), (b + 0.3, D)], "CONCRETE"); V.line([(a - 0.3, D - t), (b + 0.3, D - t)], "HIDDEN")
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
    V.dim((a - 0.3, zs), (a - 0.3, D), -6); V.dim((b + 0.3, D - t), (b + 0.3, D), 6)
    ty = V(0, D)[1] + 14
    n = ctx.res["cross"]["nbar"]
    d = f"{inp.cross_girder_bar_mm:.0f}"
    mid = (ys[0] + ys[1]) / 2
    sh.callout([V(mid, G["z_c2"])], V(mid, 0)[0], ty, "C2", f"{n}-Ø{d} top", "RB-CROSS")
    sh.callout([V(mid + 0.35, G["z_c1"])], V(mid + 0.1, 0)[0], V(0, D * 0.42)[1], "C1", f"{n}-Ø{d} bottom", "RB-CROSS")
    if G["y_cl"]:
        yl = G["y_cl"][-2]
        sh.callout([V(yl, D * 0.55)], V(yl, 0)[0] - 12, ty, "C3", f"Ø10 links @ {ctx.sp('C3')}, {len(G['y_cl'])} per cross girder", "RB-LINK")
    V.sh.line([V(mid - 0.45, zs - 0.0), V(mid - 0.45, D)], "CENTRE", w=0.3)
    for z, dy in ((zs, -4), (D, 4)):
        px, py = V(mid - 0.45, z); sh.text(px + 3, py + dy * 0.8, "B", 3.5, "m", bold=True)
    sh.view_title(V(0, 0)[0], V(0, 0)[1] - 36, f"CROSS GIRDER ELEVATION ({len(G['cg'])} lines, CG1 to CG{len(G['cg'])}, all alike)", sc)
    # section B-B
    s2 = 10 if Dc <= 1.75 else 12.5
    V = View(sh, X0 + 660, Y1 - 24 - D * 1000 / s2, s2)
    hs = 0.55
    V.line([(-hs, D), (hs, D), (hs, D - t), (cgw / 2, D - t), (cgw / 2, zs), (-cgw / 2, zs), (-cgw / 2, D - t), (-hs, D - t)], "CONCRETE", close=True, fill=CON, w=0.5)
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
    sh.view_title(V(0, 0)[0], V(0, zs)[1] - 18, "SECTION B-B", s2)
    # junction: plan section just above row 1, and end anchorage at outer girder
    s3 = 5
    V = View(sh, X0 + 125, Y0 + 104, 4)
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
    V.dim((-X, -bw / 2), (-X, bw / 2), -6); V.dim((X, -bw / 2), (X, -bw / 2 + G["cg_off"]), 7)
    V.dim((-cgw / 2, bw / 2 + 0.22), (cgw / 2, bw / 2 + 0.22), 6)
    sh.callout([V(G["cg_dx"][-1], bw / 2 + 0.12)], V(X, 0)[0] + 2, V(0, bw / 2 + 0.16)[1], "C1", "between row 1 and row 2,\nends turned up inside the outer girder", "RB-CROSS")
    sh.view_title(V(0, 0)[0], Y0 + 38, "PLAN AT OUTER GIRDER JUNCTION (above bar row 1)", s3)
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
    x, y = X0 + 560, Y0 + 162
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
    return sh


def _deck_solid(ctx, iso, xa, xb, col="#d9d8d2", slab=True):
    G, inp = ctx.G, ctx.inp
    P = deck_profile(ctx)
    iso.prism(P, xa, xb, col)
    if slab:
        for sg in (-1, 1):
            a, b = sorted((sg * G["W"], sg * (G["W"] - inp.kerb_width)))
            iso.box(xa, xb, a, b, G["D"], G["D"] + inp.kerb_depth, "#e6e5df")
        c = inp.carriageway / 2
        iso.box(xa, xb, -c, c, G["D"], G["D"] + inp.wearing_coat, "#77777a")
    for x in G["cg"]:
        if xa - 0.2 <= x <= xb + 0.2:
            for p, q in zip(G["ys"][:-1], G["ys"][1:]):
                iso.box(max(x - G["cgw"] / 2, xa), min(x + G["cgw"] / 2, xb), p + G["bw"] / 2, q - G["bw"] / 2, G["D"] - G["Dc"], G["D"] - G["t"], col)


def sheet_iso(ctx, no):
    inp, G = ctx.inp, ctx.G
    sh = Sheet(no, "3D views of the concrete structure")
    L, e, W, D, ys, bw = G["L"], G["e"], G["W"], G["D"], G["ys"], G["bw"]
    A = Iso(); _deck_solid(ctx, A, -e, L + e)
    B = Iso(below=True); _deck_solid(ctx, B, -e, L + e)
    for I in (A, B):
        for x in (0, L):
            for y in ys:
                I.box(x - inp.bearing_length / 2, x + inp.bearing_length / 2, y - bw / 2, y + bw / 2, -0.06, 0, "#3c4a58")
    A.render(sh, X0 + 5, 310, 385, 225); B.render(sh, X0 + 415, 310, 385, 225)
    sh.view_title(X0 + 197, 300, "ISOMETRIC FROM ABOVE", "NOT TO SCALE"); sh.view_title(X0 + 607, 300, "ISOMETRIC FROM BELOW", "NOT TO SCALE")
    n = lambda I, p, dx, dy, s, side="r": sh.note(*I.at(p), I.at(p)[0] + dx, I.at(p)[1] + dy, s, side, bg=True)
    n(A, (L * 0.45, -W + inp.kerb_width / 2, D + inp.kerb_depth), 25, -45, f"Kerb {inp.kerb_width * 1000:.0f} x {inp.kerb_depth * 1000:.0f}")
    n(A, (L * 0.55, 0, D + inp.wearing_coat), -30, 25, f"Wearing coat {inp.wearing_coat * 1000:.0f}\non slab {G['t'] * 1000:.0f} thick", "l")
    n(A, (-e, ys[0], D * 0.35), -30, -14, f"Main girder MG1\n{bw * 1000:.0f} x {D * 1000:.0f}", "l")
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
    sh.view_title(X0 + 197, Y0 + 14, "END PART WITHOUT KERBS AND WEARING COAT", "NOT TO SCALE")
    n(C, (x1 * 0.4, 0, D), -20, 32, "Top of structural concrete", "l")
    n(C, (x1, -W + inp.kerb_width / 2, D + inp.kerb_depth * 0.5), -40, 28, "Kerb cast after the slab", "l")
    K = Iso(below=True)
    yy0, yy1 = ys[0], ys[1]
    xa, xb = cg - 1.0, cg + 1.0
    K.prism([(yy0 - bw / 2, 0), (yy0 + bw / 2, 0), (yy0 + bw / 2, D - G["t"] - G["haunch"]), (yy0 + bw / 2 + G["haunch"], D - G["t"]), (yy1 - bw / 2 - G["haunch"], D - G["t"]),
             (yy1 - bw / 2, D - G["t"] - G["haunch"]), (yy1 - bw / 2, 0), (yy1 + bw / 2, 0), (yy1 + bw / 2, D), (yy0 - bw / 2, D)], xa, xb, "#d9d8d2")
    K.box(cg - G["cgw"] / 2, cg + G["cgw"] / 2, yy0 + bw / 2, yy1 - bw / 2, D - G["Dc"], D - G["t"], "#cfcdc4")
    K.render(sh, X0 + 430, Y0 + 26, 350, 205)
    sh.view_title(X0 + 607, Y0 + 14, "GIRDER AND CROSS GIRDER JUNCTION FROM BELOW", "NOT TO SCALE")
    n(K, (xa, yy0 + bw / 2 + G["haunch"] / 2, D - G["t"] - G["haunch"] / 2), -45, 14, f"Fillet {G['haunch'] * 1000:.0f} x {G['haunch'] * 1000:.0f}", "l")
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


def sheet_iso_bars(ctx, no):
    inp, G, M = ctx.inp, ctx.G, ctx.M
    sh = Sheet(no, "3D views of the reinforcement")
    L, e, W, D, ys, bw, t = G["L"], G["e"], G["W"], G["D"], G["ys"], G["bw"], G["t"]
    # 1 girder cage at the support, stepped open: links stop, then main and side bars run on
    I = Iso(az=52)
    xe = 2.6
    lay = {"Girder main bars", "Girder top & side bars", "Links"}

    def k1(b):
        if b["girder"] != 0 or b["layer"] not in lay:
            return None
        if b["geom"]["type"] == "link":
            return b["pts"] if b["pts"][0][0] < 1.7 else None
        return _clip(b["pts"], 0, -9, xe)
    _iso_bars(ctx, I, k1)
    I.render(sh, X0 + 30, 325, 330, 215)
    y0 = ys[0]
    sh.view_title(X0 + 197, 312, "GIRDER CAGE AT THE SUPPORT (links cut away beyond 1.7 m)", "NOT TO SCALE")
    co = lambda I, p, dx, dy, m, s, l, side="r": sh.callout([I.at(p)], I.at(p)[0] + dx, I.at(p)[1] + dy, m, s, l, side)
    co(I, (2.35, y0 - G["a_out"], G["z_h"]), -30, 26, M["top"], f"{ctx_n(ctx, M['top'])}-Ø12", "RB-SIDE", "l")
    if M["side"]:
        co(I, (2.45, y0 - bw / 2 + 0.056, G["zside"][len(G["zside"]) // 2]), 32, 4, M["side"], f"Ø{ctx.d['side']['dia']} each face", "RB-SIDE")
    co(I, (xe - 0.1, y0 - G["avail"] / 2, G["zrow"][0]), 28, -10, "G1", f"{G['rows'][0]}-Ø{inp.girder_bar_mm:.0f}, bottom row", "RB-MAIN")
    if G["leg"]:
        co(I, (G["xa"], y0 - G["avail"] / 2, G["zrow"][0] + G["leg"]), -26, -10, "G1", f"bent up {G['leg'] * 1000:.0f}", "RB-MAIN", "l")
    lx = G["xl"][4]
    co(I, (lx, y0 - G["a_out"], D * 0.45), 60, -48, M["outer"], "outer link", "RB-LINK")
    if M["inner"]:
        co(I, (G["xl"][0], y0 + G["a_in"], G["zl1"]), -30, 16, M["inner"], "inner link", "RB-LINK", "l")
    # 2 slab mats, stepped
    J = Iso(az=52)
    x0, x1 = L / 2 - 1.5, L / 2 + 1.5
    ya = -W

    def k2(b):
        if b["base"] not in ("S1", "S2", "S3", "S4", "S5"):
            return None
        p = b["pts"]
        top = b["base"] in ("S3", "S4", "S5")
        lo = x0 + (1.3 if top else 0)
        if b["base"] in ("S2", "S5"):
            return _clip(p, 0, lo, x1) if p[0][1] < 0.2 else None
        return _clip(p, 1, -9, 0.2) if lo <= p[-1][0] <= x1 else None
    _iso_bars(ctx, J, k2)
    J.render(sh, X0 + 420, 325, 360, 215)
    sh.view_title(X0 + 607, 312, "SLAB STEEL, ONE EDGE (top mat cut back to show the bottom mat)", "NOT TO SCALE")
    near = lambda xs, v: min(xs, key=lambda q: abs(q - v))
    if G["x_S3"]:
        co(J, (near(G["x_S3"], x0 + 1.55), -W + G["sc"], G["z_t1"] - 0.05), 50, -34, "S3", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S3')}, bent down {G['s3leg'] * 1000:.0f}", "RB-SLAB-TOP")
    if G["x_S4"]:
        co(J, (near(G["x_S4"], x0 + 1.5), 0.0, G["z_t1"]), -40, 24, "S4", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S4')}", "RB-SLAB-TOP", "l")
    co(J, (x1, near(G["y_S5"], -W * 0.55), G["z_t2"]), 22, 22, "S5", f"Ø10 @ {ctx.sp('S5')}", "RB-SLAB-TOP")
    co(J, (near(G["x_S1"], x0 + 0.2), -W + 0.5, G["z_b1"]), -34, -6, "S1", f"Ø{inp.slab_bar_mm:.0f} @ {ctx.sp('S1')}", "RB-SLAB-BOT", "l")
    co(J, (x0, near(G["y_S2"], -W * 0.55), G["z_b2"]), -30, -14, "S2", f"Ø10 @ {ctx.sp('S2')}", "RB-SLAB-BOT", "l")
    # 3 junction of the outer girder with a cross girder
    K = Iso(az=38)
    cg = G["cg"][1] if len(G["cg"]) > 1 else G["cg"][0]
    xa, xb = cg - 0.75, cg + 0.75

    def k3(b):
        if b["layer"] in lay and b["girder"] == 0:
            if b["geom"]["type"] == "link":
                return b["pts"] if xa <= b["pts"][0][0] <= xb and not (cg - 0.25 < b["pts"][0][0] < cg + 0.25) else None
            return _clip(b["pts"], 0, xa, xb)
        if b["layer"] == "Cross girder bars" and abs(sum(p[0] for p in b["pts"]) / len(b["pts"]) - cg) < 0.3:
            if b["geom"]["type"] == "link":
                return b["pts"] if b["pts"][0][1] < ys[0] + 1.3 else None
            return _clip(b["pts"], 1, -99, ys[0] + 1.7)
        return None
    _iso_bars(ctx, K, k3)
    K.render(sh, X0 + 30, Y0 + 24, 330, 215)
    sh.view_title(X0 + 197, Y0 + 12, "OUTER GIRDER AND CROSS GIRDER JUNCTION (girder links at the junction left out)", "NOT TO SCALE")
    co(K, (cg + G["cg_dx"][0], ys[0] + 1.55, G["z_c2"]), -30, 20, "C2", f"{ctx.res['cross']['nbar']}-Ø{inp.cross_girder_bar_mm:.0f}, ends down", "RB-CROSS", "l")
    co(K, (cg + G["cg_dx"][0], ys[0] + 1.55, G["z_c1"]), -34, -16, "C1", f"{ctx.res['cross']['nbar']}-Ø{inp.cross_girder_bar_mm:.0f}, ends up", "RB-CROSS", "l")
    if G["y_cl"]:
        co(K, (cg - G["cgw"] / 2 + 0.045, G["y_cl"][2], D * 0.5), -40, 2, "C3", f"Ø10 @ {ctx.sp('C3')}", "RB-CROSS", "l")
    co(K, (xb - 0.05, ys[0] - G["avail"] / 2, G["zrow"][0]), 24, -8, "G1", "row 1", "RB-MAIN")
    # 4 mid-span cage with slab
    N = Iso(az=60)
    xa2, xb2 = L / 2 - 0.55, L / 2 + 0.55
    g = 1 if len(ys) > 2 else 0
    hw = min(1.0, inp.girder_spacing / 2)

    def k4(b):
        if b["layer"] in lay:
            if b["girder"] != g:
                return None
            if b["geom"]["type"] == "link":
                return b["pts"] if xa2 <= b["pts"][0][0] <= xb2 else None
            return _clip(b["pts"], 0, xa2, xb2)
        if b["layer"].startswith("Deck"):
            if b["base"] in ("S2", "S5"):
                return _clip(b["pts"], 0, xa2, xb2) if abs(b["pts"][0][1] - ys[g]) < hw else None
            return _clip(b["pts"], 1, ys[g] - hw, ys[g] + hw) if xa2 <= b["pts"][-1][0] <= xb2 else None
        return None
    _iso_bars(ctx, N, k4)
    N.render(sh, X0 + 420, Y0 + 24, 360, 215)
    sh.view_title(X0 + 607, Y0 + 12, "INNER GIRDER AND SLAB AT MID-SPAN (1.1 m length)", "NOT TO SCALE")
    r = len(G["rows"]) - 1
    co(N, (xb2, ys[g] - G["avail"] / 2, G["zrow"][0]), 26, -4, "G1", f"rows 1 to {r + 1}: {'+'.join(map(str, G['rows']))} bars Ø{inp.girder_bar_mm:.0f}", "RB-MAIN")
    xl = near(G["xl"], L / 2)
    co(N, (xl, ys[g] - G["a_out"], D * 0.4), 50, 6, M["outer"], f"with {M['inner']}, @ {ctx.sp(M['outer'])}" if M["inner"] else f"@ {ctx.sp(M['outer'])}", "RB-LINK")
    if G["x_S4"]:
        co(N, (near(G["x_S4"], L / 2), ys[g] - hw + 0.15, G["z_t1"]), 40, 26, "S4", "top steel over girder", "RB-SLAB-TOP")
    co(N, (near(G["x_S1"], L / 2 - 0.3), ys[g] + hw - 0.05, G["z_b1"]), -26, -16, "S1", "bottom steel", "RB-SLAB-BOT", "l")
    return sh


def draw_shape(sh, x0, y0, w, h, g, lay):
    """Bar shape sketch in a cell (not to scale)."""
    cy = y0 + h / 2
    if g["type"] == "link":
        a, b = x0 + w * 0.36, x0 + w * 0.48
        yb, yt = y0 + 3.6, y0 + h - 1.3
        sh.line([(a + 3, yt - 3), (a, yt), (a, yb), (b, yb), (b, yt), (a, yt), (a + 3.8, yt - 2.4)], lay, w=0.5)
        sh.text((a + b) / 2, yb - 1.8, str(g["a"]), 1.9, "m"); sh.text(b + 1.5, (yb + yt) / 2 - 1, str(g["b"]), 1.9); sh.text(b + 13, (yb + yt) / 2 - 1, f"hooks {g['hook']}", 1.7)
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
    sh = Sheet(no, "Bar bending schedule, general notes and hold list")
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


HOLDS = [("Kerb and railing reinforcement", "Not designed. Starter bars must be in place before the slab is cast."),
         ("Bearings and pedestals", "Type, size, levels and fixing bolts; bearing zone (bursting) steel."),
         ("Jacking points", "Positions for lifting the deck to replace bearings; end cross girder check for jacking."),
         ("Expansion joints", "Joint type, recess size and anchor steel at both ends."),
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
         f"Concrete M{inp.fck:.0f}. Reinforcement Fe {inp.fyk:.0f} deformed bars to IS 1786:2008, tested before use.",
         f"Clear cover: girders {inp.girder_clear_cover_mm:.0f} to links, slab {inp.slab_cover_mm:.0f} top and bottom, bar ends 50 (IRC 112 Table 14.2).",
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
        ("Height of top slab steel on chairs", "MoRTH 1600"), ("Embedded items and starter bars", "HOLD list"), ("Forms clean, tight and at level", "HOLD list")], 1)], 2.1, 6)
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
    for i, (n, l) in enumerate((("Girder main bars", "RB-MAIN"), ("Links", "RB-LINK"), ("Hanger and side-face bars", "RB-SIDE"), ("Slab bottom bars", "RB-SLAB-BOT"), ("Slab top bars", "RB-SLAB-TOP"), ("Cross girder bars", "RB-CROSS"))):
        xx, yy = x + (i % 2) * 85, y - 6 * (i // 2)
        sh.line([(xx, yy), (xx + 14, yy)], l, w=1.0); sh.text(xx + 17, yy, n, 2.3)


def make_sheets(inp, res, failed=0):
    """All shop drawings, in order. failed: number of design checks not met (stamped on every sheet)."""
    ctx = Ctx(inp, res)
    ctx.status = STATUS_FAIL if failed or any(not c["ok"] for c in ctx.d["checks"]) else STATUS
    if not ctx.G["xl"]:
        raise ValueError("The girder web fails in shear, so there are no links to draw. Use a wider web, a deeper girder or stronger concrete.")
    fns = [sheet_ga, sheet_girder, sheet_girder_sections, sheet_slab, sheet_cross, sheet_iso, sheet_iso_bars, sheet_bbs]
    out = [f(ctx, i) for i, f in enumerate(fns, 1)]
    for sh in out:
        frame(sh, ctx, len(out))
    return out
