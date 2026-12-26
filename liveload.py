"""IRC 6:2017 live loads: vehicles, lane combinations and their effects on each member.

Vehicles (all loads in kN, lengths in m):
  Class AA tracked   Annex A Fig. A-1      700 kN on two tracks 0.85 x 3.6 m, 2.05 m c/c
  Class AA wheeled   Annex A Fig. A-1      two 200 kN axles 1.2 m apart, four wheels per axle
  Class 70R tracked  Cl. 204.1 Fig. 1      700 kN on two tracks 0.84 x 4.57 m, outer width 2.90 m
  Class 70R wheeled  Cl. 204.1 Fig. 1      seven axles, 1000 kN; bogie 2 x 200 kN at 1.22 m (Note 3)
  Class A train      Cl. 204.1 Fig. 2      eight axles, 554 kN; wheels 1.8 m c/c; Table 2 contact areas

Lane combinations follow Table 6; reduction for more than two lanes follows Table 8 (Cl. 205).
Each member is loaded with the arrangement that gives it the largest effect.
"""
from dataclasses import dataclass, field
import math
import numpy as np


# --------------------------------------------------------------- vehicles ---
@dataclass
class Vehicle:
    key: str
    name: str
    kind: str                      # tracked | wheeled | classA
    axles: list                    # (x from front, load kN, contact length along traffic, contact width or None)
    lines: list                    # (centre from the vehicle's left outer edge, contact width, share of axle load)
    width: float                   # outer width, edge to edge
    kerb: float                    # least clearance from kerb face to outer edge
    follow: float = 1000.0         # least gap from rear axle to the next vehicle's front axle
    ref: str = ""
    heavy: bool = True             # Class 70R / AA (occupies two lanes, Table 6 Note 2)
    note: str = ""

    @property
    def total(self):
        return sum(a[1] for a in self.axles)

    def impact(self, L):
        """Impact fraction for span L. IRC 6:2017 Cl. 208.2 (Class A) and 208.3 (Class AA / 70R), RCC."""
        if self.kind == "tracked":
            if L <= 5:
                return 0.25
            if L < 9:
                return 0.25 - 0.15 * (L - 5) / 4
            return 0.10
        if self.kind == "wheeled":
            return 0.25 if L <= 12 else 4.5 / (6 + L)
        return 4.5 / (6 + min(max(L, 3.0), 45.0))          # Class A, Fig. 9 range 3-45 m

    def impact_text(self):
        return {"tracked": "tracked: 25% up to 5 m, to 10% at 9 m, 10% beyond (Cl. 208.3)",
                "wheeled": "wheeled: 25% up to 12 m, then 4.5/(6+L) (Cl. 208.3)",
                "classA": "4.5/(6+L), L from 3 to 45 m (Cl. 208.2)"}[self.kind]


def _cum(xs):
    out, s = [0.0], 0.0
    for d in xs:
        s += d
        out.append(round(s, 4))
    return out


_R70W_X = _cum([3.96, 1.52, 2.13, 1.37, 3.05, 1.37])
_A_X = _cum([1.1, 3.2, 1.2, 4.3, 3.0, 3.0, 3.0])
_A_P = [27, 27, 114, 114, 68, 68, 68, 68]
_A_B = {27: 0.15, 114: 0.25, 68: 0.20}               # Table 2, along traffic
_A_W = {27: 0.20, 114: 0.50, 68: 0.38}               # Table 2, across traffic

