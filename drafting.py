"""Small drafting engine for the shop drawings: sheets in paper millimetres, written as PDF (vector), SVG and
DXF (AutoCAD R12) with nothing but the standard library, numpy and Pillow."""
import base64
import io
import math
import zlib

A1 = (841.0, 594.0)
_W = ("278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 556 556 278 278 584 584 584 556 "
      "1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 556 "
      "333 556 556 500 556 556 278 556 556 222 222 500 222 833 556 556 556 556 333 500 278 556 500 722 500 500 500 334 260 334 584").split()
_W = {chr(32 + i): int(v) / 1000 for i, v in enumerate(_W)}
CAP = 0.718                                              # capital height / font size: h below is the capital height

LAYERS = {                                               # name: (colour, line weight mm, AutoCAD colour)
    "CONCRETE": ("#111111", 0.40, 7), "HIDDEN": ("#777777", 0.18, 8), "CENTRE": ("#a04000", 0.15, 30),
    "DIM": ("#333333", 0.13, 8), "TEXT": ("#111111", 0.18, 7), "FRAME": ("#111111", 0.50, 7), "THIN": ("#555555", 0.15, 8),
    "RB-MAIN": ("#b3261e", 0.50, 1), "RB-LINK": ("#1f5fbf", 0.30, 5), "RB-SIDE": ("#4c5a66", 0.35, 9),
    "RB-SLAB-BOT": ("#c96a00", 0.35, 30), "RB-SLAB-TOP": ("#1e7a47", 0.35, 3), "RB-CROSS": ("#7b3fa0", 0.45, 6), "RB-BARRIER": ("#00838f", 0.40, 4),
    "HOLD": ("#c00000", 0.35, 1)}
BAR_LAYER = {"Girder main bars": "RB-MAIN", "Links": "RB-LINK", "Girder top & side bars": "RB-SIDE",
             "Deck slab bottom bars": "RB-SLAB-BOT", "Deck slab top bars": "RB-SLAB-TOP", "Cross girder bars": "RB-CROSS",
             "Crash barrier bars": "RB-BARRIER"}
DASH = {"HIDDEN": (2.2, 1.1), "CENTRE": (7, 1.2, 1.2, 1.2)}


def text_width(s, h, bold=False):
    return sum(_W.get(ch, 0.556) for ch in s) * h / CAP * (1.06 if bold else 1)


def wrap(s, h, width):
    out, cur = [], ""
    for w in s.split():
        t = (cur + " " + w).strip()
        if cur and text_width(t, h) > width:
            out.append(cur); cur = w
        else:
            cur = t
    return out + [cur] if cur else out


