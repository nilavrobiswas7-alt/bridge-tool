"""Parametric 3D model of the designed deck: concrete, reinforcement,
dimensions and annotations, built from the inputs and the design results.

Axes: x along the span (0 to L), y across the deck (0 = bridge axis), z up
(0 = soffit of the main girders). Units: metres.
"""
import math
import plotly.graph_objects as go

CONCRETE = "#bdbdbd"
KERB = "#9e9e9e"
MAIN = "#c62828"        # girder main bars
LINKS = "#1565c0"       # stirrups / links
SLAB = "#ef6c00"        # deck slab bars
CROSS = "#6a1b9a"       # cross girder bars
NOMINAL = "#757575"     # nominal (not designed) bars
DIM = "#212121"
VEHICLE = "#f0997b"

LAYERS = ["Concrete", "Girder bars", "Links", "Deck slab bars", "Cross girder bars",
          "Dimensions", "Labels", "Class AA vehicle"]


# ------------------------------------------------------------- primitives --
class Mesh:
    """Collects boxes into one Mesh3d trace."""

    def __init__(self):
        self.x, self.y, self.z, self.i, self.j, self.k = [], [], [], [], [], []

    def box(self, x0, x1, y0, y1, z0, z1):
        if x1 <= x0:
            return
        n = len(self.x)
        for zz in (z0, z1):
            for yy, xx in ((y0, x0), (y0, x1), (y1, x1), (y1, x0)):
                self.x.append(xx); self.y.append(yy); self.z.append(zz)
        faces = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 4, 5), (0, 5, 1),
                 (1, 5, 6), (1, 6, 2), (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0)]
        for a, b, c in faces:
            self.i.append(n + a); self.j.append(n + b); self.k.append(n + c)

    def trace(self, name, color, opacity):
        return go.Mesh3d(x=self.x, y=self.y, z=self.z, i=self.i, j=self.j, k=self.k,
                         color=color, opacity=opacity, name=name, flatshading=True,
                         lighting=dict(ambient=0.75, diffuse=0.5), hoverinfo="name", showlegend=True)


class Lines:
    """Collects polylines into one Scatter3d trace (None breaks between lines)."""

    def __init__(self):
        self.x, self.y, self.z = [], [], []

    def add(self, pts):
        for p in pts:
            self.x.append(p[0]); self.y.append(p[1]); self.z.append(p[2])
        self.x.append(None); self.y.append(None); self.z.append(None)

    def trace(self, name, color, width, hover=None):
        return go.Scatter3d(x=self.x, y=self.y, z=self.z, mode="lines", name=name,
                            line=dict(color=color, width=width), hoverinfo="text",
                            hovertext=hover or name, showlegend=True)


def _clip(a, b, x0, x1):
    lo, hi = max(a, x0), min(b, x1)
    return (lo, hi) if hi > lo else None


