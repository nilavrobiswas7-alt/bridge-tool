"""Bar shape sketches for the bar bending schedule, drawn in the manner of IS 2502:1963 / SP 34:1987
(shape not to scale, dimensions in mm written on each segment).

draw(geom, dia) returns PNG bytes. geom comes from detailing.detail() schedule rows:
  {"type": "bar", "a": straight length, "legs": [left, right]}, each leg None or ["up"|"down", length]
  {"type": "path", "seg": [lengths], "pts": [[u, z], ...]}   (bar bent to the points given, in mm)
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
    img = Image.new("RGBA", (W * S, H * S), (255, 255, 255, 0))      # transparent background
    d = ImageDraw.Draw(img)
    f = _font(12 * S)
    lw = 3 * S
    if geom["type"] == "link":
        a, b, hook = geom["a"], geom["b"], geom["hook"]
        hmax, wmax = 54 * S, 150 * S
        sc = min(hmax / b, wmax / a)
        w_, h_ = max(a * sc, 26 * S), max(b * sc, 26 * S)
        x0, y0 = (W * S - w_) / 2 - 18 * S, (H * S - h_) / 2 - 3 * S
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
    elif geom["type"] == "path":
        P = geom["pts"]
        # drawn turned on its side: the upright part runs across the sketch, so long bars stay readable
        Q = [(z, u) for u, z in P]
        x_, y_ = [q[0] for q in Q], [q[1] for q in Q]
        wx, wy = 190 * S, 46 * S
        fx, fy = wx / (max(x_) - min(x_)), wy / (max(y_) - min(y_))
        X0, Y0 = 60 * S, 24 * S
        pts = [(X0 + (a_ - min(x_)) * fx, Y0 + (b_ - min(y_)) * fy) for a_, b_ in Q]
        d.line(_poly_round(pts, 6 * S), fill=INK, width=lw, joint="curve")
        for i, ((xa, ya), (xb, yb)) in enumerate(zip(pts[:-1], pts[1:])):
            xm, ym = (xa + xb) / 2, (ya + yb) / 2
            if i == 0:
                _text(d, (xm - 6 * S, ym), _mm(geom["seg"][i]), f, anchor="rm")
            else:
                up = ym - 11 * S if (ya + yb) / 2 <= H * S / 2 + 6 * S else ym + 12 * S
                _text(d, (xm, up), _mm(geom["seg"][i]), f)
    else:
        a = geom["a"]
        legs = geom.get("legs") or [None, None]
        lx, rx = 44 * S, (W - 44) * S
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


def _kg(v):
    return f"{v:,.0f}".replace(",", " ")


def dia_text(by_dia):
    return ", ".join(f"{d} mm: {_kg(w)} kg" for d, w in by_dia.items())


def schedule_xlsx(rows, title="Bar bending schedule", total=None, by_dia=None, sections=None):
    """Excel workbook of the schedule, in member sections (deck slab, main girders, cross girders), with the
    shape sketch inside each Shape cell. Returns bytes."""
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
    from openpyxl.drawing.xdr import XDRPositiveSize2D
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils.units import pixels_to_EMU

    if sections is None:
        sections = [{"name": "", "rows": rows, "kg": sum(r["Weight (kg)"] for r in rows), "by_dia": by_dia or {}}]
    wb = Workbook()
    ws = wb.active
    ws.title = "BBS"
    cols = ["Sl. No.", "Mark", "Member", "Bar (mm)", "Shape (mm, not to scale)", "Spacing (mm)", "No.", "Cutting length (m)", "Lap (mm)",
            "Total length (m)", "Unit mass (kg/m)", "Weight (kg)", "Note"]
    widths = [6, 7, 30, 8, 40, 10, 7, 11, 9, 11, 10, 11, 60]
    ncol = len(cols)
    bold = Font(bold=True)
    fill = lambda c: PatternFill("solid", fgColor=c)
    thin = Side(style="thin", color="8C96A3")
    box = Border(top=thin, bottom=thin, left=thin, right=thin)

    def put(r, c, v=None, font=None, bg=None, **al):
        cell = ws.cell(row=r, column=c, value=v)
        cell.border = box
        if al:
            cell.alignment = Alignment(**al)
        if font:
            cell.font = font
        if bg:
            cell.fill = fill(bg)
        return cell

    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=13)
    for i, (c, wd) in enumerate(zip(cols, widths), start=1):
        cell = put(2, i, c, bold, "DCE3EC", horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[cell.column_letter].width = wd
    ws.row_dimensions[2].height = 32
    pic_w, pic_h, row_pt = 210, 67, 54                       # sketch 210 x 67 px in a 285 x 72 px cell
    off_x, off_y = (widths[4] * 7 + 5 - pic_w) // 2, (row_pt * 4 // 3 - pic_h) // 2
    r_i = 3
    for sec in sections:
        if sec["name"]:
            for c in range(1, ncol + 1):
                put(r_i, c, bg="2F4A6D")
            put(r_i, 1, f"{sec['name'].upper()}   ({len(sec['rows'])} bar marks)", Font(bold=True, color="FFFFFF", size=12),
                vertical="center", indent=1)
            ws.merge_cells(start_row=r_i, start_column=1, end_row=r_i, end_column=ncol)
            ws.row_dimensions[r_i].height = 22
            r_i += 1
        for row in sec["rows"]:
            vals = [row["Sl. No."], row["Mark"], row["Member"], row["Bar (mm)"], None, row["Spacing (mm)"] or "–", row["No."], row["Cutting length (m)"],
                    row.get("Lap (mm)") or "–", row["Total length (m)"], row["Unit mass (kg/m)"], row["Weight (kg)"], row["Note"]]
            for c, v in enumerate(vals, start=1):
                put(r_i, c, v, vertical="center", wrap_text=c in (3, 13), horizontal="left" if c in (3, 5, 13) else "center")
            ws.cell(row=r_i, column=8).number_format = ws.cell(row=r_i, column=11).number_format = "0.000"
            ws.row_dimensions[r_i].height = row_pt
            if row.get("geom"):
                im = XLImage(io.BytesIO(draw(row["geom"])))
                im.anchor = OneCellAnchor(_from=AnchorMarker(col=4, colOff=pixels_to_EMU(off_x), row=r_i - 1, rowOff=pixels_to_EMU(off_y)),
                                          ext=XDRPositiveSize2D(pixels_to_EMU(pic_w), pixels_to_EMU(pic_h)))
                ws.add_image(im)
            r_i += 1
        if sec["name"]:
            for c in range(1, ncol + 1):
                put(r_i, c, bg="EEF2F7")
            put(r_i, 3, f"Subtotal: {sec['name'].lower()}", bold)
            put(r_i, 12, round(sec["kg"], 1), bold, horizontal="center")
            put(r_i, 13, dia_text(sec["by_dia"]))
            ws.row_dimensions[r_i].height = 20
            r_i += 2
    if by_dia:
        ws.cell(row=r_i, column=3, value="Whole superstructure, by bar size").font = bold
        r_i += 1
        for dia, wt in by_dia.items():
            put(r_i, 3, f"{dia} mm bars")
            put(r_i, 12, wt, horizontal="center")
            r_i += 1
    if total is not None:
        put(r_i, 3, "Total reinforcement", bold, "DCE3EC")
        put(r_i, 12, round(total, 1), bold, "DCE3EC", horizontal="center")
    ws.freeze_panes = "A3"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.print_title_rows = "2:2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def style_word_table(tb, layout, shape_col, width_cm):
    """Finish a Word schedule table. layout has one entry per row after the heading: ("head", text) is merged and
    shaded, ("sub", None) is shaded, ("bar", geom) gets its sketch in the Shape cell."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    def shade(cell, colour):
        pr = cell._tc.get_or_add_tcPr()
        for old in pr.findall(qn("w:shd")):
            pr.remove(old)
        sh = OxmlElement("w:shd")
        for k, v in (("val", "clear"), ("color", "auto"), ("fill", colour)):
            sh.set(qn("w:" + k), v)
        pr.append(sh)

    def clear(p):
        for r in list(p.runs):
            r._r.getparent().remove(r._r)

    for i, (kind, val) in enumerate(layout, start=1):
        row = tb.rows[i]
        if kind == "head":
            c = row.cells[0].merge(row.cells[-1])
            for p in c.paragraphs[1:]:
                p._p.getparent().remove(p._p)
            p = c.paragraphs[0]
            clear(p)
            run = p.add_run(val)
            run.bold, run.font.size, run.font.color.rgb = True, Pt(10), RGBColor(255, 255, 255)
            p.paragraph_format.keep_with_next = True
            shade(c, "2F4A6D")
        elif kind == "sub":
            for c in row.cells:
                shade(c, "EEF2F7")
        elif val:
            p = row.cells[shape_col].paragraphs[0]
            clear(p)
            p.add_run().add_picture(io.BytesIO(draw(val)), width=Cm(width_cm))
