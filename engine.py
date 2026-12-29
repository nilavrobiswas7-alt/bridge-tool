"""Run the full v1 design: inputs -> slab, girders, cross girders -> log."""
import math
import copy
from inputs import BridgeInput, validate_scope
from calclog import CalcLog
from design import design_deck_slab, design_cantilever, design_girders, design_cross_girders
from barrier import design_barrier
from grillage import solve_grillage
from detailing import detail


class OutOfScope(Exception):
    pass


def run_design(inp: BridgeInput, strict: bool = True) -> dict:
    inp = copy.deepcopy(inp)
    problems = validate_scope(inp)
    if problems and strict:
        raise OutOfScope("; ".join(problems))
    log = CalcLog()
    for p in problems:
        log.warn("Outside v1 scope: " + p)
    # Equal bays: the span must be a whole number of cross girder spacings
    bays = max(1, round(inp.span / inp.cross_girder_spacing))
    if abs(inp.span / bays - inp.cross_girder_spacing) > 1e-6:
        log.warn(f"Cross girder spacing changed from {inp.cross_girder_spacing:g} m to "
                 f"{inp.span / bays:.3f} m so that {bays} equal bays fit the span.")
        inp.cross_girder_spacing = inp.span / bays
    slab = design_deck_slab(inp, log)
    cant = design_cantilever(inp, log, slab)
    barrier = design_barrier(inp, cant, log) if inp.edge == "barrier" else None
    # The effective cover of the girder steel depends on how many rows of bars
    # are needed, which depends on the cover: iterate on a scratch log first.
    for _ in range(6):
        trial = design_girders(inp, CalcLog(), slab)
        need = trial["centroid"]
        if need <= inp.girder_eff_cover_mm:
            break
        log.warn(f"Girder effective cover raised from {inp.girder_eff_cover_mm:.0f} mm "
                 f"to {math.ceil(need / 5) * 5:.0f} mm to suit {trial['rows']} rows of bars.")
        inp.girder_eff_cover_mm = math.ceil(need / 5) * 5
    girders = design_girders(inp, log, slab)
    cross = design_cross_girders(inp, log)

    # Independent check: grillage analysis of the same deck, same vehicle position
    gr = solve_grillage(inp, girders["tracks"])
    S = "Grillage check"
    log.add(S, "Outer girder share, grillage", "\\eta_{A,grill}", gr["share"][0], "× W",
            "", "Grillage (bending + torsion), Class AA at mid-span",
            "Same model as the STAAD file")
    log.add(S, "Outer girder share, Courbon", "\\eta_{A,Courbon}", girders["fac_out"], "× W")
    over = log.add(S, "Courbon / grillage", "\\eta_C/\\eta_G",
                   girders["fac_out"] / gr["share"][0], "-")
    if over < 1.0:
        log.warn("Courbon's method gives a lower outer-girder share than the grillage: "
                 "design the outer girder with the grillage value.")
    res = {"input": inp, "log": log, "slab": slab, "cantilever": cant, "barrier": barrier, "girders": girders, "cross": cross,
           "grillage": gr}
    res["detailing"] = detail(inp, res, log)
    return res
