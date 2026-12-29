"""Streamlit interface for the RCC T-girder bridge design engine (v1).

Run:  streamlit run app.py
Works with the files either in the package folder (bridgedesign/)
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
    from bridgedesign.model3d import build_model, LAYERS, DEFAULT_LAYERS, VIEWS
    from bridgedesign import drafting as DRF, drawings as DRW
    from bridgedesign import overview3d as OV
    from bridgedesign import bbs_shapes as BBS
    from bridgedesign.designdoc import build_document, to_docx, to_report_docx, ABBREVIATIONS
except ImportError:
    from model3d import build_model, LAYERS, DEFAULT_LAYERS, VIEWS
    import drafting as DRF, drawings as DRW
    import overview3d as OV
    import bbs_shapes as BBS
    from designdoc import build_document, to_docx, to_report_docx, ABBREVIATIONS
    from inputs import BridgeInput, validate_scope
    from engine import run_design
    from report import render_report
    from staad import write_std
    from design import courbon_factors
    import irc

st.set_page_config(page_title="RCC T-girder bridge design", page_icon="🌉", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 2rem; max-width: 1250px;}
div[data-testid="stMetricValue"] {font-size: 1.55rem;}
button[role="tab"], [data-testid="stTab"], button[role="tab"] p, [data-testid="stTab"] p {font-weight: 700 !important;}
.pill {display:inline-block;padding:2px 10px;border-radius:999px;font-size:.8rem;margin-right:6px;}
.pill-ok {background:#e6f4ea;color:#137333;} .pill-bad {background:#fce8e6;color:#a50e0e;}
.pill-info {background:#e8f0fe;color:#174ea6;}
</style>""", unsafe_allow_html=True)

AA = irc.CLASS_AA_TRACKED

# ------------------------------------------------------------------ inputs --
with st.sidebar:
    st.header("Bridge inputs")
    title = st.text_input("Bridge name", "RCC T-girder bridge")
    base = BridgeInput()

    with st.expander("Geometry", expanded=True):
        span = st.number_input("Span, c/c of bearings (m)", 10.0, 25.0, base.span, 0.5,
                               help="v1 covers 10–25 m, the economical range for RCC T-girders.")
        cw = st.number_input("Carriageway width (m)", 5.5, 13.0, base.carriageway, 0.25,
                             help="Up to 13.0 m (three design lanes, IRC 6:2017 Table 6).")
        ng = st.number_input("Number of girders", 3, 6, base.n_girders)
        sp = st.number_input("Girder spacing (m)", 1.8, 3.5, base.girder_spacing, 0.1)
        bw_in = st.number_input("Girder web width (m)", 0.25, 0.60, base.girder_width, 0.05)
        auto_d = st.checkbox("Girder depth = span / 10", value=True)
        depth = None if auto_d else st.number_input("Girder depth (m)", 0.8, 3.0, round(span / 10, 2), 0.05)
        slab_t = st.number_input("Deck slab thickness (m)", 0.18, 0.30, base.slab_thickness, 0.01)
        cgs = st.number_input("Cross girder spacing (m)", 3.0, 6.0, base.cross_girder_spacing, 0.5)
        cant_t = st.number_input("Cantilever slab thickness at the girder (m)", 0.18, 0.50, 0.30, 0.01,
                                 help="The overhang tapers from this thickness at the outer girder to the deck slab thickness at the edge.")

    with st.expander("Live load (IRC 6:2017)", expanded=True):
        st.caption("Each member is designed for the worst of the vehicles and lane combinations below.")
        VEH = {"AA_T": "Class AA tracked", "AA_W": "Class AA wheeled", "R70_T": "Class 70R tracked", "R70_W": "Class 70R wheeled"}
        chosen = tuple(k for k, lbl in VEH.items() if st.checkbox(lbl, value=True, key="veh_" + k))
        use_a = st.checkbox("Class A (one or more lanes)", value=True,
                            help="Table 6: below 9.6 m, two lanes of Class A are checked as an alternative to one Class AA / 70R; "
                                 "from 9.6 m, one Class AA / 70R with one lane of Class A, or three lanes of Class A.")

    with st.expander("Materials"):
        fck = st.selectbox("Concrete grade", [25, 30, 35, 40, 45, 50], index=0,
                           format_func=lambda v: f"M{v}")
        fyk = st.selectbox("Steel grade", [415, 500], index=0,
                           format_func=lambda v: f"Fe {v}")

    with st.expander("Reinforcement choices"):
        slab_bar = st.selectbox("Deck slab main bar (mm)", [12, 16, 20], index=1)
        girder_bar = st.selectbox("Girder main bar (mm)", [20, 25, 32], index=1)
        stirrup = st.selectbox("Girder link bar (mm)", [8, 10, 12], index=1)

    with st.expander("Detailing"):
        agg = st.selectbox("Maximum aggregate size (mm)", [10, 20, 25, 40], index=1,
                           help="Sets the least clear gap between bars: larger of bar size, aggregate + 10 mm and 20 mm (IRC 112 Cl. 15.2.1).")
        splice = st.selectbox("Girder bottom bar joints", ["auto", "coupler", "lap"],
                              format_func={"auto": "Automatic (lap only if it fits)", "coupler": "Couplers", "lap": "Laps"}.get,
                              help="Bars longer than the stock length need joints. A lapped pair side by side must still leave the least "
                                   "clear gap to the next bar (IRC 112 Cl. 15.2.1); where it does not, couplers to IS 16172 are used.")
        stock = st.number_input("Stock bar length (m)", 6.0, 18.0, 12.0, 0.5, help="Longer bars are lapped or joined by couplers.")
        brg = st.number_input("Bearing length along the span (m)", 0.15, 0.60, 0.30, 0.05)
        endp = st.number_input("Girder end beyond the bearing centre (m)", 0.15, 0.60, 0.25, 0.05)

    with st.expander("Code values used"):
        st.caption("Concrete 25 kN/m³ and asphalt 22 kN/m³ (IRC 6:2017 Cl. 203); load factors 1.35 structure, "
                   "1.75 surfacing, 1.5 live load (IRC 6:2017 Table B.2); SLS 1.2 on surfacing (Table B.3); "
                   "Poisson's ratio 0.2 (IRC 112:2020 B3.1); E_c from IRC 112:2020 Table 6.5; deflection under the "
                   "frequent combination (0.75 LL) against span/800 and cantilever/300 (IRC 112:2020 Cl. 12.4).")
    st.caption("Codes: IRC 5:2024, IRC 6:2017, IRC 112:2020.")

