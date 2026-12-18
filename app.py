"""Streamlit interface for the v1 design engine.

Run:  streamlit run app.py
"""
import pandas as pd
import streamlit as st

from bridgedesign.inputs import BridgeInput, validate_scope
from bridgedesign.engine import run_design
from bridgedesign.report import render_report
from bridgedesign.staad import write_std
from validation.example_8_7 import EXAMPLE_8_7, compare, comparison_html

st.set_page_config(page_title="RCC T-girder bridge design (v1)", layout="wide")
st.title("RCC T-girder bridge design: v1")
st.caption("Simply supported, IRC Class AA tracked, Courbon's method with a grillage check. "
           "Study tool: not for construction.")

d = BridgeInput()
with st.sidebar:
    st.header("Inputs")
    example = st.toggle("Use textbook Example 8.7", value=True)
    base = EXAMPLE_8_7 if example else d
    span = st.number_input("Span, c/c of bearings (m)", 10.0, 25.0, base.span, 0.5)
    cw = st.number_input("Carriageway width (m)", 7.5, 11.0, base.carriageway, 0.25)
    ng = st.number_input("Number of girders", 3, 6, base.n_girders)
    sp = st.number_input("Girder spacing (m)", 1.8, 3.5, base.girder_spacing, 0.1)
    depth = st.number_input("Girder depth (m), 0 = span/10", 0.0, 3.0, 0.0, 0.05)
    slab_t = st.number_input("Slab thickness (m)", 0.18, 0.30, base.slab_thickness, 0.01)
    cgs = st.number_input("Cross girder spacing (m)", 3.0, 6.0, base.cross_girder_spacing, 0.5)
    fck = st.selectbox("Concrete grade", [25, 30, 35, 40], index=0)
    fyk = st.selectbox("Steel grade", [415, 500], index=0)

inp = BridgeInput(name="Example 8.7" if example else "RCC T-girder bridge",
                  span=span, carriageway=cw, n_girders=int(ng), girder_spacing=sp,
                  girder_depth=depth or None, slab_thickness=slab_t,
                  cross_girder_spacing=cgs, fck=float(fck), fyk=float(fyk),
                  slab_bar_spacing_mm=150 if example else None)

problems = validate_scope(inp)
if problems:
    for p in problems:
        st.error(p)
    st.stop()

res = run_design(inp)
s, g, c, gr = res["slab"], res["girders"], res["cross"], res["grillage"]

col = st.columns(4)
col[0].metric("Girder M_u (kN·m)", f"{max(g['Mu_out'], g['Mu_in']):,.0f}")
col[1].metric("Girder V_u (kN)", f"{max(g['Vu_out'], g['Vu_in']):,.0f}")
col[2].metric("Main bars", f"{g['nbar']} × {inp.girder_bar_mm:.0f} mm")
col[3].metric("Outer girder share", f"{g['fac_out']:.3f}",
              f"grillage {gr['share'][0]:.3f}", delta_color="off")

for w in res["log"].warnings:
    st.warning(w)

st.subheader("Reinforcement")
st.table(pd.DataFrame([
    ["Deck slab", f"{s['bar']:.0f} mm @ {s['spacing']:.0f} mm (short span), 10 mm @ {s['long_spacing']:.0f} mm (long span)"],
    ["Main girders", f"{g['nbar']} bars of {inp.girder_bar_mm:.0f} mm in {g['rows']} rows; "
                     f"{inp.stirrup_bar_mm:.0f} mm {inp.stirrup_legs}-legged links @ {g['s_links']:.0f} mm"],
    ["Cross girders", f"{c['nbar']} bars of {inp.cross_girder_bar_mm:.0f} mm top and bottom; "
                      f"2-legged links @ {c['s_links']:.0f} mm"],
], columns=["Element", "Provided"]))

extra = ""
if example:
    rows = compare(res)
    st.subheader("Validation against the textbook")
    st.dataframe(pd.DataFrame(rows)[["section", "symbol", "book", "engine", "diff", "status", "why"]],
                 hide_index=True, width='stretch')
    extra = comparison_html(rows)

st.subheader("Calculation log")
st.dataframe(pd.DataFrame([{"Element": x.section, "Quantity": x.name, "Value": round(x.value, 4),
                            "Unit": x.unit, "Clause": x.clause, "Verify": "yes" if x.verify else ""}
                           for x in res["log"].steps]), hide_index=True, width='stretch')

st.download_button("Download calculation report (HTML)", render_report(res, extra),
                   file_name="design_report.html", mime="text/html")
st.download_button("Download STAAD Pro grillage (.std)", write_std(inp, res),
                   file_name="bridge_grillage.std", mime="text/plain")
