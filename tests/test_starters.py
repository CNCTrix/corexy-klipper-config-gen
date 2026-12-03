"""Tests for starter macros/calibration sections and the host setup guide."""

from __future__ import annotations

import unittest
from pathlib import Path

from corexycfg.model import Catalog, ConfigError
from corexycfg.render import render_printer_cfg
from corexycfg.validate import validate_config


class StarterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.today = "2026-11-28"

    def render(self, starters=True, **kwargs):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", "default",
            "f446_12mhz", starters=starters, **kwargs
        )
        config = render_printer_cfg(selection, self.today)
        return selection, config, validate_config(config, selection)

    def test_starters_included_by_default(self):
        selection, config, report = self.render()
        self.assertTrue(selection.starters)
        for section in ("[gcode_macro PRINT_START]", "[gcode_macro PRINT_END]",
                        "[bed_mesh]", "[input_shaper]"):
            self.assertIn(section, config)
        self.assertIn("mesh_min: 10,35", config)
        self.assertIn("mesh_max: 290,290", config)
        self.assertIn("probe_count: 5,5", config)
        start = config.split("[gcode_macro PRINT_START]")[1].split("[gcode_macro PRINT_END]")[0]
        self.assertIn("BED_MESH_CALIBRATE", start)
        self.assertLess(start.index("G28 Z0"), start.index("BED_MESH_CALIBRATE"))
        self.assertIn("variable_soak: 120", start)
        self.assertIn("params.SOAK|default(soak)", start)
        self.assertLess(start.index("M190 S{BED}"), start.index("G4 P{SOAK * 1000}"))
        self.assertLess(start.index("G4 P{SOAK * 1000}"), start.index("G28"))
        self.assertLess(start.index("M190 S{BED}"), start.index("BED_MESH_CALIBRATE"))
        self.assertLess(start.index("BED_MESH_CALIBRATE"), start.index("M109 S{EXTRUDER}"))
        self.assertIn("# [include mainsail.cfg]", config)
        self.assertIn("Starter PRINT_START/PRINT_END", config)
        self.assertEqual(report.errors, [])

    def test_bed_soak_is_settable_at_generation(self):
        _, config, report = self.render(bed_soak="0")
        start = config.split("[gcode_macro PRINT_START]")[1].split("[gcode_macro PRINT_END]")[0]
        self.assertIn("variable_soak: 0", start)
        self.assertEqual(report.errors, [])

    def test_bed_soak_rejects_non_numbers(self):
        for value in ("ten", "-5", "1.5"):
            with self.assertRaises(ConfigError):
                self.render(bed_soak=value)

    def test_starters_can_be_disabled(self):
        selection, config, report = self.render(starters=False)
        self.assertFalse(selection.starters)
        self.assertNotIn("[gcode_macro PRINT_START]", config)
        self.assertNotIn("[bed_mesh]", config)
        self.assertNotIn("Starter PRINT_START/PRINT_END", config)
        self.assertEqual(report.errors, [])

    def test_starters_use_build_area(self):
        _, config, report = self.render(build_x="420", build_y="400")
        # Mesh bounds stay on the 300 mm bed even when travel limits are larger.
        self.assertIn("mesh_min: 10,35", config)
        self.assertIn("mesh_max: 290,290", config)
        self.assertEqual(report.errors, [])

    def test_host_guide_and_credits_exist(self):
        root = Path(__file__).resolve().parent.parent
        self.assertTrue((root / "docs" / "HOST_SETUP.md").exists())
        readme = (root / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/HOST_SETUP.md", readme)
        self.assertIn("## Full source and credit index", readme)
        self.assertIn("## Toolhead design credits", readme)


if __name__ == "__main__":
    unittest.main()
