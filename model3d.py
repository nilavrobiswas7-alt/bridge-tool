"""Parametric 3D model of the designed deck, drawn like a Revit structural model.

Concrete is shaded with its edges outlined (haunches, tapered cantilever, crash barriers,
wearing coat, bearings). Reinforcement is drawn as solid bars at their real
diameter, following the detailing: rounded bends at IRC 112 mandrel radii,
bent-up girder ends, 135° link hooks, staggered laps, curtailed rows,
side-face bars, slab top and bottom mats and cross girder U-bars.

Axes: x along the span (0 and L are the bearing centre lines), y across the
deck (0 = bridge axis), z up (0 = soffit of the main girders). Units: metres.
"""
import math
import numpy as np
import plotly.graph_objects as go

try:
    from . import detailing as DT
    from . import barrier as BR
except ImportError:
    import detailing as DT
    import barrier as BR

CONCRETE = "#d3d3cf"
EDGE = "#55585c"
ASPHALT = "#4a4a4a"
BEARING = "#2f3a45"
VEHICLE = "#e8a07a"
COLORS = {
    "Girder main bars": "#b3261e",
    "Links": "#1f5fbf",
    "Girder top & side bars": "#5f6b75",
    "Deck slab bottom bars": "#e07b00",
    "Deck slab top bars": "#2e8b57",
    "Cross girder bars": "#7b3fa0",
    "Crash barrier bars": "#00838f",
}
LAYERS = ["Concrete", "Girder main bars", "Links", "Girder top & side bars", "Deck slab bottom bars",
          "Deck slab top bars", "Cross girder bars", "Crash barrier bars", "Dimensions", "Class AA vehicle"]
DEFAULT_LAYERS = [l for l in LAYERS if l not in ("Dimensions", "Class AA vehicle")]
VIEWS = ["Whole span", "Support zone (first 6 m)", "Middle 4 m", "Cross-section at mid-span (1 m)"]


# ----------------------------------------------------------- solid meshes --
class Solid:
    """Collects convex prisms (y-z polygon extruded along x) and boxes into one Mesh3d."""

    def __init__(self):
        self.v, self.f = [], []

    def prism(self, poly, x0, x1):
        if x1 <= x0 or len(poly) < 3:
            return
        n, base = len(poly), len(self.v)
        for x in (x0, x1):
            for y, z in poly:
                self.v.append((x, y, z))
        for a in range(1, n - 1):                       # end caps (fan, polygon convex)
            self.f.append((base, base + a + 1, base + a))
            self.f.append((base + n, base + n + a, base + n + a + 1))
        for a in range(n):                              # sides
            b = (a + 1) % n
            self.f.append((base + a, base + b, base + n + b))
            self.f.append((base + a, base + n + b, base + n + a))

    def box(self, x0, x1, y0, y1, z0, z1):
        self.prism([(y0, z0), (y1, z0), (y1, z1), (y0, z1)], x0, x1)

    def boxyz(self, x0, x1, y0, y1, z0, z1):
        self.box(x0, x1, y0, y1, z0, z1)

    def trace(self, name, color, opacity=1.0, group=None):
        if not self.v:
            return None
        v, f = np.array(self.v), np.array(self.f)
        return go.Mesh3d(x=v[:, 0], y=v[:, 1], z=v[:, 2], i=f[:, 0], j=f[:, 1], k=f[:, 2], color=color,
                         opacity=opacity, name=name, legendgroup=group or name, flatshading=True,
                         lighting=dict(ambient=0.55, diffuse=0.75, specular=0.08, roughness=0.9, fresnel=0.05),
                         lightposition=dict(x=-2000, y=-3000, z=5000), hoverinfo="name", showlegend=True)


class Edges:
    """Outline lines (None-separated) in one Scatter3d."""

    def __init__(self):
        self.x, self.y, self.z = [], [], []

    def add(self, pts):
        for p in pts:
            self.x.append(p[0]); self.y.append(p[1]); self.z.append(p[2])
        self.x.append(None); self.y.append(None); self.z.append(None)

    def outline(self, poly, x0, x1):
        """Edges of a (possibly non-convex) y-z profile extruded from x0 to x1."""
        for x in (x0, x1):
            self.add([(x, y, z) for y, z in poly] + [(x, poly[0][0], poly[0][1])])
        for y, z in poly:
            self.add([(x0, y, z), (x1, y, z)])

    def box(self, x0, x1, y0, y1, z0, z1):
        self.outline([(y0, z0), (y1, z0), (y1, z1), (y0, z1)], x0, x1)

    def trace(self, name, color=EDGE, width=1.6, group=None, show=False):
        return go.Scatter3d(x=self.x, y=self.y, z=self.z, mode="lines", name=name, legendgroup=group or name,
                            line=dict(color=color, width=width), hoverinfo="skip", showlegend=show)


