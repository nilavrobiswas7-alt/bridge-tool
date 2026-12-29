"""Register of every code provision the engine uses, checked against the
printed codes the user supplied: IRC 5:2024, IRC 6:2017 and IRC 112:2020.

Each entry: code, clause, what it gives, the value used, printed page, and
whether it was checked against the printed text ("verified") or is a
textbook / IS 456 method the codes do not state ("method").
The report cites these entries, so a clause number is written once, here.
"""

IRC5, IRC6, IRC112 = "IRC 5:2024", "IRC 6:2017", "IRC 112:2020"

CLAUSES = {
    # ------------------------------------------------------------ IRC 6 ----
    "unit_weights": (IRC6, "Cl. 203", "Unit weights: concrete (cement-reinforced) 2.5 t/m³, concrete (asphalt) 2.2 t/m³", "25 kN/m³, 22 kN/m³", 8, "verified"),
    "class_aa": (IRC6, "Cl. 204.1, Annex A Fig. A-1", "Class AA tracked: 700 kN on two tracks 0.85 m × 3.6 m, 1.2 m apart (2.05 m c/c)", "700 kN", 86, "verified"),
    "kerb_clearance": (IRC6, "Annex A, Fig. A-1 Note 4", "Class AA needs carriageway ≥ 5.3 m; kerb to track clearance C = 1.2 m", "1.2 m", 86, "verified"),
    "impact_aa": (IRC6, "Cl. 208.3", "Impact, tracked vehicle: 25% up to 5 m span, linearly to 10% at 9 m; RCC 10% from 9 m to 40 m", "25% / 10%", 31, "verified"),
    "impact_span": (IRC6, "Cl. 208.5 Note", "Impact span for a deck slab or cross girder is the effective span of that member", "", 32, "verified"),
    "ll_combos": (IRC6, "Cl. 204.3, Table 6; Cl. 205, Table 8", "Lane combinations by carriageway width; 10% reduction of longitudinal effects for three lanes (not below two lanes)", "", 16, "verified"),
    "class_70r": (IRC6, "Cl. 204.1, Fig. 1", "Class 70R wheeled (1000 kN, 7 axles; bogie 2 x 200 kN at 1.22 m) and tracked (700 kN, tracks 0.84 x 4.57 m)", "", 10, "verified"),
    "class_a": (IRC6, "Cl. 204.1, Fig. 2, Tables 2 and 3", "Class A train (554 kN, 8 axles, wheels 1.8 m c/c); 0.15 m from kerb; 1.2 m between vehicles", "", 12, "verified"),
    "class_aa_w": (IRC6, "Annex A, Fig. A-1", "Class AA wheeled: two 200 kN axles 1.2 m apart, wheels 37.5/62.5/62.5/37.5 kN at 2.05 m (outer) and 1.15 m (inner) c/c, overall 2.35 m, tyres 0.30 x 0.15 m", "", 86, "verified (elevation; checked on the clearer IRC 6:2010 Fig. 1)"),
    "impact_a": (IRC6, "Cl. 208.2", "Impact for Class A on RCC: 4.5/(6+L), L from 3 to 45 m", "", 31, "verified"),
    "impact_wheeled": (IRC6, "Cl. 208.3(b)", "Impact for wheeled Class AA / 70R on RCC: 25% up to 12 m, then the Fig. 9 curve", "", 31, "verified"),
    "fatigue": (IRC112, "Cl. 5.3.2.5(a)", "Fatigue verification not needed for RCC when steel stress under the rare combination is below 300 MPa", "300 MPa", 17, "verified"),
    "deflection": (IRC112, "Cl. 12.4.1(2), 12.4.2(1)", "Live load deflection under the frequent combination: span/800; cantilever span/300; cracked I may be taken as 0.7 of uncracked I", "L/800", 108, "verified"),
    "frequent": (IRC6, "Annex B, Table B.3", "Frequent combination: live load 0.75 (leading)", "0.75", 95, "verified"),
    "cantilever_width": (IRC112, "Annexure B-3, Cl. B3.2(2), Eq. B3.2", "Cantilever slab effective width bef = 1.2 a + b1", "", 241, "verified"),
    "as_max": (IRC112, "Cl. 16.5.1.1(2)", "Tension steel not more than 0.025 Ac; tension + compression not more than 0.04 Ac", "", 145, "verified"),
    "bond": (IRC112, "Cl. 15.2.3, Tables 15.3 and 15.4", "Bond stress f_bd and l_b = k φ; ×1.43 for unfavourable bond", "", 126, "verified"),
    "anchorage": (IRC112, "Cl. 15.2.4.3, Eq. 15.2", "l_b,net = α_a l_b A_s,req/A_s,prov ≥ l_b,min (0.3 l_b, 10φ, 100 mm); α_a = 0.7 for bends", "", 128, "verified"),
    "laps": (IRC112, "Cl. 15.2.5.1, Eq. 15.3", "l_s = α₁ l_b,net ≥ max(0.3 α₁ l_b, 15φ, 200 mm); α₁ = 1.4 for 50% lapped; links ≤ 150 mm at laps of φ ≥ 20", "", 130, "verified"),
    "bar_spacing": (IRC112, "Cl. 15.2.1(2)", "Clear distance between bars ≥ max(φ, d_g + 10 mm, 20 mm)", "", 124, "verified"),
    "mandrel": (IRC112, "Cl. 15.2.2, Tables 15.1 and 15.2", "Minimum mandrel: HSD hooks and bends 4φ (φ < 20), 7φ (φ ≥ 20)", "", 125, "verified"),
    "large_bars": (IRC112, "Cl. 15.2.6", "Bars over 32 mm: no laps; special anchorage rules", "", 133, "verified"),
    "curtailment": (IRC112, "Cl. 16.5.1.3, Eq. 16.2", "Shift rule a_l = z (cot θ − cot α)/2; curtailed bars anchored max(d, l_b,net) beyond", "", 146, "verified"),
    "end_support": (IRC112, "Cl. 16.5.1.4, Eq. 16.3", "≥ 25% of span steel to the end support; anchor F_s = V_Ed a_l/d over 2/3 l_b,net from the bearing face", "", 147, "verified"),
    "link_detail": (IRC112, "Cl. 16.5.2(6), (9)", "Clear distance between link legs ≥ max(d_g + 10, 40, 2φ); transverse leg spacing ≤ 0.75d ≤ 600 mm", "", 149, "verified"),
    "surface": (IRC112, "Cl. 16.5.4", "Beams over 1 m deep: surface steel both ways, ≤ 200 mm, area ≥ 0.01 A_ct,ext", "", 150, "verified"),
    "slab_detail": (IRC112, "Cl. 16.6.1.1(4)", "Slab bar spacing ≤ min(2h, 250 mm) both ways in two-way slabs", "", 151, "verified"),
    "slab_top": (IRC112, "Cl. 16.6.1.1(7)", "Transverse top steel of a T-beam flange ≥ 60% of the slab's mid-span main steel", "", 151, "verified"),
    "bar_mass": ("IS 1786:2008", "Table 1", "Nominal area and mass per metre of HSD bars", "", 5, "verified"),
    "bar_shapes": ("IS 2502:1963", "Tables II and VIII, Cl. 5.1.1", "Hook and bend allowances, link lengths 2(A+B)+24d, cutting length rounded up to 25 mm", "", 7, "verified"),
    "morth_laps": ("MoRTH Spec. 5th rev.", "Cl. 1606.1, 1606.3", "Laps staggered or at low stress; couplers ≥ 125% of f_y", "", 529, "verified"),
    "couplers": ("IS 16172:2023", "Cl. 9", "Reinforcement couplers for mechanical splices: tensile, slip and fatigue tests", "", 2, "verified"),
    "flanged": ("Method", "IS 456 Annex G-2.2", "Flanged beam with the neutral axis in the web: flange 0.45 fck over yf, web 0.36 fck bw xu", "", None, "method"),
    "uls_basic": (IRC6, "Annex B, Table B.2", "ULS basic combination: DL and SIDL 1.35, surfacing 1.75, live load (leading) 1.5", "1.35 / 1.75 / 1.5", 93, "verified"),
    "sls": (IRC6, "Annex B, Table B.3", "SLS: DL 1.0, surfacing 1.2; live load 1.0 (rare), 0 (quasi-permanent)", "", 95, "verified"),
    "sls_use": (IRC6, "Annex B, Notes 7.1 and 7.3", "Rare combination for stress limits; quasi-permanent for crack width of RCC", "", 88, "verified"),
    # ---------------------------------------------------------- IRC 112 ----
    "table_6_5": (IRC112, "Table 6.5", "fck, fctm and Ecm for each concrete grade", "M25: fctm 2.2 MPa, Ecm 30 GPa", 30, "verified"),
    "fcd": (IRC112, "Cl. 6.4.2.8", "fcd = 0.67 fck / γm, γm = 1.5 (basic combination)", "0.447 fck", 39, "verified"),
    "steel": (IRC112, "Cl. 6.2.2, Fig. 6.2", "Es = 200 GPa; fyd = fyk / γs, γs = 1.15", "0.87 fyk", 24, "verified"),
    "stress_block": (IRC112, "Annexure A2.9", "Rectangular stress block λ = 0.8, η = 1.0 (fck ≤ 60) may replace the parabolic-rectangular one", "", 206, "verified"),
    "flange": (IRC112, "Cl. 7.6.1.2, Eq. 7.1", "beff = bw + Σ beff,i; beff,i = 0.2 bi + 0.1 l0 ≤ 0.2 l0 and ≤ bi", "", 44, "verified"),
    "vrdc": (IRC112, "Cl. 10.3.2, Eq. 10.1 to 10.3", "VRd,c = 0.12 K (80 ρ1 fck)^0.33 bw d ≥ vmin bw d; K = 1 + √(200/d) ≤ 2; ρ1 ≤ 0.02; vmin = 0.031 K^1.5 fck^0.5", "", 70, "verified"),
    "nu": (IRC112, "Cl. 10.3.2, Eq. 10.6", "ν = 0.6 (1 − fck/310)", "", 71, "verified"),
    "cot": (IRC112, "Cl. 10.2.2.2", "Strut angle: 1.0 ≤ cot θ ≤ 2.5", "", 66, "verified"),
    "links": (IRC112, "Cl. 10.3.3.2, Eq. 10.7 to 10.9", "VRd,s = Asw z fywd cot θ / s; VRd,max = αcw bw z ν1 fcd / (cot θ + tan θ); fywd = fyk/γm; z = 0.9 d", "", 72, "verified"),
    "rho_w_min": (IRC112, "Cl. 10.3.3.5, Eq. 10.20; Cl. 16.5.2, Eq. 16.5", "ρw,min = 0.072 √fck / fyk", "", 76, "verified"),
    "s_max": (IRC112, "Cl. 16.5.2(7), Eq. 16.6", "Link spacing ≤ 0.75 d (1 + cot α) = 0.75 d for vertical links", "", 149, "verified"),
    "as_min": (IRC112, "Cl. 16.5.1.1, Eq. 16.1", "As,min = 0.26 fctm/fyk bt d ≥ 0.0013 bt d", "", 145, "verified"),
    "steel_stress": (IRC112, "Cl. 12.2.2", "Steel stress ≤ 0.8 fyk under the rare combination", "", 100, "verified"),
    "crack_tables": (IRC112, "Cl. 12.3.6, Tables 12.2 and 12.3", "Bar size and spacing limits for wk = 0.3 mm, steel stress 160 to 320 MPa", "", 107, "verified"),
    "cover": (IRC112, "Cl. 14.3.2, Table 14.2", "Minimum cover: moderate 40 mm, severe 45, very severe 50, extreme 75", "40 mm", 120, "verified"),
    "effective_width": (IRC112, "Annexure B-3, Cl. B3.2", "Effective width bef = α a (1 − a/l0) + b1, α from the table (continuous slab)", "", 240, "verified"),
    "poisson": (IRC112, "Annexure B-3, Cl. B3.1", "Poisson's ratio 0.2 may be assumed for concentrated loads on slabs", "0.2", 240, "verified"),
    # --------------------------------------------------- crash barrier ----
    "barrier_type": (IRC5, "Cl. 109.6.1, 109.6.4, 109.7.2.1", "Crash barriers on all high-level bridges; no flexible or semi-rigid barrier where there is no footpath; railings are not for stopping vehicles", "", 39, "verified"),
    "barrier_shape": (IRC5, "Cl. 109.6.3, Fig. 2", "RCC barrier for bridges without footpath: 450 mm base, 175 mm top, 1100 mm above the road, 100 mm in from the deck edge", "450 / 1100 mm", 40, "verified"),
    "barrier_load": (IRC6, "Cl. 206.6, Tables 9 and 10", "P-1 normal containment: 100 kN over 1.0 m at the top of the panel; shear 80 L kN per panel", "100 kN, 80 kN/m", 28, "verified"),
    "barrier_detail": (IRC6, "Cl. 206.6, Table 10 notes (i) to (ix)", "Panels 2.0 m to 3.5 m, 20 mm gaps down to 25 mm above the road; secondary steel and outer face steel at least 50%; bars at 200 mm or less", "", 28, "verified"),
    "accidental": (IRC6 + ", " + IRC112, "Table B.2; Cl. 6.4.2.8, Fig. 6.2", "Accidental combination: 1.0 DL + 0.2 LL + 1.0 collision; γc = 1.2, γs = 1.0", "", 93, "verified"),
    # ------------------------------------------------ methods, not code ----
    "pigeaud": ("Method", "Pigeaud's method", "Moment coefficients for a panel supported on four sides (IRC 112 B3.1 allows any rational method)", "", None, "method"),
    "courbon": ("Method", "Courbon's method", "Load sharing between girders (IRC 6 Annex A Note 7 asks for any rational method)", "", None, "method"),
    "is456_flexure": ("Method", "IS 456 Annex G", "Mu = 0.87 fy Ast d (1 − Ast fy/(b d fck)); limiting depth with 0.138 fck b d² (Fe 415); close to IRC 112 Annexure A2.9", "", None, "method"),
}

