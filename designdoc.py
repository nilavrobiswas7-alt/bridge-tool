"""Step-by-step design document, built from the inputs and the design results.

build_document(inp, res) returns a list of parts. Each part holds steps, and
each step carries: a plain-language reason, the formula, the same formula with
the numbers put in, the result, and every symbol used with its meaning, value
and unit. The app shows the parts on screen; to_docx() writes the same parts
to a Word file with real (editable) equations.

Every step is worked out again here from the numbers it prints, and compared
with the engine. A step that does not agree is listed in doc["mismatch"].
"""
import datetime
import io
import math
import re

try:
    from . import irc
    from . import clauses as CL
    from . import liveload as LL
    from . import barrier as BR
    from . import detailing as DTL
    from . import bbs_shapes as BBS
    from .pigeaud import pigeaud
except ImportError:
    import irc
    import clauses as CL
    import liveload as LL
    import barrier as BR
    import detailing as DTL
    import bbs_shapes as BBS
    from pigeaud import pigeaud

AA = irc.CLASS_AA_TRACKED


ABBREVIATIONS = [
    ("RCC", "Reinforced cement concrete"), ("IRC", "Indian Roads Congress (publisher of the bridge codes)"),
    ("IRC 6:2017", "Code for loads on road bridges (Section II, Loads and load combinations)"), ("IRC 112:2020", "Code of practice for concrete road bridges"),
    ("DL", "Dead load: the permanent weight of the bridge itself"),
    ("LL", "Live load: the vehicle on the bridge"),
    ("Class AA", "IRC heavy tracked vehicle, 700 kN on two tracks"),
    ("ULS", "Ultimate limit state: is the bridge strong enough?"),
    ("SLS", "Serviceability limit state: does it behave well in daily use (cracks)?"),
    ("c/c", "Centre-to-centre distance"), ("Cl.", "Clause number in the code"),
    ("M25", "Concrete with a characteristic strength of 25 N/mm² (other grades likewise)"),
    ("Fe 415", "Steel with a yield strength of 415 N/mm² (other grades likewise)"),
    ("kN", "Kilonewton, a unit of force (about 100 kg of weight)"),
    ("kN·m", "Kilonewton-metre, a unit of bending moment"),
    ("N/mm²", "Newton per square millimetre, a unit of stress (same as MPa)"),
]

# Meaning of every symbol (LaTeX -> plain words). Each symbol has one meaning.
SYM = {
    r"f_{yd}": "Design yield strength of steel, f_y / 1.15", r"f_{bd}": "Design bond stress between bar and concrete (IRC 112 Table 15.3)",
    r"k": "Anchorage length in bar diameters", r"l_{b,net}": "Design anchorage length", r"l_s": "Lap length", r"\eta": "Bond factor: 1 for good bond, 1.43 for poor bond",
    r"\alpha_1": "Lap factor for the share of bars lapped at one section", r"a_l": "Shift of the moment diagram towards the support",
    r"l_\alpha": "Extra bar length beyond the point where it is no longer needed", r"x_t": "Distance from the support where the remaining bars just suffice",
    r"x_c": "Distance from the support where the bar actually stops", r"F_s": "Tie force to be anchored at the end support",
    r"l_{req}": "Anchorage needed beyond the bearing face", r"l_{av}": "Straight length available beyond the bearing face",
    r"e_g": "Girder end beyond the bearing centre line", r"b_{brg}": "Bearing length along the span", r"l_{leg}": "Length of the bent-up leg at the girder end",
    r"A_{s,sur}": "Side-face (surface) steel needed on each web face", r"h_w": "Height of web face needing side-face steel", r"W_s": "Total weight of reinforcement",
    r"\cot\theta": "Cotangent of the concrete strut angle used for the links", r"V_{Ed}": "Design shear force at the support",
    r"M_{BL,v}": "Short-span moment from one vehicle (with impact and continuity)", r"S_P": "Sum over the loads in the panel of P (m₁ + μ m₂), from plate theory",
    r"V_{BL,v}": "Slab shear from one vehicle (with impact)", r"M_{0,v}": "Largest moment of one vehicle on the span, no impact",
    r"M_{L,A,c}": "Outer girder moment from one load combination", r"M_{L,B,c}": "Inner girder moment from one load combination",
    r"V_{L,A,c}": "Outer girder shear from one load combination", r"V_{L,B,c}": "Inner girder shear from one load combination",
    r"w_v": "Overall width of the vehicle", r"M_{L,c}": "Cross girder or cantilever moment from vehicles, with impact",
    r"V_{L,c}": "Cross girder or cantilever shear from vehicles, with impact", r"t_m": "Mean thickness of the cantilever slab",
    r"y_f": "Depth of the flange counted in the flanged beam formula", r"x_{u,max}": "Largest allowed depth of the compression zone",
    r"M_{qp,g}": "Girder dead load moment in service", r"\sigma_{s,g}": "Girder steel stress with the vehicles (rare combination)",
    r"\sigma_{s,qp,g}": "Girder steel stress with no vehicle (quasi-permanent combination)", r"\alpha_e": "Modular ratio, E_s / E_c",
    r"\delta_{LL}": "Live load deflection of the girder", r"E_c": "Modulus of elasticity of concrete", r"R_{A,AA}": "Courbon share of the outer girder, Class AA tracked beside the barrier",
    r"l_c": "Length of the cantilever slab from the girder face", r"l_{cw}": "Road part of the cantilever, girder face to the crash barrier",
    r"o": "Overhang: outer girder centre to deck edge", r"t_0": "Cantilever slab thickness at the girder face", r"M_{D,c}": "Cantilever dead load moment at the girder face",
    r"M_{D,c,wc}": "Part of the cantilever dead load moment from the surfacing", r"V_{D,c}": "Cantilever dead load shear at the girder face",
    r"V_{D,c,wc}": "Part of the cantilever dead load shear from the surfacing", r"M_{L,c,v}": "Cantilever moment from one vehicle (with impact)",
    r"M_{u,c}": "Cantilever design moment", r"V_{u,c}": "Cantilever design shear", r"d_c": "Effective depth of the cantilever at the girder face",
    r"A_{st,c}": "Top steel needed for the cantilever", r"A_{st,top}": "Top steel needed over the inner girders", r"s_c": "Top bar spacing over the outer girder",
    r"\delta_c": "Live load deflection at the cantilever tip", r"M_{lim}": "Largest moment without compression steel", r"g_{wc}": "Weight of the surfacing per square metre",
    r"b_k": "Width of the edge strip: crash barrier and the 100 mm outside it", r"w_e": "Weight of the crash barrier per metre", r"u_e": "Distance from the deck edge to the centroid of the crash barrier", r"L_{imp}": "Span used for the impact factor",
    r"I": "Impact factor", r"A_{s,max}": "Largest tension steel allowed",
    r"M_{BD,wc}": "Part of the short-span dead load moment caused by the surfacing", r"M_{LD,wc}": "Part of the long-span dead load moment caused by the surfacing",
    r"V_{BD,wc}": "Part of the dead load shear caused by the surfacing", r"g_{wc}": "Weight of the surfacing per square metre",
    r"g_{wc,g}": "Surfacing load carried by one girder", r"M_{D,wc}": "Part of the girder dead load moment caused by the surfacing",
    r"V_{D,wc}": "Part of the girder dead load shear caused by the surfacing", r"f_{wc}": "Share of the cross girder dead load that is surfacing",
    r"f_{wc} M_D": "Part of the cross girder dead load moment caused by the surfacing", r"f_{wc} R_D": "Part of the cross girder dead load shear caused by the surfacing",
    r"M_{qp}": "Dead load moment in daily use (quasi-permanent combination)", r"\sigma_{s,qp}": "Steel stress under the quasi-permanent combination (no vehicle)",
    r"I_c": "Impact factor for the cross girder", r"L_{imp}": "Span used for the impact factor", r"L_{cg}": "Length of the cross girder between the outer girders",
    r"g_s": "Weight of the slab per square metre", r"g_{wc}": "Weight of the wearing coat per square metre",
    r"g": "Total dead load on the slab per square metre", r"t": "Thickness of the deck slab",
    r"t_{wc}": "Thickness of the wearing coat (road surfacing)", r"\gamma_c": "Unit weight of concrete",
    r"\gamma_{wc}": "Unit weight of the wearing coat",
    r"a_t": "Width of one track", r"l_t": "Length of one track touching the road",
    r"u": "Spread of the track load across the traffic", r"v": "Spread of the track load along the traffic",
    r"B": "Slab panel, short side (girder spacing)", r"L_p": "Slab panel, long side (cross girder spacing)",
    r"m_1": "Pigeaud coefficient for the short span, track load",
    r"m_2": "Pigeaud coefficient for the long span, track load",
    r"m_{1d}": "Pigeaud coefficient for the short span, dead load",
    r"m_{2d}": "Pigeaud coefficient for the long span, dead load",
    r"I_s": "Impact factor for the slab", r"I_g": "Impact factor for the girders",
    r"c_f": "Continuity factor (the slab runs over several girders)",
    r"\mu": "Poisson's ratio of concrete", r"W_1": "Load on one track", r"W": "Total load of the vehicle",
    r"W_d": "Total dead load on one slab panel",
    r"M_{BL}": "Live load moment in the slab, short span", r"M_{LL}": "Live load moment in the slab, long span",
    r"M_{BD}": "Dead load moment in the slab, short span", r"M_{LD}": "Dead load moment in the slab, long span",
    r"M_u": "Design (ULS) bending moment", r"M_{uL}": "Design (ULS) moment in the slab, long span",
    r"V_u": "Design (ULS) shear force",
    r"d": "Effective depth: from the compression face to the centre of the tension steel",
    r"d_L": "Effective depth for the upper (long span) bars", r"d_{req}": "Smallest effective depth needed",
    r"c": "Clear concrete cover to the bars", r"\phi": "Bar diameter", r"\phi_L": "Diameter of the long span bars",
    r"b": "Width of slab or beam considered", r"f_{ck}": "Characteristic compressive strength of concrete",
    r"f_y": "Yield strength of the steel", r"f_{ctm}": "Mean tensile strength of concrete",
    r"A_{st}": "Area of tension steel required", r"A_{st,L}": "Area of steel required, long span",
    r"A_{s,min}": "Minimum steel area allowed by the code", r"A_{s}": "Area of steel actually provided",
    r"A_b": "Area of one bar", r"s": "Spacing of the bars", r"s_L": "Spacing of the long span bars",
    r"l_0": "Clear span of the slab between girder faces", r"b_{cg}": "Width of a cross girder",
    r"a": "Distance of the load from the girder face", r"r_l": "Ratio of panel length to clear span",
    r"\alpha": "Coefficient for effective width (code table, continuous slab)",
    r"b_e": "Width of slab that helps carry the track", r"b_1": "Loaded length of the track including spread",
    r"V_{BL}": "Live load shear in the slab", r"V_{BD}": "Dead load shear in the slab",
    r"k": "Size factor for shear", r"\rho_1": "Steel ratio in the section (not more than 0.02)",
    r"\nu_{min}": "Lowest shear strength allowed for by the code",
    r"V_{Rd,c}": "Shear the concrete can carry without links", r"b_w": "Width of the girder rib",
    r"\alpha_e": "Modular ratio (steel stiffness / concrete stiffness)",
    r"E_s": "Modulus of elasticity of steel", r"E_c": "Modulus of elasticity of concrete",
    r"x_e": "Depth of the compression zone under daily loads", r"\sigma_s": "Stress in the steel under daily loads",
    r"e": "Eccentricity: distance of the vehicle centre from the bridge centre",
    r"B_c": "Carriageway width", r"g_k": "Least clear gap between the barrier and the track", r"s_t": "Distance between the two tracks, c/c",
    r"n_g": "Number of girders", r"x_i": "Distance of a girder from the bridge centre",
    r"x_A": "Distance of the outer girder from the bridge centre", r"x_B": "Distance of the inner girder from the bridge centre",
    r"R_A": "Share of the vehicle carried by the outer girder", r"R_B": "Share of the vehicle carried by the inner girder",
    r"S_x": "Sum of the squares of the girder distances",
    r"L": "Span, c/c of bearings", r"M_0": "Largest moment from the whole vehicle",
    r"M_{L,A}": "Live load moment, outer girder", r"M_{L,B}": "Live load moment, inner girder",
    r"P_A": "Track load reaching the outer girder", r"P_B": "Track load reaching the inner girder",
    r"V_{L,A}": "Live load shear, outer girder", r"V_{L,B}": "Live load shear, inner girder",
    r"c_s": "Clear slab width between the crash barrier and the outer girder face",
    r"H_b": "Height of the crash barrier above the slab", r"F": "Vehicle impact at the top of the barrier (IRC 6 Table 10)", r"H": "Depth of the section below the top of the barrier",
    r"L_P": "Length of a barrier panel", r"b_i": "Width that shares the impact", r"M_i": "Impact moment per metre", r"N_i": "Pull in the slab from the impact, per metre",
    r"d_i": "Effective depth at this section", r"z_i": "Lever arm at this section", r"A_{s,i}": "Steel needed at this section", r"V_i": "Impact shear per metre",
    r"x_i'": "Distance from the barrier face", r"t_s": "Slab thickness at this section", r"M_{D,i}": "Dead load moment at this section",
    r"g_{side}": "Load from the crash barrier and overhang on one side", r"b_m": "Deck width between the two side strips",
    r"g_d": "Deck load carried by one girder", r"g_r": "Weight of the girder rib per metre",
    r"D": "Overall depth of the girder", r"w": "Total dead load on one girder per metre",
    r"D_{cg}": "Overall depth of a cross girder", r"P_{cg}": "Point load from each cross girder on a girder",
    r"K_a": "Sum of half the distance from each cross girder to its nearer support",
    r"a_i": "Distance of each cross girder from its nearer support",
    r"n_c": "Number of cross girders between the supports",
    r"M_D": "Dead load moment", r"V_D": "Dead load shear at the support",
    r"M_{u,A}": "Design moment, outer girder", r"M_{u,B}": "Design moment, inner girder",
    r"V_{u,A}": "Design shear, outer girder", r"V_{u,B}": "Design shear, inner girder",
    r"c_e": "Distance from the soffit to the centre of the bars used in design",
    r"b_f": "Effective width of slab acting as the girder flange",
    r"b_{f1}": "Flange width gained on the first side", r"b_{f2}": "Flange width gained on the second side",
    r"x_u": "Depth of the compression zone at ULS", r"n": "Number of bars", r"n_r": "Number of bar rows",
    r"n_p": "Bars in one row", r"\phi_v": "Diameter of the links", r"h_g": "Clear gap between bar rows",
    r"c_a": "Actual distance from the soffit to the centre of the bars",
    r"z": "Lever arm for shear", r"f_{cd}": "Design compressive strength of concrete",
    r"\nu_1": "Strength reduction factor for cracked concrete", r"C": "Crushing strength measure of the rib",
    r"r": "Ratio of crushing strength to design shear", r"\cot\theta": "Slope of the concrete struts (flatter when larger)", r"\theta": "Angle of the concrete struts in the rib",
    r"n_l": "Number of vertical link legs", r"A_{sw}": "Area of all vertical legs of one link set",
    r"f_{ywd}": "Design strength of the links", r"s_{req}": "Largest link spacing that is strong enough",
    r"\rho_{w,min}": "Minimum link steel ratio", r"s_{max}": "Largest link spacing the code allows",
    r"s_v": "Link spacing provided",
    r"g_{sl}": "Slab load on a cross girder per metre", r"g_{cg}": "Weight of a cross girder below the slab per metre",
    r"w_{cg}": "Total dead load on a cross girder per metre", r"L_{cg}": "Length of a cross girder between the outer girders",
    r"R_D": "Dead load reaction of one girder on the cross girder", r"P": "Load from one track on the cross girder",
    r"z_1": "Distance from the outer girder to the first track", r"z_2": "Distance from the outer girder to the second track",
    r"R_1": "Reaction of the outer girder", r"R_2": "Reaction of the second girder",
    r"M_1": "Moment under the first track", r"M_2": "Moment under the second track",
    r"M_L": "Live load moment including impact", r"V_L": "Live load shear including impact",
    r"\eta_G": "Outer girder share from the grillage", r"\eta_r": "Courbon share divided by grillage share",
}


def pct(f):
    return f"{f * 100:.0f}%" if abs(f * 100 - round(f * 100)) < 0.05 else f"{f * 100:.1f}%"


def vehicle_summary(v):
    if v.kind == "tracked":
        return (f"{num(v.total)} kN on two tracks {num(v.lines[0][1])} m wide and {num(v.axles[0][2])} m long, "
                f"{num(v.lines[1][0] - v.lines[0][0])} m c/c; at least {num(v.kerb)} m from the barrier")
    loads = " + ".join(num(a[1]) for a in v.axles)
    return f"axles {loads} kN ({num(v.total)} kN), {num(v.width)} m wide; at least {num(v.kerb)} m from the barrier"


def vehicle_text(v, member, inp):
    """One sentence on how the vehicle is placed, for the document."""
    if member == "slab":
        if v.kind == "tracked":
            return f"One track of the {v.name} ({num(v.total / 2)} kN, {num(v.lines[0][1])} × {num(v.axles[0][2])} m) stands at the middle of the panel."
        return (f"The {v.name} ({' + '.join(num(a[1]) for a in v.axles)} kN) is placed with each wheel in turn at the middle of the panel; "
                "every wheel within the panel counts, with its load spread at 45° through the surfacing. The largest moment is kept.")
    return f"{v.name}: {vehicle_summary(v)}."


def num(v):
    """Number as printed in the document: about 4 significant figures."""
    v = float(v)
    if v == 0:
        return "0"
    a = abs(v)
    if a >= 10000:
        return f"{v:.0f}"
    dec = 1 if a >= 100 else 2 if a >= 10 else 3 if a >= 1 else 4 if a >= 0.01 else 6
    s = f"{v:.{dec}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


class Part:
    def __init__(self, letter, title, intro):
        self.letter, self.title, self.intro, self.items = letter, title, intro, []

    @property
    def steps(self):
        return [i for i in self.items if i["kind"] == "step"]


class Builder:
    def __init__(self, log):
        self.log, self.parts, self.mismatch, self.used = log, [], [], {}

    def part(self, letter, title, intro):
        self.parts.append(Part(letter, title, intro))

    def head(self, text):
        self.parts[-1].items.append({"kind": "head", "text": text})

    def step(self, title, why, sym, formula, sub, value, unit, where, ref="", note="", expect=None, verify=False):
        """formula / sub are right-hand sides; the step prints  sym = formula = sub = value unit."""
        p = self.parts[-1]
        no = f"{p.letter}{len(p.steps) + 1}"
        if expect is not None:
            want = self.log.get(expect[1], expect[0]) if isinstance(expect, tuple) else expect
            if abs(value - want) > 1e-3 * max(abs(want), 1e-9):
                self.mismatch.append((no, title, value, want))
        rows = []
        for s, val, un in where:
            rows.append((s, SYM[s], val if isinstance(val, str) else num(val), un))
            self.used[s] = SYM[s]
        if sym in SYM:
            self.used[sym] = SYM[sym]
        p.items.append({"kind": "step", "no": no, "title": title, "why": why, "sym": sym, "meaning": SYM.get(sym, ""),
                        "formula": formula, "sub": sub, "value": num(value), "unit": unit, "where": rows,
                        "ref": ref, "note": note, "verify": verify})
        return value

    def check(self, title, demand_sym, demand, cap_sym, cap, unit, ok_text, bad_text, ok=None):
        ok = demand <= cap * (1 + 1e-9) if ok is None else ok
        rel = r"\le" if demand <= cap else ">"
        self.parts[-1].items.append({"kind": "check", "title": title, "ok": bool(ok), "demand": demand, "cap": cap,
                                     "eq": ("" if demand_sym.isdigit() else f"{demand_sym} = ") + rf"{num(demand)} {rel} {cap_sym} = {num(cap)}",
                                     "unit": unit, "text": ok_text if ok else bad_text})


def bar_area(dia):
    return math.pi * dia ** 2 / 4


def _shear_vrdc(b, w_sym, w, d, As, fck, Vexp, per):
    """Three steps shared by slab and girder: k, steel ratio, V_Rd,c."""
    k = b.step("Size factor", "Deep members are a little weaker in shear for their size. This factor allows for that.",
               "k", r"1 + \sqrt{\frac{200}{d}} \le 2", rf"1 + \sqrt{{\frac{{200}}{{{num(d)}}}}} = {num(1 + math.sqrt(200 / d))}",
               min(1 + math.sqrt(200 / d), 2.0), "", [("d", d, "mm")], CL.ref("vrdc"))
    rho = b.step("Steel ratio", "Tension steel holds cracks closed, which helps the concrete carry shear.",
                 r"\rho_1", rf"\frac{{A_{{s}}}}{{{w_sym} d}} \le 0.02", rf"\frac{{{num(As)}}}{{{num(w)} \times {num(d)}}}",
                 min(As / (w * d), 0.02), "", [("A_{s}", As, "mm²" + per), (w_sym, w, "mm"), ("d", d, "mm")], CL.ref("vrdc"))
    vmin = 0.031 * k ** 1.5 * fck ** 0.5
    v1 = 0.12 * k * (80 * rho * fck) ** 0.33
    f1 = rf"0.12 k (80 \rho_1 f_{{ck}})^{{0.33}} {w_sym} d"
    s1 = rf"0.12 \times {num(k)} \times (80 \times {num(rho)} \times {num(fck)})^{{0.33}} \times {num(w)} \times {num(d)} \times 10^{{-3}}"
    wh = [("k", k, "–"), (r"\rho_1", rho, "–"), ("f_{ck}", fck, "N/mm²"), (w_sym, w, "mm"), ("d", d, "mm")]
    note = f"The code also sets a lower limit, 0.031 k^1.5 √fck = {num(vmin)} N/mm². "
    if v1 >= vmin:
        note += f"The value used here is {num(v1)} N/mm², which is higher, so the limit does not govern."
    else:
        f1, s1 = rf"0.031 k^{{1.5}} \sqrt{{f_{{ck}}}} {w_sym} d", rf"0.031 \times {num(k)}^{{1.5}} \times \sqrt{{{num(fck)}}} \times {num(w)} \times {num(d)} \times 10^{{-3}}"
        note += f"The main formula gives only {num(v1)} N/mm², so the lower limit is used."
        wh.pop(1)
    return b.step("Shear strength of the concrete", "How much shear the section can carry with no links at all.",
                  "V_{Rd,c}", f1, s1, max(v1, vmin) * w * d / 1e3, "kN" + per, wh, CL.ref("vrdc"), note, Vexp)