# ------------------------------------------------------------------ model --
def build_model(inp, res, tracks, vehicle=None, layers=None, x_range=None):
    """Return a Plotly figure of the deck.

    inp     : the BridgeInput actually used by the engine (res["input"])
    res     : run_design() result
    tracks  : transverse centres of the Class AA tracks (m from the axis)
    vehicle : dict with track_width, track_length, total_load
    layers  : set of names from LAYERS to show (default: all)
    x_range : (x0, x1) part of the span to show, default whole span
    """
    layers = set(LAYERS if layers is None else layers)
    s, g, c = res["slab"], res["girders"], res["cross"]
    L, D, t = inp.span, inp.girder_depth, inp.slab_thickness
    bw, W = inp.girder_width, inp.overall_width / 2
    xs = inp.girder_positions()
    x0, x1 = x_range or (0.0, L)
    mm = 1e-3
    fig = go.Figure()

    # ---------------------------------------------------------- concrete --
    cg_pos = [i * inp.cross_girder_spacing for i in range(round(L / inp.cross_girder_spacing) + 1)]
    cg_pos = [min(max(p, inp.cross_girder_width / 2), L - inp.cross_girder_width / 2) for p in cg_pos]
    if "Concrete" in layers:
        op = 0.16 if layers & {"Girder bars", "Links", "Deck slab bars", "Cross girder bars"} else 0.9
        m = Mesh()
        m.box(x0, x1, -W, W, D - t, D)                                        # deck slab
        for y in xs:
            m.box(x0, x1, y - bw / 2, y + bw / 2, 0, D - t)                    # ribs
        for p in cg_pos:
            cl = _clip(p - inp.cross_girder_width / 2, p + inp.cross_girder_width / 2, x0, x1)
            if cl:
                for ya, yb in zip(xs[:-1], xs[1:]):
                    m.box(cl[0], cl[1], ya + bw / 2, yb - bw / 2, D - inp.cross_girder_depth, D - t)
        fig.add_trace(m.trace("Concrete", CONCRETE, op))
        k = Mesh()
        k.box(x0, x1, -W, -W + inp.kerb_width, D, D + inp.kerb_depth)
        k.box(x0, x1, W - inp.kerb_width, W, D, D + inp.kerb_depth)
        fig.add_trace(k.trace("Kerbs", KERB, op))

    # ------------------------------------------------------ girder bars --
    cov, phs, phi = inp.girder_clear_cover_mm * mm, inp.stirrup_bar_mm * mm, inp.girder_bar_mm * mm
    gap = max(inp.girder_bar_mm, 25.0) * mm
    nbar, per_row, rows = g["nbar"], g["per_row"], g["rows"]
    avail = bw - 2 * (cov + phs) - phi
    z_top_link = D - inp.slab_cover_mm * mm - 0.02
    if "Girder bars" in layers:
        main, hang = Lines(), Lines()
        for y in xs:
            left = nbar
            for r in range(rows):
                n = min(per_row, left); left -= n
                z = cov + phs + phi / 2 + r * (phi + gap)
                for q in range(n):
                    yy = y - avail / 2 + (avail * q / (n - 1) if n > 1 else avail / 2)
                    main.add([(x0 + 0.04, yy, z), (x1 - 0.04, yy, z)])
            for side in (-1, 1):                                    # 2 nominal hanger bars
                hang.add([(x0 + 0.04, y + side * avail / 2, z_top_link - 0.01),
                          (x1 - 0.04, y + side * avail / 2, z_top_link - 0.01)])
        fig.add_trace(main.trace("Girder main bars", MAIN, max(3, inp.girder_bar_mm / 4),
                                 f"{nbar} bars of {inp.girder_bar_mm:.0f} mm per girder"))
        fig.add_trace(hang.trace("Hanger bars (nominal)", NOMINAL, 2,
                                 "2 × 12 mm hanger bars: detailing, not designed"))

    if "Links" in layers and g["s_links"] == g["s_links"]:
        lk = Lines()
        sv = g["s_links"] * mm
        yo = bw / 2 - cov - phs / 2
        zb = cov + phs / 2
        xx = 0.05
        while xx <= L - 0.05 + 1e-9:
            if x0 <= xx <= x1:
                for y in xs:
                    for half in (yo, yo / 3):                      # 4 legs = outer + inner loop
                        lk.add([(xx, y - half, zb), (xx, y + half, zb), (xx, y + half, z_top_link),
                                (xx, y - half, z_top_link), (xx, y - half, zb)])
            xx += sv
        fig.add_trace(lk.trace("Girder links", LINKS, 2,
                               f"{inp.stirrup_bar_mm:.0f} mm {inp.stirrup_legs}-legged links @ {g['s_links']:.0f} mm"))

    # ---------------------------------------------------- deck slab bars --
    if "Deck slab bars" in layers:
        sb = inp.slab_bar_mm * mm
        z_main = D - t + inp.slab_cover_mm * mm + sb / 2
        z_dist = z_main + sb / 2 + 0.005
        mainb, dist = Lines(), Lines()
        xx = 0.075
        while xx <= L - 0.04:
            if x0 <= xx <= x1:
                mainb.add([(xx, -W + 0.04, z_main), (xx, W - 0.04, z_main)])
            xx += s["spacing"] * mm
        yy = -W + 0.06
        while yy <= W - 0.06:
            dist.add([(x0 + 0.04, yy, z_dist), (x1 - 0.04, yy, z_dist)])
            yy += s["long_spacing"] * mm
        fig.add_trace(mainb.trace("Slab main bars (bottom)", SLAB, 2.5,
                                  f"{s['bar']:.0f} mm @ {s['spacing']:.0f} mm, across the girders"))
        fig.add_trace(dist.trace("Slab distribution bars", "#ffb74d", 1.5,
                                 f"10 mm @ {s['long_spacing']:.0f} mm, along the span"))

    # ------------------------------------------------- cross girder bars --
    if "Cross girder bars" in layers:
        cb = Lines(); cl_ = Lines()
        wc = inp.cross_girder_width
        zb, zt = D - inp.cross_girder_depth + 0.05, D - t - 0.04
        for p in cg_pos:
            if not (x0 <= p <= x1):
                continue
            n = c["nbar"]
            for q in range(n):
                dx = -wc / 2 + 0.05 + (wc - 0.1) * (q / (n - 1) if n > 1 else 0.5)
                for z in (zb, zt):
                    cb.add([(p + dx, xs[0], z), (p + dx, xs[-1], z)])
            if c["s_links"] and c["s_links"] == c["s_links"]:
                yy = xs[0] + bw / 2 + 0.05
                while yy <= xs[-1] - bw / 2 - 0.05:
                    if not any(abs(yy - y) < bw / 2 for y in xs):
                        cl_.add([(p - wc / 2 + 0.04, yy, zb - 0.01), (p + wc / 2 - 0.04, yy, zb - 0.01),
                                 (p + wc / 2 - 0.04, yy, zt + 0.01), (p - wc / 2 + 0.04, yy, zt + 0.01),
                                 (p - wc / 2 + 0.04, yy, zb - 0.01)])
                    yy += c["s_links"] * mm
        fig.add_trace(cb.trace("Cross girder bars", CROSS, 3,
                               f"{c['nbar']} bars of {inp.cross_girder_bar_mm:.0f} mm top and bottom"))
        fig.add_trace(cl_.trace("Cross girder links", "#9575cd", 1.5,
                                f"{inp.stirrup_bar_mm:.0f} mm 2-legged links @ {c['s_links']:.0f} mm"))

    # ------------------------------------------------------- vehicle -----
    if "Class AA vehicle" in layers and vehicle:
        v = Mesh()
        a, b = L / 2 - vehicle["track_length"] / 2, L / 2 + vehicle["track_length"] / 2
        cl = _clip(a, b, x0, x1)
        if cl:
            for y in tracks:
                v.box(cl[0], cl[1], y - vehicle["track_width"] / 2, y + vehicle["track_width"] / 2,
                      D + inp.wearing_coat, D + inp.wearing_coat + 0.25)
            fig.add_trace(v.trace(f"Class AA ({vehicle['total_load']:.0f} kN)", VEHICLE, 0.85))

    # ---------------------------------------------------- dimensions -----
    texts = {"x": [], "y": [], "z": [], "t": []}

    def label(x, y, z, txt):
        texts["x"].append(x); texts["y"].append(y); texts["z"].append(z); texts["t"].append(txt)

    if "Dimensions" in layers:
        dl = Lines()
        tick = 0.15

        def dim(p, q, offset_axis, txt, at=None):
            dl.add([p, q])
            for e in (p, q):
                d = [0, 0, 0]; d[offset_axis] = tick
                dl.add([tuple(e[i] - d[i] for i in range(3)), tuple(e[i] + d[i] for i in range(3))])
            m_ = at or tuple((p[i] + q[i]) / 2 for i in range(3))
            label(*m_, txt)

        ys = -W - 0.7
        dim((x0, ys, 0), (x1, ys, 0), 1,
            f"Span {L:g} m" if (x0, x1) == (0.0, L) else f"Part shown {x1 - x0:g} m of {L:g} m span")
        xd = x0 - 0.9
        dim((xd, -W, D + inp.kerb_depth + 0.35), (xd, W, D + inp.kerb_depth + 0.35), 2,
            f"Overall width {2 * W:g} m")
        dim((xd, -inp.carriageway / 2, D + inp.kerb_depth + 0.9), (xd, inp.carriageway / 2, D + inp.kerb_depth + 0.9), 2,
            f"Carriageway {inp.carriageway:g} m")
        for ya, yb in zip(xs[:-1], xs[1:]):
            dim((xd, ya, -0.35), (xd, yb, -0.35), 2, f"{yb - ya:g} m c/c")
        dim((xd, -W - 0.3, 0), (xd, -W - 0.3, D), 1, f"Girder depth {D * 1000:.0f} mm")
        label(xd, W + 0.5, D - t / 2, f"Slab {t * 1000:.0f} mm")
        cgs = [p for p in cg_pos if x0 - 1e-9 <= p <= x1 + 1e-9]
        if len(cgs) >= 2:
            dim((cgs[0], W + 0.7, D - t), (cgs[1], W + 0.7, D - t), 1,
                f"Cross girders @ {inp.cross_girder_spacing:g} m c/c")
        fig.add_trace(dl.trace("Dimension lines", DIM, 1.5))

    if "Labels" in layers:
        xm = (x0 + x1) / 2
        for i, y in enumerate(xs):
            label(x1 + 0.5, y, D / 2, f"Girder {chr(65 + i)}")
        label(xm, xs[0], -0.25, f"{nbar}-{inp.girder_bar_mm:.0f}φ in {rows} rows")
        label(x0 + 0.4, xs[0] - bw / 2 - 0.5, D * 0.6,
              f"{inp.stirrup_bar_mm:.0f}φ {inp.stirrup_legs}L links @ {g['s_links']:.0f}")
        label(xm, xs[1] + (xs[1] - xs[0]) / 2 if len(xs) > 1 else 0, D + 0.25,
              f"Slab: {s['bar']:.0f}φ @ {s['spacing']:.0f} + 10φ @ {s['long_spacing']:.0f}")
        if cg_pos:
            p = min(cg_pos, key=lambda q: abs(q - xm))
            if x0 <= p <= x1:
                label(p, (xs[0] + xs[1]) / 2, D - inp.cross_girder_depth - 0.2,
                      f"Cross girder {c['nbar']}-{inp.cross_girder_bar_mm:.0f}φ T&B")

    if texts["t"]:
        fig.add_trace(go.Scatter3d(x=texts["x"], y=texts["y"], z=texts["z"], text=texts["t"],
                                   mode="text", textfont=dict(size=12, color=DIM),
                                   name="Dimensions & labels", hoverinfo="skip", showlegend=False))

    span_x = x1 - x0 + 2
    fig.update_layout(
        height=640, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=0.02, x=0.0, bgcolor="rgba(255,255,255,0.6)"),
        scene=dict(
            aspectmode="data",
            xaxis=dict(visible=False), yaxis=dict(visible=False), zaxis=dict(visible=False),
            camera=dict(eye=dict(x=-0.95, y=-1.55, z=0.85) if span_x > 8 else dict(x=-1.5, y=-1.5, z=0.95),
                        center=dict(x=0, y=0, z=-0.1), up=dict(x=0, y=0, z=1)),
        ))
    return fig


