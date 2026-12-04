"""A moving-bed printer can use 2 or 3 Z motors, which decides the driver budget."""

from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path

import generate
from corexycfg.model import Catalog, ConfigError
from corexycfg.render import render_firmware_md, render_macros_cfg, render_printer_cfg


class ZMotorCountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.base = cls.catalog.boards["spider"]

    def four_driver_board(self) -> dict:
        """X, Y, Z0 and Z1 only: what a 2 Z-motor bed needs with a toolhead board."""

        board = copy.deepcopy(self.base)
        board["id"] = "four_driver"
        board["name"] = "4-driver test board"
        for role in ("z2", "z3", "e"):
            board["pins"].pop(role, None)
        self.catalog.boards["four_driver"] = board
        return board

    def resolve(self, printer: str = "moving_bed", board: str = "four_driver", **kwargs):
        return self.catalog.resolve(printer, None, "300", board, None, None, **kwargs)

    def test_four_driver_board_runs_a_two_z_bed_with_a_toolhead(self):
        self.four_driver_board()
        selection = self.resolve(z_motors=2, toolhead_id="btt_ebb36_gen2", connection="usb")
        config = render_printer_cfg(selection, "2026-12-03")
        macros = render_macros_cfg(selection, "2026-12-03")
        self.assertEqual(selection.z_motors, 2)
        self.assertIn("[stepper_z1]", config)
        self.assertNotIn("[stepper_z2]", config)
        # Both motors sit centre-left and centre-right at mid-depth, not front/back.
        self.assertIn("-66,150", config)
        self.assertIn("366,150", config)
        self.assertNotIn("150,352", config)
        self.assertIn("30,150", config)
        self.assertIn("270,150", config)
        self.assertNotIn("150,245", config)
        # Bed leveling stays: Z tilt first, then a full mesh in PRINT_START.
        self.assertIn("[bed_mesh]", macros)
        self.assertIn("BED_MESH_CALIBRATE", macros)
        self.assertLess(macros.index("Z_TILT_ADJUST"), macros.index("BED_MESH_CALIBRATE"))
        self.assertIn("2 Z motors", render_firmware_md(selection))

    def test_without_a_toolhead_the_four_driver_board_needs_its_own_e_driver(self):
        self.four_driver_board()
        with self.assertRaises(ConfigError) as caught:
            self.resolve(z_motors=2)
        self.assertIn("extruder driver", str(caught.exception))

    def test_three_z_on_the_four_driver_board_is_rejected(self):
        self.four_driver_board()
        with self.assertRaises(ConfigError) as caught:
            self.resolve(z_motors=3, toolhead_id="btt_ebb36_gen2", connection="usb")
        self.assertIn("2 Z driver", str(caught.exception))

    def test_default_moving_bed_still_uses_three_z(self):
        selection = self.resolve(board="spider")
        config = render_printer_cfg(selection, "2026-12-03")
        self.assertEqual(selection.z_motors, 3)
        self.assertIn("[stepper_z2]", config)

    def test_flying_gantry_needs_all_four_z_motors(self):
        with self.assertRaises(ConfigError) as caught:
            self.resolve(printer="flying_gantry", board="spider", z_motors=2)
        self.assertIn("4 Z motors", str(caught.exception))

    def test_only_two_three_or_four_z_motors_are_valid_on_the_moving_bed(self):
        for count in (1, 5):
            with self.assertRaises(ConfigError):
                self.resolve(board="spider", z_motors=count)

    def test_manifest_records_and_restores_the_z_motor_count(self):
        self.four_driver_board()
        selection = self.resolve(z_motors=2, toolhead_id="btt_ebb36_gen2", connection="usb")
        with tempfile.TemporaryDirectory() as tmp:
            manifest = generate.write_bundle(selection, Path(tmp), "2026-12-03")
            restored = generate.selection_from_manifest(self.catalog, manifest)
        self.assertEqual(manifest["selection"]["z_motors"], 2)
        self.assertEqual(restored.z_motors, 2)


if __name__ == "__main__":
    unittest.main()
