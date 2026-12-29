"""RCC crash barrier at each deck edge: P-1 normal containment, the shape of IRC 5:2024 Fig. 2 (bridge without footpath).

Loads are the equivalent static loads of IRC 6:2017 Cl. 206.6, Table 10, combined with the accidental factors of
Table B.2. Three bars across make the barrier: a main bar near the traffic face, a bar near the outer face, and a bar
along the sloping foot. They stand in the slab and are tied beside the top bars S3.

u = distance from the deck edge (m), z = height above the top of the slab (m).
"""
import math

try:
    from . import clauses as C, irc
except ImportError:
    import clauses as C
    import irc

S = "Crash barrier"
EDGE_GAP, BASE, TOP, H_ROAD = 0.10, 0.45, 0.175, 1.10     # Fig. 2: strip outside, base, top width, height above the road
KINK, TOE = 0.35, 0.10                                    # heights above the road where the traffic face changes slope
JOINT, JOINT_ABOVE_ROAD = 0.020, 0.025                    # Table 10 notes (iv) and (ix)
F_TOP, F_LEN, V_PER_M = 100.0, 1.0, 80.0                  # Table 10, normal containment: 100 kN over 1.0 m; 80 L kN per panel
FCK = 40.0                                                # barrier concrete
WIDTH = EDGE_GAP + BASE


def height(inp):
    return inp.wearing_coat + H_ROAD


def profile(inp):
    """Corners (u, z), anticlockwise from the outer bottom corner."""
    w, h = inp.wearing_coat, height(inp)
    a = EDGE_GAP
    return [(a, 0), (a + BASE, 0), (a + BASE, w + TOE), (a + 0.275, w + KINK), (a + 0.225, h), (a + 0.05, h)]


def convex_parts(inp):
    """The profile cut into convex pieces, for the 3D pictures."""
    p, w, h = profile(inp), inp.wearing_coat, height(inp)
    out = lambda z: EDGE_GAP + 0.05 * z / h
    return [[p[0], p[1], p[2], (out(w + TOE), w + TOE)],
            [(out(w + TOE), w + TOE), p[2], p[3], (out(w + KINK), w + KINK)],
            [(out(w + KINK), w + KINK), p[3], p[4], p[5]]]


def area_cg(inp):
    """Area (m²) and distance of the centroid from the deck edge (m)."""
    p = profile(inp)
    A = cu = 0.0
    for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]):
        k = x0 * y1 - x1 * y0
        A += k / 2
        cu += (x0 + x1) * k / 6
    return A, cu / A


def panels(inp):
    """Number and length of the panels between joints: 2.0 m to 3.5 m (Table 10, notes i and ii)."""
    Lt = inp.span + 2 * inp.girder_end_projection
    n = max(1, math.ceil(Lt / 3.5 - 1e-9))
    return n, Lt / n


def cover(inp):
    return max(0.040, inp.slab_cover_mm / 1000)


def u_main(inp, z, dia_mm):
    """Centre line of the main bar: parallel to the upper traffic face, carried straight down into the slab."""
    h = height(inp)
    slope = 0.05 / (H_ROAD - KINK)
    return EDGE_GAP + 0.225 + slope * (h - z) - (cover(inp) + dia_mm / 2000) * math.hypot(1, slope)


def u_outer(inp, z, dia_mm=0, cov=0.0):
    """Outer face (dia 0) or the centre line of the outer bar."""
    return EDGE_GAP + 0.05 * z / height(inp) + cov + dia_mm / 2000


def spread_width(inp, H):
    """Width that shares the 1 m load at a depth H below the top. The load is taken at a joint, so it spreads at 45°
    to one side only; not more than the panel."""
    return min(F_LEN + H, panels(inp)[1])


def steel_acc(M, N, d, h, fck, fyk):
    """Tension steel (mm²/m) for moment M (kN·m/m) with tension N (kN/m), accidental combination: γc = 1.2, γs = 1.0.
    Rectangular stress block of IRC 112 Annexure A2.9. d, h in mm."""
    fcd = 0.67 * fck / 1.2
    Ms = (M - N * (d - h / 2) / 1000) * 1e6
    disc = 1 - 2 * Ms / (fcd * 1000 * d * d)
    if disc <= 0:
        return float("nan"), 0.0
    z = min(d * (1 + math.sqrt(disc)) / 2, 0.95 * d)
    return max(Ms, 0) / (z * fyk) + N * 1000 / fyk, z


def impact_on_slab(inp, cant, log):
    """Top steel of the cantilever slab under a vehicle hitting the barrier, at the barrier face and at the girder face."""
    Sc = "Cantilever slab"
    h = height(inp)
    lc, t, t0 = cant["lc"], inp.slab_thickness, inp.cantilever_root_thickness
    A, cg = area_cg(inp)
    gc = inp.gamma_concrete
    need, rows = 0.0, []
    for key, name, u in (("b", "at the barrier face", WIDTH), ("g", "at the girder face", lc)):
        x = u - WIDTH                                              # distance from the barrier face
        ts = t + (t0 - t) * u / lc
        be = spread_width(inp, h) + x                              # goes on spreading at 45° in the slab
        N = F_TOP / be
        Mc = F_TOP * (h + ts / 2) / be
        if key == "g":
            Md, Ml = cant["MD"], 0.2 * cant["ML"]
        else:
            Md, Ml = gc * A * (u - cg) + gc * (t * u ** 2 / 2 + (ts - t) * u ** 2 / 6), 0.0
        M = Md + Ml + Mc
        d = ts * 1000 - inp.slab_cover_mm - inp.slab_bar_mm / 2
        As, z = steel_acc(M, N, d, ts * 1000, inp.fck, inp.fyk)
        log.add(Sc, f"Width sharing the impact {name}", f"b_{{acc,{key}}}", be, "m", r"b = 1.0 + H + x", "45° spread, one side only (load at a joint)")
        log.add(Sc, f"Impact moment {name}", f"M_{{acc,{key}}}", M, "kN·m/m", r"M = M_D + 0.2 M_L + \frac{F (H + t/2)}{b}",
                C.ref("barrier_load") + "; " + C.ref("accidental"), f"DL {Md:.1f}, LL {Ml:.1f}, impact {Mc:.1f}; tension {N:.1f} kN/m")
        log.add(Sc, f"Top steel for the impact {name}", f"A_{{acc,{key}}}", As, "mm²/m", r"A_s = \frac{M_s}{z f_{yk}} + \frac{N}{f_{yk}}", C.ref("accidental"),
                f"d = {d:.0f} mm, z = {z:.0f} mm")
        rows.append(dict(key=key, name=name, u=u, x=x, ts=ts, be=be, N=N, Mc=Mc, Md=Md, Ml=Ml, M=M, d=d, z=z, As=As))
    return rows