inp = BridgeInput(
    name=title.strip() or f"{span:g} m RCC T-girder bridge",
    span=span, carriageway=cw, n_girders=int(ng), girder_spacing=sp, girder_depth=depth, girder_width=bw_in,
    slab_thickness=slab_t, cross_girder_spacing=cgs, fck=float(fck), fyk=float(fyk),
    slab_bar_mm=float(slab_bar), girder_bar_mm=float(girder_bar), stirrup_bar_mm=float(stirrup),
    slab_bar_spacing_mm=None, vehicles=chosen, class_a=use_a, cantilever_root_thickness=cant_t,
    aggregate_mm=float(agg), stock_length_m=stock, girder_splice=splice, bearing_length=brg, girder_end_projection=endp)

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
k_ = res["cantilever"]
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
    check("Cantilever slab", "Root depth", log.get("d_{req,c}", "Cantilever slab"), k_["d"], "mm"),
    check("Cantilever slab", "Top steel", k_["Ast"] if k_["ok_depth"] else float("inf"), k_["As_prov"], "mm²/m"),
    check("Cantilever slab", "Tip deflection (≤ l/300)", k_["deflection"], k_["deflection_limit"], "mm"),
    check("Main girders", "Compression zone (x_u ≤ x_u,max)", g["xu"], irc.xu_max_ratio(inp.fyk) * g["d"], "mm"),
    check("Main girders", "Tension steel ≤ 0.025 A_c", g["As_prov"], g["As_max"], "mm²"),
    check("Main girders", "Steel stress, rare (≤ 0.8 fyk)", g["sigma_rare"], 0.8 * inp.fyk, "N/mm²"),
    check("Main girders", "Crack control: bar size", inp.girder_bar_mm, g["phi_max"], "mm"),
    check("Main girders", "Crack control: bar spacing", g["pitch"], g["s_crack"], "mm"),
    check("Main girders", "Live load deflection (≤ L/800)", g["deflection"], g["deflection_limit"], "mm"),
    (check("Main girders", "Link spacing (provided ≤ required)", g["s_links"], log.get("s_{req}", "Main girders"), "mm")
     if g["s_links"] == g["s_links"] else
     check("Main girders", "Web crushing in shear (increase width or depth)", max(g["Vu_out"], g["Vu_in"]), 0.0, "kN")),
    check("Cross girders", "Bending steel", c["Ast"], c["nbar"] * area(inp.cross_girder_bar_mm), "mm²"),
]
n_fail = sum(ch["Status"] == "Fail" for ch in checks)
_dm, _sm = log.get("\\phi_{max}", "Deck slab"), log.get("s_{max}", "Deck slab")
checks.insert(3, check("Deck slab", "Crack control: bar size", inp.slab_bar_mm, _dm, "mm"))
checks.insert(4, check("Deck slab", "Crack control: bar spacing", s["spacing"], _sm, "mm"))
checks.insert(5, check("Deck slab", "Effective depth", log.get("d_{req}", "Deck slab"), s["d"], "mm"))
dtl = res["detailing"]
for dc in dtl["checks"]:
    checks.append(check("Detailing", f"{dc['Element']}: {dc['Check']}", dc["demand"], dc["capacity"], dc["unit"]))
