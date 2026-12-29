"""Reinforcement detailing to IRC 112:2020 Sections 15 and 16, with the bar bending schedule.

Bar data from IS 1786:2008 (Table 1), bar shapes, hook and bend allowances and cutting-length
rounding from IS 2502:1963, lapping practice from MoRTH Specifications (5th rev.) Cl. 1606.
Every quantity is logged with its clause, like the design steps.
"""
import math

try:
    from .calclog import CalcLog
    from . import clauses as C
except ImportError:
    from calclog import CalcLog
    import clauses as C

S = "Detailing"

# IS 1786:2008 Table 1: nominal area (mm²) and mass (kg/m)
IS1786 = {8: (50.3, 0.395), 10: (78.6, 0.617), 12: (113.1, 0.888), 16: (201.2, 1.58), 20: (314.3, 2.47),
          25: (491.1, 3.85), 28: (615.8, 4.83), 32: (804.6, 6.31), 36: (1018.3, 7.99), 40: (1257.2, 9.86)}

# IRC 112:2020 Table 15.3: f_bd (N/mm²), HSD bars, favourable bond
_FBD = {20: 1.95, 25: 2.25, 30: 2.7, 35: 3.0, 40: 3.2, 45: 3.4, 50: 3.75, 55: 4.0, 60: 4.3}
# IRC 112:2020 Table 15.4: k = l_b / phi, favourable bond
_K = {415: {20: 45, 25: 39, 30: 33, 35: 30, 40: 28, 45: 27, 50: 24, 55: 23, 60: 21},
      500: {20: 54, 25: 47, 30: 40, 35: 36, 40: 34, 45: 32, 50: 29, 55: 27, 60: 25},
      550: {20: 60, 25: 52, 30: 44, 35: 40, 40: 37, 45: 35, 50: 32, 55: 30, 60: 28},
      600: {20: 65, 25: 57, 30: 48, 35: 43, 40: 41, 45: 38, 50: 35, 55: 33, 60: 30}}


def mass(d):
    return IS1786[int(d)][1] if int(d) in IS1786 else d * d / 162.0


def area(d):
    return IS1786[int(d)][0] if int(d) in IS1786 else math.pi * d * d / 4


