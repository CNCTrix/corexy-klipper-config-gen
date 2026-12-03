"""Tests for XY sensorless and probe-based Z homing."""

from __future__ import annotations

import unittest

from generate import build_parser, resolve_args
from corexycfg.render import render_firmware_md, render_printer_cfg, render_verify_md
from corexycfg.validate import validate_config


class HomingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from corexycfg.model import Catalog
        cls.catalog = Catalog()
        cls.today = "2026-11-28"

    def select(self, **overrides):
        args = build_parser().parse_args([
            "--printer", "flying_gantry", "--bed", "300", "--board", "octopus_v1_1",
        ])
        for key, value in overrides.items():
            setattr(args, key, value)
        return resolve_args(self.catalog, args)

    def render(self, **overrides):
        selection = self.select(**overrides)
        config = render_printer_cfg(selection, self.today)
        return selection, config, validate_config(config, selection)

    def test_z_homes_with_probe_by_default(self):
        selection, config, report = self.render()
        self.assertEqual(selection.z_homing, "probe")
        self.assertIn("Homing: XY=endstop | Z=probe", config)
        z_section = config.split("[stepper_z]")[1].split("[")[0]
        self.assertIn("endstop_pin: probe:z_virtual_endstop", z_section)
        self.assertNotIn("position_endstop:", z_section)
        self.assertEqual(report.errors, [])

    def test_z_endstop_option(self):
        selection, config, report = self.render(z_homing="endstop")
        self.assertEqual(selection.z_homing, "endstop")
        z_section = config.split("[stepper_z]")[1].split("[")[0]
        self.assertIn("endstop_pin: PG10", z_section)
        self.assertIn("position_endstop: -0.5", z_section)
        self.assertIn("[safe_z_home] omitted", config)
        self.assertNotIn("\n[safe_z_home]\n", config)
        self.assertEqual(report.errors, [])

    def test_physical_z_endstop_omits_safe_z_home(self):
        selection, config, report = self.render(probe="none")
        self.assertEqual(selection.z_homing, "endstop")
        self.assertEqual(selection.xy_homing, "endstop")
        self.assertNotIn("\n[safe_z_home]\n", config)
        self.assertIn("[safe_z_home] omitted", config)
        self.assertEqual(render_verify_md(selection).count("safe_z_home"), 1)
        self.assertEqual(report.errors, [])

    def test_sensorless_xy(self):
        selection, config, report = self.render(xy_homing="sensorless")
        self.assertEqual(selection.xy_homing, "sensorless")
        x_section = config.split("[stepper_x]")[1].split("[")[0]
        self.assertIn("endstop_pin: tmc2209_stepper_x:virtual_endstop", x_section)
        self.assertIn("homing_retract_dist: 0", x_section)
        self.assertIn("diag_pin: ^REPLACE_WITH_X_DIAG_PIN", config)
        self.assertIn("driver_SGTHRS: 255", config)
        self.assertIn("[gcode_macro HOME_SEQ]", config)
        self.assertIn("    HOME_SEQ\n", config.split("[gcode_macro G32]")[1].split("[")[0])
        self.assertTrue(any("placeholder DIAG pins" in w for w in report.warnings))
        self.assertEqual(report.errors, [])

    def test_sensorless_diag_overrides(self):
        _, config, report = self.render(
            xy_homing="sensorless", xy_diag_x="^PC1", xy_diag_y="^PC2"
        )
        self.assertIn("diag_pin: ^PC1", config)
        self.assertIn("diag_pin: ^PC2", config)
        self.assertFalse(any("placeholder DIAG pins" in w for w in report.warnings))
        self.assertEqual(report.errors, [])

    def test_sensorless_tmc5160(self):
        _, config, report = self.render(
            board="kraken", firmware="h723z6_25mhz", xy_homing="sensorless"
        )
        self.assertIn("diag1_pin: ^REPLACE_WITH_X_DIAG_PIN", config)
        self.assertIn("driver_SGT: -64", config)
        self.assertIn("tmc5160_stepper_x:virtual_endstop", config)
        self.assertEqual(report.errors, [])

    def test_safe_z_home_defaults_to_bed_center(self):
        _, config, report = self.render()
        safe = config.split("\n[safe_z_home]\n")[1].split("\n[")[0]
        self.assertIn("home_xy_position: 150,150", safe)
        self.assertNotIn("-10,-10", config)
        self.assertEqual(report.errors, [])

    def test_leviathan_sensorless_virtual_endstops(self):
        selection, config, report = self.render(
            board="leviathan_v1_2", xy_homing="sensorless"
        )
        self.assertEqual(selection.z_homing, "probe")
        x_section = config.split("[stepper_x]")[1].split("[")[0]
        y_section = config.split("[stepper_y]")[1].split("[")[0]
        self.assertIn("endstop_pin: tmc5160_stepper_x:virtual_endstop", x_section)
        self.assertIn("endstop_pin: tmc5160_stepper_y:virtual_endstop", y_section)
        self.assertIn("[tmc5160 stepper_x]", config)
        self.assertIn("[tmc5160 stepper_y]", config)
        self.assertNotIn("tmc2209_stepper_x:virtual_endstop", config)
        self.assertEqual(report.errors, [])

    def test_notes_include_homing(self):
        selection, _, _ = self.render(xy_homing="sensorless")
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertIn("Sensorless homing", firmware)
        self.assertIn("XY sensorless homing", verify)


if __name__ == "__main__":
    unittest.main()