class Sheet:
    def __init__(self, number, title, size=A1):
        self.no, self.title, self.size, self.it, self.scales = number, title, size, [], []

    # ---- primitives (paper mm, y up)
    def line(self, pts, layer="THIN", w=None, dash=None, close=False, fill=None, stroke=True):
        self.it.append(("L", [(float(a), float(b)) for a, b in pts], layer, w or LAYERS[layer][1],
                        DASH.get(layer) if dash is None else dash, close, fill, stroke))

    def rect(self, x0, y0, x1, y1, layer="THIN", **k):
        self.line([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer, close=True, **k)

    def circle(self, x, y, r, layer="THIN", fill=None, w=None):
        self.it.append(("C", float(x), float(y), float(r), layer, w or LAYERS[layer][1], fill))

    def text(self, x, y, s, h=2.5, anchor="l", rot=0, bold=False, layer="TEXT"):
        """y is the middle of the capitals."""
        if s:
            self.it.append(("T", float(x), float(y), str(s), h, anchor, rot, bold, layer))

    def para(self, x, y, s, width, h=2.5, lead=1.75, bullet=None, layer="TEXT"):
        ind = (5 if len(bullet) < 3 else 6.5) if bullet else 0
        if bullet:
            self.text(x, y, bullet, h, layer=layer)
        for ln in wrap(s, h, width - ind):
            self.text(x + ind, y, ln, h, layer=layer)
            y -= h * lead
        return y

    def image(self, x, y, w, h, img):
        self.it.append(("I", x, y, w, h, img))

    # ---- dimensions and labels
    def dim(self, p, q, off, txt, h=2.3, ext=True, inside=True):
        """Dimension between p and q (horizontal or vertical), its line offset by off (+ up / right)."""
        (x0, y0), (x1, y1) = p, q
        horiz = abs(x1 - x0) >= abs(y1 - y0)
        if horiz:
            if x1 < x0:
                x0, y0, x1, y1 = x1, y1, x0, y0
            y = (max(y0, y1) if off > 0 else min(y0, y1)) + off
            sg = 1 if off > 0 else -1
            if ext:
                for xx, yy in ((x0, y0), (x1, y1)):
                    self.line([(xx, yy + sg * 1.2), (xx, y + sg * 1.2)], "DIM")
            self.line([(x0 - 1, y), (x1 + 1, y)], "DIM")
            for xx in (x0, x1):
                self.line([(xx - 0.9, y - 0.9), (xx + 0.9, y + 0.9)], "DIM", w=0.3)
            if text_width(txt, h) > abs(x1 - x0) - 0.6 and inside:
                self.text((x0 + x1) / 2 + 0.3, y + 1.6 + text_width(txt, h) / 2, txt, h, "m", 90, layer="DIM")
            else:
                self.text((x0 + x1) / 2, y + 0.8 + h / 2, txt, h, "m", layer="DIM")
        else:
            if y1 < y0:
                x0, y0, x1, y1 = x1, y1, x0, y0
            x = (max(x0, x1) if off > 0 else min(x0, x1)) + off
            sg = 1 if off > 0 else -1
            if ext:
                for xx, yy in ((x0, y0), (x1, y1)):
                    self.line([(xx + sg * 1.2, yy), (x + sg * 1.2, yy)], "DIM")
            self.line([(x, y0 - 1), (x, y1 + 1)], "DIM")
            for yy in (y0, y1):
                self.line([(x - 0.9, yy - 0.9), (x + 0.9, yy + 0.9)], "DIM", w=0.3)
            if text_width(txt, h) > abs(y1 - y0) - 0.6 and inside:
                self.text(x + (1.6 if off > 0 else -1.6), (y0 + y1) / 2, txt, h, "l" if off > 0 else "r", layer="DIM")
            else:
                self.text(x - 0.8 - h / 2, (y0 + y1) / 2, txt, h, "m", 90, layer="DIM")

    def mark(self, x, y, mk, layer="TEXT", r=3.4):
        self.circle(x, y, r, layer, fill="#ffffff", w=0.25)
        self.text(x, y, mk, 2.1 if len(mk) < 3 else 1.8, "m", bold=True, layer=layer)

    def callout(self, targets, x, y, mk, desc="", layer="TEXT", side="r", h=2.4):
        """Bar mark bubble at (x, y), leaders with dots to the targets, description lines beside it."""
        for tx, ty in targets:
            d = math.hypot(tx - x, ty - y) or 1
            self.line([(x + 3.4 * (tx - x) / d, y + 3.4 * (ty - y) / d), (tx, ty)], layer, w=0.15, dash=())
            self.circle(tx, ty, 0.55, layer, fill=LAYERS[layer][0], w=0.1)
        self.mark(x, y, mk, layer)
        ls = desc.split("\n") if desc else []
        for i, s in enumerate(ls):
            self.text(x + (4.8 if side == "r" else -4.8), y + (len(ls) - 1) * h * 0.8 - i * h * 1.6, s, h, "l" if side == "r" else "r")

    def note(self, tx, ty, x, y, s, side="r", h=2.3, layer="TEXT", bg=False):
        self.line([(tx, ty), (x, y), (x + (2 if side == "r" else -2), y)], "DIM")
        self.circle(tx, ty, 0.4, "DIM", fill="#333333", w=0.1)
        if bg and s:
            ls = s.split("\n"); wd = max(text_width(t, h) for t in ls)
            a = x + 2 if side == "r" else x - 4 - wd
            self.rect(a, y - (len(ls) - 1) * h * 1.6 - h, a + wd + 2, y + h, "DIM", fill="#ffffff")
        for i, t in enumerate(s.split("\n")):
            self.text(x + (3 if side == "r" else -3), y - i * h * 1.6, t, h, "l" if side == "r" else "r", layer=layer)

    def view_title(self, x, y, s, scale=None, ref=None, src=None):
        """Title as on a Revit sheet: bubble with view number over sheet number, title on a line, scale below.
        src says on which view the cut or the detail box is marked."""
        t = (f"SCALE 1 : {scale:g}" if not isinstance(scale, str) else scale) if scale else ""
        sub = t + (f"      TAKEN FROM {src}" if src else "")
        w = max(text_width(s, 4, True), text_width(sub, 2.5)) + 3
        r = 5.5 if ref else 0
        a = x - w / 2 + r
        self.line([(a - (0 if ref else 2), y - 3.6), (a + w, y - 3.6)], "TEXT", w=0.5)
        self.text(a + 1.5, y, s, 4, bold=True)
        self.text(a + 1.5, y - 6.8, sub, 2.5)
        if ref:
            self.bubble(a - r, y - 3.6, ref, r)
            self.__dict__.setdefault("views", []).append(tuple(ref))

    def bubble(self, x, y, ref, r=4.6):
        """View number over sheet number."""
        self.circle(x, y, r, "TEXT", fill="#ffffff", w=0.35)
        self.line([(x - r, y), (x + r, y)], "TEXT", w=0.25)
        self.text(x, y + r * 0.46, str(ref[0]), r * 0.56, "m", bold=True)
        self.text(x, y - r * 0.46, str(ref[1]), r * 0.5, "m")

    def section_head(self, x, y, look, ref, r=4.6):
        """Section head: the black pointer shows the direction of view."""
        dx, dy = look
        k = r * 1.42
        self.line([(x + dx * k, y + dy * k), (x - dy * k, y + dx * k), (x + dy * k, y - dx * k)], "TEXT", close=True, fill="#111111", w=0.1)
        self.bubble(x, y, ref, r)
        self.__dict__.setdefault("refs", []).append(tuple(ref))

    def section_line(self, p, q, look, ref, tail=5.0, heads=1):
        """Cutting line from p to q with a head at p (and at q if heads=2), else a tail showing the direction at q."""
        d = math.hypot(q[0] - p[0], q[1] - p[1])
        ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
        self.line([p, q], "TEXT", w=0.22, dash=(9, 1.5, 1.5, 1.5))
        self.line([(p[0] + ux * 4.6, p[1] + uy * 4.6), (p[0] + ux * 10, p[1] + uy * 10)], "TEXT", w=0.7)
        self.section_head(p[0], p[1], look, ref)
        if heads == 2:
            self.section_head(q[0], q[1], look, ref)
        else:
            self.line([(q[0] - ux * 5, q[1] - uy * 5), q, (q[0] + look[0] * tail, q[1] + look[1] * tail)], "TEXT", w=0.7)

    def detail_box(self, x0, y0, x1, y1, bx, by, ref, c=2.0):
        """Dashed box with cut corners round the part shown in another view, and its bubble at (bx, by)."""
        P = [(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)]
        self.line(P, "TEXT", w=0.35, dash=(3, 1.2), close=True)
        ex, ey = min(max(bx, x0), x1), min(max(by, y0), y1)
        d = math.hypot(bx - ex, by - ey)
        if d > 4.6:
            self.line([(ex, ey), (bx + (ex - bx) * 4.6 / d, by + (ey - by) * 4.6 / d)], "TEXT", w=0.25)
        self.bubble(bx, by, ref)
        self.__dict__.setdefault("refs", []).append(tuple(ref))

    def break_line(self, p, q, ext=3.0, z=1.8):
        """Break line: a straight line running past the member with a zigzag in the middle. The member continues."""
        d = math.hypot(q[0] - p[0], q[1] - p[1]) or 1
        ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
        mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
        z = min(z, d / 5 + 0.6)
        at = lambda a, b: (mx + ux * a - uy * b, my + uy * a + ux * b)
        self.line([at(-d / 2 - ext, 0), at(-z, 0), at(-z / 2, 2 * z), at(z / 2, -2 * z), at(z, 0), at(d / 2 + ext, 0)], "TEXT", w=0.2)

    def table(self, x, y, widths, rows, h=2.3, rh=5.2, head=True):
        """Table with its top left corner at (x, y). Cells: text, centred unless they start with '<'. Returns bottom y."""
        for r, row in enumerate(rows):
            xx = x
            if head and r == 0:
                self.rect(x, y - rh, x + sum(widths), y, "THIN", fill="#e4e9f0")
            for wd, c in zip(widths, row):
                self.rect(xx, y - rh, xx + wd, y, "THIN")
                c = str(c)
                if c.startswith("<"):
                    self.text(xx + 1.5, y - rh / 2, c[1:], h, bold=head and r == 0)
                else:
                    self.text(xx + wd / 2, y - rh / 2, c, h, "m", bold=head and r == 0)
                xx += wd
            y -= rh
        return y


class View:
    """Maps metres to paper at 1:scale, origin of the model at (ox, oy)."""

    def __init__(self, sh, ox, oy, scale):
        self.sh, self.ox, self.oy, self.k, self.scale = sh, ox, oy, 1000.0 / scale, scale

    def __call__(self, a, b):
        return self.ox + a * self.k, self.oy + b * self.k

    def line(self, pts, layer, **k):
        self.sh.line([self(*p) for p in pts], layer, **k)

    def box(self, a0, b0, a1, b1, layer, **k):
        self.line([(a0, b0), (a1, b0), (a1, b1), (a0, b1)], layer, close=True, **k)

    def dot(self, a, b, dia, layer):
        x, y = self(a, b)
        self.sh.circle(x, y, max(dia / 2000 * self.k, 0.35), layer, fill=LAYERS[layer][0], w=0.1)

    def bar(self, pts, dia, layer, wmin=0.25):
        self.line(pts, layer, w=max(dia / 1000 * self.k, wmin), dash=())

    def dim(self, p, q, off, txt=None, **k):
        if txt is None:
            txt = f"{math.hypot(p[0] - q[0], p[1] - q[1]) * 1000:.0f}"
        self.sh.dim(self(*p), self(*q), off, txt, **k)


# ------------------------------------------------------------------ output --
def _rgb(c):
    return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))


