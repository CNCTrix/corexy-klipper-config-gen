"""Structural validation of generated Klipper configuration text."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from .model import Selection
from .render import SERIAL_PLACEHOLDER, THERMISTOR_PLACEHOLDER

SECTION_RE = re.compile(r"^\[([^\]]+)\]\s*$")

REQUIRED_SECTIONS = {
    "mcu",
    "printer",
    "stepper_x",
    "stepper_y",
    "stepper_z",
    "extruder",
    "heater_bed",
    "fan",
    "safe_z_home",
    "gcode_macro G32",
}


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    required_input: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _coordinate(value: str) -> tuple[float, float] | None:
    try:
        x_text, y_text = value.split(",", 1)
        return float(x_text), float(y_text)
    except (AttributeError, ValueError):
        return None


def _parse_sections(text: str) -> tuple[dict[str, list[tuple[str, str]]], list[str]]:
    sections: dict[str, list[tuple[str, str]]] = {}
    errors: list[str] = []
    current: str | None = None
    last_key: str | None = None
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = SECTION_RE.match(line)
        if match:
            current = match.group(1)
            last_key = None
            if current in sections:
                errors.append(f"line {number}: duplicate section [{current}]")
            else:
                sections[current] = []
            continue
        if current is None:
            errors.append(f"line {number}: key/value outside any section: {line!r}")
            continue
        if ":" in line and not line.startswith(("G0 ", "G1 ", "M")):
            key, value = line.split(":", 1)
            last_key = key.strip()
            sections[current].append((last_key, value.strip().split("#", 1)[0].strip()))
        elif last_key is not None:
            # Continuation of a multi-line value (gantry_corners, points, gcode, ...).
            sections[current].append((last_key, line.split("#", 1)[0].strip()))
        else:
            errors.append(f"line {number}: malformed entry in [{current}]: {line!r}")
    return sections, errors


def validate_config(text: str, selection: Selection | None = None) -> ValidationReport:
    report = ValidationReport()
    sections, errors = _parse_sections(text)
    report.errors.extend(errors)

    missing = REQUIRED_SECTIONS - set(sections)
    # Multi-line values such as gantry_corners are captured as ("gantry_corners", "")
    if selection is not None:
        if selection.toolhead and f"mcu {selection.toolhead_mcu}" not in sections:
            missing.add(f"mcu {selection.toolhead_mcu}")
        if (
            selection.probe
            and selection.probe["section"] != "sensorless"
            and selection.probe["section"] not in sections
        ):
            missing.add(selection.probe["section"])
        leveling_section = (
            "quad_gantry_level"
            if selection.printer["leveling"] == "quad_gantry_level"
            else "z_tilt"
        )
        if leveling_section not in sections:
            missing.add(leveling_section)
    for name in sorted(missing):
        report.errors.append(f"missing required section [{name}]")

    used_pins: dict[str, list[str]] = {}
    for section_name, entries in sections.items():
        for key, value in entries:
            if value == "" and key not in (
                "gantry_corners",
                "points",
                "z_positions",
                "aliases",
            ):
                # Multi-line continuation values render as empty on the key line;
                # accept that only for known multi-line keys.
                if not any(v for k, v in entries if k == key):
                    report.errors.append(f"[{section_name}] {key} has no value")
            if "None" == value or value.lower() == "none":
                report.errors.append(f"[{section_name}] {key} resolved to None")
            if "REPLACE_WITH" in value:
                report.required_input.append(f"[{section_name}] {key}: {value}")
            if (key.endswith("_pin") or key == "pin") and value and "REPLACE" not in value:
                used_pins.setdefault(value, []).append(f"[{section_name}] {key}")

    for pin, owners in sorted(used_pins.items()):
        if len(owners) > 1:
            report.warnings.append(f"pin {pin} is used by multiple entries: {', '.join(owners)}")

    for section_name, entries in sections.items():
        for key, value in entries:
            if key != "endstop_pin" or not value.endswith(":virtual_endstop"):
                continue
            provider = value[: -len(":virtual_endstop")]
            if provider == "probe":
                if not any(
                    name in sections
                    for name in ("probe", "bltouch", "beacon", "cartographer")
                ):
                    report.errors.append(
                        f"[{section_name}] {key} uses probe:z_virtual_endstop but no "
                        "[probe]/[bltouch]/[beacon]/[cartographer] section provides it"
                    )
            elif provider.startswith("tmc") and "_stepper_" in provider:
                driver, _, stepper = provider.partition("_")
                expected = f"{driver} {stepper}"
                if expected not in sections:
                    report.errors.append(
                        f"[{section_name}] {key} uses {value} but section [{expected}] "
                        "is missing"
                    )

    if selection is not None:
        report.warnings.extend(selection.build_warnings or [])
        report.warnings.extend(selection.compat_warnings or [])
        if selection.probe and selection.probe["id"] == "sensorless" and selection.z_homing == "probe":
            report.errors.append(
                "sensorless homing has no Z probe; Z homing must use the physical endstop"
            )
        if selection.probe:
            probe = selection.probe
            if probe.get("serial_placeholder"):
                report.warnings.append(
                    f"{probe['name']} serial/UUID is a placeholder; fill it from your hardware"
                )
            if probe.get("needs_control_pin") and "REPLACE_WITH" in (
                selection.probe_control_pin or ""
            ):
                report.warnings.append("BLTouch control pin is a placeholder")
            if probe.get("id") == "sensorless":
                report.warnings.append(
                    "Sensorless homing requires real diag pins and SGTHRS tuning"
                )
        if selection.xy_homing == "sensorless":
            if "REPLACE_WITH" in selection.xy_diag_x or "REPLACE_WITH" in selection.xy_diag_y:
                report.warnings.append(
                    "XY sensorless homing uses placeholder DIAG pins; supply --xy-diag-x/y"
                )
        if selection.z_homing == "endstop" and selection.probe and selection.probe.get("virtual_endstop"):
            report.warnings.append(
                "Selected probe normally needs Z virtual-endstop homing; verify the physical Z endstop"
            )
        if selection.board["confidence"] != "verified":
            report.warnings.append(
                f"pin data for {selection.board['name']} is "
                f"{selection.board['confidence']}, not verified against an official upstream template"
            )
        if selection.board["id"] == "octopus_pro_v1_0":
            report.warnings.append(
                "Octopus Pro V1.0 MCU variant must be confirmed against the chip marking"
            )
        if selection.printer["id"] == "moving_bed" and selection.bed == "350":
            report.warnings.append("350mm moving-bed CoreXY is an unusual build size")
        if selection.toolhead:
            if selection.toolhead["confidence"] != "verified":
                report.warnings.append(
                    f"toolhead pin data for {selection.toolhead['name']} is "
                    f"{selection.toolhead['confidence']}"
                )
            if selection.connection == "can":
                if selection.board["can"]["native"] is False:
                    report.warnings.append(
                        f"{selection.board['name']} has no native CAN bus; "
                        "a USB-to-CAN adapter is required"
                    )
                elif selection.board["can"]["native"] == "unknown":
                    report.warnings.append(
                        f"CAN support on {selection.board['name']} is undocumented; verify the board"
                    )
        if selection.firmware["id"].startswith("h723_8k"):
            report.warnings.append(
                "M8P V2.0 clock source is not documented in the upstream template; confirm against the board"
            )
        # Bed-size consistency checks.
        x_section = dict(sections.get("stepper_x", []))
        y_section = dict(sections.get("stepper_y", []))
        z_section = dict(sections.get("stepper_z", []))
        expected_x = selection.geometry.get("x_max", selection.geometry["xy_max"])
        expected_y = selection.geometry.get("y_max", selection.geometry["xy_max"])
        expected_z = selection.geometry["z_max"]
        for name, section, expected in (
            ("stepper_x", x_section, expected_x),
            ("stepper_y", y_section, expected_y),
            ("stepper_z", z_section, expected_z),
        ):
            actual = section.get("position_max")
            if actual != expected:
                report.errors.append(
                    f"[{name}] position_max is {actual!r}, expected {expected!r} "
                    f"for a {selection.bed}mm {selection.printer['name']}"
                )

        limit_x = float(expected_x)
        limit_y = float(expected_y)
        for level_name in ("quad_gantry_level", "z_tilt"):
            for key, value in sections.get(level_name, []):
                if key != "points":
                    continue
                point = _coordinate(value)
                if point is None:
                    continue
                x, y = point
                if not (0 <= x <= limit_x and 0 <= y <= limit_y):
                    report.errors.append(
                        f"[{level_name}] point {value} is outside the build area "
                        f"0..{limit_x:g} x 0..{limit_y:g}"
                    )

        safe_home = dict(sections.get("safe_z_home", []))
        home_xy = safe_home.get("home_xy_position")
        if home_xy and "REPLACE" not in home_xy:
            point = _coordinate(home_xy)
            if point is None:
                report.errors.append(
                    f"[safe_z_home] home_xy_position {home_xy!r} is not an X,Y pair"
                )
            else:
                x, y = point
                if not (0 <= x <= limit_x and 0 <= y <= limit_y):
                    report.errors.append(
                        f"[safe_z_home] home_xy_position {home_xy} is outside the "
                        f"build area 0..{limit_x:g} x 0..{limit_y:g}"
                    )

    # Generic placeholder detection that does not depend on exact strings.
    for token, description in (
        (SERIAL_PLACEHOLDER, "MCU serial"),
        (THERMISTOR_PLACEHOLDER, "thermistor type"),
    ):
        if token in text and not any(token in entry for entry in report.required_input):
            report.required_input.append(description)

    return report


def all_errors(reports: Iterable[ValidationReport]) -> list[str]:
    return [error for report in reports for error in report.errors]
