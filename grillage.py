"""A small grillage solver: the same model as the STAAD file, solved in Python.

It lets the tool check Courbon's distribution by itself on every run, and the
STAAD Pro run confirms it independently.
Nodes carry 3 DOFs: w (vertical), theta_x, theta_z. Members are grid beams
with bending (EI) and St Venant torsion (GJ).
"""
import math
import numpy as np
from .inputs import BridgeInput
from .staad import _tee_props
from . import irc


def _member_k(EI, GJ, L):
    a = EI / L ** 3
    k = np.zeros((6, 6))
    b = np.array([[12, 6 * L, -12, 6 * L], [6 * L, 4 * L * L, -6 * L, 2 * L * L],
                  [-12, -6 * L, 12, -6 * L], [6 * L, 2 * L * L, -6 * L, 4 * L * L]]) * a
    idx = [0, 2, 3, 5]                       # w1, slope1, w2, slope2
    for i in range(4):
        for j in range(4):
            k[idx[i], idx[j]] = b[i, j]
    t = GJ / L
    k[1, 1] = k[4, 4] = t
    k[1, 4] = k[4, 1] = -t
    return k


def _T(c, s):
    T = np.zeros((6, 6))
    for o in (0, 3):
        T[o, o] = 1
        T[o + 1, o + 1], T[o + 1, o + 2] = c, s      # torsion   = c qx + s qz
        T[o + 2, o + 1], T[o + 2, o + 2] = -s, c     # dw/dxi    = -s qx + c qz
    return T


def solve_grillage(inp: BridgeInput, tracks: list[float], G_ratio: float = 0.43):
    """Class AA at mid-span, tracks at transverse positions `tracks` (from bridge axis).

    Returns the live-load mid-span moment in each girder (kN·m, no impact)
    and the share of the total.
    """
    E = inp.Ec_gpa * 1e6
    G = G_ratio * E
    n, s, L, a = inp.n_girders, inp.girder_spacing, inp.span, inp.cross_girder_spacing
    k = max(1, math.ceil(a / 0.5)); dx = a / k; nx = round(L / dx)
    zs = [j * s for j in range(n)]
    node = lambda i, j: i * n + j
    N = (nx + 1) * n
    K = np.zeros((3 * N, 3 * N)); F = np.zeros(3 * N)
    t, D = inp.slab_thickness, inp.girder_depth
    members = []
    for j in range(n):
        bf = (s / 2 + inp.overhang) if j in (0, n - 1) else s
        A, Iz, Iy, Ix = _tee_props(bf, inp.girder_width, D, t)
        for i in range(nx):
            members.append((node(i, j), node(i + 1, j), E * Iz, G * Ix, dx, 1.0, 0.0, ("g", j, i)))
    cg = {round(x / dx) for x in np.arange(0, L + 1e-9, a)}
    for i in range(nx + 1):
        if i in cg:
            A, Iz, Iy, Ix = _tee_props(dx, inp.cross_girder_width, inp.cross_girder_depth, t)
        else:
            Iz, Ix = dx * t ** 3 / 12, dx * t ** 3 / 6
        for j in range(n - 1):
            members.append((node(i, j), node(i, j + 1), E * Iz, G * Ix, s, 0.0, 1.0, ("t", i, j)))
    kloc = {}
    for m in members:
        n1, n2, EI, GJ, Lm, c, sn, tag = m
        kl = _member_k(EI, GJ, Lm); T = _T(c, sn)
        kg = T.T @ kl @ T
        dofs = [3 * n1, 3 * n1 + 1, 3 * n1 + 2, 3 * n2, 3 * n2 + 1, 3 * n2 + 2]
        K[np.ix_(dofs, dofs)] += kg
        kloc[tag] = (kl, T, dofs)

    # Loads: each track spread over the stations within its 3.6 m length
    AA = irc.CLASS_AA_TRACKED
    lo, hi = L / 2 - AA["track_length"] / 2, L / 2 + AA["track_length"] / 2
    st = [i for i in range(nx + 1) if lo - 1e-9 <= i * dx <= hi + 1e-9]
    P = AA["total_load"] / 2 / len(st)
    x0 = inp.girder_positions()[0]
    for zc in tracks:
        z = zc - x0
        j = min(int(z // s), n - 2); aa = z - j * s; bb = s - aa
        for i in st:
            n1, n2 = node(i, j), node(i, j + 1)
            # consistent nodal loads (downward P) on a member running in +Z
            f = np.array([-P * bb ** 2 * (s + 2 * aa) / s ** 3, 0, -P * aa * bb ** 2 / s ** 2,
                          -P * aa ** 2 * (s + 2 * bb) / s ** 3, 0, P * aa ** 2 * bb / s ** 2])
            T = _T(0.0, 1.0)
            fg = T.T @ f
            F[[3 * n1, 3 * n1 + 1, 3 * n1 + 2, 3 * n2, 3 * n2 + 1, 3 * n2 + 2]] += fg
    fixed = [3 * node(0, j) for j in range(n)] + [3 * node(nx, j) for j in range(n)]
    free = np.setdiff1d(np.arange(3 * N), fixed)
    u = np.zeros(3 * N)
    u[free] = np.linalg.solve(K[np.ix_(free, free)], F[free])

    mid = nx // 2
    M = []
    for j in range(n):
        kl, T, dofs = kloc[("g", j, mid - 1)]
        fl = kl @ (T @ u[dofs])
        M.append(fl[5])                      # moment at end 2 = mid-span node
    M = np.array(M)
    total = M.sum()
    return {"moments": M.tolist(), "share": (M / total).tolist(), "total": total}
