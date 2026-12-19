import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bridgedesign.inputs import BridgeInput
from bridgedesign.engine import run_design, OutOfScope
from bridgedesign.pigeaud import pigeaud
from bridgedesign.grillage import solve_grillage
from bridgedesign.staad import write_std
from validation.example_8_7 import EXAMPLE_8_7, compare


def test_pigeaud_square_plate_udl():
    # Timoshenko: square plate, UDL, nu = 0.3 -> M = 0.0479 q a^2 ; nu = 0 -> 0.0479/1.3
    m1, m2 = pigeaud(1.0, 1.0, 1.0, 1.0)
    assert m1 == pytest.approx(0.0479 / 1.3, rel=0.01)
    assert m1 == pytest.approx(m2, rel=1e-6)


def test_grillage_symmetric_load_shares_equally():
    inp = BridgeInput()
    g = solve_grillage(inp, [-1.025, 1.025])
    assert g["total"] == pytest.approx(2500, rel=1e-6)     # statics at mid-span
    assert g["share"][0] == pytest.approx(g["share"][2], rel=1e-6)


@pytest.mark.parametrize("sym, section, book", [
    ("R_A", "Main girders", 0.5536), ("M_{L,A}", "Main girders", 1513),
    ("M_D", "Main girders", 1218), ("M_{u,A}", "Main girders", 3914),
    ("V_{u,B}", "Main girders", 998), ("A_{st}", "Main girders", 7753),
    ("M_u", "Cross girders", 474), ("M_{BD}", "Deck slab", 2.688),
])
def test_example_8_7_key_values(sym, section, book):
    res = run_design(EXAMPLE_8_7)
    assert res["log"].get(sym, section) == pytest.approx(book, rel=0.01)


def test_example_8_7_every_difference_is_explained():
    rows = compare(run_design(EXAMPLE_8_7))
    for r in rows:
        if r["status"] != "match":
            assert r["why"], f"{r['symbol']} differs by {r['diff']:.1f}% with no reason given"


def test_slab_shear_flagged():
    res = run_design(EXAMPLE_8_7)
    assert any("V_Rd,c" in w for w in res["log"].warnings)


def test_out_of_scope_span_rejected():
    with pytest.raises(OutOfScope):
        run_design(BridgeInput(span=40))


def test_other_spans_run_and_export():
    for span in (12, 20, 25):
        inp = BridgeInput(span=span)
        res = run_design(inp)
        std = write_std(inp, res)
        assert std.startswith("STAAD SPACE") and std.strip().endswith("FINISH")
        assert res["girders"]["Mu_out"] > 0
