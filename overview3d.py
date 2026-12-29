"""3D analysis view for the Overview tab: the deck with its loads and the grillage results.

Loads (toggle each): self weight, superimposed dead load, and a live load arrangement from
IRC 6 Table 6, placed anywhere along and across the carriageway. Results from analysis.Grillage:
bending moment and shear force diagrams on every girder, the deflected shape (coloured contour),
and bearing reactions, for service (unfactored) or ultimate (factored) combinations.
Live loads are drawn as vehicles (vehicles3d.py) standing on the wheel positions used in the analysis.
simulate=True adds animation frames of the vehicle crossing the bridge, with the envelope.
"""
import numpy as np
import plotly.graph_objects as go

try:
    from . import analysis as AN
    from . import liveload as LL
    from . import vehicles3d as VH
    from . import barrier as BR
except ImportError:
    import analysis as AN
    import liveload as LL
    import vehicles3d as VH
    import barrier as BR

LOAD_DL = "Self weight (DL)"
LOAD_SIDL = "Wearing coat, crash barriers (SIDL)"
LOAD_LL = "Live load"
LOADS = [LOAD_DL, LOAD_SIDL, LOAD_LL]
RESULTS = ["None", "Bending moment", "Shear force", "Deflection"]
LIMITS = ["Service (unfactored)", "Ultimate (factored, IRC 6 Table B.2)"]

C_CONC, C_EDGE, C_ASPH, C_BRG = "#cfcfca", "#5b5f63", "#4d4d4d", "#2f3a45"
C_DL, C_SIDL, C_LL, C_R = "#5c6f82", "#8a6a3f", "#d9480f", "#2b8a3e"
RAINBOW = [[0, "#1d3fbf"], [0.25, "#1fa6d6"], [0.5, "#38b000"], [0.75, "#f2c200"], [1, "#d62828"]]
DIVERGE = [[0, "#1d4ed8"], [0.5, "#f3f4f6"], [1, "#c1121f"]]


def combos_for(inp):
    return LL.combinations(inp.carriageway, heavy=tuple(inp.vehicles), class_a=inp.class_a)


class _Mesh:
    def __init__(self):
        self.v, self.f = [], []

    def prism(self, poly, x0, x1):
        n, b = len(poly), len(self.v)
        for x in (x0, x1):
            self.v += [(x, y, z) for y, z in poly]
        for a in range(1, n - 1):
            self.f += [(b, b + a + 1, b + a), (b + n, b + n + a, b + n + a + 1)]
        for a in range(n):
            c = (a + 1) % n
            self.f += [(b + a, b + c, b + n + c), (b + a, b + n + c, b + n + a)]

    def box(self, x0, x1, y0, y1, z0, z1):
        self.prism([(y0, z0), (y1, z0), (y1, z1), (y0, z1)], x0, x1)


