"""Tests for selectable probe/sensor types."""

from __future__ import annotations

import unittest

from generate import build_parser, resolve_args
from corexycfg.model import Catalog, ConfigError
from corexycfg.render import (
    render_firmware_md,
    render_macros_cfg,
    render_printer_cfg,
    render_verify_md,
)
from corexycfg.validate import validate_config


class ProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.today = "2026-11-28"

    def select(self, probe=None, **overrides):
        args = build_parser().parse_args([
            "--printer", "flying_gantry", "--bed", "300",
            "--board", "octopus_v1_1",
            "--toolhead", "mellow_sb2040_v1_v2", "--connection", "can",
        ])
        if probe:
            args.probe = probe
        for key in ("probe_pin", "probe_control_pin", "probe_x_offset", "probe_y_offset"):
            if key in overrides:
                setattr(args, key, overrides[key])
        return resolve_args(self.catalog, args)

    def test_catalog_has_all_probe_types(self):
        options = self.catalog.probe_options()
        self.assertEqual(set(options), {
            "inductive", "klicky", "tap", "bltouch",
            "beacon", "cartographer", "none", "sensorless",
        })

    def test_all_probe_types_render(self):
        for probe in self.catalog.probe_options():
            selection = self.select(probe)
            config = render_printer_cfg(selection, self.today)
            report = validate_config(config, selection)
            self.assertEqual(report.errors, [], f"{probe}: {report.errors}")

    def test_inductive_and_klicky_and_tap(self):
        for probe in ("inductive", "klicky", "tap"):
            config = render_printer_cfg(self.select(probe), self.today)
            self.assertIn("[probe]", config)
            self.assertIn("pin: ^toolhead:gpio25", config)

    def test_bltouch_pins(self):
        selection = self.select("bltouch")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("[bltouch]", config)
        self.assertIn("sensor_pin: ^toolhead:gpio29", config)
        self.assertIn("control_pin: toolhead:gpio28", config)
        self.assertIn("endstop_pin: probe:z_virtual_endstop", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_beacon_serial(self):
        selection = self.select("beacon")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("[beacon]", config)
        self.assertIn("serial: /dev/serial/by-id/REPLACE_WITH_YOUR_BEACON_ID", config)
        self.assertIn("endstop_pin: probe:z_virtual_endstop", config)
        self.assertEqual(config.count("homing_retract_dist: 0"), 1)

    def test_cartographer_mcu(self):
        selection = self.select("cartographer")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("[mcu cartographer]", config)
        self.assertIn("[cartographer]", config)
        self.assertIn("mcu: cartographer", config)
        self.assertIn("endstop_pin: probe:z_virtual_endstop", config)

    def test_sensorless_has_no_z_probe(self):
        selection = self.select("sensorless")
        self.assertEqual(selection.z_homing, "endstop")
        config = render_printer_cfg(selection, self.today)
        macros = render_macros_cfg(selection, self.today)
        self.assertIn("No Z probe is fitted", config)
        self.assertNotIn("[probe]", config)
        self.assertNotIn("probe:z_virtual_endstop", config)
        z_section = config.split("[stepper_z]")[1].split("[")[0]
        self.assertIn("endstop_pin: PG10", z_section)
        self.assertNotIn("\n[bed_mesh]\n", macros)
        self.assertNotIn("BED_MESH_CALIBRATE", macros)
        self.assertIn("\n[safe_z_home]\n", config)
        self.assertEqual(validate_config(config + "\n" + macros, selection).errors, [])

    def test_no_probe_option(self):
        selection = self.select("none")
        self.assertEqual(selection.z_homing, "endstop")
        self.assertEqual(selection.xy_homing, "endstop")
        config = render_printer_cfg(selection, self.today)
        macros = render_macros_cfg(selection, self.today)
        self.assertIn("No Z probe is fitted", config)
        self.assertNotIn("[probe]", config)
        self.assertNotIn("\n[bed_mesh]\n", macros)
        self.assertNotIn("[gcode_macro HOME_SEQ]", config)
        self.assertIn("\n[safe_z_home]\n", config)
        self.assertEqual(validate_config(config + "\n" + macros, selection).errors, [])
        verify = render_verify_md(selection)
        self.assertIn("No Z probe fitted", verify)

    def test_overrides(self):
        selection = self.select(
            "inductive", probe_pin="^PB7", probe_x_offset="-26.1", probe_y_offset="-15.3"
        )
        config = render_printer_cfg(selection, self.today)
        self.assertIn("pin: ^toolhead:PB7", config)
        self.assertIn("x_offset: -26.1", config)
        self.assertIn("y_offset: -15.3", config)

    def test_invalid_probe(self):
        with self.assertRaises(ConfigError):
            self.select("not_a_probe")

    def test_notes_mention_probe(self):
        selection = self.select("beacon")
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertIn("Beacon eddy-current probe", firmware)
        self.assertIn("docs.beacon3d.com", firmware)
        self.assertIn("Probe type is Beacon", verify)


if __name__ == "__main__":
    unittest.main()