VEHICLES = {
    "AA_T": Vehicle("AA_T", "Class AA tracked", "tracked", [(1.8, 700.0, 3.6, None)],
                    [(0.425, 0.85, 0.5), (2.475, 0.85, 0.5)], 2.90, 1.2, 90.0,
                    "IRC 6:2017 Cl. 204.1, Annex A Fig. A-1"),
    "AA_W": Vehicle("AA_W", "Class AA wheeled", "wheeled", [(0.0, 200.0, 0.15, None), (1.2, 200.0, 0.15, None)],
                    [(0.15, 0.30, 0.1875), (0.60, 0.30, 0.3125), (1.75, 0.30, 0.3125), (2.20, 0.30, 0.1875)],
                    2.35, 1.2, 90.0, "IRC 6:2017 Annex A Fig. A-1",
                    note="Wheel loads 37.5 / 62.5 / 62.5 / 37.5 kN per axle; wheel centres 2.05 m (outer) and 1.15 m (inner) "
                         "apart, overall 2.35 m, as dimensioned on the elevation; tyres 0.30 x 0.15 m."),
    "R70_T": Vehicle("R70_T", "Class 70R tracked", "tracked", [(2.285, 700.0, 4.57, None)],
                     [(0.42, 0.84, 0.5), (2.48, 0.84, 0.5)], 2.90, 1.2, 90.0, "IRC 6:2017 Cl. 204.1, Fig. 1"),
    "R70_W": Vehicle("R70_W", "Class 70R wheeled", "wheeled",
                     [(x, p, 0.61, None) for x, p in zip(_R70W_X, [80, 120, 120, 170, 170, 170, 170])],
                     [(0.43, 0.86, 0.5), (2.36, 0.86, 0.5)], 2.79, 1.2, 30.0, "IRC 6:2017 Cl. 204.1, Fig. 1"),
    "A": Vehicle("A", "Class A", "classA", [(x, float(p), _A_B[p], _A_W[p]) for x, p in zip(_A_X, _A_P)],
                 [(0.25, 0.50, 0.5), (2.05, 0.50, 0.5)], 2.30, 0.15, 18.5,
                 "IRC 6:2017 Cl. 204.1, Fig. 2, Tables 2 and 3", heavy=False),
}

# Local groups for slab, cantilever and cross girders (heaviest part of each vehicle)
BOGIE_70R = Vehicle("R70_B", "Class 70R wheeled, bogie", "wheeled", [(0.0, 200.0, 0.61, None), (1.22, 200.0, 0.61, None)],
                    VEHICLES["R70_W"].lines, 2.79, 1.2, 1000.0, "IRC 6:2017 Fig. 1, Note 3 (max. bogie load 40 t)")

HEAVY = ("AA_T", "AA_W", "R70_T", "R70_W")


def local_vehicle(key):
    return BOGIE_70R if key == "R70_W" else VEHICLES[key]


# ----------------------------------------------------- lane combinations ----
def class_a_gap(cw):
    """Clearance g between two Class A vehicles, IRC 6:2017 Table 3."""
    if cw <= 5.3:
        return 0.4
    if cw < 6.1:
        return 0.4 + 0.8 * (cw - 5.3) / 0.8
    return 1.2


def gap_between(v1, v2, cw):
    if not v1.heavy and not v2.heavy:
        return class_a_gap(cw)
    return 1.2                      # Fig. 1 Note 5: passing vehicles 1.2 m apart


@dataclass
class Combo:
    name: str
    vehicles: list                 # keys, packed from the left kerb in this order
    lanes: int                     # design lanes loaded (Table 8 reduction)
    reduction: float = 1.0


def combinations(cw, heavy=HEAVY, class_a=True):
    """Live load combinations for carriageway width cw. IRC 6:2017 Table 6 and Table 8."""
    out = []
    if cw < 9.6:                                  # two design lanes
        out += [Combo(f"One {VEHICLES[h].name}", [h], 2) for h in heavy]
        if class_a:
            out.append(Combo("Two lanes of Class A", ["A", "A"], 2))
    elif cw < 13.1:                               # three design lanes
        for h in heavy:
            if class_a:
                out.append(Combo(f"{VEHICLES[h].name} + one lane of Class A", [h, "A"], 3, 0.9))
                out.append(Combo(f"Class A + {VEHICLES[h].name}", ["A", h], 3, 0.9))
            out.append(Combo(f"One {VEHICLES[h].name}", [h], 2))      # Table 8 Note 1: two-lane check
        if class_a:
            out.append(Combo("Three lanes of Class A", ["A", "A", "A"], 3, 0.9))
            out.append(Combo("Two lanes of Class A", ["A", "A"], 2))
    else:
        raise ValueError("Carriageway of 13.1 m or more is outside the scope of this version.")
    return [c for c in out if fits(c, cw)]


def required_width(keys, cw):
    vs = [VEHICLES[k] for k in keys]
    w = vs[0].kerb + sum(v.width for v in vs) + vs[-1].kerb
    w += sum(gap_between(a, b, cw) for a, b in zip(vs, vs[1:]))
    return w


def fits(combo, cw):
    return required_width(combo.vehicles, cw) <= cw + 1e-9


