"""3D shapes of the IRC 6 vehicles for the Overview tab.

Every wheel and track is built from the same axle table as the analysis (liveload.VEHICLES): the lowest line of each
tyre stands at the centre of its contact area. Bodies are pictures only: IRC 6 fixes the loads, spacings and widths,
not the look of the vehicle.

Local axes: s = distance behind the front axle (or front end of the track), y = from the left outer edge, z above the road.
"""
import math

import numpy as np

TYRE, RIM, STEEL, GLASS, DARK = "#23262a", "#aeb4ba", "#5b6168", "#27465c", "#33373b"
CABS = ["#d9702b", "#2f6fa8", "#3f8a55"]
OLIVE, OLIVE2, OLIVE3 = "#6f7848", "#5d663c", "#7f8955"


class Shape:
    """Triangles with one colour each, in rigid units (s0, s1): a unit is carried by the deck at its two ends."""
    def __init__(self):
        self.v, self.f, self.c, self.u, self.units = [], [], [], [], []
        self.wheels = []                                      # (s, y centre, width, radius): checked against the analysis
        self.unit(0, 1)

    def unit(self, s0, s1):
        self.units.append((s0, s1))

    def _add(self, verts, faces, col):
        b = len(self.v)
        self.v += verts
        self.u += [len(self.units) - 1] * len(verts)
        self.f += [(a + b, q + b, r + b) for a, q, r in faces]
        self.c += [col] * len(faces)

    def _loft(self, A, B, col):
        """Solid between two equal convex outlines."""
        n = len(A)
        F = [(0, i, i + 1) for i in range(1, n - 1)] + [(n, n + i + 1, n + i) for i in range(1, n - 1)]
        for i in range(n):
            j = (i + 1) % n
            F += [(i, n + i, n + j), (i, n + j, j)]
        self._add(list(A) + list(B), F, col)

    def side(self, prof, y0, y1, col):
        """Side outline (s, z) carried across from y0 to y1."""
        self._loft([(s, y0, z) for s, z in prof], [(s, y1, z) for s, z in prof], col)

    def box(self, s0, s1, y0, y1, z0, z1, col):
        self.side([(s0, z0), (s1, z0), (s1, z1), (s0, z1)], y0, y1, col)

    def disc(self, s, z, r, y0, y1, col, n=16):
        self.side([(s + r * math.sin(2 * math.pi * i / n), z - r * math.cos(2 * math.pi * i / n)) for i in range(n)], y0, y1, col)

    def wheel(self, s, yc, w, r, width):
        """One wheel position of the axle table; wide ones are twin tyres inside the same contact width."""
        self.wheels.append((s, yc, w, r))
        out = -1 if yc < width / 2 else 1
        twin = w > 0.35
        parts = [(yc - w / 2, yc - 0.03 * w), (yc + 0.03 * w, yc + w / 2)] if twin else [(yc - w / 2, yc + w / 2)]
        for a, b in parts:
            self.disc(s, r, r, a, b, TYRE)
        ye = yc + out * w / 2
        self.disc(s, r, 0.56 * r, min(ye, ye + out * 0.012), max(ye, ye + out * 0.012), RIM, 10)
        self.disc(s, r, 0.2 * r, min(ye, ye + out * 0.03), max(ye, ye + out * 0.03), DARK, 6)

    def axles(self, v, idx, r):
        """Wheels and axle beam of the axles idx of vehicle v, each at its place in the table."""
        for i in idx:
            s, _, _, wa = v.axles[i]
            for yc, wl, _ in v.lines:
                self.wheel(s, yc, wa or wl, r, v.width)
            self.box(s - 0.06, s + 0.06, v.lines[0][0], v.lines[-1][0], r - 0.06, r + 0.06, DARK)

    def arrays(self):
        return (np.array(self.v, float), np.array(self.f, int), self.c, np.array(self.u, int), np.array(self.units, float))


