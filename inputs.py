"""Input data for a simply supported RCC T-girder bridge deck (version 1 scope).

All lengths in metres unless the name ends in _mm. Forces in kN.
"""
from dataclasses import dataclass, field, asdict


@dataclass
class BridgeInput:
    # --- Geometry ---------------------------------------------------------
    span: float = 16.0                 # c/c of bearings (m)
    carriageway: float = 7.5           # clear carriageway width (m)
    n_girders: int = 3                 # number of longitudinal girders
    girder_spacing: float = 2.5        # c/c spacing of girders (m)
    girder_width: float = 0.35         # rib width b_w (m); 350 mm carries 70R shear at the supports
    girder_depth: float | None = None  # overall depth D (m); None -> span/10 rule
    slab_thickness: float = 0.25       # deck slab (m); 250 mm suits Class AA / 70R wheel loads
    wearing_coat: float = 0.08         # wearing coat (m)
    cantilever_root_thickness: float | None = 0.30   # slab at the outer girder face (m); tapers to the deck
                                                     # slab thickness at the edge. None -> uniform
    edge: str = "barrier"              # RCC crash barrier, IRC 5:2024 Fig. 2 (barrier.py). "kerb" is only for repeating the
                                       # textbook example 8.7: a kerb with a railing does not meet IRC 5:2024 Cl. 109.6
    kerb_width: float = 0.60           # textbook example only
    kerb_depth: float = 0.30           # textbook example only: above deck slab (m)
    railing_load: float = 0.70         # textbook example only: railing and posts (kN/m per side)
    cross_girder_spacing: float = 4.0  # (m)
    cross_girder_width: float = 0.30   # (m)
    cross_girder_depth: float | None = None  # None -> same as main girder

    # --- Loading -----------------------------------------------------------
    # Heavy vehicles checked (IRC 6:2017 Table 6, Note a): any of AA_T, AA_W, R70_T, R70_W
    vehicles: tuple = ("AA_T", "AA_W", "R70_T", "R70_W")
    class_a: bool = True               # also check Class A lanes (Table 6)

    # --- Materials ---------------------------------------------------------
    fck: float = 25.0                  # N/mm2
    fyk: float = 415.0                 # N/mm2
    Ec_gpa: float | None = None        # None -> IRC 112:2020 Table 6.5 for the grade
    Es_gpa: float = 200.0              # IRC 112:2020 Cl. 6.2.2
    gamma_concrete: float = 25.0       # kN/m3, IRC 6:2017 Cl. 203 (2.5 t/m3)
    gamma_wc: float = 22.0             # kN/m3, IRC 6:2017 Cl. 203 (asphalt 2.2 t/m3)

    # --- Code factors (IRC 6:2017 Annex B; IRC 112:2020 B3.1) ---------------
    gamma_surfacing_uls: float = 1.75  # Table B.2; the textbook used 1.35
    gamma_surfacing_sls: float = 1.2   # Table B.3
    poisson: float = 0.2               # IRC 112 Annexure B3.1; the textbook used 0.15
    cross_girder_impact_own_span: bool = True  # IRC 6 Cl. 208.5 Note; the textbook used the bridge span

    # --- Detailing choices --------------------------------------------------
    slab_cover_mm: float = 40.0
    slab_bar_mm: float = 16.0
    slab_bar_spacing_mm: float | None = None   # None -> engine chooses
    girder_bar_mm: float = 25.0
    girder_eff_cover_mm: float = 150.0          # to centroid of tension steel
    girder_clear_cover_mm: float = 40.0
    stirrup_bar_mm: float = 10.0
    stirrup_legs: int = 4

    # --- Detailing --------------------------------------------------------
    aggregate_mm: float = 20.0         # nominal maximum aggregate size d_g (IS 383)
    girder_splice: str = "auto"        # girder bottom bars: "lap", "coupler", or "auto" (lap only where it fits)
    stock_length_m: float = 12.0       # bar length available from the mill; longer bars are lapped
    girder_end_projection: float = 0.25  # girder end beyond the bearing centre line (m)
    bearing_length: float = 0.30       # bearing length along the span (m)
    cross_girder_bar_mm: float = 25.0

    name: str = "RCC T-girder bridge"

    def __post_init__(self):
        if self.girder_depth is None:
            # Thumb rule used in the textbook: 100 mm of depth per metre of span
            self.girder_depth = round(self.span * 0.10, 2)
        if self.cantilever_root_thickness is None:
            self.cantilever_root_thickness = self.slab_thickness
        if self.cross_girder_depth is None:
            self.cross_girder_depth = self.girder_depth
        if self.Ec_gpa is None:
            try:
                from .irc import ecm
            except ImportError:
                from irc import ecm
            self.Ec_gpa = ecm(self.fck)

    # Derived geometry -------------------------------------------------------
    def _edge(self):
        """Width, height above the slab, weight (kN/m) and centroid from the deck edge of the crash barrier (or textbook kerb)."""
        if self.edge == "kerb":
            return (self.kerb_width, self.kerb_depth, self.kerb_width * self.kerb_depth * self.gamma_concrete + self.railing_load, self.kerb_width / 2)
        try:
            from . import barrier as B
        except ImportError:
            import barrier as B
        A, cg = B.area_cg(self)
        return B.WIDTH, B.height(self), A * self.gamma_concrete, cg

    edge_width = property(lambda self: self._edge()[0])
    edge_height = property(lambda self: self._edge()[1])
    edge_weight = property(lambda self: self._edge()[2])
    edge_cg = property(lambda self: self._edge()[3])
    edge_name = property(lambda self: "kerb" if self.edge == "kerb" else "crash barrier")

    @property
    def overall_width(self) -> float:
        return self.carriageway + 2 * self.edge_width

    @property
    def overhang(self) -> float:
        """Distance from the outer girder centre line to the deck edge."""
        return (self.overall_width - (self.n_girders - 1) * self.girder_spacing) / 2

    def girder_positions(self) -> list[float]:
        """Transverse girder coordinates measured from the bridge axis (m)."""
        n, s = self.n_girders, self.girder_spacing
        return [(-(n - 1) / 2 + i) * s for i in range(n)]

    def to_dict(self) -> dict:
        return asdict(self)


def validate_scope(inp: BridgeInput) -> list[str]:
    """Return a list of reasons why the input is outside version 1 scope.

    The AI layer must never 'design around' these: it reports them.
    """
    problems = []
    if not 10.0 <= inp.span <= 25.0:
        problems.append(f"Span {inp.span} m is outside the v1 range 10-25 m "
                        "(RCC T-girders are economical in this range).")
    if inp.carriageway < 5.3:
        problems.append("IRC 6:2017 Annex A (Fig. A-1, Note 4) and Cl. 204.1 Note 4 allow Class AA and 70R only "
                        "on carriageways of 5.3 m and more; single-lane bridges are not covered.")
    if inp.n_girders < 3:
        problems.append("Courbon's method needs at least 3 girders.")
    if inp.overhang - inp.edge_width - inp.girder_width / 2 < 0:
        problems.append("Girders are placed under the crash barrier or beyond it; check spacing.")
    bad = [v for v in inp.vehicles if v not in ("AA_T", "AA_W", "R70_T", "R70_W")]
    if bad:
        problems.append(f"Unknown vehicle(s): {', '.join(bad)}.")
    if not inp.vehicles and not inp.class_a:
        problems.append("Choose at least one live load.")
    if inp.carriageway >= 13.1:
        problems.append("Carriageways of 13.1 m and more (four lanes) are outside the scope of this version.")
    return problems
