"""Tests for the essential start macros and calibration starters."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from corexycfg.model import Catalog, ConfigError
from corexycfg.render import render_macros_cfg, render_printer_cfg
from corexycfg.validate import validate_config
from generate import write_bundle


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
        macros = render_macros_cfg(selection, self.today)
        report = validate_config(config + ("\n" + macros if macros else ""), selection)
        return selection, config, macros, report

    def test_starters_included_by_default(self):
        selection, config, macros, report = self.render()
        self.assertTrue(selection.starters)
        self.assertIn("[include essential_macros.cfg]", config)
        self.assertNotIn("[gcode_macro PRINT_START]", config)
        for section in ("[gcode_macro PRINT_START]", "[gcode_macro PRINT_END]",
                        "[bed_mesh]", "[input_shaper]"):
            self.assertIn(section, macros)
        self.assertIn("mesh_min: 10,35", macros)
        self.assertIn("mesh_max: 290,290", macros)
        self.assertIn("probe_count: 5,5", macros)
        start = macros.split("[gcode_macro PRINT_START]")[1].split("[gcode_macro PRINT_END]")[0]
        self.assertIn("BED_MESH_CALIBRATE", start)
        self.assertLess(start.index("G28 Z0"), start.index("BED_MESH_CALIBRATE"))
        self.assertIn("variable_soak: 120", start)
        self.assertIn("params.SOAK|default(soak)", start)
        self.assertLess(start.index("M190 S{BED}"), start.index("G4 P{SOAK * 1000}"))
        self.assertLess(start.index("G4 P{SOAK * 1000}"), start.index("G28"))
        self.assertLess(start.index("M190 S{BED}"), start.index("BED_MESH_CALIBRATE"))
        self.assertLess(start.index("BED_MESH_CALIBRATE"), start.index("M109 S{EXTRUDER}"))
        self.assertIn("# [include mainsail.cfg]", macros)
        self.assertIn("Essential start macros", config)
        self.assertEqual(report.errors, [])

    def test_bed_soak_is_settable_at_generation(self):
        _, _, macros, report = self.render(bed_soak="0")
        start = macros.split("[gcode_macro PRINT_START]")[1].split("[gcode_macro PRINT_END]")[0]
        self.assertIn("variable_soak: 0", start)
        self.assertEqual(report.errors, [])

    def test_bed_soak_rejects_non_numbers(self):
        for value in ("ten", "-5", "1.5"):
            with self.assertRaises(ConfigError):
                self.render(bed_soak=value)

    def test_starters_can_be_disabled(self):
        selection, config, macros, report = self.render(starters=False)
        self.assertFalse(selection.starters)
        self.assertEqual(macros, "")
        self.assertNotIn("[include essential_macros.cfg]", config)
        self.assertNotIn("[gcode_macro PRINT_START]", config)
        self.assertNotIn("[gcode_macro PRINT_START]", macros)
        self.assertNotIn("[bed_mesh]", config)
        self.assertNotIn("Essential start macros", config)
        self.assertEqual(report.errors, [])

    def test_starters_use_build_area(self):
        _, _, macros, report = self.render(build_x="420", build_y="400")
        # Mesh bounds stay on the 300 mm bed even when travel limits are larger.
        self.assertIn("mesh_min: 10,35", macros)
        self.assertIn("mesh_max: 290,290", macros)
        self.assertEqual(report.errors, [])

    def test_bundle_writes_the_macros_as_a_separate_file(self):
        selection, _, configured, report = self.render()
        with tempfile.TemporaryDirectory() as tmp:
            write_bundle(selection, Path(tmp), self.today)
            files = sorted(path.name for path in Path(tmp).iterdir())
            printer = (Path(tmp) / "printer.cfg").read_text(encoding="utf-8")
            macros = (Path(tmp) / "essential_macros.cfg").read_text(encoding="utf-8")
        self.assertIn("essential_macros.cfg", files)
        self.assertIn("[include essential_macros.cfg]", printer)
        self.assertNotIn("[gcode_macro PRINT_START]", printer)
        self.assertIn("[gcode_macro PRINT_START]", macros)
        self.assertEqual(configured, render_macros_cfg(selection, self.today))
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
