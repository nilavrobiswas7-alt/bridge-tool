"""Design of deck slab, main girders and cross girders (Courbon's method).

Follows the procedure of the textbook worked example (bridge2.pdf, Example 8.7)
with the differences listed in the validation report.
"""
import math
from inputs import BridgeInput
from calclog import CalcLog
import irc
import clauses as C
from pigeaud import pigeaud
import liveload as LL
import barrier as BR

AA = irc.CLASS_AA_TRACKED
F = irc.LOAD_FACTORS_ULS


def uls(inp, D, Dwc, Lv):
    """IRC 6:2017 Table B.2: 1.35 on structural dead load, 1.75 on surfacing, 1.5 on live load."""
    return F["dead"] * (D - Dwc) + inp.gamma_surfacing_uls * Dwc + F["live"] * Lv


def vehicle_keys(inp):
    """Vehicles checked: the heavy ones chosen, plus Class A where the lane rules allow it."""
    keys = list(inp.vehicles)
    if inp.class_a:
        keys.append("A")
    return keys


def bar_area(d_mm):
    return math.pi * d_mm ** 2 / 4


# ===================================================== 1. Deck slab =========
def design_deck_slab(inp: BridgeInput, log: CalcLog) -> dict:
    S = "Deck slab"
    t, wc = inp.slab_thickness, inp.wearing_coat
    B, L = inp.girder_spacing, inp.cross_girder_spacing      # panel (c/c)
    W1 = AA["total_load"] / 2                                 # one track

    g_slab = log.add(S, "Self weight of slab", "g_s", t * inp.gamma_concrete, "kN/m²",
                     r"g_s = t\,\gamma_c", C.ref("unit_weights"))
    g_wc = log.add(S, "Wearing coat", "g_{wc}", wc * inp.gamma_wc, "kN/m²",
                   r"g_{wc} = t_{wc}\,\gamma_{wc}", C.ref("unit_weights"))
    g = log.add(S, "Total dead load", "g", g_slab + g_wc, "kN/m²")

    # --- Live load moment: each vehicle in its worst position in the panel -
    mu = inp.poisson
    cont = 0.8
    cases = []
    for key in vehicle_keys(inp):
        v = LL.local_vehicle(key)
        Mx, My, how = LL.slab_live_moment(v, B, L, wc, mu, inp.carriageway)
        I = v.impact(B)
        cases.append({"key": key, "name": v.name + (f" ({how})" if how else ""), "Mx": Mx, "My": My, "I": I,
                      "M": (1 + I) * cont * Mx, "ML": (1 + I) * cont * My, "vehicle": v})
    for c in cases:
        log.add(S, f"LL moment, short span: {c['name']}", f"M_{{BL}}[{c['key']}]", c["M"], "kN·m",
                r"M = (1+I)\,(0.8)\,\sum P_k (m_{1k} + \mu\,m_{2k})", "Pigeaud's method; " + C.ref("poisson"),
                f"Impact I = {c['I']:.3f} ({c['vehicle'].impact_text()}, slab span {B:g} m)")
    gov = max(cases, key=lambda c: c["M"])
    if gov["vehicle"].kind == "tracked":                      # single patch: show the classic steps
        v = gov["vehicle"]
        u = log.add(S, "Load spread across span", "u", v.lines[0][1] + 2 * wc, "m",
                    r"u = a_t + 2\,t_{wc}", C.ref("effective_width") + " (45° dispersion through wearing coat)")
        vv = log.add(S, "Load spread along span", "v", v.axles[0][2] + 2 * wc, "m", r"v = l_t + 2\,t_{wc}")
        m1, m2 = pigeaud(B, L, u, min(vv, L))
        log.add(S, "Pigeaud coefficient (short span)", "m_1", m1, "-",
                r"m_1 = M_x/W \text{ (Navier series, } \nu=0)", "Pigeaud's theory",
                "Computed from plate theory instead of read off the curves.")
        log.add(S, "Pigeaud coefficient (long span)", "m_2", m2, "-")
    imp = log.add(S, "Impact factor (slab panel), governing vehicle", "I_s", gov["I"], "-",
                  "", C.ref("impact_aa") + "; span of the slab, Cl. 208.5")
    MBL = log.add(S, "LL moment, short span (governing)", "M_{BL}", gov["M"], "kN·m",
                  r"M_{BL} = \max(\text{all vehicles})", "", f"Governed by {gov['name']}")
    MLL = log.add(S, "LL moment, long span (governing)", "M_{LL}", max(c["ML"] for c in cases), "kN·m",
                  r"M_{LL} = (1+I)\,(0.8)\,\sum P_k (m_{2k} + \mu\,m_{1k})")

    # --- Dead load moments: UDL over the whole panel ----------------------
    Wd = g * B * L
    d1, d2 = pigeaud(B, L, B, L)
    log.add(S, "Pigeaud coefficient, UDL (short)", "m_{1d}", d1, "-")
    log.add(S, "Pigeaud coefficient, UDL (long)", "m_{2d}", d2, "-")
    MBD = log.add(S, "DL moment, short span", "M_{BD}", cont * Wd * (d1 + mu * d2), "kN·m",
                  r"M_{BD} = 0.8\,(g B L)(m_1 + \mu\,m_2)")
    MLD = log.add(S, "DL moment, long span", "M_{LD}", cont * Wd * (d2 + mu * d1), "kN·m")
    fwc = g_wc / g
    MBDw = log.add(S, "Part of M_BD from surfacing", "M_{BD,wc}", MBD * fwc, "kN·m", r"M_{BD,wc} = M_{BD}\,g_{wc}/g")
    MLDw = log.add(S, "Part of M_LD from surfacing", "M_{LD,wc}", MLD * fwc, "kN·m")

    # --- Live load shear: wheel line placed with its spread just inside the face
    l0 = B - inp.girder_width
    ratio = (L - inp.cross_girder_width) / l0
    scases = []
    for key in vehicle_keys(inp):
        v = LL.local_vehicle(key)
        V0, info = LL.slab_live_shear(v, l0, L, wc, t, irc.alpha_continuous, ratio)
        I = v.impact(B)
        scases.append({"key": key, "name": v.name, "V": (1 + I) * V0, "I": I, "info": info, "vehicle": v})
        log.add(S, f"LL shear: {v.name}", f"V_{{BL}}[{key}]", (1 + I) * V0, "kN/m",
                r"V = (1+I)\sum \frac{P}{b_{eff}}\,\frac{l_0 - a}{l_0}", C.ref("effective_width"),
                "Wheel or track line next to the girder face; other lines at their spacing")
    sg = max(scases, key=lambda c: c["V"])
    v = sg["vehicle"]
    x = log.add(S, "Load position from beam face", "x", sg["info"][0], "m",
                r"x = (a_t + 2(t_{wc}+t))/2")
    alpha = log.add(S, "Effective width coefficient", "\\alpha", irc.alpha_continuous(ratio), "-",
                    "", C.ref("effective_width") + ", continuous slab", f"ratio = {ratio:.2f}")
    beff = log.add(S, "Effective width of slab", "b_{eff}",
                   alpha * x * (1 - x / l0) + v.axles[0][2] + 2 * wc, "m",
                   r"b_{eff} = \alpha\,x\,(1 - x/l_0) + b_1", C.ref("effective_width"),
                   f"For one axle or track of {v.name}")
    VBL = log.add(S, "LL shear (incl. impact, governing)", "V_{BL}", sg["V"], "kN/m",
                  r"V_{BL} = \max(\text{all vehicles})", "", f"Governed by {v.name}")
    VBD = log.add(S, "DL shear", "V_{BD}", g * l0 / 2, "kN/m", r"V_{BD} = g\,l_0/2")
    VBDw = log.add(S, "Part of V_BD from surfacing", "V_{BD,wc}", VBD * fwc, "kN/m")

    # --- Ultimate ---------------------------------------------------------
    Mu = log.add(S, "Design ULS moment, short span", "M_u", uls(inp, MBD, MBDw, MBL), "kN·m",
                 r"M_u = 1.35(M_{BD}-M_{BD,wc}) + \gamma_{sf} M_{BD,wc} + 1.5\,M_{BL}", F["clause"],
                 f"γ_sf = {inp.gamma_surfacing_uls:g} on surfacing")
    MuL = log.add(S, "Design ULS moment, long span", "M_{uL}", uls(inp, MLD, MLDw, MLL), "kN·m")
    Vu = log.add(S, "Design ULS shear", "V_u", uls(inp, VBD, VBDw, VBL), "kN/m")

    # --- Section ----------------------------------------------------------
    b = 1000.0
    d = log.add(S, "Effective depth", "d", t * 1000 - inp.slab_cover_mm - inp.slab_bar_mm / 2,
                "mm", r"d = t - c - \phi/2")
    d_req = math.sqrt(Mu * 1e6 / (0.138 * inp.fck * b))
    log.add(S, "Depth required (balanced section)", "d_{req}", d_req, "mm",
            r"d_{req} = \sqrt{M_u / (0.138 f_{ck} b)}", C.ref("is456_flexure"), "", verify=True)
    if d_req > d:
        log.warn(f"Deck slab: effective depth {d:.0f} mm < required {d_req:.0f} mm.")
    Ast = log.add(S, "Steel required, short span", "A_{st}",
                  max(irc.ast_singly(Mu, b, d, inp.fck, inp.fyk), irc.as_min(inp.fck, inp.fyk, b, d)),
                  "mm²/m", r"M_u = 0.87 f_y A_{st} d\,(1 - \tfrac{A_{st} f_y}{b d f_{ck}})",
                  C.ref("is456_flexure") + "; minimum: " + C.ref("as_min"))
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
                   C.ref("vrdc"), "IRC 112:2020 B3.2 says a slab designed by the effective width method "
                   "need not be checked for shear; this tool checks it anyway (bending is by Pigeaud).")
    if VRdc < Vu:
        log.warn(f"Deck slab: V_u = {Vu:.1f} kN/m exceeds V_Rd,c = {VRdc:.1f} kN/m (IRC 112 B3.2 exempts slabs designed "
                 "by the effective width method; the bending here is by Pigeaud, so the check is kept). "
                 "Increase the slab thickness or the tension steel.")

    # --- Serviceability: stress (rare) and crack control (quasi-permanent) -
    ae = inp.Es_gpa / inp.Ec_gpa
    # 0.5 b x^2 = ae As (d - x)
    A_ = 0.5 * b; B_ = ae * As_prov; C_ = -ae * As_prov * d
    xna = (-B_ + math.sqrt(B_ ** 2 - 4 * A_ * C_)) / (2 * A_)
    log.add(S, "Neutral axis (cracked, elastic)", "x", xna, "mm",
            r"\tfrac{1}{2} b x^2 = \alpha_e A_s (d - x)")
    gsf = inp.gamma_surfacing_sls
    M_qp = (MBD - MBDw) + gsf * MBDw
    lever = (d - xna / 3) * As_prov
    sig = log.add(S, "Steel stress, rare combination", "\\sigma_s",
                  (M_qp + MBL) * 1e6 / lever, "N/mm²",
                  r"\sigma_s = \frac{M_{BD} + (\gamma_{sf,s}-1) M_{BD,wc} + M_{BL}}{(d - x/3)A_s}", C.ref("steel_stress"),
                  f"Rare combination: DL + {gsf:g} × surfacing + LL ({C.ref('sls')}).")
    sig_qp = log.add(S, "Steel stress, quasi-permanent combination", "\\sigma_{s,qp}",
                     M_qp * 1e6 / lever, "N/mm²",
                     r"\sigma_{s,qp} = \frac{M_{BD} + (\gamma_{sf,s}-1) M_{BD,wc}}{(d - x/3)A_s}", C.ref("sls_use"),
                     "Live load factor is 0 in the quasi-permanent combination; RCC crack width is checked under it.")
    dmax, smax = irc.crack_limits(sig_qp)
    log.add(S, "Max bar diameter for w_k = 0.3 mm", "\\phi_{max}", dmax, "mm",
            "", C.ref("crack_tables"))
    log.add(S, "Max bar spacing for w_k = 0.3 mm", "s_{max}", smax, "mm",
            "", C.ref("crack_tables"))
    if sig > 0.8 * inp.fyk:
        log.warn("Deck slab: steel stress exceeds 0.8 f_yk.")
    log.add(S, "Fatigue: stress below 300 MPa?", "\\sigma_s < 300", 1.0 if sig < 300 else 0.0, "", "", C.ref("fatigue"),
            "Fatigue verification is not needed." if sig < 300 else "A fatigue verification is required (not done by this tool).")
    if sig >= 300:
        log.warn("Deck slab: steel stress under the rare combination is 300 MPa or more; a fatigue verification is required.")
    if inp.slab_bar_mm > dmax or s > smax:
        log.warn("Deck slab: crack control limits not met.")

    return {"Mu": Mu, "Vu": Vu, "d": d, "Ast": Ast, "bar": inp.slab_bar_mm, "spacing": s,
            "As_prov": As_prov, "long_bar": 10, "long_spacing": sL, "VRdc": VRdc,
            "sigma_s": sig, "sigma_qp": sig_qp, "MBL": MBL, "MBD": MBD, "VBL": VBL, "VBD": VBD,
            "cases": cases, "scases": scases, "gov": gov, "sgov": sg, "MLL": MLL}


