"""What happens when the stadium loses its link to the cloud mid-match (CAP in one picture).

CP design: the verdict needs the cloud (the single source of truth), so every check during the outage
waits until the link is back. AP design: the stadium edge keeps deciding from its own copy and syncs
the decisions afterwards; it stays available but has to reconcile (e.g. a model version that changed
in the cloud during the outage).
"""
from __future__ import annotations

import numpy as np


def matchday(checks_per_half: int = 9, outage=(1800, 2700), half_s: int = 2700, seed: int = 1):
    """Offside checks arrive as a Poisson process over two halves; returns arrival times (s)."""
    rng = np.random.default_rng(seed)
    t = np.sort(np.r_[rng.uniform(0, half_s, checks_per_half), half_s + 900 + rng.uniform(0, half_s, checks_per_half)])
    return t


def verdict_delay(arrivals: np.ndarray, outage: tuple[float, float], normal_s: float, design: str) -> np.ndarray:
    a, b = outage
    d = np.full(len(arrivals), normal_s)
    if design == "CP":
        hit = (arrivals >= a) & (arrivals < b)
        d[hit] = b - arrivals[hit] + normal_s
    return d
