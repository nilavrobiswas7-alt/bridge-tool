"""Code provisions (IRC 6:2017 loads, IRC 112:2020 concrete design) used by the engine.

Values and clause numbers come from the register in clauses.py, which was
checked against the printed codes on 24 Dec 2026.
"""
import math
import numpy as np
try:
    from . import clauses as C
except ImportError:
    import clauses as C

# ---------------------------------------------------------------- IRC 6 -----
CLASS_AA_TRACKED = {
    "total_load": 700.0,      # kN per vehicle
    "track_length": 3.6,      # contact length along traffic (m)
    "track_width": 0.85,      # each track (m)
    "track_cc": 2.05,         # centre-to-centre of tracks (m)
    "clearance_kerb": 1.2,    # IRC 6:2017 Annex A Fig. A-1 Note 4
    "min_carriageway": 5.3,   # same note
    "clause": C.ref("class_aa"),
}

LOAD_FACTORS_ULS = {"dead": 1.35, "surfacing": 1.75, "live": 1.5, "clause": C.ref("uls_basic")}
LOAD_FACTORS_SLS = {"dead": 1.0, "surfacing": 1.2, "live_rare": 1.0, "live_qp": 0.0, "clause": C.ref("sls")}


def impact_tracked(span: float) -> float:
    """Impact fraction for Class AA / 70R tracked vehicles. IRC 6:2017 Cl. 208.3 (RCC).

    25% up to 5 m, reducing linearly to 10% at 9 m, 10% beyond.
    """
    if span <= 5.0:
        return 0.25
    if span >= 9.0:
        return 0.10
    return 0.25 - (span - 5.0) * (0.15 / 4.0)


# --------------------------------------------------- Effective width -------
# Coefficient alpha for effective width, continuous slab: IRC 112:2020 Annexure B-3
_ALPHA_RATIO = np.array(C.ALPHA_RATIO)
_ALPHA_CONT = np.array(C.ALPHA_CONT)


def alpha_continuous(ratio: float) -> float:
    return float(np.interp(ratio, _ALPHA_RATIO, _ALPHA_CONT))


# --------------------------------------------------------------- IRC 112 ----
def fctm(fck: float) -> float:
    """Mean axial tensile strength, IRC 112:2020 Table 6.5 (formula only off the table)."""
    return C.TABLE_6_5[int(fck)][0] if int(fck) in C.TABLE_6_5 else 0.259 * fck ** (2 / 3)


def ecm(fck: float) -> float:
    """Secant modulus of concrete in GPa, IRC 112:2020 Table 6.5 (quartzite/granite aggregate)."""
    return float(C.TABLE_6_5[int(fck)][1]) if int(fck) in C.TABLE_6_5 else 22 * ((fck + 10) / 10) ** 0.3


def fcd(fck: float) -> float:
    """Design compressive strength 0.67 fck / 1.5. IRC 112 Cl. 6.4.2.8."""
    return 0.67 * fck / 1.5


def xu_max_ratio(fyk: float) -> float:
    """Limiting neutral-axis depth ratio (IS 456 form used in the textbook)."""
    return {250: 0.53, 415: 0.48, 500: 0.46}.get(int(fyk), 0.46)


def ast_singly(Mu_kNm: float, b_mm: float, d_mm: float, fck: float, fyk: float) -> float:
    """Tension steel from Mu = 0.87 fy Ast d (1 - Ast fy / (b d fck)).

    Rectangular stress block as used in the textbook (IS 456 Annex G form);
    IRC 112 Cl. 8.2 gives practically the same result for fck <= 60.
    """
    Mu = Mu_kNm * 1e6
    a = 0.87 * fyk * fyk / (b_mm * fck)
    bq = -0.87 * fyk * d_mm
    disc = bq * bq - 4 * a * Mu
    if disc < 0:
        raise ValueError("A section is too shallow for its bending moment. Increase the slab thickness or girder depth.")
    return (-bq - math.sqrt(disc)) / (2 * a)


def vrdc(fck: float, bw_mm: float, d_mm: float, Asl_mm2: float) -> dict:
    """Shear resistance without shear reinforcement. IRC 112 Cl. 10.3.2, Eq. 10.1-10.2."""
    k = min(1 + math.sqrt(200 / d_mm), 2.0)
    rho = min(Asl_mm2 / (bw_mm * d_mm), 0.02)
    v1 = 0.12 * k * (80 * rho * fck) ** 0.33
    vmin = 0.031 * k ** 1.5 * fck ** 0.5
    v = max(v1, vmin)
    return {"k": k, "rho": rho, "v": v, "vmin": vmin,
            "VRdc": v * bw_mm * d_mm / 1e3}


def shear_links(VEd_kN: float, fck: float, fyk: float, bw_mm: float, d_mm: float,
                Asw_mm2: float) -> dict:
    """Vertical links by the variable strut-angle method. IRC 112 Cl. 10.3.3.2.

    When VEd > VRd,c the links carry the whole shear (no concrete term).
    fywd = fyk/1.15 (Cl. 10.3.3.2) and nu1 = 0.6(1 - fck/310) (Eq. 10.6); 1 <= cot theta <= 2.5 (Cl. 10.2.2.2).
    """
    z = 0.9 * d_mm
    nu1 = 0.6 * (1 - fck / 310)
    C = 1.0 * bw_mm * z * nu1 * fcd(fck) / 1e3     # kN, alpha_cw = 1
    r = C / VEd_kN                                  # need cot + tan <= r
    if r < 2.0:
        return {"ok": False, "C": C, "msg": "Web crushes even at 45 deg: increase b_w or depth."}
    cot = min(2.5, (r + math.sqrt(r * r - 4)) / 2)
    fywd = 0.87 * fyk
    s = Asw_mm2 * z * fywd * cot / (VEd_kN * 1e3)
    VRdmax = C / (cot + 1 / cot)
    rho_min = 0.072 * math.sqrt(fck) / fyk          # IRC 112:2020 Eq. 10.20 / 16.5
    s_min_steel = Asw_mm2 / (rho_min * bw_mm)
    s_max = min(0.75 * d_mm, s_min_steel)           # IRC 112:2020 Cl. 16.5.2(7)
    s_prov = math.floor(min(s, s_max) / 25) * 25
    return {"ok": True, "z": z, "nu1": nu1, "cot": cot, "s_req": s, "s_max": s_max,
            "s_prov": s_prov, "VRdmax": VRdmax,
            "VRds": Asw_mm2 * z * fywd * cot / s_prov / 1e3}


def as_min(fck, fyk, bt_mm, d_mm):
    """Minimum tension steel. IRC 112:2020 Cl. 16.5.1.1, Eq. 16.1."""
    return max(0.26 * fctm(fck) / fyk * bt_mm * d_mm, 0.0013 * bt_mm * d_mm)


# Crack control without direct calculation, wk = 0.3 mm: IRC 112:2020 Tables 12.2 and 12.3
def crack_limits(sigma_s: float) -> tuple[float, float]:
    """Largest bar size and spacing allowed. Below 160 MPa the 160 MPa row applies;
    above 320 MPa the tables give no value, so nothing is allowed (returns 0, 0)."""
    if sigma_s > C.CRACK_STRESS[-1]:
        return 0.0, 0.0
    return (float(np.interp(sigma_s, C.CRACK_STRESS, C.CRACK_MAX_DIA)),
            float(np.interp(sigma_s, C.CRACK_STRESS, C.CRACK_MAX_SPACING)))
