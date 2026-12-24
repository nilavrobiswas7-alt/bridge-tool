"""Streamlit interface for the RCC T-girder bridge design engine (v1).

Run:  streamlit run app.py
Works with the files either in package folders (bridgedesign/, validation/)
or all in one folder (as on GitHub).
"""
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

try:
    from bridgedesign.inputs import BridgeInput, validate_scope
    from bridgedesign.engine import run_design
    from bridgedesign.report import render_report
    from bridgedesign.staad import write_std
    from bridgedesign.design import courbon_factors
    from bridgedesign import irc
    from validation.example_8_7 import EXAMPLE_8_7, compare, comparison_html
    from bridgedesign.model3d import build_model, bar_schedule, LAYERS
    from bridgedesign.designdoc import build_document, to_docx, to_report_docx, ABBREVIATIONS
except ImportError:
    from model3d import build_model, bar_schedule, LAYERS
    from designdoc import build_document, to_docx, to_report_docx, ABBREVIATIONS
    from inputs import BridgeInput, validate_scope
    from engine import run_design
    from report import render_report
    from staad import write_std
    from design import courbon_factors
    import irc
    from example_8_7 import EXAMPLE_8_7, compare, comparison_html

st.set_page_config(page_title="RCC T-girder bridge design", page_icon="🌉", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 2rem; max-width: 1250px;}
div[data-testid="stMetricValue"] {font-size: 1.55rem;}
.pill {display:inline-block;padding:2px 10px;border-radius:999px;font-size:.8rem;margin-right:6px;}
.pill-ok {background:#e6f4ea;color:#137333;} .pill-bad {background:#fce8e6;color:#a50e0e;}
.pill-info {background:#e8f0fe;color:#174ea6;}
</style>""", unsafe_allow_html=True)

AA = irc.CLASS_AA_TRACKED

# ------------------------------------------------------------------ inputs --
with st.sidebar:
    st.header("Bridge inputs")
    mode = st.radio("Start from", ["Textbook Example 8.7", "My own bridge"],
                    help="Example 8.7 reproduces the worked example from your slides and "
                         "compares every value with the book. Choose 'My own bridge' to change inputs.")
    example = mode == "Textbook Example 8.7"
    base = EXAMPLE_8_7 if example else BridgeInput()
    lock = example

    with st.expander("Geometry", expanded=True):
        span = st.number_input("Span, c/c of bearings (m)", 10.0, 25.0, base.span, 0.5, disabled=lock,
                               help="v1 covers 10–25 m, the economical range for RCC T-girders.")
        cw = st.number_input("Carriageway width (m)", 5.5, 11.0, base.carriageway, 0.25, disabled=lock)
        ng = st.number_input("Number of girders", 3, 6, base.n_girders, disabled=lock)
        sp = st.number_input("Girder spacing (m)", 1.8, 3.5, base.girder_spacing, 0.1, disabled=lock)
        auto_d = st.checkbox("Girder depth = span / 10", value=True, disabled=lock)
        depth = None if auto_d else st.number_input("Girder depth (m)", 0.8, 3.0, round(span / 10, 2), 0.05,
                                                     disabled=lock)
        slab_t = st.number_input("Deck slab thickness (m)", 0.18, 0.30, base.slab_thickness, 0.01, disabled=lock)
        cgs = st.number_input("Cross girder spacing (m)", 3.0, 6.0, base.cross_girder_spacing, 0.5, disabled=lock)

    with st.expander("Materials"):
        fck = st.selectbox("Concrete grade", [25, 30, 35, 40, 45, 50], index=0, disabled=lock,
                           format_func=lambda v: f"M{v}")
        fyk = st.selectbox("Steel grade", [415, 500], index=0, disabled=lock,
                           format_func=lambda v: f"Fe {v}")

    with st.expander("Reinforcement choices"):
        slab_bar = st.selectbox("Deck slab main bar (mm)", [12, 16, 20], index=1, disabled=lock)
        girder_bar = st.selectbox("Girder main bar (mm)", [20, 25, 32], index=1, disabled=lock)
        stirrup = st.selectbox("Girder link bar (mm)", [8, 10, 12], index=1, disabled=lock)

    with st.expander("Code values used"):
        if example:
            st.caption("Example 8.7 keeps the textbook's choices so it can be compared with the book: "
                       "concrete 24 kN/m³, 1.35 on surfacing, Poisson's ratio 0.15, cross girder impact from the bridge span.")
        else:
            st.caption("Concrete 25 kN/m³ and asphalt 22 kN/m³ (IRC 6:2017 Cl. 203); load factors 1.35 structure, "
                       "1.75 surfacing, 1.5 live load (IRC 6:2017 Table B.2); SLS 1.2 on surfacing (Table B.3); "
                       "Poisson's ratio 0.2 (IRC 112:2020 B3.1); E_c from IRC 112:2020 Table 6.5.")
    st.caption("Loading: IRC Class AA tracked (v1). Codes: IRC 6:2017, IRC 112:2020.")

inp = EXAMPLE_8_7 if example else BridgeInput(
    name="Example 8.7: 16 m RCC T-beam bridge" if example else f"{span:g} m RCC T-girder bridge",
    span=span, carriageway=cw, n_girders=int(ng), girder_spacing=sp, girder_depth=depth,
    slab_thickness=slab_t, cross_girder_spacing=cgs, fck=float(fck), fyk=float(fyk),
    slab_bar_mm=float(slab_bar), girder_bar_mm=float(girder_bar), stirrup_bar_mm=float(stirrup),
    slab_bar_spacing_mm=150 if example else None)

problems = validate_scope(inp)
if problems:
    st.title("RCC T-girder bridge design")
    st.error("These inputs are outside what version 1 can design:")
    for p in problems:
        st.markdown(f"- {p}")
    st.stop()

try:
    res = run_design(inp)
except ValueError as err:
    st.title("RCC T-girder bridge design")
    st.error(f"This bridge cannot be designed with these inputs. {err}")
    st.stop()
log = res["log"]
s, g, c, gr = res["slab"], res["girders"], res["cross"], res["grillage"]
used = res["input"]          # engine may adjust e.g. effective cover


def area(d):
    return math.pi * d * d / 4


# ------------------------------------------------------------------ checks --
def check(element, name, demand, capacity, unit, lower_is_ok=True):
    if (capacity if lower_is_ok else demand) <= 0:
        util = float("inf")          # e.g. crack tables give no bar above 320 MPa
    else:
        util = demand / capacity if lower_is_ok else capacity / demand
    return {"Element": element, "Check": name, "Demand": demand, "Capacity": capacity,
            "Unit": unit, "Utilisation": util, "Status": "Pass" if util <= 1.0 + 1e-9 else "Fail"}


checks = [
    check("Deck slab", "Bending steel", s["Ast"], s["As_prov"], "mm²/m"),
    check("Deck slab", "Shear without links", s["Vu"], s["VRdc"], "kN/m"),
    check("Deck slab", "Steel stress, rare combination (≤ 0.8 fyk)", s["sigma_s"], 0.8 * inp.fyk, "N/mm²"),
    check("Main girders", "Bending steel", g["Ast"], g["As_prov"], "mm²"),
    check("Main girders", "Neutral axis inside flange", g["xu"], inp.slab_thickness * 1000, "mm"),
    check("Main girders", "Link spacing (provided ≤ required)", g["s_links"], log.get("s_{req}", "Main girders"), "mm"),
    check("Cross girders", "Bending steel", c["Ast"], c["nbar"] * area(inp.cross_girder_bar_mm), "mm²"),
]
n_fail = sum(ch["Status"] == "Fail" for ch in checks)
_dm, _sm = log.get("\\phi_{max}", "Deck slab"), log.get("s_{max}", "Deck slab")
checks.insert(3, check("Deck slab", "Crack control: bar size", inp.slab_bar_mm, _dm, "mm"))
checks.insert(4, check("Deck slab", "Crack control: bar spacing", s["spacing"], _sm, "mm"))
checks.insert(5, check("Deck slab", "Effective depth", log.get("d_{req}", "Deck slab"), s["d"], "mm"))
n_fail = sum(ch["Status"] == "Fail" for ch in checks)
notes = [w for w in log.warnings if not any(k in w for k in ("V_Rd,c", "crack control", "effective depth"))]

# ------------------------------------------------------------------ header --
st.title("RCC T-girder bridge design")
pills = (f'<span class="pill pill-info">{inp.span:g} m span</span>'
         f'<span class="pill pill-info">{inp.n_girders} girders @ {inp.girder_spacing:g} m</span>'
         f'<span class="pill pill-info">M{inp.fck:.0f} / Fe {inp.fyk:.0f}</span>'
         f'<span class="pill pill-info">IRC Class AA tracked</span>')
pills += ('<span class="pill pill-ok">All checks pass</span>' if n_fail == 0 else
          f'<span class="pill pill-bad">{n_fail} check{"s" if n_fail > 1 else ""} failing</span>')
st.markdown(pills, unsafe_allow_html=True)
st.caption("Study tool for learning and research. Not for construction.")

if n_fail:
    for ch in checks:
        if ch["Status"] == "Fail":
            st.error(f"**{ch['Element']}: {ch['Check']}** — demand {ch['Demand']:.1f} {ch['Unit']} "
                     f"exceeds capacity {ch['Capacity']:.1f} {ch['Unit']}.")
    if example:
        st.caption("This failure is in the textbook's own design. See the Validation tab.")
for w in notes:
    st.info(w)

m = st.columns(5)
m[0].metric("Girder design moment", f"{max(g['Mu_out'], g['Mu_in']):,.0f} kN·m")
m[1].metric("Girder design shear", f"{max(g['Vu_out'], g['Vu_in']):,.0f} kN")
m[2].metric("Main bars per girder", f"{g['nbar']} × {inp.girder_bar_mm:.0f} mm")
m[3].metric("Deck slab steel", f"{s['bar']:.0f} mm @ {s['spacing']:.0f}")
m[4].metric("Outer girder load share", f"{g['fac_out']:.3f}",
            f"grillage {gr['share'][0]:.3f}", delta_color="off",
            help="Fraction of the Class AA vehicle carried by the outer girder: Courbon (design) vs grillage (check).")


# ---------------------------------------------------------------- drawings --
def cross_section_fig():
    xs = used.girder_positions()
    W = used.overall_width / 2
    D, t, bw = used.girder_depth, used.slab_thickness, used.girder_width
    kd, kw, wc = used.kerb_depth, used.kerb_width, used.wearing_coat
    concrete, edge = "#d9d9d9", "#5e5e5e"
    fig = go.Figure()

    def rect(x0, y0, x1, y1, fill=concrete, line=edge, dash=None):
        fig.add_shape(type="rect", x0=x0, y0=y0, x1=x1, y1=y1, fillcolor=fill,
                      line=dict(color=line, width=1, dash=dash), layer="below")

    rect(-W, D - t, W, D)                                     # slab
    for x in xs:
        rect(x - bw / 2, 0, x + bw / 2, D - t)                # ribs
    rect(-W, D, -W + kw, D + kd); rect(W - kw, D, W, D + kd)  # kerbs
    rect(-W + kw, D, W - kw, D + wc, fill="#8c8c8c", line="#8c8c8c")   # wearing coat
    top = D + wc
    for i, z in enumerate(g["tracks"]):
        rect(z - AA["track_width"] / 2, top, z + AA["track_width"] / 2, top + 0.18,
             fill="#f0997b", line="#993c1d")
        fig.add_annotation(x=z, y=top + 0.18, ax=0, ay=-38, text=f"{AA['total_load'] / 2:.0f} kN",
                           showarrow=True, arrowhead=2, arrowcolor="#993c1d", font=dict(color="#993c1d"))
    # labels for girders
    for i, x in enumerate(xs):
        fig.add_annotation(x=x, y=-0.12, text=f"Girder {chr(65 + i)}", showarrow=False, yanchor="top")
    # dimensions
    yd = -0.55
    for a, b in zip(xs[:-1], xs[1:]):
        fig.add_annotation(x=(a + b) / 2, y=yd, text=f"{b - a:g} m", showarrow=False)
        fig.add_shape(type="line", x0=a, x1=b, y0=yd + 0.12, y1=yd + 0.12, line=dict(color=edge, width=1))
    kerb_face = -W + kw
    fig.add_shape(type="line", x0=kerb_face, x1=g["tracks"][0] - AA["track_width"] / 2,
                  y0=top + 0.45, y1=top + 0.45, line=dict(color="#993c1d", width=1, dash="dot"))
    fig.add_annotation(x=(kerb_face + g["tracks"][0] - 0.425) / 2, y=top + 0.6,
                       text=f"{AA['clearance_kerb']} m", showarrow=False, font=dict(color="#993c1d", size=11))
    fig.update_xaxes(visible=False, range=[-W - 0.4, W + 0.4])
    fig.update_yaxes(visible=False, scaleanchor="x", range=[-0.8, D + 1.3])
    fig.update_layout(height=330, margin=dict(l=0, r=0, t=10, b=0), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", showlegend=False)
    return fig


def sharing_fig():
    xs = used.girder_positions()
    fac, _ = courbon_factors(used, g["tracks"], [AA["total_load"] / 2] * 2)
    names = [f"Girder {chr(65 + i)}" for i in range(len(xs))]
    fig = go.Figure([
        go.Bar(name="Courbon (used for design)", x=names, y=fac, marker_color="#534ab7",
               text=[f"{v:.3f}" for v in fac], textposition="outside"),
        go.Bar(name="Grillage (independent check)", x=names, y=gr["share"], marker_color="#5dcaa5",
               text=[f"{v:.3f}" for v in gr["share"]], textposition="outside"),
    ])
    fig.update_layout(barmode="group", height=330, margin=dict(l=0, r=0, t=10, b=0),
                      yaxis=dict(title="Share of vehicle load", range=[0, max(max(fac), max(gr["share"])) * 1.25]),
                      legend=dict(orientation="h", y=-0.15), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)")
    return fig


def steps_table(section):
    rows = [{"Quantity": x.name, "Value": round(x.value, 4), "Unit": x.unit,
             "Clause": x.clause, "Note": "method (IS 456)" if x.verify else ""}
            for x in log.steps if x.section == section]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=36 * (len(rows) + 1) + 4,
                 column_config={"Clause": st.column_config.TextColumn(width="large")})
    with st.expander("Show formulas"):
        for x in log.steps:
            if x.section == section and x.formula:
                st.markdown(f"**{x.name}** = {x.value:,.4g} {x.unit}")
                st.latex(x.formula)


def checks_table(rows, show_element=True):
    df = pd.DataFrame(rows)
    if not show_element:
        df = df.drop(columns="Element")
    df["Status"] = df["Status"].map({"Pass": "✅ Pass", "Fail": "❌ Fail"})
    st.dataframe(df, hide_index=True, width="stretch", column_config={
        "Demand": st.column_config.NumberColumn(format="%.1f"),
        "Capacity": st.column_config.NumberColumn(format="%.1f"),
        "Utilisation": st.column_config.ProgressColumn(format="%.2f", min_value=0, max_value=1.2, color="#185FA5"),
    })


# -------------------------------------------------------------------- tabs --
names = ["Overview", "3D model", "Design document", "Deck slab", "Main girders", "Cross girders"]
names += ["Validation vs textbook"] if example else []
names += ["Calculation log", "Downloads"]
tabs = dict(zip(names, st.tabs(names)))

with tabs["Overview"]:
    a, b = st.columns([3, 2])
    with a:
        st.markdown("#### Cross-section, Class AA in the worst position")
        st.plotly_chart(cross_section_fig(), width="stretch", config={"displayModeBar": False})
    with b:
        st.markdown("#### How the vehicle load is shared")
        st.plotly_chart(sharing_fig(), width="stretch", config={"displayModeBar": False})
        over = (g["fac_out"] / gr["share"][0] - 1) * 100
        st.caption(f"Courbon puts {over:.0f}% more load on the outer girder than the grillage, "
                   "so the design is on the safe side." if over >= 0 else
                   f"Courbon puts {-over:.0f}% less load on the outer girder than the grillage: "
                   "use the grillage value.")
    st.markdown("#### Design checks")
    checks_table(checks)
    st.markdown("#### Reinforcement")
    st.table(pd.DataFrame([
        ["Deck slab", f"{s['bar']:.0f} mm @ {s['spacing']:.0f} mm (short span); "
                      f"10 mm @ {s['long_spacing']:.0f} mm (long span)"],
        ["Main girders", f"{g['nbar']} bars of {inp.girder_bar_mm:.0f} mm in {g['rows']} rows of "
                         f"{g['per_row']}; {inp.stirrup_bar_mm:.0f} mm {inp.stirrup_legs}-legged links "
                         f"@ {g['s_links']:.0f} mm"],
        ["Cross girders", f"{c['nbar']} bars of {inp.cross_girder_bar_mm:.0f} mm top and bottom; "
                          f"2-legged links @ {c['s_links']:.0f} mm"],
    ], columns=["Element", "Provided"]).set_index("Element"))

with tabs["3D model"]:
    st.markdown("#### 3D model generated from the inputs and the design")
    ca, cb = st.columns([3, 2])
    with ca:
        shown = st.multiselect("Show", LAYERS, default=[l for l in LAYERS if l != "Class AA vehicle"],
                               help="Turn layers on and off. Drag to rotate, scroll to zoom, double-click to reset.")
    with cb:
        part = st.radio("Part of the span", ["Whole span", "Middle 4 m", "End 4 m (near support)"],
                        horizontal=True,
                        help="Showing a 4 m part makes the bars easier to see.")
    L = used.span
    xr = {"Whole span": (0.0, L), "Middle 4 m": (L / 2 - 2, L / 2 + 2),
          "End 4 m (near support)": (0.0, 4.0)}[part]
    fig3d = build_model(used, res, g["tracks"], vehicle=AA, layers=set(shown), x_range=xr)
    st.plotly_chart(fig3d, width="stretch", config={"displaylogo": False})
    st.caption("Rebar is drawn at its designed position and spacing. Hanger bars are nominal (detailing), "
               "and hogging steel over the girders is not designed in v1, so it is not shown.")
    st.markdown("#### Bar schedule")
    sched = pd.DataFrame(bar_schedule(used, res))
    st.dataframe(sched, hide_index=True, width="stretch")
    st.caption(f"Total reinforcement ≈ {sched['Weight (kg)'].sum() / 1000:.1f} t "
               "(straight lengths, laps and hooks not included).")
    st.download_button("Download 3D model (interactive HTML)",
                       fig3d.to_html(include_plotlyjs="cdn", full_html=True),
                       file_name="bridge_3d_model.html", mime="text/html")

with tabs["Design document"]:
    doc = build_document(used, res)
    st.markdown("#### Design document: the whole calculation, step by step")
    st.markdown("Each step says why it is needed, then shows the formula, the same formula with your numbers, "
                "and the answer. Every symbol is explained beside it.")
    if doc["mismatch"]:
        st.error("The document does not agree with the design engine at steps "
                 + ", ".join(x[0] for x in doc["mismatch"]) + ". Do not use it; please report this.")
    try:
        WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        d1, d2 = st.columns(2)
        with d1:
            st.download_button("Download design report (Word)", to_report_docx(doc), file_name="design_report.docx",
                               mime=WORD, type="primary", width="stretch")
            st.caption("About 20 pages: summary of checks, design data, then per member the design forces and one "
                       "table row per step with formula, values, result and IRC clause. Symbols are listed per section.")
        with d2:
            st.download_button("Download detailed calculation (Word)", to_docx(doc), file_name="detailed_calculation.docx",
                               mime=WORD, width="stretch")
            st.caption("Every step written out with an explanation, for learning or for a full check.")
        st.caption("The equations can be edited in Word. For a PDF, use File → Save As → PDF in Word.")
    except ImportError:
        st.info("To download the Word file, install the library: py -m pip install python-docx")
    with st.expander("Abbreviations"):
        st.table(pd.DataFrame(ABBREVIATIONS, columns=["Short form", "Meaning"]).set_index("Short form"))
    pick = st.radio("Part", [f"{p.letter}. {p.title}" for p in doc["parts"]], horizontal=True)
    part = next(p for p in doc["parts"] if pick.startswith(p.letter))
    st.markdown(part.intro)
    for it in part.items:
        if it["kind"] == "head":
            st.markdown(f"##### {it['text']}")
        elif it["kind"] == "check":
            msg = f"**{it['title']}**  \n${it['eq']}$ {it['unit']}  \n{it['text']}"
            (st.info if it.get("info") else st.success if it["ok"] else st.error)(msg)
        else:
            with st.container(border=True):
                left, right = st.columns([1, 1])
                with left:
                    st.markdown(f"**{it['no']}  {it['title']}**  \n{it['why']}")
                    unit = rf"\ \text{{{it['unit']}}}" if it["unit"] else ""
                    rhs = [x for x in dict.fromkeys([it["formula"], it["sub"]]) if any(ch.isalpha() for ch in x)]
                    lines = rhs + [rf"\mathbf{{{it['value']}}}{unit}"]
                    st.latex(rf"\begin{{aligned}} {it['sym']} &= " + r" \\[4pt] &= ".join(lines) + r" \end{aligned}")
                    foot = []
                    if it["ref"]:
                        foot.append("Reference: " + it["ref"] + (" (textbook / IS 456 method)" if it["verify"] else ""))
                    if it["note"]:
                        foot.append(it["note"])
                    if foot:
                        st.caption("  \n".join(foot))
                with right:
                    rows = ([(it["sym"], it["meaning"], it["value"], it["unit"])] if it["meaning"] else []) + it["where"]
                    st.markdown("| Symbol | Meaning | Value |\n|---|---|---|\n" + "\n".join(
                        f"| ${a}$ | {m} | {(v + '\u00a0' + un) if un != '–' else v} |" for a, m, v, un in rows))

with tabs["Deck slab"]:
    k = st.columns(4)
    k[0].metric("Design moment", f"{s['Mu']:.1f} kN·m/m")
    k[1].metric("Design shear", f"{s['Vu']:.1f} kN/m")
    k[2].metric("Effective depth", f"{s['d']:.0f} mm")
    k[3].metric("Main steel", f"{s['bar']:.0f} @ {s['spacing']:.0f} mm")
    checks_table([ch for ch in checks if ch["Element"] == "Deck slab"], show_element=False)
    steps_table("Deck slab")

with tabs["Main girders"]:
    k = st.columns(4)
    k[0].metric("Outer girder M_u", f"{g['Mu_out']:,.0f} kN·m")
    k[1].metric("Inner girder M_u", f"{g['Mu_in']:,.0f} kN·m")
    k[2].metric("Design shear", f"{max(g['Vu_out'], g['Vu_in']):,.0f} kN")
    k[3].metric("Effective flange", f"{g['bf']:,.0f} mm")
    checks_table([ch for ch in checks if ch["Element"] == "Main girders"], show_element=False)
    steps_table("Main girders")
    st.markdown("**Grillage check**")
    steps_table("Grillage check")

with tabs["Cross girders"]:
    k = st.columns(3)
    k[0].metric("Design moment", f"{c['Mu']:.0f} kN·m")
    k[1].metric("Design shear", f"{c['Vu']:.0f} kN")
    k[2].metric("Bars", f"{c['nbar']} × {inp.cross_girder_bar_mm:.0f} mm")
    checks_table([ch for ch in checks if ch["Element"] == "Cross girders"], show_element=False)
    steps_table("Cross girders")

extra = ""
if example:
    with tabs["Validation vs textbook"]:
        rows = compare(res)
        n = {k: sum(r["status"] == k for r in rows) for k in ("match", "close", "differs")}
        v = st.columns(3)
        v[0].metric("Within 2% of the book", n["match"])
        v[1].metric("Within 5%", n["close"])
        v[2].metric("Differ, with reason", n["differs"])
        df = pd.DataFrame(rows)[["section", "symbol", "book", "engine", "diff", "status", "slide", "why"]]
        df.columns = ["Element", "Quantity", "Book", "Engine", "Diff %", "Status", "Slide", "Reason for difference"]
        df["Status"] = df["Status"].map({"match": "🟢 match", "close": "🟡 close", "differs": "🔴 differs"})
        st.dataframe(df, hide_index=True, width="stretch", column_config={
            "Engine": st.column_config.NumberColumn(format="%.4g"),
            "Diff %": st.column_config.NumberColumn(format="%+.1f"),
            "Reason for difference": st.column_config.TextColumn(width="large")})
        extra = comparison_html(rows)

with tabs["Calculation log"]:
    st.dataframe(pd.DataFrame([{"Element": x.section, "Quantity": x.name, "Value": round(x.value, 4),
                                "Unit": x.unit, "Clause": x.clause, "Note": x.note,
                                "Note": "method (IS 456)" if x.verify else ""} for x in log.steps]),
                 hide_index=True, width="stretch", height=600)

with tabs["Downloads"]:
    st.markdown("**Calculation report** — every step with its formula, value and IRC clause. "
                "Open it in a browser; print it to PDF if you need a paper copy.")
    st.download_button("Download calculation report (HTML)", render_report(res, extra),
                       file_name="design_report.html", mime="text/html", type="primary")
    st.markdown("**STAAD Pro grillage** — the same deck with dead load and the Class AA vehicle, "
                "ready to run in STAAD Pro.")
    st.download_button("Download STAAD file (.std)", write_std(used, res),
                       file_name="bridge_grillage.std", mime="text/plain")
