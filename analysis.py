"""Grillage analysis of the deck under any set of loads.

The deck is idealised as a plane grid, as in the STAAD model:
  - longitudinal members on every main girder line (T-section, IRC 112 effective flange),
    plus a light slab strip along each cantilever edge so loads on the cantilever are carried;
  - transverse members at every station: cross girders (T-section) at the cross girder
    positions and slab strips elsewhere; the cantilever slab joins the edge lines to the outer girders.
Nodes carry w (vertical), rotation about the span axis and rotation about the transverse axis.
The main girders are simply supported (w = 0) at the bearings; the edge lines are free.

Loads are point loads (x along span, y across from the bridge axis, P downward in kN).
Patch and area loads are broken into points first. Each point is shared between the two
nearest stations by the lever rule and placed on the transverse member with consistent
(fixed-end) nodal loads, so loads between girders are distributed by the grid itself.

Results per girder line: moment M (kN·m, sagging +), shear V (kN), deflection w (mm, down +)
at every station, and the bearing reactions (kN, upward +).
"""
import math
import numpy as np

try:
    from . import liveload as LL
    from .staad import _tee_props
except ImportError:
    import liveload as LL
    from staad import _tee_props


def _member_k(EI, GJ, L):
    a = EI / L ** 3
    k = np.zeros((6, 6))
    b = np.array([[12, 6 * L, -12, 6 * L], [6 * L, 4 * L * L, -6 * L, 2 * L * L],
                  [-12, -6 * L, 12, -6 * L], [6 * L, 2 * L * L, -6 * L, 4 * L * L]]) * a
    idx = [0, 2, 3, 5]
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
        T[o + 1, o + 1], T[o + 1, o + 2] = c, s
        T[o + 2, o + 1], T[o + 2, o + 2] = -s, c
    return T


_TZ = _T(0.0, 1.0)


def cross_girder_stations(inp):
    L = inp.span
    n_cg = max(1, round(L / inp.cross_girder_spacing))
    return [i * L / n_cg for i in range(n_cg + 1)]