def to_svg(sh):
    W, H = sh.size
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {W:g} {H:g}" '
         'font-family="Arial, Helvetica, sans-serif"><rect width="100%" height="100%" fill="#fff"/>']
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;")
    for it in sh.it:
        if it[0] == "L":
            _, pts, lay, w, dash, close, fill, stroke = it
            d = "M" + "L".join(f"{x:.2f} {H - y:.2f}" for x, y in pts) + ("Z" if close else "")
            o.append(f'<path d="{d}" fill="{fill or "none"}" stroke="{LAYERS[lay][0] if stroke else "none"}" stroke-width="{w:.2f}" '
                     + (f'stroke-dasharray="{" ".join(map(str, dash))}" ' if dash else "") + 'stroke-linejoin="round"/>')
        elif it[0] == "C":
            _, x, y, r, lay, w, fill = it
            o.append(f'<circle cx="{x:.2f}" cy="{H - y:.2f}" r="{r:.2f}" fill="{fill or "none"}" stroke="{LAYERS[lay][0]}" stroke-width="{w:.2f}"/>')
        elif it[0] == "T":
            _, x, y, s, h, an, rot, bold, lay = it
            a = math.radians(rot)
            bx, by = x + h / 2 * math.sin(a), y - h / 2 * math.cos(a)
            tr = f' transform="rotate({-rot:g} {bx:.2f} {H - by:.2f})"' if rot else ""
            o.append(f'<text x="{bx:.2f}" y="{H - by:.2f}" font-size="{h / CAP:.2f}" text-anchor="{dict(l="start", m="middle", r="end")[an]}" '
                     f'fill="{LAYERS[lay][0]}"{" font-weight=" + chr(34) + "bold" + chr(34) if bold else ""}{tr}>{esc(s)}</text>')
        else:
            _, x, y, w, h, img = it
            b = io.BytesIO(); img.save(b, "PNG")
            o.append(f'<image x="{x:.2f}" y="{H - y - h:.2f}" width="{w:.2f}" height="{h:.2f}" '
                     f'href="data:image/png;base64,{base64.b64encode(b.getvalue()).decode()}"/>')
    return "".join(o) + "</svg>"