n_fail = sum(ch["Status"] == "Fail" for ch in checks)
notes = [w for w in log.warnings if not any(k in w for k in ("V_Rd,c", "crack control", "effective depth", "deflection",
                                                              "0.8 f_yk", "root depth"))]

# ------------------------------------------------------------------ header --
st.title("RCC T-girder bridge design")
pills = (f'<span class="pill pill-info">{inp.span:g} m span</span>'
         f'<span class="pill pill-info">{inp.n_girders} girders @ {inp.girder_spacing:g} m</span>'
         f'<span class="pill pill-info">M{inp.fck:.0f} / Fe {inp.fyk:.0f}</span>'
         f'<span class="pill pill-info">{len(inp.vehicles) + inp.class_a} IRC vehicle types</span>')
pills += ('<span class="pill pill-ok">All checks pass</span>' if n_fail == 0 else
          f'<span class="pill pill-bad">{n_fail} check{"s" if n_fail > 1 else ""} failing</span>')
st.markdown(pills, unsafe_allow_html=True)
st.caption("Study tool for learning and research. Not for construction.")

if n_fail:
    for ch in checks:
        if ch["Status"] == "Fail":
            st.error(f"**{ch['Element']}: {ch['Check']}** — demand {ch['Demand']:.1f} {ch['Unit']} "
                     f"exceeds capacity {ch['Capacity']:.1f} {ch['Unit']}.")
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
names = ["Overview", "Live load", "3D model", "Design document", "Deck slab", "Cantilever slab", "Crash barrier", "Main girders", "Cross girders",
         "Detailing"]
names += ["Calculation log", "Downloads"]
tabs = dict(zip(names, st.tabs(names)))

