"""Import an existing Klipper printer.cfg and propose a matching selection.

The lenient parser in :mod:`corexycfg.validate` mirrors Klipper's own
``RawConfigParser(strict=False)``: repeated sections merge last-wins, so a
user's hand-written or vendor config can be ingested without the strictness
the generator applies to its own output. This module reads such a config and
extracts the hints the generator needs to propose a selection: board pins,
leveling geometry, probe/homing, and the MCU/clock firmware facts.

Ingest is a proposal, not a guarantee: it prints what it could recover and the
gaps the builder must fill, then emits a CLI command the builder can run to
generate the bundle.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .model import Catalog
from .validate import _parse_sections

SECTION_RE = re.compile(r"^\[([^\]]+)\]\s*$")

# Klipper pin prefixes that are not part of the physical pin name.
_PIN_PREFIX = re.compile(r"^[!^~]+")


@dataclass
class ImportedConfig:
    """What could be recovered from an imported printer.cfg."""

    path: str
    sections: list[str] = field(default_factory=list)
    duplicate_sections: list[str] = field(default_factory=list)
    mcu: dict[str, str] = field(default_factory=dict)
    toolhead_mcu: dict[str, str] = field(default_factory=dict)
    stepper_x: dict[str, str] = field(default_factory=dict)
    stepper_y: dict[str, str] = field(default_factory=dict)
    stepper_z: dict[str, str] = field(default_factory=dict)
    heater_bed: dict[str, str] = field(default_factory=dict)
    probe: dict[str, str] = field(default_factory=dict)
    bltouch: dict[str, str] = field(default_factory=dict)
    safe_z_home: dict[str, str] = field(default_factory=dict)
    quad_gantry_level: dict[str, str] = field(default_factory=dict)
    z_tilt: dict[str, str] = field(default_factory=dict)
    bed_mesh: dict[str, str] = field(default_factory=dict)
    parse_errors: list[str] = field(default_factory=list)


def _section_entries(sections: dict[str, list[tuple[str, str]]], name: str) -> dict[str, str]:
    """Return the entries of one section as a plain dict (last value wins)."""
    result: dict[str, str] = {}
    for key, value in sections.get(name, []):
        result[key] = value
    return result


def parse_config(path: str | Path) -> ImportedConfig:
    """Parse ``path`` with the lenient Klipper-compatible reader.

    Returns an :class:`ImportedConfig` with every top-level section flattened
    into a dict, plus the raw section list and any parse errors. Duplicate
    section headers (merged by Klipper) are reported so the builder knows the
    source was ambiguous.
    """

    text = Path(path).read_text(encoding="utf-8")
    sections, errors = _parse_sections(text, strict=False, duplicates=[])
    imported = ImportedConfig(path=str(path), parse_errors=list(errors))
    imported.sections = sorted(sections)

    section_map = {
        "mcu": "mcu",
        "mcu toolhead": "toolhead_mcu",
        "stepper_x": "stepper_x",
        "stepper_y": "stepper_y",
        "stepper_z": "stepper_z",
        "heater_bed": "heater_bed",
        "probe": "probe",
        "bltouch": "bltouch",
        "safe_z_home": "safe_z_home",
        "quad_gantry_level": "quad_gantry_level",
        "z_tilt": "z_tilt",
        "bed_mesh": "bed_mesh",
    }
    for klipper_section, attr in section_map.items():
        if klipper_section in sections:
            setattr(imported, attr, _section_entries(sections, klipper_section))
    return imported


def summarize(imported: ImportedConfig) -> str:
    """Produce a human-readable one-line summary of what was recovered."""

    parts = [f"sections: {', '.join(imported.sections) or 'none'}"]
    if imported.mcu:
        parts.append(
            f"MCU {imported.mcu.get('mcu', '?')} clock {imported.mcu.get('clock', '?')}"
        )
    if imported.stepper_x:
        parts.append(f"X {imported.stepper_x.get('step_pin', '?')}")
    if imported.stepper_y:
        parts.append(f"Y {imported.stepper_y.get('step_pin', '?')}")
    if imported.stepper_z:
        parts.append(f"Z {imported.stepper_z.get('step_pin', '?')}")
    if imported.quad_gantry_level or imported.z_tilt:
        leveling = imported.quad_gantry_level or imported.z_tilt
        parts.append(f"leveling {leveling.get('gantry_corners') or leveling.get('z_positions', '?')}")
    if imported.probe or imported.bltouch:
        parts.append(f"probe {imported.probe.get('pin') or imported.bltouch.get('sensor_pin', '?')}")
    if imported.parse_errors:
        parts.append(f"parse_errors: {len(imported.parse_errors)}")
    return "; ".join(parts)


def board_match_summary(imported: ImportedConfig, catalog: Catalog) -> str:
    """Return a one-line board identification summary, or 'no match'."""

    match = identify_board(imported, catalog)
    if match is None:
        return "board: no confident pin match"
    board_id, matches, total = match
    board = catalog.boards[board_id]
    firmwares = ", ".join(f["id"] for f in board["firmware_options"])
    return (
        f"board: {board_id} ({board['name']}) — {matches}/{total} pins matched; "
        f"firmware options: {firmwares}"
    )


def _bare_pin(value: str | None) -> str | None:
    """Strip Klipper pin modifiers (! ^ ~) and comments, returning the bare pin."""
    if value is None:
        return None
    text = str(value).split("#", 1)[0].strip()
    return _PIN_PREFIX.sub("", text) or None


def _role_pins(board_pins: dict[str, Any], role: str) -> dict[str, str]:
    """Return the bare step/dir/enable/endstop pins for one board role."""
    role_pins = board_pins.get(role) or {}
    return {
        key: _bare_pin(role_pins.get(key))
        for key in ("step_pin", "dir_pin", "enable_pin", "endstop_pin")
        if _bare_pin(role_pins.get(key)) is not None
    }


def _imported_stepper_pins(imported: ImportedConfig, attr: str) -> dict[str, str]:
    """Return the bare step/dir/enable/endstop pins from one imported stepper."""
    stepper = getattr(imported, attr, {}) or {}
    return {
        key: _bare_pin(stepper.get(key))
        for key in ("step_pin", "dir_pin", "enable_pin", "endstop_pin")
        if _bare_pin(stepper.get(key)) is not None
    }


def identify_board(
    imported: ImportedConfig, catalog: Catalog
) -> tuple[str, int, int] | None:
    """Identify the board whose pins best match the imported config.

    Compares step/dir/enable/endstop pins across X, Y and every Z motor the
    imported config declares. Returns ``(board_id, matches, total_board_pins)``
    for the best-scoring board, or ``None`` when no board has any matching pin.

    A match requires the bare pin (modifiers stripped) to be identical. Boards
    are scored by the number of matching pin types; the winner must match at
    least one pin type on X and one on Y to qualify.
    """

    # ImportedConfig attributes are stepper_x/stepper_y/stepper_z/stepper_z1/...
    role_attrs: list[str] = ["stepper_x", "stepper_y"]
    for z_attr in ("stepper_z", "stepper_z1", "stepper_z2", "stepper_z3"):
        if getattr(imported, z_attr, {}):
            role_attrs.append(z_attr)

    imported_pin_map = {
        attr: _imported_stepper_pins(imported, attr) for attr in role_attrs
    }

    best: tuple[str, int, int] | None = None
    for board_id, board in catalog.boards.items():
        board_pins = board.get("pins") or {}
        matches = 0
        total = 0
        x_ok = y_ok = False
        for attr in role_attrs:
            # Map imported stepper attr to board pin role: stepper_x -> x, stepper_z -> z0.
            board_role = attr.replace("stepper_", "")
            if board_role == "z":
                board_role = "z0"
            board_role_pins = _role_pins(board_pins, board_role)
            imported_role_pins = imported_pin_map[attr]
            total += len(board_role_pins)
            for pin_type, imported_pin in imported_role_pins.items():
                board_pin = board_role_pins.get(pin_type)
                if board_pin is not None and board_pin == imported_pin:
                    matches += 1
            if attr == "stepper_x" and any(
                imported_role_pins.get(k) and board_role_pins.get(k) == imported_role_pins[k]
                for k in imported_role_pins
            ):
                x_ok = True
            if attr == "stepper_y" and any(
                imported_role_pins.get(k) and board_role_pins.get(k) == imported_role_pins[k]
                for k in imported_role_pins
            ):
                y_ok = True
        if not (x_ok and y_ok):
            continue
        if best is None or matches > best[1]:
            best = (board_id, matches, total)
    return best

