"""Tests for XY sensorless and probe-based Z homing."""

from __future__ import annotations

import unittest

from corexycfg.model import ConfigError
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
        safe = config.split("\n[safe_z_home]\n")[1].split("\n[")[0]
        self.assertIn("home_xy_position: 150,150", safe)
        self.assertIn("bed centre by default", config)
        self.assertNotIn("[safe_z_home] omitted", config)
        self.assertEqual(report.errors, [])

    def test_physical_z_endstop_homes_xy_before_z(self):
        _, config, report = self.render(probe="sensorless", xy_homing="sensorless")
        seq = config.split("[gcode_macro HOME_SEQ]")[1].split("\n[")[0]
        self.assertLess(seq.index("G28 Y0"), seq.index("G28 Z0"))
        self.assertLess(seq.index("G28 X0"), seq.index("G28 Z0"))
        self.assertIn("\n[safe_z_home]\n", config)
        self.assertEqual(report.errors, [])

    def test_probe_homing_also_homes_z_last(self):
        _, config, report = self.render(xy_homing="sensorless")
        seq = config.split("[gcode_macro HOME_SEQ]")[1].split("\n[")[0]
        self.assertLess(seq.index("G28 Y0"), seq.index("G28 Z0"))
        self.assertLess(seq.index("G28 X0"), seq.index("G28 Z0"))
        self.assertEqual(report.errors, [])

    def test_probe_homing_reaches_bed_center_before_z(self):
        _, config, report = self.render(xy_homing="sensorless")
        seq = config.split("[gcode_macro HOME_SEQ]")[1].split("\n[")[0]
        self.assertLess(seq.index("G0 X150 Y150 F6000"), seq.index("G28 Z0"))
        self.assertEqual(report.errors, [])

    def test_qgl_runs_between_homing_and_final_z(self):
        _, config, report = self.render(xy_homing="sensorless")
        g32 = config.split("[gcode_macro G32]")[1].split("\n[gcode_macro")[0]
        self.assertLess(g32.index("HOME_SEQ"), g32.index("QUAD_GANTRY_LEVEL"))
        self.assertLess(g32.index("QUAD_GANTRY_LEVEL"), g32.index("G28 Z0"))
        self.assertLess(g32.index("G28 Z0"), g32.index("G0 X"))
        self.assertEqual(report.errors, [])

    def test_z_tilt_runs_between_homing_and_final_z(self):
        _, config, report = self.render(printer="moving_bed")
        g32 = config.split("[gcode_macro G32]")[1].split("\n[gcode_macro")[0]
        self.assertLess(g32.index("G28"), g32.index("Z_TILT_ADJUST"))
        self.assertLess(g32.index("Z_TILT_ADJUST"), g32.index("G28 Z0"))
        self.assertEqual(report.errors, [])

    def test_physical_switch_rehomes_xy_for_the_final_z_home(self):
        _, config, report = self.render(printer="moving_bed", probe="none")
        g32 = config.split("[gcode_macro G32]")[1].split("\n[gcode_macro")[0]
        self.assertIn("    G28\n", g32)
        self.assertLess(g32.index("G28\n"), g32.index("Z_TILT_ADJUST"))
        self.assertLess(g32.index("Z_TILT_ADJUST"), g32.index("G28 Z0"))
        safe = config.split("\n[safe_z_home]\n")[1].split("\n[")[0]
        self.assertIn("home_xy_position: 150,150", safe)
        self.assertEqual(report.errors, [])

    def test_z_switch_coordinates_emit_safe_z_home(self):
        _, config, report = self.render(
            z_homing="endstop", z_endstop_x="5", z_endstop_y="295"
        )
        safe = config.split("\n[safe_z_home]\n")[1].split("\n[")[0]
        self.assertIn("home_xy_position: 5,295", safe)
        self.assertNotIn("[safe_z_home] omitted", config)
        g32 = config.split("[gcode_macro G32]")[1].split("\n[gcode_macro")[0]
        self.assertIn("    G28 Z0\n", g32)
        self.assertEqual(report.errors, [])

    def test_z_switch_coordinates_need_both_axes(self):
        with self.assertRaises(ConfigError):
            self.select(z_homing="endstop", z_endstop_x="5")

    def test_z_switch_coordinates_outside_bed_are_errors(self):
        _, _, report = self.render(
            z_homing="endstop", z_endstop_x="5", z_endstop_y="400"
        )
        self.assertTrue(any("outside the bed" in error for error in report.errors))

    def test_z_switch_coordinates_are_ignored_with_probe_homing(self):
        selection, config, report = self.render(z_endstop_x="5", z_endstop_y="295")
        self.assertIsNone(selection.z_switch_xy)
        self.assertTrue(any("ignored" in warning for warning in selection.compat_warnings))
        self.assertEqual(report.errors, [])

    def test_physical_z_endstop_defaults_to_bed_centre(self):
        selection, config, report = self.render(probe="none")
        self.assertEqual(selection.z_homing, "endstop")
        self.assertEqual(selection.xy_homing, "endstop")
        self.assertIsNone(selection.z_switch_xy)
        safe = config.split("\n[safe_z_home]\n")[1].split("\n[")[0]
        self.assertIn("home_xy_position: 150,150", safe)
        self.assertIn("Physical Z endstop: bed centre by default", safe)
        self.assertNotIn("[safe_z_home] omitted", config)
        self.assertGreaterEqual(render_verify_md(selection).count("safe_z_home"), 1)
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