with tabs["Overview"]:
    st.markdown("#### Structural model: loads and analysis results")
    scene = OV.Scene(used, res)
    o1, o2, o3 = st.columns([5, 4, 3])
    with o1:
        ov_loads = st.multiselect("Loads acting", OV.LOADS, default=OV.LOADS, key="ov_loads",
                                  help="Each load you switch on is drawn on the model and included in the analysis.")
    with o2:
        ov_result = st.radio("Result", OV.RESULTS, index=1, horizontal=True, key="ov_result")
    with o3:
        ov_limit = st.selectbox("Combination", OV.LIMITS, key="ov_limit",
                                help="Service: loads as they are. Ultimate: 1.35 self weight, "
                                     f"{used.gamma_surfacing_uls:g} SIDL, 1.5 live load (IRC 6 Table B.2).")
    combo, place, xf, simulate, impact = None, 0, None, False, True
    if OV.LOAD_LL in ov_loads and scene.combos:
        l1, l2, l3 = st.columns([5, 4, 3])
        with l1:
            names_c = [c_.name for c_ in scene.combos]
            combo = scene.combos[names_c.index(st.selectbox("Live load arrangement (IRC 6 Table 6)", names_c,
                                                            key="ov_combo"))]
        places = scene.placements(combo)
        with l2:
            clear = [grp[0][1] + used.carriageway / 2 for grp in places]
            place = st.select_slider("Position across: gap from the left crash barrier (m)", options=list(range(len(places))),
                                     value=0, format_func=lambda i: f"{clear[i]:.2f}", key=f"ov_place_{combo.name}",
                                     help="0 puts the vehicles as close to the left crash barrier as IRC 6 allows: "
                                          "the worst case for girder G1.") if len(places) > 1 else 0
        with l3:
            impact = st.checkbox("Include impact (Cl. 208)", value=True, key="ov_impact")
            ov_react = st.checkbox("Show bearing reactions", value=True, key="ov_react")
            ov_arrows = st.checkbox("Show load arrows", value=False, key="ov_arrows",
                                    help="Draws every load as arrows and makes the vehicles see-through. "
                                         "The loads act in the analysis whether or not the arrows are shown.")
        mode = st.radio("Vehicle", ["Simulate the vehicle crossing the bridge", "Stand at one position"],
                        horizontal=True, key="ov_mode")
        simulate = mode.startswith("Simulate")
        if not simulate:
            x0_, x1_ = scene.crossing(combo, place)
            xf = st.slider("Front axle position from support A (m)", float(x0_), float(round(x1_, 1)),
                           float(round(min(scene.default_front(combo, place), x1_), 1)), 0.1, key="ov_x")
    else:
        ov_react = st.checkbox("Show bearing reactions", value=True, key="ov_react2")
        ov_arrows = True
    if not ov_loads:
        st.info("Switch on at least one load to see the analysis.")
    else:
        with st.spinner("Analysing..."):
            fig_ov, summ = scene.figure(set(ov_loads), combo, place, xf, ov_limit, ov_result, ov_react, impact,
                                        simulate, arrows=ov_arrows)
        st.plotly_chart(fig_ov, width="stretch", config={"displaylogo": False})
        st.caption("Grillage analysis: girders as T-beams, cross girders and slab strips as transverse members, "
                   "girders simply supported on the bearings. Moments are drawn on the tension side below each "
                   "girder; hover a diagram to read values along the span. "
                   + ("Press Play to run the vehicle across; the dashed line is the envelope of the whole crossing. "
                      if simulate else "")
                   + ("Wheels and tracks stand exactly where the analysis puts the IRC 6 loads; the bodies are pictures only. "
                      if combo is not None else "")
                   + "Drag to rotate, scroll to zoom.")
        st.markdown("##### Results for " + ("the whole crossing (largest value at any vehicle position)"
                                            if simulate else "this loading"))
        st.dataframe(pd.DataFrame(summ["rows"]).set_index("Girder"), width="stretch")
        if simulate and summ["midspan_moment_vs_position"]:
            tr = summ["midspan_moment_vs_position"]
            st.markdown("##### Mid-span moment of each girder as the vehicle crosses")
            st.line_chart(pd.DataFrame(tr).set_index("x").rename_axis("Front axle position (m)"),
                          y_label="Mid-span moment (kN·m)", height=260)
        st.caption(f"For comparison, the girder design uses Mu = {g['Mu_out']:.0f} kN·m (outer) and "
                   f"{g['Mu_in']:.0f} kN·m (inner): the governing arrangement, distributed by Courbon's method, "
                   "which this analysis lets you check.")
    with st.expander("How the vehicle load is shared between the girders (Courbon and grillage)"):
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
        ["Deck slab", f"{s['bar']:.0f} mm @ {s['spacing']:.0f} mm (short span, bottom); "
                      f"10 mm @ {s['long_spacing']:.0f} mm (long span)"],
        ["Top steel", (f"{s['bar']:.0f} mm @ {k_['spacing']:.0f} mm over the outer girders and cantilever; "
                       f"@ {k_['spacing_int']:.0f} mm over the inner girders") if k_["ok_depth"] else "Cantilever root too thin"],
        ["Main girders", f"{g['nbar']} bars of {inp.girder_bar_mm:.0f} mm in {g['rows']} rows of "
                         f"{g['per_row']}; {inp.stirrup_bar_mm:.0f} mm {inp.stirrup_legs}-legged links "
                         f"@ {g['s_links']:.0f} mm"],
        ["Cross girders", f"{c['nbar']} bars of {inp.cross_girder_bar_mm:.0f} mm top and bottom; "
                          f"2-legged links @ {c['s_links']:.0f} mm"],
    ], columns=["Element", "Provided"]).set_index("Element"))

