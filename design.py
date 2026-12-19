"""Design of deck slab, main girders and cross girders (Courbon's method).

Follows the procedure of the textbook worked example (bridge2.pdf, Example 8.7)
with the differences listed in the validation report.
"""
import math
from .inputs import BridgeInput
from .calclog import CalcLog
from . import irc
from .pigeaud import pigeaud

AA = irc.CLASS_AA_TRACKED
F = irc.LOAD_FACTORS_ULS


def bar_area(d_mm):
    return math.pi * d_mm ** 2 / 4


# ===================================================== 1. Deck slab =========
def design_deck_slab(inp: BridgeInput, log: CalcLog) -> dict:
    S = "Deck slab"
    t, wc = inp.slab_thickness, inp.wearing_coat
    B, L = inp.girder_spacing, inp.cross_girder_spacing      # panel (c/c)
    W1 = AA["total_load"] / 2                                 # one track

    g_slab = log.add(S, "Self weight of slab", "g_s", t * inp.gamma_concrete, "kN/m²",
                     r"g_s = t\,\gamma_c")
    g_wc = log.add(S, "Wearing coat", "g_{wc}", wc * inp.gamma_wc, "kN/m²",
                   r"g_{wc} = t_{wc}\,\gamma_{wc}")
    g = log.add(S, "Total dead load", "g", g_slab + g_wc, "kN/m²")

    # --- Live load moment: one track at the centre of the panel ------------
    u = log.add(S, "Load spread across span", "u", AA["track_width"] + 2 * wc, "m",
                r"u = 0.85 + 2\,t_{wc}", "IRC 112 Annex B (45° dispersion through wearing coat)")
    v = log.add(S, "Load spread along span", "v", AA["track_length"] + 2 * wc, "m",
                r"v = 3.6 + 2\,t_{wc}")
    m1, m2 = pigeaud(B, L, u, v)
    log.add(S, "Pigeaud coefficient (short span)", "m_1", m1, "-",
            r"m_1 = M_x/W \text{ (Navier series, } \nu=0)", "Pigeaud's theory",
            "Computed from plate theory instead of read off the curves.")
    log.add(S, "Pigeaud coefficient (long span)", "m_2", m2, "-")
    mu = 0.15
    imp = log.add(S, "Impact factor (slab panel)", "I_s", irc.impact_tracked(B), "-",
                  "", "IRC 6 Cl. 208.2 (tracked, span ≤ 5 m: 25%)")
    cont = 0.8
    MBL = log.add(S, "LL moment, short span (incl. impact, continuity)", "M_{BL}",
                  (1 + imp) * cont * W1 * (m1 + mu * m2), "kN·m",
                  r"M_{BL} = (1+I)\,(0.8)\,W\,(m_1 + 0.15\,m_2)", "",
                  "0.8 = continuity factor; 0.15 = Poisson's ratio of concrete")
    MLL = log.add(S, "LL moment, long span", "M_{LL}",
                  (1 + imp) * cont * W1 * (m2 + mu * m1), "kN·m",
                  r"M_{LL} = (1+I)\,(0.8)\,W\,(m_2 + 0.15\,m_1)")

    # --- Dead load moments: UDL over the whole panel ----------------------
    Wd = g * B * L
    d1, d2 = pigeaud(B, L, B, L)
    log.add(S, "Pigeaud coefficient, UDL (short)", "m_{1d}", d1, "-")
    log.add(S, "Pigeaud coefficient, UDL (long)", "m_{2d}", d2, "-")
    MBD = log.add(S, "DL moment, short span", "M_{BD}", cont * Wd * (d1 + mu * d2), "kN·m",
                  r"M_{BD} = 0.8\,(g B L)(m_1 + 0.15\,m_2)")
    MLD = log.add(S, "DL moment, long span", "M_{LD}", cont * Wd * (d2 + mu * d1), "kN·m")

    # --- Live load shear: track placed with its spread just inside the face
    l0 = B - inp.girder_width
    disp = AA["track_width"] + 2 * (wc + t)
    x = log.add(S, "Load position from beam face", "x", disp / 2, "m",
                r"x = (0.85 + 2(t_{wc}+t))/2")
    ratio = (L - inp.cross_girder_width) / l0
    alpha = log.add(S, "Effective width coefficient", "\\alpha", irc.alpha_continuous(ratio), "-",
                    "", "IRC 112 Annex B, continuous slab", f"ratio = {ratio:.2f}", verify=True)
    beff = log.add(S, "Effective width of slab", "b_{eff}",
                   alpha * x * (1 - x / l0) + AA["track_length"] + 2 * wc, "m",
                   r"b_{eff} = \alpha\,x\,(1 - x/l_0) + b_1", "IRC 112 Annex B")
    VBL = log.add(S, "LL shear (incl. impact)", "V_{BL}",
                  (1 + imp) * (W1 / beff) * (l0 - x) / l0, "kN/m",
                  r"V_{BL} = (1+I)\,\frac{W}{b_{eff}}\,\frac{l_0 - x}{l_0}")
    VBD = log.add(S, "DL shear", "V_{BD}", g * l0 / 2, "kN/m", r"V_{BD} = g\,l_0/2")

    # --- Ultimate ---------------------------------------------------------
    Mu = log.add(S, "Design ULS moment, short span", "M_u",
                 F["dead"] * MBD + F["live"] * MBL, "kN·m",
                 r"M_u = 1.35\,M_{BD} + 1.5\,M_{BL}", F["clause"])
    MuL = log.add(S, "Design ULS moment, long span", "M_{uL}",
                  F["dead"] * MLD + F["live"] * MLL, "kN·m")
    Vu = log.add(S, "Design ULS shear", "V_u", F["dead"] * VBD + F["live"] * VBL, "kN/m")

    # --- Section ----------------------------------------------------------
    b = 1000.0
    d = log.add(S, "Effective depth", "d", t * 1000 - inp.slab_cover_mm - inp.slab_bar_mm / 2,
                "mm", r"d = t - c - \phi/2")
    d_req = math.sqrt(Mu * 1e6 / (0.138 * inp.fck * b))
    log.add(S, "Depth required (balanced section)", "d_{req}", d_req, "mm",
            r"d_{req} = \sqrt{M_u / (0.138 f_{ck} b)}", "", "", verify=True)
    if d_req > d:
        log.warn(f"Deck slab: effective depth {d:.0f} mm < required {d_req:.0f} mm.")
    Ast = log.add(S, "Steel required, short span", "A_{st}",
                  max(irc.ast_singly(Mu, b, d, inp.fck, inp.fyk), irc.as_min(inp.fck, inp.fyk, b, d)),
                  "mm²/m", r"M_u = 0.87 f_y A_{st} d\,(1 - \tfrac{A_{st} f_y}{b d f_{ck}})",
                  "IRC 112 Cl. 8.2 / Cl. 16.5.1.1 (minimum)")
    ab = bar_area(inp.slab_bar_mm)
    if inp.slab_bar_spacing_mm:
        s = inp.slab_bar_spacing_mm
        note = "spacing fixed by the user"
    else:
        s = min(math.floor(1000 * ab / Ast / 10) * 10, 250)
        note = "spacing chosen for flexure"
        # More tension steel raises V_Rd,c: tighten spacing until shear passes
        while s > 100 and irc.vrdc(inp.fck, b, d, 1000 * ab / s)["VRdc"] < Vu:
            s -= 10
            note = "spacing reduced so the slab passes shear without links"
    As_prov = log.add(S, "Steel provided", "A_{s,prov}", 1000 * ab / s, "mm²/m",
                      "", "", f"{inp.slab_bar_mm:.0f} mm bars at {s:.0f} mm ({note})")
    if As_prov < Ast:
        log.warn("Deck slab: steel provided is less than required.")

    # long span steel
    dL = d - inp.slab_bar_mm / 2 - 5
    AstL = max(irc.ast_singly(MuL, b, dL, inp.fck, inp.fyk), irc.as_min(inp.fck, inp.fyk, b, dL))
    log.add(S, "Steel required, long span", "A_{stL}", AstL, "mm²/m")
    sL = min(math.floor(1000 * bar_area(10) / AstL / 10) * 10, 250)

    # --- Shear check ------------------------------------------------------
    vr = irc.vrdc(inp.fck, b, d, As_prov)
    VRdc = log.add(S, "Shear resistance of slab", "V_{Rd,c}", vr["VRdc"], "kN/m",
                   r"V_{Rd,c} = 0.12\,k\,(80\rho_1 f_{ck})^{0.33}\, b_w d \ \ge\ \nu_{min} b_w d",
                   "IRC 112 Cl. 10.3.2")
    if VRdc < Vu:
        log.warn(f"Deck slab: V_u = {Vu:.1f} kN/m exceeds V_Rd,c = {VRdc:.1f} kN/m. "
                 "Increase the slab thickness or the tension steel.")

    # --- Crack control (rare combination) ---------------------------------
    ae = inp.Es_gpa / inp.Ec_gpa
    # 0.5 b x^2 = ae As (d - x)
    A_ = 0.5 * b; B_ = ae * As_prov; C_ = -ae * As_prov * d
    xna = (-B_ + math.sqrt(B_ ** 2 - 4 * A_ * C_)) / (2 * A_)
    log.add(S, "Neutral axis (cracked, elastic)", "x", xna, "mm",
            r"\tfrac{1}{2} b x^2 = \alpha_e A_s (d - x)")
    Mser = MBD + MBL
    sig = log.add(S, "Steel stress at service", "\\sigma_s",
                  Mser * 1e6 / ((d - xna / 3) * As_prov), "N/mm²",
                  r"\sigma_s = \frac{M_{BD}+M_{BL}}{(d - x/3)A_s}", "IRC 112 Cl. 12.3.4",
                  "Rare combination (DL + LL). The textbook used LL only.")
    dmax, smax = irc.crack_limits(sig)
    log.add(S, "Max bar diameter for w_k = 0.3 mm", "\\phi_{max}", dmax, "mm",
            "", "IRC 112 Table 12.2", verify=True)
    log.add(S, "Max bar spacing for w_k = 0.3 mm", "s_{max}", smax, "mm",
            "", "IRC 112 Table 12.3", verify=True)
    if sig > 0.8 * inp.fyk:
        log.warn("Deck slab: steel stress exceeds 0.8 f_yk.")
    if inp.slab_bar_mm > dmax or s > smax:
        log.warn("Deck slab: crack control limits not met.")

    return {"Mu": Mu, "Vu": Vu, "d": d, "Ast": Ast, "bar": inp.slab_bar_mm, "spacing": s,
            "As_prov": As_prov, "long_bar": 10, "long_spacing": sL, "VRdc": VRdc,
            "sigma_s": sig, "MBL": MBL, "MBD": MBD, "VBL": VBL, "VBD": VBD}