class Grillage:
    """Assembled once per bridge; solve() is then cheap for any number of load cases."""

    def __init__(self, inp, G_ratio=0.43, dx_target=0.5):
        self.inp = inp
        E = inp.Ec_gpa * 1e6
        G = G_ratio * E
        L, t, D = inp.span, inp.slab_thickness, inp.girder_depth
        xs_g = inp.girder_positions()
        n, s = len(xs_g), inp.girder_spacing
        W, oh = inp.overall_width / 2, inp.overhang
        self.edges = oh > 0.05
        self.ys = ([-W] if self.edges else []) + list(xs_g) + ([W] if self.edges else [])
        self.gl = [j + (1 if self.edges else 0) for j in range(n)]          # girder line indices
        self.nx = nx = max(20, int(round(L / dx_target)))
        self.dx = dx = L / nx
        self.x = np.linspace(0, L, nx + 1)
        nl = len(self.ys)
        self.node = lambda i, j: i * nl + j
        N = (nx + 1) * nl
        K = np.zeros((3 * N, 3 * N))
        tc = (t + inp.cantilever_root_thickness) / 2                          # mean cantilever thickness
        self.members = {}
        mem = []
        for jj, j in enumerate(self.gl):
            bf = (s / 2 + oh / 2) if jj in (0, n - 1) else s
            if n == 1:
                bf = inp.overall_width
            A, Iz, Iy, Ix = _tee_props(bf, inp.girder_width, D, t)
            for i in range(nx):
                mem.append((self.node(i, j), self.node(i + 1, j), E * Iz, G * Ix, dx, 1.0, 0.0, ("g", j, i)))
        if self.edges:
            b = oh / 2
            for j in (0, nl - 1):
                for i in range(nx):
                    mem.append((self.node(i, j), self.node(i + 1, j), E * b * tc ** 3 / 12, G * b * tc ** 3 / 6,
                                dx, 1.0, 0.0, ("e", j, i)))
        cg = {int(round(xc / dx)) for xc in cross_girder_stations(inp)}
        for i in range(nx + 1):
            trib = dx if 0 < i < nx else dx / 2
            for j in range(nl - 1):
                sl = self.ys[j + 1] - self.ys[j]
                is_cant = self.edges and (j == 0 or j == nl - 2)
                if is_cant:
                    EI, GJ = E * trib * tc ** 3 / 12, G * trib * tc ** 3 / 6
                elif i in cg:
                    A, Iz, Iy, Ix = _tee_props(max(trib, inp.cross_girder_width), inp.cross_girder_width,
                                               inp.cross_girder_depth, t)
                    EI, GJ = E * Iz, G * Ix
                else:
                    EI, GJ = E * trib * t ** 3 / 12, G * trib * t ** 3 / 6
                mem.append((self.node(i, j), self.node(i, j + 1), EI, GJ, sl, 0.0, 1.0, ("t", i, j)))
        for n1, n2, EI, GJ, Lm, c, sn, tag in mem:
            kl = _member_k(EI, GJ, Lm)
            T = _T(c, sn)
            dofs = [3 * n1, 3 * n1 + 1, 3 * n1 + 2, 3 * n2, 3 * n2 + 1, 3 * n2 + 2]
            K[np.ix_(dofs, dofs)] += T.T @ kl @ T
            self.members[tag] = (kl, T, dofs)
        self.K = K
        self.N = N
        self.fixed = np.array([3 * self.node(i, j) for i in (0, nx) for j in self.gl])
        self.free = np.setdiff1d(np.arange(3 * N), self.fixed)
        self.Kinv = np.linalg.inv(K[np.ix_(self.free, self.free)])

    # -------------------------------------------------------------- loads --
    def load_vector(self, loads):
        """loads: iterable of (x, y, P) with P downward (kN). Points off the span are ignored."""
        F = np.zeros(3 * self.N)
        ys, dx, nx = self.ys, self.dx, self.nx
        L = self.inp.span
        for x, y, P in loads:
            if P == 0 or x < -1e-9 or x > L + 1e-9:
                continue
            fi = min(max(x / dx, 0.0), nx - 1e-9)
            i0 = int(fi)
            fr = fi - i0
            y = min(max(y, ys[0]), ys[-1])
            j = 0
            while j < len(ys) - 2 and y > ys[j + 1]:
                j += 1
            sl = ys[j + 1] - ys[j]
            a = y - ys[j]
            b = sl - a
            for i, share in ((i0, 1 - fr), (i0 + 1, fr)):
                if share <= 0:
                    continue
                p = P * share
                f = np.array([-p * b ** 2 * (sl + 2 * a) / sl ** 3, 0, -p * a * b ** 2 / sl ** 2,
                              -p * a ** 2 * (sl + 2 * b) / sl ** 3, 0, p * a ** 2 * b / sl ** 2])
                n1, n2 = self.node(i, j), self.node(i, j + 1)
                F[[3 * n1, 3 * n1 + 1, 3 * n1 + 2, 3 * n2, 3 * n2 + 1, 3 * n2 + 2]] += _TZ.T @ f
        return F

    def solve(self, F):
        u = np.zeros(3 * self.N)
        u[self.free] = self.Kinv @ F[self.free]
        return u

    # ------------------------------------------------------------ results --
    def results(self, u, F):
        """Girder results for a displacement vector u (from solve) and its load vector F."""
        nx = self.nx
        out = {"x": self.x, "M": [], "V": [], "w": [], "R": [], "grid_w": None}
        for j in self.gl:
            M = np.zeros(nx + 1)
            cnt = np.zeros(nx + 1)
            Vn = np.zeros(nx + 1)                       # nodal shear: mean of the two element ends
            for i in range(nx):
                kl, T, dofs = self.members[("g", j, i)]
                fl = kl @ (T @ u[dofs])
                M[i] += -fl[2]; cnt[i] += 1
                M[i + 1] += fl[5]; cnt[i + 1] += 1
                Vn[i] = fl[0] if i == 0 else (Vn[i] + fl[0]) / 2
                Vn[i + 1] = -fl[3]
            out["M"].append(M / cnt)
            out["V"].append(Vn)
            out["w"].append(np.array([-u[3 * self.node(i, j)] * 1000 for i in range(nx + 1)]))
        R = self.K @ u - F
        for j in self.gl:
            out["R"].append((R[3 * self.node(0, j)], R[3 * self.node(nx, j)]))
        out["grid_w"] = np.array([[-u[3 * self.node(i, j)] for j in range(len(self.ys))] for i in range(nx + 1)])
        return out

    def deflection_at(self, grid_w, x, y):
        """Bilinear interpolation of the grid deflection (m, down +) at points x, y (arrays)."""
        x = np.clip(np.asarray(x, float), 0, self.inp.span)
        y = np.clip(np.asarray(y, float), self.ys[0], self.ys[-1])
        fi = np.clip(x / self.dx, 0, self.nx - 1e-9)
        i0 = fi.astype(int)
        fx = fi - i0
        ys = np.array(self.ys)
        j0 = np.clip(np.searchsorted(ys, y) - 1, 0, len(ys) - 2)
        fy = (y - ys[j0]) / (ys[j0 + 1] - ys[j0])
        g = grid_w
        return ((1 - fx) * (1 - fy) * g[i0, j0] + fx * (1 - fy) * g[i0 + 1, j0]
                + (1 - fx) * fy * g[i0, j0 + 1] + fx * fy * g[i0 + 1, j0 + 1])