SHEET_VIEWER = """<div id="b" style="width:100%;height:700px;overflow:hidden;border:1px solid #c5cad1;background:#8b9097;cursor:grab;touch-action:none">
<div id="s" style="transform-origin:0 0;width:1682px">@@SVG@@</div></div>
<script>
const b=document.getElementById('b'),s=document.getElementById('s'),W=1682,H=1188;let k=1,x=0,y=0,d=null;
const svg=s.querySelector('svg');
function put(){svg.style.width=(W*k)+'px';svg.style.height=(H*k)+'px';s.style.width=(W*k)+'px';s.style.transform='translate('+x+'px,'+y+'px)'}
function fit(){k=Math.min(b.clientWidth/W,b.clientHeight/H);x=(b.clientWidth-W*k)/2;y=(b.clientHeight-H*k)/2;put()}
b.addEventListener('wheel',e=>{e.preventDefault();const r=b.getBoundingClientRect(),u=e.clientX-r.left,v=e.clientY-r.top,
 n=Math.min(12,Math.max(.2,k*Math.exp(-e.deltaY*.0015)));x=u-(u-x)*n/k;y=v-(v-y)*n/k;k=n;put()},{passive:false});
b.addEventListener('pointerdown',e=>{d=[e.clientX-x,e.clientY-y];b.setPointerCapture(e.pointerId);b.style.cursor='grabbing'});
b.addEventListener('pointermove',e=>{if(d){x=e.clientX-d[0];y=e.clientY-d[1];put()}});
b.addEventListener('pointerup',()=>{d=null;b.style.cursor='grab'});b.addEventListener('dblclick',fit);window.addEventListener('resize',fit);fit();
</script>"""