# ===================================================== 2. Main girders ======
def courbon_factors(inp: BridgeInput, track_centres: list[float], loads: list[float]) -> list[float]:
    """Share of total load taken by each girder (equal girders). Courbon's method."""
    xs = inp.girder_positions()
    P = sum(loads)
    e = sum(p * x for p, x in zip(loads, track_centres)) / P
    sx2 = sum(x * x for x in xs)
    return [(1 / len(xs) + e * x / sx2) for x in xs], e


def lever_rule(xs: list[float], loads: list[tuple[float, float]]) -> list[float]:
    """Reactions on girders treating the slab as simply supported between girders."""
    R = [0.0] * len(xs)
    for P, z in loads:
        for i in range(len(xs) - 1):
            if xs[i] <= z <= xs[i + 1]:
                s = xs[i + 1] - xs[i]
                R[i] += P * (xs[i + 1] - z) / s
                R[i + 1] += P * (z - xs[i]) / s
                break
        else:
            raise ValueError("Load outside girders: cantilever not handled in v1.")
    return R


def beam_max_moment(L, w, point_loads):
    """Max moment and support shear of a simply supported beam (UDL + point loads)."""
    RA = w * L / 2 + sum(P * (L - a) / L for P, a in point_loads)
    best = (0.0, 0.0)
    for i in range(0, 1601):
        x = L * i / 1600
        M = RA * x - w * x * x / 2 - sum(P * (x - a) for P, a in point_loads if a < x)
        if M > best[0]:
            best = (M, x)
    return best[0], best[1], RA