def bar_schedule(inp, res):
    """Simple bar schedule (quantities per bridge) for the 3D model tab."""
    s, g, c = res["slab"], res["girders"], res["cross"]
    L, n = inp.span, inp.n_girders
    W = inp.overall_width
    rows = []

    def add(mark, member, dia, no, length, note=""):
        wt = (dia ** 2 / 162.0) * length * no                    # kg, d^2/162 per metre
        rows.append({"Mark": mark, "Member": member, "Bar (mm)": dia, "No.": int(no),
                     "Length each (m)": round(length, 2), "Total length (m)": round(no * length, 1),
                     "Weight (kg)": round(wt), "Note": note})

    add("G1", "Main girders: bottom bars", inp.girder_bar_mm, g["nbar"] * n, L - 0.08)
    add("G2", "Main girders: hanger bars", 12, 2 * n, L - 0.08, "nominal, not designed")
    if g["s_links"] == g["s_links"]:
        nl = math.floor((L - 0.1) / (g["s_links"] / 1000)) + 1
        per = 2 * (2 * (inp.girder_width - 0.1) + 2 * (inp.girder_depth - 0.11)) / 1.5 + 0.3
        add("G3", "Main girders: links", inp.stirrup_bar_mm, nl * n, per,
            f"{inp.stirrup_legs}-legged, length approx.")
    ns = math.floor((L - 0.115) / (s["spacing"] / 1000)) + 1
    add("S1", "Deck slab: main bars (bottom)", s["bar"], ns, W - 0.08)
    k = res.get("cantilever")
    if k and k["ok_depth"]:
        lc, sp = k["lc"], k["spacing"]
        ntop = math.floor((L - 0.115) / (sp / 1000)) + 1
        add("S3", "Top bars: cantilever and outer girders", s["bar"], 2 * ntop, lc + inp.girder_spacing / 2 + 0.3,
            "both sides; from the deck edge to past the outer girder")
        if n > 2:
            nti = math.floor((L - 0.115) / (k["spacing_int"] / 1000)) + 1
            add("S4", "Top bars over inner girders", s["bar"], nti * (n - 2), inp.girder_spacing * 0.6 + 0.3,
                "about 0.3 of the panel each side of the girder (approx.)")
    nd = math.floor((W - 0.12) / (s["long_spacing"] / 1000)) + 1
    add("S2", "Deck slab: distribution bars", 10, nd, L - 0.08)
    ncg = round(L / inp.cross_girder_spacing) + 1
    span_cg = (n - 1) * inp.girder_spacing
    add("C1", "Cross girders: top and bottom bars", inp.cross_girder_bar_mm, 2 * c["nbar"] * ncg, span_cg)
    return rows