with tabs["3D model"]:
    st.markdown("#### 3D model generated from the inputs and the design")
    ca, cb = st.columns([3, 2])
    with ca:
        shown = st.multiselect("Show", LAYERS, default=DEFAULT_LAYERS,
                               help="Turn layers on and off. Drag to rotate, scroll to zoom, double-click to reset. "
                                    "Click a name in the legend to hide it for a moment.")
    with cb:
        part = st.selectbox("View", VIEWS, index=1,
                            help="Like a section box in Revit: a shorter part of the deck makes the bars easier to see.")
    with st.spinner("Building the 3D model..."):
        fig3d = build_model(used, res, g["tracks"], vehicle=AA, layers=set(shown), view=part)
    st.plotly_chart(fig3d, width="stretch", config={"displaylogo": False, "toImageButtonOptions": {"scale": 2}})
    st.caption("Bars are drawn at their real diameter and position, with bends at the IRC 112 mandrel size, bent-up "
               "girder ends, curtailed rows, 135° link hooks and staggered laps or couplers where a bar is longer than the stock "
               "length. Concrete turns see-through when bars are shown; show Concrete alone for the finished deck. "
               "Hover a bar to see what it is. The bar bending schedule is in the Detailing tab.")
    st.download_button("Download 3D model (interactive HTML)",
                       fig3d.to_html(include_plotlyjs="cdn", full_html=True),
                       file_name="bridge_3d_model.html", mime="text/html")

    # ------------------------------------------------------ shop drawings
    st.divider()
    st.markdown("#### Shop drawings (A1, to scale)")

    @st.cache_data(show_spinner=False, max_entries=8)
    def shop_drawings(key, _inp, _res):
        """All sheets as SVG for the screen, one PDF and one DXF. Cached until an input changes."""
        shs = DRW.make_sheets(_inp, _res, n_fail)
        return ([(s_.no, s_.title, DRF.to_svg(s_)) for s_ in shs], DRF.to_pdf(shs, "Shop drawings, " + (_inp.name or "bridge")), DRF.to_dxf(shs))

    key_dw = repr(used)
    st.markdown("Eleven sheets, in building order: general arrangement (1, 2), deck slab (3, 4), main girder (5, 6, 7), cross girder (8, 9), crash barrier (10), and the "
                "bar bending schedule with notes (11). Each 3D view of the bars stands beside the section of the same part. They follow the inputs in the sidebar.")
    if st.button("Make the shop drawings", type="primary", help="Takes some seconds. Press again after changing an input."):
        st.session_state["drawn_for"] = key_dw
    if st.session_state.get("drawn_for") not in (None, key_dw):
        st.info("The inputs have changed since the last drawings. Press the button to draw this bridge.")
    if st.session_state.get("drawn_for") == key_dw:
        try:
            with st.spinner("Drawing the sheets..."):
                views, pdf, dxf = shop_drawings(key_dw, used, res)
        except ValueError as err:
            st.error(str(err))
            views = None
        if views:
            bad_dt = [ch for ch in dtl["checks"] if not ch["ok"]]
            if bad_dt or n_fail:
                st.error("Do not build from these drawings: the design or detailing has checks that fail. "
                         + "; ".join(f"{ch['Element']}: {ch['Check']}" for ch in bad_dt))
            st.warning("Status: for review. The drawings are complete for the steel this tool designs (girders, cross girders, deck slab, crash barriers). "
                       "Before site use, the HOLD list on the last sheet must be closed (bearings, joints, drainage, levels, staging) "
                       "and a qualified bridge engineer must check and sign them.")
            pick_sh = st.selectbox("Sheet", range(len(views)), format_func=lambda i_: f"{views[i_][0]}. {views[i_][1]}")
            page = SHEET_VIEWER.replace("@@SVG@@", views[pick_sh][2])
            if hasattr(st, "iframe"):                                      # newer Streamlit
                st.iframe(page, height=720)
            else:
                import streamlit.components.v1 as components
                components.html(page, height=720)
            st.caption("Scroll to zoom, drag to move, double-click to fit. Bar marks match the bar bending schedule.")
            b1, b2, b3 = st.columns(3)
            b1.download_button("Download all sheets (PDF, A1)", pdf, file_name="shop_drawings.pdf", mime="application/pdf", type="primary", width="stretch")
            b2.download_button("Download for AutoCAD (DXF)", dxf, file_name="shop_drawings.dxf", mime="application/dxf", width="stretch")
            b3.download_button("Download this sheet (SVG)", views[pick_sh][2], file_name=f"sheet_{views[pick_sh][0]:02d}.svg", mime="image/svg+xml", width="stretch")
            st.caption("Print the PDF on A1, or on A3 at half scale. In the DXF one unit is 1 mm on the A1 sheet, so a view at 1:25 "
                       "must be scaled by 25 for full size; shaded 3D pictures appear there as line drawings.")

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
    except ImportError as err:
        st.info("The Word download needs the python-docx library, which is not installed where this app is running. "
                "On your laptop, open Command Prompt in the bridge_tool folder and run:  py -m pip install -r requirements.txt  "
                f"then restart the app. (Details: {err})")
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

with tabs["Live load"]:
    st.markdown("#### Which vehicle governs each member")
    st.caption("IRC 6:2017 vehicles and lane combinations (Table 6). Values include impact; girder values include "
               "the Table 8 reduction where three lanes are loaded.")
    def gov_table(rows, cols):
        df = pd.DataFrame(rows, columns=cols)
        st.dataframe(df, hide_index=True, width="stretch", column_config={c_: st.column_config.NumberColumn(format="%.1f") for c_ in cols[1:]})
    a1, a2 = st.columns(2)
    with a1:
        st.markdown("**Deck slab** (per metre)")
        gov_table([[c_["name"], c_["M"], next(x["V"] for x in s["scases"] if x["key"] == c_["key"])] for c_ in s["cases"]],
                  ["Vehicle", "Moment (kN·m/m)", "Shear (kN/m)"])
        st.markdown("**Cantilever slab** (per metre)")
        gov_table([[c_["name"], c_["M"], c_["V"]] for c_ in k_["cases"]], ["Vehicle", "Moment (kN·m/m)", "Shear (kN/m)"])
    with a2:
        st.markdown("**Main girders**")
        gov_table([[c_["combo"].name, c_["Mo"][0], c_["Mi"][0], c_["Vo"][0], c_["Vi"][0]] for c_ in g["cases"]],
                  ["Combination", "M outer (kN·m)", "M inner (kN·m)", "V outer (kN)", "V inner (kN)"])
        st.markdown("**Cross girders**")
        gov_table([[c_["combo"].name, c_["M"], c_["V"]] for c_ in c["cases"]], ["Combination", "Moment (kN·m)", "Shear (kN)"])

