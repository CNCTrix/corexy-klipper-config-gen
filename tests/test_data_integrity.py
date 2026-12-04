"""Structural guards for every catalog entry and every board render.

The compatibility page checks what is documented; these tests check the data
itself so a missing pin, an orphan variant or an unrenderable board fails before
a bundle is ever generated.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from corexycfg.model import Catalog, awd_needs_toolhead
from corexycfg.render import render_printer_cfg
from corexycfg.validate import validate_config

ROOT = Path(__file__).resolve().parent.parent
MOTOR_ROLES = ("x", "y", "z0", "z1", "z2", "z3", "e")
AWD_ROLES = ("x1", "y1")


def load(name: str):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


class DataIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.today = "2026-12-03"

    def test_spi_bus_names_are_fully_qualified(self):
        """Klipper marks bare `spi2`-style STM32 bus names deprecated; pin names are not."""

        def buses(blob):
            if isinstance(blob, dict):
                for key, value in blob.items():
                    if key == "spi_bus" and isinstance(value, str):
                        yield value
                    else:
                        yield from buses(value)
            elif isinstance(blob, list):
                for item in blob:
                    yield from buses(item)

        for toolhead_id, toolhead in self.catalog.toolheads.items():
            mcu = (toolhead.get("firmware") or {}).get("mcu") or ""
            if mcu.startswith("STM32"):
                for bus in buses(toolhead):
                    self.assertRegex(bus, r"^spi\d+_[A-Z]", f"{toolhead_id}: {bus}")
        for board_id, board in self.catalog.boards.items():
            options = board.get("firmware_options") or []
            if any((option.get("mcu") or "").startswith("STM32") for option in options):
                for bus in buses(board):
                    self.assertRegex(bus, r"^spi\d+_[A-Z]", f"{board_id}: {bus}")

    def test_every_board_has_the_roles_the_renderer_reads(self):
        for board_id, board in self.catalog.boards.items():
            pins = board["pins"]
            max_z = int(board.get("z_motors_max", 4))
            z_roles = [f"z{index}" for index in range(max_z)]
            self.assertEqual(
                z_roles,
                [role for role in pins if role.startswith("z") and role[1:].isdigit()],
                f"{board_id} has z_motors_max {max_z} but different Z roles",
            )
            required = [role for role in MOTOR_ROLES if not role.startswith("z")] + z_roles
            for role in required:
                self.assertIn(role, pins, f"{board_id} is missing {role}")
            for role in ("x", "y", "z0"):
                self.assertTrue(
                    pins[role].get("endstop_pin"), f"{board_id} {role} has no endstop"
                )
            for role in ("e", "bed"):
                for field in ("heater_pin", "sensor_pin"):
                    self.assertTrue(
                        pins[role].get(field), f"{board_id} {role} has no {field}"
                    )
            for field in ("probe_pin", "fan_pin", "hotend_fan_pin"):
                self.assertTrue(pins.get(field), f"{board_id} has no {field}")

    def test_pins_are_not_reused_except_awd_on_eight_driver_boards(self):
        for board_id, board in self.catalog.boards.items():
            pins = board["pins"]
            seen: dict[tuple[str, str], str] = {}
            for role in MOTOR_ROLES + AWD_ROLES:
                pin = pins.get(role)
                if not pin:
                    continue
                # Shared UART/CS lines are reported as warnings by the validator and
                # can be a deliberate board wiring choice; step lines cannot be shared.
                for field in ("step_pin",):
                    value = pin.get(field)
                    if not value:
                        continue
                    key = (field, value)
                    if key in seen:
                        other = seen[key]
                        shared_awd_socket = (
                            role in AWD_ROLES
                            and other == "e"
                            and awd_needs_toolhead(board)
                        )
                        declared = any(
                            {role, other} == set(socket.get("roles") or [])
                            for socket in board.get("shared_sockets") or []
                        )
                        self.assertTrue(
                            shared_awd_socket or declared,
                            f"{board_id} reuses {field} {value} for {role} and {other}",
                        )
                    else:
                        seen[key] = role

    def test_generic_profiles_are_dimension_driven(self):
        for printer_id in ("custom_flying", "custom_moving"):
            printer = self.catalog.printers[printer_id]
            self.assertTrue(printer["derive_geometry"])
            self.assertTrue(printer["short_label"])
            self.assertEqual(printer["revisions"][0]["id"], "custom")
        for printer_id in ("flying_gantry", "moving_bed"):
            self.assertFalse(self.catalog.printers[printer_id].get("derive_geometry"))

    def test_awd_roles_come_in_pairs(self):
        for board_id, board in self.catalog.boards.items():
            present = [role for role in AWD_ROLES if role in board["pins"]]
            self.assertIn(
                len(present),
                (0, len(AWD_ROLES)),
                f"{board_id} has only {present}",
            )

    def test_variants_reference_a_real_firmware_option(self):
        for board_id, board in self.catalog.boards.items():
            options = {option["id"] for option in board["firmware_options"]}
            self.assertTrue(options, f"{board_id} has no firmware options")
            self.assertTrue(board["variants"], f"{board_id} has no variants")
            for variant in board["variants"]:
                self.assertIn(
                    variant["firmware"],
                    options,
                    f"{board_id} variant {variant['id']} uses unknown firmware",
                )

    def test_reference_files_exist(self):
        datasets = (
            load("boards.json")["boards"],
            load("toolheads.json")["toolheads"],
            load("can_adapters.json")["adapters"],
        )
        for items in datasets:
            for item in items:
                for source in item.get("sources") or []:
                    if source.startswith(("http://", "https://")):
                        continue
                    self.assertTrue(
                        (ROOT / source).exists(),
                        f"{item['id']} cites missing {source}",
                    )

    def test_designs_and_components_record_their_provenance(self):
        for design in load("toolhead_designs.json")["designs"]:
            self.assertTrue(design.get("url"), f"design {design['id']} has no url")
            self.assertTrue(
                design.get("source_list"), f"design {design['id']} has no source_list"
            )
        components = load("toolhead_components.json")
        for key, items in components.items():
            if not isinstance(items, list):
                continue
            for item in items:
                if item["id"] == "none":
                    continue
                self.assertTrue(
                    item.get("source"), f"{key} {item['id']} has no source"
                )

    def test_every_board_homes_z_on_a_physical_switch(self):
        for board_id, board in self.catalog.boards.items():
            limited = int(board.get("z_motors_max", 4)) < 4 or bool(board.get("shared_sockets"))
            for printer in ("flying_gantry", "moving_bed"):
                if limited and printer == "flying_gantry":
                    # A 3-Z board cannot serve a 4-Z flying gantry.
                    continue
                extra = {}
                if limited:
                    extra = {
                        "z_motors": board["z_motors_max"],
                        "toolhead_id": "btt_ebb_sb2209_usb",
                        "connection": "usb",
                    }
                selection = self.catalog.resolve(
                    printer,
                    None,
                    "300",
                    board_id,
                    board["variants"][0]["id"],
                    board["firmware_options"][0]["id"],
                    z_homing="endstop",
                    z_endstop_x="5",
                    z_endstop_y="295",
                    **extra,
                )
                config = render_printer_cfg(selection, self.today)
                report = validate_config(config, selection)
                self.assertEqual(
                    report.errors, [], f"{board_id} on {printer}: {report.errors}"
                )
                z_section = config.split("[stepper_z]")[1].split("[")[0]
                self.assertIn(
                    f"endstop_pin: {board['pins']['z0']['endstop_pin']}",
                    z_section,
                    f"{board_id} on {printer} did not emit its Z endstop",
                )

    def test_every_awd_board_renders_its_extra_motors(self):
        for board_id, board in self.catalog.boards.items():
            if "x1" not in board["pins"]:
                continue
            toolhead = "btt_ebb_sb2209_usb" if awd_needs_toolhead(board) else None
            selection = self.catalog.resolve(
                "flying_gantry",
                None,
                "300",
                board_id,
                board["variants"][0]["id"],
                board["firmware_options"][0]["id"],
                toolhead_id=toolhead,
                xy_drive="awd",
            )
            config = render_printer_cfg(selection, self.today)
            report = validate_config(config, selection)
            self.assertEqual(report.errors, [], f"{board_id}: {report.errors}")
            for role in AWD_ROLES:
                self.assertIn(
                    f"step_pin: {board['pins'][role]['step_pin']}",
                    config,
                    f"{board_id} did not emit {role}",
                )


if __name__ == "__main__":
    unittest.main()
