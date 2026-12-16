"""Tests for config-import ingest (corexycfg/ingest.py)."""

from __future__ import annotations

import unittest
from pathlib import Path

from corexycfg.model import Catalog
from corexycfg.ingest import (
    parse_config,
    identify_board,
    board_match_summary,
    geometry_hints,
    probe_hints,
    ImportedConfig,
)

ROOT = Path(__file__).resolve().parent.parent


class ParseConfigTests(unittest.TestCase):
    def test_parses_a_reference_config(self):
        imported = parse_config(ROOT / "reference" / "flying-gantry-octopus.cfg")
        self.assertIsInstance(imported, ImportedConfig)
        self.assertEqual(imported.path, str(ROOT / "reference" / "flying-gantry-octopus.cfg"))
        self.assertIn("stepper_x", imported.sections)
        self.assertIn("stepper_y", imported.sections)
        self.assertIn("stepper_z", imported.sections)
        self.assertIn("quad_gantry_level", imported.sections)
        self.assertIn("mcu", imported.sections)
        self.assertEqual(imported.stepper_x["step_pin"], "PF13")
        self.assertEqual(imported.stepper_y["step_pin"], "PG0")

    def test_parse_errors_recorded(self):
        imported = parse_config(ROOT / "reference" / "flying-gantry-octopus.cfg")
        # The reference config parses cleanly with the lenient reader.
        self.assertEqual(imported.parse_errors, [])


class IdentifyBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def test_identifies_octopus_v1_1(self):
        imported = parse_config(ROOT / "reference" / "flying-gantry-octopus.cfg")
        match = identify_board(imported, self.catalog)
        self.assertIsNotNone(match)
        board_id, matches, total = match
        self.assertEqual(board_id, "octopus_v1_1")
        self.assertGreater(matches, 0)
        self.assertGreaterEqual(total, matches)

    def test_unknown_board_returns_none(self):
        # An imported config with pins that match no board.
        imported = ImportedConfig(path="none.cfg")
        imported.stepper_x = {"step_pin": "NONEXISTENT_PIN", "dir_pin": "ALSO_NONE"}
        imported.stepper_y = {"step_pin": "ANOTHER_NONE", "dir_pin": "YET_NONE"}
        self.assertIsNone(identify_board(imported, self.catalog))

    def test_board_match_summary(self):
        imported = parse_config(ROOT / "reference" / "flying-gantry-octopus.cfg")
        summary = board_match_summary(imported, self.catalog)
        self.assertIn("octopus_v1_1", summary)
        self.assertIn("BigTreeTech Octopus V1.1", summary)


class GeometryHintsTests(unittest.TestCase):
    def test_bed_size_from_position_max(self):
        imported = parse_config(ROOT / "reference" / "klipper-octopus-v1.1.cfg")
        hints = geometry_hints(imported)
        self.assertEqual(hints.get("bed_mm"), (200.0, 200.0))

    def test_no_geometry_when_position_max_missing(self):
        imported = ImportedConfig(path="none.cfg")
        imported.stepper_x = {"step_pin": "PF13"}
        imported.stepper_y = {"step_pin": "PG0"}
        self.assertEqual(geometry_hints(imported), {})

    def test_qgl_geometry_from_quad_gantry_level(self):
        imported = ImportedConfig(path="none.cfg")
        imported.quad_gantry_level = {
            "gantry_corners": "-50,-10;250,260",
            "points": "60,30;60,260;190,260;190,30",
        }
        hints = geometry_hints(imported)
        self.assertEqual(hints["gantry_corners"], ["-50,-10;250,260"])
        self.assertEqual(hints["level_points"], ["60,30", "60,260", "190,260", "190,30"])

    def test_z_tilt_geometry(self):
        imported = ImportedConfig(path="none.cfg")
        imported.z_tilt = {"z_positions": "-66,11;125,261;316,11"}
        hints = geometry_hints(imported)
        self.assertEqual(hints["z_positions"], ["-66,11", "125,261", "316,11"])


class ProbeHintsTests(unittest.TestCase):
    def test_bltouch_with_physical_z_endstop(self):
        imported = ImportedConfig(path="none.cfg")
        imported.bltouch = {"sensor_pin": "PC5", "control_pin": "PD4"}
        imported.stepper_z = {"endstop_pin": "PG10"}
        imported.stepper_x = {"endstop_pin": "PG6"}
        imported.stepper_y = {"endstop_pin": "PG9"}
        hints = probe_hints(imported)
        self.assertEqual(hints["probe_id"], "bltouch")
        self.assertEqual(hints["probe_pin"], "PC5")
        self.assertEqual(hints["probe_control_pin"], "PD4")
        self.assertEqual(hints["z_homing"], "endstop")
        self.assertEqual(hints["xy_homing"], "endstop")

    def test_probe_with_safe_z_home(self):
        imported = ImportedConfig(path="none.cfg")
        imported.probe = {"pin": "PB7"}
        imported.safe_z_home = {"home_xy_position": "150,150"}
        hints = probe_hints(imported)
        self.assertEqual(hints["probe_id"], "inductive")
        self.assertEqual(hints["probe_pin"], "PB7")
        self.assertEqual(hints["z_homing"], "probe")
        self.assertEqual(hints["z_endstop_x"], "150")
        self.assertEqual(hints["z_endstop_y"], "150")

    def test_no_probe_hints_when_absent(self):
        imported = ImportedConfig(path="none.cfg")
        self.assertEqual(probe_hints(imported), {})


if __name__ == "__main__":
    unittest.main()