# ----------------------------------------------------------- load cases ----
def _area(x0, x1, y0, y1, q, d=0.25):
    """Uniform load q (kN/m²) on a rectangle, as point loads on a d x d raster."""
    nx_, ny_ = max(1, int(math.ceil((x1 - x0) / d))), max(1, int(math.ceil((y1 - y0) / d)))
    ax, ay = (x1 - x0) / nx_, (y1 - y0) / ny_
    P = q * ax * ay
    return [(x0 + (i + 0.5) * ax, y0 + (j + 0.5) * ay, P) for i in range(nx_) for j in range(ny_)]


def _line(x0, x1, y, w, d=0.25):
    n = max(1, int(math.ceil((x1 - x0) / d)))
    a = (x1 - x0) / n
    return [(x0 + (i + 0.5) * a, y, w * a) for i in range(n)]


def dead_load(inp):
    """Self weight of the structure (IRC 6 Cl. 203): slab, cantilevers, webs, cross girders."""
    g, L, t, t0 = inp.gamma_concrete, inp.span, inp.slab_thickness, inp.cantilever_root_thickness
    xs, bw, W = inp.girder_positions(), inp.girder_width, inp.overall_width / 2
    D = inp.girder_depth
    pts = []
    yl, yr = xs[0] - bw / 2, xs[-1] + bw / 2
    pts += _area(0, L, yl, yr, g * t)
    nstrip = 6
    for side in (-1, 1):                                         # tapered cantilever, t0 at root to t at edge
        y_root, y_edge = (yl, -W) if side < 0 else (yr, W)
        for k in range(nstrip):
            f = (k + 0.5) / nstrip
            th = t0 + (t - t0) * f
            ya, yb = y_root + (y_edge - y_root) * k / nstrip, y_root + (y_edge - y_root) * (k + 1) / nstrip
            pts += _area(0, L, min(ya, yb), max(ya, yb), g * th)
    w_web = g * bw * (D - t)
    for y in xs:
        pts += _line(0, L, y, w_web)
    cg_w = inp.cross_girder_width * (inp.cross_girder_depth - t) * g          # kN/m across
    for xc in cross_girder_stations(inp):
        for ya, yb in zip(xs[:-1], xs[1:]):
            y0, y1 = ya + bw / 2, yb - bw / 2
            n = max(1, int(math.ceil((y1 - y0) / 0.25)))
            pts += [(xc, y0 + (k + 0.5) * (y1 - y0) / n, cg_w * (y1 - y0) / n) for k in range(n)]
    total = sum(p for _, _, p in pts)
    return pts, {"total": total, "per_m": total / L, "web": w_web, "cg": cg_w}


def sidl(inp):
    """Superimposed dead load: wearing coat over the carriageway, kerbs and railings."""
    L, W, cw = inp.span, inp.overall_width / 2, inp.carriageway
    q_wc = inp.gamma_wc * inp.wearing_coat
    pts = _area(0, L, -cw / 2, cw / 2, q_wc)
    w_k = inp.gamma_concrete * inp.kerb_width * inp.kerb_depth
    for side in (-1, 1):
        pts += _line(0, L, side * (W - inp.kerb_width / 2), w_k)
        pts += _line(0, L, side * (W - 0.05), inp.railing_load)
    total = sum(p for _, _, p in pts)
    return pts, {"total": total, "q_wc": q_wc, "w_kerb": w_k, "w_rail": inp.railing_load}


def vehicle_patches(group, x_front, L, copies=3):
    """Contact patches of a placed vehicle group (from LL.placements), with the front axles at x_front,
    travelling towards +x. Following Class A / 70R vehicles are added for long spans (Cl. 204.1).
    Returns [(x_centre, y_centre, length, width, P, vehicle)] for patches on the span."""
    out = []
    for v, y0 in group:
        ax = v.axles
        length = ax[-1][0] - ax[0][0] + ax[-1][2] / 2 + ax[0][2] / 2
        for kcopy in range(copies if v.kind != "tracked" else 1):
            off = kcopy * (ax[-1][0] - ax[0][0] + v.follow)
            for xa, P, bl, wa in ax:
                xc = x_front - xa - off
                if xc + bl / 2 < 0 or xc - bl / 2 > L:
                    continue
                for yc, wl, share in v.lines:
                    out.append((xc, y0 + yc, bl, wa or wl, P * share, v))
    return out


def patch_points(patches, L, d=0.3):
    pts = []
    for xc, yc, bl, wl, P, v in patches:
        n = max(1, int(math.ceil(bl / d)))
        for k in range(n):
            x = xc - bl / 2 + (k + 0.5) * bl / n
            if 0 <= x <= L:
                pts.append((x, yc, P / n))
    return pts


def vehicle_length(group):
    return max(v.axles[-1][0] + v.axles[-1][2] / 2 for v, _ in group)