with tabs["Cantilever slab"]:
    k = st.columns(4)
    k[0].metric("Design moment (hogging)", f"{k_['Mu']:.1f} kN·m/m")
    k[1].metric("Governing vehicle", k_["gov"] if k_["ML"] > 0 else "none reaches")
    k[2].metric("Root thickness", f"{k_['t0'] * 1000:.0f} mm")
    k[3].metric("Top steel", f"{s['bar']:.0f} @ {k_['spacing']:.0f} mm" if k_["ok_depth"] else "too thin")
    checks_table([ch for ch in checks if ch["Element"] == "Cantilever slab"], show_element=False)
    st.caption("Shear is shown for information: IRC 112:2020 B3.2 says a slab designed by the effective width method "
               "need not be checked for shear.")
    steps_table("Cantilever slab")

with tabs["Crash barrier"]:
    br = res["barrier"]
    if br is None:
        st.error("The barrier is designed after the cantilever slab, and that slab is too thin. Increase its thickness in the sidebar.")
    else:
        k = st.columns(4)
        k[0].metric("Height above the road", "1100 mm")
        k[1].metric("Weight, each side", f"{br['w']:.2f} kN/m")
        k[2].metric("Moment at the base", f"{max(q['M'] for q in br['secs']):.1f} kN·m/m")
        k[3].metric("Main bars (traffic face)", f"{br['dia']:.0f} mm @ {br['s']:.0f}")
        st.markdown("RCC crash barrier for normal containment (P-1), shape of IRC 5:2024 Fig. 2, designed for a vehicle pushing with 100 kN at the top "
                    "(IRC 6:2017 Table 10). The deck slab below it is checked for the same push: see the Cantilever slab tab.")
        checks_table([ch for ch in checks if ch["Element"] == "Crash barrier" or ch["Check"].startswith("Crash barrier: ")], show_element=False)
        st.caption("Bridges over railways, on sharp curves (radius under 100 m) and complex interchanges need the high containment barrier P-2 "
                   "(IRC 5:2024 Cl. 109.6.1). This tool does not design it.")
        steps_table("Crash barrier")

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

with tabs["Calculation log"]:
    st.dataframe(pd.DataFrame([{"Element": x.section, "Quantity": x.name, "Value": round(x.value, 4),
                                "Unit": x.unit, "Clause": x.clause, "Note": x.note,
                                "Method": "IS 456 / textbook" if x.verify else ""} for x in log.steps]),
                 hide_index=True, width="stretch", height=600)

