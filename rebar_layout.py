"""Where every bar of the superstructure sits. The bar bending schedule, the 3D model and the shop drawings
are all made from this one list, so bar numbers, lengths and positions cannot disagree.

Axes (metres): x along the span (0 and L = bearing centre lines), y across (0 = bridge axis), z up
(0 = girder soffit). Positions are bar centre lines; corners are given as points, bends are added when drawn.
"""
import math

try:
    from . import detailing as DT
    from . import barrier as BR
except ImportError:
    import detailing as DT
    import barrier as BR

END_COVER = 0.05            # concrete end to bar end (m)
COUPLER_DIA = 1.6           # outside diameter of a coupler / bar diameter (typical; maker's data governs)


def spread(a, b, sp):
    """Bar positions from a to b at spacing sp, centred so both end gaps are equal."""
    n = int(math.floor((b - a) / sp + 1e-9)) + 1
    off = ((b - a) - (n - 1) * sp) / 2
    return [a + off + i * sp for i in range(n)]


def lap_gap(inp, g):
    """Clear distance (mm) from a side-by-side lapped pair of girder bars to the next bar in the row."""
    n, p = g["per_row"], inp.girder_bar_mm
    av = inp.girder_width * 1000 - 2 * (inp.girder_clear_cover_mm + inp.stirrup_bar_mm) - p
    return (av / (n - 1) if n > 1 else av) - 2 * p


def splice_type(inp, g):
    """'lap' or 'coupler' for the girder bottom bars. 'auto' laps them only where a lapped pair leaves the clear
    gap of IRC 112 Cl. 15.2.1(2) to the next bar."""
    if inp.girder_splice in ("lap", "coupler"):
        return inp.girder_splice
    return "lap" if lap_gap(inp, g) >= g["gap"] - 1e-6 else "coupler"