# ================================================= 1b. Cantilever slab ======
def design_cantilever(inp: BridgeInput, log: CalcLog, slab: dict) -> dict:
    """Cantilever slab beyond the outer girder, and the top steel over the girders."""
    S = "Cantilever slab"
    t, wc, gc = inp.slab_thickness, inp.wearing_coat, inp.gamma_concrete
    lc = log.add(S, "Cantilever length from girder face", "l_c", inp.overhang - inp.girder_width / 2, "m",
                 r"l_c = \text{overhang} - b_w/2")
    p = log.add(S, "Carriageway part of the cantilever", "l_{cw}", lc - inp.edge_width, "m", r"l_{cw} = l_c - b_k")
    # dead load per metre run
    t0 = inp.cantilever_root_thickness
    M_s = gc * (t0 * lc ** 2 / 2 + (t - t0) * lc ** 2 / 3)          # tapers from t0 at the girder to t at the edge
    M_k = inp.edge_weight * (lc - inp.edge_cg)
    M_w = wc * inp.gamma_wc * p ** 2 / 2
    MD = log.add(S, "Dead load moment at girder face", "M_{D,c}", M_s + M_k + M_w, "kN·m/m",
                 r"M_D = M_{slab} + w_e (l_c - u_e) + g_{wc} \tfrac{l_{cw}^2}{2}",
                 C.ref("unit_weights"), f"Slab {M_s:.2f}, {inp.edge_name} {M_k:.2f}, surfacing {M_w:.2f} kN·m/m")
    MDw = log.add(S, "Part of M_D,c from surfacing", "M_{D,c,wc}", M_w, "kN·m/m")
    VD = log.add(S, "Dead load shear at girder face", "V_{D,c}",
                 gc * lc * (t0 + t) / 2 + inp.edge_weight + wc * inp.gamma_wc * p, "kN/m")
    VDw = wc * inp.gamma_wc * p
    # live load: each vehicle at its least clearance from the kerb
    cases = []
    for key in vehicle_keys(inp):
        v = LL.local_vehicle(key)
        M0, V0, a, load = LL.cantilever_live(v, p, wc)
        I = v.impact(max(lc, 0.1))
        cases.append({"key": key, "name": v.name, "M": (1 + I) * M0, "V": (1 + I) * V0, "a": a, "I": I})
        log.add(S, f"LL moment: {v.name}", f"M_{{L,c}}[{key}]", (1 + I) * M0, "kN·m/m",
                r"M = (1+I)\frac{P\,a}{b_{eff}},\ b_{eff} = 1.2a + b_1", C.ref("cantilever_width"),
                (f"Outer wheel/track {v.kerb:g} m from the {inp.edge_name}; load centre {a:.2f} m from the girder face; I = {I:.2f}"
                 if a is not None else f"With {v.kerb:g} m clearance the vehicle does not reach the cantilever."))
    gm = max(cases, key=lambda c: c["M"])
    gvc = max(cases, key=lambda c: c["V"])
    ML = log.add(S, "LL moment (governing)", "M_{L,c}", gm["M"], "kN·m/m", "", "",
                 f"Governed by {gm['name']}" if gm["M"] > 0 else "No vehicle reaches the cantilever")
    VL = log.add(S, "LL shear (governing)", "V_{L,c}", gvc["V"], "kN/m")
    Mu = log.add(S, "Design moment (hogging)", "M_{u,c}", uls(inp, MD, MDw, ML), "kN·m/m",
                 r"M_u = 1.35(M_D - M_{D,wc}) + \gamma_{sf} M_{D,wc} + 1.5 M_L", F["clause"])
    Vu = log.add(S, "Design shear", "V_{u,c}", uls(inp, VD, VDw, VL), "kN/m")
    b = 1000.0
    d = log.add(S, "Effective depth at the root (top steel)", "d_c", t0 * 1000 - inp.slab_cover_mm - inp.slab_bar_mm / 2, "mm",
                r"d_c = t_0 - c - \phi/2", "", f"Root thickness t₀ = {t0 * 1000:.0f} mm")
    d_req = math.sqrt(Mu * 1e6 / (0.138 * inp.fck * b))
    log.add(S, "Depth required (balanced section)", "d_{req,c}", d_req, "mm", r"d_{req} = \sqrt{M_u / (0.138 f_{ck} b)}",
            C.ref("is456_flexure"), "", verify=True)
    ok_depth = 4.598 * Mu * 1e6 / (inp.fck * b * d * d) < 1
    if not ok_depth:
        log.warn(f"Cantilever slab: root depth {d:.0f} mm is too small for M_u = {Mu:.1f} kN·m/m "
                 f"(needs about {d_req:.0f} mm). Increase the cantilever root thickness or shorten the overhang.")
    Ast_c = log.add(S, "Top steel required at outer girder", "A_{st,c}",
                    max(irc.ast_singly(Mu, b, d, inp.fck, inp.fyk), irc.as_min(inp.fck, inp.fyk, b, d)) if ok_depth else float("nan"), "mm²/m",
                    r"M_u = 0.87 f_y A_{st} d\,(1 - \tfrac{A_{st} f_y}{b d f_{ck}})", C.ref("is456_flexure") + "; " + C.ref("as_min"))
    # hogging over interior girders: Pigeaud with 0.8 continuity, support moment taken equal to the span moment
    Ast_i = log.add(S, "Top steel over interior girders", "A_{st,top}", slab["Ast"], "mm²/m", "", "",
                    "Continuous slab: support moment taken equal to the span moment (0.8 continuity factor both ways)")
    need = max(Ast_c, Ast_i) if ok_depth else Ast_i
    barrier = inp.edge == "barrier"
    acc = BR.impact_on_slab(inp, {"lc": lc, "MD": MD, "ML": ML}, log) if barrier and ok_depth else []
    for q in acc:                                                # a vehicle hitting the barrier pulls the slab edge upwards and outwards
        if q["As"] == q["As"]:
            need = max(need, q["As"])
        else:
            log.warn(f"Cantilever slab: too thin {q['name']} for the vehicle impact on the crash barrier. Increase the slab thickness.")
    ab = bar_area(inp.slab_bar_mm)
    s = min(math.floor(1000 * ab / need / 10) * 10, 200 if barrier else 250)     # barrier bars stand beside these bars, ≤ 200 mm
    As_prov = log.add(S, "Top steel provided over the outer girder", "A_{s,c,prov}", 1000 * ab / s, "mm²/m", "", "",
                      f"{inp.slab_bar_mm:.0f} mm bars at {s:.0f} mm")
    As_main = 1000 * ab / slab["spacing"]                        # bottom main steel provided at mid-span
    s_i = min(math.floor(1000 * ab / max(Ast_i, 0.6 * As_main) / 10) * 10, 250)   # IRC 112 Cl. 16.6.1.1(7): ≥ 60%
    VRdc = log.add(S, "Shear resistance (for information)", "V_{Rd,c,c}", irc.vrdc(inp.fck, b, d, As_prov)["VRdc"], "kN/m", "",
                   C.ref("vrdc"), "IRC 112:2020 B3.2: a slab designed by the effective width method need not be checked "
                   "for shear, so this value is not a pass/fail check.")
    # live load deflection at the tip, frequent combination, 0.7 of uncracked inertia
    I1 = 0.7 * (((t0 + t) / 2) ** 3) / 12            # m⁴ per m, mean thickness
    E = inp.Ec_gpa * 1e6
    dfl = 0.0
    if gm["M"] > 0 and gm["a"]:
        Pm = gm["M"] / gm["a"]                      # equivalent load per metre at a
        dfl = 0.75 * Pm * gm["a"] ** 2 * (3 * lc - gm["a"]) / (6 * E * I1) * 1000
    log.add(S, "Live load deflection at the tip", "\\delta_c", dfl, "mm",
            r"\delta = 0.75\,\frac{P a^2 (3 l_c - a)}{6 E I_{eff}}", C.ref("frequent") + "; " + C.ref("deflection"))
    dlim = log.add(S, "Deflection limit", "\\delta_{c,lim}", lc * 1000 / 300, "mm", r"l_c/300", C.ref("deflection"))
    if dfl > dlim:
        log.warn("Cantilever slab: live load deflection exceeds cantilever span/300.")
    return {"lc": lc, "p": p, "MD": MD, "ML": ML, "VD": VD, "VL": VL, "Mu": Mu, "Vu": Vu, "d": d, "Ast": Ast_c,
            "Ast_top_int": Ast_i, "spacing": s, "spacing_int": s_i, "As_prov": As_prov, "VRdc": VRdc,
            "deflection": dfl, "deflection_limit": dlim, "cases": cases, "gov": gm["name"], "ok_depth": ok_depth,
            "t0": t0, "acc": acc}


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

    # --- Class AA tracked at the kerb: used for the grillage check -------
    left = -inp.carriageway / 2 + AA["clearance_kerb"] + AA["track_width"] / 2
    left = max(left, xs[0])             # the grillage model has no cantilever members: keep the tracks over the girders
    tracks = [left, left + AA["track_cc"]]
    fac_aa, _ = courbon_factors(inp, tracks, [W1, W1])
    ratio = inp.span / inp.carriageway
    if not 2.0 <= ratio <= 4.0:
        log.warn(f"Courbon's method: span/width = {ratio:.2f} is outside the usual 2-4 range.")

    # --- Live load: every lane combination of IRC 6:2017 Table 6 ----------
    L = inp.span
    sx2 = sum(x * x for x in xs)
    combos = LL.combinations(inp.carriageway, tuple(inp.vehicles), inp.class_a)
    if not combos:
        raise ValueError("No IRC live load combination fits this carriageway.")
    vdata = {}
    for k in set(k for c in combos for k in c.vehicles):
        v = LL.VEHICLES[k]
        M0, where = LL.max_moment(v, L)
        vdata[k] = {"M0": M0, "where": where, "Vs": LL.max_support_reaction(v, L), "I": v.impact(L),
                    "dfl": LL.midspan_deflection_factor(v, L)}
    cases = []
    for c in combos:
        best = {"Mo": (0, None), "Mi": (0, None), "Vo": (0, None), "Vi": (0, None), "Do": (0, None)}
        for grp in LL.placements(c.vehicles, inp.carriageway):
            M = [0.0] * n; V = [0.0] * n; Dfl = [0.0] * n
            for v, y0 in grp:
                dv = vdata[v.key]
                yc = y0 + sum(yy * f for yy, _, f in v.lines) / sum(f for _, _, f in v.lines)
                for i, x in enumerate(xs):
                    share = 1 / n + yc * x / sx2
                    M[i] += c.reduction * dv["M0"] * (1 + dv["I"]) * share
                    Dfl[i] += c.reduction * dv["dfl"] * (1 + dv["I"]) * share
                for yy, _, f in v.lines:
                    R = LL.lever(xs, f, y0 + yy)
                    for i in range(n):
                        V[i] += c.reduction * dv["Vs"] * (1 + dv["I"]) * R[i]
            for key, val in (("Mo", M[0]), ("Mi", max(M[1:-1])), ("Vo", V[0]), ("Vi", max(V[1:-1])), ("Do", Dfl[0])):
                if val > best[key][0]:
                    best[key] = (val, grp)
        cases.append({"combo": c, **best})
        nm = c.name + (f" (×{c.reduction:g}, {c.lanes} lanes)" if c.reduction < 1 else "")
        log.add(S, f"LL moment, outer girder: {nm}", f"M_{{L,A}}[{c.name}]", best["Mo"][0], "kN·m",
                r"M = \sum (1+I)\,M_0\,\left(\tfrac{1}{n} + \tfrac{e\,x_A}{\sum x^2}\right)",
                "Courbon's method; " + LL.VEHICLES[c.vehicles[0]].ref,
                "Vehicles packed towards the deck edge nearest the girder; " + "; ".join(
                    f"{LL.VEHICLES[k].name}: M0 = {vdata[k]['M0']:.0f} kN·m, I = {vdata[k]['I']:.3f}" for k in dict.fromkeys(c.vehicles)))
        log.add(S, f"LL moment, inner girder: {nm}", f"M_{{L,B}}[{c.name}]", best["Mi"][0], "kN·m")
        log.add(S, f"LL shear, outer girder: {nm}", f"V_{{L,A}}[{c.name}]", best["Vo"][0], "kN",
                r"V = \sum (1+I)\,R_{sup}\,\eta_{lever}", "Lever rule across, vehicle at the support")
        log.add(S, f"LL shear, inner girder: {nm}", f"V_{{L,B}}[{c.name}]", best["Vi"][0], "kN")

    gM = max(cases, key=lambda c: c["Mo"][0])
    if len(gM["combo"].vehicles) == 1:                    # classic Courbon steps for one vehicle
        v, y0 = gM["Mo"][1][0]
        yc = y0 + sum(yy * f for yy, _, f in v.lines) / sum(f for _, _, f in v.lines)
        log.add(S, f"Eccentricity of {v.name}", "e", abs(yc), "m", "", v.ref,
                f"Vehicle kept {v.kerb:g} m from the {inp.edge_name} for maximum eccentricity")
        log.add(S, "Courbon factor, outer girder", "R_A", 1 / n + yc * xs[0] / sx2, "× W",
                r"R_i = W\left[\tfrac{1}{n} + \tfrac{e\,x_i}{\sum x^2}\right]", "Courbon's method")
        log.add(S, "Courbon factor, inner girder", "R_B", max(1 / n + yc * x / sx2 for x in xs[1:-1]), "× W")
        log.add(S, "Max LL moment (whole vehicle)", "M_{LL,0}", vdata[v.key]["M0"], "kN·m",
                r"M_0 = \max_x M(x)", "", vdata[v.key]["where"])
    imp = log.add(S, "Impact factor (girder), governing vehicle", "I_g",
                  vdata[gM["combo"].vehicles[0]]["I"], "-", "", C.ref("impact_aa"))
    pick = lambda k: max(cases, key=lambda c: c[k][0])
    ML_out = log.add(S, "LL moment, outer girder (governing)", "M_{L,A}", gM["Mo"][0], "kN·m",
                     r"M_{L,A} = \max(\text{all combinations})", C.ref("ll_combos"), f"Governed by {gM['combo'].name}")
    gi = pick("Mi")
    ML_in = log.add(S, "LL moment, inner girder (governing)", "M_{L,B}", gi["Mi"][0], "kN·m", "", "", f"Governed by {gi['combo'].name}")
    gvi = pick("Vi"); gvo = pick("Vo")
    VL_in = log.add(S, "LL shear, inner girder (governing)", "V_{L,B}", gvi["Vi"][0], "kN", "", "", f"Governed by {gvi['combo'].name}")
    VL_out = log.add(S, "LL shear, outer girder (governing)", "V_{L,A}", gvo["Vo"][0], "kN", "", "", f"Governed by {gvo['combo'].name}")
    gD = pick("Do")

    # --- Dead load ----------------------------------------------------------
    gc = inp.gamma_concrete
    c = inp.overhang - inp.edge_width - inp.girder_width / 2   # clear slab beyond rib face
    side = (inp.edge_weight + inp.wearing_coat * c * inp.gamma_wc
            + (inp.slab_thickness + inp.cantilever_root_thickness) / 2 * c * gc
            + inp.slab_thickness * inp.edge_width * gc)
    log.add(S, f"{inp.edge_name.capitalize()} and cantilever per side", "g_{side}", side, "kN/m")
    mid = inp.overall_width - 2 * (inp.edge_width + c)
    g_deck = log.add(S, "Deck load per girder", "g_d",
                     (2 * side + (inp.slab_thickness * gc + inp.wearing_coat * inp.gamma_wc) * mid) / n,
                     "kN/m", "", "", "Shared equally by all girders (as in the textbook)")
    g_rib = log.add(S, "Rib self weight", "g_r",
                    inp.girder_width * (inp.girder_depth - inp.slab_thickness) * gc, "kN/m",
                    r"g_r = b_w (D - t)\,\gamma_c")
    w = log.add(S, "Total DL on girder", "w", g_deck + g_rib, "kN/m")
    g_wcg = log.add(S, "Surfacing part of the DL on girder", "g_{wc,g}",
                    inp.wearing_coat * inp.gamma_wc * (2 * c + mid) / n, "kN/m",
                    r"g_{wc,g} = t_{wc}\gamma_{wc}(2c + b_m)/n")
    g_cg = inp.cross_girder_width * (inp.cross_girder_depth - inp.slab_thickness) * gc
    P_cg = log.add(S, "Cross girder load on girder", "P_{cg}", g_cg * inp.girder_spacing, "kN",
                   r"P = b_{cg}(D_{cg} - t)\gamma_c \times s")
    ncg = round(inp.span / inp.cross_girder_spacing)
    pts = [(P_cg, i * inp.span / ncg) for i in range(1, ncg)]
    MD, xM, RD = beam_max_moment(inp.span, w, pts)
    MD = log.add(S, "DL moment", "M_D", MD, "kN·m", r"M_D = \tfrac{wL^2}{8} + \sum P a(L-a)/L")
    VD = log.add(S, "DL shear at support", "V_D", RD, "kN")
    MDw = log.add(S, "Part of M_D from surfacing", "M_{D,wc}", g_wcg * inp.span ** 2 / 8, "kN·m", r"M_{D,wc} = g_{wc,g} L^2/8")
    VDw = log.add(S, "Part of V_D from surfacing", "V_{D,wc}", g_wcg * inp.span / 2, "kN", r"V_{D,wc} = g_{wc,g} L/2")

    # --- ULS --------------------------------------------------------------
    Mu_out = log.add(S, "ULS moment, outer girder", "M_{u,A}", uls(inp, MD, MDw, ML_out), "kN·m",
                     r"M_u = 1.35(M_D - M_{D,wc}) + \gamma_{sf} M_{D,wc} + 1.5 M_L", F["clause"])
    Mu_in = log.add(S, "ULS moment, inner girder", "M_{u,B}", uls(inp, MD, MDw, ML_in), "kN·m")
    Vu_out = log.add(S, "ULS shear, outer girder", "V_{u,A}", uls(inp, VD, VDw, VL_out), "kN")
    Vu_in = log.add(S, "ULS shear, inner girder", "V_{u,B}", uls(inp, VD, VDw, VL_in), "kN")
    Mu, Vu = max(Mu_out, Mu_in), max(Vu_out, Vu_in)
    outer_governs = Mu_out >= Mu_in

    # --- Flexure -----------------------------------------------------------
    D = inp.girder_depth * 1000
    d = log.add(S, "Effective depth", "d", D - inp.girder_eff_cover_mm, "mm")
    bf = log.add(S, "Effective flange width", "b_{eff}",
                 effective_flange(inp, outer_governs) * 1000, "mm",
                 r"b_{eff} = b_w + \sum \min(0.2 b_i + 0.1 l_0,\ 0.2 l_0,\ b_i)",
                 C.ref("flange"))
    Df = inp.slab_thickness * 1000
    bw = inp.girder_width * 1000
    xumax = irc.xu_max_ratio(inp.fyk) * d
    fck, fy = inp.fck, inp.fyk
    M_flange = 0.36 * fck * bf * Df * (d - 0.42 * Df) / 1e6     # capacity with the neutral axis at the flange bottom
    if Mu <= M_flange:
        # 0.36 fck bf xu (d - 0.42 xu) = Mu: neutral axis in the flange, rectangular section of width b_eff
        a2, b2, c2 = 0.36 * fck * bf * 0.42, -0.36 * fck * bf * d, Mu * 1e6
        xu = log.add(S, "Neutral axis depth", "x_u",
                     (-b2 - math.sqrt(b2 * b2 - 4 * a2 * c2)) / (2 * a2), "mm",
                     r"M_u = 0.36 f_{ck} b_{eff} x_u (d - 0.42 x_u)", C.ref("is456_flexure"),
                     f"x_u ≤ D_f = {Df:.0f} mm: the stress block lies in the flange")
        Ast_b = irc.ast_singly(Mu, bf, d, fck, fy)
        flanged = False
    else:
        def yf_of(x):
            return Df if Df / d <= 0.2 else min(0.15 * x + 0.65 * Df, Df)

        def moment(x):
            y = yf_of(x)
            return (0.36 * fck * bw * x * (d - 0.42 * x) + 0.45 * fck * (bf - bw) * y * (d - y / 2)) / 1e6
        if moment(xumax) < Mu:
            raise ValueError(f"The main girder ({D:.0f} mm deep) is too shallow for its bending moment of "
                             f"{Mu:.0f} kN·m (limit {moment(xumax):.0f} kN·m without compression steel). "
                             "Increase the girder depth or width.")
        lo, hi = Df, xumax
        for _ in range(80):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if moment(mid) < Mu else (lo, mid)
        xw = (lo + hi) / 2
        xu = log.add(S, "Neutral axis depth (in the web)", "x_u", xw, "mm",
                     r"M_u = 0.36 f_{ck} b_w x_u (d - 0.42 x_u) + 0.45 f_{ck} (b_{eff} - b_w) y_f (d - y_f/2)",
                     C.ref("flanged"), f"x_u > D_f = {Df:.0f} mm: flanged section; y_f = {yf_of(xw):.0f} mm")
        Ast_b = (0.36 * fck * bw * xu + 0.45 * fck * (bf - bw) * yf_of(xu)) / (0.87 * fy)
        flanged = True
    if xu > xumax:
        raise ValueError(f"The main girder ({D:.0f} mm deep) is over-reinforced (x_u = {xu:.0f} mm > "
                         f"x_u,max = {xumax:.0f} mm). Increase the girder depth.")
    Ast = log.add(S, "Tension steel required", "A_{st}",
                  max(Ast_b, irc.as_min(fck, fy, bw, d)), "mm²",
                  (r"0.87 f_y A_{st} = 0.36 f_{ck} b_w x_u + 0.45 f_{ck}(b_{eff}-b_w) y_f" if flanged
                   else r"M_u = 0.87 f_y A_{st} d\,(1 - \tfrac{A_{st} f_y}{b d f_{ck}})"),
                  C.ref("flanged" if flanged else "is456_flexure") + "; minimum: " + C.ref("as_min"))
    ab = bar_area(inp.girder_bar_mm)
    nbar = math.ceil(Ast / ab)
    gap = max(inp.girder_bar_mm, inp.aggregate_mm + 10, 20.0)     # IRC 112:2020 Cl. 15.2.1(2)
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

    Ac = bw * D + (bf - bw) * Df
    log.add(S, "Maximum tension steel", "A_{s,max}", 0.025 * Ac, "mm²", r"A_{s,max} = 0.025 A_c", C.ref("as_max"))
    if As_prov > 0.025 * Ac:
        log.warn("Girder: tension steel exceeds 0.025 A_c (IRC 112:2020 Cl. 16.5.1.1).")

    # --- Serviceability: stress, crack control, fatigue, deflection -------
    gss = inp.gamma_surfacing_sls
    ae = inp.Es_gpa / inp.Ec_gpa
    da = D - centroid
    # cracked elastic neutral axis of the T-section
    x = (-ae * As_prov + math.sqrt((ae * As_prov) ** 2 + 2 * bf * ae * As_prov * da)) / bf
    if x > Df:
        A_, B_, C_ = bw / 2, (bf - bw) * Df + ae * As_prov, -((bf - bw) * Df * Df / 2 + ae * As_prov * da)
        x = (-B_ + math.sqrt(B_ * B_ - 4 * A_ * C_)) / (2 * A_)
        Icr = bf * x ** 3 / 3 - (bf - bw) * (x - Df) ** 3 / 3 + ae * As_prov * (da - x) ** 2
    else:
        Icr = bf * x ** 3 / 3 + ae * As_prov * (da - x) ** 2
    log.add(S, "Neutral axis, cracked section (elastic)", "x_e", x, "mm", "", "", "Modular ratio E_s/E_c")
    ML_g = ML_out if outer_governs else ML_in
    M_qp = MD + (gss - 1) * MDw
    sig_r = log.add(S, "Steel stress, rare combination", "\\sigma_{s,g}", ae * (M_qp + ML_g) * 1e6 * (da - x) / Icr, "N/mm²",
                    r"\sigma_s = \alpha_e \frac{M (d - x_e)}{I_{cr}}", C.ref("steel_stress"),
                    f"M = M_D + {gss - 1:g} M_D,wc + M_L = {M_qp + ML_g:.0f} kN·m")
    sig_q = log.add(S, "Steel stress, quasi-permanent", "\\sigma_{s,qp,g}", ae * M_qp * 1e6 * (da - x) / Icr, "N/mm²",
                    "", C.ref("sls_use"))
    dmax, smax_c = irc.crack_limits(sig_q)
    log.add(S, "Max bar diameter for w_k = 0.3 mm", "\\phi_{max,g}", dmax, "mm", "", C.ref("crack_tables"))
    pitch = inp.girder_bar_mm + gap
    log.add(S, "Max bar spacing for w_k = 0.3 mm", "s_{max,g}", smax_c, "mm", "", C.ref("crack_tables"),
            f"Bars provided at {pitch:.0f} mm c/c")
    if sig_r > 0.8 * inp.fyk:
        log.warn("Girder: steel stress under the rare combination exceeds 0.8 f_yk.")
    if inp.girder_bar_mm > dmax or pitch > smax_c:
        log.warn("Girder: crack control limits not met.")
    fat_ok = sig_r < 300
    log.add(S, "Fatigue: stress below 300 MPa?", "\\sigma_{s,g} < 300", 1.0 if fat_ok else 0.0, "", "",
            C.ref("fatigue"), "Fatigue verification is not needed." if fat_ok else
            "Stress is 300 MPa or more: a fatigue verification is required (not done by this tool).")
    if not fat_ok:
        log.warn("Girder: steel stress under the rare combination is 300 MPa or more; "
                 "IRC 112:2020 Cl. 5.3.2.5 requires a fatigue verification, which this tool does not do.")
    # live load deflection, frequent combination (0.75 LL), 0.7 of the uncracked inertia
    yb = (bw * D * D / 2 + (bf - bw) * Df * (D - Df / 2)) / Ac          # centroid from the bottom
    Ig = bw * D ** 3 / 12 + bw * D * (D / 2 - yb) ** 2 + (bf - bw) * Df ** 3 / 12 + (bf - bw) * Df * (D - Df / 2 - yb) ** 2
    Ieff = 0.7 * Ig
    log.add(S, "Moment of inertia for deflection", "I_{eff}", Ieff / 1e12, "m⁴", r"I_{eff} = 0.7\,I_{gross}",
            C.ref("deflection"))
    dfl = 0.75 * gD["Do"][0] / (inp.Ec_gpa * 1e6 * Ieff / 1e12) * 1000
    log.add(S, "Live load deflection, outer girder", "\\delta_{LL}", dfl, "mm",
            r"\delta = 0.75 \sum (1+I) P_k \frac{a_k(3L^2 - 4a_k^2)}{48 E I}\,\eta_A", C.ref("frequent") + "; " + C.ref("deflection"),
            f"Governed by {gD['combo'].name}")
    dlim = log.add(S, "Deflection limit", "\\delta_{lim}", inp.span * 1000 / 800, "mm", r"L/800", C.ref("deflection"))
    if dfl > dlim:
        log.warn(f"Girder: live load deflection {dfl:.1f} mm exceeds span/800 = {dlim:.1f} mm.")

    # --- Shear -------------------------------------------------------------
    vr = irc.vrdc(inp.fck, bw, d, As_prov)
    VRdc = log.add(S, "Shear resistance without links", "V_{Rd,c}", vr["VRdc"], "kN",
                   r"V_{Rd,c} = 0.12\,k\,(80\rho_1 f_{ck})^{0.33} b_w d", C.ref("vrdc"))
    Asw = inp.stirrup_legs * bar_area(inp.stirrup_bar_mm)
    sh = irc.shear_links(Vu, inp.fck, inp.fyk, bw, d, Asw)
    if not sh["ok"]:
        log.warn("Girder: " + sh["msg"])
        sh = {"s_prov": float("nan"), "cot": float("nan"), "VRdmax": sh["C"] / 2}
    else:
        log.add(S, "Strut angle", "\\cot\\theta", sh["cot"], "-",
                r"V_{Ed} \le \frac{b_w z \nu_1 f_{cd}}{\cot\theta + \tan\theta},\ 1 \le \cot\theta \le 2.5",
                C.ref("cot") + "; " + C.ref("links"))
        log.add(S, "Link spacing required", "s_{req}", sh["s_req"], "mm",
                r"s = \frac{A_{sw}\, z\, f_{ywd} \cot\theta}{V_{Ed}}", C.ref("links"),
                "Links carry the full shear when V_Ed > V_Rd,c")
        log.add(S, "Link spacing provided", "s_v", sh["s_prov"], "mm", "",
                C.ref("s_max") + "; " + C.ref("rho_w_min"),
                f"{inp.stirrup_bar_mm:.0f} mm {inp.stirrup_legs}-legged links")

    return {"Mu_out": Mu_out, "Mu_in": Mu_in, "Vu_out": Vu_out, "Vu_in": Vu_in,
            "MD": MD, "VD": VD, "ML_out": ML_out, "ML_in": ML_in, "VL_out": VL_out, "VL_in": VL_in,
            "fac_out": fac_aa[0], "fac_in": max(fac_aa[1:-1]), "cases": cases, "gov_M": gM, "gov_D": gD, "vdata": vdata, "w": w, "P_cg": P_cg, "cg_positions": [p[1] for p in pts],
            "d": d, "bf": bf, "xu": xu, "Ast": Ast, "nbar": nbar, "rows": rows, "per_row": per_row, "gap": gap,
            "cot": sh.get("cot", float("nan")),
            "As_prov": As_prov, "VRdc": VRdc, "s_links": sh["s_prov"], "tracks": tracks,
            "centroid": centroid, "flanged": flanged, "sigma_rare": sig_r, "sigma_qp": sig_q,
            "phi_max": dmax, "s_crack": smax_c, "pitch": pitch, "fatigue_ok": fat_ok, "deflection": dfl,
            "deflection_limit": dlim, "As_max": 0.025 * Ac}