class Scene:
    def __init__(self, inp, res):
        self.inp, self.res = inp, res
        self.G = AN.Grillage(inp)
        dl, self.dl_info = AN.dead_load(inp)
        sd, self.sd_info = AN.sidl(inp)
        self.F_dl, self.F_sd = self.G.load_vector(dl), self.G.load_vector(sd)
        self.u_dl, self.u_sd = self.G.solve(self.F_dl), self.G.solve(self.F_sd)
        self.combos = combos_for(inp)
        self._geom()

    # ------------------------------------------------------------ geometry --
    def _geom(self):
        inp = self.inp
        L, D, t, t0 = inp.span, inp.girder_depth, inp.slab_thickness, inp.cantilever_root_thickness
        bw, W, e = inp.girder_width, inp.overall_width / 2, inp.girder_end_projection
        xs = inp.girder_positions()
        yl, yr = xs[0] - bw / 2, xs[-1] + bw / 2
        xst = [-e] + list(self.G.x) + [L + e]
        slab, gir, cg, k, wc = _Mesh(), _Mesh(), _Mesh(), _Mesh(), _Mesh()
        t1 = D - t - 0.005                                       # just under the slab, so that the faces do not flicker
        for xa, xb in zip(xst[:-1], xst[1:]):
            slab.prism([(yl, D - t), (yr, D - t), (yr, D), (yl, D)], xa, xb)
            slab.prism([(-W, D - t), (yl, D - t0), (yl, D), (-W, D)], xa, xb)
            slab.prism([(yr, D - t0), (W, D - t), (W, D), (yr, D)], xa, xb)
            for y in xs:
                gir.box(xa, xb, y - bw / 2, y + bw / 2, 0, t1)
            for s in (-1, 1):
                for part in BR.convex_parts(inp):
                    k.prism([(s * (W - u), D + 0.005 + z) for u, z in part], xa, xb)
            wc.box(xa, xb, -inp.carriageway / 2, inp.carriageway / 2, D + 0.005, D + inp.wearing_coat)
        E = {"slab": [], "gir": [], "cg": [], "kerb": []}        # outlines, so that every member stands out
        along = lambda y, z: [(x, y, z) for x in xst]
        frame_ = lambda x, y0, y1, z0, z1: [(x, y0, z0), (x, y1, z0), (x, y1, z1), (x, y0, z1), (x, y0, z0)]
        for y in xs:
            E["gir"] += [along(y + a, z) for a in (-bw / 2, bw / 2) for z in (0, t1)] + [frame_(x, y - bw / 2, y + bw / 2, 0, t1) for x in (-e, L + e)]
        for s in (-1, 1):
            y0 = s * W
            pr = [(s * (W - u), D + z) for u, z in BR.profile(inp)]
            E["kerb"] += [along(y, z) for y, z in pr[1:]] + [[(x, y, z) for y, z in pr + pr[:1]] for x in (-e, L + e)]
            n_, Lp_ = BR.panels(inp)
            E["kerb"] += [[(-e + i * Lp_, y, max(z, D + inp.wearing_coat + 0.025)) for y, z in pr + pr[:1]] for i in range(1, n_)]   # panel joints
            E["slab"] += [along(y0, D - t), along(y0, D)]
        for x in (-e, L + e):
            E["slab"] += [[(x, -W, D), (x, -W, D - t), (x, yl, D - t0), (x, yr, D - t0), (x, W, D - t), (x, W, D)]]
        for xc in AN.cross_girder_stations(inp):
            xa = min(max(xc - inp.cross_girder_width / 2, -e + 0.02), L + e - inp.cross_girder_width - 0.02)
            xb, z0 = xa + inp.cross_girder_width, D - inp.cross_girder_depth
            for ya, yb in zip(xs[:-1], xs[1:]):
                a, b = ya + bw / 2, yb - bw / 2
                cg.box(xa, xb, a, b, z0, t1)
                E["cg"] += [frame_(xa, a, b, z0, t1), frame_(xb, a, b, z0, t1)] + [[(xa, y, z), (xb, y, z)] for y in (a, b) for z in (z0, t1)]
        # (corners, faces, name, colour, see-through value, outline)
        self.meshes = [(np.array(mm.v), np.array(mm.f), name, col, op, E.get(key))
                       for mm, name, col, op, key in ((cg, "Cross girders", C_CONC, 1.0, "cg"), (gir, "Main girders", C_CONC, 0.30, "gir"),
                                                      (k, "Crash barriers", "#c2c2bd", 0.55, "kerb"), (slab, "Deck slab", C_CONC, 0.10, "slab"),
                                                      (wc, "Wearing coat", C_ASPH, 0.20, None))]
        self.top = D + inp.wearing_coat

    # ------------------------------------------------------------- loading --
    def placements(self, combo):
        return LL.placements(combo.vehicles, self.inp.carriageway)

    def live(self, combo, place_index, x_front, impact=True):
        group = self.placements(combo)[place_index]
        L = self.inp.span
        patches = AN.vehicle_patches(group, x_front, L)
        f = {v.key: (1 + (v.impact(L) if impact else 0)) * combo.reduction for v, _ in group}
        patches = [(xc, yc, bl, wl, P * f[v.key], v) for xc, yc, bl, wl, P, v in patches]
        F = self.G.load_vector(AN.patch_points(patches, L))
        return group, patches, F, self.G.solve(F)

    def default_front(self, combo, place_index):
        """Front axle position that puts the first vehicle's load centroid at mid-span."""
        v, _ = self.placements(combo)[place_index][0]
        xc = sum(x * p for x, p, _, _ in v.axles) / v.total
        return self.inp.span / 2 + xc

    def crossing(self, combo, place_index):
        group = self.placements(combo)[place_index]
        return 0.0, self.inp.span + AN.vehicle_length(group)

    # -------------------------------------------------------------- figure --
    def figure(self, loads, combo=None, place_index=0, x_front=None, limit=LIMITS[0], result="Bending moment",
               reactions=True, impact=True, simulate=False, n_frames=None, arrows=True):
        inp, G = self.inp, self.G
        L = inp.span
        uls = limit == LIMITS[1]
        gD, gS, gL = (1.35, inp.gamma_surfacing_uls, 1.5) if uls else (1.0, 1.0, 1.0)
        live_on = LOAD_LL in loads and combo is not None
        self._loads_txt = [n for k, n in ((LOAD_DL, "self weight"), (LOAD_SIDL, "wearing coat, crash barriers")) if k in loads]
        if x_front is None and live_on:
            x_front = self.default_front(combo, place_index)
        self.arrows, self.fleet = arrows, None
        self.road = max(4.0, 0.18 * L) if live_on else 0.0                      # length of approach road drawn at each end
        base_F = np.zeros_like(self.F_dl)
        base_u = np.zeros_like(self.u_dl)
        if LOAD_DL in loads:
            base_F += gD * self.F_dl; base_u += gD * self.u_dl
        if LOAD_SIDL in loads:
            base_F += gS * self.F_sd; base_u += gS * self.u_sd

        def state(xf):
            if live_on:
                group, patches, F, u = self.live(combo, place_index, xf, impact)
                return group, patches, G.results(base_u + gL * u, base_F + gL * F)
            return None, [], G.results(base_u, base_F)

        if simulate and live_on:
            x0, x1 = self.crossing(combo, place_index)
            xs_f = list(np.linspace(x0, x1, n_frames or int(min(60, max(30, (x1 - x0) / 0.6)))))
        else:
            xs_f = [x_front]
        if live_on:
            self.fleet = VH.Fleet(self.placements(combo)[place_index], xs_f[0], xs_f[-1], -self.road, L + self.road)
        states = [state(xf) for xf in xs_f]
        key = {"Bending moment": "M", "Shear force": "V", "Deflection": "w"}.get(result)
        env = None
        if key:
            arr = np.array([s[2][key] for s in states])              # frames x girders x stations
            env = (arr.max(axis=0), arr.min(axis=0))
        allw = np.array([s[2]["grid_w"] for s in states])
        wmax = max(float(np.abs(allw).max()), 1e-6)
        exag = 0.035 * L / wmax if result == "Deflection" else 0.0
        vmax_all = max(float(np.abs(env[0]).max()), float(np.abs(env[1]).max()), 1e-6) if env else 1.0
        dscale = max(1.4, 0.11 * L) / vmax_all if key in ("M", "V") else 0
        vneg = max(0.0, -float(env[1].min())) if key in ("M", "V") else 0
        zbase = -0.25 - vneg * dscale

        frames_data, scene_ann = [], []
        for s_, xf in zip(states, xs_f):
            frames_data.append(self._traces(loads, s_, xf, key, exag, dscale, zbase, vmax_all, env, reactions,
                                            gD, gS, gL, combo, impact, simulate))
            scene_ann.append(self._ann)
        fig = go.Figure(data=frames_data[0])
        notes = [self._note(s, xf, key, limit, combo, exag) for s, xf in zip(states, xs_f)]
        fig.update_layout(annotations=[notes[0]], scene_annotations=scene_ann[0])
        if simulate and live_on:
            # without deformation the deck, dead loads and labels do not move: leave them out of the frames
            keep = [i for i, tr in enumerate(frames_data[0]) if exag > 0 or tr.meta != "static"]
            for d in frames_data[1:]:                            # faces and colours of the vehicles never change: send them once
                for i, tr in enumerate(d):
                    if tr.meta == "vehicles":
                        d[i] = go.Mesh3d(x=tr.x, y=tr.y, z=tr.z, meta="vehicles")
            fig.frames = [go.Frame(data=[d[i] for i in keep], traces=keep, name=f"{xf:.1f}",
                                   layout=go.Layout(annotations=[nt], scene=dict(annotations=sa)))
                          for d, xf, nt, sa in zip(frames_data, xs_f, notes, scene_ann)]
            anim = {"frame": {"duration": 110, "redraw": True}, "mode": "immediate", "transition": {"duration": 0},
                    "fromcurrent": True}
            fig.update_layout(
                updatemenus=[dict(type="buttons", direction="left", x=0.01, y=0.0, xanchor="left", yanchor="bottom",
                                  pad=dict(r=6, t=6), showactive=False,
                                  buttons=[dict(label="▶ Play", method="animate", args=[None, anim]),
                                           dict(label="❚❚ Pause", method="animate",
                                                args=[[None], {"frame": {"duration": 0, "redraw": False},
                                                               "mode": "immediate"}])])],
                sliders=[dict(active=0, x=0.17, y=0.0, len=0.8, xanchor="left", yanchor="bottom",
                              currentvalue=dict(prefix="Front axle at ", suffix=" m", font=dict(size=12)),
                              pad=dict(t=6, b=4),
                              steps=[dict(label=f"{xf:.1f}", method="animate",
                                          args=[[f"{xf:.1f}"], {"frame": {"duration": 0, "redraw": True},
                                                                "mode": "immediate", "transition": {"duration": 0}}])
                                     for xf in xs_f])])
        # fixed limits: the picture keeps its size while vehicles come and go, and ends where the approach road ends
        W_, e_ = inp.overall_width / 2, inp.girder_end_projection
        zlo = min(-1.7, zbase - max(0.0, float(env[0].max())) * dscale - 0.8 if key in ("M", "V") else -1.0 - (0.035 * L if exag else 0))
        zhi = self.top + 5.4 + (1.8 if arrows and live_on else 0) if live_on else inp.girder_depth + 1.8
        xr = [-self.road, L + self.road] if live_on else [-e_ - 1.0, L + e_ + 1.0]
        yr = [-W_ - 1.2, W_ + 1.2]
        # true proportions from the fixed limits (plotly's own "data" setting stretches the bridge when a long vehicle passes)
        k = 4.4 / max(xr[1] - xr[0], 1.6 * (yr[1] - yr[0]))
        fig.update_scenes(xaxis_range=xr, yaxis_range=yr, zaxis_range=[zlo, zhi], aspectmode="manual",
                          aspectratio=dict(x=k * (xr[1] - xr[0]), y=k * (yr[1] - yr[0]), z=k * (zhi - zlo)))
        fig.update_layout(
            height=640, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="#ffffff", showlegend=True,
            legend=dict(orientation="h", x=0.01, y=0.13 if (simulate and live_on) else 0.0, yanchor="bottom",
                        bgcolor="rgba(255,255,255,0.8)", font=dict(size=11)),
            scene=dict(domain=dict(x=[0, 1], y=[0.12 if simulate and live_on else 0.04, 1]), bgcolor="#ffffff", xaxis=dict(visible=False), yaxis=dict(visible=False),
                       zaxis=dict(visible=False),
                       camera=dict(eye=dict(x=-1.43, y=-3.27, z=1.61), center=dict(x=0, y=0, z=-0.22))),
            uirevision="analysis")
        summary = self._summary(states, xs_f, simulate and live_on)
        return fig, summary

    # ------------------------------------------------------------- pieces --
    def _w(self, r, x, y):
        return self.G.deflection_at(r["grid_w"], x, y)

    def _arrows(self, pts, length, color, name, r, exag, group):
        """Downward arrows ending on the (deformed) deck at points (x, y, z_on_deck)."""
        empty = not pts
        if empty:                                   # keep the trace (animation frames need a fixed set)
            pts = [(self.inp.span / 2, 0.0, self.inp.girder_depth / 2)]
            length = 0
        x = np.array([p[0] for p in pts]); y = np.array([p[1] for p in pts]); z = np.array([p[2] for p in pts])
        z = z - exag * self._w(r, x, y)
        ln = np.broadcast_to(np.asarray(length, float), x.shape)
        lx, ly, lz = [], [], []
        for xi, yi, zi, li in zip(x, y, z, ln):
            if not empty:
                lx += [xi, xi, None]; ly += [yi, yi, None]; lz += [zi + li, zi + 0.12, None]
        lx, ly, lz = lx or [None], ly or [None], lz or [None]
        shafts = go.Scatter3d(x=lx, y=ly, z=lz, mode="lines", line=dict(color=color, width=3), name=name,
                              legendgroup=group, hoverinfo="skip", showlegend=True)
        heads = go.Cone(x=x, y=y, z=z, u=0 * x, v=0 * x, w=-np.ones_like(x) * (0 if empty else 1), anchor="tip", sizemode="absolute",
                        sizeref=0.12, colorscale=[[0, color], [1, color]], showscale=False, hoverinfo="skip",
                        name=name, legendgroup=group, showlegend=False)
        return [shafts, heads]

    def _traces(self, loads, st_, xf, key, exag, dscale, zbase, vmax, env, reactions, gD, gS, gL, combo, impact,
                simulate):
        inp, G = self.inp, self.G
        group, patches, r = st_
        L, D, W = inp.span, inp.girder_depth, inp.overall_width / 2
        out = []
        self._ann = []
        # concrete (deformed when showing deflection), coloured by deflection
        for v, f, name, col, op, edges in self.meshes:
            dz = self._w(r, v[:, 0], v[:, 1])
            z = v[:, 2] - exag * dz
            kw = dict(color=col)
            if key == "w" and name in ("Main girders", "Deck slab", "Cross girders"):
                kw = dict(intensity=dz * 1000, colorscale=RAINBOW, cmin=0, cmax=float(env[0].max()), showscale=name == "Main girders",
                          colorbar=dict(title=dict(text="Deflection<br>(mm)", side="top"), len=0.55, x=0.98, thickness=14))
            if key == "w":
                op = {"Main girders": 0.75, "Deck slab": 0.35, "Wearing coat": 0.10}.get(name, op)
            out.append(go.Mesh3d(x=v[:, 0], y=v[:, 1], z=z, i=f[:, 0], j=f[:, 1], k=f[:, 2], opacity=op, name=name,
                                 flatshading=True, hoverinfo="skip", showlegend=True, legendgroup=name,
                                 lighting=dict(ambient=0.65, diffuse=0.65, specular=0.05, roughness=0.9),
                                 lightposition=dict(x=-2000, y=-3000, z=5000), meta="static", **kw))
            if edges:
                q = np.array([p for ln in edges for p in list(ln) + [(np.nan,) * 3]], float)
                qz = q[:, 2] - exag * np.nan_to_num(self._w(r, np.nan_to_num(q[:, 0]), np.nan_to_num(q[:, 1]))) if exag else q[:, 2]
                out.append(go.Scatter3d(x=q[:, 0], y=q[:, 1], z=qz, mode="lines", line=dict(color="#2f3439" if name == "Cross girders" else C_EDGE, width=5 if name == "Cross girders" else 2),
                                        hoverinfo="skip", showlegend=False, legendgroup=name, meta="static"))
        # bearings
        b = _Mesh()
        for xb in (0.0, L):
            for y in inp.girder_positions():
                b.box(xb - inp.bearing_length / 2, xb + inp.bearing_length / 2, y - inp.girder_width / 2 - 0.05,
                      y + inp.girder_width / 2 + 0.05, -0.07, 0)
        bv, bf = np.array(b.v), np.array(b.f)
        out.append(go.Mesh3d(x=bv[:, 0], y=bv[:, 1], z=bv[:, 2], i=bf[:, 0], j=bf[:, 1], k=bf[:, 2], color=C_BRG,
                             name="Bearings", hoverinfo="name", showlegend=False, legendgroup="deck",
                             meta="static"))
        # loads
        top = self.top
        if LOAD_DL in loads and self.arrows:
            pts = [(x, y, D) for x in np.linspace(L * 0.06, L * 0.94, 9) for y in inp.girder_positions()]
            out += self._arrows(pts, 0.9, C_DL, f"Self weight {self.dl_info['per_m'] * gD:.0f} kN/m"
                                + (" ×1.35" if gD != 1 else ""), r, exag, "dl")
        n_before = len(out)
        if LOAD_SIDL in loads and self.arrows:
            ys = np.linspace(-inp.carriageway / 2 + 0.4, inp.carriageway / 2 - 0.4, 4)
            pts = [(x, y, top) for x in np.linspace(L * 0.1, L * 0.9, 6) for y in ys]
            pts += [(x, s * (W - inp.edge_cg), D + inp.edge_height) for x in np.linspace(L * 0.1, L * 0.9, 6)
                    for s in (-1, 1)]
            out += self._arrows(pts, 0.55, C_SIDL, f"SIDL: wearing coat {self.sd_info['q_wc']:.2f} kN/m², crash barriers "
                                f"{self.sd_info['w_edge']:.1f} kN/m each"
                                + (f" ×{gS:g}" if gS != 1 else ""), r, exag, "sd")
        for tr in out[n_before - (2 if LOAD_DL in loads and self.arrows else 0):]:
            tr.meta = "static"
        if LOAD_LL in loads and combo is not None:
            # approach road at both ends
            rd = _Mesh()
            for xa, xb in ((-self.road + 0.02, -inp.girder_end_projection - 0.03), (L + inp.girder_end_projection + 0.03, L + self.road - 0.02)):
                rd.box(xa, xb, -W, W, top - 0.10, top - 0.01)
            rv, rf = np.array(rd.v), np.array(rd.f)
            out.append(go.Mesh3d(x=rv[:, 0], y=rv[:, 1], z=rv[:, 2], i=rf[:, 0], j=rf[:, 1], k=rf[:, 2], color="#aab0b6", opacity=0.10,
                                 flatshading=True, name="Approach road", hoverinfo="skip", showlegend=False, meta="static"))
            # the vehicles, wheels on the contact areas used in the analysis
            sink = (lambda x, y: np.where((x < 0) | (x > L), 0.0, exag * self._w(r, x, y))) if exag else None
            fl, on = self.fleet, [p for p in patches if 0 <= p[0] <= L]
            if fl.ok:
                P_ = fl.at(xf, sink).astype("float32")
                out.append(go.Mesh3d(x=P_[:, 0], y=P_[:, 1], z=P_[:, 2] + top, i=fl.F[:, 0], j=fl.F[:, 1], k=fl.F[:, 2], facecolor=fl.C,
                                     flatshading=True, name="Vehicle", hoverinfo="skip", showlegend=False, legendgroup="ll", meta="vehicles",
                                     opacity=0.45 if self.arrows else 1.0,
                                     lighting=dict(ambient=0.62, diffuse=0.75, specular=0.12, roughness=0.7, facenormalsepsilon=0),
                                     lightposition=dict(x=-2000, y=-3000, z=5000)))
            if self.arrows:
                Pm = max([p[4] for p in on], default=1)
                imp = f" incl. impact" if impact else ""
                out += self._arrows([(p[0], p[1], top) for p in on], [3.6 + 1.5 * p[4] / Pm for p in on] if on else 0, C_LL,
                                    f"{combo.name}{imp}" + (" ×1.5" if gL != 1 else "")
                                    + (f", ×{combo.reduction:g} (Table 8)" if combo.reduction != 1 else ""), r, exag, "ll")
            # vehicle labels
            tx, ty, tz, tt = [], [], [], []
            for k_, (v, y0) in enumerate(group or []):
                mine = [p for p in on if p[5] is v and y0 - 0.01 <= p[1] <= y0 + v.width + 0.01]      # this lane only
                xs_v = [p[0] for p in mine]
                if xs_v:
                    P_on = sum(p[4] for p in mine)
                    tx.append(np.mean(xs_v) + 5.0 * (k_ - (len(group) - 1) / 2)); ty.append(y0 + v.width / 2); tz.append(top + fl.height.get(id(v), 2.2) + (2.2 if self.arrows else 1.0))
                    tt.append(f"<b>{v.name}</b><br>{P_on:.0f} kN on span")
            self._label(tx, ty, tz, tt, C_LL, 13)
        # result diagrams
        names = [f"G{j + 1}" for j in range(inp.n_girders)]
        if key in ("M", "V"):
            unit = "kN·m" if key == "M" else "kN"
            x = G.x
            mv, mf, inten, hov = [], [], [], []
            lx, ly, lz = [], [], []
            ex, ey, ez = [], [], []
            tx, ty, tz, tt = [], [], [], []
            for j, y in enumerate(self.inp.girder_positions()):
                val = r[key][j]
                b0 = len(mv)
                for xi, vi in zip(x, val):
                    mv += [(xi, y, zbase), (xi, y, zbase - vi * dscale)]
                    inten += [vi, vi]
                    hov += [f"{names[j]}  x = {xi:.2f} m<br>{'M' if key == 'M' else 'V'} = {vi:.0f} {unit}"] * 2
                for i in range(len(x) - 1):
                    a = b0 + 2 * i
                    mf += [(a, a + 1, a + 3), (a, a + 3, a + 2)]
                lx += list(x) + [None]; ly += [y] * len(x) + [None]; lz += list(zbase - val * dscale) + [None]
                lx += [x[0], x[-1], None]; ly += [y, y, None]; lz += [zbase, zbase, None]
                if simulate and env is not None:
                    for e_ in (env[0][j], env[1][j]):
                        if np.abs(e_).max() > 1e-6:
                            ex += list(x) + [None]; ey += [y] * len(x) + [None]; ez += list(zbase - e_ * dscale) + [None]
                ip = int(np.argmax(val)) if key == "M" else int(np.argmax(np.abs(val)))
                tx.append(x[ip]); ty.append(y); tz.append(zbase - val[ip] * dscale - 0.35 * np.sign(val[ip] or 1))
                tt.append(f"<b>{names[j]}</b> {val[ip]:.0f}")
            mv = np.array(mv); mf = np.array(mf)
            cmax = vmax
            out.append(go.Mesh3d(x=mv[:, 0], y=mv[:, 1], z=mv[:, 2], i=mf[:, 0], j=mf[:, 1], k=mf[:, 2],
                                 intensity=inten, colorscale=DIVERGE, cmin=-cmax, cmax=cmax, opacity=0.85,
                                 hovertext=hov, hoverinfo="text", flatshading=True,
                                 name="Bending moment" if key == "M" else "Shear force", showlegend=True,
                                 colorbar=dict(title=dict(text=("Moment<br>(kN·m)" if key == "M" else "Shear<br>(kN)"),
                                                          side="top"), len=0.55, x=0.98, thickness=14),
                                 lighting=dict(ambient=0.9, diffuse=0.2, specular=0)))
            out.append(go.Scatter3d(x=lx, y=ly, z=lz, mode="lines", line=dict(color="#343a40", width=2.5),
                                    hoverinfo="skip", showlegend=False))
            out.append(go.Scatter3d(x=ex or [None], y=ey or [None], z=ez or [None], mode="lines",
                                    line=dict(color="#7048e8", width=3, dash="dash"),
                                    name="Envelope of the crossing", hoverinfo="skip",
                                    showlegend=bool(simulate and env is not None)))
            self._label(tx, ty, tz, tt, "#111", 13)
        elif key == "w":
            tx, ty, tz, tt = [], [], [], []
            for j, y in enumerate(inp.girder_positions()):
                w = r["w"][j]; ip = int(np.argmax(w))
                tx.append(G.x[ip]); ty.append(y); tz.append(-0.45 - exag * w[ip] / 1000)
                tt.append(f"<b>{names[j]}</b> {w[ip]:.1f} mm")
            self._label(tx, ty, tz, tt, "#111", 13)
        # reactions
        if reactions:
            rx, ry, rz, rt = [], [], [], []
            pts = []
            for j, y in enumerate(inp.girder_positions()):
                for xb, R in zip((0.0, L), r["R"][j]):
                    pts.append((xb, y, R))
            lx, ly, lz = [], [], []
            out_x = 0.55
            for xb, y, R in pts:
                lx += [xb, xb, None]; ly += [y, y, None]; lz += [-0.85, -0.2, None]
                rx.append(xb - out_x if xb < L / 2 else xb + out_x); ry.append(y); rz.append(-0.55)
                rt.append(f"{R:.0f} kN")
            out.append(go.Scatter3d(x=lx, y=ly, z=lz, mode="lines", line=dict(color=C_R, width=5),
                                    name="Bearing reactions", hoverinfo="skip", showlegend=True, legendgroup="R"))
            out.append(go.Cone(x=[p[0] for p in pts], y=[p[1] for p in pts], z=[-0.12] * len(pts), u=[0] * len(pts),
                               v=[0] * len(pts), w=[1] * len(pts), anchor="tip", sizemode="absolute", sizeref=0.11,
                               colorscale=[[0, C_R], [1, C_R]], showscale=False, hoverinfo="skip", showlegend=False,
                               legendgroup="R"))
            self._label(rx, ry, rz, rt, C_R, 11)
        # girder names and support labels
        e = inp.girder_end_projection
        out.append(go.Scatter3d(x=[-e - 0.5] * inp.n_girders + [-0.15 * L, 1.15 * L], y=list(inp.girder_positions()) + [inp.girder_positions()[0]] * 2,
                                z=[D / 2] * inp.n_girders + [-1.1, -1.1], text=names + ["Support A", "Support B"],
                                mode="text", textfont=dict(size=11, color="#495057"), hoverinfo="skip",
                                showlegend=False, meta="static"))
        return out

    def _label(self, xs, ys, zs, texts, color, size):
        """Labels as scene annotations: they keep their size when the animation changes them."""
        for x, y, z, t in zip(xs, ys, zs, texts):
            self._ann.append(dict(x=float(x), y=float(y), z=float(z), text=t, showarrow=False,
                                  font=dict(size=size, color=color), bgcolor="rgba(255,255,255,0.6)"))

    def _note(self, st_, xf, key, limit, combo, exag):
        r = st_[2]
        txt = [f"<b>{limit.split(' (')[0]}</b>"]
        if st_[0] is not None:
            txt.append(f"{combo.name}, front axle at {xf:.1f} m")
        if self._loads_txt:
            txt.append("Also acting: " + ", ".join(self._loads_txt))
        if key == "M":
            txt.append("Max moment " + ", ".join(f"G{j + 1} {m.max():.0f}" for j, m in enumerate(r['M'])) + " kN·m")
        elif key == "V":
            txt.append("Max shear " + ", ".join(f"G{j + 1} {np.abs(v).max():.0f}" for j, v in enumerate(r['V'])) + " kN")
        elif key == "w":
            txt.append("Max deflection " + ", ".join(f"G{j + 1} {w.max():.1f}" for j, w in enumerate(r['w']))
                       + f" mm  (shape exaggerated ×{exag:.0f})")
        return dict(text="<br>".join(txt), xref="paper", yref="paper", x=0.01, y=0.99, xanchor="left", yanchor="top",
                    showarrow=False, align="left", font=dict(size=12, color="#212529"),
                    bgcolor="rgba(255,255,255,0.85)", bordercolor="#ced4da", borderwidth=1, borderpad=6)

    def _summary(self, states, xs_f, simulate):
        n = self.inp.n_girders
        rows = []
        for j in range(n):
            Ms = [s[2]["M"][j] for s in states]
            Vs = [s[2]["V"][j] for s in states]
            ws = [s[2]["w"][j] for s in states]
            Rs = [s[2]["R"][j] for s in states]
            kM = int(np.argmax([m.max() for m in Ms])); kV = int(np.argmax([np.abs(v).max() for v in Vs]))
            kw = int(np.argmax([w.max() for w in ws])); kR = int(np.argmax([max(rr) for rr in Rs]))
            m = Ms[kM]
            row = {"Girder": f"G{j + 1}", "Max moment (kN·m)": round(float(m.max())),
                   "at x (m)": round(float(self.G.x[int(np.argmax(m))]), 2),
                   "Max shear (kN)": round(float(np.abs(Vs[kV]).max())),
                   "Max deflection (mm)": round(float(ws[kw].max()), 2),
                   "Reaction A (kN)": round(float(Rs[kR][0])), "Reaction B (kN)": round(float(Rs[kR][1]))}
            if simulate:
                row["Moment governs with front axle at (m)"] = round(float(xs_f[kM]), 1)
            rows.append(row)
        trace = None
        if simulate:
            mid = self.G.nx // 2
            trace = {"x": [round(float(x), 2) for x in xs_f],
                     **{f"G{j + 1}": [float(s[2]["M"][j][mid]) for s in states] for j in range(n)}}
        return {"rows": rows, "midspan_moment_vs_position": trace}