def row_columns(n, full):
    """Bars of a part-filled row stand over the columns of the full rows: outer pairs first, a single bar in the middle."""
    pick, lo, hi = [], 0, len(full) - 1
    while n >= 2 and lo < hi:
        pick += [lo, hi]; lo += 1; hi -= 1; n -= 2
    if n:
        pick.append((len(full) - 1) // 2 if (len(full) - 1) // 2 not in pick else lo)
    return [full[i] for i in sorted(pick)]


def geometry(inp, res, dtl):
    """Levels and offsets used by every view (m)."""
    mm = 1e-3
    g, c, s = res["girders"], res["cross"], res["slab"]
    L, D, t, bw = inp.span, inp.girder_depth, inp.slab_thickness, inp.girder_width
    e = inp.girder_end_projection
    cov, pv, ph, gap = inp.girder_clear_cover_mm * mm, inp.stirrup_bar_mm * mm, inp.girder_bar_mm * mm, g["gap"] * mm
    sc, sb = inp.slab_cover_mm * mm, inp.slab_bar_mm * mm
    G = dict(L=L, D=D, t=t, bw=bw, e=e, xa=-e + END_COVER, xb=L + e - END_COVER, W=inp.overall_width / 2,
             ys=inp.girder_positions(), cov=cov, pv=pv, ph=ph, sb=sb, sc=sc, haunch=min(0.15, 0.25 * (inp.girder_spacing - bw)))
    nb, pr = g["nbar"], g["per_row"]
    G["rows"] = [pr] * (nb // pr) + ([nb % pr] if nb % pr else [])
    G["zrow"] = [cov + pv + ph / 2 + r * (ph + gap) for r in range(len(G["rows"]))]
    av = bw - 2 * (cov + pv) - ph
    G["avail"], G["pitch"] = av, av / (pr - 1) if pr > 1 else av
    full = [-av / 2 + av * q / (pr - 1) for q in range(pr)] if pr > 1 else [0.0]
    G["ycol"] = [full if n == pr else row_columns(n, full) for n in G["rows"]]
    # deck slab mats
    G["z_b1"] = D - t + sc + sb / 2
    G["z_b2"] = G["z_b1"] + sb / 2 + 0.005
    G["z_t1"] = D - sc - sb / 2
    G["z_t2"] = G["z_t1"] - sb / 2 - 0.005
    G["s3leg"] = min(0.150, 0.010 * int((G["z_t1"] - G["z_b1"] - sb - 0.005) * 100 + 1e-6))   # clear of the ends of S1
    # girder links: outer, and an inner link wrapping the bars next to the face bars
    G["zl0"], G["zl1"] = cov + pv / 2, D - sc - sb - 0.010 - pv / 2
    G["a_out"] = bw / 2 - cov - pv / 2
    G["a_in"] = None
    if inp.stirrup_legs >= 4:
        best = None
        for y in full:                                   # inner leg against the outside of a bar
            a = y + ph / 2 + pv / 2
            if y >= 0 and a < G["a_out"] - pv - 0.03:
                score = abs(a - G["a_out"] / 2)
                if best is None or score < best[0]:
                    best = (score, a)
        G["a_in"] = best[1] if best else G["a_out"] / 3
    G["hook"] = max(10 * pv, 0.075)
    G["z_h"] = G["zl1"] - pv / 2 - 0.006                 # 12 mm hanger bars inside the link corners
    # cross girders
    cgw, Dc, pc = inp.cross_girder_width, inp.cross_girder_depth, inp.cross_girder_bar_mm * mm
    n_cg = max(1, round(L / inp.cross_girder_spacing))
    G.update(cgw=cgw, Dc=Dc, pc=pc, cg=[min(max(i * L / n_cg, cgw / 2 - e + 0.05), L + e - cgw / 2 - 0.05) for i in range(n_cg + 1)])
    zc = D - Dc + 0.04 + 0.010 + pc / 2
    need = (pc + ph) / 2
    if any(abs(zc - z) < need - 1e-6 for z in G["zrow"]):  # would run into a girder bar: next free level up
        mids = [(p + q) / 2 for p, q in zip(G["zrow"][:-1], G["zrow"][1:]) if q - p >= 2 * need - 1e-6]
        zc = next((z for z in mids + [G["zrow"][-1] + need + 0.003] if z >= zc), zc)
    G["z_c1"] = zc
    side = dtl["side"]
    G["zside"] = ([(g["centroid"] + inp.girder_bar_mm + (j + 1) * side["spacing"]) * mm for j in range(side["n"])]
                  if side.get("needed") else [])
    # with many rows, main bars already stand where the lowest side bars would be
    G["zside"] = [z for z in G["zside"] if z > G["zrow"][-1] + ph + 0.02]
    zt = D - t - 0.05
    ds = side.get("dia", 0) * mm
    while any(abs(zt - z) < (pc + ds) / 2 + 0.002 for z in G["zside"]):
        zt -= 0.005
    G["z_c2"] = zt
    G["cg_off"] = cov + pv + ph + min(max((G["pitch"] - ph) / 2, 0), pc / 2 + 0.010)   # bar end leg: between girder bars
    if splice_type(inp, g) == "lap" and lap_gap(inp, g) >= inp.cross_girder_bar_mm + 5:                  # leave room for a lapped bar
        G["cg_off"] = cov + pv + 2 * ph + lap_gap(inp, g) * mm / 2
    G["cg_dx"] = [(-cgw / 2 + 0.05 + pc / 2 + (cgw - 0.10 - pc) * (q / (c["nbar"] - 1) if c["nbar"] > 1 else 0.5)) for q in range(c["nbar"])]
    G["cg_leg"] = 12 * pc
    end = dtl["end"]
    G["leg"] = round(end["leg"]) * mm if end["bend"] else 0.0
    G["back"] = 2 * ph if end["bend"] else 0.0           # upper rows stop clear of the bent-up legs
    k = res["cantilever"]
    G["reach"] = max(dtl["anc"]["Slab bars (top)"]["lbnet"] * mm, 0.3 * inp.girder_spacing)
    return G


def link_positions(G, sv, zones):
    """Girder link positions, symmetrical about mid-span: spacing sv, 150 mm across lap zones."""
    mid, half = G["L"] / 2, G["xb"] - 0.03 - G["L"] / 2
    z = [(max(0, lo - mid), hi - mid) for lo, hi in zones if hi > mid]
    p, out = 0.0, [0.0]
    while True:
        near = any(p + sv > lo and p < hi for lo, hi in z)
        step = min(sv, 0.15) if near else sv
        if p + step > half + 1e-9:
            break
        p += step
        out.append(p)
    if half - p > 0.05:
        out.append(half)
    return [mid - q for q in reversed(out[1:])] + [mid + q for q in out]


def loop(c, h, a, z0, z1, hook, plane):
    """Closed link with two 135° hooks at a top corner. plane 'yz' at x=c centred on y=h; 'xz' at y=c centred on x=h."""
    d = hook / math.sqrt(2)
    P = [(-a + d, z1 - d), (-a, z1), (-a, z0), (a, z0), (a, z1), (-a, z1), (-a + d, z1 - d)]
    off = [0, 0, 0, 0, 0, 0.012, 0.012]
    return [((c + o, h + u, z) if plane == "yz" else (h + u, c + o, z)) for (u, z), o in zip(P, off)]


def barrier_bars(inp, G, br, bar, out, ls10):
    """Crash barrier steel, both edges. K1 main bar near the traffic face, K2 outer bar, K3 bar along the sloping foot:
    a set beside every m-th S3 bar, clear of the panel joints. K4 bars along each panel, K5 bars in the solid strip below the joints."""
    mm, W, D, L, e = 1e-3, G["W"], G["D"], G["L"], G["e"]
    c, h, w = BR.cover(inp), br["H"], inp.wearing_coat
    p1, p2, p3, pl = br["dia"] * mm, br["dia_o"] * mm, br["dia_f"] * mm, br["dia_l"] * mm
    zf = G["z_b2"] + 0.005 + 0.001 + max(p1, p2, p3) / 2 - D           # feet of the upright bars lie on the bottom mat
    ztop = h - c
    n, Lp = br["n_panels"], br["Lp"]
    joints = [-e + i * Lp for i in range(n + 1)]
    # sets of upright bars: beside S3 bars, at most 200 mm apart, clear of the joints
    xs, sets = G["x_S3"], []
    clear = BR.JOINT / 2 + c + 0.030
    for a, b in zip(joints[:-1], joints[1:]):
        inside = [x for x in xs if a + clear <= x <= b - clear]
        if not inside:
            continue
        pick = [inside[0]]
        while pick[-1] < inside[-1] - 1e-9:
            pick.append(max(x for x in inside if x <= pick[-1] + 0.2001) if any(pick[-1] < x <= pick[-1] + 0.2001 for x in inside) else next(x for x in inside if x > pick[-1]))
        sets += pick
    # centre lines (u, z)
    u1 = lambda z: BR.u_main(inp, z, br["dia"])
    u2 = lambda z: BR.u_outer(inp, z, br["dia_o"], c)
    ut = BR.WIDTH - c - p3 / 2                                           # K3: upright part, slope, then beside K1
    sl = 0.175 / 0.25                                                    # slope of the foot face (u per z)
    nrm = math.hypot(1, sl) * (c + p3 / 2)
    face = lambda z: BR.WIDTH - sl * (z - (w + BR.TOE)) - nrm            # line parallel to the sloping face
    z_a = w + BR.TOE + (BR.WIDTH - nrm - ut) / sl                        # where the slope starts
    k1_in = lambda z: u1(z)
    z_b = z_a
    while face(z_b) > k1_in(z_b):
        z_b += 0.001                                                     # where it reaches the main bar
    path1 = [(0.040 + G["sb"] + 0.012, zf), (u1(zf), zf), (u1(ztop), ztop)]
    path2 = [(u2(zf) + 0.25, zf), (u2(zf), zf), (u2(ztop), ztop)]
    path3 = [(ut + 0.15, zf), (ut, zf), (ut, z_a), (u1(z_b), z_b), (u1(z_b + 0.30), z_b + 0.30)]
    G["bar_paths"] = {"K1": path1, "K2": path2, "K3": path3}
    G["bar_sets"], G["bar_joints"] = sets, joints
    mid = L / 2
    for sg in (-1, 1):
        for x in sets:
            q = 1 if x < mid else -1                                     # K1 and K3 on the mid-span side of S3, K2 on the other
            xk = {"K1": x + q * ((G["sb"] + p1) / 2 + 0.001), "K2": x - q * ((G["sb"] + p2) / 2 + 0.001)}
            xk["K3"] = xk["K1"] + q * ((p1 + p3) / 2 + 0.001)
            for mk, path, dia in (("K1", path1, br["dia"]), ("K2", path2, br["dia_o"]), ("K3", path3, br["dia_f"])):
                seg = [5 * round(math.dist(a, b) * 200) for a, b in zip(path[:-1], path[1:])]
                out.append({"base": mk, "layer": "Crash barrier bars", "dia": dia, "pts": [(xk[mk], sg * (W - u), D + z) for u, z in path],
                            "dev": sum(seg), "girder": None, "row": None,
                            "geom": {"type": "path", "seg": seg, "pts": [[round(u * 1000), round(z * 1000)] for u, z in path]}})
        # bars along the barrier, inside the upright bars
        z0 = w + BR.JOINT_ABOVE_ROAD + c + pl / 2
        nz = math.ceil((ztop - 0.02 - z0) / (br["s_l"] * mm) - 1e-9)
        zl = [z0 + (ztop - 0.02 - z0) * i / nz for i in range(nz + 1)]
        i1 = lambda z: u1(z) - (p1 + pl) / 2 - 0.001
        i2 = lambda z: u2(z) + (p2 + pl) / 2 + 0.001
        lines = [(i1(z), z) for z in zl] + [(i2(z), z) for z in zl]
        zt1, zt2 = z_a - 0.02, (z_a + z_b) / 2
        off = (p3 + pl) / 2 + 0.001
        lines += [(ut - off, zt1), (face(zt2) - off * math.hypot(1, sl), zt2)]
        G["bar_k4"] = lines
        for a, b in zip(joints[:-1], joints[1:]):
            ga, gb = (a + 0.05 if a == joints[0] else a + BR.JOINT / 2 + c), (b - 0.05 if b == joints[-1] else b - BR.JOINT / 2 - c)
            for u, z in lines:
                bar("K4", "Crash barrier bars", br["dia_l"], ga, gb, lambda x, dy=0, dz=0, u=u, z=z: (x, sg * (W - u), D + z), 0, ls10)
        zs = 0.040
        G["bar_k5"] = [(i1(zs), zs), (i2(zs), zs), (ut - off, zs)]
        for i, (u, z) in enumerate(G["bar_k5"]):
            s_ = {0: 1, 1: -1, 2: 1}[i]                                  # the lapped bar steps to the inside of the barrier
            bar("K5", "Crash barrier bars", br["dia_l"], G["xa"], G["xb"], lambda x, dy=0, dz=0, u=u, z=z, s_=s_: (x, sg * (W - u + s_ * dy), D + z), i, ls10, shift=(0.010, 0))


def build(inp, res, dtl):
    """All bars: list of dicts {base, layer, dia, pts, dev (mm), geom, girder, spl}. Also returns the geometry."""
    G = geometry(inp, res, dtl)
    s, g, c, k = res["slab"], res["girders"], res["cross"], res["cantilever"]
    anc, mm, stock = dtl["anc"], 1e-3, inp.stock_length_m
    xa, xb, W = G["xa"], G["xb"], G["W"]
    out, seps = [], {}
    kind = splice_type(inp, g)
    ls_g = anc["Girder bottom bars"]["ls"] * mm if kind == "lap" else 0.0
    ls_t = anc["Girder top / side bars"]["ls"] * mm
    ls_s = anc["Slab bars (bottom)"]["ls"] * mm
    ls10 = 0.025 * math.ceil(anc["Slab bars (bottom)"]["ls"] * 10 / inp.slab_bar_mm / 25)
    G.update(splice=kind, ls_g=ls_g, ls_t=ls_t, ls_10=ls10, ls_s=ls_s)

    def bar(base, layer, dia, a, b, at, phase, ls, left=None, right=None, shift=(0, 0), girder=None, spl="lap", row=None):
        """A bar from a to b along x or y; at(u) gives the 3D point. left/right = (sign, leg m) for bent ends."""
        Bd = DT.allowances(dia)[1] * mm
        lx = left[1] + Bd if left else 0.0
        rx = right[1] + Bd if right else 0.0
        P = DT.lap_pieces(a - lx, b + rx, ls, stock, phase % 2)
        if len(P) > 1:
            A_, B_ = DT.lap_plan(a - lx, b + rx, ls, stock)
            seps[base] = seps[f"{base}:{row}"] = {"ls": ls, "sep": min(abs(x - y) for x in A_ for y in B_), "n": len(P), "type": spl,
                          "A": A_, "B": B_}
        for i, (p, q) in enumerate(P):
            lf = left if i == 0 else None
            rt = right if i == len(P) - 1 else None
            u0, u1 = (a if i == 0 else p), (b if i == len(P) - 1 else q)
            o = shift if (i % 2 and ls > 0) else (0, 0)
            pts = [at(u0, *o), at(u1, *o)]
            if lf:
                x, y, z = pts[0]; pts = [(x, y, z + lf[0] * lf[1])] + pts
            if rt:
                x, y, z = pts[-1]; pts = pts + [(x, y, z + rt[0] * rt[1])]
            legs = [[("up" if e_[0] > 0 else "down"), round(e_[1] * 1000)] if e_ else None for e_ in (lf, rt)]
            legs.sort(key=lambda e_: e_ is None)
            out.append({"base": base, "layer": layer, "dia": dia, "pts": pts, "dev": (q - p) * 1000, "girder": girder, "row": row,
                        "geom": {"type": "bar", "a": round((q - p - (lx if lf else 0) - (rx if rt else 0)) * 1000), "legs": legs}})

    def link(base, layer, dia, pts, a, b, hook, girder=None):
        a, b = round(a * 1000), round(b * 1000)
        out.append({"base": base, "layer": layer, "dia": dia, "pts": pts, "dev": 2 * (a + b) + 24 * dia, "girder": girder,
                    "geom": {"type": "link", "a": a, "b": b, "hook": round(hook * 1000)}})

    # ---- main girders
    stage = {st["row"]: st for st in dtl["stages"]}
    names = {}
    for i, st in enumerate(dtl["stages"]):
        names[st["row"]] = f"G{2 + i}"
    gi = 2 + len(dtl["stages"])
    M = {"top": f"G{gi}", "side": f"G{gi + 1}" if G["zside"] else None}
    gi += 1 + bool(G["zside"])
    M.update(outer=f"G{gi}", inner=f"G{gi + 1}" if G["a_in"] else None)
    G["marks"], G["rowmark"] = M, [names.get(r + 1, "G1") for r in range(len(G["rows"]))]
    G["extent"] = []
    keep = sum(1 for r in range(len(G["rows"])) if r + 1 not in stage)       # rows bent up at the ends, nested
    for r in range(len(G["rows"])):
        st = stage.get(r + 1)
        G["extent"].append((xa + r * G["back"], xb - r * G["back"]) if st is None else (xa + keep * G["back"], xb - keep * G["back"]) if st["to_support"]
                           else (st["x_cut"] * mm, G["L"] - st["x_cut"] * mm))
    zones = []
    for gno, y0 in enumerate(G["ys"]):
        for r, n in enumerate(G["rows"]):
            a, b = G["extent"][r]
            leg = (1, G["leg"]) if (r + 1) not in stage and G["leg"] else None
            for q in range(n):
                y = y0 + G["ycol"][r][q]
                sg = 1 if q < n / 2 else -1
                bar(G["rowmark"][r], "Girder main bars", inp.girder_bar_mm, a, b,
                    lambda u, dy=0, dz=0, y=y, z=G["zrow"][r]: (u, y + dy, z + dz), q + r, ls_g, leg, leg,
                    (sg * G["ph"], 0), gno, kind, r)
            if gno == 0 and ls_g:
                sp = seps.get(f"{G['rowmark'][r]}:{r}")
                zones += [(x - ls_g / 2, x + ls_g / 2) for x in (sp["A"] + sp["B"] if sp else [])]
        yh = [G["a_out"] - G["pv"] / 2 - 0.006] + ([G["a_in"] - G["pv"] / 2 - 0.006] if G["a_in"] else [])
        for j, yy in enumerate(yh):
            for sg in (-1, 1):
                bar(M["top"], "Girder top & side bars", 12, xa, xb,
                    lambda u, dy=0, dz=0, y=y0 + sg * yy: (u, y + dy, G["z_h"] + dz), j + (sg > 0), ls_t, shift=(-sg * 0.012, 0), girder=gno)
        tall = G["leg"] and G["zside"] and G["zrow"][keep - 1] + G["leg"] > G["zside"][0] - 0.02
        sx = keep * G["back"] if tall else 0.0            # side bars stop clear of tall bent-up legs
        for j, z in enumerate(G["zside"]):
            ds = dtl["side"]["dia"]
            for sg in (-1, 1):
                bar(M["side"], "Girder top & side bars", ds, xa + sx, xb - sx,
                    lambda u, dy=0, dz=0, y=y0 + sg * (G["bw"] / 2 - G["cov"] - G["pv"] - ds * mm / 2), z=z: (u, y + dy, z + dz),
                    j + (sg > 0), ls_t, shift=(-sg * ds * mm, 0), girder=gno)
    G["zones"] = zones if inp.girder_bar_mm >= 20 else []
    G["xl"] = link_positions(G, g["s_links"] * mm, G["zones"]) if g["s_links"] == g["s_links"] else []
    hz = G["zl1"] - G["zl0"]
    for gno, y0 in enumerate(G["ys"]):
        for x in G["xl"]:
            link(M["outer"], "Links", inp.stirrup_bar_mm, loop(x, y0, G["a_out"], G["zl0"], G["zl1"], G["hook"], "yz"),
                 2 * G["a_out"], hz, G["hook"], gno)
            if G["a_in"]:
                link(M["inner"], "Links", inp.stirrup_bar_mm, loop(x + G["pv"] + 0.002, y0, G["a_in"], G["zl0"], G["zl1"], G["hook"], "yz"),
                     2 * G["a_in"], hz, G["hook"], gno)

    # ---- deck slab
    ya, yb = -W + G["sc"], W - G["sc"]
    legs_y = [y0 + sg * a for y0 in G["ys"] for a in (G["a_out"], G["a_in"]) if a for sg in (-1, 1)]

    def clear_links(y):                                   # long bars inside a web step aside of the link legs
        for q in legs_y:
            if abs(y - q) < 0.012:
                return q + (0.012 if y >= q else -0.012)
        return y

    G["x_S1"] = spread(xa, xb, s["spacing"] * mm)
    for i, x in enumerate(G["x_S1"]):
        bar("S1", "Deck slab bottom bars", inp.slab_bar_mm, ya, yb, lambda u, dx=0, dz=0, x=x: (x + dx, u, G["z_b1"]), i, ls_s, shift=(G["sb"], 0))
    G["y_S2"] = [clear_links(y) for y in spread(ya + 0.03, yb - 0.03, s["long_spacing"] * mm)]
    for i, y in enumerate(G["y_S2"]):
        bar("S2", "Deck slab bottom bars", 10, xa, xb, lambda u, dy=0, dz=0, y=y: (u, y + dy, G["z_b2"]), i, ls10, shift=(0.010, 0))
    G["x_S3"] = G["x_S4"] = []
    if k["ok_depth"]:
        G["x_S3"] = spread(xa, xb, k["spacing"] * mm)
        inner = G["ys"][-1] - G["bw"] / 2 - G["reach"]
        for x in G["x_S3"]:
            for sg in (-1, 1):
                bar("S3", "Deck slab top bars", inp.slab_bar_mm, 0, yb - inner,
                    lambda u, dx=0, dz=0, x=x, sg=sg: (x, sg * (yb - u), G["z_t1"]), 0, ls_s, left=(-1, G["s3leg"]))
        if len(G["ys"]) > 2:
            G["x_S4"] = spread(xa, xb, k["spacing_int"] * mm)
            hw = G["bw"] / 2 + 0.3 * inp.girder_spacing
            for x in G["x_S4"]:
                for y0 in G["ys"][1:-1]:
                    bar("S4", "Deck slab top bars", inp.slab_bar_mm, y0 - hw, y0 + hw, lambda u, dx=0, dz=0, x=x: (x, u, G["z_t1"]), 0, ls_s)
    G["s_tl"] = min(2 * inp.slab_thickness, 0.25, 0.20)
    G["y_S5"] = spread(ya + 0.05, yb - 0.05, G["s_tl"])
    br = res.get("barrier")
    if br:                                                # the upright barrier bars pass the top mat: long bars stand clear beside them
        zt = G["z_t2"] - G["D"]
        for uk in (BR.u_main(inp, zt, br["dia"]), BR.u_outer(inp, zt, br["dia_o"], BR.cover(inp)), BR.WIDTH - BR.cover(inp) - br["dia_f"] * mm / 2):
            for yk in (W - uk, -(W - uk)):
                G["y_S5"] = [yk + 0.014 if yk - 0.026 < y < yk + 0.014 else y for y in G["y_S5"]]
    for i, y in enumerate(G["y_S5"]):
        bar("S5", "Deck slab top bars", 10, xa, xb, lambda u, dy=0, dz=0, y=y: (u, y + dy, G["z_t2"]), i, ls10, shift=(0.010, 0))

    if br and G["x_S3"]:
        barrier_bars(inp, G, br, bar, out, ls10)

    # ---- cross girders
    G["y_cl"] = []
    if c.get("nbar"):
        y0, y1 = G["ys"][0] - G["bw"] / 2 + G["cg_off"], G["ys"][-1] + G["bw"] / 2 - G["cg_off"]
        sv = c.get("s_links")
        if sv and sv == sv:
            for p, q in zip(G["ys"][:-1], G["ys"][1:]):
                G["y_cl"] += spread(p + G["bw"] / 2 + 0.05, q - G["bw"] / 2 - 0.05, sv * mm)
        zl0, zl1 = G["z_c1"] - G["pc"] / 2 - 0.005, G["z_c2"] + G["pc"] / 2 + 0.005
        G["zcl"] = (zl0, zl1)
        for x0 in G["cg"]:
            for dx in G["cg_dx"]:
                for base, z, sg in (("C1", G["z_c1"], 1), ("C2", G["z_c2"], -1)):
                    bar(base, "Cross girder bars", inp.cross_girder_bar_mm, y0, y1, lambda u, d=0, dz=0, x=x0 + dx, z=z: (x + d, u, z),
                        0, anc["Cross girder bars"]["ls"] * mm, (sg, G["cg_leg"]), (sg, G["cg_leg"]), shift=(G["pc"], 0))
            for y in G["y_cl"]:
                link("C3", "Cross girder bars", 10, loop(y, x0, G["cgw"] / 2 - 0.045, zl0, zl1, 0.1, "xz"),
                     G["cgw"] - 0.09, zl1 - zl0, 0.1)
    G["seps"] = seps
    # marks with a, b, ... where one bar line is cut into different pieces
    kinds = {}
    key = lambda b: (-DT.cut_length(b["dev"]), str(b["geom"]))
    for b in out:
        kinds.setdefault(b["base"], set()).add(key(b))
    kinds = {q: sorted(v) for q, v in kinds.items()}      # longest piece is "a"
    for b in out:
        b["i"], b["cut"] = kinds[b["base"]].index(key(b)), -key(b)[0]
    for b in out:
        b["mark"] = b["base"] + (chr(97 + b["i"]) if len(kinds[b["base"]]) > 1 else "")
    return out, G
