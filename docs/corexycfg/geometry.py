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
class ToolheadClearance:
    """Clearance from the nozzle to each edge of one toolhead.

    Values are measured with the fans, probe, cable chain and any other
    carriage hardware fitted. ``left`` and ``right`` are the X overhangs;
    ``front`` and ``back`` are the Y overhangs. ``height`` is the vertical
    envelope below the gantry, when the builder measured it.
    """

    name: str
    left: float
    right: float
    front: float
    back: float
    height: float | None = None

    @property
    def width(self) -> float:
        return self.left + self.right

    @property
    def depth(self) -> float:
        return self.front + self.back

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "left": round(self.left, 3),
            "right": round(self.right, 3),
            "front": round(self.front, 3),
            "back": round(self.back, 3),
            "height": None if self.height is None else round(self.height, 3),
        }

    def as_text(self) -> str:
        parts = [self.name, f"{self.left:g}", f"{self.right:g}",
                 f"{self.front:g}", f"{self.back:g}"]
        if self.height is not None:
            parts.append(f"{self.height:g}")
        return ",".join(parts)

    @classmethod
    def parse(cls, text: str) -> "ToolheadClearance":
        """Parse ``name,left,right,front,back[,height]``."""
        parts = [part.strip() for part in str(text).split(",")]
        if len(parts) not in (5, 6):
            raise ValueError(
                "toolhead clearance must be name,left,right,front,back[,height]"
            )
        name = parts[0] or "Toolhead"
        try:
            values = [float(value) for value in parts[1:]]
        except ValueError as exc:
            raise ValueError(
                f"toolhead clearance for {name!r} needs numeric millimetres"
            ) from exc
        if any(value < 0 for value in values):
            raise ValueError(f"toolhead clearance for {name!r} cannot be negative")
        left, right, front, back = values[:4]
        if left + right <= 0 or front + back <= 0:
            raise ValueError(
                f"toolhead {name!r} needs a positive X and Y clearance"
            )
        height = values[4] if len(values) == 5 else None
        if height is not None and height <= 0:
            raise ValueError(f"toolhead height for {name!r} must be greater than zero")
        return cls(name, left, right, front, back, height)


WALLS = ("left", "right", "front", "rear", "floor", "ceiling", "external")
_WALL_ALIASES = {
    "back": "rear",
    "top": "ceiling",
    "bottom": "floor",
    "outside": "external",
}


@dataclass(frozen=True)
class ChamberItem:
    """A measured chamber item that needs room inside or outside the frame.

    Width, depth and height are the item's X, Y and Z envelope. A wall item
    consumes opening space only by the dimension that points into the chamber:
    width for the left/right walls, depth for the front/rear walls, and height
    for the floor/ceiling. ``external`` items are recorded but do not reduce the
    chamber opening.
    """

    name: str
    wall: str
    width: float
    depth: float
    height: float
    quantity: int = 1

    @property
    def protrusion(self) -> float:
        if self.wall in ("left", "right"):
            return self.width
        if self.wall in ("front", "rear"):
            return self.depth
        if self.wall in ("floor", "ceiling"):
            return self.height
        return 0.0

    @property
    def along_wall(self) -> float:
        if self.wall in ("left", "right"):
            return self.depth
        if self.wall in ("front", "rear"):
            return self.width
        return 0.0

    @property
    def footprint(self) -> float:
        return self.width * self.depth

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "wall": self.wall,
            "width": round(self.width, 3),
            "depth": round(self.depth, 3),
            "height": round(self.height, 3),
            "quantity": self.quantity,
        }

    def as_text(self) -> str:
        return ",".join(
            [
                self.name,
                self.wall,
                f"{self.width:g}",
                f"{self.depth:g}",
                f"{self.height:g}",
                str(self.quantity),
            ]
        )

    @classmethod
    def parse(cls, text: str) -> "ChamberItem":
        """Parse ``name,wall,width,depth,height[,quantity]``."""
        parts = [part.strip() for part in str(text).split(",")]
        if len(parts) not in (5, 6):
            raise ValueError(
                "chamber item must be name,wall,width,depth,height[,quantity]"
            )
        name = parts[0] or "Chamber item"
        wall = _WALL_ALIASES.get(parts[1].lower(), parts[1].lower())
        if wall not in WALLS:
            raise ValueError(
                f"chamber item {name!r} has wall {parts[1]!r}; use "
                f"{', '.join(WALLS)}"
            )
        try:
            width, depth, height = (float(value) for value in parts[2:5])
        except ValueError as exc:
            raise ValueError(
                f"chamber item {name!r} needs numeric width, depth and height"
            ) from exc
        if min(width, depth, height) <= 0:
            raise ValueError(
                f"chamber item {name!r} needs width, depth and height above zero"
            )
        quantity = 1 if len(parts) == 5 else int(parts[5]) if parts[5].isdigit() else 0
        if quantity <= 0:
            raise ValueError(f"chamber item {name!r} quantity must be a whole number")
        return cls(name, wall, width, depth, height, quantity)