with tabs["Detailing"]:
    k = st.columns(4)
    k[0].metric("Total reinforcement", f"{dtl['total_kg'] / 1000:.2f} t")
    k[1].metric("Per m² of deck", f"{dtl['kg_per_m2']:.0f} kg")
    k[2].metric("Girder lap length", f"{dtl['anc']['Girder bottom bars']['ls']:.0f} mm")
    k[3].metric("Girder bars stopped", f"{sum(st_['bars'] for st_ in dtl['stages'] if not st_['to_support'])} of {g['nbar']}")
    checks_table([ch for ch in checks if ch["Element"] == "Detailing"], show_element=False)
    st.markdown("#### Anchorage and lap lengths (IRC 112:2020 Cl. 15.2)")
    anc_df = pd.DataFrame(dtl["anchorage"])
    st.dataframe(anc_df, hide_index=True, width="stretch",
                 column_config={c_: st.column_config.NumberColumn(format="%.0f") for c_ in ("l_b (mm)", "l_b,net (mm)", "Lap l_s (mm)", "Mandrel (mm)")})
    st.markdown("#### Curtailment of girder bottom bars (IRC 112:2020 Cl. 16.5.1.3)")
    st.dataframe(pd.DataFrame([{"Row (from bottom)": st_["row"], "Bars per girder": st_["bars"], "Bars remaining": st_["remaining"],
                                "Needed up to x_t (m)": st_["x_t"] / 1000, "Stops at x_c (m)": st_["x_cut"] / 1000,
                                "Bar length (m)": st_["length"] / 1000, "Runs to support": "yes" if st_["to_support"] else "no"}
                               for st_ in dtl["stages"]]), hide_index=True, width="stretch",
                 column_config={c_: st.column_config.NumberColumn(format="%.2f") for c_ in ("Needed up to x_t (m)", "Stops at x_c (m)", "Bar length (m)")})
    e_ = dtl["end"]
    st.caption(f"Distances from the bearing centre line. End support: tie force {e_['Fs']:.0f} kN; anchorage needed {e_['req']:.0f} mm beyond the bearing face, "
               f"{e_['avail']:.0f} mm straight available" + (f", so the bars are bent up with a {e_['leg']:.0f} mm leg." if e_["bend"] else "."))
    st.markdown("#### Bar bending schedule (whole superstructure)")
    sched = pd.DataFrame(dtl["schedule"])
    sched["Spacing (mm)"] = sched["Spacing (mm)"].astype("Int64")
    cfg = {"Shape": st.column_config.ImageColumn("Shape (mm, not to scale)", width="medium"),
           "Cutting length (m)": st.column_config.NumberColumn(format="%.3f"),
           "Unit mass (kg/m)": st.column_config.NumberColumn(format="%.3f"),
           "Weight (kg)": st.column_config.NumberColumn(format="%.0f"),
           "Lap (mm)": st.column_config.NumberColumn(format="%d"),
           "Sl. No.": st.column_config.NumberColumn(width="small"),
           "Note": st.column_config.TextColumn(width="large")}
    for sec in dtl["sections"]:
        st.markdown(f"##### {sec['name']}: {sec['kg'] / 1000:.2f} t of steel")
        sv = pd.DataFrame(sec["rows"]).drop(columns=["geom", "Section"])
        sv["Spacing (mm)"] = [str(v) if v else "–" for v in (r_["Spacing (mm)"] for r_ in sec["rows"])]
        sv["Shape"] = [BBS.data_uri(r_["geom"]) for r_ in sec["rows"]]
        st.dataframe(sv, hide_index=True, width="stretch", row_height=70, column_config=cfg)
        st.caption("By bar size: " + BBS.dia_text(sec["by_dia"]))
    st.caption("Spacing is centre to centre; – means the bars are placed by number, not at a spacing. Shapes drawn as in IS 2502 / SP 34: not to scale, dimensions in mm; links have two 135° hooks. Cutting lengths "
               "include IS 2502 hook and bend allowances, rounded up to 25 mm (IS 2502 Cl. 5.1.1); masses from IS 1786 Table 1. "
               f"Bars longer than the {used.stock_length_m:g} m stock length are listed as their pieces (a, b, ...), lapped by l_s or joined by couplers (see the Note). "
               "Alternate bars are placed end for end, so half the bars lap at one place and half at another, at least 1.3 l_s apart "
               "(IRC 112 Cl. 15.2.5.1(1) and Fig. 15.4(b)); laps of bottom bars stay away from mid-span. Couplers to IS 16172 may replace laps.")
    d1, d2 = st.columns(2)
    d1.download_button("Download bar bending schedule (Excel, with bar shapes)",
                       BBS.schedule_xlsx(dtl["schedule"], total=dtl["total_kg"], by_dia=dtl["by_dia"], sections=dtl["sections"]),
                       file_name="bar_bending_schedule.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    d2.download_button("Download bar bending schedule (CSV, no pictures)",
                       sched[["Sl. No.", "Section"] + [c_ for c_ in sched.columns if c_ not in ("geom", "Section", "Sl. No.")]].to_csv(index=False).encode("utf-8-sig"),
                       file_name="bar_bending_schedule.csv", mime="text/csv")
    steps_table("Detailing")

with tabs["Downloads"]:
    st.markdown("**Calculation report** — every step with its formula, value and IRC clause. "
                "Open it in a browser; print it to PDF if you need a paper copy.")
    st.download_button("Download calculation report (HTML)", render_report(res, extra),
                       file_name="design_report.html", mime="text/html", type="primary")
    st.markdown("**STAAD Pro grillage** — the same deck with dead load and the Class AA vehicle, "
                "ready to run in STAAD Pro.")
    st.download_button("Download STAAD file (.std)", write_std(used, res),
                       file_name="bridge_grillage.std", mime="text/plain")
