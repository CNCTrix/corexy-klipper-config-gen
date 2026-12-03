"""Every pin a toolhead board uses must match the board's own reference config."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLHEADS = ROOT / "data" / "toolheads.json"

EXTRUDER_KEYS = ("step_pin", "dir_pin", "enable_pin", "heater_pin", "sensor_pin")


def identity(value: str | None) -> str | None:
    """The pin as Klipper resolves it: no MCU prefix, no invert/pullup marker."""
    if value is None:
        return None
    value = value.strip()
    if ":" in value:
        value = value.split(":", 1)[1]
    return value.strip().lstrip("^!").strip() or None


def sections(text: str) -> list[tuple[str, dict[str, str]]]:
    """Section name and key/values in file order; comments are dropped."""
    found: list[tuple[str, dict[str, str]]] = []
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
            values[key.strip()] = value.strip()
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


if __name__ == "__main__":
    unittest.main()