def _cab(m, s0, ln, w, z0, h, col):
    """Lorry cab, front at s0."""
    a, b = 0.06, w - 0.06
    m.side([(s0, z0), (s0 + ln, z0), (s0 + ln, z0 + h), (s0 + 0.35, z0 + h), (s0, z0 + 0.48 * h)], a, b, col)
    f = lambda q: (s0 + 0.35 * q, z0 + h * (0.48 + 0.52 * q))
    (p0, q0), (p1, q1) = f(0.1), f(0.84)
    m.side([(p0 - 0.02, q0), (p0 + 0.03, q0), (p1 + 0.03, q1), (p1 - 0.02, q1)], a + 0.12, b - 0.12, GLASS)
    for y in (a, b):                                                                    # side windows and doors
        m.side([(s0 + 0.36, z0 + 0.52 * h), (s0 + 0.62 * ln + 0.2, z0 + 0.52 * h), (s0 + 0.62 * ln + 0.2, z0 + 0.88 * h), (s0 + 0.5, z0 + 0.88 * h)],
               y - 0.012, y + 0.012, GLASS)
    m.box(s0 - 0.03, s0 + 0.02, a + 0.35, b - 0.35, z0 + 0.08, z0 + 0.36 * h, DARK)     # grille
    for y in (a + 0.06, b - 0.30):
        m.box(s0 - 0.035, s0 + 0.02, y, y + 0.24, z0 + 0.12, z0 + 0.30, "#fff3c4")
    m.box(s0 - 0.12, s0 + 0.10, a, b, z0 - 0.28, z0 - 0.02, STEEL)                      # bumper


def _cargo(m, s0, s1, w, z0, h, col, cover):
    """Open lorry body with posts and a covered load."""
    m.box(s0, s1, 0.02, w - 0.02, z0, z0 + 0.12, STEEL)
    m.box(s0, s1, 0.02, w - 0.02, z0 + 0.12, z0 + h, col)
    n = max(3, int(round((s1 - s0) / 0.9)))
    for i in range(n + 1):
        s = s0 + (s1 - s0 - 0.08) * i / n
        m.box(s, s + 0.08, -0.01, 0.02, z0, z0 + h, DARK); m.box(s, s + 0.08, w - 0.02, w + 0.01, z0, z0 + h, DARK)
    m.side([(s0 + 0.08, z0 + h), (s1 - 0.08, z0 + h), (s1 - 0.35, z0 + h + 0.32), (s0 + 0.35, z0 + h + 0.32)], 0.12, w - 0.12, cover)


def _class_a(v, k):
    """Class A train: a lorry (axles 1 to 4) pulling two trailers with two axles each."""
    m, r, w = Shape(), 0.47, v.width
    x = [a[0] for a in v.axles]
    col = CABS[k % 3]
    m.unit(x[0], x[3])
    m.axles(v, range(4), r)
    m.box(-0.5, x[3] + 0.6, 0.72, w - 0.72, 0.72, 0.95, DARK)
    _cab(m, -0.62, 1.95, w, 0.98, 1.65, col)
    _cargo(m, 1.5, x[3] + 0.75, w, 0.98, 1.15, col, "#8c8f7a")
    for a, b in ((4, 5), (6, 7)):
        m.unit(x[a], x[b])
        m.axles(v, (a, b), r)
        m.box(x[a] - 0.7, x[b] + 0.7, 0.72, w - 0.72, 0.75, 0.95, DARK)
        prev = x[a - 1] + 0.7
        m.box(prev, x[a] - 0.6, w / 2 - 0.06, w / 2 + 0.06, 0.78, 0.90, STEEL)            # drawbar
        _cargo(m, x[a] - 0.72, x[b] + 0.72, w, 0.98, 1.0, "#a9885a", "#8c8f7a")
    return m