# Effective width coefficient α, continuous slab (IRC 112:2020 Annexure B-3, p. 241)
ALPHA_RATIO = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 2.0]
ALPHA_CONT = [0.40, 0.80, 1.16, 1.44, 1.68, 1.84, 1.96, 2.08, 2.16, 2.24, 2.28, 2.36, 2.40, 2.48, 2.48, 2.52, 2.56, 2.60, 2.60, 2.60]

# Crack control, wk = 0.3 mm (IRC 112:2020 Tables 12.2 and 12.3, p. 107)
CRACK_STRESS = [160, 200, 240, 280, 320]
CRACK_MAX_DIA = [32, 25, 16, 12, 10]
CRACK_MAX_SPACING = [300, 250, 200, 150, 100]

# IRC 112:2020 Table 6.5 (p. 30)
TABLE_6_5 = {15: (1.6, 27), 20: (1.9, 29), 25: (2.2, 30), 30: (2.5, 31), 35: (2.8, 32), 40: (3.0, 33),
             45: (3.3, 34), 50: (3.5, 35), 55: (3.7, 36), 60: (4.0, 37)}


def ref(key):
    """Citation for the report, e.g. 'IRC 112:2020 Cl. 10.3.2, Eq. 10.1 to 10.3'."""
    if key == "accidental":
        return "IRC 6:2017 Table B.2; IRC 112:2020 Cl. 6.4.2.8, Fig. 6.2"
    code, clause = CLAUSES[key][0], CLAUSES[key][1]
    return clause if code == "Method" else f"{code} {clause}"


def register_markdown():
    """The register as a markdown table, for the project folder (keep it private)."""
    rows = ["| Key | Code | Clause | Provision | Value used | Page | Status |", "|---|---|---|---|---|---|---|"]
    for k, (code, cl, text, val, page, status) in CLAUSES.items():
        rows.append(f"| {k} | {code} | {cl} | {text} | {val} | {page or '–'} | {status} |")
    return "\n".join(rows) + "\n"