def placements(keys, cw, step=0.05, local=False):
    """All transverse placements of the vehicle group, as lists of (vehicle, left edge y).
    y is measured from the bridge axis; the left kerb face is at -cw/2."""
    vs = [local_vehicle(k) if local else VEHICLES[k] for k in keys]
    slack = cw - required_width(keys, cw)
    if slack < -1e-9:
        return []
    n = max(1, int(round(slack / step)))
    out = []
    for i in range(n + 1):
        t = slack * i / n
        y = -cw / 2 + vs[0].kerb + t
        group = []
        for j, v in enumerate(vs):
            if j:
                y += vs[j - 1].width + gap_between(vs[j - 1], v, cw)
            group.append((v, y))
        out.append(group)
    return out


def lines_of(group):
    """Wheel or track lines: (y centre, contact width, share, vehicle)."""
    return [(y0 + yc, w, f, v) for v, y0 in group for yc, w, f in v.lines]


# ------------------------------------------------- longitudinal effects ----
def _train(v, L):
    """Axle list (x, P) including following vehicles that can be on span L."""
    ax = [(x, p) for x, p, _, _ in v.axles]
    length = ax[-1][0] - ax[0][0]
    out, k = list(ax), 1
    while k * (length + v.follow) < L:
        out += [(x + k * (length + v.follow), p) for x, p in ax]
        k += 1
    return out


def _points(v, L, pieces=20):
    """Point loads for one vehicle: tracks split into pieces."""
    if v.kind == "tracked":
        x0, P, lt, _ = v.axles[0]
        return [(x0 - lt / 2 + lt * (i + 0.5) / pieces, P / pieces) for i in range(pieces)]
    return _train(v, L)


def max_moment(v, L, n=400):
    """Largest bending moment of a simply supported span L (kN·m) and where the vehicle stands."""
    if v.kind == "tracked":
        P, lt = v.axles[0][1], v.axles[0][2]
        l = min(lt, L)
        Pe = P * l / lt
        return Pe * (L / 4 - l / 8), "track centred at mid-span"
    pts = _points(v, L)
    span = pts[-1][0] - pts[0][0]
    best, where = 0.0, ""
    for i in range(n + 1):
        shift = -span + (L + span) * i / n
        loads = [(x + shift, p) for x, p in pts if 0 <= x + shift <= L]
        if not loads:
            continue
        RA = sum(p * (L - x) for x, p in loads) / L
        for xs, _ in loads:
            M = RA * xs - sum(p * (xs - x) for x, p in loads if x < xs)
            if M > best:
                best, where = M, f"axle at {xs:.2f} m from the support"
    return best, where


def max_support_reaction(v, L, n=400):
    """Largest support reaction from the vehicle on span L (kN)."""
    if v.kind == "tracked":
        P, lt = v.axles[0][1], v.axles[0][2]
        l = min(lt, L)
        return P * l / lt * (L - l / 2) / L
    pts = _points(v, L)
    best = 0.0
    for direction in (1, -1):
        p2 = [(direction * (x - pts[0][0]), p) for x, p in pts]
        p2 = [(x - min(q for q, _ in p2), p) for x, p in p2]
        for i in range(n + 1):
            shift = L * i / n
            R = sum(p * (L - (x + shift)) / L for x, p in p2 if 0 <= x + shift <= L)
            best = max(best, R)
    return best


def midspan_deflection_factor(v, L, n=200):
    """max over positions of  sum P_k * f(a_k) where midspan deflection = factor / (E I).
    For a point load P at a (a <= L/2): delta_mid = P a (3L^2 - 4a^2) / 48."""
    pts = _points(v, L)
    span = pts[-1][0] - pts[0][0]
    best = 0.0
    for i in range(n + 1):
        shift = -span + (L + span) * i / n
        s = 0.0
        for x, p in pts:
            a = x + shift
            if 0 <= a <= L:
                a = min(a, L - a)
                s += p * a * (3 * L * L - 4 * a * a) / 48
        best = max(best, s)
    return best