def _steel(b, label, sym, msym, M, wsym, w, dsym, d, fck, fy, expect, per):
    """Required steel (closed form) and code minimum; returns the larger."""
    root = 1 - 4 / 0.87 * M * 1e6 / (fck * w * d * d)
    A = w * d * fck / (2 * fy) * (1 - math.sqrt(root))
    fctm = irc.fctm(fck)
    amin = max(0.26 * fctm / fy * w * d, 0.0013 * w * d)
    b.step(f"Steel needed for bending, {label}",
           "The steel on the tension side must balance the bending moment. This is the beam formula "
           "Mu = 0.87 fy Ast d (1 − Ast fy / (b d fck)) solved for the steel area.",
           sym, rf"\frac{{{wsym} {dsym} f_{{ck}}}}{{2 f_y}} \left(1 - \sqrt{{1 - \frac{{4.598 {msym}}}{{f_{{ck}} {wsym} {dsym}^{{2}}}}}}\right)",
           rf"\frac{{{num(w)} \times {num(d)} \times {num(fck)}}}{{2 \times {num(fy)}}} \left(1 - \sqrt{{1 - {num(4.598 * M * 1e6 / (fck * w * d * d))}}}\right)",
           A, "mm²" + per, [(msym, M, "kN·m" + per), (wsym, w, "mm"), (dsym, d, "mm"), ("f_{ck}", fck, "N/mm²"), ("f_y", fy, "N/mm²")],
           CL.ref("is456_flexure") + " (as in the textbook; ≈ IRC 112:2020 Annexure A2.9)",
           f"Inside the root: 4.598 × {num(M)} × 10⁶ / ({num(fck)} × {num(w)} × {num(d)}²) = {num(4.598 * M * 1e6 / (fck * w * d * d))}.",
           expect=None if A < amin else expect)
    return A


def _min_steel(b, wsym, w, dsym, d, fck, fy, A, expect, per):
    fctm = irc.fctm(fck)
    b.step("Mean tensile strength of concrete", "Needed for the minimum steel rule in the next step. Read from the code table for the concrete grade.", "f_{ctm}",
           r"f_{ctm}(f_{ck})", rf"f_{{ctm}}(M{fck:.0f})", fctm, "N/mm²", [("f_{ck}", fck, "N/mm²")], CL.ref("table_6_5"))
    a1, a2 = 0.26 * fctm / fy * w * d, 0.0013 * w * d
    amin = b.step("Minimum steel", "A small amount of steel is always required, so the member never fails suddenly when it first cracks.",
                  "A_{s,min}", rf"0.26 \frac{{f_{{ctm}}}}{{f_y}} {wsym} {dsym} \ge 0.0013 {wsym} {dsym}",
                  rf"0.26 \times \frac{{{num(fctm)}}}{{{num(fy)}}} \times {num(w)} \times {num(d)}" if a1 >= a2 else rf"0.0013 \times {num(w)} \times {num(d)}",
                  max(a1, a2), "mm²" + per, [("f_{ctm}", fctm, "N/mm²"), ("f_y", fy, "N/mm²"), (wsym, w, "mm"), (dsym, d, "mm")],
                  CL.ref("as_min"),
                  f"The steel needed for bending is {num(A)} mm², " + ("which is more, so bending governs." if A >= max(a1, a2) else "which is less, so this minimum governs."),
                  expect=expect if A < max(a1, a2) else None)
    return max(A, amin)


def _links(b, Vsym, V, bw, d, fck, fy, legs, dia, exp_cot, exp_sreq, exp_sv):
    z = b.step("Lever arm", "The distance between the compression at the top and the steel at the bottom.", "z", "0.9 d",
               rf"0.9 \times {num(d)}", 0.9 * d, "mm", [("d", d, "mm")], CL.ref("links"))
    fcd = b.step("Design strength of concrete", "The strength reduced by the code's safety factor of 1.5.", "f_{cd}",
                 r"\frac{0.67 f_{ck}}{1.5}", rf"\frac{{0.67 \times {num(fck)}}}{{1.5}}", 0.67 * fck / 1.5, "N/mm²",
                 [("f_{ck}", fck, "N/mm²")], CL.ref("fcd"))
    nu = b.step("Reduction for cracked concrete", "Concrete in the rib is cracked by shear, so its full strength cannot be used.",
                r"\nu_1", r"0.6 \left(1 - \frac{f_{ck}}{310}\right)", rf"0.6 \left(1 - \frac{{{num(fck)}}}{{310}}\right)",
                0.6 * (1 - fck / 310), "", [("f_{ck}", fck, "N/mm²")], CL.ref("nu"))
    C = b.step("Crushing strength measure of the rib", "The sloping concrete struts in the rib must not crush.", "C",
               r"b_w z \nu_1 f_{cd}", rf"{num(bw)} \times {num(z)} \times {num(nu)} \times {num(fcd)} \times 10^{{-3}}",
               bw * z * nu * fcd / 1e3, "kN", [("b_w", bw, "mm"), ("z", z, "mm"), (r"\nu_1", nu, "–"), ("f_{cd}", fcd, "N/mm²")], CL.ref("links"))
    r = b.step("Ratio of crushing strength to shear", "If this is below 2, the rib crushes whatever links are used, and the section must be made bigger.",
               "r", rf"\frac{{C}}{{{Vsym}}}", rf"\frac{{{num(C)}}}{{{num(V)}}}", C / V, "", [("C", C, "kN"), (Vsym, V, "kN")], CL.ref("links"))
    if r < 2:
        b.check("Rib crushing", "2", 2.0, "r", r, "", "", "The rib would crush in shear. Increase the girder width or depth, "
                "or use stronger concrete. No link spacing is given.", ok=False)
        return None
    raw = (r + math.sqrt(r * r - 4)) / 2
    cot = b.step("Slope of the struts", "A flatter strut crosses more links, so fewer links are needed. The code allows a cot θ from 1 to 2.5.",
                 r"\cot\theta", r"\frac{r + \sqrt{r^{2} - 4}}{2} \le 2.5", rf"\frac{{{num(r)} + \sqrt{{{num(r)}^{{2}} - 4}}}}{{2}} = {num(raw)}",
                 min(2.5, raw), "", [("r", r, "–"), (r"\theta", num(math.degrees(math.atan(1 / min(2.5, raw)))), "degrees")],
                 CL.ref("cot"), expect=exp_cot)
    ab = bar_area(dia)
    Asw = b.step("Steel in one set of links", "All the vertical legs that cross a crack work together.", "A_{sw}",
                 r"n_l \frac{\pi \phi_v^{2}}{4}", rf"{legs} \times \frac{{\pi \times {num(dia)}^{{2}}}}{{4}}", legs * ab, "mm²",
                 [("n_l", legs, "legs"), (r"\phi_v", dia, "mm")])
    fyw = b.step("Design strength of the links", "The steel strength reduced by its safety factor of 1.15.", "f_{ywd}", "0.87 f_y",
                 rf"0.87 \times {num(fy)}", 0.87 * fy, "N/mm²", [("f_y", fy, "N/mm²")], CL.ref("links") + " (f_ywd = f_yk / 1.15)")
    sreq = b.step("Link spacing needed for strength", "The links must carry the whole design shear, with no help from the concrete.", "s_{req}",
                  rf"\frac{{A_{{sw}} z f_{{ywd}} \cot\theta}}{{{Vsym}}}",
                  rf"\frac{{{num(Asw)} \times {num(z)} \times {num(fyw)} \times {num(cot)}}}{{{num(V)} \times 10^{{3}}}}",
                  Asw * z * fyw * cot / (V * 1e3), "mm",
                  [("A_{sw}", Asw, "mm²"), ("z", z, "mm"), ("f_{ywd}", fyw, "N/mm²"), (r"\cot\theta", cot, "–"), (Vsym, V, "kN")],
                  CL.ref("links"), expect=exp_sreq)
    rmin = b.step("Minimum link steel ratio", "Some links are always needed, however small the shear.", r"\rho_{w,min}",
                  r"\frac{0.072 \sqrt{f_{ck}}}{f_y}", rf"\frac{{0.072 \times \sqrt{{{num(fck)}}}}}{{{num(fy)}}}", 0.072 * math.sqrt(fck) / fy, "",
                  [("f_{ck}", fck, "N/mm²"), ("f_y", fy, "N/mm²")], CL.ref("rho_w_min"))
    smax = b.step("Largest link spacing allowed", "Links must be close enough for every possible crack to cross at least one. The smaller limit applies.",
                  "s_{max}", r"\min\left(0.75 d, \frac{A_{sw}}{\rho_{w,min} b_w}\right)",
                  rf"\min\left(0.75 \times {num(d)}, \frac{{{num(Asw)}}}{{{num(rmin)} \times {num(bw)}}}\right)",
                  min(0.75 * d, Asw / (rmin * bw)), "mm", [("d", d, "mm"), ("A_{sw}", Asw, "mm²"), (r"\rho_{w,min}", rmin, "–"), ("b_w", bw, "mm")],
                  CL.ref("s_max"))
    return b.step("Link spacing provided", "The smaller of the two limits, rounded down to a 25 mm step that is easy to build.", "s_v",
                  r"\min(s_{req}, s_{max})", rf"\min({num(sreq)}, {num(smax)})", math.floor(min(sreq, smax) / 25) * 25, "mm",
                  [("s_{req}", sreq, "mm"), ("s_{max}", smax, "mm")], note=f"Provide {num(dia)} mm {legs}-legged links.", expect=exp_sv)


