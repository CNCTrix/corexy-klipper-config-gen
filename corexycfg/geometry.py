"""Leveling geometry derived from the build dimensions.

The Voron presets are useful reference points, but a printer built from a
different frame should not inherit 250/300/350 mm corner and probe coordinates.
These helpers scale the measured relationships to any rectangular build area.
"""

from __future__ import annotations

import re

_PAIR = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def _pair(x: float, y: float) -> str:
    return f"{x:g},{y:g}"


def parse_pairs(value: str | list[str] | tuple[str, ...], label: str) -> list[str]:
    """Parse ``"x,y;x,y"`` (or a list) into normalised coordinate pairs."""
    if isinstance(value, str):
        parts = [part for part in re.split(r"[;|]", value) if part.strip()]
    else:
        parts = list(value)
    pairs: list[str] = []
    for part in parts:
        match = _PAIR.match(str(part))
        if not match:
            raise ValueError(f"{label} must be coordinate pairs like 50,25;50,275")
        pairs.append(_pair(float(match.group(1)), float(match.group(2))))
    return pairs


def _inside(size: float, edge: float) -> tuple[float, float]:
    """Two points inside an axis, keeping a sensible gap on very small beds."""
    margin = min(edge, size * 0.2)
    return margin, size - margin


def qgl_geometry(
    x: float, y: float, z: float, probe_x: float | None = None, probe_y: float | None = None
) -> dict:
    """Quad-gantry-level geometry for a flying-gantry CoreXY.

    Corners and the park position follow the machine's travel, while the probe
    points stay on the bed when the travel limits are larger than the bed.
    """
    px = x if probe_x is None else min(x, probe_x)
    py = y if probe_y is None else min(y, probe_y)
    left, right = _inside(px, 50.0)
    front = min(25.0, py * 0.1)
    back = py - min(75.0, py * 0.3)
    return {
        "xy_max": f"{x:g}",
        "x_max": f"{x:g}",
        "y_max": f"{y:g}",
        "z_max": f"{z:g}",
        "gantry_corners": [_pair(-60, -10), _pair(x + 60, y + 70)],
        "points": [
            _pair(left, front),
            _pair(left, back),
            _pair(right, back),
            _pair(right, front),
        ],
        "park": [f"{x / 2:g}", f"{y - 5:g}"],
    }


def z_tilt_geometry(
    x: float, y: float, z: float, probe_x: float | None = None, probe_y: float | None = None
) -> dict:
    """Z-tilt geometry for a moving-bed CoreXY."""
    px = x if probe_x is None else min(x, probe_x)
    py = y if probe_y is None else min(y, probe_y)
    left, right = _inside(px, 30.0)
    mid_y = py - min(55.0, py * 0.3)
    return {
        "xy_max": f"{x:g}",
        "x_max": f"{x:g}",
        "y_max": f"{y:g}",
        "z_max": f"{z:g}",
        "z_positions": [
            _pair(-66, 11),
            _pair(x / 2, y + 52),
            _pair(x + 66, 11),
        ],
        "points": [
            _pair(left, 5),
            _pair(px / 2, mid_y),
            _pair(right, 5),
        ],
        "park": [f"{x / 2:g}", f"{y - 5:g}"],
    }


def derive_geometry(
    leveling: str,
    x: float,
    y: float,
    z: float,
    probe_x: float | None = None,
    probe_y: float | None = None,
) -> dict:
    if leveling == "quad_gantry_level":
        return qgl_geometry(x, y, z, probe_x, probe_y)
    return z_tilt_geometry(x, y, z, probe_x, probe_y)
