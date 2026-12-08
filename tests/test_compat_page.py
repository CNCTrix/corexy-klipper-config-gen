"""Keep docs/HARDWARE.md in step with data/*.json."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_compat


class CompatPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.boards = build_compat.load("boards.json")["boards"]
        cls.toolheads = build_compat.load("toolheads.json")["toolheads"]
        cls.adapters = build_compat.load("can_adapters.json")["adapters"]
        cls.printers = build_compat.load("printers.json")["printers"]
        cls.probes = build_compat.load("probes.json")["probes"]
        cls.designs = build_compat.load("toolhead_designs.json")["designs"]
        cls.components = build_compat.load("toolhead_components.json")
        cls.thermistors = build_compat.load("thermistors.json")["thermistors"]

    def test_page_matches_the_data(self):
        self.assertTrue(build_compat.TARGET.exists(), "docs/HARDWARE.md is missing")
        current = build_compat.TARGET.read_text(encoding="utf-8")
        self.assertEqual(
            current,
            build_compat.build(),
            "run python tools/build_compat.py after changing data/*.json",
        )

    def test_check_mode_accepts_the_committed_page(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build_compat.main(["--check"]), 0)

    def test_check_mode_fails_when_the_page_is_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            stale = Path(tmp) / "HARDWARE.md"
            stale.write_text("stale\n", encoding="utf-8")
            original = build_compat.TARGET
            build_compat.TARGET = stale
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(build_compat.main(["--check"]), 1)
            finally:
                build_compat.TARGET = original

    def test_readme_credit_table_matches_the_catalog(self):
        text = build_compat.README.read_text(encoding="utf-8")
        self.assertEqual(
            build_compat.render_readme(text),
            text,
            "run python tools/build_compat.py after changing data/toolhead_designs.json",
        )

    def test_readme_credit_table_lists_every_design(self):
        text = build_compat.README.read_text(encoding="utf-8")
        for design in self.designs:
            self.assertIn(
                f"| {build_compat.escape(design['name'])} |",
                text,
                f"{design['id']} is missing from the README credit table",
            )

    def test_check_mode_fails_when_the_readme_table_is_stale(self):
        original = build_compat.README
        with tempfile.TemporaryDirectory() as tmp:
            stale = Path(tmp) / "README.md"
            stale.write_text(
                f"{build_compat.CREDITS_BEGIN}\n| Design |\n{build_compat.CREDITS_END}\n",
                encoding="utf-8",
            )
            build_compat.README = stale
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(build_compat.main(["--check"]), 1)
            finally:
                build_compat.README = original

    def test_every_option_is_listed(self):
        text = build_compat.build()
        for item in [*self.boards, *self.toolheads, *self.adapters, *self.printers, *self.probes, *self.designs]:
            self.assertIn(f"`{item['id']}`", text, f"{item['id']} is missing from the page")
        for key in ("extruders", "hotends", "motors", "fans", "hotend_fans", "rgb"):
            for component in self.components[key]:
                self.assertIn(f"`{component['id']}`", text, f"{component['id']} is missing")
        for thermistor in self.thermistors:
            self.assertIn(
                f"`{thermistor['id']}`", text, f"{thermistor['id']} is missing"
            )

    def test_firmware_choices_are_listed(self):
        text = build_compat.build()
        for board in self.boards:
            for option in board.get("firmware_options") or []:
                self.assertIn(
                    f"`{board['id']}`) `{option['id']}`",
                    text,
                    f"{board['id']} {option['id']} is missing",
                )
                for field in ("mcu", "bootloader", "clock"):
                    if option.get(field):
                        self.assertIn(str(option[field]), text)
        for toolhead in self.toolheads:
            firmware = toolhead.get("firmware") or {}
            if firmware.get("mcu"):
                self.assertIn(firmware["mcu"], text)

    def test_bed_output_ratings_are_listed(self):
        text = build_compat.build()
        documented = [
            board
            for board in self.boards
            if (board.get("supply") or {}).get("bed_output_amps")
        ]
        self.assertTrue(documented, "no board records a BED output rating")
        for board in documented:
            amps = board["supply"]["bed_output_amps"]
            self.assertIn(
                f"{amps * 24:g} W", text, f"{board['id']} BED rating is missing"
            )

    def test_every_section_is_present(self):
        text = build_compat.build()
        for heading in (
            "## Printers",
            "## Mainboards",
            "## Mainboard firmware",
            "## Toolhead boards",
            "## Toolhead board firmware",
            "## Compatibility matrix",
            "## USB-to-CAN adapters",
            "## Probes and Z homing",
            "## Toolhead designs",
            "## Mechanical components",
            "### Extruders",
            "### Hotends",
            "### Motors",
            "### Part-cooling fans",
            "### Hotend fans",
            "### RGB",
        ):
            self.assertIn(heading, text)

    def test_probes_show_section_pins_and_offsets(self):
        text = build_compat.build()
        for probe in self.probes:
            self.assertIn(probe["name"], text)
            self.assertIn(f"`{probe['section']}`", text)
        self.assertIn("PROBE_CALIBRATE", text)
        self.assertIn("sensorless", text)

    def test_design_options_are_listed(self):
        text = build_compat.build()
        for design in self.designs:
            for key in ("extruder_options", "hotend_options"):
                for option in design.get(key) or []:
                    self.assertIn(f"`{option}`", text, f"{design['id']} {option} is missing")

    def test_printer_geometry_is_listed(self):
        text = build_compat.build()
        for printer in self.printers:
            self.assertIn(printer["kinematics"], text)
            self.assertIn(printer["leveling"], text)
            for size in printer["sizes"]:
                self.assertIn(f"{size} x {size}", text)

    def test_awd_support_follows_the_pin_roles(self):
        text = build_compat.build()
        self.assertIn("| Mainboard | Native CAN | USB-to-CAN adapter | AWD |", text)
        direct = next(
            board
            for board in self.boards
            if "x1" in board["pins"] and not build_compat.awd_needs_toolhead(board)
        )
        with_toolhead = next(
            board
            for board in self.boards
            if "x1" in board["pins"] and build_compat.awd_needs_toolhead(board)
        )
        without = next(board for board in self.boards if "x1" not in board["pins"])
        self.assertEqual(build_compat.awd_label(direct), "direct")
        self.assertEqual(
            build_compat.awd_label(with_toolhead), "toolhead board required"
        )
        self.assertEqual(build_compat.awd_label(without), "—")
        for board, label in (
            (direct, "direct"),
            (with_toolhead, "toolhead board required"),
            (without, "—"),
        ):
            row = next(
                line
                for line in text.splitlines()
                if line.startswith(f"| {build_compat.board_name(board)} |")
            )
            cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
            self.assertEqual(cells[3], label, row)
            self.assertEqual(
                cells[4], build_compat.bed_output_label(board), row
            )
            self.assertNotEqual(cells[5], "—", "the board row links its first source")

    def test_motor_vendors_and_their_lineups_are_listed(self):
        text = build_compat.build()
        for name in (
            "LDO Motors", "MOONS'", "Bondtech", "E3D", "BIGTREETECH",
            "Bambu Lab", "Prusa Research", "Creality", "Artillery",
            "STEPPERONLINE", "Micro Swiss", "Phaetus", "SIBOOR",
        ):
            self.assertIn(name, text)
        self.assertIn("42STH48-2504", text)
        self.assertIn("published rated current", text)

    def test_the_weekly_source_check_date_is_shown(self):
        text = build_compat.build()
        self.assertIn("Source links last checked", text)
        status = build_compat.source_status()
        if status:
            self.assertIn(status["checked"], text)

    def test_new_eight_driver_boards_are_listed_with_their_can_support(self):
        text = build_compat.build()
        expected = {
            "monster8_v2_0": True,
            "mellow_super8": "unknown",
            "mellow_super8_pro": True,
            "spider_v3_0": True,
        }
        for board_id, native in expected.items():
            board = next(board for board in self.boards if board["id"] == board_id)
            self.assertIn(f"`{board_id}`", text, board_id)
            self.assertEqual(build_compat.can_state(board), native, board_id)
            expected_awd = (
                "toolhead board required"
                if "x1" in board["pins"]
                else "—"
            )
            self.assertEqual(build_compat.awd_label(board), expected_awd, board_id)

    def test_new_nine_and_ten_driver_boards_are_direct_awd(self):
        text = build_compat.build()
        for board_id in ("mellow_flyboard_407zg", "spider_king"):
            board = next(board for board in self.boards if board["id"] == board_id)
            self.assertEqual(build_compat.awd_label(board), "direct", board_id)
            self.assertIn(f"`{board_id}`", text, board_id)
        spider_king = next(board for board in self.boards if board["id"] == "spider_king")
        self.assertIs(build_compat.can_state(spider_king), True)

    def test_can_marking_follows_native_can_support(self):
        native = next(board for board in self.boards if build_compat.can_state(board) is True)
        without = next(board for board in self.boards if build_compat.can_state(board) is False)
        can_only = next(t for t in self.toolheads if t["connections"] == ["can"])
        usb_only = next(t for t in self.toolheads if t["connections"] == ["usb"])
        self.assertEqual(build_compat.matrix_cell(native, can_only), "CAN")
        self.assertEqual(build_compat.matrix_cell(without, can_only), "CAN*")
        self.assertEqual(build_compat.matrix_cell(without, usb_only), "USB")
        self.assertIn("required", build_compat.adapter_label(without))
        self.assertEqual(build_compat.adapter_label(native), "not needed")


if __name__ == "__main__":
    unittest.main()
