"""Tests for the expanded brand toolhead catalog.

Run with: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import unittest

from generate import build_parser, resolve_args
from corexycfg.model import Catalog
from corexycfg.render import render_printer_cfg
from corexycfg.validate import validate_config


NEW_TOOLHEADS = {
    "mellow_sht36_v1": ["can", "usb"],
    "fysetc_h36_combo_v2": ["can", "usb"],
    "fysetc_h42_combo": ["can", "usb"],
    "ldo_nitehawk_sb_v2": ["usb"],
}


class BrandToolheadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.today = "2026-11-28"

    def select(self, toolhead, connection):
        args = build_parser().parse_args(
            [
                "--printer", "flying_gantry",
                "--bed", "300",
                "--board", "octopus_v1_1",
                "--toolhead", toolhead,
                "--connection", connection,
            ]
        )
        return resolve_args(self.catalog, args)

    def render(self, toolhead, connection):
        selection = self.select(toolhead, connection)
        config = render_printer_cfg(selection, self.today)
        report = validate_config(config, selection)
        return config, report

    def test_new_toolheads_are_in_the_catalog(self):
        ids = set(self.catalog.toolhead_options())
        for toolhead_id in NEW_TOOLHEADS:
            self.assertIn(toolhead_id, ids)
            entry = self.catalog.toolheads[toolhead_id]
            self.assertEqual(entry["connections"], NEW_TOOLHEADS[toolhead_id])
            self.assertTrue(entry["sources"])
            self.assertIn(entry["confidence"], {"verified", "derived"})

    def test_each_new_toolhead_renders_with_each_connection(self):
        for toolhead_id, connections in NEW_TOOLHEADS.items():
            for connection in connections:
                with self.subTest(toolhead=toolhead_id, connection=connection):
                    config, report = self.render(toolhead_id, connection)
                    self.assertEqual(report.errors, [], f"{toolhead_id}: {report.errors}")
                    if connection == "can":
                        self.assertIn(
                            "canbus_uuid: REPLACE_WITH_YOUR_TOOLHEAD_CAN_UUID", config
                        )
                    else:
                        self.assertIn(
                            "serial: /dev/serial/by-id/REPLACE_WITH_YOUR_TOOLHEAD_ID",
                            config,
                        )

    def test_mellow_sht36_v1_pins(self):
        config, report = self.render("mellow_sht36_v1", "can")
        self.assertIn("step_pin: toolhead:PB4", config)
        self.assertIn("heater_pin: toolhead:PA8", config)
        self.assertIn("uart_pin: toolhead:PB5", config)
        self.assertIn("pin: ^toolhead:PC15", config)
        self.assertIn("pin: toolhead:PB11", config)
        self.assertEqual(report.errors, [])

    def test_fysetc_h36_combo_v2_pins(self):
        config, report = self.render("fysetc_h36_combo_v2", "can")
        self.assertIn("step_pin: toolhead:PB9", config)
        self.assertIn("heater_pin: toolhead:PB13", config)
        self.assertIn("uart_pin: toolhead:PB6", config)
        self.assertIn("pin: toolhead:PB12", config)
        self.assertIn("pin: toolhead:PB2", config)
        self.assertIn("cs_pin: toolhead:PA4", config)
        self.assertIn("spi_software_mosi_pin: toolhead:PA7", config)
        self.assertEqual(report.errors, [])

    def test_fysetc_h42_combo_pins(self):
        config, report = self.render("fysetc_h42_combo", "usb")
        self.assertIn("step_pin: toolhead:PB4", config)
        self.assertIn("dir_pin: !toolhead:PB3", config)
        self.assertIn("heater_pin: toolhead:PC15", config)
        self.assertIn("uart_pin: toolhead:PA10", config)
        self.assertIn("cs_pin: toolhead:PA0", config)
        self.assertEqual(report.errors, [])

    def test_ldo_nitehawk_sb_v2_pins(self):
        config, report = self.render("ldo_nitehawk_sb_v2", "usb")
        self.assertIn("step_pin: toolhead:PB8", config)
        self.assertIn("heater_pin: toolhead:PA7", config)
        self.assertIn("uart_pin: toolhead:PB7", config)
        self.assertIn("pin: toolhead:PA15", config)
        self.assertIn("pin: toolhead:PD0", config)
        self.assertIn("cs_pin: toolhead:PB10", config)
        self.assertIn("# [toolhead] endstop alternative for X: endstop_pin: toolhead:PB0", config)
        self.assertEqual(report.errors, [])


if __name__ == "__main__":
    unittest.main()