def build_document(inp, res):
    s, g, c, gr, log = res["slab"], res["girders"], res["cross"], res["grillage"], res["log"]
    b = Builder(log)
    fck, fy, gc = inp.fck, inp.fyk, inp.gamma_concrete
    t, wc, L = inp.slab_thickness, inp.wearing_coat, inp.span
    W, W1, lt, aw, st = AA["total_load"], AA["total_load"] / 2, AA["track_length"], AA["track_width"], AA["track_cc"]
    cant = res["cantilever"]
    B, Lp, bw = inp.girder_spacing, inp.cross_girder_spacing, inp.girder_width
    xs, ng = inp.girder_positions(), inp.n_girders
    DS, MG, CG = "Deck slab", "Main girders", "Cross girders"
    lf = CL.ref("uls_basic")
    mu, gsf, gss = inp.poisson, inp.gamma_surfacing_uls, inp.gamma_surfacing_sls
    gwc = wc * inp.gamma_wc

    def ulsw(title, why, sym, ds, dv, ws, wv, ls_, lv, un, ex):
        """ULS with surfacing split out (IRC 6:2017 Table B.2)."""
        return b.step(title, why, sym, rf"1.35 ({ds} - {ws}) + {num(gsf)} {ws} + 1.5 {ls_}",
                      rf"1.35 \times ({num(dv)} - {num(wv)}) + {num(gsf)} \times {num(wv)} + 1.5 \times {num(lv)}",
                      1.35 * (dv - wv) + gsf * wv + 1.5 * lv, un, [(ds, dv, un), (ws, wv, un), (ls_, lv, un)], lf,
                      f"Factors: 1.35 on the structure, {num(gsf)} on the surfacing, 1.5 on the vehicle.", expect=ex)

    # ============================================================ slab ====
    b.part("A", "Deck slab", "The deck slab is the concrete surface the vehicle drives on. It rests on the main girders and cross girders, "
           "which divide it into panels. We design one panel, for a strip 1 m wide.")
    b.head("Loads on the slab")
    g_ = b.step("Weight of the slab and surfacing", "The slab must first carry its own weight and the road surfacing on top.", "g",
                r"t \gamma_c + t_{wc} \gamma_{wc}", rf"{num(t)} \times {num(gc)} + {num(wc)} \times {num(inp.gamma_wc)}",
                t * gc + wc * inp.gamma_wc, "kN/m²", [("t", t, "m"), (r"\gamma_c", gc, "kN/m³"), ("t_{wc}", wc, "m"), (r"\gamma_{wc}", inp.gamma_wc, "kN/m³")], expect=(DS, "g"))
    b.head("Bending moments from the vehicles")
    for cs_ in s["cases"]:
        vv_ = cs_["vehicle"]
        b.step(f"Vehicle moment, short span: {cs_['name']}", vehicle_text(vv_, "slab", inp) + f" Impact {pct(cs_['I'])}: {vv_.impact_text()}, for the slab span of {num(B)} m.",
               "M_{BL,v}", r"(1 + I) c_f S_P", rf"(1 + {num(cs_['I'])}) \times 0.8 \times {num(cs_['Mx'])}", cs_["M"], "kN·m/m",
               [("I", cs_["I"], "–"), ("c_f", 0.8, "–"), ("S_P", cs_["Mx"], "kN·m/m")], "Pigeaud's method; " + vv_.ref,
               expect=(DS, f"M_{{BL}}[{cs_['key']}]"))
    gv_ = s["gov"]["vehicle"]
    if gv_.kind == "tracked":
        aw_, lt_, W1_ = gv_.lines[0][1], gv_.axles[0][2], gv_.total / 2
        b.head(f"How the governing value is found ({gv_.name})")
        u = b.step("Spread of the track across the traffic", "The load spreads out at 45° through the surfacing before it reaches the slab.", "u",
                   r"a_t + 2 t_{wc}", rf"{num(aw_)} + 2 \times {num(wc)}", aw_ + 2 * wc, "m", [("a_t", aw_, "m"), ("t_{wc}", wc, "m")], CL.ref("effective_width"), expect=(DS, "u"))
        v = b.step("Spread of the track along the traffic", "The same spreading, in the direction of travel.", "v", r"l_t + 2 t_{wc}",
                   rf"{num(lt_)} + 2 \times {num(wc)}", lt_ + 2 * wc, "m", [("l_t", lt_, "m"), ("t_{wc}", wc, "m")], CL.ref("effective_width"), expect=(DS, "v"))
        m1, m2 = pigeaud(B, Lp, u, min(v, Lp))
        pw = [("u", u, "m"), ("v", v, "m"), ("B", B, "m"), ("L_p", Lp, "m")]
        why = ("A panel held on four sides bends both ways. Pigeaud's coefficient says what fraction of the load becomes bending moment. "
               "It depends only on the shape of the panel and of the loaded patch.")
        ps = lambda a_, b_: rf"f\left(\frac{{{num(a_)}}}{{{num(B)}}}, \frac{{{num(min(b_, Lp))}}}{{{num(Lp)}}}, \frac{{{num(B)}}}{{{num(Lp)}}}\right)"
        pf = r"f\left(\frac{u}{B}, \frac{v}{L_p}, \frac{B}{L_p}\right)"
        pn = "Found by computer from plate theory (Navier series, load at the panel centre). By hand it is read from Pigeaud's curves."
        b.step("Pigeaud coefficient, short span", why, "m_1", pf, ps(u, v), m1, "", pw, "Pigeaud's method", pn, (DS, "m_1"))
        b.step("Pigeaud coefficient, long span", "The same, for bending along the bridge.", "m_2", pf, ps(u, v), m2, "", pw, "Pigeaud's method", pn, (DS, "m_2"))
        Is = s["gov"]["I"]
        wl = W1_ * (min(v, Lp) / v)
        mw = lambda p, q, P, Q: [("I_s", Is, "–"), ("c_f", 0.8, "–"), ("W_1", wl, "kN"), (p, P, "–"), (q, Q, "–"), (r"\mu", mu, "–")]
        MBL = b.step("Vehicle moment, short span", f"One {num(W1_)} kN track stands at the middle of the panel. The factor 0.8 allows for the slab being continuous over the girders."
                     + (" The track is longer than the panel, so only the part on the panel counts." if v > Lp else ""), "M_{BL}",
                     r"(1 + I_s) c_f W_1 (m_1 + \mu m_2)", rf"(1 + {num(Is)}) \times 0.8 \times {num(wl)} \times ({num(m1)} + {num(mu)} \times {num(m2)})",
                     (1 + Is) * 0.8 * wl * (m1 + mu * m2), "kN·m/m", mw("m_1", "m_2", m1, m2), CL.ref("poisson"), expect=(DS, "M_{BL}"))
    else:
        MBL = b.step("Governing vehicle moment, short span", "The largest of the vehicle moments above.", "M_{BL}", r"\max(M_{BL,v})",
                     rf"\max({', '.join(num(c_['M']) for c_ in s['cases'])})", max(c_["M"] for c_ in s["cases"]), "kN·m/m", [],
                     note=f"Governed by {s['gov']['name']}.", expect=(DS, "M_{BL}"))
    MLL = b.step("Vehicle moment, long span", "The same load arrangements, for bending along the bridge; the largest is kept.", "M_{LL}",
                 r"\max\left[(1 + I) c_f \sum P_k (m_{2k} + \mu m_{1k})\right]", rf"\max({', '.join(num(c_['ML']) for c_ in s['cases'])})",
                 max(c_["ML"] for c_ in s["cases"]), "kN·m/m", [], expect=(DS, "M_{LL}"))
    b.head("Bending moments from dead load")
    Wd = b.step("Dead load on one panel", "The weight per square metre times the panel area.", "W_d", r"g B L_p", rf"{num(g_)} \times {num(B)} \times {num(Lp)}", g_ * B * Lp, "kN",
                [("g", g_, "kN/m²"), ("B", B, "m"), ("L_p", Lp, "m")])
    d1, d2 = pigeaud(B, Lp, B, Lp)
    b.step("Pigeaud coefficient, short span, dead load", "Dead load covers the whole panel, so the loaded patch is the panel itself.", "m_{1d}",
           r"f\left(1, 1, \frac{B}{L_p}\right)", rf"f\left(1, 1, \frac{{{num(B)}}}{{{num(Lp)}}}\right)", d1, "", [("B", B, "m"), ("L_p", Lp, "m")], "Pigeaud's method", expect=(DS, "m_{1d}"))
    b.step("Pigeaud coefficient, long span, dead load", "The same, for bending along the bridge.", "m_{2d}",
           r"f\left(1, 1, \frac{B}{L_p}\right)", rf"f\left(1, 1, \frac{{{num(B)}}}{{{num(Lp)}}}\right)", d2, "", [("B", B, "m"), ("L_p", Lp, "m")], "Pigeaud's method", expect=(DS, "m_{2d}"))
    dw = [("c_f", 0.8, "–"), ("W_d", Wd, "kN"), ("m_{1d}", d1, "–"), ("m_{2d}", d2, "–"), (r"\mu", mu, "–")]
    MBD = b.step("Dead load moment, short span", "The same formula as for the vehicle, but with no impact because dead load does not move.", "M_{BD}",
                 r"c_f W_d (m_{1d} + \mu m_{2d})", rf"0.8 \times {num(Wd)} \times ({num(d1)} + {num(mu)} \times {num(d2)})", 0.8 * Wd * (d1 + mu * d2), "kN·m/m", dw, expect=(DS, "M_{BD}"))
    MLD = b.step("Dead load moment, long span", "The same, along the bridge.", "M_{LD}", r"c_f W_d (m_{2d} + \mu m_{1d})",
                 rf"0.8 \times {num(Wd)} \times ({num(d2)} + {num(mu)} \times {num(d1)})", 0.8 * Wd * (d2 + mu * d1), "kN·m/m", dw, expect=(DS, "M_{LD}"))
    sw = [("g_{wc}", gwc, "kN/m²"), ("g", g_, "kN/m²")]
    MBDw = b.step("Part of the dead load moment from the surfacing", "The code puts a larger safety factor on the surfacing, because it may be relaid thicker. "
                  "So its share of the moment is kept apart.", "M_{BD,wc}", r"M_{BD} \frac{g_{wc}}{g}", rf"{num(MBD)} \times \frac{{{num(gwc)}}}{{{num(g_)}}}",
                  MBD * gwc / g_, "kN·m/m", [("M_{BD}", MBD, "kN·m/m")] + sw, expect=(DS, "M_{BD,wc}"))
    MLDw = b.step("Part of the long-span moment from the surfacing", "The same, along the bridge.", "M_{LD,wc}", r"M_{LD} \frac{g_{wc}}{g}",
                  rf"{num(MLD)} \times \frac{{{num(gwc)}}}{{{num(g_)}}}", MLD * gwc / g_, "kN·m/m", [("M_{LD}", MLD, "kN·m/m")] + sw, expect=(DS, "M_{LD,wc}"))
    b.head("Design moments")
    Mu = ulsw("Design moment, short span", "Loads are increased by safety factors. The vehicle gets a larger one than the concrete, because it is less certain.", "M_u",
              "M_{BD}", MBD, "M_{BD,wc}", MBDw, "M_{BL}", MBL, "kN·m/m", (DS, "M_u"))
    MuL = ulsw("Design moment, long span", "The same safety factors.", "M_{uL}", "M_{LD}", MLD, "M_{LD,wc}", MLDw, "M_{LL}", MLL, "kN·m/m", (DS, "M_{uL}"))
    b.head("Slab depth and steel")
    ph = inp.slab_bar_mm
    d = b.step("Effective depth", "Only the depth down to the centre of the steel works in bending.", "d", r"t - c - \frac{\phi}{2}",
               rf"{num(t * 1000)} - {num(inp.slab_cover_mm)} - \frac{{{num(ph)}}}{{2}}", t * 1000 - inp.slab_cover_mm - ph / 2, "mm",
               [("t", t * 1000, "mm"), ("c", inp.slab_cover_mm, "mm"), (r"\phi", ph, "mm")], expect=(DS, "d"))
    dreq = b.step("Depth needed", "The slab must be deep enough for the steel to yield before the concrete crushes, so there is warning before failure.", "d_{req}",
                  r"\sqrt{\frac{M_u}{0.138 f_{ck} b}}", rf"\sqrt{{\frac{{{num(Mu)} \times 10^{{6}}}}{{0.138 \times {num(fck)} \times 1000}}}}", math.sqrt(Mu * 1e6 / (0.138 * fck * 1000)), "mm",
                  [("M_u", Mu, "kN·m/m"), ("f_{ck}", fck, "N/mm²"), ("b", 1000, "mm")], "Balanced section, as in the textbook",
                  "" if fy == 415 else "The factor 0.138 belongs to Fe 415 steel. For Fe 500 it is about 0.133, which needs roughly 2% more depth.", (DS, "d_{req}"), True)
    b.check("Is the slab deep enough?", "d_{req}", dreq, "d", d, "mm", "The slab is deep enough.", "The slab is too shallow. Increase its thickness.")
    A = _steel(b, "short span", "A_{st}", "M_u", Mu, "b", 1000, "d", d, fck, fy, (DS, "A_{st}"), "/m")
    Areq = _min_steel(b, "b", 1000, "d", d, fck, fy, A, (DS, "A_{st}"), "/m")
    ab = b.step("Area of one bar", "Used to turn a steel area into a bar spacing.", "A_b", r"\frac{\pi \phi^{2}}{4}", rf"\frac{{\pi \times {num(ph)}^{{2}}}}{{4}}", bar_area(ph), "mm²", [(r"\phi", ph, "mm")])
    note = [x for x in log.steps if x.section == DS and x.symbol == "A_{s,prov}"][0].note
    note = note[note.find("(") + 1:note.rfind(")")]
    As = b.step("Steel provided, short span", f"Bars of {num(ph)} mm are placed every {num(s['spacing'])} mm across the girders.", "A_{s}",
                r"\frac{1000 A_b}{s}", rf"\frac{{1000 \times {num(ab)}}}{{{num(s['spacing'])}}}", 1000 * ab / s["spacing"], "mm²/m",
                [("A_b", ab, "mm²"), ("s", s["spacing"], "mm")], note=note[:1].upper() + note[1:] + ".", expect=(DS, "A_{s,prov}"))
    b.check("Is there enough bending steel?", "A_{st}", Areq, "A_{s}", As, "mm²/m", "The steel provided is enough.", "Not enough steel. Reduce the bar spacing.")
    dL = b.step("Effective depth, long span", f"The long span bars ({s['long_bar']} mm) sit on top of the short span bars, so they work at a smaller depth.", "d_L",
                r"d - \frac{\phi}{2} - \frac{\phi_L}{2}", rf"{num(d)} - \frac{{{num(ph)}}}{{2}} - \frac{{10}}{{2}}", d - ph / 2 - 5, "mm", [("d", d, "mm"), (r"\phi", ph, "mm"), (r"\phi_L", 10, "mm")])
    AL = _steel(b, "long span", "A_{st,L}", "M_{uL}", MuL, "b", 1000, "d_L", dL, fck, fy, (DS, "A_{stL}"), "/m")
    aminL = irc.as_min(fck, fy, 1000, dL)
    ALr = max(AL, aminL)
    b.step("Bar spacing, long span", "The spacing that gives the required area, rounded down to 10 mm and not more than 250 mm.", "s_L", r"\frac{1000 A_b}{A_{st,L}} \le 250",
           rf"\frac{{1000 \times {num(bar_area(10))}}}{{{num(ALr)}}} = {num(1000 * bar_area(10) / ALr)}", min(math.floor(1000 * bar_area(10) / ALr / 10) * 10, 250), "mm",
           [("A_b", bar_area(10), "mm²"), ("A_{st,L}", ALr, "mm²/m")], note="" if AL >= aminL else f"The minimum steel for this depth, {num(aminL)} mm²/m, governs.", expect=s["long_spacing"])
    b.head("Shear in the slab")
    l0 = b.step("Clear span of the slab", "The slab spans between the faces of the girders.", "l_0", r"B - b_w", rf"{num(B)} - {num(bw)}", B - bw, "m", [("B", B, "m"), ("b_w", bw, "m")])
    rl = b.step("Panel shape ratio", "Used to look up the next coefficient.", "r_l", r"\frac{L_p - b_{cg}}{l_0}", rf"\frac{{{num(Lp)} - {num(inp.cross_girder_width)}}}{{{num(l0)}}}",
                (Lp - inp.cross_girder_width) / l0, "", [("L_p", Lp, "m"), ("b_{cg}", inp.cross_girder_width, "m"), ("l_0", l0, "m")])
    al = b.step("Effective width coefficient", "Read from the code table for a slab continuous over its supports.", r"\alpha", r"\text{table value at } r_l", rf"\text{{table value at }} {num(rl)}",
                irc.alpha_continuous(rl), "", [("r_l", rl, "–")], CL.ref("effective_width"), expect=(DS, r"\alpha"))
    for cs_ in s["scases"]:
        vv_ = cs_["vehicle"]
        b.step(f"Vehicle shear: {vv_.name}", "A wheel or track line stands with its spread load just touching the girder face. Each load in the span counts over its own "
               "effective width b_e = α a (1 − a/l₀) + b₁, and loads whose widths overlap along the traffic share one width. "
               f"Impact {pct(cs_['I'])}.", "V_{BL,v}", r"(1 + I) \sum \frac{P}{b_e} \frac{l_0 - a}{l_0}", rf"(1 + {num(cs_['I'])}) \times {num(cs_['V'] / (1 + cs_['I']))}",
               cs_["V"], "kN/m", [("I", cs_["I"], "–")], CL.ref("effective_width"), expect=(DS, f"V_{{BL}}[{cs_['key']}]"))
    sv_ = s["sgov"]["vehicle"]
    if sv_.kind == "tracked":
        aw_, lt_, W1_, Is_ = sv_.lines[0][1], sv_.axles[0][2], sv_.total / 2, s["sgov"]["I"]
        b.head(f"How the governing shear is found ({sv_.name})")
        a = b.step("Position of the track for the largest shear", "Shear is largest with the track close to a girder. The track stands so that its spread load just touches the girder face.", "a",
                   r"\frac{a_t + 2 (t_{wc} + t)}{2}", rf"\frac{{{num(aw_)} + 2 \times ({num(wc)} + {num(t)})}}{{2}}", (aw_ + 2 * (wc + t)) / 2, "m", [("a_t", aw_, "m"), ("t_{wc}", wc, "m"), ("t", t, "m")], expect=s["sgov"]["info"][0])
        v1 = lt_ + 2 * wc
        be = b.step("Width of slab that carries the track", "The slab beside the track helps too, so the load is shared over more than the track length.", "b_e",
                    r"\alpha a \left(1 - \frac{a}{l_0}\right) + b_1", rf"{num(al)} \times {num(a)} \times \left(1 - \frac{{{num(a)}}}{{{num(l0)}}}\right) + {num(v1)}",
                    al * a * (1 - a / l0) + v1, "m", [(r"\alpha", al, "–"), ("a", a, "m"), ("l_0", l0, "m"), ("b_1", v1, "m")], CL.ref("effective_width"), expect=(DS, "b_{eff}"))
        VBL = b.step("Vehicle shear", "The track load per metre of slab, times the part that goes to the nearer girder.", "V_{BL}",
                     r"(1 + I_s) \frac{W_1}{b_e} \times \frac{l_0 - a}{l_0}", rf"(1 + {num(Is_)}) \times \frac{{{num(W1_)}}}{{{num(be)}}} \times \frac{{{num(l0)} - {num(a)}}}{{{num(l0)}}}",
                     (1 + Is_) * W1_ / be * (l0 - a) / l0, "kN/m", [("I_s", Is_, "–"), ("W_1", W1_, "kN"), ("b_e", be, "m"), ("l_0", l0, "m"), ("a", a, "m")], expect=(DS, "V_{BL}"))
    else:
        VBL = b.step("Governing vehicle shear", "The largest of the vehicle shears above.", "V_{BL}", r"\max(V_{BL,v})",
                     rf"\max({', '.join(num(c_['V']) for c_ in s['scases'])})", max(c_["V"] for c_ in s["scases"]), "kN/m", [],
                     note=f"Governed by {sv_.name}.", expect=(DS, "V_{BL}"))
    VBD = b.step("Dead load shear", "Half of the dead load goes to each girder.", "V_{BD}", r"\frac{g l_0}{2}", rf"\frac{{{num(g_)} \times {num(l0)}}}{{2}}", g_ * l0 / 2, "kN/m",
                 [("g", g_, "kN/m²"), ("l_0", l0, "m")], expect=(DS, "V_{BD}"))
    VBDw = b.step("Part of the dead load shear from the surfacing", "Kept apart for its own safety factor.", "V_{BD,wc}", r"V_{BD} \frac{g_{wc}}{g}",
                  rf"{num(VBD)} \times \frac{{{num(gwc)}}}{{{num(g_)}}}", VBD * gwc / g_, "kN/m", [("V_{BD}", VBD, "kN/m")] + sw, expect=(DS, "V_{BD,wc}"))
    Vu = ulsw("Design shear", "The same safety factors as for bending.", "V_u", "V_{BD}", VBD, "V_{BD,wc}", VBDw, "V_{BL}", VBL, "kN/m", (DS, "V_u"))
    VRs = _shear_vrdc(b, "b", 1000, d, As, fck, (DS, "V_{Rd,c}"), "/m")
    b.check("Is the slab safe in shear without links?", "V_u", Vu, "V_{Rd,c}", VRs, "kN/m", "The slab is safe in shear, so no links are needed.",
            "The slab is NOT safe in shear. Make it thicker or place the main bars closer together.")
    b.head("Crack control")
    ae = b.step("Modular ratio", "Steel is much stiffer than concrete, so it takes a larger share of the force.", r"\alpha_e", r"\frac{E_s}{E_c}", rf"\frac{{{num(inp.Es_gpa)}}}{{{num(inp.Ec_gpa)}}}",
                inp.Es_gpa / inp.Ec_gpa, "", [("E_s", inp.Es_gpa, "GPa"), ("E_c", inp.Ec_gpa, "GPa")])
    q = ae * As / 1000
    xe = b.step("Depth of the compression zone in daily use", "Found by balancing the concrete in compression against the steel in tension.", "x_e",
                r"\frac{\alpha_e A_{s}}{b} \left(\sqrt{1 + \frac{2 b d}{\alpha_e A_{s}}} - 1\right)",
                rf"\frac{{{num(ae)} \times {num(As)}}}{{1000}} \left(\sqrt{{1 + \frac{{2 \times 1000 \times {num(d)}}}{{{num(ae)} \times {num(As)}}}}} - 1\right)",
                q * (math.sqrt(1 + 2 * d / q) - 1), "mm", [(r"\alpha_e", ae, "–"), ("A_{s}", As, "mm²/m"), ("b", 1000, "mm"), ("d", d, "mm")], expect=(DS, "x"))
    Mq = b.step("Daily dead load moment", "Dead load without safety factors, with the code's factor on the surfacing.", "M_{qp}",
                rf"M_{{BD}} + ({num(gss)} - 1) M_{{BD,wc}}", rf"{num(MBD)} + ({num(gss)} - 1) \times {num(MBDw)}", MBD + (gss - 1) * MBDw, "kN·m/m",
                [("M_{BD}", MBD, "kN·m/m"), ("M_{BD,wc}", MBDw, "kN·m/m")], CL.ref("sls"))
    sg = b.step("Steel stress with the vehicle on the slab", "The rare combination: dead load plus the vehicle, without safety factors. The code limits the steel stress under it.",
                r"\sigma_s", r"\frac{M_{qp} + M_{BL}}{A_{s} (d - x_e / 3)}",
                rf"\frac{{({num(Mq)} + {num(MBL)}) \times 10^{{6}}}}{{{num(As)} \times ({num(d)} - {num(xe)} / 3)}}", (Mq + MBL) * 1e6 / (As * (d - xe / 3)), "N/mm²",
                [("M_{qp}", Mq, "kN·m/m"), ("M_{BL}", MBL, "kN·m/m"), ("A_{s}", As, "mm²/m"), ("d", d, "mm"), ("x_e", xe, "mm")], CL.ref("sls_use"), expect=(DS, r"\sigma_s"))
    b.check("Is the steel stress acceptable?", r"\sigma_s", sg, "0.8 f_y", 0.8 * fy, "N/mm²", f"The stress is within the limit ({CL.ref('steel_stress')}).", "The stress is too high. Add more steel.")
    sq = b.step("Steel stress under the long-lasting load", "Crack width in reinforced concrete is checked under the quasi-permanent combination, "
                "where the code takes the vehicle as 0.", r"\sigma_{s,qp}", r"\frac{M_{qp}}{A_{s} (d - x_e / 3)}",
                rf"\frac{{{num(Mq)} \times 10^{{6}}}}{{{num(As)} \times ({num(d)} - {num(xe)} / 3)}}", Mq * 1e6 / (As * (d - xe / 3)), "N/mm²",
                [("M_{qp}", Mq, "kN·m/m"), ("A_{s}", As, "mm²/m"), ("d", d, "mm"), ("x_e", xe, "mm")], CL.ref("sls_use"), expect=(DS, r"\sigma_{s,qp}"))
    dmax, smax = irc.crack_limits(sq)
    b.check("Are the bars small enough to keep cracks within 0.3 mm?", r"\phi", ph, r"\phi_{max}", dmax, "mm", "The bar size is within the limit (IRC 112:2020 Table 12.2).", "The bars are too large for this stress. Use smaller bars closer together.")
    b.check("Are the bars close enough to keep cracks within 0.3 mm?", "s", s["spacing"], "s_{limit}", smax, "mm", "The spacing is within the limit (IRC 112:2020 Table 12.3).", "The bars are too far apart for this stress. Reduce the spacing.")

    # ====================================================== cantilever ====
    CS = "Cantilever slab"
    k_ = cant
    t0 = inp.cantilever_root_thickness
    b.part("B", "Cantilever slab, crash barrier and top steel", "The slab overhangs beyond the outer girder and carries the crash barrier and any wheel that comes near it. "
           "It bends the other way (hogging), so its steel is at the top. The top steel over the inner girders is also set here.")
    b.head("Geometry and dead load")
    lc = b.step("Cantilever length", "From the face of the outer girder to the edge of the deck.", "l_c", r"o - \frac{b_w}{2}", rf"{num(inp.overhang)} - \frac{{{num(bw)}}}{{2}}",
                inp.overhang - bw / 2, "m", [("o", inp.overhang, "m"), ("b_w", bw, "m")], expect=(CS, "l_c"))
    lcw = b.step("Road part of the cantilever", "The part a wheel can stand on: up to the crash barrier.", "l_{cw}", r"l_c - b_k", rf"{num(lc)} - {num(inp.edge_width)}",
                 lc - inp.edge_width, "m", [("l_c", lc, "m"), ("b_k", inp.edge_width, "m")], expect=(CS, "l_{cw}"))
    Ms_ = gc * (t0 * lc ** 2 / 2 + (t - t0) * lc ** 2 / 3)
    Mk_ = inp.edge_weight * (lc - inp.edge_cg)
    Mw_ = wc * inp.gamma_wc * lcw ** 2 / 2
    MDk = b.step("Dead load moment at the girder face", f"Slab tapering from {num(t0 * 1000)} mm at the girder to {num(t * 1000)} mm at the edge, {inp.edge_name} and surfacing, each times its distance from the girder face.",
                 "M_{D,c}", r"\gamma_c l_c^2 \left(\frac{t_0}{2} + \frac{t - t_0}{3}\right) + w_e (l_c - u_e) + g_{wc} \frac{l_{cw}^2}{2}",
                 rf"{num(Ms_)} + {num(Mk_)} + {num(Mw_)}", Ms_ + Mk_ + Mw_, "kN·m/m",
                 [(r"\gamma_c", gc, "kN/m³"), ("l_c", lc, "m"), ("t_0", t0, "m"), ("t", t, "m"), ("w_e", inp.edge_weight, "kN/m"), ("u_e", inp.edge_cg, "m"), ("g_{wc}", gwc, "kN/m²"), ("l_{cw}", lcw, "m")],
                 CL.ref("unit_weights"), expect=(CS, "M_{D,c}"))
    VDk = b.step("Dead load shear at the girder face", "The same loads, added up.", "V_{D,c}", r"\gamma_c l_c \frac{t_0 + t}{2} + w_e + g_{wc} l_{cw}",
                 rf"{num(gc * lc * (t0 + t) / 2)} + {num(inp.edge_weight)} + {num(gwc * lcw)}",
                 gc * lc * (t0 + t) / 2 + inp.edge_weight + gwc * lcw, "kN/m", [], expect=(CS, "V_{D,c}"))
    b.head("Vehicles near the edge")
    for cs_ in k_["cases"]:
        v_ = LL.local_vehicle(cs_["key"])
        if cs_["a"] is None:
            why_ = f"The vehicle must keep {num(v_.kerb)} m from the {inp.edge_name}, so with this overhang no wheel or track reaches the cantilever."
        else:
            why_ = (f"The outer wheel or track stands {num(v_.kerb)} m from the {inp.edge_name}, with its load centre {num(cs_['a'])} m from the girder face. "
                    "The slab that carries it is b_e = 1.2 a + b₁ wide; loads whose widths overlap share one width. Impact " + pct(cs_["I"]) + ".")
        b.step(f"Vehicle moment: {v_.name}", why_, "M_{L,c,v}", r"(1 + I) \frac{P a}{b_e}", rf"(1 + {num(cs_['I'])}) \times {num(cs_['M'] / (1 + cs_['I']))}", cs_["M"], "kN·m/m",
               [("I", cs_["I"], "–")], CL.ref("cantilever_width"), expect=(CS, f"M_{{L,c}}[{cs_['key']}]"))
    MLk = b.step("Governing vehicle moment", "The largest of the vehicle moments above.", "M_{L,c}", r"\max(M_{L,c,v})", rf"\max({', '.join(num(c_['M']) for c_ in k_['cases'])})",
                 k_["ML"], "kN·m/m", [], expect=(CS, "M_{L,c}"))
    VLk = b.step("Governing vehicle shear", "From the same placements: load per metre width.", "V_{L,c}", r"\max\left[(1 + I) \frac{P}{b_e}\right]",
                 rf"\max({', '.join(num(c_['V']) for c_ in k_['cases'])})", k_["VL"], "kN/m", [], expect=(CS, "V_{L,c}"))
    b.head("Design and steel")
    Muk = ulsw("Design moment (hogging)", "Safety factors from the code: 1.35 on the structure, a larger one on the surfacing, and 1.5 on the vehicle.", "M_{u,c}",
               "M_{D,c}", MDk, "M_{D,c,wc}", Mw_, "M_{L,c}", MLk, "kN·m/m", (CS, "M_{u,c}"))
    Vuk = ulsw("Design shear", "The same safety factors.", "V_{u,c}", "V_{D,c}", VDk, "V_{D,c,wc}", gwc * lcw, "V_{L,c}", VLk, "kN/m", (CS, "V_{u,c}"))
    dk = b.step("Effective depth at the root", "The top bars sit below the top cover.", "d_c", r"t_0 - c - \frac{\phi}{2}", rf"{num(t0 * 1000)} - {num(inp.slab_cover_mm)} - \frac{{{num(ph)}}}{{2}}",
                t0 * 1000 - inp.slab_cover_mm - ph / 2, "mm", [("t_0", t0 * 1000, "mm"), ("c", inp.slab_cover_mm, "mm"), (r"\phi", ph, "mm")], expect=(CS, "d_c"))
    if k_["ok_depth"]:
        Ak = _steel(b, "cantilever", "A_{st,c}", "M_{u,c}", Muk, "b", 1000, "d_c", dk, fck, fy, (CS, "A_{st,c}"), "/m")
        Akr = _min_steel(b, "b", 1000, "d_c", dk, fck, fy, Ak, (CS, "A_{st,c}"), "/m")
    else:
        b.check("Is the root deep enough?", "M_{u,c}", Muk, r"M_{lim}", 0.138 * fck * 1000 * dk * dk / 1e6, "kN·m/m", "", "No. Increase the cantilever root thickness or shorten the overhang.", ok=False)
        Akr = float("nan")
    if k_["acc"]:
        BA = BR.F_TOP
        b.head("Vehicle hitting the crash barrier: slab")
        b.step("Load at the top of the barrier", "The code gives an equivalent static push for normal containment (P-1). It is an accidental load, so it is taken with 1.0 dead load and 0.2 vehicle load, "
               "and with the material factors 1.2 (concrete) and 1.0 (steel).", "F", r"100 \text{ kN over } 1.0 \text{ m}", "100", BA, "kN", [], CL.ref("barrier_load") + "; " + CL.ref("accidental"))
        Hb = BR.height(inp)
        for q in k_["acc"]:
            key, nm = q["key"], q["name"]
            bi = b.step(f"Width sharing the push {nm}", "The push spreads at 45° on its way down. It is taken at a joint or at the end of the bridge, where it can spread to one side only.", "b_i", r"1.0 + H_b + x_i'",
                        rf"1.0 + {num(Hb)} + {num(q['x'])}", 1.0 + Hb + q["x"], "m", [("H_b", Hb, "m"), ("x_i'", q["x"], "m")], expect=(CS, f"b_{{acc,{key}}}"))
            Mi = b.step(f"Moment {nm}", "Dead load, a small part of the vehicle load, and the push with its height above the middle of the slab.", "M_i", r"M_{D,i} + 0.2 M_{L,c} + \frac{F (H_b + t_s / 2)}{b_i}",
                        rf"{num(q['Md'])} + {num(q['Ml'])} + \frac{{100 \times ({num(Hb)} + {num(q['ts'])} / 2)}}{{{num(bi)}}}", q["Md"] + q["Ml"] + BA * (Hb + q["ts"] / 2) / bi, "kN·m/m",
                        [("F", BA, "kN"), ("H_b", Hb, "m"), ("t_s", q["ts"], "m"), ("b_i", bi, "m")], CL.ref("accidental"), expect=(CS, f"M_{{acc,{key}}}"))
            Ni = BA / bi
            Ms1 = Mi - Ni * (q["d"] / 1000 - q["ts"] / 2)
            Ai = b.step(f"Top steel needed {nm}", "The push also pulls the slab outwards; the top bars carry both.", "A_{s,i}", r"\frac{M_i - N_i (d_i - t_s / 2)}{z_i f_y} + \frac{N_i}{f_y}",
                        rf"\frac{{{num(Ms1)} \times 10^6}}{{{num(q['z'])} \times {num(fy)}}} + \frac{{{num(Ni)} \times 10^3}}{{{num(fy)}}}", Ms1 * 1e6 / (q["z"] * fy) + Ni * 1e3 / fy, "mm²/m",
                        [("N_i", Ni, "kN/m"), ("d_i", q["d"], "mm"), ("z_i", q["z"], "mm"), ("f_y", fy, "N/mm²")], CL.ref("accidental"), expect=(CS, f"A_{{acc,{key}}}"))
            b.check(f"Are the top bars enough {nm}?", "A_{s,i}", Ai, "A_{s}", k_["As_prov"], "mm²/m", "Yes.", "No. Thicken the slab.")
    Ati = b.step("Top steel over the inner girders", "The slab is continuous over the girders. With Pigeaud's 0.8 factor the moment over a girder is taken equal to the span moment, "
                 "so the same steel is placed at the top.", "A_{st,top}", "A_{st}", num(s["Ast"]), s["Ast"], "mm²/m", [], "Pigeaud's method (continuity)", expect=(CS, "A_{st,top}"))
    b.step("Top bar spacing over the outer girder", "Enough for the larger of the cantilever and the continuity steel, rounded down to 10 mm, not more than 250 mm.", "s_c",
           r"\frac{1000 A_b}{\max(A_{st,c}, A_{st,top})} \le 250", rf"\frac{{1000 \times {num(bar_area(ph))}}}{{{num(max(Akr, Ati) if Akr == Akr else Ati)}}}",
           k_["spacing"], "mm", [("A_b", bar_area(ph), "mm²")], note=f"Provide {num(ph)} mm bars at {num(k_['spacing'])} mm at the top over the outer girder, "
           f"and at {num(k_['spacing_int'])} mm over the inner girders.", expect=k_["spacing"])
    if k_["ok_depth"]:
        b.check("Is there enough top steel at the outer girder?", "A_{st}", max(Akr, Ati), "A_{s}", k_["As_prov"], "mm²/m", "Yes.", "No.")
    b.step("Shear strength of the cantilever (for information)", "The code says a slab designed by the effective width method need not be checked for shear (IRC 112:2020 B3.2), "
           "so this is shown for information only.", "V_{Rd,c}", r"0.12 k (80 \rho_1 f_{ck})^{0.33} b d", r"\text{as for the deck slab}", k_["VRdc"], "kN/m", [], CL.ref("vrdc"),
           f"Design shear V_u = {num(Vuk)} kN/m.", expect=(CS, "V_{Rd,c,c}"))
    b.step("Live load deflection at the tip", "Frequent combination (0.75 of the live load), 0.7 of the uncracked stiffness.", r"\delta_c",
           r"0.75 \frac{P a^{2} (3 l_c - a)}{6 E_c I_{eff}}", rf"E_c = {num(inp.Ec_gpa)} \text{{ GPa}}", k_["deflection"], "mm", [("E_c", inp.Ec_gpa, "GPa")],
           CL.ref("deflection"), expect=(CS, r"\delta_c"))
    b.check("Is the tip deflection within l_c/300?", r"\delta_c", k_["deflection"], "l_c/300", k_["deflection_limit"], "mm", "Yes.", "No. Thicken the cantilever.")

    br = res.get("barrier")
    if br:
        CB = "Crash barrier"
        b.head("Crash barrier: shape and steel")
        b.step("Height above the slab", f"IRC 5:2024 asks for crash barriers on all high-level bridges ({CL.ref('barrier_type')}). Without a footpath the barrier of Fig. 2 stands 1.10 m above the road: 450 mm wide at the base, 175 mm at the top.",
               "H_b", r"1.10 + t_{wc}", rf"1.10 + {num(wc)}", 1.10 + wc, "m", [("t_{wc}", wc, "m")], CL.ref("barrier_shape"), expect=(CB, "H_b"))
        b.step("Weight of one barrier", "Area of the section times the unit weight.", "w_e", r"A_b \gamma_c", rf"{num(br['area'])} \times {num(gc)}", br["area"] * gc, "kN/m", [(r"\gamma_c", gc, "kN/m³")], CL.ref("unit_weights"), expect=(CB, "w_b"))
        b.step("Length of a panel", f"The barrier is cut into {br['n_panels']} panels by 20 mm joints; the code allows 2.0 m to 3.5 m.", "L_P", r"\frac{L + 2 e_g}{n}", rf"\frac{{{num(L + 2 * inp.girder_end_projection)}}}{{{br['n_panels']}}}",
               (L + 2 * inp.girder_end_projection) / br["n_panels"], "m", [("L", L, "m")], CL.ref("barrier_detail"), expect=(CB, "L_p"))
        for q in br["secs"]:
            key, nm = q["key"], q["name"]
            bi = b.step(f"Width sharing the push {nm}", "45° spread to one side only (push at a joint), not more than one panel.", "b_i", r"1.0 + H \le L_P", rf"1.0 + {num(q['H'])}", min(1.0 + q["H"], br["Lp"]), "m",
                        [("H", q["H"], "m"), ("L_P", br["Lp"], "m")], expect=(CB, f"b_{{{key}}}"))
            Mi = b.step(f"Moment {nm}", "The push times its height above this section.", "M_i", r"\frac{F H}{b_i}", rf"\frac{{100 \times {num(q['H'])}}}{{{num(bi)}}}", 100 * q["H"] / bi, "kN·m/m",
                        [("F", 100, "kN"), ("H", q["H"], "m"), ("b_i", bi, "m")], CL.ref("barrier_load"), expect=(CB, f"M_{{{key}}}"))
            Am = irc.as_min(BR.FCK, fy, 1000, q["d"])
            Ai = b.step(f"Steel needed {nm}", "Accidental combination: load factor 1.0, steel factor 1.0. Not less than the minimum steel.", "A_{s,i}", r"\max\left(\frac{M_i}{z_i f_y}, A_{s,min}\right)",
                        rf"\max\left(\frac{{{num(Mi)} \times 10^6}}{{{num(q['zz'])} \times {num(fy)}}}, {num(Am)}\right)", max(Mi * 1e6 / (q["zz"] * fy), Am), "mm²/m",
                        [("d_i", q["d"], "mm"), ("z_i", q["zz"], "mm"), ("f_y", fy, "N/mm²"), ("A_{s,min}", Am, "mm²/m")], CL.ref("accidental") + "; " + CL.ref("as_min"), expect=(CB, f"A_{{s,{key}}}"))
            b.check(f"Can the concrete carry the shear {nm}?", "V_i", BR.V_PER_M, "V_{Rd,c}", q["VRdc"], "kN/m", "Yes.", "No.")
        b.check("Are the main bars enough?", "A_{s,i}", br["need"], "A_{s}", br["prov"], "mm²/m", f"Yes: {br['dia']} mm bars at {num(br['s'])} mm (K1).", "No.")
        for c_ in res["detailing"]["checks"]:
            if c_["Element"] == CB and not c_["Check"].startswith(("Main bar", "Shear")) or c_["Check"].startswith("Anchorage of the top bars"):
                b.check(c_["Check"], rf"\text{{{c_['labels'][0]}}}", c_["demand"], rf"\text{{{c_['labels'][1]}}}", c_["capacity"], c_["unit"], f"Yes ({c_['ref']}).", "No.", ok=c_["ok"])

    # ========================================================= girders ====
    b.part("C", "Main girders", "The main girders are the long T-shaped beams that carry the deck from one support to the other. First we find how much of the vehicle each girder "
           "carries, then its moment and shear, and then its steel. All girders are given the steel of the worst case.")
    b.head("Vehicles and how they are shared between the girders")
    Sx = b.step("Sum of squared girder distances", "Needed in Courbon's formula.", "S_x", r"\sum x_i^{2}", " + ".join(rf"{num(abs(x))}^{{2}}" for x in xs), sum(x * x for x in xs), "m²",
                [("x_i", ", ".join(num(x) for x in xs), "m")])
    xA, xB = abs(xs[0]), abs(xs[1])
    rt = L / inp.carriageway
    b.check("Is Courbon's method suitable here?", r"2", 2.0, r"L / B_c", rt, "", "The span-to-width ratio is between 2 and 4, so the method applies.",
            "The span-to-width ratio is outside 2 to 4. Rely on the grillage result in Part E instead.", ok=2 <= rt <= 4)
    vd = g["vdata"]
    for k_ in sorted(vd, key=lambda k: list(LL.VEHICLES).index(k)):
        v_ = LL.VEHICLES[k_]
        b.step(f"Largest moment of one {v_.name} on the span", vehicle_text(v_, "girder", inp) + f" Position: {vd[k_]['where']}.", "M_{0,v}",
               r"\max_x M(x)", r"\text{found by moving the vehicle across the span}", vd[k_]["M0"], "kN·m", [("L", L, "m")], v_.ref)
    b.head("Bending moment from the vehicles")
    for cs_ in g["cases"]:
        c_ = cs_["combo"]
        red = f" The code allows {pct(1 - c_.reduction)} less for {c_.lanes} lanes loaded together (Table 8)." if c_.reduction < 1 else ""
        b.step(f"Vehicle moment, outer girder: {c_.name}", "Each vehicle's largest moment, increased for impact, times its Courbon share of the outer girder. "
               "The vehicles stand as close to the deck edge as the code allows." + red, "M_{L,A,c}",
               r"\sum (1 + I) M_0 \left(\frac{1}{n_g} + \frac{e x_A}{S_x}\right)", r"\text{see the note}",
               cs_["Mo"][0], "kN·m", [("n_g", ng, "–"), ("x_A", xA, "m"), ("S_x", Sx, "m²")], "Courbon's method; " + CL.ref("ll_combos"),
               "; ".join(f"{LL.VEHICLES[k].name}: M₀ = {num(vd[k]['M0'])} kN·m, I = {num(vd[k]['I'])}" for k in dict.fromkeys(c_.vehicles)) + ".",
               expect=(MG, f"M_{{L,A}}[{c_.name}]"))
        b.step(f"Vehicle moment, inner girder: {c_.name}", "The same for the most loaded inner girder.", "M_{L,B,c}", r"\sum (1 + I) M_0 \left(\frac{1}{n_g} + \frac{e x_B}{S_x}\right)",
               r"\text{as above}", cs_["Mi"][0], "kN·m", [], expect=(MG, f"M_{{L,B}}[{c_.name}]"))
    gc_ = g["gov_M"]
    if len(gc_["combo"].vehicles) == 1:
        gv_ = LL.VEHICLES[gc_["combo"].vehicles[0]]
        b.head(f"How the governing moment is found ({gv_.name})")
        e = b.step("Eccentricity of the vehicle", "The outer girder is loaded most when the vehicle is as close to the deck edge as the code allows.", "e",
                   r"\frac{B_c}{2} - g_k - \frac{w_v}{2}", rf"\frac{{{num(inp.carriageway)}}}{{2}} - {num(gv_.kerb)} - \frac{{{num(gv_.width)}}}{{2}}",
                   log.get("e", MG), "m", [("B_c", inp.carriageway, "m"), ("g_k", gv_.kerb, "m"), ("w_v", gv_.width, "m")], gv_.ref, expect=(MG, "e"))
        cw = "Courbon's method treats the deck as a stiff board on springs. A load off centre pushes the near side down more."
        RA = b.step("Share of the outer girder", cw, "R_A", r"\frac{1}{n_g} + \frac{e x_A}{S_x}", rf"\frac{{1}}{{{ng}}} + \frac{{{num(e)} \times {num(xA)}}}{{{num(Sx)}}}", 1 / ng + e * xA / Sx, "",
                    [("n_g", ng, "–"), ("e", e, "m"), ("x_A", xA, "m"), ("S_x", Sx, "m²")], "Courbon's method", expect=(MG, "R_A"))
        RB = b.step("Share of the inner girder", "The same formula for the next girder.", "R_B", r"\frac{1}{n_g} + \frac{e x_B}{S_x}", rf"\frac{{1}}{{{ng}}} + \frac{{{num(e)} \times {num(xB)}}}{{{num(Sx)}}}",
                    1 / ng + e * xB / Sx, "", [("n_g", ng, "–"), ("e", e, "m"), ("x_B", xB, "m"), ("S_x", Sx, "m²")], "Courbon's method", expect=(MG, "R_B"))
        Ig = b.step("Impact factor for the girders", gv_.impact_text() + ".", "I_g", rf"f(L = {num(L)})", rf"f({num(L)})", vd[gv_.key]["I"], "", [("L", L, "m")],
                    CL.ref("impact_aa"), expect=(MG, "I_g"))
        if gv_.kind == "tracked":
            M0 = b.step("Moment from the whole vehicle", f"The moment is largest with the vehicle at mid-span. The load is spread over the {num(gv_.axles[0][2])} m track length, which lowers it slightly.", "M_0",
                        r"W \left(\frac{L}{4} - \frac{l_t}{8}\right)", rf"{num(gv_.total)} \times \left(\frac{{{num(L)}}}{{4}} - \frac{{{num(gv_.axles[0][2])}}}{{8}}\right)", vd[gv_.key]["M0"], "kN·m",
                        [("W", gv_.total, "kN"), ("L", L, "m"), ("l_t", gv_.axles[0][2], "m")], expect=(MG, "M_{LL,0}"))
        else:
            M0 = b.step("Moment from the whole vehicle", f"Found by moving the axles across the span; largest with the {vd[gv_.key]['where']}.", "M_0",
                        r"\max_x M(x)", r"\text{moving load}", vd[gv_.key]["M0"], "kN·m", [], expect=(MG, "M_{LL,0}"))
        MA = b.step("Vehicle moment, outer girder", "The whole moment, increased for impact, times the girder's share.", "M_{L,A}", r"M_0 (1 + I_g) R_A", rf"{num(M0)} \times (1 + {num(Ig)}) \times {num(RA)}",
                    M0 * (1 + Ig) * RA, "kN·m", [("M_0", M0, "kN·m"), ("I_g", Ig, "–"), ("R_A", RA, "–")], expect=(MG, "M_{L,A}"))
    else:
        RA = g["fac_out"]
        MA = b.step("Governing vehicle moment, outer girder", "The largest of the combinations above.", "M_{L,A}", r"\max(M_{L,A,c})",
                    rf"\max({', '.join(num(c_['Mo'][0]) for c_ in g['cases'])})", gc_["Mo"][0], "kN·m", [], CL.ref("ll_combos"),
                    f"Governed by {gc_['combo'].name}.", expect=(MG, "M_{L,A}"))
    MB = b.step("Governing vehicle moment, inner girder", "The largest inner girder moment of all combinations.", "M_{L,B}", r"\max(M_{L,B,c})",
                rf"\max({', '.join(num(c_['Mi'][0]) for c_ in g['cases'])})", max(c_["Mi"][0] for c_ in g["cases"]), "kN·m", [], expect=(MG, "M_{L,B}"))
    b.head("Shear force from the vehicles")
    for cs_ in g["cases"]:
        c_ = cs_["combo"]
        b.step(f"Vehicle shear, outer girder: {c_.name}", "For shear the vehicles stand at the support, where Courbon's method does not hold. Each wheel or track line is shared "
               "between the two girders beside it, like a plank on two supports (lever rule). The vehicles are moved across the deck in 50 mm steps and the worst position is kept.",
               "V_{L,A,c}", r"\sum (1 + I) R_{sup} \eta_{lever}", r"\text{see the note}",
               cs_["Vo"][0], "kN", [], "Lever rule",
               "; ".join(f"{LL.VEHICLES[k].name}: support reaction of the whole vehicle R_sup = {num(vd[k]['Vs'])} kN" for k in dict.fromkeys(c_.vehicles)) + ".",
               expect=(MG, f"V_{{L,A}}[{c_.name}]"))
        b.step(f"Vehicle shear, inner girder: {c_.name}", "The same for the most loaded inner girder.", "V_{L,B,c}", r"\sum (1 + I) R_{sup} \eta_{lever}", r"\text{as above}",
               cs_["Vi"][0], "kN", [], "Lever rule", expect=(MG, f"V_{{L,B}}[{c_.name}]"))
    VLB = b.step("Governing vehicle shear, inner girder", "The largest of the combinations above.", "V_{L,B}", r"\max(V_{L,B,c})",
                 rf"\max({', '.join(num(c_['Vi'][0]) for c_ in g['cases'])})", max(c_["Vi"][0] for c_ in g["cases"]), "kN", [], expect=(MG, "V_{L,B}"))
    VLA = b.step("Governing vehicle shear, outer girder", "The largest of the combinations above.", "V_{L,A}", r"\max(V_{L,A,c})",
                 rf"\max({', '.join(num(c_['Vo'][0]) for c_ in g['cases'])})", max(c_["Vo"][0] for c_ in g["cases"]), "kN", [], expect=(MG, "V_{L,A}"))
    b.head("Dead load on a girder")
    cs0 = inp.overhang - inp.edge_width - bw / 2
    cs = b.step("Clear slab beyond the outer girder", "The strip of slab between the outer girder face and the edge strip.", "c_s", r"\frac{B_c + 2 b_k - (n_g - 1) B}{2} - b_k - \frac{b_w}{2}",
                rf"\frac{{{num(inp.carriageway)} + 2 \times {num(inp.edge_width)} - {ng - 1} \times {num(B)}}}{{2}} - {num(inp.edge_width)} - \frac{{{num(bw)}}}{{2}}", cs0, "m",
                [("B_c", inp.carriageway, "m"), ("b_k", inp.edge_width, "m"), ("n_g", ng, "–"), ("B", B, "m"), ("b_w", bw, "m")])
    tm = (t + inp.cantilever_root_thickness) / 2
    gsd = b.step("Load on each side strip", f"{inp.edge_name.capitalize()}, surfacing and slab outside the outer girder. The cantilever slab tapers, so its mean thickness is used.", "g_{side}",
                 r"w_e + c_s (t_{wc} \gamma_{wc} + t_m \gamma_c) + t b_k \gamma_c",
                 rf"{num(inp.edge_weight)} + {num(cs)} \times ({num(wc)} \times {num(inp.gamma_wc)} + {num(tm)} \times {num(gc)}) + {num(t)} \times {num(inp.edge_width)} \times {num(gc)}",
                 inp.edge_weight + cs * (wc * inp.gamma_wc + tm * gc) + t * inp.edge_width * gc, "kN/m",
                 [("w_e", inp.edge_weight, "kN/m"), ("c_s", cs, "m"), ("t_{wc}", wc, "m"), (r"\gamma_{wc}", inp.gamma_wc, "kN/m³"), ("t_m", tm, "m"), ("t", t, "m"), (r"\gamma_c", gc, "kN/m³"), ("b_k", inp.edge_width, "m")], expect=(MG, "g_{side}"))
    bm = b.step("Deck width between the side strips", "The rest of the deck.", "b_m", r"(n_g - 1) B + b_w", rf"{ng - 1} \times {num(B)} + {num(bw)}", (ng - 1) * B + bw, "m", [("n_g", ng, "–"), ("B", B, "m"), ("b_w", bw, "m")])
    gd = b.step("Deck load on one girder", "The whole deck weight is shared equally by the girders.", "g_d", r"\frac{2 g_{side} + g b_m}{n_g}", rf"\frac{{2 \times {num(gsd)} + {num(g_)} \times {num(bm)}}}{{{ng}}}",
                (2 * gsd + g_ * bm) / ng, "kN/m", [("g_{side}", gsd, "kN/m"), ("g", g_, "kN/m²"), ("b_m", bm, "m"), ("n_g", ng, "–")], expect=(MG, "g_d"))
    D = inp.girder_depth
    gr_ = b.step("Weight of the girder rib", "The part of the girder below the slab.", "g_r", r"b_w (D - t) \gamma_c", rf"{num(bw)} \times ({num(D)} - {num(t)}) \times {num(gc)}", bw * (D - t) * gc, "kN/m",
                 [("b_w", bw, "m"), ("D", D, "m"), ("t", t, "m"), (r"\gamma_c", gc, "kN/m³")], expect=(MG, "g_r"))
    w = b.step("Total dead load on one girder", "Deck plus rib.", "w", r"g_d + g_r", rf"{num(gd)} + {num(gr_)}", gd + gr_, "kN/m", [("g_d", gd, "kN/m"), ("g_r", gr_, "kN/m")], expect=(MG, "w"))
    Dc, bc = inp.cross_girder_depth, inp.cross_girder_width
    Pc = b.step("Load from each cross girder", "Each cross girder rests on the main girders and pushes on them at one point.", "P_{cg}", r"b_{cg} (D_{cg} - t) \gamma_c B",
                rf"{num(bc)} \times ({num(Dc)} - {num(t)}) \times {num(gc)} \times {num(B)}", bc * (Dc - t) * gc * B, "kN", [("b_{cg}", bc, "m"), ("D_{cg}", Dc, "m"), ("t", t, "m"), (r"\gamma_c", gc, "kN/m³"), ("B", B, "m")], expect=(MG, "P_{cg}"))
    pos = g["cg_positions"]
    Ka = b.step("Effect of the cross girder positions", "A point load near mid-span bends the girder more than one near a support. Each load counts by half its distance to the nearer support.", "K_a",
                r"\sum \frac{a_i}{2}", " + ".join(rf"\frac{{{num(min(p, L - p))}}}{{2}}" for p in pos) or "0", sum(min(p, L - p) / 2 for p in pos), "m",
                [("a_i", ", ".join(num(min(p, L - p)) for p in pos), "m")], note="Cross girders stand at " + ", ".join(num(p) for p in pos) + " m from the left support. Those over the supports add no moment.")
    MD = b.step("Dead load moment", "The spread load and the point loads together, at mid-span.", "M_D", r"\frac{w L^{2}}{8} + P_{cg} K_a", rf"\frac{{{num(w)} \times {num(L)}^{{2}}}}{{8}} + {num(Pc)} \times {num(Ka)}",
                w * L * L / 8 + Pc * Ka, "kN·m", [("w", w, "kN/m"), ("L", L, "m"), ("P_{cg}", Pc, "kN"), ("K_a", Ka, "m")], expect=(MG, "M_D"))
    VD = b.step("Dead load shear", "Half of all the dead load goes to each support.", "V_D", r"\frac{w L}{2} + \frac{n_c P_{cg}}{2}", rf"\frac{{{num(w)} \times {num(L)}}}{{2}} + \frac{{{len(pos)} \times {num(Pc)}}}{{2}}",
                w * L / 2 + len(pos) * Pc / 2, "kN", [("w", w, "kN/m"), ("L", L, "m"), ("n_c", len(pos), "–"), ("P_{cg}", Pc, "kN")], expect=(MG, "V_D"))
    gwg = b.step("Surfacing part of the dead load on one girder", "The surfacing gets its own safety factor, so its share is found separately.", "g_{wc,g}",
                 r"\frac{g_{wc} (2 c_s + b_m)}{n_g}", rf"\frac{{{num(gwc)} \times (2 \times {num(cs)} + {num(bm)})}}{{{ng}}}", gwc * (2 * cs + bm) / ng, "kN/m",
                 [("g_{wc}", gwc, "kN/m²"), ("c_s", cs, "m"), ("b_m", bm, "m"), ("n_g", ng, "–")], expect=(MG, "g_{wc,g}"))
    MDw = b.step("Part of the dead load moment from the surfacing", "", "M_{D,wc}", r"\frac{g_{wc,g} L^{2}}{8}", rf"\frac{{{num(gwg)} \times {num(L)}^{{2}}}}{{8}}",
                 gwg * L * L / 8, "kN·m", [("g_{wc,g}", gwg, "kN/m"), ("L", L, "m")], expect=(MG, "M_{D,wc}"))
    VDw = b.step("Part of the dead load shear from the surfacing", "", "V_{D,wc}", r"\frac{g_{wc,g} L}{2}", rf"\frac{{{num(gwg)} \times {num(L)}}}{{2}}",
                 gwg * L / 2, "kN", [("g_{wc,g}", gwg, "kN/m"), ("L", L, "m")], expect=(MG, "V_{D,wc}"))
    b.head("Design moments and shears")
    why_u = "Safety factors from the code: 1.35 on the structure, a larger one on the surfacing, and 1.5 on the vehicle."
    MuA = ulsw("Design moment, outer girder", why_u, "M_{u,A}", "M_D", MD, "M_{D,wc}", MDw, "M_{L,A}", MA, "kN·m", (MG, "M_{u,A}"))
    MuB = ulsw("Design moment, inner girder", why_u, "M_{u,B}", "M_D", MD, "M_{D,wc}", MDw, "M_{L,B}", MB, "kN·m", (MG, "M_{u,B}"))
    VuA = ulsw("Design shear, outer girder", why_u, "V_{u,A}", "V_D", VD, "V_{D,wc}", VDw, "V_{L,A}", VLA, "kN", (MG, "V_{u,A}"))
    VuB = ulsw("Design shear, inner girder", why_u, "V_{u,B}", "V_D", VD, "V_{D,wc}", VDw, "V_{L,B}", VLB, "kN", (MG, "V_{u,B}"))
    outer = MuA >= MuB
    msym, Mg = ("M_{u,A}", MuA) if outer else ("M_{u,B}", MuB)
    vsym, Vg = ("V_{u,A}", VuA) if VuA >= VuB else ("V_{u,B}", VuB)
    b.head("Bending steel in the girder")
    dg = b.step("Effective depth", "The bars are in several rows, so the depth is taken to the centre of the group.", "d", r"D - c_e", rf"{num(D * 1000)} - {num(inp.girder_eff_cover_mm)}", D * 1000 - inp.girder_eff_cover_mm, "mm",
                [("D", D * 1000, "mm"), ("c_e", inp.girder_eff_cover_mm, "mm")], expect=(MG, "d"))
    bi, bo = (B - bw) / 2 * 1000, (inp.overhang - bw / 2) * 1000
    f = lambda x: min(0.2 * x + 100 * L, 200 * L, x)
    f1, f2 = f(bi), f(bo if outer else bi)
    bf = b.step("Effective flange width", "The slab on each side acts as the top of the T-beam. The code limits how far out it can be counted.", "b_f", r"b_w + b_{f1} + b_{f2}",
                rf"{num(bw * 1000)} + {num(f1)} + {num(f2)}", bw * 1000 + f1 + f2, "mm", [("b_w", bw * 1000, "mm"), ("b_{f1}", f1, "mm"), ("b_{f2}", f2, "mm")], CL.ref("flange"),
                f"Each side counts the least of 0.2 bᵢ + 0.1 L, 0.2 L and bᵢ, where bᵢ is the slab width available on that side: {num(bi)} mm and {num(bo if outer else bi)} mm.", (MG, "b_{eff}"))
    Df_ = t * 1000
    if not g["flanged"]:
        xu = b.step("Depth of the compression zone", "This tells us whether the compression stays inside the slab. If it does, the T-beam can be designed like a simple rectangular beam.", "x_u",
                    rf"\frac{{d - \sqrt{{d^{{2}} - \frac{{4.667 {msym}}}{{f_{{ck}} b_f}}}}}}{{0.84}}", rf"\frac{{{num(dg)} - \sqrt{{{num(dg)}^{{2}} - \frac{{4.667 \times {num(Mg)} \times 10^{{6}}}}{{{num(fck)} \times {num(bf)}}}}}}}{{0.84}}",
                    (dg - math.sqrt(dg * dg - 4 * .42 / .36 * Mg * 1e6 / (fck * bf))) / .84, "mm", [("d", dg, "mm"), (msym, Mg, "kN·m"), ("f_{ck}", fck, "N/mm²"), ("b_f", bf, "mm")],
                    "Mu = 0.36 fck bf xu (d − 0.42 xu), solved for xu", expect=(MG, "x_u"))
        b.check("Is the compression zone inside the slab?", "x_u", xu, "t", Df_, "mm", "Yes, so the rectangular beam formula is valid.", "No.")
        A = _steel(b, "governing girder", "A_{st}", msym, Mg, "b_f", bf, "d", dg, fck, fy, (MG, "A_{st}"), "")
    else:
        xu = g["xu"]
        yf = Df_ if Df_ / dg <= 0.2 else min(0.15 * xu + 0.65 * Df_, Df_)
        b.check("Is the compression zone inside the slab?", "x_u", Df_ + 1, "t", Df_, "mm", "", "No: the compression reaches into the rib, so the flanged beam formula is used.", ok=True)
        b.parts[-1].items[-1].update(text="No: the moment is too large for the slab alone, so the compression reaches into the rib. The flanged beam formula is used.", info=True)
        b.step("Depth of the compression zone (in the rib)", "The slab parts of the flange carry 0.45 fck over a depth y_f; the rib carries the usual stress block. "
               "The depth is found so that the two together resist the design moment.", "x_u",
               rf"{msym} = 0.36 f_{{ck}} b_w x_u (d - 0.42 x_u) + 0.45 f_{{ck}} (b_f - b_w) y_f \left(d - \frac{{y_f}}{{2}}\right)",
               rf"\text{{solved for }} x_u, y_f = {num(yf)} \text{{ mm}}", xu, "mm",
               [(msym, Mg, "kN·m"), ("f_{ck}", fck, "N/mm²"), ("b_w", bw * 1000, "mm"), ("b_f", bf, "mm"), ("y_f", yf, "mm"), ("d", dg, "mm")], CL.ref("flanged"), expect=(MG, "x_u"))
        xm = irc.xu_max_ratio(fy) * dg
        b.check("Is the compression zone within the limit?", "x_u", xu, "x_{u,max}", xm, "mm", "Yes, so the steel yields before the concrete crushes.", "No: the girder is over-reinforced.")
        A = b.step("Steel needed for bending, governing girder", "The pull in the steel must balance the push in the flange and the rib.", "A_{st}",
                   r"\frac{0.36 f_{ck} b_w x_u + 0.45 f_{ck} (b_f - b_w) y_f}{0.87 f_y}",
                   rf"\frac{{0.36 \times {num(fck)} \times {num(bw * 1000)} \times {num(xu)} + 0.45 \times {num(fck)} \times ({num(bf)} - {num(bw * 1000)}) \times {num(yf)}}}{{0.87 \times {num(fy)}}}",
                   (0.36 * fck * bw * 1000 * xu + 0.45 * fck * (bf - bw * 1000) * yf) / (0.87 * fy), "mm²",
                   [("f_{ck}", fck, "N/mm²"), ("b_w", bw * 1000, "mm"), ("x_u", xu, "mm"), ("b_f", bf, "mm"), ("y_f", yf, "mm"), ("f_y", fy, "N/mm²")], CL.ref("flanged"))
    Areq = _min_steel(b, "b_w", bw * 1000, "d", dg, fck, fy, A, (MG, "A_{st}"), "")
    pg = inp.girder_bar_mm
    abg = b.step("Area of one bar", "Used to count the bars.", "A_b", r"\frac{\pi \phi^{2}}{4}", rf"\frac{{\pi \times {num(pg)}^{{2}}}}{{4}}", bar_area(pg), "mm²", [(r"\phi", pg, "mm")])
    nb = b.step("Number of bars", "Rounded up to a whole bar.", "n", r"\frac{A_{st}}{A_b}", rf"\frac{{{num(Areq)}}}{{{num(abg)}}} = {num(Areq / abg)}", math.ceil(Areq / abg), "bars", [("A_{st}", Areq, "mm²"), ("A_b", abg, "mm²")],
                note=f"Placed in {g['rows']} rows, up to {g['per_row']} bars in a row.", expect=(MG, "n"))
    Asg = b.step("Steel provided", "The bars actually placed in every girder.", "A_{s}", r"n A_b", rf"{nb} \times {num(abg)}", nb * abg, "mm²", [("n", nb, "bars"), ("A_b", abg, "mm²")], expect=g["As_prov"])
    b.check("Is there enough bending steel?", "A_{st}", Areq, "A_{s}", Asg, "mm²", "The steel provided is enough.", "Not enough steel.")
    hg = g["gap"]
    ca = b.step("Actual centre of the bar group", "We assumed this distance earlier, so now we check it.", "c_a", r"c + \phi_v + \frac{\phi}{2} + \frac{(n_r - 1)(\phi + h_g)}{2}",
                rf"{num(inp.girder_clear_cover_mm)} + {num(inp.stirrup_bar_mm)} + \frac{{{num(pg)}}}{{2}} + \frac{{({g['rows']} - 1) \times ({num(pg)} + {num(hg)})}}{{2}}",
                inp.girder_clear_cover_mm + inp.stirrup_bar_mm + pg / 2 + (g["rows"] - 1) * (pg + hg) / 2, "mm",
                [("c", inp.girder_clear_cover_mm, "mm"), (r"\phi_v", inp.stirrup_bar_mm, "mm"), (r"\phi", pg, "mm"), ("n_r", g["rows"], "–"), ("h_g", hg, "mm")], expect=(MG, "c_{eff}"))
    b.check("Was the assumed distance safe?", "c_a", ca, "c_e", inp.girder_eff_cover_mm, "mm", "Yes. The real depth is at least what we assumed.", "No. The effective depth must be reduced.")
    b.check("Is the steel within the code maximum?", "A_{s}", Asg, "A_{s,max}", g["As_max"], "mm²", f"Yes ({CL.ref('as_max')}).", "No. Use a deeper or wider girder.")
    b.head("Girder in service: stress, cracks, fatigue and deflection")
    ae_ = inp.Es_gpa / inp.Ec_gpa
    Mg_l = MA if outer else MB
    Mqp = b.step("Dead load moment in service", "No safety factors in service; the surfacing keeps the code's factor of " + num(gss) + ".", "M_{qp,g}",
                 rf"M_D + ({num(gss)} - 1) M_{{D,wc}}", rf"{num(MD)} + ({num(gss)} - 1) \times {num(MDw)}", MD + (gss - 1) * MDw, "kN·m",
                 [("M_D", MD, "kN·m"), ("M_{D,wc}", MDw, "kN·m")], CL.ref("sls"))
    xe_ = b.step("Neutral axis of the cracked section", "In service the concrete below the neutral axis is cracked; the steel, counted α_e times, balances the concrete above.", "x_e",
                 r"\text{from } \sum A y = 0 \text{ for the T-section}", rf"\alpha_e = {num(ae_)}", log.get("x_e", MG), "mm", [(r"\alpha_e", ae_, "–")], "", expect=(MG, "x_e"))
    sr = b.step("Steel stress with the vehicles", "The rare combination: dead load plus vehicles, no safety factors.", r"\sigma_{s,g}",
                r"\alpha_e \frac{(M_{qp,g} + M_L)(d - x_e)}{I_{cr}}", rf"\alpha_e \frac{{({num(Mqp)} + {num(Mg_l)}) (d - x_e)}}{{I_{{cr}}}}", g["sigma_rare"], "N/mm²",
                [("M_{qp,g}", Mqp, "kN·m"), ("M_L", Mg_l, "kN·m")], CL.ref("sls_use"), expect=(MG, r"\sigma_{s,g}"))
    b.check("Is the steel stress acceptable?", r"\sigma_{s,g}", sr, "0.8 f_y", 0.8 * fy, "N/mm²", f"Yes ({CL.ref('steel_stress')}).", "No. Add steel or deepen the girder.")
    sq = b.step("Steel stress under the long-lasting load", "Crack width is checked with no vehicle (quasi-permanent combination).", r"\sigma_{s,qp,g}",
                r"\alpha_e \frac{M_{qp,g} (d - x_e)}{I_{cr}}", r"\text{as above}", g["sigma_qp"], "N/mm²", [("M_{qp,g}", Mqp, "kN·m")], CL.ref("sls_use"), expect=(MG, r"\sigma_{s,qp,g}"))
    b.check("Are the bars small enough to keep cracks within 0.3 mm?", r"\phi", pg, r"\phi_{max}", g["phi_max"], "mm", "Yes (IRC 112:2020 Table 12.2).", "No. Use smaller bars.")
    b.check("Are the bars close enough to keep cracks within 0.3 mm?", "s", g["pitch"], "s_{limit}", g["s_crack"], "mm", "Yes (IRC 112:2020 Table 12.3).", "No. Put the bars closer together.")
    b.check("Is a fatigue check needed?", r"\sigma_{s,g}", sr, "300", 300.0, "N/mm²", f"No: the stress is below 300 MPa ({CL.ref('fatigue')}).",
            "Yes: the stress is 300 MPa or more, so a fatigue verification is needed. This tool does not do it.", ok=sr < 300)
    dl = b.step("Live load deflection of the outer girder", "Vehicles at their worst position, frequent combination (0.75 of the live load), with 0.7 of the uncracked stiffness as the code allows.",
                r"\delta_{LL}", r"0.75 \sum (1+I) P_k \frac{a_k(3L^2 - 4a_k^2)}{48 E_c I_{eff}} R_A", rf"I_{{eff}} = {num(log.get('I_{eff}', MG))} \text{{ m}}^4, E_c = {num(inp.Ec_gpa)} \text{{ GPa}}",
                g["deflection"], "mm", [("E_c", inp.Ec_gpa, "GPa")], CL.ref("frequent") + "; " + CL.ref("deflection"), expect=(MG, r"\delta_{LL}"))
    b.check("Is the deflection within span/800?", r"\delta_{LL}", dl, "L/800", g["deflection_limit"], "mm", "Yes.", "No. Deepen the girder.")
    b.head("Shear in the girder")
    VRg = _shear_vrdc(b, "b_w", bw * 1000, dg, Asg, fck, (MG, "V_{Rd,c}"), "")
    b.check("Can the concrete carry the shear alone?", vsym, Vg, "V_{Rd,c}", VRg, "kN", "Yes. Only minimum links would be needed, but the links below are still sized for the full shear.",
            "No, as expected for a girder. Links are needed, and they are designed next.", ok=True if Vg > VRg else None)
    if Vg > VRg:
        b.parts[-1].items[-1].update(text="No, which is normal for a girder. Links are needed, and they are designed next.", info=True)
    svg = _links(b, vsym, Vg, bw * 1000, dg, fck, fy, inp.stirrup_legs, inp.stirrup_bar_mm,
                 *([(MG, r"\cot\theta"), (MG, "s_{req}"), (MG, "s_v")] if g["s_links"] == g["s_links"] else [None] * 3))

    # =================================================== cross girders ====
    b.part("D", "Cross girders", "Cross girders are the short beams that tie the main girders together, so that they share the load. An intermediate cross girder is designed here, "
           "with each vehicle placed where it gives the largest moment or shear.")
    b.head("Dead load")
    gsl = b.step("Slab load on a cross girder", "A triangle of slab on each side rests on the cross girder. The two triangles are spread evenly along it.", "g_{sl}", r"\frac{2 \times \frac{1}{2} B \times \frac{B}{2} g}{B} = \frac{g B}{2}",
                 rf"\frac{{{num(g_)} \times {num(B)}}}{{2}}", g_ * B / 2, "kN/m", [("g", g_, "kN/m²"), ("B", B, "m")], expect=(CG, "g_{sl}"))
    gcg = b.step("Weight of the cross girder", "The part below the slab.", "g_{cg}", r"b_{cg} (D_{cg} - t) \gamma_c", rf"{num(bc)} \times ({num(Dc)} - {num(t)}) \times {num(gc)}", bc * (Dc - t) * gc, "kN/m",
                 [("b_{cg}", bc, "m"), ("D_{cg}", Dc, "m"), ("t", t, "m"), (r"\gamma_c", gc, "kN/m³")])
    wcg = b.step("Total dead load on the cross girder", "Slab plus own weight.", "w_{cg}", r"g_{sl} + g_{cg}", rf"{num(gsl)} + {num(gcg)}", gsl + gcg, "kN/m", [("g_{sl}", gsl, "kN/m"), ("g_{cg}", gcg, "kN/m")], expect=(CG, "w_{cg}"))
    Lcg = (ng - 1) * B
    RD = b.step("Dead load reaction at each girder", "The cross girder is stiff, so the main girders share its load equally.", "R_D", r"\frac{w_{cg} L_{cg}}{n_g}", rf"\frac{{{num(wcg)} \times {num(Lcg)}}}{{{ng}}}", wcg * Lcg / ng, "kN",
                [("w_{cg}", wcg, "kN/m"), ("L_{cg}", Lcg, "m"), ("n_g", ng, "–")], expect=(CG, "R_D"))
    fw = b.step("Share of the dead load that is surfacing", "Needed because the surfacing has its own safety factor.", "f_{wc}", r"\frac{g_{wc} B / 2}{w_{cg}}",
                rf"\frac{{{num(gwc)} \times {num(B)} / 2}}{{{num(wcg)}}}", gwc * B / 2 / wcg, "", [("g_{wc}", gwc, "kN/m²"), ("B", B, "m"), ("w_{cg}", wcg, "kN/m")], expect=(CG, "f_{wc}"))
    b.head("Vehicle load")
    Lci = c["L_imp"]
    b.step("Span used for the impact factor", "The code takes the span of the member itself: here " +
           ("the length of the cross girder." if inp.cross_girder_impact_own_span else "the bridge span, as the textbook does."),
           "L_{imp}", "L_{cg}" if inp.cross_girder_impact_own_span else "L", num(Lci), Lci, "m", [], CL.ref("impact_span"), expect=(CG, "L_{imp}"))
    for cs_ in c["cases"]:
        c_ = cs_["combo"]
        b.step(f"Vehicle moment: {c_.name}", "The axles are placed over the cross girder to give it the most load (the panels on each side are taken as simply supported). "
               "The cross girder is stiff, so the main girders under it share the load by Courbon's formula. The vehicles are moved across in 50 mm steps.",
               "M_{L,c}", r"\max_z \left[\sum_{x_i<z} R_i (z - x_i) - \sum_{y_k<z} Q_k (z - y_k)\right]",
               r"\text{see the note}",
               cs_["M"], "kN·m", [], "Courbon's method", "Q is the load of one wheel or track line on the cross girder, including impact: " +
               "; ".join(f"{LL.local_vehicle(k).name} Q = {num(q / 2)} kN" for k, q in cs_["q"].items()) + ".", expect=(CG, f"M_L[{c_.name}]"))
        b.step(f"Vehicle shear: {c_.name}", "The largest shear beside a girder, from the same placements.", "V_{L,c}", r"\max |V|", r"\text{as above}",
               cs_["V"], "kN", [], expect=(CG, f"V_L[{c_.name}]"))
    gcc = c["gov"]
    if c["P"] is not None:
        gv_ = LL.VEHICLES[gcc["combo"].vehicles[0]]
        W1_, lt_ = gv_.total / 2, gv_.axles[0][2]
        P = b.step("Load from one track (governing vehicle)", "The track is centred over the cross girder. The ends of the track rest partly on the next cross girders.", "P",
                   r"W_1 \left(1 - \frac{l_t}{4 L_p}\right)", rf"{num(W1_)} \times \left(1 - \frac{{{num(lt_)}}}{{4 \times {num(Lp)}}}\right)",
                   W1_ * (1 - lt_ / (4 * Lp)), "kN", [("W_1", W1_, "kN"), ("l_t", lt_, "m"), ("L_p", Lp, "m")], expect=(CG, "P"))
    ML = b.step("Governing vehicle moment", "The largest of the combinations above.", "M_L", r"\max(M_{L,c})",
                rf"\max({', '.join(num(c_['M']) for c_ in c['cases'])})", gcc["M"], "kN·m", [], note=f"Governed by {gcc['combo'].name}.", expect=(CG, "M_L"))
    VL = b.step("Governing vehicle shear", "The largest of the combinations above.", "V_L", r"\max(V_{L,c})",
                rf"\max({', '.join(num(c_['V']) for c_ in c['cases'])})", c["gov_V"]["V"], "kN", [], expect=(CG, "V_L"))
    z1 = c["z"] - xs[0]
    left = [x for x in xs if x < c["z"]]
    MDc = b.step("Dead load moment at the same point", f"At z = {num(z1)} m from the outer girder, where the vehicle moment is largest.", "M_D",
                 r"\sum_{x_i < z} R_D (z - x_i) - \frac{w_{cg} z^{2}}{2}",
                 " + ".join(rf"{num(RD)} \times {num(c['z'] - x)}" for x in left) + rf" - \frac{{{num(wcg)} \times {num(z1)}^{{2}}}}{{2}}",
                 sum(RD * (c["z"] - x) for x in left) - wcg * z1 ** 2 / 2, "kN·m", [("R_D", RD, "kN"), ("w_{cg}", wcg, "kN/m")], expect=(CG, "M_D"))
    b.head("Design moment, shear and steel")
    Muc = ulsw("Design moment", why_u, "M_u", "M_D", MDc, r"f_{wc} M_D", fw * MDc, "M_L", ML, "kN·m", (CG, "M_u"))
    Vuc = ulsw("Design shear", why_u, "V_u", "R_D", RD, r"f_{wc} R_D", fw * RD, "V_L", VL, "kN", (CG, "V_u"))
    dc = b.step("Effective depth", "The centre of the bars is taken 75 mm from the face.", "d", r"D_{cg} - 75", rf"{num(Dc * 1000)} - 75", Dc * 1000 - 75, "mm", [("D_{cg}", Dc * 1000, "mm")])
    A = _steel(b, "cross girder", "A_{st}", "M_u", Muc, "b_{cg}", bc * 1000, "d", dc, fck, fy, (CG, "A_{st}"), "")
    Areq = _min_steel(b, "b_{cg}", bc * 1000, "d", dc, fck, fy, A, (CG, "A_{st}"), "")
    pc = inp.cross_girder_bar_mm
    abc = bar_area(pc)
    nc = b.step("Number of bars", "Rounded up, and never fewer than 2. The same bars are placed at the top and the bottom, because the bending can act either way as the vehicle moves.", "n", r"\frac{A_{st}}{A_b} \ge 2",
                rf"\frac{{{num(Areq)}}}{{{num(abc)}}} = {num(Areq / abc)}", max(2, math.ceil(Areq / abc)), "bars", [("A_{st}", Areq, "mm²"), ("A_b", abc, "mm²")], note=f"Provide {num(pc)} mm bars.", expect=(CG, "n_{cg}"))
    b.check("Is there enough bending steel?", "A_{st}", Areq, "A_{s}", nc * abc, "mm²", "The steel provided is enough.", "Not enough steel.")
    has = c["s_links"] is not None and c["s_links"] == c["s_links"]
    SYM_bw = SYM["b_w"]
    SYM["b_w"] = "Width of the beam rib (here the cross girder)"
    try:
        svc = _links(b, "V_u", Vuc, bc * 1000, dc, fck, fy, 2, inp.stirrup_bar_mm, None, None, (CG, "s_{v,cg}") if has else None)
    finally:
        SYM["b_w"] = SYM_bw
    b.used["b_w"] = "Width of the rib of a girder or cross girder"

    # ======================================================== grillage ====
    b.part("E", "Independent check of the load sharing", "Courbon's method is a simple hand rule. To check it, the program also models the deck as a grid of connected beams (a grillage) and solves it. "
           "This is done by computer, so only the result is shown.")
    etaG = b.step("Outer girder share from the grillage", "The same vehicle in the same position, at mid-span.", r"\eta_G", r"\text{grillage analysis}", r"\text{grillage analysis}", gr["share"][0], "", [], expect=("Grillage check", r"\eta_{A,grill}"))
    RAa = g["fac_out"]
    er = b.step("Courbon compared with the grillage", "Class AA tracked beside the crash barrier in both methods. Above 1 means the hand method gives the outer girder more load than the grillage, "
                "so the design is on the safe side.", r"\eta_r", r"\frac{R_{A,AA}}{\eta_G}",
                rf"\frac{{{num(RAa)}}}{{{num(etaG)}}}", RAa / etaG, "", [("R_{A,AA}", RAa, "–"), (r"\eta_G", etaG, "–")])
    b.check("Is Courbon on the safe side for the outer girder?", "1", 1.0, r"\eta_r", er, "", "Yes. Courbon gives the higher load.", "No. Design the outer girder with the grillage share instead.")

    # ======================================================= detailing ====
    DT = "Detailing"
    dtl = res["detailing"]
    b.part("F", "Reinforcement detailing", "How the bars are anchored, lapped, stopped and spaced, so that the steel designed above can actually work. "
           "Rules from IRC 112:2020 Sections 15 and 16; bar masses from IS 1786; bar shapes and cutting lengths from IS 2502.")
    b.head("Anchorage and lap lengths")
    kf = b.step("Anchorage factor", "How many bar diameters of straight bar are needed to transfer the bar's full design force into the concrete, "
                f"with the design bond stress f_bd = {num(DTL.fbd(fck))} N/mm² for M{fck:.0f}.", "k", r"\frac{f_{yd}}{4 f_{bd}}", r"\text{read from IRC 112 Table 15.4}",
                DTL.k_factor(fck, fy), "", [("f_{yd}", fy / 1.15, "N/mm²"), ("f_{bd}", DTL.fbd(fck), "N/mm²")], CL.ref("bond"), expect=(DT, "k"))
    for nm_, a_ in dtl["anc"].items():
        fac = 1 if a_["fav"] else 1.43
        b.step(f"Anchorage length: {nm_.lower()}", ("Good bond (bar low in the pour)." if a_["fav"] else "Poorer bond near the top of a deep pour, so the length is 1.43 times longer.")
               + " Straight bar, steel fully used (conservative).", "l_{b,net}", r"\eta k \phi \ge \max(0.3 l_b, 10\phi, 100)",
               rf"{num(fac)} \times {num(kf)} \times {num(a_['d'])}", a_["lbnet"], "mm", [(r"\eta", fac, "–"), ("k", kf, "–"), (r"\phi", a_["d"], "mm")],
               CL.ref("anchorage"), expect=(DT, f"l_{{b,net}}[{nm_}]"))
        b.step(f"Lap length: {nm_.lower()}", "Laps are staggered so that not more than half the bars are lapped at one section; α₁ = 1.4.", "l_s",
               r"\alpha_1 l_{b,net} \ge \max(0.3\alpha_1 l_b, 15\phi, 200)", rf"{num(a_.get('a1', 1.4))} \times {num(a_['lbnet'])}", a_["ls"], "mm",
               [(r"\alpha_1", a_.get("a1", 1.4), "–"), ("l_{b,net}", a_["lbnet"], "mm")], CL.ref("laps"), expect=(DT, f"l_s[{nm_}]"))
    b.head("Spacing of bars and links")
    for c_ in res["detailing"]["checks"]:
        if c_["Check"].startswith(("Clear gap", "Bar size", "Clear distance", "Transverse spacing", "Link spacing (")):
            b.check(c_["Check"], rf"\text{{{c_['labels'][0]}}}", c_["demand"], rf"\text{{{c_['labels'][1]}}}", c_["capacity"], c_["unit"], f"Yes ({c_['ref']}).", "No.",
                    ok=c_["ok"])
    b.head("Stopping the girder bars (curtailment)")
    al_ = b.step("Shift of the moment diagram", "Diagonal cracks make the bottom steel carry more force than the bending moment alone suggests, "
                 "so the moment diagram is moved towards the support by a_l before the bars are stopped.", "a_l", r"\frac{z \cot\theta}{2}",
                 rf"\frac{{0.9 \times {num(g['d'])} \times {num(g['cot'] if g['cot'] == g['cot'] else 1)}}}{{2}}", log.get("a_l", DT), "mm",
                 [("z", 0.9 * g["d"], "mm"), (r"\cot\theta", g["cot"] if g["cot"] == g["cot"] else 1, "–")], CL.ref("curtailment"), expect=(DT, "a_l"))
    la_ = b.step("Extra length beyond the point where a bar is no longer needed", "", r"l_\alpha", r"\max(d, l_{b,net})",
                 rf"\max({num(g['d'])}, {num(dtl['anc']['Girder bottom bars']['lbnet'])})", log.get(r"l_\alpha", DT), "mm", [("d", g["d"], "mm")],
                 CL.ref("curtailment"), expect=(DT, r"l_\alpha"))
    for st_ in dtl["stages"]:
        b.step(f"Row {st_['row']}: where its {st_['bars']} bars can stop", f"The remaining {st_['remaining']} bars can carry the moment from the support up to x_t "
               "(moment diagram taken as a parabola). The row then continues a_l + l_α further towards the support.", "x_c",
               r"x_t - a_l - l_\alpha", rf"{num(st_['x_t'])} - {num(al_)} - {num(la_)}", st_["x_cut"], "mm", [("x_t", st_["x_t"], "mm")], CL.ref("curtailment"),
               "Less than 500 mm from the bearing, so the row is run to the support." if st_["to_support"] else
               f"The bars are {num(st_['length'] / 1000)} m long, centred on the span.", expect=(DT, f"x_c[{st_['row']}]"))
    e_ = dtl["end"]
    b.head("Anchorage at the end support")
    b.step("Force to be anchored at the bearing", "The bottom bars must hold a tie force at the support, from the shear and the shift a_l.", "F_s",
           r"V_{Ed} \frac{a_l}{d}", rf"{num(max(g['Vu_out'], g['Vu_in']))} \times \frac{{{num(al_)}}}{{{num(g['d'])}}}", e_["Fs"], "kN",
           [("V_{Ed}", max(g["Vu_out"], g["Vu_in"]), "kN"), ("a_l", al_, "mm"), ("d", g["d"], "mm")], CL.ref("end_support"), expect=(DT, "F_s"))
    b.step("Anchorage needed beyond the bearing face", "Two-thirds of the anchorage length for the force F_s, measured from the line of contact with the bearing.", "l_{req}",
           r"\frac{2}{3} l_{b,net}", rf"\frac{{2}}{{3}} \times {num(e_['req'] * 1.5)}", e_["req"], "mm", [], CL.ref("end_support"), expect=(DT, "l_{req}"))
    b.step("Straight length available", "From the bearing face to the end of the girder, less the end cover.", "l_{av}", r"e_g + \frac{b_{brg}}{2} - c_{end}",
           rf"{num(inp.girder_end_projection * 1000)} + {num(inp.bearing_length * 500)} - 50", e_["avail"], "mm",
           [("e_g", inp.girder_end_projection * 1000, "mm"), ("b_{brg}", inp.bearing_length * 1000, "mm")], expect=(DT, "l_{av}"))
    if e_["bend"]:
        b.step("Bars bent up at the girder end", "The straight length is too short, so the bars are bent up 90°; a bend counts 0.7 of the straight length.", "l_{leg}",
               r"0.7 l_{req} - l_{av} + B", r"\text{with the IS 2502 bend allowance}", e_["leg"], "mm", [], CL.ref("anchorage"), expect=(DT, "l_{leg}"))
    for c_ in res["detailing"]["checks"]:
        if c_["Check"].startswith(("Bars carried", "Anchorage at the end", "Link spacing over laps")):
            b.check(c_["Check"], rf"\text{{{c_['labels'][0]}}}", c_["demand"], rf"\text{{{c_['labels'][1]}}}", c_["capacity"], c_["unit"], f"Yes ({c_['ref']}).", "No.", ok=c_["ok"])
    sd_ = dtl["side"]
    if sd_["needed"]:
        b.head("Side-face steel in the girder web")
        b.step("Side-face steel needed on each face", "Girders deeper than 1 m need bars along the web faces to control cracking there.", "A_{s,sur}",
               r"0.01 c h_w", rf"0.01 \times {num(inp.girder_clear_cover_mm)} \times {num(sd_['h'])}", log.get("A_{s,sur}", DT), "mm²",
               [("c", inp.girder_clear_cover_mm, "mm"), ("h_w", sd_["h"], "mm")], CL.ref("surface"), f"Provide {sd_['n']} bars of {sd_['dia']} mm on each face.",
               expect=(DT, "A_{s,sur}"))
        for c_ in res["detailing"]["checks"]:
            if c_["Check"].startswith("Side-face"):
                b.check(c_["Check"], rf"\text{{{c_['labels'][0]}}}", c_["demand"], rf"\text{{{c_['labels'][1]}}}", c_["capacity"], c_["unit"], f"Yes ({c_['ref']}).", "No.", ok=c_["ok"])
    b.head("Deck slab")
    for c_ in res["detailing"]["checks"]:
        if c_["Element"] == "Deck slab" and not c_["Check"].startswith("Clear gap"):
            b.check(c_["Check"], rf"\text{{{c_['labels'][0]}}}", c_["demand"], rf"\text{{{c_['labels'][1]}}}", c_["capacity"], c_["unit"], f"Yes ({c_['ref']}).", "No.", ok=c_["ok"])
    b.step("Total reinforcement", f"From the bar bending schedule ({num(dtl['kg_per_m2'])} kg per m² of deck).", "W_s", r"\sum n L m", r"\text{bar bending schedule}",
           dtl["total_kg"] / 1000, "t", [], CL.ref("bar_mass") + "; " + CL.ref("bar_shapes"), expect=(DT, "W_s"))

    checks = [(p.title, i["title"], i["ok"], i["text"]) for p in b.parts for i in p.items if i["kind"] == "check" and not i.get("info")]
    summary = [
        ("Deck slab", f"{num(ph)} mm bars at {num(s['spacing'])} mm (across), {s['long_bar']} mm bars at {num(s['long_spacing'])} mm (along)", f"Mu = {num(Mu)} kN·m/m, Vu = {num(Vu)} kN/m"),
        ("Cantilever slab", (f"{num(ph)} mm top bars at {num(cant['spacing'])} mm over the outer girder, {num(cant['spacing_int'])} mm over the inner girders"
                             if cant["ok_depth"] else "root too thin: increase the cantilever root thickness"), f"Mu = {num(Muk)} kN·m/m, governed by {cant['gov']}"),
        *([("Crash barriers", f"{br['dia']} mm main bars, {br['dia_o']} mm outer bars and {br['dia_f']} mm foot bars at {num(br['s'])} mm; 10 mm bars along", f"100 kN push at the top (P-1), M = {num(max(q['M'] for q in br['secs']))} kN·m/m")] if br else []),
        ("Main girders", f"{nb} bars of {num(pg)} mm in {g['rows']} rows; " + (f"{num(inp.stirrup_bar_mm)} mm {inp.stirrup_legs}-legged links at {num(svg)} mm" if svg else "links: section too small"), f"Mu = {num(Mg)} kN·m, Vu = {num(Vg)} kN"),
        ("Cross girders", f"{nc} bars of {num(pc)} mm top and bottom; " + (f"{num(inp.stirrup_bar_mm)} mm 2-legged links at {num(svc)} mm" if svc else "links: section too small"), f"Mu = {num(Muc)} kN·m, Vu = {num(Vuc)} kN"),
    ]
    data = [
        ("Span, c/c of bearings", f"{num(L)} m"), ("Carriageway width", f"{num(inp.carriageway)} m"), ("Overall deck width", f"{num(inp.overall_width)} m"),
        ("Main girders", f"{ng} at {num(B)} m c/c, {num(bw * 1000)} mm wide, {num(D * 1000)} mm deep"),
        ("Cross girders", f"at {num(Lp)} m c/c, {num(bc * 1000)} mm wide, {num(Dc * 1000)} mm deep"),
        ("Deck slab / wearing coat", f"{num(t * 1000)} mm / {num(wc * 1000)} mm"), (("Crash barrier", f"RCC, normal containment (P-1), IRC 5:2024 Fig. 2; 450 mm wide, 1100 mm above the road, M{BR.FCK:.0f}") if br else ("Kerb", f"{num(inp.edge_width * 1000)} mm wide, {num(inp.edge_height * 1000)} mm high")),
        ("Concrete / steel", f"M{fck:.0f} / Fe {fy:.0f}"), ("Unit weights", f"concrete {num(gc)} kN/m³, wearing coat {num(inp.gamma_wc)} kN/m³"),
        ("Live load", ", ".join(LL.VEHICLES[k].name for k in inp.vehicles) + (", Class A" if inp.class_a else "") + " (IRC 6:2017)"),
        ("Cantilever slab", f"{num(inp.cantilever_root_thickness * 1000)} mm at the girder, {num(t * 1000)} mm at the edge"),
        ("Clear cover", f"slab {num(inp.slab_cover_mm)} mm, girders {num(inp.girder_clear_cover_mm)} mm"),
    ]
    limits = [
        "The crash barrier is for normal containment (P-1). Bridges over railways, on sharp curves (radius under 100 m) and complex interchanges need the high containment barrier P-2 (IRC 5:2024 Cl. 109.6.1), which is not covered.",
        "Footpaths, Class B and Special Vehicle (SV) loading, and the congestion factor (IRC 6 Cl. 204.4) are not included.",
        "Girders are not designed with compression steel; a girder that needs it is reported as too shallow.",
        "A fatigue verification is not carried out; the tool only checks whether one is needed (IRC 112 Cl. 5.3.2.5).",
        "Bearings, substructure, foundations, wind, earthquake, temperature, shrinkage and creep are not checked.",
        "Deflection uses 0.7 of the uncracked stiffness, as IRC 112 Cl. 12.4.2 allows; long-term deflection is not computed.",
        "Detailing gives anchorage, laps, curtailment, spacing, the bar bending schedule and the shop drawings, which need checking and signing by a bridge engineer before use. "
        "Bearing-zone and end-diaphragm steel are not included in the schedule.",
    ]
    verify = [(i["no"], i["title"], i["ref"] or "–") for p in b.parts for i in p.steps if i["verify"]]
    return {"name": inp.name, "parts": b.parts, "mismatch": b.mismatch, "symbols": sorted(b.used.items(), key=lambda kv: (re.sub(r"[\\{}_,]", "", kv[0]).lower(), kv[0])),
            "summary": summary, "checks": checks, "data": data, "limits": limits, "verify": verify,
            "warnings": [x for x in log.warnings if "changed from" in x or "raised from" in x], "inp": inp, "res": res,
            "forces": {
                "A": [("Bending, short span", "kN·m/m", MBD, MBL, Mu), ("Bending, long span", "kN·m/m", MLD, MLL, MuL), ("Shear at girder face", "kN/m", VBD, VBL, Vu)],
                "B": [("Bending at girder face (hogging)", "kN·m/m", MDk, MLk, Muk), ("Shear at girder face", "kN/m", VDk, VLk, Vuk)],
                "C": [("Bending, outer girder A", "kN·m", MD, MA, MuA), ("Bending, inner girder B", "kN·m", MD, MB, MuB),
                      ("Shear, outer girder A", "kN", VD, VLA, VuA), ("Shear, inner girder B", "kN", VD, VLB, VuB)],
                "D": [("Bending", "kN·m", MDc, ML, Muc), ("Shear", "kN", RD, VL, Vuc)]},
            "materials": [
                ("Concrete grade", "", f"M{fck:.0f}", ""),
                ("Characteristic compressive strength", "f_{ck}", f"{num(fck)} N/mm²", CL.ref("table_6_5")),
                ("Mean tensile strength", "f_{ctm}", f"{num(irc.fctm(fck))} N/mm²", CL.ref("table_6_5")),
                ("Design compressive strength", "f_{cd}", f"{num(0.67 * fck / 1.5)} N/mm²", CL.ref("fcd")),
                ("Modulus of elasticity of concrete", "E_c", f"{num(inp.Ec_gpa)} GPa", CL.ref("table_6_5")),
                ("Steel grade", "", f"Fe {fy:.0f}", "IS 1786"),
                ("Yield strength of steel", "f_y", f"{num(fy)} N/mm²", "IS 1786"),
                ("Design strength of steel", "f_{yd}", f"{num(0.87 * fy)} N/mm²", CL.ref("steel") + " (γs = 1.15)"),
                ("Modulus of elasticity of steel", "E_s", f"{num(inp.Es_gpa)} GPa", CL.ref("steel")),
                ("Unit weight of concrete", r"\gamma_c", f"{num(gc)} kN/m³", CL.ref("unit_weights") + ("" if gc >= 25 else " (textbook value; the code gives 25)")),
                ("Unit weight of wearing coat", r"\gamma_{wc}", f"{num(inp.gamma_wc)} kN/m³", CL.ref("unit_weights")),
                ("Poisson's ratio of concrete", r"\mu", num(mu), CL.ref("poisson") + ("" if mu == 0.2 else " (textbook value; the code allows 0.2)"))],
            "loads": [
                ("Dead load", "Self weight of slab, girders, cross girders and crash barriers, from the unit weights", CL.ref("unit_weights")),
                ("Superimposed dead load", f"Wearing coat {num(wc * 1000)} mm; {inp.edge_name} {num(inp.edge_weight)} kN/m per side", CL.ref("unit_weights")),
                *[(LL.VEHICLES[k].name, vehicle_summary(LL.VEHICLES[k]), LL.VEHICLES[k].ref) for k in inp.vehicles],
                *([("Class A", vehicle_summary(LL.VEHICLES["A"]), LL.VEHICLES["A"].ref)] if inp.class_a else []),
                ("Lane combinations", "Carriageway under 9.6 m: one Class AA / 70R, or two lanes of Class A. 9.6 m to 13.1 m: one Class AA / 70R with one lane of Class A, "
                 "or three lanes of Class A, with 10% off the girder effects for three lanes (but not below the two-lane case).", CL.ref("ll_combos")),
                ("Impact", "Tracked: 25% up to 5 m, falling to 10% at 9 m, 10% beyond. Wheeled Class AA / 70R: 25% up to 12 m, then 4.5/(6+L). Class A: 4.5/(6+L). "
                 "Slab, cantilever and cross girder use their own span.", CL.ref("impact_aa") + ", 208.2; Cl. 208.5")],
            "combos": [
                ("ULS, basic", f"1.35 DL + {num(gsf)} surfacing + 1.5 LL", "Strength: bending, shear", CL.ref("uls_basic") + ("" if gsf == 1.75 else " (textbook uses 1.35 on surfacing; the code gives 1.75)")),
                *([("ULS, accidental", "1.0 DL + 0.2 LL + 1.0 collision", "Vehicle hitting the crash barrier", CL.ref("accidental"))] if br else []),
                ("SLS, rare", f"1.0 DL + {num(gss)} surfacing + 1.0 LL", "Steel stress limit 0.8 f_y", CL.ref("sls") + "; Note 7"),
                ("SLS, frequent", f"1.0 DL + {num(gss)} surfacing + 0.75 LL", "Live load deflection", CL.ref("frequent")),
                ("SLS, quasi-permanent", f"1.0 DL + {num(gss)} surfacing + 0 LL", "Crack control (bar size and spacing)", CL.ref("sls") + "; Note 7")]}