def to_pdf(sheets, title="Shop drawings"):
    K = 72 / 25.4
    objs = []

    def add(b):
        objs.append(b); return len(objs)
    pages_id = 1; objs.append(b"")
    f1 = add(b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")
    f2 = add(b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica-Bold/Encoding/WinAnsiEncoding>>")
    kids = []
    for sh in sheets:
        c, xo = [f"{K:.5f} 0 0 {K:.5f} 0 0 cm 1 J 1 j"], []
        for it in sh.it:
            if it[0] == "L":
                _, pts, lay, w, dash, close, fill, stroke = it
                r = _rgb(LAYERS[lay][0])
                c.append(f"{r[0]:.3f} {r[1]:.3f} {r[2]:.3f} RG {w:.3f} w [{' '.join(map(str, dash or ()))}] 0 d")
                if fill:
                    q = _rgb(fill); c.append(f"{q[0]:.3f} {q[1]:.3f} {q[2]:.3f} rg")
                c.append(f"{pts[0][0]:.3f} {pts[0][1]:.3f} m " + " ".join(f"{x:.3f} {y:.3f} l" for x, y in pts[1:]) + (" h" if close else ""))
                c.append(("B" if stroke else "f") if fill else "S")
            elif it[0] == "C":
                _, x, y, r_, lay, w, fill = it
                r = _rgb(LAYERS[lay][0]); k = 0.5523 * r_
                c.append(f"{r[0]:.3f} {r[1]:.3f} {r[2]:.3f} RG {w:.3f} w [] 0 d")
                if fill:
                    q = _rgb(fill); c.append(f"{q[0]:.3f} {q[1]:.3f} {q[2]:.3f} rg")
                c.append(f"{x + r_:.3f} {y:.3f} m {x + r_:.3f} {y + k:.3f} {x + k:.3f} {y + r_:.3f} {x:.3f} {y + r_:.3f} c "
                         f"{x - k:.3f} {y + r_:.3f} {x - r_:.3f} {y + k:.3f} {x - r_:.3f} {y:.3f} c "
                         f"{x - r_:.3f} {y - k:.3f} {x - k:.3f} {y - r_:.3f} {x:.3f} {y - r_:.3f} c "
                         f"{x + k:.3f} {y - r_:.3f} {x + r_:.3f} {y - k:.3f} {x + r_:.3f} {y:.3f} c {'B' if fill else 'S'}")
            elif it[0] == "T":
                _, x, y, s, h, an, rot, bold, lay = it
                a, r = math.radians(rot), _rgb(LAYERS[lay][0])
                back = {"l": 0, "m": 0.5, "r": 1}[an] * text_width(s, h, bold)
                bx = x + h / 2 * math.sin(a) - back * math.cos(a)
                by = y - h / 2 * math.cos(a) - back * math.sin(a)
                t = s.encode("cp1252", "replace").decode("latin-1").replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
                c.append(f"BT {r[0]:.3f} {r[1]:.3f} {r[2]:.3f} rg /{'F2' if bold else 'F1'} {h / CAP:.3f} Tf "
                         f"{math.cos(a):.4f} {math.sin(a):.4f} {-math.sin(a):.4f} {math.cos(a):.4f} {bx:.3f} {by:.3f} Tm ({t}) Tj ET")
            else:
                _, x, y, w, h, img = it
                im = img.convert("RGB"); d = zlib.compress(im.tobytes(), 6)
                n = add(f"<</Type/XObject/Subtype/Image/Width {im.width}/Height {im.height}/ColorSpace/DeviceRGB/BitsPerComponent 8"
                        f"/Filter/FlateDecode/Length {len(d)}>>stream\n".encode() + d + b"\nendstream")
                xo.append(n); c.append(f"q {w:.3f} 0 0 {h:.3f} {x:.3f} {y:.3f} cm /I{n} Do Q")
        d = zlib.compress("\n".join(c).encode("latin-1"), 6)
        n = add(f"<</Filter/FlateDecode/Length {len(d)}>>stream\n".encode() + d + b"\nendstream")
        xs = "".join(f"/I{q} {q} 0 R" for q in xo)
        kids.append(add(f"<</Type/Page/Parent {pages_id} 0 R/MediaBox[0 0 {sh.size[0] * K:.2f} {sh.size[1] * K:.2f}]/Contents {n} 0 R"
                        f"/Resources<</Font<</F1 {f1} 0 R/F2 {f2} 0 R>>/XObject<<{xs}>>>>>>".encode()))
    objs[0] = f"<</Type/Pages/Count {len(kids)}/Kids[{' '.join(f'{q} 0 R' for q in kids)}]>>".encode()
    cat = add(f"<</Type/Catalog/Pages {pages_id} 0 R>>".encode())
    inf = add(f"<</Title({title.encode('cp1252', 'replace').decode('latin-1')})>>".encode("latin-1"))
    out, pos = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n"), []
    for i, b in enumerate(objs, 1):
        pos.append(len(out)); out += f"{i} 0 obj\n".encode() + b + b"\nendobj\n"
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{p:010d} 00000 n \n".encode() for p in pos)
    out += f"trailer<</Size {len(objs) + 1}/Root {cat} 0 R/Info {inf} 0 R>>\nstartxref\n{x}\n%%EOF".encode()
    return bytes(out)


def to_dxf(sheets, gap=60.0):
    """AutoCAD R12 DXF, all sheets side by side in model space, 1 unit = 1 mm on paper."""
    o = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$LTSCALE", "40", "1.0", "0", "ENDSEC",
         "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LTYPE", "70", "3",
         "0", "LTYPE", "2", "CONTINUOUS", "70", "0", "3", "Solid", "72", "65", "73", "0", "40", "0.0",
         "0", "LTYPE", "2", "DASHED", "70", "0", "3", "Dashed", "72", "65", "73", "2", "40", "3.3", "49", "2.2", "49", "-1.1",
         "0", "LTYPE", "2", "CENTER", "70", "0", "3", "Centre", "72", "65", "73", "4", "40", "10.6", "49", "7.0", "49", "-1.2", "49", "1.2", "49", "-1.2",
         "0", "ENDTAB", "0", "TABLE", "2", "LAYER", "70", str(len(LAYERS))]
    for n, (_, _, col) in LAYERS.items():
        o += ["0", "LAYER", "2", n, "70", "0", "62", str(col), "6", {"HIDDEN": "DASHED", "CENTRE": "CENTER"}.get(n, "CONTINUOUS")]
    o += ["0", "ENDTAB", "0", "TABLE", "2", "STYLE", "70", "1", "0", "STYLE", "2", "STANDARD", "70", "0", "40", "0.0", "41", "0.9", "50", "0.0",
          "71", "0", "42", "2.5", "3", "arial.ttf", "4", "", "0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    f = lambda v: f"{v:.4f}"
    dx = 0.0
    for sh in sheets:
        for it in sh.it + getattr(sh, "dxf_only", []):
            if it[0] == "L":
                _, pts, lay, w, dash, close, fill, stroke = it
                if not stroke:
                    continue
                P = pts + [pts[0]] if close else pts
                if len(P) == 2:
                    o += ["0", "LINE", "8", lay, "10", f(P[0][0] + dx), "20", f(P[0][1]), "11", f(P[1][0] + dx), "21", f(P[1][1])]
                else:
                    o += ["0", "POLYLINE", "8", lay, "66", "1", "70", "0", "10", "0.0", "20", "0.0", "30", "0.0"]
                    for x, y in P:
                        o += ["0", "VERTEX", "8", lay, "10", f(x + dx), "20", f(y)]
                    o += ["0", "SEQEND", "8", lay]
            elif it[0] == "C":
                o += ["0", "CIRCLE", "8", it[4], "10", f(it[1] + dx), "20", f(it[2]), "40", f(it[3])]
            elif it[0] == "T":
                _, x, y, s, h, an, rot, bold, lay = it
                for a, b in (("Ø", "%%c"), ("°", "%%d"), ("±", "%%p"), ("×", "x"), ("–", "-"), ("’", "'"), ("²", "2"), ("³", "3")):
                    s = s.replace(a, b)
                o += ["0", "TEXT", "8", lay, "10", f(x + dx), "20", f(y), "40", f(h), "1", s.encode("ascii", "replace").decode(), "50", f(rot),
                      "72", dict(l="0", m="1", r="2")[an], "73", "2", "11", f(x + dx), "21", f(y)]
        dx += sh.size[0] + gap
    return ("\r\n".join(o + ["0", "ENDSEC", "0", "EOF"]) + "\r\n").encode("ascii")


# ------------------------------------------------------- isometric pictures --
class Iso:
    """Orthographic isometric picture with exact hidden surfaces (depth buffer): flat faces and round bars.
    below=True looks from under the deck. After render(), at(p) gives the sheet position of a 3D point."""

    def __init__(self, below=False, az=45.0, el=None):
        import numpy as np
        self.np = np
        a, e = math.radians(az), math.radians(35.264 if el is None else el) * (-1 if below else 1)
        self.f = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), -math.sin(e)])      # into the picture
        self.r = np.array([math.sin(a), -math.cos(a), 0.0])
        self.u = np.cross(self.r, self.f)
        self.faces, self.edges, self.segs, self.glass = [], [], [], []

    def prism(self, poly, x0, x1, color, axis="x", edges=True, alpha=None, caps=(True, True), pen=None):
        """Polygon (y, z) from x0 to x1 (axis 'x'), or polygon (x, z) from y0 to y1 (axis 'y'). May be non-convex.
        alpha: transparent (0 to 1), for concrete with bars inside. caps: end faces wanted. pen: (layer, width) of its edges."""
        P = (lambda q, s: (s, q[0], q[1])) if axis == "x" else (lambda q, s: (q[0], s, q[1]))
        A, B = [P(q, x0) for q in poly], [P(q, x1) for q in poly]
        put = (lambda f, k=1.0: self.faces.append((f, color))) if alpha is None else (lambda f, k=1.0: self.glass.append((f, color, min(1, alpha * k))))
        for f, c in ((A, caps[0]), (B, caps[1])):
            if c:
                put(f, 1.6)
        n = len(poly)
        for i in range(n):
            put([A[i], A[(i + 1) % n], B[(i + 1) % n], B[i]])
            if edges:
                self.edges += [(A[i], A[(i + 1) % n], pen)] * bool(caps[0]) + [(B[i], B[(i + 1) % n], pen)] * bool(caps[1]) + [(A[i], B[i], pen)]

    def box(self, x0, x1, y0, y1, z0, z1, color, edges=True, **k):
        self.prism([(y0, z0), (y1, z0), (y1, z1), (y0, z1)], x0, x1, color, edges=edges, **k)

    def bar(self, pts, dia, color):
        for p, q in zip(pts[:-1], pts[1:]):
            self.segs.append((p, q, dia / 2000.0, color))

    def _uv(self, p):
        p = self.np.asarray(p, float)
        return p @ self.r, p @ self.u, p @ self.f

    def render(self, sh, x, y, w, h, dpi=170, ss=2, edge_layer="CONCRETE", edge_w=0.3):
        """Draw into the box (x, y, w, h) of the sheet, as large as fits. Visible edges are vector lines."""
        np = self.np
        from PIL import Image, ImageDraw
        pts = [p for f in self.faces + self.glass for p in f[0]] + [p for s in self.segs for p in s[:2]] + [p for e in self.edges for p in e[:2]]
        U = np.array([self._uv(p) for p in pts])
        u0, u1, v0, v1 = U[:, 0].min(), U[:, 0].max(), U[:, 1].min(), U[:, 1].max()
        k = min(w / (u1 - u0), h / (v1 - v0))                             # sheet mm per metre
        ox, oy = x + (w - (u1 - u0) * k) / 2 - u0 * k, y + (h - (v1 - v0) * k) / 2 - v0 * k
        self.k = k
        self.at = lambda p: (ox + self._uv(p)[0] * k, oy + self._uv(p)[1] * k)
        px = dpi / 25.4 * ss
        X0, Y0 = ox + u0 * k - 2, oy + v0 * k - 2
        NW, NH = int(((u1 - u0) * k + 4) * px) // ss * ss, int(((v1 - v0) * k + 4) * px) // ss * ss
        Z = np.full((NH, NW), 1e9, dtype=np.float32)
        C = np.full((NH, NW, 3), 255, dtype=np.uint8)
        scr = lambda U_: ((ox + U_[0] * k - X0) * px, NH - (oy + U_[1] * k - Y0) * px)
        light = np.array([-0.35, -0.75, 0.9]); light /= np.linalg.norm(light)

        Zg = np.full((NH, NW), 1e9, dtype=np.float32) if self.glass else None      # nearest transparent face

        def paint(poly2, depth, rgb, alpha=None):
            xs, ys = [q[0] for q in poly2], [q[1] for q in poly2]
            a, b = max(0, int(min(xs))), min(NW, int(max(xs)) + 2)
            c, d = max(0, int(min(ys))), min(NH, int(max(ys)) + 2)
            if a >= b or c >= d:
                return
            m = Image.new("1", (b - a, d - c)); ImageDraw.Draw(m).polygon([(q[0] - a, q[1] - c) for q in poly2], fill=1)
            m = np.asarray(m)
            da, db, dc = depth
            z = (da * (np.arange(a, b, dtype=np.float32) + 0.5)[None, :] + db * (np.arange(c, d, dtype=np.float32) + 0.5)[:, None] + dc)
            m = m & (z < Z[c:d, a:b])
            if alpha is None:
                Z[c:d, a:b][m] = z[m]; C[c:d, a:b][m] = rgb
            else:
                w_ = C[c:d, a:b]; w_[m] = (w_[m] * (1 - alpha) + rgb * alpha).astype(np.uint8)
                g_ = Zg[c:d, a:b]; g_[m] = np.minimum(g_[m], z[m])

        def flat(f, col, alpha=None):
            P = np.array(f, float)
            nrm = np.zeros(3)
            for i in range(len(P)):
                nrm += np.cross(P[i], P[(i + 1) % len(P)])
            ln = np.linalg.norm(nrm)
            if ln < 1e-12:
                return
            nrm /= ln
            c_ = float(nrm @ self.f)
            if abs(c_) < 1e-6:
                return
            if c_ > 0:
                nrm = -nrm
            uvd = [self._uv(p) for p in P]
            S = [scr(q) for q in uvd]
            # depth is linear on the picture: solve on the plane
            d0 = float(nrm @ P[0]); nr, nu, nf = nrm @ self.r, nrm @ self.u, nrm @ self.f
            ku, kv = 1 / (k * px), -1 / (k * px)                         # metres per pixel
            uz, vz = (X0 - ox) / k, (Y0 - oy) / k + NH / px / k
            A_, B_ = -nr / nf * ku, -nu / nf * kv
            C_ = (d0 - nr * uz - nu * vz) / nf
            shade = 0.62 + 0.42 * max(0.0, float(nrm @ (light if self.f[2] < 0 else light * np.array([1, 1, -0.6]))))
            paint(S, (A_, B_, C_), np.clip(np.array(_rgb(col)) * 255 * shade, 0, 255).astype(np.uint8), alpha)
        for f, col in self.faces:
            flat(f, col)
        short = []
        for p, q, r_, col in self.segs:                                  # short pieces: small windows, much faster
            p, q = np.array(p, float), np.array(q, float)
            n = max(1, int(np.linalg.norm(q - p) * k * px / (70 * ss)))
            short += [(p + (q - p) * i / n, p + (q - p) * (i + 1) / n, r_, col, i in (0,), i == n - 1) for i in range(n)]
        for p, q, r_, col, e0, e1 in short:
            a_, b_ = self._uv(p), self._uv(q)
            sa, sb = np.array(scr(a_)), np.array(scr(b_))
            t = sb - sa; ln = np.hypot(*t)
            base = np.array(_rgb(col)) * 255
            R = max(r_ * k * px, 1.0 * ss)
            if ln < 0.3:
                continue
            t /= ln; nn = np.array([-t[1], t[0]])
            if nn[1] > 0:
                nn = -nn                                                  # towards the top of the picture: lit side
            g = (b_[2] - a_[2]) / ln
            ea, eb = (0.35 * R if e0 else 0.7), (0.35 * R if e1 else 0.7)
            c0, c1 = max(0, int(min(sa[0], sb[0]) - R - 1)), min(NW, int(max(sa[0], sb[0]) + R + 2))
            d0_, d1_ = max(0, int(min(sa[1], sb[1]) - R - 1)), min(NH, int(max(sa[1], sb[1]) + R + 2))
            if c0 >= c1 or d0_ >= d1_:
                continue
            gx_ = np.arange(c0, c1, dtype=np.float32)[None, :] + 0.5 - sa[0]
            gy_ = np.arange(d0_, d1_, dtype=np.float32)[:, None] + 0.5 - sa[1]
            along, off = gx_ * t[0] + gy_ * t[1], (gx_ * nn[0] + gy_ * nn[1]) / R
            m = (np.abs(off) <= 1) & (along >= -ea) & (along <= ln + eb)
            if not m.any():
                continue
            hgt = np.sqrt(np.clip(1 - off * off, 0, 1))
            z = a_[2] + g * along - r_ * hgt
            zw = Z[d0_:d1_, c0:c1]
            m &= z < zw
            zw[m] = z[m]
            v = (0.45 + 0.6 * np.clip(0.45 * off + 0.89 * hgt, 0, 1))[m][:, None]
            hi = (np.clip(0.45 * off + 0.89 * hgt, 0, 1)[m][:, None]) ** 18 * 90
            C[d0_:d1_, c0:c1][m] = np.clip(base * v + hi, 0, 255).astype(np.uint8)
        for f, col, al in self.glass:
            flat(f, col, al)
        im = Image.fromarray(C).resize((NW // ss, NH // ss), Image.BOX)
        sh.image(X0, Y0, NW / px, NH / px, im)
        # visible parts of the edges, tested against the depth buffer
        dx_only = sh.__dict__.setdefault("dxf_only", [])
        for p, q, pen in self.edges:
            p, q = np.array(p, float), np.array(q, float)
            lay_, wd_ = pen or (edge_layer, edge_w)
            n = max(2, int(np.linalg.norm(q - p) * k / 0.6))
            vis, run, back = [], [], False
            for i in range(n + 1):
                pt = p + (q - p) * i / n
                uv = self._uv(pt); sx, sy = scr(uv)
                ix, iy = int(sx), int(sy)
                win = Z[max(0, iy - 2):iy + 3, max(0, ix - 2):ix + 3]
                ok = win.size == 0 or uv[2] <= float(win.max()) + 0.012
                bk = False
                if ok and Zg is not None:                                # behind a transparent face: thin dashed
                    wg = Zg[max(0, iy - 2):iy + 3, max(0, ix - 2):ix + 3]
                    bk = wg.size > 0 and uv[2] > float(wg.max()) + 0.012
                if run and bk != back:
                    vis.append((run, back)); run = [run[-1]]
                back = bk
                if ok:
                    run.append(self.at(pt))
                elif run:
                    vis.append((run, back)); run = []
            if run:
                vis.append((run, back))
            for r, bk in vis:
                if len(r) > 1:
                    sh.line([r[0], r[-1]], "HIDDEN" if bk else lay_, w=min(0.13, wd_) if bk else wd_, dash=(1.6, 1.0) if bk else ())
        for p, q, r_, col in self.segs:                                  # bars as centre lines in the DXF
            lay = next((l for l, v in LAYERS.items() if v[0] == col and l.startswith("RB")), "THIN")
            dx_only.append(("L", [self.at(p), self.at(q)], lay, 0.2, (), False, None, True))
        return k
