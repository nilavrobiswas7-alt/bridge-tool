"""Validation: run the engine on textbook Example 8.7 (bridge2.pdf, slides 36-54)
and compare every number the book prints with the engine's value.

Run:  python -m validation.example_8_7     (from the project folder)
Writes output/example_8_7_report.html and output/example_8_7.std
"""
import html
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from inputs import BridgeInput
from engine import run_design
from report import render_report
from staad import write_std

# Example 8.7 data. The book chose 16 mm bars at 150 mm in the slab; we fix
# the same spacing so the checks that follow are comparable.
EXAMPLE_8_7 = BridgeInput(name="Example 8.7: 16 m RCC T-beam bridge (Class AA tracked)",
                          span=16.0, carriageway=7.5, n_girders=3, girder_spacing=2.5, slab_thickness=0.20, girder_width=0.30,
                          slab_bar_spacing_mm=150,
                          # Choices the textbook made that differ from IRC 6:2017 / IRC 112:2020,
                          # kept here so the example can be compared with the book:
                          gamma_concrete=24.0, gamma_surfacing_uls=1.35, gamma_surfacing_sls=1.0,
                          edge="kerb", poisson=0.15, cross_girder_impact_own_span=False,
                          vehicles=("AA_T",), class_a=False, cantilever_root_thickness=None)   # the book checks Class AA tracked only

# (section, symbol, book value, slide, why the engine may differ)
BOOK = [
    ("Deck slab", "m_1", 0.085, 38, "Engine computes Pigeaud coefficients from plate theory; the book reads curves by eye."),
    ("Deck slab", "m_2", 0.024, 38, "As above."),
    ("Deck slab", "M_{BL}", 31.01, 38, "Follows m₁, m₂."),
    ("Deck slab", "M_{LL}", 12.845, 38, "Follows m₁, m₂."),
    ("Deck slab", "m_{1d}", 0.049, 40, ""),
    ("Deck slab", "m_{2d}", 0.015, 40, "Chart reading."),
    ("Deck slab", "M_{BD}", 2.688, 40, ""),
    ("Deck slab", "M_{LD}", 1.174, 40, "Follows the Pigeaud coefficients."),
    ("Deck slab", "b_{eff}", 5.0, 39, "α: engine table gives 2.55 at ratio 1.68, book uses 2.52."),
    ("Deck slab", "V_{BL}", 59.5, 39, "Follows b_eff."),
    ("Deck slab", "V_{BD}", 7.216, 40, ""),
    ("Deck slab", "M_u", 50.13, 41, "Follows M_BL."),
    ("Deck slab", "M_{uL}", 20.85, 41, "Follows M_LL."),
    ("Deck slab", "V_u", 99.0, 41, "Follows V_BL."),
    ("Deck slab", "A_{st}", 1047, 42, "Closed-form equation vs SP 16 table."),
    ("Deck slab", "V_{Rd,c}", 98.5, 42, "Arithmetic slip in the book: its own formula with its own numbers gives 94.0 kN. "
                                        "So V_u (99 kN) actually exceeds V_Rd,c: the slab fails shear by about 5% and the book's 'safe' is not right."),
    ("Deck slab", "\\sigma_s", 168, 43, "Engine uses DL + LL (rare combination); the book used LL moment only."),
    ("Main girders", "R_A", 0.5536, 44, ""),
    ("Main girders", "R_B", 0.3333, 44, ""),
    ("Main girders", "M_{LL,0}", 2485, 46, ""),
    ("Main girders", "M_{L,A}", 1513, 46, ""),
    ("Main girders", "M_{L,B}", 912, 46, ""),
    ("Main girders", "V_{L,B}", 402.6, 46, ""),
    ("Main girders", "V_{L,A}", 280.5, 46, "The book keeps the vehicle placed for girder B. The engine moves it as close to the kerb as "
                                           "allowed, which gives the outer girder its largest shear."),
    ("Main girders", "g_{side}", 15.116, 45, ""),
    ("Main girders", "g_d", 21.66, 45, ""),
    ("Main girders", "g_r", 10.08, 48, ""),
    ("Main girders", "w", 31.74, 48, ""),
    ("Main girders", "P_{cg}", 25.2, 48, ""),
    ("Main girders", "M_D", 1218, 48, ""),
    ("Main girders", "V_D", 292, 48, ""),
    ("Main girders", "M_{u,A}", 3914, 49, ""),
    ("Main girders", "M_{u,B}", 3012, 49, ""),
    ("Main girders", "V_{u,A}", 814.4, 49, "Follows V_L,A."),
    ("Main girders", "V_{u,B}", 998, 49, ""),
    ("Main girders", "x_u", 125, 50, "Engine uses the IRC 112 Cl. 7.6.1.2 effective flange for the outer girder (3.1 m); the book used 2.5 m."),
    ("Main girders", "A_{st}", 7753, 50, "Follows the flange width; both give 16 bars of 25 mm."),
    ("Main girders", "n", 16, 50, ""),
    ("Main girders", "V_{Rd,c}", 278, 51, "Arithmetic slip in the book: 0.12 × 1.37 × (80 × 0.018 × 25)^0.33 × 300 × 1450 = 234 kN."),
    ("Main girders", "s_v", 200, 51, "Method differs. The book subtracts V_Rd,c and uses a 45° strut. IRC 112 Cl. 10.3.3 makes the links carry the full "
                                     "shear with a variable strut angle (here cot θ = 1.88). Both are safe; the book's 200 mm is more conservative."),
    ("Cross girders", "g_{sl}", 8.2, 53, ""),
    ("Cross girders", "w_{cg}", 18.28, 53, ""),
    ("Cross girders", "R_D", 30.47, 53, ""),
    ("Cross girders", "P", 271.25, 53, ""),
    ("Cross girders", "M_L", 293.37, 53, ""),
    ("Cross girders", "M_D", 25.10, 53, ""),
    ("Cross girders", "V_L", 198.917, 53, "The book keeps the tracks centred for moment. The engine also moves them towards the kerb, "
                                         "which raises the outer reaction and so the shear. (The book prints '× 1.5' but uses 1.1.)"),
    ("Cross girders", "M_u", 474, 53, ""),
    ("Cross girders", "V_u", 337, 54, "Follows V_L. (Arithmetic slip in the book: 1.35 × 30.47 + 1.5 × 198.917 = 339.5 kN.)"),
    ("Cross girders", "n_{cg}", 4, 54, "Book provides 4 bars as a detailing choice; 2 bars of 25 mm meet the strength requirement."),
]


