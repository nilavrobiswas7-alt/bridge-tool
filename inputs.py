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
    girder_width: float = 0.30         # rib width b_w (m)
    girder_depth: float | None = None  # overall depth D (m); None -> span/10 rule
    slab_thickness: float = 0.20       # deck slab (m)
    wearing_coat: float = 0.08         # wearing coat (m)
    kerb_width: float = 0.60
    kerb_depth: float = 0.30           # above deck slab (m)
    railing_load: float = 0.70         # parapet railing + posts (kN/m per side)
    cross_girder_spacing: float = 4.0  # (m)
    cross_girder_width: float = 0.30   # (m)
    cross_girder_depth: float | None = None  # None -> same as main girder

    # --- Loading -----------------------------------------------------------
    live_load: str = "IRC Class AA tracked"   # only option in v1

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
    cross_girder_bar_mm: float = 25.0

    name: str = "RCC T-girder bridge"

    def __post_init__(self):
        if self.girder_depth is None:
            # Thumb rule used in the textbook: 100 mm of depth per metre of span
            self.girder_depth = round(self.span * 0.10, 2)
        if self.cross_girder_depth is None:
            self.cross_girder_depth = self.girder_depth
        if self.Ec_gpa is None:
            try:
                from .irc import ecm
            except ImportError:
                from irc import ecm
            self.Ec_gpa = ecm(self.fck)

    # Derived geometry -------------------------------------------------------
    @property
    def overall_width(self) -> float:
        return self.carriageway + 2 * self.kerb_width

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
        problems.append("IRC 6:2017 Annex A (Fig. A-1, Note 4) allows Class AA only on carriageways of "
                        "5.3 m and more.")
    if inp.n_girders < 3:
        problems.append("Courbon's method needs at least 3 girders.")
    if inp.overhang - inp.kerb_width - inp.girder_width / 2 < 0:
        problems.append("Girders are placed beyond the kerb; check spacing.")
    if inp.girder_spacing < 2.05:
        problems.append("Girder spacing must be at least 2.05 m, the distance between the two Class AA "
                        "tracks; closer girders are not handled yet.")
    panel = inp.span / max(1, round(inp.span / inp.cross_girder_spacing))
    if panel < 3.6 + 2 * inp.wearing_coat:
        problems.append(f"Cross girder spacing works out to {panel:.2f} m. It must be at least "
                        f"{3.6 + 2 * inp.wearing_coat:.2f} m so that one track (3.6 m long plus "
                        "its spread) fits inside a slab panel.")
    if inp.live_load != "IRC Class AA tracked":
        problems.append("Only IRC Class AA tracked loading is implemented in v1.")
    return problems