# ===================================================== 3. Cross girders =====
def design_cross_girders(inp: BridgeInput, log: CalcLog) -> dict:
    S = "Cross girders"
    xs = inp.girder_positions(); n = len(xs)
    s, a = inp.girder_spacing, inp.cross_girder_spacing
    gc = inp.gamma_concrete
    g = inp.slab_thickness * gc + inp.wearing_coat * inp.gamma_wc
    g_wc = inp.wearing_coat * inp.gamma_wc
    g_self = inp.cross_girder_width * (inp.cross_girder_depth - inp.slab_thickness) * gc
    # triangular slab loads from both sides, smeared over the bay (textbook)
    g_slab = log.add(S, "Slab load on cross girder", "g_{sl}",
                     2 * 0.5 * s * (s / 2) * g / s, "kN/m", r"g = 2 \cdot \tfrac12 s \tfrac{s}{2} g / s",
                     "", "45° load dispersion from the panels on both sides")
    w = log.add(S, "Total DL on cross girder", "w_{cg}", g_slab + g_self, "kN/m")
    span = xs[-1] - xs[0]
    R_D = log.add(S, "DL reaction per girder (rigid)", "R_D", w * span / n, "kN")
    fwc = log.add(S, "Share of the DL that is surfacing", "f_{wc}", (g_wc * s / 2) / w, "-",
                  r"f_{wc} = \frac{g_{wc} s/2}{w_{cg}}")

    # IRC 6:2017 Cl. 208.5 Note: impact uses the effective span of the member itself
    L_imp = span if inp.cross_girder_impact_own_span else inp.span
    log.add(S, "Span used for impact", "L_{imp}", L_imp, "m", "", C.ref("impact_span"),
            "The cross girder's own span" if inp.cross_girder_impact_own_span else "The bridge span, as in the textbook")
    sx2 = sum(x * x for x in xs)
    combos = LL.combinations(inp.carriageway, tuple(inp.vehicles), inp.class_a)
    cases = []
    for c in combos:
        q = {k: LL.cross_girder_load(LL.local_vehicle(k), a) * (1 + LL.local_vehicle(k).impact(L_imp))
             for k in set(c.vehicles)}
        bestM, bestV, gm = 0.0, 0.0, (None, (xs[0] + xs[1]) / 2)   # no sagging at all: report 0 at the first bay
        for grp in LL.placements(c.vehicles, inp.carriageway, local=True):
            loads = [(q[k] * f, y0 + yy) for k, (v, y0) in zip(c.vehicles, grp) for yy, _, f in v.lines]
            R = LL.courbon(xs, loads)
            for z in sorted({y for _, y in loads} | set(xs)):
                M = sum(r * (z - x) for r, x in zip(R, xs) if x < z) - sum(p * (z - y) for p, y in loads if y < z)
                if M > bestM:
                    bestM, gm = M, (grp, z)
            for x in xs:
                for side in (-1e-6, 1e-6):
                    z = x + side
                    Vz = sum(r for r, xx in zip(R, xs) if xx < z) - sum(p for p, y in loads if y < z)
                    bestV = max(bestV, abs(Vz))
        cases.append({"combo": c, "M": bestM, "V": bestV, "gm": gm, "q": q})
        log.add(S, f"LL moment incl. impact: {c.name}", f"M_L[{c.name}]", bestM, "kN·m",
                r"M(z) = \sum_{x_i<z} R_i (z - x_i) - \sum_{y_k<z} Q_k (z - y_k)",
                "Rigid cross girder, reactions by Courbon",
                "; ".join(f"{LL.local_vehicle(k).name}: load per axle line {q[k]:.1f} kN incl. impact" for k in q))
        log.add(S, f"LL shear incl. impact: {c.name}", f"V_L[{c.name}]", bestV, "kN")
    g = max(cases, key=lambda c: c["M"])
    gv = max(cases, key=lambda c: c["V"])
    if len(g["combo"].vehicles) == 1 and LL.VEHICLES[g["combo"].vehicles[0]].kind == "tracked":
        P = log.add(S, "Track load on cross girder", "P", g["q"][g["combo"].vehicles[0]] / (1 + LL.VEHICLES[g["combo"].vehicles[0]].impact(L_imp)) / 2, "kN",
                    r"P = W_1\left(1 - \frac{l_t/2}{2a}\right)", "",
                    "Track centred on the cross girder; panels simply supported")
    else:
        P = None
    imp = log.add(S, "Impact factor (cross girder), governing", "I_c", LL.local_vehicle(g["combo"].vehicles[0]).impact(L_imp), "-",
                  "", C.ref("impact_aa"))
    ML = log.add(S, "LL moment incl. impact (governing)", "M_L", g["M"], "kN·m", "", "", f"Governed by {g['combo'].name}")
    z1 = g["gm"][1] - xs[0]
    zg = g["gm"][1]
    MD = log.add(S, "DL moment at that point", "M_D",
                 sum(R_D * (zg - x) for x in xs if x < zg) - w * z1 ** 2 / 2, "kN·m",
                 r"M_D = \sum_{x_i<z} R_D (z - x_i) - \tfrac{w_{cg} z^2}{2}")
    VL = log.add(S, "LL shear incl. impact (governing)", "V_L", gv["V"], "kN", "", "", f"Governed by {gv['combo'].name}")
    Mu = log.add(S, "ULS moment", "M_u", uls(inp, MD, fwc * MD, ML), "kN·m",
                 r"M_u = 1.35(1-f_{wc})M_D + \gamma_{sf} f_{wc} M_D + 1.5 M_L", F["clause"])
    Vu = log.add(S, "ULS shear", "V_u", uls(inp, R_D, fwc * R_D, VL), "kN")
    d = inp.cross_girder_depth * 1000 - 75
    b = inp.cross_girder_width * 1000
    Ast = log.add(S, "Steel required (rectangular)", "A_{st}",
                  max(irc.ast_singly(Mu, b, d, inp.fck, inp.fyk), irc.as_min(inp.fck, inp.fyk, b, d)),
                  "mm²", "", C.ref("is456_flexure") + "; minimum: " + C.ref("as_min"))
    nb = max(2, math.ceil(Ast / bar_area(inp.cross_girder_bar_mm)))
    log.add(S, "Bars top and bottom", "n_{cg}", nb, "nos")
    vr = irc.vrdc(inp.fck, b, d, nb * bar_area(inp.cross_girder_bar_mm))
    sh = irc.shear_links(Vu, inp.fck, inp.fyk, b, d, 2 * bar_area(inp.stirrup_bar_mm))
    log.add(S, "2-legged link spacing", "s_{v,cg}", sh.get("s_prov", float("nan")), "mm",
            "", C.ref("links") + "; " + C.ref("s_max"))
    return {"Mu": Mu, "Vu": Vu, "ML": ML, "MD": MD, "Ast": Ast, "nbar": nb,
            "s_links": sh.get("s_prov"), "VRdc": vr["VRdc"], "w": w, "P": P, "cases": cases,
            "z": zg, "gov": g, "gov_V": gv, "L_imp": L_imp, "R_D": R_D}