# =========================================================== figures =======
def _canvas(w, h):
    from PIL import Image, ImageDraw, ImageFont
    k = 3
    im = Image.new("RGB", (w * k, h * k), "white")
    dr = ImageDraw.Draw(im)
    return im, dr, ImageFont.load_default(15 * k), k


def _finish(im, k):
    out = io.BytesIO()
    im.resize((im.width * 2 // k, im.height * 2 // k), 1).save(out, "PNG")
    out.seek(0)
    return out


def _dim(dr, font, k, x0, y0, x1, y1, text, side=1):
    """Dimension line with end ticks and a centred label clear of the line."""
    col = "#333333"
    dr.line([(x0, y0), (x1, y1)], fill=col, width=k)
    if y0 == y1:
        for x in (x0, x1):
            dr.line([(x, y0 - 5 * k), (x, y0 + 5 * k)], fill=col, width=k)
        dr.text(((x0 + x1) / 2, y0 + 12 * k * side), text, fill=col, font=font, anchor="mm")
    else:
        for y in (y0, y1):
            dr.line([(x0 - 5 * k, y), (x0 + 5 * k, y)], fill=col, width=k)
        dr.text((x0 + 8 * k * side, (y0 + y1) / 2), text, fill=col, font=font, anchor="lm" if side > 0 else "rm")


def fig_section(inp, tracks):
    """Deck cross-section with the vehicle in its worst position."""
    im, dr, font, k = _canvas(760, 330)
    W, D, t, bw = inp.overall_width, inp.girder_depth, inp.slab_thickness, inp.girder_width
    sc = min(590 / W, 60) * k
    X = lambda x: 380 * k + x * sc
    top = 95 * k
    Y = lambda z: top + (D + max(inp.edge_height, 0.2) - z) * sc
    con, ed = "#d5d5d5", "#444444"
    box = lambda x0, z0, x1, z1, f=con: dr.rectangle([X(x0), Y(z1), X(x1), Y(z0)], fill=f, outline=ed, width=k)
    xs = inp.girder_positions()
    box(-W / 2, D - t, W / 2, D)
    for x in xs:
        box(x - bw / 2, 0, x + bw / 2, D - t)
    for sg in (-1, 1):
        P = BR.profile(inp) if inp.edge == "barrier" else [(0, 0), (inp.edge_width, 0), (inp.edge_width, inp.edge_height), (0, inp.edge_height)]
        dr.polygon([(X(sg * (W / 2 - u)), Y(D + z)) for u, z in P], fill=con, outline=ed)
    for z in tracks:
        box(z - .425, D, z + .425, D + .2, "#e08b6d")
        dr.line([(X(z), Y(D + .2) - 34 * k), (X(z), Y(D + .2) - 3 * k)], fill="#8a3215", width=2 * k)
        dr.polygon([(X(z), Y(D + .2)), (X(z) - 5 * k, Y(D + .2) - 9 * k), (X(z) + 5 * k, Y(D + .2) - 9 * k)], fill="#8a3215")
        dr.text((X(z), Y(D + .2) - 44 * k), "350 kN", fill="#8a3215", font=font, anchor="mm")
    _dim(dr, font, k, X(-W / 2), 26 * k, X(W / 2), 26 * k, f"Overall width {num(W)} m", -1)
    yb = Y(0) + 40 * k
    for i, x in enumerate(xs):
        dr.text((X(x), Y(0) + 14 * k), "ABCDEF"[i], fill="#111111", font=font, anchor="mm")
    for a, c in zip(xs[:-1], xs[1:]):
        _dim(dr, font, k, X(a), yb, X(c), yb, f"{num(c - a)} m")
    _dim(dr, font, k, X(-W / 2) - 14 * k, Y(D), X(-W / 2) - 14 * k, Y(0), f"D {num(D)}", -1)
    im = im.crop((0, 0, im.width, int(yb + 30 * k)))
    return _finish(im, k)


def fig_girder(inp, g):
    """Girder rib section with the bars as placed."""
    im, dr, font, k = _canvas(560, 380)
    D, t, bw = inp.girder_depth * 1000, inp.slab_thickness * 1000, inp.girder_width * 1000
    sc = 300 * k / D
    x0, y0 = 190 * k, 25 * k
    dr.rectangle([x0 - 130 * k, y0, x0 + bw * sc + 130 * k, y0 + t * sc], fill="#d5d5d5", outline="#444444", width=k)
    dr.rectangle([x0, y0 + t * sc, x0 + bw * sc, y0 + D * sc], fill="#d5d5d5", outline="#444444", width=k)
    dr.line([(x0 + k, y0 + t * sc), (x0 + bw * sc - k, y0 + t * sc)], fill="#d5d5d5", width=2 * k)
    cv, pv, ph = inp.girder_clear_cover_mm, inp.stirrup_bar_mm, inp.girder_bar_mm
    lw = max(2 * k, int(pv * sc))
    dr.rectangle([x0 + cv * sc, y0 + cv * sc, x0 + (bw - cv) * sc, y0 + (D - cv) * sc], outline="#1565c0", width=lw)
    left, av, gap = g["nbar"], bw - 2 * (cv + pv) - ph, g["gap"]
    rad = max(ph / 2 * sc, 2.2 * k)
    for r in range(g["rows"]):
        m = min(g["per_row"], left)
        left -= m
        zz = cv + pv + ph / 2 + r * (ph + gap)
        for q in range(m):
            xx = cv + pv + ph / 2 + (av * q / (m - 1) if m > 1 else av / 2)
            cx, cy = x0 + xx * sc, y0 + (D - zz) * sc
            dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill="#c62828")
    xr = x0 + bw * sc
    yl = y0 + (D - g["centroid"]) * sc
    dr.line([(xr + 4 * k, yl), (xr + 40 * k, yl)], fill="#c62828", width=k)
    dr.text((xr + 45 * k, yl), f"{g['nbar']} bars of {num(ph)} mm", fill="#c62828", font=font, anchor="lm")
    ym = y0 + D * .55 * sc
    dr.line([(xr - cv * sc, ym), (xr + 40 * k, ym)], fill="#1565c0", width=k)
    sv = f"{num(pv)} mm links at {num(g['s_links'])} mm" if g["s_links"] == g["s_links"] else "links: section too small"
    dr.text((xr + 45 * k, ym), sv, fill="#1565c0", font=font, anchor="lm")
    _dim(dr, font, k, x0 - 20 * k, y0 + t * sc, x0 - 20 * k, y0 + D * sc, f"{num(D - t)} mm", -1)
    _dim(dr, font, k, x0, y0 + D * sc + 14 * k, xr, y0 + D * sc + 14 * k, f"{num(bw)} mm")
    return _finish(im, k)


# ============================================================== Word =======
_CMD = {"times": "×", "le": "≤", "ge": "≥", "sum": "∑", "pi": "π", "gamma": "γ", "mu": "μ", "alpha": "α", "rho": "ρ", "nu": "ν", "phi": "ϕ",
        "sigma": "σ", "theta": "θ", "eta": "η", "delta": "δ", "Delta": "Δ", "lambda": "λ", "beta": "β", "cot": "cot", "min": "min", "max": "max"}
_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def _omml(tex):
    """Convert the small LaTeX subset used above to an Office Math element."""
    from lxml import etree
    tok = re.findall(r"\\[a-zA-Z]+|[{}_^()]|[0-9.]+|[a-zA-Z]|\s+|.", tex)
    tok = [x for x in tok if x.strip()] if r"\text" not in tex else tok
    pos = [0]
    E = lambda tag, *kids: _mk(etree, tag, kids)

    def run(text, plain=False):
        r = etree.Element(f"{{{_M}}}r")
        if plain:
            pr = etree.SubElement(r, f"{{{_M}}}rPr")
            etree.SubElement(pr, f"{{{_M}}}sty").set(f"{{{_M}}}val", "p")
        t_ = etree.SubElement(r, f"{{{_M}}}t")
        t_.text = text
        t_.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        return r

    def peek():
        return tok[pos[0]] if pos[0] < len(tok) else None

    def take():
        pos[0] += 1
        return tok[pos[0] - 1]

    def group():
        while peek() is not None and not peek().strip():
            take()
        if peek() == "{":
            take()
            out = seq("}")
            take()
            return out
        return atom()

    def atom():
        x = take()
        if x == "{":
            out = seq("}")
            take()
            return out
        if x == r"\frac":
            return [E("f", E("num", *group()), E("den", *group()))]
        if x == r"\sqrt":
            pr = E("radPr")
            etree.SubElement(pr, f"{{{_M}}}degHide").set(f"{{{_M}}}val", "1")
            return [E("rad", pr, E("deg"), E("e", *group()))]
        if x == r"\text":
            take()
            s_ = ""
            while peek() != "}":
                s_ += take()
            take()
            return [run(s_, True)]
        if x == r"\left":
            take()
            inner = seq(r"\right")
            take(); take()
            return [E("d", E("e", *inner))]
        if x == "(":
            inner = seq(")")
            take()
            return [E("d", E("e", *inner))]
        if x.startswith("\\"):
            n = x[1:]
            return [run(_CMD[n], n in ("cot", "min", "max", "times", "le", "ge", "sum"))]
        if x == "-":
            return [run("−", True)]
        if x == ",":
            return [run(", ", True)]
        if not x.strip():
            return []
        return [run(x, not x.isalpha())]

    def seq(end=None):
        out = []
        while peek() is not None and peek() != end:
            base = atom()
            sb = sp = None
            while peek() in ("_", "^"):
                if take() == "_":
                    j = pos[0]
                    m_ = 0
                    if peek() == "{":          # letters in a subscript stay together: "req", "st"
                        while tok[j + 1 + m_] != "}":
                            m_ += 1
                        inner = tok[j + 1:j + 1 + m_]
                    if m_ > 1 and all(re.fullmatch(r"[A-Za-z0-9,]+", q) for q in inner):
                        pos[0] = j + m_ + 2
                        sb = [run("".join(inner), True)]
                    else:
                        sb = group()
                else:
                    sp = group()
            if sb is not None and sp is not None:
                base = [E("sSubSup", E("e", *base), E("sub", *sb), E("sup", *sp))]
            elif sb is not None:
                base = [E("sSub", E("e", *base), E("sub", *sb))]
            elif sp is not None:
                base = [E("sSup", E("e", *base), E("sup", *sp))]
            out += base
        return out

    return E("oMath", *seq())


def _mk(etree, tag, kids):
    el = etree.Element(f"{{{_M}}}{tag}", nsmap={"m": _M})
    for c in kids:
        el.append(c)
    return el


def to_docx(doc):
    """Write the document to Word and return the file as bytes."""
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    w = Document()
    sec = w.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin = sec.bottom_margin = Cm(2)
    st = w.styles
    st["Normal"].font.name, st["Normal"].font.size = "Calibri", Pt(11)
    st["Normal"].paragraph_format.space_after = Pt(5)
    for n, sz, before in (("Title", 26, 0), ("Heading 1", 18, 0), ("Heading 2", 14, 16), ("Heading 3", 12, 12)):
        h = st[n]
        h.font.name, h.font.size, h.font.color.rgb = "Calibri", Pt(sz), RGBColor(0x1F, 0x3A, 0x5F)
        rf = h.element.get_or_add_rPr().get_or_add_rFonts()
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rf.attrib.pop(qn(a), None)
        h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(before), Pt(4)
        h.paragraph_format.keep_with_next = True

    def shade(cell, col):
        sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear"); sh.set(qn("w:fill"), col)
        cell._tc.get_or_add_tcPr().append(sh)

    def field(par, code):
        for kind, txt in (("begin", None), (None, code), ("separate", None), ("t", "1"), ("end", None)):
            r = par.add_run()
            if kind in ("begin", "separate", "end"):
                f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), kind); r._r.append(f)
            elif kind == "t":
                r.text = txt
            else:
                i = OxmlElement("w:instrText"); i.set(qn("xml:space"), "preserve"); i.text = txt; r._r.append(i)

    def table(head, rows, widths, size=9.5, keep=False):
        tb = w.add_table(rows=1, cols=len(head))
        tb.style, tb.alignment, tb.autofit = "Table Grid", WD_TABLE_ALIGNMENT.LEFT, False
        bd = tb._tbl.tblPr.find(qn("w:tblBorders"))
        if bd is None:
            bd = OxmlElement("w:tblBorders")
            for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
                x = OxmlElement(f"w:{e}")
                for a, v_ in (("val", "single"), ("sz", "4"), ("color", "C9CED6")):
                    x.set(qn(f"w:{a}"), v_)
                bd.append(x)
            tb._tbl.tblPr.append(bd)
        trp = tb.rows[0]._tr.get_or_add_trPr()
        trp.append(OxmlElement("w:tblHeader"))
        for _ in rows:
            tb.add_row()
        for j, wd in enumerate(widths):
            tb.columns[j].width = Cm(wd)
        for i, vals in enumerate([head] + rows):
            row = tb.rows[i]
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            for j, val in enumerate(vals):
                ce = row.cells[j]
                ce.width = Cm(widths[j])
                p = ce.paragraphs[0]
                p.paragraph_format.space_after = Pt(1)
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.keep_with_next = keep and i < len(rows)
                if isinstance(val, tuple):
                    p._p.append(_omml(val[0]))
                else:
                    r = p.add_run(str(val))
                    r.font.size, r.bold = Pt(size), i == 0
                    if val in ("PASS", "FAIL"):
                        r.bold, r.font.color.rgb = True, RGBColor(0x13, 0x73, 0x33) if val == "PASS" else RGBColor(0xB3, 0x1B, 0x1B)
                if i == 0:
                    shade(ce, "E8EDF4")
        sp = w.add_paragraph()
        sp.paragraph_format.space_after = Pt(0)
        sp.paragraph_format.line_spacing = Pt(6)
        return tb

    def eq(tex, unit=""):
        p = w.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_after = Pt(4)
        p._p.append(_omml(tex))
        if unit:
            p.add_run(" " + unit)
        return p

    inp = doc["inp"]
    w.add_paragraph("Design document", style="Title")
    p = w.add_paragraph()
    r = p.add_run(f"RCC T-girder bridge, {num(inp.span)} m span"); r.font.size = Pt(16)
    w.add_paragraph(f"{doc['name']}. Prepared {datetime.date.today():%d %B %Y} by the bridge design tool, version 1. For study and research, not for construction.")
    bad = [x for x in doc["checks"] if not x[2]]
    w.add_heading("Result", 2)
    p = w.add_paragraph()
    r = p.add_run(f"{len(doc['checks']) - len(bad)} of {len(doc['checks'])} checks pass. " + ("The design is not acceptable as it stands:" if bad else "")); r.bold = True
    for x in bad:
        w.add_paragraph(f"{x[0]}. {x[1]} {x[3]}", style="List Bullet")
    table(["Element", "Steel provided", "Design forces"], [list(x) for x in doc["summary"]], [2.8, 7.6, 6.2])
    w.add_picture(fig_section(inp, doc["res"]["girders"]["tracks"]), width=Cm(15.5))
    w.paragraphs[-1].paragraph_format.keep_with_next = True
    w.add_paragraph("Figure 1. Cross-section with the Class AA vehicle in its worst position for the outer girder A.")

    w.add_heading("How to read this document", 1).paragraph_format.page_break_before = True
    w.add_paragraph("The design has four parts: A, deck slab; B, main girders; C, cross girders; D, an independent check. Each step has a number, such as A3, and always follows the same pattern:")
    for x in ("why the step is needed, in plain words;", "the formula, then the same formula with the numbers put in, then the answer;",
              "a table under it with the meaning, value and unit of every symbol;", "the code clause the rule comes from."):
        w.add_paragraph(x, style="List Bullet")
    w.add_paragraph("Numbers are printed to about four figures but calculated with more, so an answer worked out from the printed numbers can differ slightly in the last figure.")
    w.add_heading("Abbreviations", 2)
    table(["Short form", "Meaning"], [list(x) for x in ABBREVIATIONS], [3, 13.6])
    w.add_heading("Design data", 2)
    table(["Item", "Value"], [list(x) for x in doc["data"]], [5, 11.6])
    for x in doc["warnings"]:
        w.add_paragraph("Note: " + x)

    for part in doc["parts"]:
        w.add_heading(f"Part {part.letter}. {part.title}", 1).paragraph_format.page_break_before = True
        w.add_paragraph(part.intro)
        for it in part.items:
            if it["kind"] == "head":
                w.add_heading(it["text"], 2)
            elif it["kind"] == "check":
                p = w.add_paragraph()
                p.paragraph_format.keep_with_next = True
                p.paragraph_format.space_before = Pt(8)
                r = p.add_run("Check: " + it["title"]); r.bold = True
                eq(it["eq"], it["unit"])
                p = w.add_paragraph()
                p.paragraph_format.left_indent = Cm(0.8)
                if not it.get("info"):
                    r = p.add_run("PASS. " if it["ok"] else "FAIL. "); r.bold = True
                    r.font.color.rgb = RGBColor(0x13, 0x73, 0x33) if it["ok"] else RGBColor(0xB3, 0x1B, 0x1B)
                p.add_run(it["text"])
            else:
                w.add_heading(f"{it['no']}  {it['title']}", 3)
                p = w.add_paragraph(it["why"])
                p.paragraph_format.keep_with_next = True
                plain = not re.search(r"[a-zA-Z\\]", it["formula"])       # a fixed code value, no formula
                if not plain:
                    eq(f"{it['sym']} = {it['formula']}")
                if it["sub"] != it["formula"] and not plain:
                    eq(f"{it['sym']} = {it['sub']}")
                p = eq(f"{it['sym']} = {it['value']}", it["unit"])
                for r in p.runs:
                    r.bold = True
                rows = [[(it["sym"],), it["meaning"], it["value"], it["unit"] or "–"]] if it["meaning"] else []
                rows += [[(a,), m, v_, u_] for a, m, v_, u_ in it["where"]]
                table(["Symbol", "Meaning", "Value", "Unit"], rows, [2.4, 9.2, 2.8, 2.2], keep=True)
                foot = []
                if it["ref"]:
                    foot.append("Reference: " + it["ref"] + (" (textbook method, not an IRC clause)." if it["verify"] else "."))
                if it["note"]:
                    foot.append(it["note"])
                if foot:
                    w.add_paragraph(" ".join(foot))
        if part.letter == "C":
            w.add_picture(fig_girder(inp, doc["res"]["girders"]), width=Cm(11.5))
            w.paragraphs[-1].paragraph_format.keep_with_next = True
            w.add_paragraph("Figure 2. Main girder with the steel provided. Links are drawn as one outer loop for clarity.")

    dtl = doc["res"]["detailing"]
    w.add_heading("Bar bending schedule", 1).paragraph_format.page_break_before = True
    w.add_paragraph("Cutting lengths include IS 2502 hook and bend allowances and laps where bars exceed the stock length, rounded up to 25 mm. Masses from IS 1786 Table 1.")
    rows_, lay_ = [], []
    for bsec in dtl["sections"]:
        rows_.append([""] * 10)
        lay_.append(("head", f"{bsec['name'].upper()}   ({len(bsec['rows'])} bar marks)"))
        for r_ in bsec["rows"]:
            rows_.append([str(r_["Sl. No."]), r_["Mark"], r_["Member"] + (f" ({r_['Note']})" if r_["Note"] else ""), str(r_["Bar (mm)"]), r_["Shape"], str(r_["Spacing (mm)"] or "–"), str(r_["No."]),
                          f"{r_['Cutting length (m)']:.3f}", str(r_["Lap (mm)"] or "–"), f"{r_['Weight (kg)']:.0f}"])
            lay_.append(("bar", r_["geom"]))
        rows_.append(["", "", f"Subtotal, {bsec['name'].lower()}", "", BBS.dia_text(bsec["by_dia"]), "", "", "", "", f"{bsec['kg']:.0f}"])
        lay_.append(("sub", None))
    rows_.append(["", "", "Total reinforcement", "", "", "", "", "", "", f"{dtl['total_kg']:.0f}"])
    lay_.append(("sub", None))
    tb_ = table(["Sl. No.", "Mark", "Member", "Bar", "Shape (mm)", "Spacing (mm)", "No.", "Cut length (m)", "Lap (mm)", "Weight (kg)"], rows_,
                [0.85, 1.05, 3.7, 0.9, 3.5, 1.65, 0.95, 1.4, 1.1, 1.5], size=8.5)
    BBS.style_word_table(tb_, lay_, 4, 3.1)
    w.add_heading("Summary of checks", 1).paragraph_format.page_break_before = True
    table(["Element", "Check", "Result"], [[a, t_, "PASS" if ok else "FAIL"] for a, t_, ok, _ in doc["checks"]], [4.2, 10.2, 2.2])
    w.add_heading("What this design does not cover", 2)
    for x in doc["limits"]:
        w.add_paragraph(x, style="List Bullet")
    w.add_heading("Steps that use a textbook method", 2)
    w.add_paragraph("Every IRC value and clause in this document was checked against IRC 6:2017 and IRC 112:2020. The steps below use the IS 456 / textbook form of the rectangular stress block instead of IRC 112:2020 Annexure A2.9; the results are close, but check them before relying on the design.")
    table(["Step", "Item", "Where to look"], [list(x) for x in doc["verify"]], [1.8, 6.6, 8.2])
    w.add_heading("All symbols", 1)
    table(["Symbol", "Meaning"], [[(a,), m] for a, m in doc["symbols"]], [3, 13.6])

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    fp.add_run("Bridge design tool v1. Study use only.   Page ")
    field(fp, "PAGE")
    w.core_properties.title, w.core_properties.author = f"Design document: {doc['name']}", "Bridge design tool"
    out = io.BytesIO()
    w.save(out)
    return out.getvalue()