@dataclass(frozen=True)
class CutPiece:
    """One extrusion cut in a measured frame's cut list."""

    name: str
    quantity: int
    length_mm: float
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "quantity": self.quantity,
            "length_mm": round(self.length_mm, 3),
            "note": self.note,
        }


@dataclass(frozen=True)
class FrameProfile:
    """Cross-section dimensions used by the cut arithmetic.

    ``width`` and ``depth`` are the transverse thicknesses of the X and Y
    rails; ``height`` is the vertical thickness of the top and bottom rails.
    For square profiles all three are equal. A 2040 upright has 20 mm
    transverse faces and a 40 mm vertical face; the flat entry swaps those.
    """

    id: str
    name: str
    width: float
    depth: float
    height: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "width_mm": self.width,
            "depth_mm": self.depth,
            "height_mm": self.height,
        }


FRAME_PROFILES = {
    "2020": FrameProfile("2020", "2020 (20 x 20 mm)", 20, 20, 20),
    "2040_upright": FrameProfile("2040_upright", "2040 upright (20 x 40 mm)", 20, 20, 40),
    "2040_flat": FrameProfile("2040_flat", "2040 flat (40 x 20 mm)", 40, 40, 20),
    "3030": FrameProfile("3030", "3030 (30 x 30 mm)", 30, 30, 30),
    "4040": FrameProfile("4040", "4040 (40 x 40 mm)", 40, 40, 40),
}


@dataclass(frozen=True)
class FrameCutList:
    """Extrusion cuts derived from the measured outside frame dimensions.

    The joint mode is explicit because the same outside size produces different
    cuts for a full-length rail, a rail between the corner posts, and a frame
    built around corner cubes. The list is arithmetic, not a structural check.
    """

    joint: str
    extrusion_width: float
    profile: str | None
    profile_dims: dict[str, float] | None
    derived: bool
    outer_x: float
    outer_y: float
    outer_z: float
    corner_cube: float | None
    pieces: tuple[CutPiece, ...]
    measured: tuple[CutPiece, ...]
    frame_total_mm: float
    measured_total_mm: float
    notes: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "joint": self.joint,
            "extrusion_width_mm": round(self.extrusion_width, 3),
            "profile": self.profile,
            "profile_dims": self.profile_dims,
            "derived": self.derived,
            "outer_mm": {
                "x": round(self.outer_x, 3),
                "y": round(self.outer_y, 3),
                "z": round(self.outer_z, 3),
            },
            "corner_cube_mm": (
                None if self.corner_cube is None else round(self.corner_cube, 3)
            ),
            "pieces": [piece.as_dict() for piece in self.pieces],
            "measured": [piece.as_dict() for piece in self.measured],
            "frame_total_mm": round(self.frame_total_mm, 3),
            "measured_total_mm": round(self.measured_total_mm, 3),
            "notes": list(self.notes),
        }


