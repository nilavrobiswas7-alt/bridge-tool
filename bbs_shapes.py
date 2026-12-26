"""Bar shape sketches for the bar bending schedule, drawn in the manner of IS 2502:1963 / SP 34:1987
(shape not to scale, dimensions in mm written on each segment).

draw(geom, dia) returns PNG bytes. geom comes from detailing.detail() schedule rows:
  {"type": "bar", "a": straight length, "legs": [left, right]}, each leg None or ["up"|"down", length]
  {"type": "link", "a": width, "b": height, "hook": hook length}   (closed link, two 135° hooks)
"""
import base64
import io
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

S = 3                      # supersampling factor (drawn large, then reduced: smooth lines)
W, H = 300, 96             # output size in pixels
INK, DIM = (20, 20, 20), (40, 70, 160)


def _font(px):
    for name in ("DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            continue
    return ImageFont.load_default()


def _text(d, xy, s, f, anchor="mm", fill=DIM):
    d.text(xy, s, font=f, fill=fill, anchor=anchor)


def _arc_pts(cx, cy, r, a0, a1, n=8):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def _poly_round(pts, r):
    """Polyline with rounded corners (radius r, pixels), to show the bends."""
    out = [pts[0]]
    for (x0, y0), (x1, y1), (x2, y2) in zip(pts[:-2], pts[1:-1], pts[2:]):
        u = ((x1 - x0), (y1 - y0)); v = ((x2 - x1), (y2 - y1))
        lu, lv = math.hypot(*u), math.hypot(*v)
        u = (u[0] / lu, u[1] / lu); v = (v[0] / lv, v[1] / lv)
        rr = min(r, lu / 2, lv / 2)
        p1 = (x1 - u[0] * rr, y1 - u[1] * rr); p2 = (x1 + v[0] * rr, y1 + v[1] * rr)
        for k in range(7):                                   # quadratic Bezier through the corner
            t = k / 6
            out.append(((1 - t) ** 2 * p1[0] + 2 * (1 - t) * t * x1 + t * t * p2[0],
                        (1 - t) ** 2 * p1[1] + 2 * (1 - t) * t * y1 + t * t * p2[1]))
    out.append(pts[-1])
    return out


def _mm(v):
    return f"{int(round(v)):,}".replace(",", " ")


@lru_cache(maxsize=256)
def _draw(key):
    geom = eval(key)                                         # key is repr() of a plain dict made by us
    img = Image.new("RGB", (W * S, H * S), "white")
    d = ImageDraw.Draw(img)
    f = _font(12 * S)
    lw = 3 * S
    if geom["type"] == "link":
        a, b, hook = geom["a"], geom["b"], geom["hook"]
        hmax, wmax = 62 * S, 150 * S
        sc = min(hmax / b, wmax / a)
        w_, h_ = max(a * sc, 26 * S), max(b * sc, 26 * S)
        x0, y0 = (W * S - w_) / 2 - 18 * S, (H * S - h_) / 2 + 2 * S
        x1, y1 = x0 + w_, y0 + h_
        r = 5 * S
        # the loop, then its two 135° hooks at the top-left corner (the second slightly offset)
        loop = _poly_round([(x0, y0), (x0, y1), (x1, y1), (x1, y0), (x0, y0)], r)
        d.line(loop, fill=INK, width=lw, joint="curve")
        d.line([(x0 + 2 * S, y0 + 1 * S), (x0 + 15 * S, y0 + 14 * S)], fill=INK, width=lw)
        d.line([(x0 + 5 * S, y0 - 1 * S), (x0 + 18 * S, y0 + 12 * S)], fill=INK, width=lw)
        _text(d, ((x0 + x1) / 2, y1 + 9 * S), _mm(a), f)
        _text(d, (x1 + 6 * S, (y0 + y1) / 2), _mm(b), f, anchor="lm")
        _text(d, (x1 + 6 * S, y0 + 2 * S), f"hooks 135°, {_mm(hook)}", _font(10 * S), anchor="lm", fill=(90, 90, 90))
    else:
        a = geom["a"]
        legs = geom.get("legs") or [None, None]
        lx, rx = 34 * S, (W - 34) * S
        ymid = H * S / 2
        up = [lg for lg in legs if lg]
        if up and all(lg[0] == "up" for lg in up):
            yb = ymid + 18 * S                              # bar low, legs rise
        elif up:
            yb = ymid - 18 * S                              # bar high, legs drop
        else:
            yb = ymid + 4 * S
        hl = 32 * S
        pts = []
        L, R = legs[0], legs[1]
        if L:
            pts.append((lx, yb - hl if L[0] == "up" else yb + hl))
        pts += [(lx, yb), (rx, yb)]
        if R:
            pts.append((rx, yb - hl if R[0] == "up" else yb + hl))
        line = _poly_round(pts, 7 * S) if len(pts) > 2 else pts
        d.line(line, fill=INK, width=lw, joint="curve")
        ya = yb - 11 * S
        if up and up[0][0] == "up":
            ya = yb + 12 * S                                # straight dimension under the bar when legs rise
        _text(d, ((lx + rx) / 2, ya), _mm(a), f)
        for leg, x, side in ((L, lx, "rm"), (R, rx, "lm")):
            if leg:
                ym = yb - hl / 2 if leg[0] == "up" else yb + hl / 2
                _text(d, (x - 6 * S if side == "rm" else x + 6 * S, ym), _mm(leg[1]), f, anchor=side)
    img = img.resize((W, H), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def draw(geom, dia=None):
    """PNG bytes of the bar shape."""
    return _draw(repr({k: (list(v) if isinstance(v, tuple) else v) for k, v in geom.items()}))


def data_uri(geom):
    return "data:image/png;base64," + base64.b64encode(draw(geom)).decode()


def schedule_xlsx(rows, title="Bar bending schedule", total=None, by_dia=None):
    """Excel workbook of the schedule with the shape sketch in the Shape column. Returns bytes."""
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = Workbook()
    ws = wb.active
    ws.title = "BBS"
    cols = ["Mark", "Member", "Bar (mm)", "Shape", "No.", "Cutting length (m)", "Lap (mm)", "Total length (m)",
            "Unit mass (kg/m)", "Weight (kg)", "Note"]
    widths = [7, 34, 8, 44, 7, 11, 9, 11, 10, 11, 60]
    ws.append([title])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(cols)
    thin = Side(style="thin", color="999999")
    for i, (c, wd) in enumerate(zip(cols, widths), start=1):
        cell = ws.cell(row=2, column=i)
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DCE3EC")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
        ws.column_dimensions[cell.column_letter].width = wd
    ws.row_dimensions[2].height = 32
    for r_i, row in enumerate(rows, start=3):
        vals = [row["Mark"], row["Member"], row["Bar (mm)"], row["Shape"], row["No."], row["Cutting length (m)"],
                row.get("Lap (mm)") or "", row["Total length (m)"], row["Unit mass (kg/m)"], row["Weight (kg)"], row["Note"]]
        for c_i, v in enumerate(vals, start=1):
            cell = ws.cell(row=r_i, column=c_i, value=v)
            cell.alignment = Alignment(vertical="center", wrap_text=c_i in (2, 11),
                                       horizontal="center" if c_i in (1, 3, 5, 6, 7, 8, 9, 10) else "left")
            cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
        ws.cell(row=r_i, column=6).number_format = "0.000"
        ws.cell(row=r_i, column=9).number_format = "0.000"
        ws.cell(row=r_i, column=4).value = None
        ws.row_dimensions[r_i].height = 54
        if row.get("geom"):
            im = XLImage(io.BytesIO(draw(row["geom"])))
            im.width, im.height = 240, 77                      # fits the 44-wide column and 54 pt row
            ws.add_image(im, f"D{r_i}")
    r_i = len(rows) + 3
    if by_dia:
        for dia, wt in by_dia.items():
            ws.cell(row=r_i, column=2, value=f"Total, {dia} mm bars")
            ws.cell(row=r_i, column=10, value=wt)
            r_i += 1
    if total is not None:
        ws.cell(row=r_i, column=2, value="Total reinforcement").font = Font(bold=True)
        ws.cell(row=r_i, column=10, value=round(total, 1)).font = Font(bold=True)
    ws.freeze_panes = "A3"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.print_title_rows = "2:2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