def cross_girder_load(v, a, n=400):
    """Largest load one wheel/track line brings to a cross girder, per unit share (kN of axle load).
    Panels act simply supported between cross girders spaced a apart."""
    if v.kind == "tracked":
        P, lt = v.axles[0][1], v.axles[0][2]
        h = lt / 2
        if h <= a:
            return P * (1 - h / (2 * a))
        return P * a / lt          # track longer than two bays: only the part within +-a counts
    ax = [(x, p) for x, p, _, _ in v.axles]
    span = ax[-1][0] - ax[0][0]
    best = 0.0
    for i in range(n + 1):
        x0 = -a + (span + 2 * a) * i / n
        best = max(best, sum(p * max(0.0, 1 - abs(x - x0) / a) for x, p in ax))
    return best


# --------------------------------------------------- transverse analyses ----
def courbon(xs, loads):
    """Reactions of girders at xs for loads [(P, y)], rigid deck (Courbon)."""
    n, sx2 = len(xs), sum(x * x for x in xs)
    P = sum(p for p, _ in loads)
    if P == 0:
        return [0.0] * n
    e = sum(p * y for p, y in loads) / P
    return [P * (1 / n + e * x / sx2) for x in xs]


def lever(xs, P, y):
    """Reactions from a load P at y, slab simply supported between girders, cantilevering outside."""
    R = [0.0] * len(xs)
    if y <= xs[0]:
        s = xs[1] - xs[0]
        R[0] += P * (1 + (xs[0] - y) / s); R[1] -= P * (xs[0] - y) / s
        return R
    if y >= xs[-1]:
        s = xs[-1] - xs[-2]
        R[-1] += P * (1 + (y - xs[-1]) / s); R[-2] -= P * (y - xs[-1]) / s
        return R
    for i in range(len(xs) - 1):
        if xs[i] <= y <= xs[i + 1]:
            s = xs[i + 1] - xs[i]
            R[i] += P * (xs[i + 1] - y) / s; R[i + 1] += P * (y - xs[i]) / s
            return R
    return R


# ------------------------------------------------------ plate (Pigeaud) -----
_M = np.arange(1, 400, 2)[:, None]
_N = np.arange(1, 400, 2)[None, :]


def plate_coeffs(B, L, xi, eta, u, v):
    """Moment coefficients (m1, m2) at the panel centre for a unit load spread over u x v
    centred at (xi, eta), simply supported plate B x L, Poisson 0 (Navier series)."""
    m, n = _M, _N
    q = (16 / (np.pi ** 2 * m * n * u * v) * np.sin(m * np.pi * xi / B) * np.sin(n * np.pi * eta / L)
         * np.sin(m * np.pi * u / (2 * B)) * np.sin(n * np.pi * v / (2 * L)))
    s = np.sin(m * np.pi / 2) * np.sin(n * np.pi / 2)
    den = np.pi ** 2 * ((m / B) ** 2 + (n / L) ** 2) ** 2
    return float((q * (m / B) ** 2 / den * s).sum()), float((q * (n / L) ** 2 / den * s).sum())


def _clip(c, size, lo, hi):
    a, b = max(c - size / 2, lo), min(c + size / 2, hi)
    return (a + b) / 2, max(b - a, 0.0)


def panel_moment(B, L, patches, mu):
    """Moments per unit width at the panel centre, kN·m/m: patches = [(x across, y along, P, u, v)]
    in panel coordinates (0..B, 0..L). Parts outside the panel are cut off with their load."""
    Mx = My = 0.0
    for x, y, P, u, v in patches:
        xc, uc = _clip(x, u, 0, B)
        yc, vc = _clip(y, v, 0, L)
        if uc <= 1e-6 or vc <= 1e-6:
            continue
        Pc = P * uc * vc / (u * v)
        m1, m2 = plate_coeffs(B, L, xc, yc, uc, vc)
        Mx += Pc * (m1 + mu * m2)
        My += Pc * (m2 + mu * m1)
    return Mx, My


def slab_patches(v, wc, cw=None, with_neighbour=False):
    """Dispersed contact areas of one vehicle's local group, relative to its left edge and front axle:
    (y across, x along, P, u across, v along). 45° through the wearing coat (IRC 112 B3.4)."""
    out = []
    for x, P, b, w in v.axles:
        for yc, lw, f in v.lines:
            ww = w if w is not None else lw
            out.append((yc, x, P * f, ww + 2 * wc, b + 2 * wc))
    if with_neighbour and v.key == "A" and cw is not None:
        off = v.width + class_a_gap(cw)
        out += [(y + off, x, P, u, vv) for y, x, P, u, vv in out]
    return out