def _r70_wheeled(v, k):
    """Class 70R wheeled: a prime mover (axles 1 to 3) and a low trailer on two bogies (axles 4 to 7) with a transformer."""
    m, r, w = Shape(), 0.52, v.width
    x = [a[0] for a in v.axles]
    m.unit(x[0], x[2])
    m.axles(v, range(3), r)
    m.box(-0.55, x[2] + 0.7, 0.95, w - 0.95, 0.75, 1.02, DARK)
    _cab(m, -0.65, 2.3, w, 1.05, 1.85, "#c9a227")
    m.box(1.85, 2.55, 0.3, w - 0.3, 1.02, 2.0, STEEL)
    m.disc((x[1] + x[2]) / 2, 1.1, 0.45, w / 2 - 0.45, w / 2 + 0.45, STEEL, 12)
    m.unit((x[1] + x[2]) / 2, (x[5] + x[6]) / 2)
    m.axles(v, range(3, 7), r)
    z = 1.14
    m.box(x[1] - 0.5, x[6] + 0.8, 0.05, w - 0.05, z, z + 0.22, "#8d2f23")
    m.box(x[1] + 0.2, x[6] + 0.5, w / 2 - 0.3, w / 2 + 0.3, z - 0.3, z, DARK)
    a, b = 6.3, 12.4
    m.box(a, b, 0.55, w - 0.55, z + 0.22, z + 2.0, "#7d8a94")
    m.box(a - 0.1, b + 0.1, 0.45, w - 0.45, z + 2.0, z + 2.12, STEEL)
    for i in range(11):                                                                  # cooling fins
        s = a + 0.3 + i * (b - a - 0.7) / 10
        m.box(s, s + 0.1, 0.27, 0.55, z + 0.45, z + 1.8, "#66727b"); m.box(s, s + 0.1, w - 0.55, w - 0.27, z + 0.45, z + 1.8, "#66727b")
    for i in range(3):                                                                   # bushings
        s = a + 1.3 + i * 1.75
        m.box(s - 0.07, s + 0.07, w / 2 - 0.07, w / 2 + 0.07, z + 2.12, z + 2.62, "#b5573a")
    return m


def _aa_wheeled(v, k):
    """Class AA wheeled: two heavy axles with four wheels each, drawn as a heavy trailer."""
    m, r, w = Shape(), 0.52, v.width
    x = [a[0] for a in v.axles]
    m.unit(x[0], x[-1])
    m.axles(v, range(2), r)
    m.box(-1.5, x[-1] + 1.5, 0.05, w - 0.05, 1.12, 1.36, OLIVE2)
    m.box(-3.0, -1.5, w / 2 - 0.08, w / 2 + 0.08, 1.15, 1.31, STEEL)
    m.box(-1.2, x[-1] + 1.2, 0.2, w - 0.2, 1.36, 2.5, OLIVE)
    m.box(-1.25, x[-1] + 1.25, 0.15, w - 0.15, 2.5, 2.6, OLIVE3)
    for i in range(5):
        s = -1.1 + i * (x[-1] + 2.1) / 4
        m.box(s, s + 0.1, 0.16, w - 0.16, 1.36, 2.5, OLIVE2)
    return m