# ------------------------------------------------------------ rebar tubes --
def _round_corners(pts, R):
    """Replace each interior corner of a polyline by an arc of centre-line radius R."""
    P = [np.array(p, float) for p in pts]
    if len(P) < 3 or R <= 0:
        return P
    out = [P[0]]
    for a, b, c in zip(P[:-2], P[1:-1], P[2:]):
        u1, u2 = b - a, c - b
        l1, l2 = np.linalg.norm(u1), np.linalg.norm(u2)
        if l1 < 1e-9 or l2 < 1e-9:
            continue
        u1, u2 = u1 / l1, u2 / l2
        cosang = float(np.clip(u1 @ u2, -1, 1))
        th = math.acos(cosang)                      # turning angle
        if th < 1e-3:
            out.append(b); continue
        r = min(R, 0.45 * min(l1, l2) / max(math.tan(th / 2), 1e-6))
        tl = r * math.tan(th / 2)
        p1 = b - u1 * tl
        nrm = u2 - u1 * cosang
        nrm /= np.linalg.norm(nrm)
        ctr = p1 + nrm * r
        k = max(2, int(math.ceil(th / (math.pi / 10))))
        for q in range(k + 1):
            ph = th * q / k
            out.append(ctr + r * (-nrm * math.cos(ph) + u1 * math.sin(ph)))
    out.append(P[-1])
    return out


class Bars:
    """Collects bars as tubes (true diameter) into one Mesh3d."""

    SIDES = 7

    def __init__(self):
        self.V, self.F, self.n = [], [], 0

    def add(self, pts, dia_mm, bend=True):
        r = dia_mm / 2000.0
        R = (DT.mandrel(dia_mm) / 2 + dia_mm / 2) / 1000.0 if bend else 0
        P = np.array(_round_corners(pts, R) if len(pts) > 2 else [np.array(p, float) for p in pts])
        keep = [0] + [i for i in range(1, len(P)) if np.linalg.norm(P[i] - P[i - 1]) > 1e-6]
        P = P[keep]
        if len(P) < 2:
            return
        T = np.diff(P, axis=0)
        T = np.vstack([T[0], (T[:-1] + T[1:]) / 2, T[-1]]) if len(P) > 2 else np.vstack([T[0], T[0]])
        T /= np.linalg.norm(T, axis=1)[:, None]
        ref = np.array([0, 0, 1.0]) if abs(T[0][2]) < 0.9 else np.array([1.0, 0, 0])
        N = np.cross(T[0], ref); N /= np.linalg.norm(N)
        ang = np.linspace(0, 2 * math.pi, self.SIDES, endpoint=False)
        rings = []
        for i, p in enumerate(P):
            if i:
                N = N - (N @ T[i]) * T[i]          # parallel transport
                nn = np.linalg.norm(N)
                N = N / nn if nn > 1e-9 else np.cross(T[i], ref) / np.linalg.norm(np.cross(T[i], ref))
            Bv = np.cross(T[i], N)
            rings.append(p + r * (np.outer(np.cos(ang), N) + np.outer(np.sin(ang), Bv)))
        V = np.vstack(rings)
        m, s = len(P), self.SIDES
        i0 = np.arange(m - 1)[:, None] * s + np.arange(s)[None, :]
        i1 = np.arange(m - 1)[:, None] * s + (np.arange(s)[None, :] + 1) % s
        a, b, c, d = i0, i1, i1 + s, i0 + s
        F = np.vstack([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])
        self.V.append(V); self.F.append(F + self.n); self.n += len(V)

    def trace(self, name, color, hover):
        if not self.V:
            return None
        V, F = np.vstack(self.V), np.vstack(self.F)
        return go.Mesh3d(x=V[:, 0], y=V[:, 1], z=V[:, 2], i=F[:, 0], j=F[:, 1], k=F[:, 2], color=color,
                         name=name, legendgroup=name, flatshading=False, hovertext=hover, hoverinfo="text",
                         lighting=dict(ambient=0.45, diffuse=0.85, specular=0.55, roughness=0.35, fresnel=0.2),
                         lightposition=dict(x=-2000, y=-3000, z=5000), showlegend=True)


