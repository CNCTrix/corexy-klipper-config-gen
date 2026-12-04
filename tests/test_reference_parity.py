"""Every pin a toolhead board uses must match the board's own reference config."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLHEADS = ROOT / "data" / "toolheads.json"
BOARDS = ROOT / "data" / "boards.json"

EXTRUDER_KEYS = ("step_pin", "dir_pin", "enable_pin", "heater_pin", "sensor_pin")


PIN_LIKE = re.compile(r"[!^~]?(?:[Pp][A-Ha-h]\d{1,2}|[Gg][Pp][Ii][Oo]\d{1,2})")


def identity(value: str | None) -> str | None:
    """The pin as Klipper resolves it: no MCU prefix, no invert/pullup marker."""
    if value is None:
        return None
    value = value.strip()
    if ":" in value:
        value = value.split(":", 1)[1]
    return value.strip().lstrip("^!").strip() or None


ALIAS_RE = re.compile(r"([A-Za-z][A-Za-z0-9_]*)=([A-Za-z]{1,3}\d{1,3})")


def aliases(text: str) -> dict[str, str]:
    """``[board_pins]`` aliases such as EXP1_1=PE8 or X_STEP=PE2."""
    return {name: pin for name, pin in ALIAS_RE.findall(text)}


def resolve_aliases(value: str | None, table: dict[str, str]) -> str | None:
    if value is None:
        return None
    lead = ""
    rest = value.strip()
    while rest and rest[0] in "!^~":
        lead += rest[0]
        rest = rest[1:]
    return lead + table.get(rest, rest) if rest else value


def sections(text: str) -> list[tuple[str, dict[str, str]]]:
    """Section name and key/values in file order; comments are dropped."""
    found: list[tuple[str, dict[str, str]]] = []
    table = aliases(text)
    name = None
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            if name is not None:
                found.append((name, values))
            name = line[1:-1].strip().split()[0]
            values = {}
        elif name is not None and ":" in line:
            key, _, value = line.partition(":")
            values[key.strip()] = resolve_aliases(value.strip(), table)
    if name is not None:
        found.append((name, values))
    return found


def reference_sections(toolhead: dict) -> list[tuple[str, dict[str, str]]]:
    found = []
    for source in toolhead.get("sources") or []:
        if not (source.startswith("reference/") and source.endswith(".cfg")):
            continue
        path = ROOT / source
        if path.is_file():
            found.extend(sections(path.read_text(encoding="utf-8", errors="replace")))
    return found


def section_pins(sections_found, prefix: str, key: str = "pin") -> set[str]:
    return {
        pin
        for name, values in sections_found
        if name == prefix or name.startswith(prefix + " ")
        for pin in [identity(values.get(key))]
        if pin
    }


class ReferenceParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.toolheads = json.loads(TOOLHEADS.read_text(encoding="utf-8"))["toolheads"]

    def test_every_toolhead_has_a_usable_reference_config(self):
        covered = [t for t in self.toolheads if reference_sections(t)]
        self.assertGreaterEqual(
            len(covered),
            15,
            "reference configs must stay available; the parity check is blind without them",
        )

    def test_pins_match_the_reference_configs(self):
        mismatches = []
        for toolhead in self.toolheads:
            found = reference_sections(toolhead)
            if not found:
                continue
            pins = toolhead.get("pins") or {}
            extruder = pins.get("extruder") or {}
            extruder_sections = [v for name, v in found if name == "extruder"]

            def check(label, expected: set[str], actual: str | None):
                expected = {pin for pin in expected if PIN_LIKE.fullmatch(pin)}
                if not expected:
                    return
                if identity(actual) not in expected:
                    mismatches.append(
                        f"{toolhead['id']}: {label} is {actual!r}, "
                        f"reference says {'/'.join(sorted(expected))}"
                    )

            for key in EXTRUDER_KEYS:
                check(
                    f"extruder.{key}",
                    {identity(v.get(key)) for v in extruder_sections} - {None},
                    extruder.get(key),
                )
            check(
                "extruder.driver_pin",
                {
                    identity(values.get(key))
                    for name, values in found
                    if name.startswith("tmc")
                    for key in ("uart_pin", "cs_pin")
                }
                - {None},
                extruder.get("driver_pin"),
            )
            check("fan_pin", section_pins(found, "fan"), pins.get("fan_pin"))
            check(
                "hotend_fan_pin",
                section_pins(found, "heater_fan"),
                pins.get("hotend_fan_pin"),
            )
            check(
                "neopixel_pin", section_pins(found, "neopixel"), pins.get("neopixel_pin")
            )
            check("probe_pin", section_pins(found, "probe"), pins.get("probe_pin"))
            for axis in ("x", "y"):
                check(
                    f"endstop_{axis}",
                    {
                        identity(v.get("endstop_pin"))
                        for name, v in found
                        if name == f"stepper_{axis}"
                    }
                    - {None},
                    pins.get(f"endstop_{axis}"),
                )

        self.assertEqual(
            mismatches,
            [],
            "toolhead pins disagree with their reference configs:\n  "
            + "\n  ".join(mismatches),
        )


# Data pins that intentionally differ from the reference config's wiring choice.
WIRING_VARIANTS = {
    ("octopus_pro_v1_0", "bed.heater_pin"): "SSR on HE1 (PA3) per the docs wiring; reference uses BED_OUT (PA1)",
    ("kraken", "bed.heater_pin"): "bed on PF7; reference uses the BED_OUT alternative (PF5)",
    ("spider_king", "probe_pin"): "onboard probe input PA0; reference uses the Klicky input PF13",
    ("spider_v3_0", "bed.sensor_pin"): "v3.0 uses the 2.2 thermistor PB0; reference is 1.0/1.1",
    ("spider_v3_0", "fan_pin"): "v3.0 uses the 2.2 fans; reference is 1.0/1.1",
    ("spider", "hotend_fan_pin"): "hotend fan on FAN1 (PB1); the Voron template uses FAN2 (PB2)",
    ("manta_m5p", "e.step_pin"): "extruder on E1 because E0 drives Z1 on a 2-Z build",
    ("manta_m5p", "e.dir_pin"): "extruder on E1 because E0 drives Z1 on a 2-Z build",
    ("manta_m5p", "e.enable_pin"): "extruder on E1 because E0 drives Z1 on a 2-Z build",
}


class MainboardReferenceParityTests(unittest.TestCase):
    """The same check for mainboards: their data must agree with Klipper's cfgs."""

    @classmethod
    def setUpClass(cls):
        cls.boards = json.loads(BOARDS.read_text(encoding="utf-8"))["boards"]

    def test_every_board_has_a_usable_reference_config(self):
        covered = [b for b in self.boards if reference_sections(b)]
        self.assertGreaterEqual(
            len(covered),
            15,
            "board reference configs must stay available; parity is blind without them",
        )

    def test_board_pins_match_the_reference_configs(self):
        mismatches = []

        for board in self.boards:
            found = reference_sections(board)
            if not found:
                continue
            pins = board.get("pins") or {}

            def check(label, expected: set[str], actual: str | None):
                if (board["id"], label) in WIRING_VARIANTS:
                    return
                expected = {pin for pin in expected if PIN_LIKE.fullmatch(pin)}
                if not expected:
                    return
                if identity(actual) not in expected:
                    mismatches.append(
                        f"{board['id']}: {label} is {actual!r}, "
                        f"reference says {'/'.join(sorted(expected))}"
                    )

            for role, section in (
                ("x", "stepper_x"),
                ("y", "stepper_y"),
                ("z0", "stepper_z"),
                ("z1", "stepper_z1"),
                ("z2", "stepper_z2"),
                ("z3", "stepper_z3"),
            ):
                motor = pins.get(role) or {}
                if not motor:
                    continue
                section_values = [v for name, v in found if name == section]
                for key in ("step_pin", "dir_pin", "enable_pin"):
                    check(
                        f"{role}.{key}",
                        {identity(v.get(key)) for v in section_values} - {None},
                        motor.get(key),
                    )

            extruder = pins.get("e") or {}
            for key in ("step_pin", "dir_pin", "enable_pin"):
                check(
                    f"e.{key}",
                    {
                        identity(v.get(key))
                        for name, v in found
                        if name in ("extruder", "extruder1")
                    }
                    - {None},
                    extruder.get(key),
                )

            bed = pins.get("bed") or {}
            check(
                "bed.heater_pin",
                section_pins(found, "heater_bed", "heater_pin"),
                bed.get("heater_pin"),
            )
            check(
                "bed.sensor_pin",
                section_pins(found, "heater_bed", "sensor_pin"),
                bed.get("sensor_pin"),
            )
            check("probe_pin", section_pins(found, "probe"), pins.get("probe_pin"))
            check("fan_pin", section_pins(found, "fan"), pins.get("fan_pin"))
            check(
                "hotend_fan_pin",
                {
                    identity(v.get("pin"))
                    for name, v in found
                    if name.startswith("heater_fan")
                }
                - {None},
                pins.get("hotend_fan_pin"),
            )
            check(
                "controller_fan_pin",
                {
                    identity(v.get("pin"))
                    for name, v in found
                    if name.startswith("controller_fan")
                }
                - {None},
                pins.get("controller_fan_pin"),
            )
            check(
                "caselight_pin",
                {
                    identity(v.get("pin"))
                    for name, v in found
                    if name.startswith("output_pin")
                }
                - {None},
                pins.get("caselight_pin"),
            )

        self.assertEqual(
            mismatches,
            [],
            "mainboard pins disagree with their reference configs:\n  "
            + "\n  ".join(mismatches),
        )


if __name__ == "__main__":
    unittest.main()