def compare(res):
    log = res["log"]
    rows = []
    for sec, sym, book, slide, why in BOOK:
        eng = log.get(sym, sec)
        diff = (eng - book) / book * 100
        status = "match" if abs(diff) <= 2 else ("close" if abs(diff) <= 5 else "differs")
        rows.append({"section": sec, "symbol": sym, "book": book, "engine": eng, "diff": diff,
                     "status": status, "slide": slide, "why": why})
    return rows


def comparison_html(rows):
    colour = {"match": "#e6f4ea", "close": "#fff8e1", "differs": "#fdecea"}
    n = {k: sum(r["status"] == k for r in rows) for k in colour}
    body = "".join(
        f"<tr style='background:{colour[r['status']]}'><td>{html.escape(r['section'])}</td>"
        f"<td>\\({r['symbol']}\\)</td><td class='num'>{r['book']:g}</td><td class='num'>{r['engine']:.4g}</td>"
        f"<td class='num'>{r['diff']:+.1f}%</td><td>{r['slide']}</td><td>{html.escape(r['why'])}</td></tr>"
        for r in rows)
    return (f"<h2>Validation against textbook Example 8.7</h2>"
            f"<p>{len(rows)} values compared: <b>{n['match']}</b> within 2%, <b>{n['close']}</b> within 5%, "
            f"<b>{n['differs']}</b> differ by more than 5%. Every difference has a stated reason.</p>"
            f"<table><tr><th>Element</th><th>Quantity</th><th>Book</th><th>Engine</th><th>Diff.</th>"
            f"<th>Slide</th><th>Reason for difference</th></tr>{body}</table>")


def main():
    res = run_design(EXAMPLE_8_7)
    rows = compare(res)
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "example_8_7_report.html"), "w") as f:
        f.write(render_report(res, comparison_html(rows)))
    with open(os.path.join(out, "example_8_7.std"), "w") as f:
        f.write(write_std(EXAMPLE_8_7, res))
    for r in rows:
        print(f"{r['status']:8} {r['section'][:12]:12} {r['symbol']:14} book {r['book']:>9g}  "
              f"engine {r['engine']:>9.4g}  {r['diff']:+6.1f}%")
    print("Warnings:", res["log"].warnings)


if __name__ == "__main__":
    main()