JOINT_MODES = ("x_continuous", "y_continuous", "corner_cube")
_JOINT_ALIASES = {
    "x": "x_continuous",
    "y": "y_continuous",
    "cube": "corner_cube",
}


def frame_cut_list(
    *,
    outer_x: float,
    outer_y: float,
    outer_z: float,
    extrusion_width: float,
    profile: FrameProfile | None = None,
    joint: str = "x_continuous",
    corner_cube: float | None = None,
    gantry_x: float | None = None,
    gantry_y: float | None = None,
    derived: bool = False,
) -> FrameCutList:
    """Return the 12 frame cuts and optional measured gantry pieces.

    ``x_continuous``: the four X rails run the full outside width and the four
    Y rails fit between them; the corner posts fit between the top and bottom X
    rails. ``y_continuous`` swaps those roles. ``corner_cube`` butts all twelve
    members into eight cubes of the supplied size.
    """
    joint = _JOINT_ALIASES.get(str(joint).strip().lower(), str(joint).strip().lower())
    if joint not in JOINT_MODES:
        raise ValueError(
            f"frame joint {joint!r} is not one of {', '.join(JOINT_MODES)}"
        )
    for label, value in (
        ("frame outer X", outer_x),
        ("frame outer Y", outer_y),
        ("frame outer Z", outer_z),
        ("extrusion width", extrusion_width),
    ):
        if value <= 0:
            raise ValueError(f"{label} must be greater than zero")
    if joint == "corner_cube":
        if corner_cube is None or corner_cube <= 0:
            raise ValueError("corner-cube joints need a positive corner cube size")
        if corner_cube * 2 >= min(outer_x, outer_y, outer_z):
            raise ValueError("corner cube is too large for the measured frame")

    profile_width = profile.width if profile is not None else extrusion_width
    profile_height = profile.height if profile is not None else extrusion_width
    profile_dims = (
        {
            "width_mm": profile.width,
            "depth_mm": profile.depth,
            "height_mm": profile.height,
        }
        if profile is not None
        else None
    )

    if joint == "x_continuous":
        pieces = (
            CutPiece("X rail, full width", 4, outer_x,
                     "Runs the full outside X and caps the corner posts."),
            CutPiece("Y rail, between X rails", 4, outer_y - 2 * profile_width,
                     "Clear depth after both X rails."),
            CutPiece("Corner post", 4, outer_z - 2 * profile_height,
                     "Fits between the top and bottom X rails."),
        )
        notes = (
            "X rails are continuous across the corners; Y rails and posts are "
            "cut to fit between them.",
        )
    elif joint == "y_continuous":
        pieces = (
            CutPiece("Y rail, full depth", 4, outer_y,
                     "Runs the full outside Y and caps the corner posts."),
            CutPiece("X rail, between Y rails", 4, outer_x - 2 * profile_width,
                     "Clear width after both Y rails."),
            CutPiece("Corner post", 4, outer_z - 2 * profile_height,
                     "Fits between the top and bottom Y rails."),
        )
        notes = (
            "Y rails are continuous across the corners; X rails and posts are "
            "cut to fit between them.",
        )
    else:
        assert corner_cube is not None
        pieces = (
            CutPiece("X rail", 4, outer_x - 2 * corner_cube,
                     "Butts into the corner cubes at both ends."),
            CutPiece("Y rail", 4, outer_y - 2 * corner_cube,
                     "Butts into the corner cubes at both ends."),
            CutPiece("Corner post", 4, outer_z - 2 * corner_cube,
                     "Butts into the top and bottom corner cubes."),
        )
        notes = (
            f"Eight {corner_cube:g} mm corner cubes occupy the outside corners; "
            "all twelve members butt into them.",
        )

    if any(piece.length_mm <= 0 for piece in pieces):
        raise ValueError(
            "the measured outside size is too small for this joint and extrusion"
        )
    measured: list[CutPiece] = []
    if gantry_x is not None:
        if gantry_x <= 0:
            raise ValueError("measured X gantry length must be greater than zero")
        measured.append(CutPiece("X gantry beam (measured)", 1, gantry_x,
                                 "Measured, not derived from the frame size."))
    if gantry_y is not None:
        if gantry_y <= 0:
            raise ValueError("measured Y gantry length must be greater than zero")
        measured.append(CutPiece("Y gantry beam (measured)", 1, gantry_y,
                                 "Measured, not derived from the frame size."))

    return FrameCutList(
        joint=joint,
        extrusion_width=extrusion_width,
        profile=profile.id if profile is not None else None,
        profile_dims=profile_dims,
        derived=derived,
        outer_x=outer_x,
        outer_y=outer_y,
        outer_z=outer_z,
        corner_cube=corner_cube,
        pieces=pieces,
        measured=tuple(measured),
        frame_total_mm=sum(piece.quantity * piece.length_mm for piece in pieces),
        measured_total_mm=sum(
            piece.quantity * piece.length_mm for piece in measured
        ),
        notes=notes,
    )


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
    outer_z: float | None = None
    inner_x: float | None = None
    inner_y: float | None = None
    inner_z: float | None = None
    rail_travel_x: float | None = None
    rail_travel_y: float | None = None
    gantry_x: float | None = None
    gantry_y: float | None = None
    toolhead_width: float | None = None
    toolhead_depth: float | None = None
    toolheads: tuple[ToolheadClearance, ...] = ()
    chamber_items: tuple[ChamberItem, ...] = ()
    wall_service_mm: dict[str, float] = field(default_factory=dict)
    toolhead_needs: list[dict[str, Any]] = field(default_factory=list)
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
            "outer_mm": {
                "x": rounded(self.outer_x), "y": rounded(self.outer_y),
                **({"z": rounded(self.outer_z)} if self.outer_z is not None else {}),
            },
            "inner_mm": {
                "x": rounded(self.inner_x), "y": rounded(self.inner_y),
                **({"z": rounded(self.inner_z)} if self.inner_z is not None else {}),
            },
            "rail_travel_mm": {
                "x": rounded(self.rail_travel_x), "y": rounded(self.rail_travel_y)
            },
            "gantry_mm": {"x": rounded(self.gantry_x), "y": rounded(self.gantry_y)},
            "toolhead_mm": {
                "width": rounded(self.toolhead_width),
                "depth": rounded(self.toolhead_depth),
            },
            "toolheads": [toolhead.as_dict() for toolhead in self.toolheads],
            "toolhead_needs": self.toolhead_needs,
            "chamber_items": [item.as_dict() for item in self.chamber_items],
            "wall_service_mm": self.wall_service_mm,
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
    outer_z: float | None = None,
    inner_x: float | None = None,
    inner_y: float | None = None,
    inner_z: float | None = None,
    rail_travel_x: float | None = None,
    rail_travel_y: float | None = None,
    gantry_x: float | None = None,
    gantry_y: float | None = None,
    toolhead_width: float | None = None,
    toolhead_depth: float | None = None,
    toolheads: list[ToolheadClearance] | tuple[ToolheadClearance, ...] | None = None,
    chamber_items: list[ChamberItem] | tuple[ChamberItem, ...] | None = None,
    extrusion_width: float | None = None,
    margin: float = 0.0,
) -> FrameFit | None:
    """Check a measured frame against the bed, build area and chamber.

    Each toolhead contributes its own left/right and front/back clearance.
    Wall-mounted chamber items contribute their depth into the chamber, while
    external items are recorded but do not reduce the opening. The older
    symmetric ``toolhead_width``/``toolhead_depth`` pair is accepted as a
    shorthand for one centred toolhead.

    Returns ``None`` when no frame or toolhead measurements were supplied, so a
    normal bundle does not grow a frame report it cannot fill in.
    """
    toolheads = tuple(toolheads or ())
    chamber_items = tuple(chamber_items or ())
    if all(
        value is None
        for value in (
            outer_x, outer_y, outer_z, inner_x, inner_y, inner_z,
            rail_travel_x, rail_travel_y, gantry_x, gantry_y,
            toolhead_width, toolhead_depth,
        )
    ) and not toolheads and not chamber_items:
        return None
    if margin < 0:
        raise ValueError("frame margin cannot be negative")

    if toolhead_width is not None or toolhead_depth is not None:
        if toolheads:
            raise ValueError(
                "use either per-toolhead clearance or toolhead width/depth, not both"
            )
        if toolhead_width is None or toolhead_depth is None:
            raise ValueError(
                "supply both toolhead width and depth, or use per-toolhead clearance"
            )
        toolheads = (
            ToolheadClearance(
                "Toolhead",
                left=toolhead_width / 2,
                right=toolhead_width / 2,
                front=toolhead_depth / 2,
                back=toolhead_depth / 2,
            ),
        )

    outer_x = _frame_length(outer_x, "frame outer X")
    outer_y = _frame_length(outer_y, "frame outer Y")
    outer_z = _frame_length(outer_z, "frame outer Z")
    inner_x = _frame_length(inner_x, "frame inner X")
    inner_y = _frame_length(inner_y, "frame inner Y")
    inner_z = _frame_length(inner_z, "frame inner Z")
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
    outer_z, inner_z, extrusion_z = _frame_pair(
        outer_z, inner_z, extrusion_width, "Z", warnings, notes
    )
    if (
        extrusion_x is None
        and extrusion_y is None
        and extrusion_z is None
        and extrusion_width is not None
    ):
        notes.append(
            "Extrusion width was supplied without a frame size, so it was not "
            "used for a conversion."
        )
    if toolheads:
        toolhead_width = max(toolhead.width for toolhead in toolheads)
        toolhead_depth = max(toolhead.depth for toolhead in toolheads)

    # The opening must cover the bed/build and the usable rail travel; the
    # endstop-defined travel can exceed the bed when the carriage parks outside
    # it. Toolhead clearance is added below, so this is the moving span.
    working_x = max(bed_x, build_x, rail_travel_x or 0)
    working_y = max(bed_y, build_y, rail_travel_y or 0)
    services = {wall: 0.0 for wall in WALLS}
    for item in chamber_items:
        if item.wall != "external":
            services[item.wall] = max(services[item.wall], item.protrusion)
    wall_service = {
        wall: round(depth, 3) for wall, depth in services.items() if depth
    }

    toolhead_needs: list[dict[str, Any]] = []
    for toolhead in toolheads:
        needs_x = (
            working_x
            + toolhead.left
            + toolhead.right
            + services["left"]
            + services["right"]
            + 2 * margin
        )
        needs_y = (
            working_y
            + toolhead.front
            + toolhead.back
            + services["front"]
            + services["rear"]
            + 2 * margin
        )
        toolhead_needs.append(
            {
                "name": toolhead.name,
                "required_x_mm": round(needs_x, 3),
                "required_y_mm": round(needs_y, 3),
            }
        )

    if toolheads:
        required_x = max(item["required_x_mm"] for item in toolhead_needs)
        required_y = max(item["required_y_mm"] for item in toolhead_needs)
        governing_x = max(
            toolhead_needs, key=lambda item: item["required_x_mm"]
        )["name"]
        governing_y = max(
            toolhead_needs, key=lambda item: item["required_y_mm"]
        )["name"]
    else:
        required_x = (
            working_x + services["left"] + services["right"] + 2 * margin
            if services["left"] or services["right"]
            else None
        )
        required_y = (
            working_y + services["front"] + services["rear"] + 2 * margin
            if services["front"] or services["rear"]
            else None
        )
        governing_x = "chamber equipment"
        governing_y = "chamber equipment"
    if not toolheads:
        if required_x is None:
            notes.append(
                "No toolhead clearance or side equipment was supplied, so the "
                "X carriage clearance was not checked."
            )
        if required_y is None:
            notes.append(
                "No toolhead clearance or front/rear equipment was supplied, so "
                "the Y carriage clearance was not checked."
            )

    checks: list[dict[str, Any]] = []

    def check(
        label: str,
        available: float | None,
        required: float,
        detail: str,
        unit: str = "mm",
    ) -> None:
        if available is None:
            return
        ok = available + 1e-6 >= required
        checks.append(
            {
                "label": label,
                "available_mm": round(available, 3),
                "required_mm": round(required, 3),
                "unit": unit,
                "ok": ok,
                "detail": detail,
            }
        )
        if not ok:
            warnings.append(
                f"{label}: {available:g} {unit} available but {required:g} {unit} "
                f"needed. {detail}"
            )

    if required_x is not None:
        check(
            "Frame inner X",
            inner_x,
            required_x,
            "The bed/build width plus each toolhead's left and right clearance, "
            f"the side equipment ({governing_x} governs) and both edge margins "
            "must fit inside the frame opening.",
        )
    if required_y is not None:
        check(
            "Frame inner Y",
            inner_y,
            required_y,
            "The bed/build depth plus each toolhead's front and back clearance, "
            f"the front/rear equipment ({governing_y} governs) and both edge "
            "margins must fit inside the frame opening.",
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

    wall_names = {"left": "Left", "right": "Right", "front": "Front", "rear": "Rear"}
    for wall in ("left", "right", "front", "rear"):
        items = [item for item in chamber_items if item.wall == wall]
        if not items:
            continue
        available = inner_y if wall in ("left", "right") else inner_x
        required = sum(item.along_wall * item.quantity for item in items)
        if available is None:
            notes.append(
                f"{wall_names[wall]} wall equipment was supplied, but the "
                f"matching inner frame size is missing, so wall length was not checked."
            )
            continue
        check(
            f"{wall_names[wall]} wall length",
            available,
            required,
            "The equipment widths along this wall must fit the clear opening; "
            "this is a length check, not a mounting layout.",
        )

    for wall in ("floor", "ceiling"):
        items = [item for item in chamber_items if item.wall == wall]
        if not items:
            continue
        required_area = sum(item.footprint * item.quantity for item in items)
        available_area = (
            inner_x * inner_y if inner_x is not None and inner_y is not None else None
        )
        if available_area is None:
            notes.append(
                f"{wall.capitalize()} equipment was supplied, but both inner "
                "frame sizes are missing, so its footprint was not checked."
            )
            continue
        check(
            f"{wall.capitalize()} equipment footprint",
            available_area,
            required_area,
            "The sum of the equipment footprints must fit the chamber floor or "
            "ceiling; this is an area check, not a packing layout.",
            unit="mm²",
        )

    heights = [item.height for item in chamber_items if item.wall != "external"]
    heights += [
        toolhead.height for toolhead in toolheads if toolhead.height is not None
    ]
    if heights:
        if inner_z is None:
            notes.append(
                "Toolhead or chamber equipment height was supplied, but the "
                "inner frame height is missing, so height was not checked."
            )
        else:
            check(
                "Chamber height",
                inner_z,
                max(heights),
                "The tallest measured toolhead or chamber item must fit the clear "
                "inner height; bed stack, gantry and cable clearance are not included.",
            )
    external = [item.name for item in chamber_items if item.wall == "external"]
    if external:
        notes.append(
            "External equipment is recorded but not counted in the chamber "
            f"opening: {', '.join(external)}."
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
        outer_z=outer_z,
        inner_x=inner_x,
        inner_y=inner_y,
        inner_z=inner_z,
        rail_travel_x=rail_travel_x,
        rail_travel_y=rail_travel_y,
        gantry_x=gantry_x,
        gantry_y=gantry_y,
        toolhead_width=toolhead_width,
        toolhead_depth=toolhead_depth,
        toolheads=toolheads,
        chamber_items=chamber_items,
        wall_service_mm=wall_service,
        toolhead_needs=toolhead_needs,
        extrusion_width=extrusion_width,
        margin=margin,
        required_inner_x=required_x,
        required_inner_y=required_y,
        checks=checks,
        warnings=warnings,
        notes=notes,
    )