def coupler_points(G):
    """Centres of the couplers in the girder bottom bars."""
    out = []
    for y0 in G["ys"]:
        for r, n in enumerate(G["rows"]):
            sp = G["seps"].get(f"{G['rowmark'][r]}:{r}")
            if sp and sp["type"] == "coupler":
                for q in range(n):
                    y = y0 + G["ycol"][r][q]
                    out += [(x, y, G["zrow"][r]) for x in sp["AB"[(q + r) % 2]]]
    return out


# ------------------------------------------------------------------ model --
def build_model(inp, res, tracks, vehicle=None, layers=None, view="Whole span", x_range=None):
    """Plotly figure of the deck. layers: names from LAYERS. view: one of VIEWS (or give x_range)."""
    layers = set(DEFAULT_LAYERS if layers is None else layers)
    s, g, c, k_, dtl = res["slab"], res["girders"], res["cross"], res["cantilever"], res["detailing"]
    mm = 1e-3
    L, D, t = inp.span, inp.girder_depth, inp.slab_thickness
    t0 = inp.cantilever_root_thickness
    bw, W, e = inp.girder_width, inp.overall_width / 2, inp.girder_end_projection
    xs = inp.girder_positions()
    hc = min(0.15, 0.25 * (inp.girder_spacing - bw))           # fillet (haunch) at the web-slab junction
    if x_range is None:
        x_range = {"Whole span": (-e, L + e), "Support zone (first 6 m)": (-e, min(6.0, L / 2)),
                   "Middle 4 m": (L / 2 - 2, L / 2 + 2),
                   "Cross-section at mid-span (1 m)": (L / 2 - 0.5, L / 2 + 0.5)}.get(view, (-e, L + e))
    X0, X1 = x_range
    clipx = lambda a, b: (max(a, X0), min(b, X1)) if min(b, X1) > max(a, X0) else None
    rebar_on = bool(layers & set(COLORS))
    fig = go.Figure()

    # ------------------------------------------------------------ concrete --
    cgw = inp.cross_girder_width
    n_cg = round(L / inp.cross_girder_spacing)
    cg_pos = [min(max(i * L / n_cg, cgw / 2 - e + 0.05), L + e - cgw / 2 - 0.05) for i in range(n_cg + 1)]
    if "Concrete" in layers:
        op = 0.13 if rebar_on else 1.0
        sol, kerb, wcm, brg, ed = Solid(), Solid(), Solid(), Solid(), Edges()
        cx = clipx(-e, L + e)
        if cx:
            a_, b_ = cx
            yl, yr = xs[0] - bw / 2, xs[-1] + bw / 2
            sol.prism([(yl, D - t), (yr, D - t), (yr, D), (yl, D)], a_, b_)                 # slab between outer faces
            sol.prism([(-W, D - t), (yl, D - t0), (yl, D), (-W, D)], a_, b_)               # tapered cantilevers
            sol.prism([(yr, D - t0), (W, D - t), (W, D), (yr, D)], a_, b_)
            for i, y in enumerate(xs):
                sol.prism([(y - bw / 2, 0), (y + bw / 2, 0), (y + bw / 2, D - t), (y - bw / 2, D - t)], a_, b_)
                if i > 0:
                    sol.prism([(y - bw / 2, D - t - hc), (y - bw / 2, D - t), (y - bw / 2 - hc, D - t)], a_, b_)
                if i < len(xs) - 1:
                    sol.prism([(y + bw / 2, D - t - hc), (y + bw / 2 + hc, D - t), (y + bw / 2, D - t)], a_, b_)
            # outer profile for the edges (as Revit joins the parts)
            prof = [(-W, D), (W, D), (W, D - t), (yr, D - t0)]
            for i in range(len(xs) - 1, -1, -1):
                y = xs[i]
                prof += [(y + bw / 2, 0), (y - bw / 2, 0)]
                if i > 0:
                    prof += [(y - bw / 2, D - t - hc), (y - bw / 2 - hc, D - t), (xs[i - 1] + bw / 2 + hc, D - t),
                             (xs[i - 1] + bw / 2, D - t - hc)]
            prof += [(yl, D - t0), (-W, D - t)]
            ed.outline(prof, a_, b_)
            for side in (-1, 1):                                                       # crash barriers
                if inp.edge == "kerb":
                    y0, y1 = (-W, -W + inp.edge_width) if side < 0 else (W - inp.edge_width, W)
                    kerb.box(a_, b_, y0, y1, D, D + inp.edge_height)
                    ed.box(a_, b_, y0, y1, D, D + inp.edge_height)
                    continue
                zj = inp.wearing_coat + BR.JOINT_ABOVE_ROAD                             # panel joints, open above this level
                n_, Lp_ = BR.panels(inp)
                cuts = [a_] + [v for i in range(1, n_) for v in (-e + i * Lp_ - 0.01, -e + i * Lp_ + 0.01) if a_ < v < b_] + [b_]
                flip = lambda P: [(side * (W - u), D + z) for u, z in P]
                for part in BR.convex_parts(inp):
                    kerb.prism(flip(part), a_, b_) if len(cuts) == 2 else [kerb.prism(flip(part), p_, q_) for p_, q_ in zip(cuts[::2], cuts[1::2])]
                pr = BR.profile(inp)
                if len(cuts) > 2:
                    for p_, q_ in zip(cuts[1:-1:2], cuts[2:-1:2]):                      # solid strip under the joint
                        kerb.box(p_, q_, *sorted((side * (W - BR.EDGE_GAP), side * (W - BR.WIDTH))), D, D + zj)
                for p_, q_ in zip(cuts[::2], cuts[1::2]):
                    ed.outline(flip(pr), p_, q_)
            wcm.box(a_, b_, -inp.carriageway / 2, inp.carriageway / 2, D, D + inp.wearing_coat)
        for p in cg_pos:                                                               # cross girders
            cl = clipx(p - cgw / 2, p + cgw / 2)
            if not cl:
                continue
            for ya, yb in zip(xs[:-1], xs[1:]):
                y0, y1 = ya + bw / 2, yb - bw / 2
                sol.box(cl[0], cl[1], y0, y1, D - inp.cross_girder_depth, D - t)
                ed.add([(cl[0], y0, D - inp.cross_girder_depth), (cl[0], y1, D - inp.cross_girder_depth),
                        (cl[1], y1, D - inp.cross_girder_depth), (cl[1], y0, D - inp.cross_girder_depth),
                        (cl[0], y0, D - inp.cross_girder_depth)])
                for yy in (y0, y1):
                    for xx in cl:
                        ed.add([(xx, yy, D - inp.cross_girder_depth), (xx, yy, D - t - hc)])
        for xb in (0.0, L):                                                            # bearings
            cl = clipx(xb - inp.bearing_length / 2, xb + inp.bearing_length / 2)
            if cl:
                for y in xs:
                    brg.box(cl[0], cl[1], y - bw / 2 - 0.05, y + bw / 2 + 0.05, -0.06, 0)
                    ed.box(cl[0], cl[1], y - bw / 2 - 0.05, y + bw / 2 + 0.05, -0.06, 0)
        for tr in (sol.trace("Concrete", CONCRETE, op, "Concrete"), kerb.trace("Crash barriers", "#c4c4bf", op, "Concrete"),
                   wcm.trace("Wearing coat", ASPHALT, min(1, op + 0.2), "Concrete"), brg.trace("Bearings", BEARING, 1, "Concrete")):
            if tr is not None:
                tr.showlegend = tr.name == "Concrete"
                fig.add_trace(tr)
        fig.add_trace(ed.trace("Concrete edges", EDGE, 1.4 if rebar_on else 1.8, "Concrete"))

    def cut_seg(pts):
        """Clip a polyline to the visible x range, like a section box. Returns the visible part or None."""
        out = []
        for p, q in zip(pts[:-1], pts[1:]):
            (xp, yp, zp), (xq, yq, zq) = p, q
            lo, hi = min(xp, xq), max(xp, xq)
            if hi < X0 or lo > X1:
                continue
            def at(xx):
                f = 0.0 if abs(xq - xp) < 1e-12 else (xx - xp) / (xq - xp)
                return (xx, yp + f * (yq - yp), zp + f * (zq - zp))
            a1 = p if X0 <= xp <= X1 else at(min(max(xp, X0), X1))
            b1 = q if X0 <= xq <= X1 else at(min(max(xq, X0), X1))
            if not out or np.linalg.norm(np.subtract(out[-1], a1)) > 1e-9:
                if out:
                    return out if len(out) > 1 else None      # only one visible piece is kept per bar
                out.append(a1)
            out.append(b1)
        return out if len(out) > 1 else None

    # reinforcement: the bars of rebar_layout, as counted in the bar bending schedule
    G = dtl["geo"]
    sched = {}
    for r_ in dtl["schedule"]:
        sched.setdefault(r_["Mark"].rstrip("abcdefgh"), r_)
    names = {}
    for b_ in dtl["bars"]:
        if b_["layer"] in layers:
            names.setdefault(b_["layer"], []).append(b_)
    for lay in COLORS:
        bars, marks = Bars(), []
        for b_ in names.get(lay, []):
            if b_["geom"]["type"] == "link" or abs(b_["pts"][0][0] - b_["pts"][-1][0]) < 0.03:      # across the span: in or out
                pts = b_["pts"] if X0 - 1e-6 <= b_["pts"][0][0] <= X1 + 1e-6 else None
            else:
                pts = cut_seg(b_["pts"])
            if pts:
                bars.add(pts, b_["dia"])
                if b_["base"] not in marks:
                    marks.append(b_["base"])
        txt = "<br>".join(f"{q}: {sched[q]['Member'].lower()}, {sched[q]['Bar (mm)']} mm"
                          + (f" @ {sched[q]['Spacing (mm)']} mm" if sched[q]["Spacing (mm)"] else "") for q in marks)
        tr = bars.trace(lay, COLORS[lay], f"{lay}<br>{txt}")
        if tr is not None:
            fig.add_trace(tr)
        if lay == "Girder main bars" and lay in layers and G["splice"] == "coupler":
            cp = Bars()
            for x, y, z in coupler_points(G):
                if X0 <= x <= X1:
                    cp.add([(x - 0.035, y, z), (x + 0.035, y, z)], inp.girder_bar_mm * 1.6)
            tr = cp.trace("Couplers", "#222222", "Mechanical coupler (IS 16172)")
            if tr is not None:
                fig.add_trace(tr)

    # -------------------------------------------------------------- vehicle --
    if "Class AA vehicle" in layers and vehicle:
        v = Solid()
        cl = clipx(L / 2 - vehicle["track_length"] / 2, L / 2 + vehicle["track_length"] / 2)
        if cl:
            for y in tracks:
                v.box(cl[0], cl[1], y - vehicle["track_width"] / 2, y + vehicle["track_width"] / 2,
                      D + inp.wearing_coat, D + inp.wearing_coat + 0.3)
            tr = v.trace(f"Class AA tracked ({vehicle['total_load']:.0f} kN)", VEHICLE, 0.9)
            fig.add_trace(tr)

    # ----------------------------------------------------------- dimensions --
    if "Dimensions" in layers:
        dl, tx = Edges(), {"x": [], "y": [], "z": [], "t": []}

        def dim(p, q, txt):
            dl.add([p, q])
            tx["x"].append((p[0] + q[0]) / 2); tx["y"].append((p[1] + q[1]) / 2); tx["z"].append((p[2] + q[2]) / 2 + 0.12)
            tx["t"].append(txt)
        ys = -W - 0.5
        if X1 - X0 > 3:
            dim((max(0, X0), ys, -0.06), (min(L, X1), ys, -0.06), f"{min(L, X1) - max(0, X0):g} m" if (X0, X1) != (-e, L + e) else f"Span {L:g} m (c/c bearings)")
        xd = X0 - 0.4
        dim((xd, -W, D + inp.edge_height + 0.25), (xd, W, D + inp.edge_height + 0.25), f"{2 * W:g} m")
        dim((xd, -W - 0.25, 0), (xd, -W - 0.25, D), f"{D * 1000:.0f}")
        fig.add_trace(dl.trace("Dimensions", "#202124", 1.5, show=True))
        fig.add_trace(go.Scatter3d(x=tx["x"], y=tx["y"], z=tx["z"], text=tx["t"], mode="text", legendgroup="Dimensions",
                                   textfont=dict(size=12, color="#202124"), hoverinfo="skip", showlegend=False))

    span_x = X1 - X0
    eye = (dict(x=-1.55, y=-1.75, z=0.7) if span_x > 8 else dict(x=-1.15, y=-1.75, z=0.55) if span_x > 2
           else dict(x=-1.9, y=-0.55, z=0.35))
    if not rebar_on:                                    # concrete alone: look from below the deck edge, as in a Revit 3D view
        eye = dict(x=eye["x"], y=eye["y"], z=-0.25 if span_x > 2 else 0.1)
    fig.update_layout(
        height=680, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="#ffffff",
        legend=dict(orientation="h", y=0.01, x=0.01, bgcolor="rgba(255,255,255,0.85)", font=dict(size=11),
                    itemclick="toggle", itemdoubleclick="toggleothers"),
        scene=dict(aspectmode="data", bgcolor="#ffffff",
                   xaxis=dict(visible=False), yaxis=dict(visible=False), zaxis=dict(visible=False),
                   camera=dict(eye=eye, center=dict(x=0, y=0, z=-0.08), up=dict(x=0, y=0, z=1),
                               projection=dict(type="perspective"))))
    return fig


def bar_schedule(inp, res):
    """The detailed bar bending schedule (kept for older callers)."""
    return res["detailing"]["schedule"]
