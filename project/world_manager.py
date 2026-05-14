"""
World zone scaling: normalized threat from distance to the Chamber entrance.
"""

from __future__ import annotations

import math
from typing import Tuple


def danger_from_chamber(wx: float, wy: float, chamber_xy: Tuple[float, float]) -> float:
    """0 = near safe door, 1 = far / high threat."""
    d = math.hypot(wx - chamber_xy[0], wy - chamber_xy[1])
    return max(0.0, min(1.0, (d - 220.0) / 5200.0))