def effective_flange(inp: BridgeInput, outer: bool) -> float:
    """IRC 112 Cl. 7.6.1.2: b_eff = b_w + sum(0.2 b_i + 0.1 l_0) <= b_w + sum(b_i)."""
    l0 = inp.span
    bi_in = (inp.girder_spacing - inp.girder_width) / 2
    bi_out = inp.overhang - inp.girder_width / 2
    parts = [bi_in, bi_out if outer else bi_in]
    return inp.girder_width + sum(min(0.2 * b + 0.1 * l0, 0.2 * l0, b) for b in parts)


def design_girders(inp: BridgeInput, log: CalcLog, slab: dict) -> dict:
    S = "Main girders"
    xs = inp.girder_positions()
    n = len(xs)
    W = AA["total_load"]; W1 = W / 2

    # --- Courbon reaction factors -----------------------------------------
    left = -inp.carriageway / 2 + AA["clearance_kerb"] + AA["track_width"] / 2
    tracks = [left, left + AA["track_cc"]]
    fac, e = courbon_factors(inp, tracks, [W1, W1])
    log.add(S, "Eccentricity of Class AA", "e", abs(e), "m",
            r"e = \tfrac{B}{2} - 1.2 - 0.425 - 1.025", AA["clause"],
            "Vehicle kept 1.2 m from the kerb for maximum eccentricity")
    log.add(S, "Courbon factor, outer girder", "R_A", fac[0], "× W",
            r"R_i = W\left[\tfrac{1}{n} + \tfrac{e\,x_i}{\sum x^2}\right]", "Courbon's method")
    inner_fac = max(fac[1:-1])
    log.add(S, "Courbon factor, inner girder", "R_B", inner_fac, "× W")
    ratio = inp.span / inp.carriageway
    if not 2.0 <= ratio <= 4.0:
        log.warn(f"Courbon's method: span/width = {ratio:.2f} is outside the usual 2-4 range.")

    # --- Live load moment --------------------------------------------------
    imp = log.add(S, "Impact factor (girder)", "I_g", irc.impact_tracked(inp.span), "-",
                  "", "IRC 6 Cl. 208.2")
    lt = AA["track_length"]
    M_LL = log.add(S, "Max LL moment (whole vehicle)", "M_{LL,0}",
                   W * (inp.span / 4 - lt / 8), "kN·m",
                   r"M = W\left(\tfrac{L}{4} - \tfrac{3.6}{8}\right)", "",
                   "Track centred at mid-span (influence line)")
    ML_out = log.add(S, "LL moment, outer girder", "M_{L,A}", M_LL * (1 + imp) * fac[0], "kN·m",
                     r"M_{L,A} = M\,(1+I)\,R_A")
    ML_in = log.add(S, "LL moment, inner girder", "M_{L,B}", M_LL * (1 + imp) * inner_fac, "kN·m")

    # --- Live load shear (textbook placement + lever rule) ---------------
    a = lt / 2
    long_fac = (inp.span - a) / inp.span
    zB = xs[1]
    R = lever_rule(xs, [(W1, zB), (W1, zB - AA["track_cc"])])
    VL_in = log.add(S, "LL shear, inner girder", "V_{L,B}", R[1] * long_fac * (1 + imp), "kN",
                    r"V = (1+I)\,R_{lever}\,\tfrac{L - 1.8}{L}", "",
                    "One track over girder B, the other 2.05 m towards A, at the support")
    VL_out = log.add(S, "LL shear, outer girder", "V_{L,A}", R[0] * long_fac * (1 + imp), "kN")

    # --- Dead load ----------------------------------------------------------
    gc = inp.gamma_concrete
    c = inp.overhang - inp.kerb_width - inp.girder_width / 2   # clear slab beyond rib face
    side = (inp.railing_load + inp.wearing_coat * c * inp.gamma_wc
            + inp.slab_thickness * c * gc
            + (inp.kerb_depth + inp.slab_thickness) * inp.kerb_width * gc)
    log.add(S, "Kerb, railing and cantilever per side", "g_{side}", side, "kN/m")
    mid = inp.overall_width - 2 * (inp.kerb_width + c)
    g_deck = log.add(S, "Deck load per girder", "g_d",
                     (2 * side + (inp.slab_thickness * gc + inp.wearing_coat * inp.gamma_wc) * mid) / n,
                     "kN/m", "", "", "Shared equally by all girders (as in the textbook)")
    g_rib = log.add(S, "Rib self weight", "g_r",
                    inp.girder_width * (inp.girder_depth - inp.slab_thickness) * gc, "kN/m",
                    r"g_r = b_w (D - t)\,\gamma_c")
    w = log.add(S, "Total DL on girder", "w", g_deck + g_rib, "kN/m")
    g_cg = inp.cross_girder_width * (inp.cross_girder_depth - inp.slab_thickness) * gc
    P_cg = log.add(S, "Cross girder load on girder", "P_{cg}", g_cg * inp.girder_spacing, "kN",
                   r"P = b_{cg}(D_{cg} - t)\gamma_c \times s")
    ncg = round(inp.span / inp.cross_girder_spacing)
    pts = [(P_cg, i * inp.span / ncg) for i in range(1, ncg)]
    MD, xM, RD = beam_max_moment(inp.span, w, pts)
    MD = log.add(S, "DL moment", "M_D", MD, "kN·m", r"M_D = \tfrac{wL^2}{8} + \sum P a(L-a)/L")
    VD = log.add(S, "DL shear at support", "V_D", RD, "kN")

    # --- ULS --------------------------------------------------------------
    Mu_out = log.add(S, "ULS moment, outer girder", "M_{u,A}", F["dead"] * MD + F["live"] * ML_out, "kN·m",
                     r"M_u = 1.35 M_D + 1.5 M_L", F["clause"])
    Mu_in = log.add(S, "ULS moment, inner girder", "M_{u,B}", F["dead"] * MD + F["live"] * ML_in, "kN·m")
    Vu_out = log.add(S, "ULS shear, outer girder", "V_{u,A}", F["dead"] * VD + F["live"] * VL_out, "kN")
    Vu_in = log.add(S, "ULS shear, inner girder", "V_{u,B}", F["dead"] * VD + F["live"] * VL_in, "kN")
    Mu, Vu = max(Mu_out, Mu_in), max(Vu_out, Vu_in)
    outer_governs = Mu_out >= Mu_in

    # --- Flexure -----------------------------------------------------------
    D = inp.girder_depth * 1000
    d = log.add(S, "Effective depth", "d", D - inp.girder_eff_cover_mm, "mm")
    bf = log.add(S, "Effective flange width", "b_{eff}",
                 effective_flange(inp, outer_governs) * 1000, "mm",
                 r"b_{eff} = b_w + \sum \min(0.2 b_i + 0.1 l_0,\ 0.2 l_0,\ b_i)",
                 "IRC 112 Cl. 7.6.1.2")
    Df = inp.slab_thickness * 1000
    # 0.36 fck bf xu (d - 0.42 xu) = Mu
    a2, b2, c2 = 0.36 * inp.fck * bf * 0.42, -0.36 * inp.fck * bf * d, Mu * 1e6
    xu = log.add(S, "Neutral axis depth", "x_u",
                 (-b2 - math.sqrt(b2 * b2 - 4 * a2 * c2)) / (2 * a2), "mm",
                 r"M_u = 0.36 f_{ck} b_{eff} x_u (d - 0.42 x_u)")
    if xu > Df:
        log.warn("Girder: neutral axis falls in the web; flanged-section formula not in v1.")
    Ast = log.add(S, "Tension steel required", "A_{st}",
                  max(irc.ast_singly(Mu, bf, d, inp.fck, inp.fyk),
                      irc.as_min(inp.fck, inp.fyk, inp.girder_width * 1000, d)), "mm²",
                  r"M_u = 0.87 f_y A_{st} d\,(1 - \tfrac{A_{st} f_y}{b d f_{ck}})", "IRC 112 Cl. 8.2")
    ab = bar_area(inp.girder_bar_mm)
    nbar = math.ceil(Ast / ab)
    gap = max(inp.girder_bar_mm, 25.0)
    avail = inp.girder_width * 1000 - 2 * (inp.girder_clear_cover_mm + inp.stirrup_bar_mm)
    per_row = max(2, int((avail + gap) // (inp.girder_bar_mm + gap)))
    rows = math.ceil(nbar / per_row)
    log.add(S, "Bars provided", "n", nbar, "nos",
            "", "", f"{nbar} bars of {inp.girder_bar_mm:.0f} mm in {rows} rows of {per_row}")
    As_prov = nbar * ab
    centroid = (inp.girder_clear_cover_mm + inp.stirrup_bar_mm + inp.girder_bar_mm / 2
                + (rows - 1) * (inp.girder_bar_mm + gap) / 2)
    log.add(S, "Depth to steel centroid", "c_{eff}", centroid, "mm", "", "",
            f"Assumed {inp.girder_eff_cover_mm:.0f} mm")

    # --- Shear -------------------------------------------------------------
    bw = inp.girder_width * 1000
    vr = irc.vrdc(inp.fck, bw, d, As_prov)
    VRdc = log.add(S, "Shear resistance without links", "V_{Rd,c}", vr["VRdc"], "kN",
                   r"V_{Rd,c} = 0.12\,k\,(80\rho_1 f_{ck})^{0.33} b_w d", "IRC 112 Cl. 10.3.2")
    Asw = inp.stirrup_legs * bar_area(inp.stirrup_bar_mm)
    sh = irc.shear_links(Vu, inp.fck, inp.fyk, bw, d, Asw)
    if not sh["ok"]:
        log.warn("Girder: " + sh["msg"])
        sh = {"s_prov": float("nan"), "cot": float("nan"), "VRdmax": sh["C"] / 2}
    else:
        log.add(S, "Strut angle", "\\cot\\theta", sh["cot"], "-",
                r"V_{Ed} \le \frac{b_w z \nu_1 f_{cd}}{\cot\theta + \tan\theta},\ 1 \le \cot\theta \le 2.5",
                "IRC 112 Cl. 10.3.3.2", "", verify=True)
        log.add(S, "Link spacing required", "s_{req}", sh["s_req"], "mm",
                r"s = \frac{A_{sw}\, z\, f_{ywd} \cot\theta}{V_{Ed}}", "IRC 112 Cl. 10.3.3.2",
                "Links carry the full shear when V_Ed > V_Rd,c", verify=True)
        log.add(S, "Link spacing provided", "s_v", sh["s_prov"], "mm", "",
                "IRC 112 Cl. 16.5.3 (s ≤ 0.75 d, ρ_w,min)",
                f"{inp.stirrup_bar_mm:.0f} mm {inp.stirrup_legs}-legged links")

    return {"Mu_out": Mu_out, "Mu_in": Mu_in, "Vu_out": Vu_out, "Vu_in": Vu_in,
            "MD": MD, "VD": VD, "ML_out": ML_out, "ML_in": ML_in, "VL_out": VL_out, "VL_in": VL_in,
            "fac_out": fac[0], "fac_in": inner_fac, "w": w, "P_cg": P_cg, "cg_positions": [p[1] for p in pts],
            "d": d, "bf": bf, "xu": xu, "Ast": Ast, "nbar": nbar, "rows": rows, "per_row": per_row,
            "As_prov": As_prov, "VRdc": VRdc, "s_links": sh["s_prov"], "tracks": tracks,
            "centroid": centroid}


# ===================================================== 3. Cross girders =====
def design_cross_girders(inp: BridgeInput, log: CalcLog) -> dict:
    S = "Cross girders"
    xs = inp.girder_positions(); n = len(xs)
    s, a = inp.girder_spacing, inp.cross_girder_spacing
    gc = inp.gamma_concrete
    g = inp.slab_thickness * gc + inp.wearing_coat * inp.gamma_wc
    g_self = inp.cross_girder_width * (inp.cross_girder_depth - inp.slab_thickness) * gc
    # triangular slab loads from both sides, smeared over the bay (textbook)
    g_slab = log.add(S, "Slab load on cross girder", "g_{sl}",
                     2 * 0.5 * s * (s / 2) * g / s, "kN/m", r"g = 2 \cdot \tfrac12 s \tfrac{s}{2} g / s",
                     "", "45° load dispersion from the panels on both sides")
    w = log.add(S, "Total DL on cross girder", "w_{cg}", g_slab + g_self, "kN/m")
    span = xs[-1] - xs[0]
    R_D = log.add(S, "DL reaction per girder (rigid)", "R_D", w * span / n, "kN")

    lt = AA["track_length"]
    P = log.add(S, "Track load on cross girder", "P",
                AA["total_load"] / 2 * (1 - (lt / 2) / (2 * a)), "kN",
                r"P = W_1\left(1 - \frac{1.8/2}{a}\right)", "",
                "Track centred on the cross girder; panels simply supported")
    imp = irc.impact_tracked(inp.span)
    loads = [(P, xs[1] - AA["track_cc"] / 2), (P, xs[1] + AA["track_cc"] / 2)]
    fac, e = courbon_factors(inp, [z for _, z in loads], [p for p, _ in loads])
    Rl = [2 * P * f for f in fac]
    best = 0.0
    for _, zp in loads:
        M = sum(R * (zp - x) for R, x in zip(Rl, xs) if x < zp) - sum(p * (zp - z) for p, z in loads if z < zp)
        best = max(best, M)
    ML = log.add(S, "LL moment incl. impact", "M_L", best * (1 + imp), "kN·m", "", "",
                 "Tracks placed symmetrically about the middle girder")
    z1 = loads[0][1] - xs[0]
    MD = log.add(S, "DL moment at load point", "M_D", R_D * z1 - w * z1 ** 2 / 2, "kN·m")
    VL = log.add(S, "LL shear incl. impact", "V_L", max(Rl) * (1 + imp), "kN")
    Mu = log.add(S, "ULS moment", "M_u", F["dead"] * MD + F["live"] * ML, "kN·m", "", F["clause"])
    Vu = log.add(S, "ULS shear", "V_u", F["dead"] * R_D + F["live"] * VL, "kN")
    d = inp.cross_girder_depth * 1000 - 75
    b = inp.cross_girder_width * 1000
    Ast = log.add(S, "Steel required (rectangular)", "A_{st}",
                  max(irc.ast_singly(Mu, b, d, inp.fck, inp.fyk), irc.as_min(inp.fck, inp.fyk, b, d)),
                  "mm²", "", "IRC 112 Cl. 8.2 / 16.5.1.1")
    nb = max(2, math.ceil(Ast / bar_area(inp.cross_girder_bar_mm)))
    log.add(S, "Bars top and bottom", "n_{cg}", nb, "nos")
    vr = irc.vrdc(inp.fck, b, d, nb * bar_area(inp.cross_girder_bar_mm))
    sh = irc.shear_links(Vu, inp.fck, inp.fyk, b, d, 2 * bar_area(inp.stirrup_bar_mm))
    log.add(S, "2-legged link spacing", "s_{v,cg}", sh.get("s_prov", float("nan")), "mm",
            "", "IRC 112 Cl. 10.3.3.2 / 16.5.3", verify=True)
    return {"Mu": Mu, "Vu": Vu, "ML": ML, "MD": MD, "Ast": Ast, "nbar": nb,
            "s_links": sh.get("s_prov"), "VRdc": vr["VRdc"], "w": w, "P": P}