def k_factor(fck, fyk):
    """IRC 112:2020 Table 15.4."""
    g = min(_K, key=lambda f: abs(f - fyk))
    return _K[g][min(60, max(20, int(fck // 5 * 5)))]


def fbd(fck):
    return _FBD[min(60, max(20, int(fck // 5 * 5)))]


def mandrel(d):
    """IRC 112:2020 Table 15.2: minimum mandrel diameter for HSD hooks, bends and loops."""
    return 4 * d if d < 20 else 7 * d


def allowances(d):
    """Hook and bend allowances (mm), IS 2502:1963 Table II. The internal radius ratio k follows from the
    IRC 112 mandrel (radius 2φ below 20 mm, 3.5φ from 20 mm); H = 9d, 11d, 13d at k = 2, 3, 4, B = 5d, 5.5d, 6d."""
    k = mandrel(d) / (2 * d)
    H = (9 + 2 * (k - 2)) * d
    B = (5 + 0.5 * (k - 2)) * d
    r5 = lambda v: max(75.0, 5 * round(v / 5))
    return r5(H), r5(B)


def cut_length(mm):
    """IS 2502 Cl. 5.1.1: cutting length rounded up to the next whole 25 mm."""
    return 25 * math.ceil(mm / 25 - 1e-9)


def lap_alpha1(pct):
    """IRC 112:2020 Cl. 15.2.5.1(2): alpha_1 by the percentage of bars lapped at one section."""
    return 1.0 if pct < 25 else 1.15 if pct <= 33 else 1.4 if pct <= 50 else 1.5


def laps_needed(length_m, stock_m, lap_m):
    if length_m <= stock_m:
        return 0
    return math.ceil((length_m - stock_m) / (stock_m - lap_m))


def lap_plan(a, b, ls, stock):
    """Lap centres for the two sets of alternate bars, A and B (any length unit).

    IRC 112 Cl. 15.2.5.1(1): laps staggered and kept out of high-stress zones; Fig. 15.4(b): clear distance
    between adjacent laps at least 0.3 ls, so lap centres at least 1.3 ls apart and never more than half the
    bars lapped at one section, away from mid-span. With one or two joints the plans below apply; otherwise set A uses full stock lengths from the left end and set B from the right end
    (laps of bottom bars then sit away from mid-span); if that brings laps of the two sets too close, the
    laps are spaced evenly with set B shifted 1.3 ls from set A."""
    Lt = b - a
    if Lt <= stock + 1e-9:
        return [], []
    p = stock - ls
    m = math.ceil((Lt - stock) / p - 1e-9)
    mid, sh = (a + b) / 2, max(1.3 * ls, stock / 20)
    if m == 1:                                           # one joint; no end piece shorter than an eighth of a stock length
        c = min(a + stock - ls / 2, b - stock / 8)
        if c - mid >= max(sh / 2, 0.12 * Lt) - 1e-9:
            return [c], [a + b - c]
    if m <= 2 and (Lt - p + sh + ls) / 2 <= stock + 1e-9:  # two joints: a full bar in the middle, joints near the quarter points
        return [mid - p / 2 - sh / 2, mid + p / 2 - sh / 2], [mid - p / 2 + sh / 2, mid + p / 2 + sh / 2]
    A = [a + stock - ls / 2 + k * p for k in range(m)]
    B = sorted(a + b - c for c in A)
    if all(abs(x - y) >= 1.3 * ls - 1e-9 for x in A for y in B):
        return A, B
    d = 1.3 * ls
    n = m + 1
    while n < 50:
        seg = Lt / n
        if seg + ls + d / 2 <= stock + 1e-9:
            u = [a + k * seg for k in range(1, n)]
            return [x - d / 2 for x in u], [x + d / 2 for x in u]
        n += 1
    return A, B


def lap_pieces(a, b, ls, stock, phase):
    """Pieces (start, end) of one bar from a to b; phase 0 = set A, 1 = set B (alternate bars)."""
    centres = lap_plan(a, b, ls, stock)[phase % 2]
    if not centres:
        return [(a, b)]
    out, start = [], a
    for c in centres:
        out.append((start, c + ls / 2))
        start = c - ls / 2
    out.append((start, b))
    return out


def detail(inp, res, log: CalcLog) -> dict:
    s, k, g, c = res["slab"], res["cantilever"], res["girders"], res["cross"]
    fck, fyk = inp.fck, inp.fyk
    fyd = fyk / 1.15
    dg = inp.aggregate_mm
    out = {"checks": [], "anchorage": [], "schedule": [], "stages": []}

    REQ = ("Clear gap", "Steel area", "Clear distance", "Bars carried", "Anchorage at", "Side-face steel area", "Top transverse", "Main bar steel", "Shear ", "Steel area", "Anchorage of")

    def chk(member, what, demand, cap, unit, ref, lower=True, note=""):
        ok = demand <= cap + 1e-9 if lower else demand >= cap - 1e-9
        labels = ("needed", "provided") if what.startswith(REQ) else ("provided", "limit")
        out["checks"].append({"Element": member, "Check": what, "demand": demand, "capacity": cap, "unit": unit,
                              "ref": ref, "ok": ok, "note": note, "labels": labels})
        return ok

    # ------------------------------------------------ bond and anchorage ----
    kf = log.add(S, "Anchorage factor k = l_b/φ (favourable bond)", "k", k_factor(fck, fyk), "-",
                 r"l_b = \frac{\phi}{4}\,\frac{f_{yd}}{f_{bd}} = k\,\phi", C.ref("bond"),
                 f"M{fck:.0f}, Fe {fyk:.0f}: f_bd = {fbd(fck):g} N/mm² (Table 15.3)")
    bars = [
        ("Girder bottom bars", inp.girder_bar_mm, True, "bottom of a deep member: favourable"),
        ("Girder top / side bars", 12.0, False, "top 300 mm of a member deeper than 250 mm: unfavourable"),
        ("Slab bars (bottom)", inp.slab_bar_mm, True, "slab depth ≤ 250 mm or lower half: favourable"),
        ("Slab bars (top)", inp.slab_bar_mm, inp.slab_thickness <= 0.25, "slab depth ≤ 250 mm: favourable"
         if inp.slab_thickness <= 0.25 else "top of a slab deeper than 250 mm: unfavourable"),
        ("Cross girder bars", inp.cross_girder_bar_mm, False, "top bars of a deep member govern: unfavourable"),
    ]
    anc = {}
    for name, d, fav, why in bars:
        lb = kf * d * (1 if fav else 1.43)
        lbmin = max(0.3 * lb, 10 * d, 100)
        lbnet = max(lb, lbmin)                         # straight bar, As,req/As,prov taken as 1 (conservative)
        a1 = lap_alpha1(50)
        ls = max(lbnet * a1, 0.3 * a1 * lb, 15 * d, 200)
        anc[name] = {"d": d, "lb": lb, "lbnet": lbnet, "ls": ls, "fav": fav, "a1": a1}
        out["anchorage"].append({"Bar": name, "φ (mm)": d, "Bond": "favourable" if fav else "unfavourable (×1.43)",
                                 "l_b (mm)": lb, "l_b,net (mm)": lbnet, "Lap l_s (mm)": ls,
                                 "Mandrel (mm)": mandrel(d), "Hook / bend allowance (mm)": "{:.0f} / {:.0f}".format(*allowances(d))})
        log.add(S, f"Anchorage length: {name}", f"l_{{b,net}}[{name}]", lbnet, "mm",
                r"l_{b,net} = \alpha_a l_b \frac{A_{s,req}}{A_{s,prov}} \ge l_{b,min}", C.ref("anchorage"),
                f"φ {d:.0f} mm, {why}; α_a = 1 (straight), A_s,req/A_s,prov = 1")
        log.add(S, f"Lap length: {name}", f"l_s[{name}]", ls, "mm",
                r"l_s = \alpha_1 l_{b,net} \ge \max(0.3\alpha_1 l_b, 15\phi, 200)", C.ref("laps"),
                "Laps staggered so that not more than 50% of the bars are lapped at one section: α₁ = 1.4")
    out["anc"] = anc

    # --------------------------------------------------- bar spacing --------
    smin = max(inp.girder_bar_mm, dg + 10, 20)
    log.add(S, "Least clear gap between main bars", "s_{min}", smin, "mm", r"\max(\phi, d_g + 10, 20)", C.ref("bar_spacing"))
    chk("Main girders", "Clear gap between bottom bars", smin, g["gap"], "mm", C.ref("bar_spacing"), lower=True)
    chk("Main girders", "Bar size not above 32 mm (no laps above 32 mm)", inp.girder_bar_mm, 32, "mm", C.ref("large_bars"))
    # links: legs
    bw = inp.girder_width * 1000
    legs = inp.stirrup_legs
    A_in = bw - 2 * inp.girder_clear_cover_mm - inp.stirrup_bar_mm      # centre-line width of the outer link
    leg_pitch = A_in / (legs - 1)
    chk("Main girders", "Clear distance between link legs", max(dg + 10, 40, 2 * inp.stirrup_bar_mm),
        leg_pitch - inp.stirrup_bar_mm, "mm", C.ref("link_detail"), lower=True)
    chk("Main girders", "Transverse spacing of link legs (≤ 0.75d, 600)", leg_pitch, min(0.75 * g["d"], 600), "mm", C.ref("link_detail"))
    links_ok = g["s_links"] == g["s_links"]                     # nan when the web crushes (reported by the design)
    if links_ok:
        chk("Main girders", "Link spacing (≤ 0.75d)", g["s_links"], 0.75 * g["d"], "mm", C.ref("s_max"))

    # --------------------------------------------- girder curtailment -------
    L = inp.span
    Lg = L + 2 * inp.girder_end_projection                       # overall girder length
    end_c = 50.0                                                 # end cover to bar ends (mm)
    d = g["d"]
    z = 0.9 * d
    cot = g["cot"] if g["cot"] == g["cot"] else 1.0
    al = log.add(S, "Shift of the moment curve", "a_l", z * cot / 2, "mm", r"a_l = z\,\frac{\cot\theta - \cot\alpha}{2}",
                 C.ref("curtailment"), f"z = 0.9d = {z:.0f} mm, cot θ = {cot:.2f}, vertical links (cot α = 0)")
    la = log.add(S, "Anchorage beyond the cut-off point", "l_\\alpha", max(d, anc["Girder bottom bars"]["lbnet"]), "mm",
                 r"l_\alpha = \max(d, l_{b,net})", C.ref("curtailment"))
    nb, per_row, rows = g["nbar"], g["per_row"], g["rows"]
    row_sizes = [per_row] * (nb // per_row) + ([nb % per_row] if nb % per_row else [])   # bottom row first
    keep_rows = 1
    while sum(row_sizes[:keep_rows]) < max(0.25 * nb, 2) and keep_rows < len(row_sizes):
        keep_rows += 1
    n_keep = sum(row_sizes[:keep_rows])
    Mu = max(g["Mu_out"], g["Mu_in"])
    Ast_req = g["Ast"]
    ab = area(inp.girder_bar_mm)
    remaining = nb
    for r in range(len(row_sizes) - 1, keep_rows - 1, -1):      # top row first
        n_cut = row_sizes[r]
        remaining -= n_cut
        ratio = min(1.0, remaining * ab / Ast_req)                # moment the remaining bars resist / M_u
        xi = (1 - math.sqrt(max(0.0, 1 - ratio))) / 2             # parabolic envelope 4ξ(1-ξ)
        x_t = xi * L * 1000
        x_cut = max(0.0, x_t - al - la)
        if x_cut < 500:                                           # stopping this close to the bearing saves little
            x_cut = 0.0
        length = (L * 1000 - 2 * x_cut) if x_cut > 0 else (Lg * 1000 - 2 * end_c - 4 * keep_rows * inp.girder_bar_mm)
        out["stages"].append({"row": r + 1, "bars": n_cut, "remaining": remaining, "x_t": x_t, "x_cut": x_cut,
                              "length": length, "to_support": x_cut == 0})
        log.add(S, f"Row {r + 1} ({n_cut} bars): theoretical cut-off from the support", f"x_t[{r + 1}]", x_t, "mm",
                r"M_{env}(x_t) = M_u\,\frac{n_{rem} A_b}{A_{st}}", C.ref("curtailment"),
                f"{remaining} bars remain; moment envelope taken as parabolic, 4M_u ξ(1-ξ)")
        log.add(S, f"Row {r + 1}: actual cut-off from the support", f"x_c[{r + 1}]", x_cut, "mm", r"x_c = x_t - a_l - l_\alpha",
                C.ref("curtailment"), "Bar runs to the support" if x_cut == 0 else f"Bar length {length / 1000:.2f} m")
    chk("Main girders", "Bars carried to the support (≥ 25% of span steel)", 0.25 * nb, n_keep, "bars", C.ref("end_support"), lower=True)

    # --------------------------------------------- anchorage at end support --
    Vu = max(g["Vu_out"], g["Vu_in"])
    Fs = log.add(S, "Force to anchor at the end support", "F_s", Vu * al / d, "kN", r"F_s = V_{Ed}\,\frac{a_l}{d}", C.ref("end_support"))
    As_need = Fs * 1e3 / fyd
    lb = anc["Girder bottom bars"]["lb"]
    lbnet_s = max(lb * As_need / (n_keep * ab), 0.3 * lb, 10 * inp.girder_bar_mm, 100)
    req = log.add(S, "Anchorage needed beyond the bearing face", "l_{req}", 2 / 3 * lbnet_s, "mm",
                  r"l_{req} = \tfrac{2}{3}\,l_{b,net},\; l_{b,net} = l_b \frac{F_s / f_{yd}}{A_{s,sup}}", C.ref("end_support"))
    avail = log.add(S, "Straight length available beyond the bearing face", "l_{av}",
                    (inp.girder_end_projection + inp.bearing_length / 2) * 1000 - end_c, "mm",
                    r"l_{av} = e_g + \tfrac{b_{brg}}{2} - c_{end}", "", "Girder end beyond the bearing centre plus half the bearing")
    bend = avail < req
    leg = 0.0
    if bend:
        H, B = allowances(inp.girder_bar_mm)
        leg = max(0.7 * req - avail + B, 10 * inp.girder_bar_mm) + (keep_rows - 1) * 2 * inp.girder_bar_mm   # bent rows are nested
        log.add(S, "Bent-up leg at the girder end", "l_{leg}", leg, "mm", r"\alpha_a = 0.7 \text{ for a 90° bend}", C.ref("anchorage"),
                "The straight length is not enough, so the bars are bent up at the end")
    chk("Main girders", "Anchorage at the end support", req * (0.7 if bend else 1), avail + (leg if bend else 0), "mm", C.ref("end_support"))
    out["end"] = {"Fs": Fs, "req": req, "avail": avail, "bend": bend, "leg": leg}
    try:
        from . import rebar_layout as RL
    except ImportError:
        import rebar_layout as RL
    coupled = RL.splice_type(inp, g) == "coupler" and Lg > inp.stock_length_m
    out["splice"] = "coupler" if coupled else "lap"
    if coupled:
        chk("Main girders", "Clear gap beside bar couplers (at least the aggregate size)", dg,
            RL.lap_gap(inp, g) + 2 * inp.girder_bar_mm - (1 + RL.COUPLER_DIA) / 2 * inp.girder_bar_mm, "mm", C.ref("couplers"),
            note=f"coupler outside diameter taken as {RL.COUPLER_DIA:g} times the bar size; check with the maker's data")
    elif Lg > inp.stock_length_m:
        chk("Main girders", "Clear gap beside lapped girder bars", smin, RL.lap_gap(inp, g), "mm", C.ref("bar_spacing"),
            note="lapped bars side by side; use couplers or a wider web if this fails")
    if inp.girder_bar_mm >= 20 and Lg > inp.stock_length_m and links_ok and not coupled:
        chk("Main girders", "Link spacing over laps (≤ 150 mm for φ ≥ 20)", min(g["s_links"], 150),
            150, "mm", C.ref("laps"), note="Close the links to 150 mm over each lap; stagger laps (≤ 50% at a section) away from mid-span")

    # ------------------------------------------------ side-face steel -------
    D = inp.girder_depth * 1000
    h_side = D - inp.slab_thickness * 1000 - (g["centroid"] + inp.girder_bar_mm)   # web face between bottom bars and slab
    side = {"needed": D > 1000}
    if D > 1000:
        Areq = log.add(S, "Side-face steel needed on each face", "A_{s,sur}", 0.01 * inp.girder_clear_cover_mm * h_side, "mm²",
                       r"A_{s,sur} = 0.01\,A_{ct,ext} = 0.01\,c\,h_w", C.ref("surface"), f"Web face height h_w = {h_side:.0f} mm")
        n_face = max(2, math.ceil(h_side / 200) - 1)
        dia = next(dd for dd in (10, 12, 16, 20) if n_face * area(dd) >= Areq)
        sp = h_side / (n_face + 1)
        log.add(S, "Side-face bars on each face", "n_{sur}", n_face, "bars", "", C.ref("surface"),
                f"{n_face} bars of {dia} mm at about {sp:.0f} mm (not more than 200 mm)")
        chk("Main girders", "Side-face bar spacing (≤ 200 mm)", sp, 200, "mm", C.ref("surface"))
        chk("Main girders", "Side-face steel area per face", Areq, n_face * area(dia), "mm²", C.ref("surface"))
        side.update(n=n_face, dia=dia, spacing=sp, h=h_side)
    out["side"] = side

    # ------------------------------------------------ deck slab -------------
    h = inp.slab_thickness * 1000
    chk("Deck slab", "Main bar spacing (≤ 2h, 250 mm)", s["spacing"], min(2 * h, 250), "mm", C.ref("slab_detail"))
    chk("Deck slab", "Long-direction bar spacing (≤ 2h, 250 mm)", s["long_spacing"], min(2 * h, 250), "mm", C.ref("slab_detail"))
    chk("Deck slab", "Clear gap between slab bars", max(inp.slab_bar_mm, dg + 10, 20), s["spacing"] - inp.slab_bar_mm, "mm", C.ref("bar_spacing"))
    As_main = 1000 * area(inp.slab_bar_mm) / s["spacing"]
    top_int = 1000 * area(inp.slab_bar_mm) / k["spacing_int"] if k["spacing_int"] else 0
    chk("Deck slab", "Top transverse steel over girders (≥ 60% of main)", 0.6 * As_main, top_int, "mm²/m", C.ref("slab_top"), lower=True)
    # top longitudinal (distribution) bars holding the top steel
    s_tl = min(2 * h, 250, 200)

    # ------------------------------------------------ laps of girder bars ----
    # Alternate bars (along a row and from row to row) take the two lap sets; check the share of the steel
    # lapped at one section against the 50% used for alpha_1 (Cl. 15.2.5.1(2)); go to alpha_1 = 1.5 if more.
    stock_mm = inp.stock_length_m * 1000
    run_g = Lg * 1000 - 2 * end_c
    to_sup = {r: True for r in range(keep_rows)}
    for st in out["stages"]:
        to_sup[st["row"] - 1] = st["to_support"]
    ext_g = (leg + allowances(inp.girder_bar_mm)[1]) if bend else 0.0
    worst = 0.0
    for set_ in (0, 1):
        lapped, present = 0, 0
        cs = None
        for r, nr in enumerate(row_sizes):
            if to_sup.get(r):
                dev = run_g + (2 * ext_g if r < keep_rows else 0)
                pl = lap_plan(0, dev, anc["Girder bottom bars"]["ls"], stock_mm)[set_]
                if pl:
                    cs = cs if cs is not None else pl[0] - (ext_g if r < keep_rows else 0)
                    lapped += sum(1 for q in range(nr) if (q + r) % 2 == set_)
        if cs is None:
            continue
        x_sec = cs - inp.girder_end_projection * 1000 + end_c          # lap centre, from the bearing (mm)
        for r, nr in enumerate(row_sizes):
            st = next((t for t in out["stages"] if t["row"] == r + 1), None)
            if st is None or st["to_support"] or st["x_cut"] <= x_sec <= L * 1000 - st["x_cut"]:
                present += nr
        worst = max(worst, 100 * lapped / present)
    out["lap_pct"] = worst
    if worst and not coupled:
        if worst > 50 + 1e-9:
            a1_ = lap_alpha1(worst)
            e_ = anc["Girder bottom bars"]
            e_["ls"] = max(e_["lbnet"] * a1_, 0.3 * a1_ * e_["lb"], 15 * e_["d"], 200)
            e_["a1"] = a1_
            log.add(S, "Lap length: Girder bottom bars (more than 50% lapped)", "l_s[Girder bottom bars]", e_["ls"], "mm",
                    r"l_s = \alpha_1 l_{b,net}", C.ref("laps"), f"α₁ = {a1_:g}: {worst:.0f}% of the bars lapped at one section")
            for row_ in out["anchorage"]:
                if row_["Bar"] == "Girder bottom bars":
                    row_["Lap l_s (mm)"] = e_["ls"]
        chk("Main girders", "Bottom bars lapped at one section (α₁ = 1.4 up to 50%)", worst, 50 if worst <= 50 else 100, "%",
            C.ref("laps"), note="alternate bars placed end for end; laps at least 1.3 l_s apart (Fig. 15.4(b))"
            + ("" if worst <= 50 else f"; more than 50% lapped, so l_s uses α₁ = {lap_alpha1(worst):g}"))

    # ------------------------------------------------ crash barrier ---------
    br = res.get("barrier")
    if br:
        E_ = "Crash barrier"
        kb = k_factor(40, fyk)                                                 # M40 barrier concrete
        chk(E_, "Main bar steel area (traffic face)", br["need"], br["prov"], "mm²/m", C.ref("barrier_load"), note=f"{br['dia']} mm at {br['s']:.0f} mm")
        for q_ in br["secs"]:
            chk(E_, f"Shear {q_['name']}", q_["V"], q_["VRdc"], "kN/m", C.ref("vrdc"))
        chk(E_, "Panel length (2.0 m to 3.5 m)", br["Lp"], 3.5, "m", C.ref("barrier_detail"))
        chk(E_, "Spacing of the upright bars (≤ 200 mm)", br["s"], 200, "mm", C.ref("barrier_detail"))
        chk(E_, "Steel area along the barrier, each face (≥ 50% of main)", 0.5 * br["prov"], br["prov_l"], "mm²/m", C.ref("barrier_detail"))
        chk(E_, "Steel area of the outer face bars (≥ 50% of main)", 0.5 * br["prov"], br["prov_o"], "mm²/m", C.ref("barrier_detail"))
        for q_ in k["acc"]:
            chk("Cantilever slab", f"Steel area for vehicle impact {q_['name']}", q_["As"], k["As_prov"], "mm²/m", C.ref("accidental"))

    if k["ok_depth"]:
        chk("Cantilever slab", "Clear gap between the top bars", max(inp.slab_bar_mm, inp.aggregate_mm + 10, 20.0), k["spacing"] - inp.slab_bar_mm, "mm",
            C.ref("bar_spacing"), note="too much steel for the width: reduce the overhang (more or wider spaced girders)")

    # ------------------------------------------------ bar bending schedule --
    # Counted from the bar layout (rebar_layout.py), the same bars the 3D model and the shop drawings show.
    W = inp.overall_width
    bars_all, G = RL.build(inp, res, out)
    out["bars"], out["geo"], out["ls_10"] = bars_all, G, G["ls_10"] * 1000
    if br and "bar_paths" in G:
        kfb = k_factor(fck, fyk)
        P1 = G["bar_paths"]["K1"]
        need_a = max(0.7 * kfb * br["dia"] * br["secs"][1]["need"] / br["prov"], 0.3 * kfb * br["dia"], 10 * br["dia"], 100)
        chk("Crash barrier", "Anchorage of the main bar in the slab (90° bend)", need_a, (math.dist(P1[0], P1[1]) - P1[1][1]) * 1000, "mm", C.ref("anchorage"))
        a_s3 = (0.55 - G["sc"] + G["s3leg"]) * 1000
        r_ = k["acc"][0]["As"] / k["As_prov"]
        need_s = max(0.7 * kfb * inp.slab_bar_mm * r_, 0.3 * kfb * inp.slab_bar_mm, 10 * inp.slab_bar_mm, 100)
        chk("Cantilever slab", "Anchorage of the top bars beyond the barrier face", need_s, a_s3, "mm", C.ref("anchorage"))
        out["barrier_anchor"] = {"K1": (need_a, (math.dist(P1[0], P1[1]) - P1[1][1]) * 1000), "S3": (need_s, a_s3)}
    M = G["marks"]
    ncg = len(G["cg"])
    sl = g["s_links"] if links_ok else None
    info = {"G1": ("Main girders: bottom bars to support", f"{keep_rows} bottom row(s)", None),
            M["top"]: ("Main girders: top (hanger) bars", "one in each link corner", None),
            M["outer"]: ("Main girders: outer links", f"{len(G['xl'])} sets per girder" + ("; 150 mm over laps" if G["zones"] else ""), sl),
            "S1": ("Deck slab: bottom transverse bars", "", s["spacing"]),
            "S2": ("Deck slab: bottom longitudinal bars", "", s["long_spacing"]),
            "S3": ("Cantilever: top bars", "both sides; bent down at the edge, past the outer girder by the anchorage length", k["spacing"]),
            "S4": ("Deck slab: top bars over inner girders", "0.3 of the panel each side of the girder", k["spacing_int"]),
            "S5": ("Deck slab: top longitudinal bars", "hold the top bars", G["s_tl"] * 1000),
            "C1": ("Cross girders: bottom bars", f"{ncg} cross girders; ends turned up into the outer girders", None),
            "C2": ("Cross girders: top bars", "ends turned down into the outer girders", None),
            "C3": ("Cross girders: links", f"{len(G['y_cl'])} per cross girder", c.get("s_links"))}
    if br:
        ns_ = len(G.get("bar_sets", []))
        info.update({"K1": ("Crash barrier: main bars, traffic face", f"{ns_} each side, tied beside S3 bars; foot turned towards the deck edge. Fix with the slab steel", br["s"]),
                     "K2": ("Crash barrier: outer face bars", f"{ns_} each side; foot turned inwards. Fix with the slab steel", br["s"]),
                     "K3": ("Crash barrier: bars along the sloping foot", f"{ns_} each side, tied beside K1; bends of 35° and 31° at the slope. Fix with the slab steel", br["s"]),
                     "K4": ("Crash barrier: bars along the panels", f"{br['n_panels']} panels each side; stop at every joint", br["s_l"]),
                     "K5": ("Crash barrier: continuous bars below the joints", "3 each side", None)})
    if M["side"]:
        info[M["side"]] = ("Main girders: side-face bars", f"{len(G['zside'])} each face", side["spacing"])
    if M["inner"]:
        info[M["inner"]] = ("Main girders: inner links", f"{legs}-legged sets, beside the outer links", sl)
    for i_, st in enumerate(out["stages"]):
        info[f"G{2 + i_}"] = (f"Main girders: row {st['row']} bars", "runs to support" if st["to_support"]
                              else f"stops {st['x_cut'] / 1000:.2f} m from each bearing", None)
    rows_out, seen = [], {}
    for b_ in bars_all:
        if b_["mark"] in seen:
            seen[b_["mark"]]["No."] += 1
            continue
        member, note, spacing = info[b_["base"]]
        g_, sp_ = b_["geom"], G["seps"].get(b_["base"])
        if g_["type"] == "bar":
            nl = sum(1 for e_ in g_["legs"] if e_)
            shp = ("Straight" if nl == 0 else ("Bent up" if g_["legs"][0][0] == "up" else "Bent down") + (" both ends" if nl == 2 else " one end"))
        elif g_["type"] == "path":
            shp = "Bent, 90° foot" if len(g_["seg"]) == 2 else "Bent along the sloping face, 90° foot"
        else:
            shp = "Closed link, 135° hooks"
        if sp_:
            nk = len({x_["mark"] for x_ in bars_all if x_["base"] == b_["base"]})
            how = (f"lap {sp_['ls'] * 1000:.0f} mm; alternate bars placed end for end, so laps are {sp_['sep']:.2f} m apart (≥ 1.3 l_s)"
                   if sp_["type"] == "lap" else f"joined by couplers; alternate bars placed end for end, so couplers are {sp_['sep']:.2f} m apart")
            note = (note + "; " if note else "") + f"piece {b_['i'] + 1} of {nk}; " + how
        seen[b_["mark"]] = r_ = {"Mark": b_["mark"], "Member": member, "Bar (mm)": int(b_["dia"]), "Shape": shp,
                                 "Spacing (mm)": int(spacing + 1e-6) if spacing else None, "No.": 1, "Cutting length (m)": b_["cut"] / 1000,
                                 "Lap (mm)": int(round(sp_["ls"] * 1000)) if sp_ else 0, "Total length (m)": 0.0,
                                 "Unit mass (kg/m)": mass(b_["dia"]), "Weight (kg)": 0.0, "Note": note, "geom": g_}
        rows_out.append(r_)
    for r_ in rows_out:
        r_["Total length (m)"] = round(r_["Cutting length (m)"] * r_["No."], 1)
        r_["Weight (kg)"] = round(r_["Unit mass (kg/m)"] * r_["Cutting length (m)"] * r_["No."], 1)
    out["couplers"] = sum((sp_["n"] - 1) * G["rows"][r_] for r_, mk in enumerate(G["rowmark"])
                          for sp_ in [G["seps"].get(f"{mk}:{r_}")] if sp_ and sp_["type"] == "coupler") * inp.n_girders
    chk("Cross girders", "Steel area with the bars raised clear of the girder bars",
        c["Ast"] * (inp.cross_girder_depth * 1000 - 75) / ((inp.girder_depth - G["z_c1"]) * 1000), c["nbar"] * area(inp.cross_girder_bar_mm),
        "mm²", "")
    # group by member, in the order a site works: deck slab, main girders, cross girders, crash barriers
    order = [("S", "Deck slab"), ("G", "Main girders"), ("C", "Cross girders"), ("K", "Crash barriers")]
    for r_ in rows_out:
        r_["Section"] = next((nm for pre, nm in order if r_["Mark"].startswith(pre)), "Other")
        for pref in ("Deck slab: ", "Cantilever: ", "Main girders: ", "Cross girders: ", "Crash barrier: "):
            if r_["Member"].startswith(pref):                                # the section heading names the member
                m_ = ("Cantilever " if pref == "Cantilever: " else "") + r_["Member"][len(pref):]
                r_["Member"] = m_[0].upper() + m_[1:]
    names = [nm for _, nm in order] + ["Other"]
    rows_out.sort(key=lambda r_: (names.index(r_["Section"]), int("".join(ch for ch in r_["Mark"] if ch.isdigit())), r_["Mark"]))
    for i_, r_ in enumerate(rows_out, start=1):                              # running serial number, first column
        old = dict(r_)
        r_.clear()
        r_.update({"Sl. No.": i_, **old})
    out["sections"] = []
    for nm in names:
        rs = [r_ for r_ in rows_out if r_["Section"] == nm]
        if rs:
            out["sections"].append({"name": nm, "rows": rs, "kg": round(sum(r_["Weight (kg)"] for r_ in rs), 1),
                                    "by_dia": {d_: round(sum(r_["Weight (kg)"] for r_ in rs if r_["Bar (mm)"] == d_), 1)
                                               for d_ in sorted({r_["Bar (mm)"] for r_ in rs})}})
    out["schedule"] = rows_out
    tot = sum(r["Weight (kg)"] for r in rows_out)
    out["total_kg"] = tot
    out["by_dia"] = {d_: round(sum(r["Weight (kg)"] for r in rows_out if r["Bar (mm)"] == d_), 1)
                     for d_ in sorted({r["Bar (mm)"] for r in rows_out})}
    deck_area = W * Lg
    out["kg_per_m2"] = tot / deck_area
    log.add(S, "Total reinforcement", "W_s", tot / 1000, "t", "", C.ref("bar_mass"),
            f"{tot / deck_area:.0f} kg per m² of deck; cutting lengths rounded up to 25 mm (IS 2502 Cl. 5.1.1)")
    return out
