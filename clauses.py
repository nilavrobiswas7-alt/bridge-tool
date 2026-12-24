"""Register of every code provision the engine uses, checked against the
printed codes the user supplied: IRC 6:2017 and IRC 112:2020.

Each entry: code, clause, what it gives, the value used, printed page, and
whether it was checked against the printed text ("verified") or is a
textbook / IS 456 method the codes do not state ("method").
The report cites these entries, so a clause number is written once, here.
"""

IRC6, IRC112 = "IRC 6:2017", "IRC 112:2020"

CLAUSES = {
    # ------------------------------------------------------------ IRC 6 ----
    "unit_weights": (IRC6, "Cl. 203", "Unit weights: concrete (cement-reinforced) 2.5 t/m³, concrete (asphalt) 2.2 t/m³", "25 kN/m³, 22 kN/m³", 8, "verified"),
    "class_aa": (IRC6, "Cl. 204.1, Annex A Fig. A-1", "Class AA tracked: 700 kN on two tracks 0.85 m × 3.6 m, 1.2 m apart (2.05 m c/c)", "700 kN", 86, "verified"),
    "kerb_clearance": (IRC6, "Annex A, Fig. A-1 Note 4", "Class AA needs carriageway ≥ 5.3 m; kerb to track clearance C = 1.2 m", "1.2 m", 86, "verified"),
    "impact_aa": (IRC6, "Cl. 208.3", "Impact, tracked vehicle: 25% up to 5 m span, linearly to 10% at 9 m; RCC 10% from 9 m to 40 m", "25% / 10%", 31, "verified"),
    "impact_span": (IRC6, "Cl. 208.5 Note", "Impact span for a deck slab or cross girder is the effective span of that member", "", 32, "verified"),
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
    code, clause = CLAUSES[key][0], CLAUSES[key][1]
    return clause if code == "Method" else f"{code} {clause}"


def register_markdown():
    """The register as a markdown table, for the project folder (keep it private)."""
    rows = ["| Key | Code | Clause | Provision | Value used | Page | Status |", "|---|---|---|---|---|---|---|"]
    for k, (code, cl, text, val, page, status) in CLAUSES.items():
        rows.append(f"| {k} | {code} | {cl} | {text} | {val} | {page or '–'} | {status} |")
    return "\n".join(rows) + "\n"