# ======================================================= compact report ====
def to_report_docx(doc):
    """Compact design report: summary, design data, then per member the design
    forces, one table row per step (formula, values, result, IRC clause), the
    checks, and the symbols used. Returns the Word file as bytes."""
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    NAVY, GREY, OKC, NGC = RGBColor(0x1F, 0x3A, 0x5F), RGBColor(0x55, 0x5F, 0x6B), RGBColor(0x13, 0x73, 0x33), RGBColor(0xB3, 0x1B, 0x1B)
    w = Document()
    sec = w.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(1.8)
    sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.6)
    st = w.styles
    st["Normal"].font.name, st["Normal"].font.size = "Calibri", Pt(10)
    st["Normal"].paragraph_format.space_after = Pt(3)
    for n, sz, bf in (("Title", 22, 0), ("Heading 1", 14, 14), ("Heading 2", 11.5, 10)):
        h = st[n]
        h.font.name, h.font.size, h.font.color.rgb, h.font.bold = "Calibri", Pt(sz), NAVY, True
        rf = h.element.get_or_add_rPr().get_or_add_rFonts()
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rf.attrib.pop(qn(a), None)
        h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(bf), Pt(4)
        h.paragraph_format.keep_with_next = True

    def shade(cell, col):
        sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:fill"), col)
        cell._tc.get_or_add_tcPr().append(sh)

    def small(el, half_pts=19):
        for mr in el.iter(f"{{{_M}}}r"):
            rpr = OxmlElement("w:rPr")
            for tag in ("w:sz", "w:szCs"):
                x = OxmlElement(tag); x.set(qn("w:val"), str(half_pts)); rpr.append(x)
            t_ = mr.find(f"{{{_M}}}t")
            t_.addprevious(rpr)
        return el

    def put(cell, val, size=9, bold=False, color=None, first=True):
        p = cell.paragraphs[0] if first else cell.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(1)
        if isinstance(val, tuple):
            sz = fit(val[0]) if len(val) == 1 else val[1]
            p._p.append(small(_omml(val[0]), int(sz * 2)))
        else:
            r = p.add_run(str(val)); r.font.size, r.bold = Pt(size), bold
            if color is not None:
                r.font.color.rgb = color
        return p

    def table(head, widths, rows=(), size=9):
        tb = w.add_table(rows=1, cols=len(head))
        tb.style, tb.alignment, tb.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
        bd = OxmlElement("w:tblBorders")
        for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
            x = OxmlElement(f"w:{e}")
            for a, v_ in (("val", "single"), ("sz", "4"), ("color", "B8C0CA")):
                x.set(qn(f"w:{a}"), v_)
            bd.append(x)
        old = tb._tbl.tblPr.find(qn("w:tblBorders"))
        if old is not None:
            tb._tbl.tblPr.remove(old)
        tb._tbl.tblPr.append(bd)
        tb.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for j, h in enumerate(head):
            c = tb.rows[0].cells[j]
            put(c, h, size, True); shade(c, "DCE3EC")
        for j, wd in enumerate(widths):
            tb.columns[j].width = Cm(wd)
            for c in tb.columns[j].cells:
                c.width = Cm(wd)
        for row in rows:
            add_row(tb, row, widths, size)
        return tb

    def add_row(tb, row, widths, size=9, fill=None, bold_last=False):
        rr = tb.add_row()
        rr._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for j, val in enumerate(row):
            c = rr.cells[j]; c.width = Cm(widths[j])
            if isinstance(val, list):
                for k, v_ in enumerate(val):
                    put(c, v_, size - (1 if (k and not isinstance(v_, tuple)) else 0), color=GREY if (k and not isinstance(v_, tuple)) else None, first=k == 0)
            elif isinstance(val, dict):
                put(c, val["t"], size, val.get("b", False), val.get("c"))
            else:
                put(c, val, size, bold_last and j == len(row) - 1)
            if fill:
                shade(c, fill)
        return rr

    def band(tb, text, widths, fill="EEF2F7"):
        rr = tb.add_row()
        a = rr.cells[0].merge(rr.cells[-1])
        put(a, text, 9, True, NAVY); shade(a, fill)

    def gap(h=4):
        p = w.add_paragraph(); p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = Pt(h)

    def field(par, code):
        for kind, txt in (("begin", None), (None, code), ("separate", None), ("t", "1"), ("end", None)):
            r = par.add_run(); r.font.size = Pt(8)
            if kind in ("begin", "separate", "end"):
                f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), kind); r._r.append(f)
            elif kind == "t":
                r.text = txt
            else:
                i = OxmlElement("w:instrText"); i.set(qn("xml:space"), "preserve"); i.text = txt; r._r.append(i)

    inp, res = doc["inp"], doc["res"]
    checks_all = [(p, i) for p in doc["parts"] for i in p.items if i["kind"] == "check" and not i.get("info")]
    n_ng = sum(not i["ok"] for _, i in checks_all)
    FW = [1.0, 3.2, 9.0, 2.3, 1.9]

    def vis(tex):
        """Rough printed width of a LaTeX string, in characters (fractions stack)."""
        t = re.sub(r"\\(left|right|text|quad|,)", "", tex)
        t = re.sub(r"\^\{([^{}]*)\}", lambda m: "x" * ((len(m.group(1)) + 1) // 2), t)
        for _ in range(6):
            t = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", lambda m: "x" * max(len(m.group(1)), len(m.group(2))), t)
            t = re.sub(r"\\sqrt\{([^{}]*)\}", lambda m: "x" * (len(m.group(1)) + 1), t)
        t = re.sub(r"\\(times|le|ge|cdot)", "xxx", t)
        t = re.sub(r"\\[a-zA-Z]+", "x", t)
        t = re.sub(r"[-+=()]", "xx", t)
        return len(re.sub(r"[{}_ ]", "", t))

    def split(tex):
        """Break a long equation into two lines at a top-level × + or − near its middle."""
        depth, cuts = 0, []
        i = 0
        while i < len(tex):
            if tex.startswith(r"\left", i) or tex[i] in "{(":
                depth += 1
            elif tex.startswith(r"\right", i) or tex[i] in "})":
                depth -= 1
            elif depth == 0 and i > 0:
                for op in (r" \times ", " + ", " - "):
                    if tex.startswith(op, i):
                        cuts.append((i, op))
            i += 1
        if not cuts:
            return [tex]
        k, op = min(cuts, key=lambda c: abs(c[0] - len(tex) * 0.55))
        return [tex[:k], r"\text{        }" + op.strip() + " " + tex[k + len(op):]]

    def fit(tex):
        n = vis(tex)
        return 9 if n <= 54 else 8 if n <= 61 else 7 if n <= 70 else 6.5 if n <= 76 else 6        # calculation table: No, item, equation, result, reference

    # ---------------------------------------------------------- header --
    hp = sec.header.paragraphs[0]
    hp.text = ""
    r = hp.add_run(f"Design report  ·  {doc['name']}"); r.font.size, r.font.color.rgb = Pt(8), GREY
    fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = fp.add_run("Bridge design tool v1 · study use, not for construction · Page "); r.font.size, r.font.color.rgb = Pt(8), GREY
    field(fp, "PAGE")

    # ---------------------------------------------------- 1 summary -----
    w.add_paragraph("Design report", style="Title")
    p = w.add_paragraph(); r = p.add_run(f"RCC T-girder bridge superstructure, {num(inp.span)} m span"); r.font.size = Pt(13)
    tb = table(["Item", "Details"], [4.2, 13.2], [
        ["Project", doc["name"]], ["Structure", f"Simply supported RCC T-girder deck, {inp.n_girders} girders, cross girders at {num(inp.cross_girder_spacing)} m"],
        ["Design codes", "IRC 6:2017 (loads), IRC 112:2020 (concrete design)"],
        ["Method", "Deck slab: Pigeaud's method and effective width (IRC 112 Annexure B-3). Cantilever: effective width 1.2a + b1. "
                   "Girders: Courbon's method and lever rule, checked by a grillage analysis"],
        ["Live load", ", ".join(LL.VEHICLES[k].name for k in inp.vehicles) + (", Class A" if inp.class_a else "")
                      + "; lane combinations of IRC 6:2017 Table 6, worst case for each member"],
        ["Units", "kN, m, mm, N/mm² (as stated in each row)"], ["Date", f"{datetime.date.today():%d %B %Y}"]])
    gap(8)
    w.add_heading("1  Summary of design checks", 1)
    p = w.add_paragraph()
    r = p.add_run(f"{len(checks_all) - n_ng} of {len(checks_all)} checks are OK." + (f" {n_ng} NOT OK (NG): the design must be revised." if n_ng else ""))
    r.bold = True; r.font.color.rgb = NGC if n_ng else OKC
    W7 = [2.6, 6.0, 2.0, 2.0, 1.7, 1.5, 1.6]
    tb = table(["Member", "Check", "Demand", "Capacity", "Unit", "Ratio", "Result"], W7)
    for part, i in checks_all:
        ratio = i["demand"] / i["cap"] if i["cap"] else float("nan")
        if part.letter == "E":
            ratio = i["cap"] and 1 / (i["cap"])
        add_row(tb, [part.title if part.letter != "E" else "Load sharing", i["title"].rstrip("?"), num(i["demand"]), num(i["cap"]), i["unit"] or "–",
                     f"{ratio:.2f}", {"t": "OK" if i["ok"] else "NG", "b": True, "c": OKC if i["ok"] else NGC}], W7, fill=None if i["ok"] else "FBE3E1")
    p = w.add_paragraph(); r = p.add_run("Ratio = demand ÷ capacity. OK when the ratio is 1.00 or less. For the load-sharing check, the ratio is grillage ÷ Courbon."); r.font.size, r.font.color.rgb = Pt(8.5), GREY
    gap(6)
    tb = table(["Member", "Reinforcement provided", "Design forces (ULS)"], [2.8, 8.6, 6.0], [list(x) for x in doc["summary"]])
    gap(6)
    w.add_picture(fig_section(inp, res["girders"]["tracks"]), width=Cm(14))
    w.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = w.add_paragraph("Figure 1. Cross-section, with the Class AA vehicle in its worst position for girder A."); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].font.size = Pt(8.5)
    for x in doc["warnings"]:
        w.add_paragraph("Note: " + x).runs[0].font.size = Pt(9)

    # ------------------------------------------------- 2 design data ----
    w.add_heading("2  Design data", 1).paragraph_format.page_break_before = True
    w.add_heading("2.1  Geometry", 2)
    table(["Item", "Value"], [5.4, 12.0], [list(x) for x in doc["data"][:7]] + [list(doc["data"][-1])])
    w.add_heading("2.2  Materials", 2)
    table(["Property", "Symbol", "Value", "Reference"], [6.2, 2.0, 3.2, 6.0], [[a, (b,) if b else "–", c, d] for a, b, c, d in doc["materials"]])
    w.add_heading("2.3  Loads", 2)
    table(["Load", "Value", "Reference"], [3.6, 9.4, 4.4], [list(x) for x in doc["loads"]])
    w.add_heading("2.4  Load combinations", 2)
    table(["Combination", "Factors", "Used for", "Reference"], [3.0, 3.6, 5.2, 5.6], [list(x) for x in doc["combos"]])
    gap(4)
    p = w.add_paragraph(); r = p.add_run("How to read the calculation tables: each row gives the item, its formula, the same formula with the numbers put in, the result, and the code clause it comes from. "
                                         "Every symbol is explained in the notation table at the end of its section, and the abbreviations are listed below. "
                                         "References marked (method) use the IS 456 / textbook stress block, not an IRC 112 clause."); r.font.size = Pt(9)
    w.add_heading("2.5  Abbreviations", 2)
    table(["Short form", "Meaning", "Short form", "Meaning"], [2.0, 6.7, 2.0, 6.7],
          [[*ABBREVIATIONS[k], *(ABBREVIATIONS[k + 8] if k + 8 < len(ABBREVIATIONS) else ("", ""))] for k in range(8)], size=8.5)

    # ---------------------------------------------- 3.. member sections --
    for no, part in enumerate(doc["parts"], start=3):
        w.add_heading(f"{no}  {part.title}", 1).paragraph_format.page_break_before = part.letter != "E"
        p = w.add_paragraph(part.intro); p.runs[0].font.size = Pt(9.5)
        sub = 1
        if part.letter in doc["forces"]:
            w.add_heading(f"{no}.{sub}  Design forces", 2); sub += 1
            tb = table(["Action", "Unit", "Dead load (DL), incl. surfacing", "Live load (LL), incl. impact", "ULS (see 2.4)"], [4.6, 2.0, 3.0, 4.0, 3.8])
            for a, u, d_, l_, u_ in doc["forces"][part.letter]:
                add_row(tb, [a, u, num(d_), num(l_), {"t": num(u_), "b": True}], [4.6, 2.0, 3.0, 4.0, 3.8])
            if part.letter == "C":
                gap(4)
                w.add_picture(fig_girder(inp, res["girders"]), width=Cm(8))
                w.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                p = w.add_paragraph("Figure 2. Main girder section with the steel provided."); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.runs[0].font.size = Pt(8.5)
        w.add_heading(f"{no}.{sub}  Calculation and checks", 2); sub += 1
        tb = table(["No.", "Item", "Formula and values", "Result", "Reference"], FW)
        syms = {}
        for it in part.items:
            if it["kind"] == "head":
                band(tb, it["text"], FW)
            elif it["kind"] == "check":
                info = it.get("info")
                res_ = {"t": "–" if info else ("OK" if it["ok"] else "NG"), "b": True, "c": None if info else (OKC if it["ok"] else NGC)}
                add_row(tb, ["", {"t": it["title"], "b": True}, [(it["eq"] + (rf"\text{{ {it['unit']}}}" if it["unit"] else ""),), it["text"]], res_, ""], FW,
                        fill="F1F7F2" if (it["ok"] or info) else "FBE3E1")
            else:
                eq = [(f"{it['sym']} = {it['formula']}",)]
                plain = not re.search(r"[a-zA-Z\\]", it["formula"])
                if plain:
                    eq = [(f"{it['sym']} = {it['value']}",)]
                elif it["sub"] != it["formula"]:
                    line = f"{it['sym']} = {it['sub']}"
                    eq += [(x,) for x in (split(line) if vis(line) > 54 else [line])]
                if it["note"]:
                    eq.append(it["note"])
                ref = (it["ref"] or "–") + (" (method)" if it["verify"] else "")
                add_row(tb, [it["no"], it["title"], eq, {"t": f"{it['value']} {it['unit']}".strip(), "b": True}, ref], FW)
                syms[it["sym"]] = it["meaning"] or SYM.get(it["sym"], "")
                for a, m_, _, _ in it["where"]:
                    syms[a] = m_
        w.add_heading(f"{no}.{sub}  Notation for section {no}", 2)
        items = sorted(((a, m_) for a, m_ in syms.items() if m_), key=lambda kv: re.sub(r"[\\{}_,]", "", kv[0]).lower())
        half = (len(items) + 1) // 2
        rows = [[(items[k][0],), items[k][1], *(((items[k + half][0],), items[k + half][1]) if k + half < len(items) else ("", ""))] for k in range(half)]
        table(["Symbol", "Meaning", "Symbol", "Meaning"], [1.8, 6.9, 1.8, 6.9], rows, size=8.5)

    # --------------------------------------------- bar bending schedule --
    dtl = res["detailing"]
    w.add_heading(f"{len(doc['parts']) + 3}  Bar bending schedule", 1).paragraph_format.page_break_before = True
    p = w.add_paragraph("Quantities for the whole superstructure. Cutting lengths include hook and bend allowances (IS 2502 Table II, with IRC 112 mandrel "
                        f"diameters) and laps where a bar is longer than the {num(inp.stock_length_m)} m stock length, rounded up to the next 25 mm "
                        "(IS 2502 Cl. 5.1.1). Unit masses from IS 1786 Table 1. Bars longer than the stock length are listed as their pieces (a, b, ...), " + (f"girder bottom bars joined by {dtl['couplers']} couplers and other bars lapped. " if dtl["couplers"] else "lapped. ") +
                        "Alternate bars are placed end for end, so only half the bars are lapped at any section and adjacent laps are at least "
                        "1.3 l_s apart (IRC 112 Cl. 15.2.5.1(1), Fig. 15.4(b)), away from mid-span for bottom bars (MoRTH Cl. 1606.1); "
                        "couplers to IS 16172 may be used instead for 25 mm and larger bars.")
    p.runs[0].font.size = Pt(9)
    BW = [0.85, 1.05, 3.25, 1.1, 3.4, 1.65, 0.95, 1.4, 1.1, 1.3, 1.4]
    tb = table(["Sl. No.", "Mark", "Member", "Bar (mm)", "Shape (mm, not to scale)", "Spacing (mm)", "No.", "Cut length (m)", "Lap (mm)", "Unit mass (kg/m)", "Weight (kg)"], BW, size=8.5)
    lay = []
    for bsec in dtl["sections"]:
        add_row(tb, [""] * 11, BW, size=8.5)
        lay.append(("head", f"{bsec['name'].upper()}   ({len(bsec['rows'])} bar marks)"))
        for row in bsec["rows"]:
            add_row(tb, [str(row["Sl. No."]), row["Mark"], [row["Member"], row["Note"]] if row["Note"] else row["Member"], str(row["Bar (mm)"]), row["Shape"], str(row["Spacing (mm)"] or "–"), str(row["No."]),
                         f"{row['Cutting length (m)']:.3f}", str(row["Lap (mm)"] or "–"), f"{row['Unit mass (kg/m)']:.3f}", f"{row['Weight (kg)']:.0f}"], BW, size=8.5)
            lay.append(("bar", row["geom"]))
        add_row(tb, ["", "", {"t": f"Subtotal, {bsec['name'].lower()}", "b": True}, "", BBS.dia_text(bsec["by_dia"]), "", "", "", "", "",
                     {"t": f"{bsec['kg']:.0f}", "b": True}], BW, size=8.5)
        lay.append(("sub", None))
    BBS.style_word_table(tb, lay, 4, 3.0)
    for dia, wt in dtl["by_dia"].items():
        add_row(tb, ["", "", f"Total, {dia} mm bars", "", "", "", "", "", "", "", f"{wt:.0f}"], BW, size=8.5, fill="F2F4F7")
    add_row(tb, ["", "", {"t": "Total reinforcement", "b": True}, "", "", "", "", "", "", "", {"t": f"{dtl['total_kg']:.0f}", "b": True}], BW, size=8.5, fill="DCE3EC")
    p = w.add_paragraph(f"Steel: {dtl['total_kg'] / 1000:.2f} t, about {dtl['kg_per_m2']:.0f} kg per m² of deck. Wastage, chairs, spacers and binding wire are not included.")
    p.runs[0].font.size = Pt(9)

    # ------------------------------------------------------- notes ------
    w.add_heading(f"{len(doc['parts']) + 4}  Notes", 1).paragraph_format.page_break_before = True
    w.add_heading("Not covered by this design", 2)
    for x in doc["limits"]:
        w.add_paragraph(x, style="List Bullet").runs[0].font.size = Pt(9.5)
    w.add_heading("Steps that use a textbook method", 2)
    p = w.add_paragraph("Every IRC value and clause in this report was checked against IRC 6:2017 and IRC 112:2020. The steps below use the IS 456 / textbook form of the rectangular stress block instead of IRC 112:2020 Annexure A2.9; the results are close, but check them before relying on the design.")
    p.runs[0].font.size = Pt(9.5)
    table(["Step", "Item", "Reference"], [1.6, 7.4, 8.4], [list(x) for x in doc["verify"]])
    w.core_properties.title, w.core_properties.author = f"Design report: {doc['name']}", "Bridge design tool"
    out = io.BytesIO()
    w.save(out)
    return out.getvalue()