def _tracked(v, k):
    """Class AA and 70R tracked: a tank on its two tracks. The flat part of each track is the contact length."""
    m, w = Shape(), v.width
    lt = v.axles[0][2]
    m.unit(0, lt)
    for yc, wl, _ in v.lines:
        y0, y1 = yc - wl / 2, yc + wl / 2
        m.side([(0, 0), (lt, 0), (lt + 0.55, 0.42), (lt + 0.6, 0.78), (lt + 0.35, 0.98), (-0.35, 0.98), (-0.6, 0.78), (-0.55, 0.42)], y0, y1, "#2c2e2b")
        m.wheels.append((lt / 2, yc, wl, 0.0))
        o, ye = (-1, y0) if yc < w / 2 else (1, y1)
        a, b = sorted((ye, ye + o * 0.03))
        n = max(5, int(round(lt / 0.72)))
        for i in range(n):
            s = 0.3 + (lt - 0.6) * i / (n - 1)
            m.disc(s, 0.36, 0.30, a, b, OLIVE, 12); m.disc(s, 0.36, 0.10, a - 0.01, b + 0.01, OLIVE2, 6)
        for s in (-0.28, lt + 0.28):
            m.disc(s, 0.64, 0.24, a, b, OLIVE2, 10)
    i0, i1 = v.lines[0][0] + v.lines[0][1] / 2, v.lines[1][0] - v.lines[1][1] / 2
    m.side([(0.1, 0.45), (lt, 0.45), (lt + 0.55, 0.95), (-0.55, 0.95)], i0, i1, OLIVE2)
    m.side([(-0.95, 1.0), (lt + 0.75, 1.0), (lt + 0.6, 1.55), (0.45, 1.55)], 0.0, w, OLIVE)
    m.box(lt - 0.9, lt + 0.45, 0.45, w - 0.45, 1.55, 1.60, OLIVE2)
    c = 0.52 * lt
    ring = lambda q, z: [(c - 1.35 * q, w / 2 - 0.45 * q, z), (c - 0.6 * q, w / 2 - 1.05 * q, z), (c + 0.9 * q, w / 2 - 1.0 * q, z), (c + 1.3 * q, w / 2 - 0.55 * q, z),
                         (c + 1.3 * q, w / 2 + 0.55 * q, z), (c + 0.9 * q, w / 2 + 1.0 * q, z), (c - 0.6 * q, w / 2 + 1.05 * q, z), (c - 1.35 * q, w / 2 + 0.45 * q, z)]
    m._loft(ring(1.0, 1.55), ring(0.78, 2.2), OLIVE3)
    gun = lambda s, q: [(s, w / 2 + q * math.cos(2 * math.pi * i / 10), 1.88 + q * math.sin(2 * math.pi * i / 10)) for i in range(10)]
    m._loft(gun(c - 1.0, 0.09), gun(-2.1, 0.07), OLIVE2)
    m._loft(gun(-1.95, 0.11), gun(-2.25, 0.11), DARK)
    for dy in (-0.38, 0.38):
        m.box(c - 0.05, c + 0.5, w / 2 + dy - 0.24, w / 2 + dy + 0.24, 2.2, 2.3, OLIVE2)
    return m


def shape(v, k=0):
    """Shape of vehicle v; k picks the cab colour."""
    if v.kind == "tracked":
        return _tracked(v, k)
    if v.kind == "classA":
        return _class_a(v, k)
    return _r70_wheeled(v, k) if len(v.axles) > 2 else _aa_wheeled(v, k)


class Fleet:
    """All vehicles of one arrangement, with the following vehicles of a train, ready to be put at any position."""
    def __init__(self, group, x_first, x_last, lo, hi):
        """x_first..x_last: range of front axle positions; lo..hi: part of the road that is drawn."""
        V, F, C, S0, S1, YC, n = [], [], [], [], [], [], 0
        self.height, self.items = {}, []
        for k, (v, y0) in enumerate(group):
            for copy in range(3 if v.kind != "tracked" else 1):          # same number as analysis.vehicle_patches
                off = copy * (v.axles[-1][0] - v.axles[0][0] + v.follow)
                m = shape(v, k + copy)
                a, f, c, u, un = m.arrays()
                if x_last - off - a[:, 0].min() < lo or x_first - off - a[:, 0].max() > hi:
                    continue                                             # never in the picture
                self.height[id(v)] = max(self.height.get(id(v), 0), a[:, 2].max())
                self.items.append((v, y0, off, m))
                V.append(np.column_stack([-(a[:, 0] + off), a[:, 1] + y0, a[:, 2]]))
                F.append(f + n); C += c; n += len(a)
                S0.append(-(un[u, 0] + off)); S1.append(-(un[u, 1] + off)); YC.append(np.full(len(a), y0 + v.width / 2))
        self.ok = bool(V)
        if self.ok:
            self.V, self.F, self.C = np.vstack(V), np.vstack(F), C
            self.s0, self.s1, self.yc = np.concatenate(S0), np.concatenate(S1), np.concatenate(YC)

    def at(self, x_front, sink=None):
        """Corner points with the front axles at x_front. sink(x, y): how far the drawn deck has moved down there."""
        P = self.V + [x_front, 0, 0]
        if sink is not None:                                             # each rigid part rides on the deck at its two ends
            a, b = self.s0 + x_front, self.s1 + x_front
            da, db = sink(a, self.yc), sink(b, self.yc)
            P[:, 2] -= da + (db - da) * (P[:, 0] - a) / np.where(np.abs(b - a) < 1e-9, 1, b - a)
        return P
