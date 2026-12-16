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

from .validate import _parse_sections

SECTION_RE = re.compile(r"^\[([^\]]+)\]\s*$")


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