def design_barrier(inp, cant, log):
    """Main, outer and foot bars of the barrier. They repeat with the S3 bars of the slab (every m-th one), at 200 mm or less."""
    h, fck, fyk = height(inp), FCK, inp.fyk
    A, cg = area_cg(inp)
    n, Lp = panels(inp)
    log.add(S, "Barrier height above the slab", "H_b", h, "m", r"1.10 + t_{wc}", C.ref("barrier_shape"))
    log.add(S, "Barrier section area", "A_b", A, "m²", "", C.ref("barrier_shape"))
    log.add(S, "Barrier weight", "w_b", A * inp.gamma_concrete, "kN/m", r"w_b = A_b \gamma_c", C.ref("unit_weights"), "each side")
    log.add(S, "Panel length", "L_p", Lp, "m", "", C.ref("barrier_detail"), f"{n} panels with 20 mm joints")
    if not cant["ok_depth"]:
        return None
    s = cant["spacing"] * max(1, math.floor(200 / cant["spacing"] + 1e-9))
    secs = []
    for dia in (12, 16, 20):
        secs = []
        for key, name, z in (("k", "at the change of slope", inp.wearing_coat + KINK), ("0", "at the base", 0.0)):
            H = h - z
            be = spread_width(inp, H)
            M = F_TOP * H / be
            d = (u_main(inp, z, dia) - u_outer(inp, z)) * 1000
            As, zz = steel_acc(M, 0, d, 2 * d, fck, fyk)
            Amin = irc.as_min(fck, fyk, 1000, d)
            secs.append(dict(key=key, name=name, z=z, H=H, be=be, M=M, d=d, zz=zz, As=As, Amin=Amin, need=max(As, Amin),
                             V=V_PER_M, VRdc=irc.vrdc(fck, 1000, d, 1000 * _bar(dia) / s)["VRdc"]))
        need = max(q["need"] for q in secs)
        if 1000 * _bar(dia) / s >= need:
            break
    prov = 1000 * _bar(dia) / s
    s_l = min(200, 10 * math.floor(1000 * _bar(10) / (0.5 * prov) / 10 + 1e-9))      # secondary steel ≥ half the main steel
    dia_o = next((q for q in (10, 12, 16) if 1000 * _bar(q) / s >= 0.5 * prov), 16)
    for q in secs:
        log.add(S, f"Width sharing the load {q['name']}", f"b_{{{q['key']}}}", q["be"], "m", r"b = 1.0 + H \le L_p", "45° spread, one side only (load at a joint)")
        log.add(S, f"Impact moment {q['name']}", f"M_{{{q['key']}}}", q["M"], "kN·m/m", r"M = \frac{100 H}{b}", C.ref("barrier_load") + "; " + C.ref("accidental"),
                f"H = {q['H']:.2f} m below the top; load factor 1.0")
        log.add(S, f"Effective depth {q['name']}", f"d_{{{q['key']}}}", q["d"], "mm")
        log.add(S, f"Steel needed {q['name']}", f"A_{{s,{q['key']}}}", q["need"], "mm²/m", r"A_s = \frac{M}{z f_{yk}} \ge A_{s,min}", C.ref("accidental") + "; " + C.ref("as_min"))
        log.add(S, f"Shear strength {q['name']}", f"V_{{Rd,{q['key']}}}", q["VRdc"], "kN/m", "", C.ref("vrdc"), f"needed {V_PER_M:.0f} kN/m")
    log.add(S, "Main bars, traffic face", "A_{s,K1}", prov, "mm²/m", "", C.ref("barrier_detail"), f"{dia} mm at {s:.0f} mm")
    log.add(S, "Outer face bars", "A_{s,K2}", 1000 * _bar(dia_o) / s, "mm²/m", "", C.ref("barrier_detail"), f"{dia_o} mm at {s:.0f} mm")
    log.add(S, "Bars along the barrier, each face", "A_{s,K4}", 1000 * _bar(10) / s_l, "mm²/m", "", C.ref("barrier_detail"), f"10 mm at {s_l:.0f} mm or less")
    if prov < need:
        log.warn("Crash barrier: the main bars are not enough; use a higher steel grade.")
    return {"H": h, "area": A, "cg": cg, "w": A * inp.gamma_concrete, "n_panels": n, "Lp": Lp, "s": s, "dia": dia, "dia_o": dia_o, "dia_f": 10, "dia_l": 10,
            "secs": secs, "need": need, "prov": prov, "prov_o": 1000 * _bar(dia_o) / s, "prov_l": 1000 * _bar(10) / s_l, "s_l": s_l}


def _bar(d):
    return math.pi * d * d / 4