def slab_live_moment(v, B, L, wc, mu, cw, n_pos=13):
    """Largest short-span moment in an interior panel from vehicle v (no impact, no continuity),
    trying the load arrangements that matter. Returns (Mx, My, description)."""
    groups = [slab_patches(v, wc)]
    if v.key == "A" and cw - 2 * v.kerb >= 2 * v.width + class_a_gap(cw):
        groups.append(slab_patches(v, wc, cw, True))
    best = (0.0, 0.0, "")
    for gi, pts in enumerate(groups):
        ys = sorted({p[0] for p in pts}); xs = sorted({p[1] for p in pts})
        cands = []
        for p in pts:                                       # each patch centred in the panel
            cands.append((B / 2 - p[0], L / 2 - p[1]))
        Pt = sum(p[2] for p in pts)
        yg = sum(p[0] * p[2] for p in pts) / Pt; xg = sum(p[1] * p[2] for p in pts) / Pt
        cands.append((B / 2 - yg, L / 2 - xg))              # group centred
        for dy, dx in cands:
            Mx, My = panel_moment(B, L, [(y + dy, x + dx, P, u, vv) for y, x, P, u, vv in pts], mu)
            if Mx > best[0]:
                best = (Mx, My, "two Class A vehicles side by side" if gi else "")
    return best


def slab_live_shear(v, l0, bpanel, wc, t, alpha_fn, n_alpha_ratio):
    """Largest shear per metre at the girder face (no impact), effective width method
    (IRC 112 Annexure B-3, B3.2(1)). The wheel line next to the face has its spread just inside it."""
    alpha = alpha_fn(n_alpha_ratio)
    best, info = 0.0, None
    for mirror in (False, True):
        lines = [((v.width - yc) if mirror else yc, w, f) for yc, w, f in v.lines]
        lines.sort()
        for k0, (y0, w0, f0) in enumerate(lines):
            disp0 = w0 + 2 * (wc + t)
            a0 = disp0 / 2
            total = 0.0
            for y, w, f in lines[k0:]:
                a = a0 + (y - y0)
                if a >= l0:
                    continue
                # axles in this line (along traffic) and their effective widths, overlapping ones merged
                groups = []
                for x, P, b, _ in v.axles:
                    b1 = b + 2 * wc
                    be = alpha * a * (1 - a / l0) + b1
                    groups.append([x - be / 2, x + be / 2, P * f])
                groups.sort()
                merged = [groups[0]]
                for g in groups[1:]:
                    if g[0] <= merged[-1][1]:
                        merged[-1][1] = max(merged[-1][1], g[1]); merged[-1][2] += g[2]
                    else:
                        merged.append(g)
                per_m = max(g[2] / (g[1] - g[0]) for g in merged)
                total += per_m * (l0 - a) / l0
            if total > best:
                best, info = total, (a0, alpha)
    return best, info


def cantilever_live(v, p_clear, wc, kerb_clear=None):
    """Live load moment and shear per metre at the girder face of the cantilever (no impact).
    p_clear = distance from girder face to kerb face. Effective width 1.2 a + b1 (IRC 112 B3.2(2)).
    Returns (M, V, a of the outer line, load on the cantilever)."""
    c = v.kerb if kerb_clear is None else kerb_clear
    M = V = 0.0
    a_out, load = None, 0.0
    for yc, w, f in v.lines:
        u = w + 2 * wc
        a = p_clear - (c + yc)                 # from girder face, positive towards the kerb
        lo, hi = max(a - u / 2, 0.0), min(a + u / 2, p_clear)
        if hi <= lo:
            continue
        frac = (hi - lo) / u
        ac = (lo + hi) / 2
        groups = []
        for x, P, b, ww in v.axles:
            be = 1.2 * ac + b + 2 * wc
            groups.append([x - be / 2, x + be / 2, P * f * frac])
        groups.sort()
        merged = [groups[0]]
        for g in groups[1:]:
            if g[0] <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], g[1]); merged[-1][2] += g[2]
            else:
                merged.append(g)
        gmax = max(merged, key=lambda g: g[2] / (g[1] - g[0]))
        per_m = gmax[2] / (gmax[1] - gmax[0])
        M += per_m * ac
        V += per_m
        load += gmax[2]
        a_out = ac if a_out is None else max(a_out, ac)
    return M, V, a_out, load
