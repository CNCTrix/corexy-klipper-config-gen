"""Leveling geometry derived from the build dimensions.

The Voron presets are useful reference points, but a printer built from a
different frame should not inherit 250/300/350 mm corner and probe coordinates.
These helpers scale the measured relationships to any rectangular build area.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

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


@dataclass(frozen=True)
class FrameFit:
    """A measured frame/toolhead fit check, not a generated frame design.

    Every value is supplied by the builder. The check converts an outer frame
    envelope to a clear opening (and back) and compares that opening, the rail
    travel and the gantry cut lengths with the space the chosen bed, build area
    and toolhead actually need.
    """

    outer_x: float | None = None
    outer_y: float | None = None
    inner_x: float | None = None
    inner_y: float | None = None
    rail_travel_x: float | None = None
    rail_travel_y: float | None = None
    gantry_x: float | None = None
    gantry_y: float | None = None
    toolhead_width: float | None = None
    toolhead_depth: float | None = None
    extrusion_width: float | None = None
    margin: float = 0.0
    required_inner_x: float | None = None
    required_inner_y: float | None = None
    checks: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        def rounded(value: float | None) -> float | None:
            return None if value is None else round(value, 3)

        return {
            "outer_mm": {"x": rounded(self.outer_x), "y": rounded(self.outer_y)},
            "inner_mm": {"x": rounded(self.inner_x), "y": rounded(self.inner_y)},
            "rail_travel_mm": {
                "x": rounded(self.rail_travel_x), "y": rounded(self.rail_travel_y)
            },
            "gantry_mm": {"x": rounded(self.gantry_x), "y": rounded(self.gantry_y)},
            "toolhead_mm": {
                "width": rounded(self.toolhead_width),
                "depth": rounded(self.toolhead_depth),
            },
            "extrusion_width_mm": rounded(self.extrusion_width),
            "margin_mm": rounded(self.margin),
            "required_inner_mm": {
                "x": rounded(self.required_inner_x),
                "y": rounded(self.required_inner_y),
            },
            "checks": self.checks,
            "warnings": self.warnings,
            "notes": self.notes,
        }


def _frame_length(value: float | None, label: str) -> float | None:
    if value is None:
        return None
    if value <= 0:
        raise ValueError(f"{label} must be greater than zero")
    return value


def _frame_pair(
    outer: float | None,
    inner: float | None,
    extrusion: float | None,
    axis: str,
    warnings: list[str],
    notes: list[str],
) -> tuple[float | None, float | None, float | None]:
    """Convert an outer envelope and a clear opening using the extrusion width."""
    if outer is not None and inner is not None:
        if outer <= inner:
            raise ValueError(
                f"frame outer {axis} ({outer:g} mm) must be larger than the "
                f"inner opening ({inner:g} mm)"
            )
        measured = (outer - inner) / 2
        if extrusion is not None and abs(measured - extrusion) > 0.5:
            warnings.append(
                f"Frame {axis}: outer {outer:g} mm minus inner {inner:g} mm "
                f"gives {measured:g} mm per side, but the extrusion width is "
                f"{extrusion:g} mm; check the measurements."
            )
        notes.append(
            f"Frame {axis}: the supplied outer and inner sizes imply a "
            f"{measured:g} mm extrusion per side."
        )
        return outer, inner, measured
    if outer is not None and extrusion is not None:
        inner = outer - 2 * extrusion
        if inner <= 0:
            raise ValueError(
                f"frame outer {axis} ({outer:g} mm) is too small for "
                f"{extrusion:g} mm extrusions on both sides"
            )
        return outer, inner, extrusion
    if inner is not None and extrusion is not None:
        return inner + 2 * extrusion, inner, extrusion
    if outer is not None:
        warnings.append(
            f"Frame {axis}: outer size {outer:g} mm needs the extrusion width "
            "or the inner opening before clearance can be checked."
        )
    return outer, inner, extrusion


def frame_fit(
    *,
    bed_x: float,
    bed_y: float,
    build_x: float,
    build_y: float,
    outer_x: float | None = None,
    outer_y: float | None = None,
    inner_x: float | None = None,
    inner_y: float | None = None,
    rail_travel_x: float | None = None,
    rail_travel_y: float | None = None,
    gantry_x: float | None = None,
    gantry_y: float | None = None,
    toolhead_width: float | None = None,
    toolhead_depth: float | None = None,
    extrusion_width: float | None = None,
    margin: float = 0.0,
) -> FrameFit | None:
    """Check a measured frame against the bed, build area and toolhead.

    Returns ``None`` when no frame or toolhead measurements were supplied, so a
    normal bundle does not grow a frame report it cannot fill in.
    """
    if all(
        value is None
        for value in (
            outer_x, outer_y, inner_x, inner_y, rail_travel_x, rail_travel_y,
            gantry_x, gantry_y, toolhead_width, toolhead_depth,
        )
    ):
        return None
    if margin < 0:
        raise ValueError("frame margin cannot be negative")

    outer_x = _frame_length(outer_x, "frame outer X")
    outer_y = _frame_length(outer_y, "frame outer Y")
    inner_x = _frame_length(inner_x, "frame inner X")
    inner_y = _frame_length(inner_y, "frame inner Y")
    rail_travel_x = _frame_length(rail_travel_x, "rail travel X")
    rail_travel_y = _frame_length(rail_travel_y, "rail travel Y")
    gantry_x = _frame_length(gantry_x, "X gantry length")
    gantry_y = _frame_length(gantry_y, "Y gantry length")
    toolhead_width = _frame_length(toolhead_width, "toolhead width")
    toolhead_depth = _frame_length(toolhead_depth, "toolhead depth")
    if extrusion_width is not None:
        extrusion_width = _frame_length(extrusion_width, "extrusion width")

    warnings: list[str] = []
    notes: list[str] = []
    outer_x, inner_x, extrusion_x = _frame_pair(
        outer_x, inner_x, extrusion_width, "X", warnings, notes
    )
    outer_y, inner_y, extrusion_y = _frame_pair(
        outer_y, inner_y, extrusion_width, "Y", warnings, notes
    )
    if extrusion_x is None and extrusion_y is None and extrusion_width is not None:
        notes.append(
            "Extrusion width was supplied without a frame size, so it was not "
            "used for a conversion."
        )

    working_x = max(bed_x, build_x)
    working_y = max(bed_y, build_y)
    required_x = (
        working_x + toolhead_width + 2 * margin
        if toolhead_width is not None
        else None
    )
    required_y = (
        working_y + toolhead_depth + 2 * margin
        if toolhead_depth is not None
        else None
    )
    if required_x is None:
        notes.append(
            "Toolhead width was not supplied, so the X carriage clearance was "
            "not checked."
        )
    if required_y is None:
        notes.append(
            "Toolhead depth was not supplied, so the Y carriage clearance was "
            "not checked."
        )

    checks: list[dict[str, Any]] = []

    def check(
        label: str,
        available: float | None,
        required: float,
        detail: str,
    ) -> None:
        if available is None:
            return
        ok = available + 1e-6 >= required
        checks.append(
            {
                "label": label,
                "available_mm": round(available, 3),
                "required_mm": round(required, 3),
                "ok": ok,
                "detail": detail,
            }
        )
        if not ok:
            warnings.append(
                f"{label}: {available:g} mm available but {required:g} mm "
                f"needed. {detail}"
            )

    if required_x is not None:
        check(
            "Frame inner X",
            inner_x,
            required_x,
            "The bed/build width plus the toolhead width and both edge margins "
            "must fit inside the frame opening.",
        )
    if required_y is not None:
        check(
            "Frame inner Y",
            inner_y,
            required_y,
            "The bed/build depth plus the toolhead depth and both edge margins "
            "must fit inside the frame opening.",
        )
    check(
        "Rail travel X",
        rail_travel_x,
        working_x,
        "Usable rail travel must cover the X build width.",
    )
    check(
        "Rail travel Y",
        rail_travel_y,
        working_y,
        "Usable rail travel must cover the Y build depth.",
    )
    gantry_target_x = inner_x if inner_x is not None else required_x
    gantry_target_y = inner_y if inner_y is not None else required_y
    if gantry_target_x is not None:
        check(
            "X gantry cut length",
            gantry_x,
            gantry_target_x,
            "The X gantry extrusion must span the clear opening it carries.",
        )
    if gantry_target_y is not None:
        check(
            "Y gantry cut length",
            gantry_y,
            gantry_target_y,
            "The Y gantry extrusion must span the clear opening it carries.",
        )
    if rail_travel_x is None:
        notes.append("Rail travel X was not supplied, so X travel was not checked.")
    if rail_travel_y is None:
        notes.append("Rail travel Y was not supplied, so Y travel was not checked.")
    if gantry_x is None:
        notes.append("X gantry cut length was not supplied, so it was not checked.")
    if gantry_y is None:
        notes.append("Y gantry cut length was not supplied, so it was not checked.")

    return FrameFit(
        outer_x=outer_x,
        outer_y=outer_y,
        inner_x=inner_x,
        inner_y=inner_y,
        rail_travel_x=rail_travel_x,
        rail_travel_y=rail_travel_y,
        gantry_x=gantry_x,
        gantry_y=gantry_y,
        toolhead_width=toolhead_width,
        toolhead_depth=toolhead_depth,
        extrusion_width=extrusion_width,
        margin=margin,
        required_inner_x=required_x,
        required_inner_y=required_y,
        checks=checks,
        warnings=warnings,
        notes=notes,
    )
