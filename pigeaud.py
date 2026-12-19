"""Pigeaud's moment coefficients computed from plate theory.

The textbook reads m1 and m2 off Pigeaud's curves by eye. The curves come from
the Navier double-series solution for a simply supported rectangular plate
with Poisson's ratio 0, carrying a load spread over u x v at the panel centre.
Computing them directly removes the chart-reading error and works for any
panel, which a design tool needs.

  m1 = M_x / W  (moment along the short span B)
  m2 = M_y / W  (moment along the long span L)
"""
import numpy as np


def pigeaud(B: float, L: float, u: float, v: float, terms: int = 1201) -> tuple[float, float]:
    if not (0 < u <= B and 0 < v <= L):
        raise ValueError("Load patch must fit inside the panel.")
    m = np.arange(1, terms, 2)[:, None]
    n = np.arange(1, terms, 2)[None, :]
    s = np.sin(m * np.pi / 2) * np.sin(n * np.pi / 2)
    q = (16 / (np.pi ** 2 * m * n * u * v) * s
         * np.sin(m * np.pi * u / (2 * B)) * np.sin(n * np.pi * v / (2 * L)))
    den = np.pi ** 2 * ((m / B) ** 2 + (n / L) ** 2) ** 2
    m1 = float((q * (m / B) ** 2 / den * s).sum())
    m2 = float((q * (n / L) ** 2 / den * s).sum())
    return m1, m2
