"""Mechanical toolhead design and component tests."""

from __future__ import annotations

import unittest

from generate import build_parser, resolve_args
from corexycfg.model import Catalog, ConfigError
from corexycfg.render import render_firmware_md, render_printer_cfg, render_verify_md
from corexycfg.validate import validate_config


class ToolheadDesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.today = "2026-11-28"

    def select(self, design=None, board="octopus_v1_1", toolhead="btt_ebb36_42_can_v1_2", connection="can", **overrides):
        args = build_parser().parse_args(
            [
                "--printer", "flying_gantry",
                "--bed", "300",
                "--board", board,
                "--toolhead", toolhead,
                "--connection", connection,
            ]
        )
        if design:
            args.toolhead_design = design
        for key in ("extruder", "hotend", "motor", "fans", "hotend_fan", "rgb"):
            if key in overrides:
                setattr(args, key, overrides[key])
        return resolve_args(self.catalog, args)

    def test_catalog_covers_curated_designs(self):
        designs = self.catalog.design_options()
        self.assertGreaterEqual(len(designs), 45)
        for expected in ("a4t", "a5t", "dragon_burner", "stealthburner", "xol", "afterburner"):
            self.assertIn(expected, designs)
        for kind in ("extruders", "hotends", "motors", "fans", "rgb"):
            self.assertTrue(self.catalog.component_options(kind))

    def test_stealthburner_defaults(self):
        selection = self.select(
            "stealthburner", toolhead="mellow_sb2040_v1_v2"
        )
        config = render_printer_cfg(selection, self.today)
        self.assertIn("Toolhead design: Stealthburner by Voron Design", config)
        self.assertIn("gear_ratio: 50:10", config)
        self.assertIn("rotation_distance: 22.6789511", config)
        self.assertIn("sensor_type: ATC Semitec 104GT-2", config)
        # The hotend is rated to 350 °C but its 104GT-2 stops at 300 °C, so the
        # config carries the sensor limit and a warning explains the reduction.
        self.assertIn("max_temp: 300", config)
        self.assertTrue(
            any("104GT-2 thermistor is limited to 300" in warning for warning in (selection.compat_warnings or [])),
            selection.compat_warnings,
        )
        self.assertIn("chain_count: 3", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_clockwork1_override(self):
        selection = self.select("afterburner", extruder="clockwork1")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("gear_ratio: 50:17", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_default_motor_is_nema14_pancake(self):
        selection = self.select("stealthburner")
        config = render_printer_cfg(selection, self.today)
        self.assertEqual(selection.motor["id"], "nema14_pancake_20")
        self.assertIn("NEMA 14 pancake", selection.motor["name"])
        self.assertIn("full_steps_per_rotation: 200", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_ldo_36sth20_is_1_8_degrees(self):
        selection = self.select("stealthburner", motor="ldo_36sth20")
        config = render_printer_cfg(selection, self.today)
        self.assertEqual(selection.motor["full_steps_per_rotation"], "200")
        self.assertIn("full_steps_per_rotation: 200", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_lgx_uses_bondtech_klipper_and_current_values(self):
        selection = self.select(None, extruder="lgx")
        config = render_printer_cfg(selection, self.today)
        self.assertEqual(selection.extruder["run_current"], "0.6")
        self.assertIn("rotation_distance: 55", config)
        self.assertIn("gear_ratio: 44:14, 37:17", config)
        self.assertIn("run_current: 0.6", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_orbiter2_bakes_the_gearbox_into_rotation_distance(self):
        selection = self.select(None, extruder="orbiter2")
        config = render_printer_cfg(selection, self.today)
        self.assertEqual(selection.extruder["run_current"], "0.85")
        self.assertIn("rotation_distance: 4.637", config)
        self.assertIn("gear_ratio: 1:1", config)
        self.assertIn("run_current: 0.8", config)  # capped by the selected motor
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_lgx_lite_uses_bondtech_klipper_and_current_values(self):
        selection = self.select(None, extruder="lgx_lite")
        config = render_printer_cfg(selection, self.today)
        self.assertEqual(selection.extruder["run_current"], "0.6")
        self.assertIn("rotation_distance: 55", config)
        self.assertIn("gear_ratio: 44:10, 37:17", config)
        self.assertIn("run_current: 0.6", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_motor_override(self):
        selection = self.select("stealthburner", motor="nema17_0_9")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("full_steps_per_rotation: 400", config)
        self.assertIn("run_current: 0.8", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_hotend_fan_defaults_from_the_design(self):
        selection = self.select("stealthburner")
        config = render_printer_cfg(selection, self.today)
        self.assertEqual(selection.hotend_fan["id"], "hotend_4010")
        self.assertIn("# Hotend fan: 4010 fan", config)
        self.assertIn("hotend fan=4010 fan", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_hotend_fan_override_warns(self):
        selection = self.select("stealthburner", hotend_fan="hotend_3010")
        config = render_printer_cfg(selection, self.today)
        self.assertEqual(selection.hotend_fan["id"], "hotend_3010")
        self.assertIn("# Hotend fan: 3010 fan", config)
        self.assertTrue(any("hotend fan" in w for w in selection.compat_warnings))
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_dual_fans_and_no_rgb(self):
        selection = self.select("a4t", fans="dual_4010", rgb="none")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("Second part-cooling fan (Dual 4010 blower)", config)
        self.assertNotIn("[neopixel sb_leds]", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_invalid_ids(self):
        with self.assertRaises(ConfigError):
            self.select("not_a_design")
        with self.assertRaises(ConfigError):
            self.select("stealthburner", extruder="not_an_extruder")

    def test_credits_in_notes(self):
        selection = self.select("dragon_burner")
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertIn("Dragon Burner v8", firmware)
        self.assertIn("https://github.com/chirpy2605/voron/tree/main/V0/Dragon_Burner", firmware)
        self.assertIn("Awesome-Toolheads", firmware)
        self.assertIn("Toolhead design matches", verify)

    def test_all_designs_render(self):
        checked = 0
        for design_id in self.catalog.design_options():
            selection = self.select(design_id)
            config = render_printer_cfg(selection, self.today)
            report = validate_config(config, selection)
            self.assertEqual(report.errors, [], f"errors for {design_id}: {report.errors}")
            checked += 1
        self.assertEqual(checked, len(self.catalog.design_options()))


if __name__ == "__main__":
    unittest.main()
