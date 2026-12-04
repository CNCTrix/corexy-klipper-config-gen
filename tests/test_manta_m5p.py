"""The Manta M5P: five driver sockets, three Z motors and a toolhead extruder."""

from __future__ import annotations

import unittest

from corexycfg.model import Catalog, ConfigError
from corexycfg.render import render_printer_cfg
from corexycfg.validate import validate_config


class MantaM5PTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def resolve(self, **kwargs):
        return self.catalog.resolve(
            "moving_bed",
            None,
            "300",
            "manta_m5p",
            "default",
            "g0b1_8mhz",
            **kwargs,
        )

    def test_three_z_motors_with_a_toolhead_drives_three_z(self):
        selection = self.resolve(
            z_motors=3,
            toolhead_id="btt_ebb_sb2209_usb",
            connection="usb",
        )
        config = render_printer_cfg(selection)
        self.assertIn("[stepper_z2]", config)
        self.assertIn("step_pin: PC6", config)  # Z socket
        self.assertIn("step_pin: PB12", config)  # E0 socket
        self.assertIn("step_pin: PB0", config)  # E1 socket, only once
        self.assertEqual(config.count("step_pin: PB0"), 1)
        report = validate_config(config, selection)
        self.assertEqual(report.errors, [])

    def test_two_z_motors_keep_the_extruder_on_the_board(self):
        selection = self.resolve(z_motors=2)
        config = render_printer_cfg(selection)
        self.assertIn("[stepper_z1]", config)
        self.assertIn("step_pin: PB12", config)  # Z1 on E0
        self.assertIn("step_pin: PB0", config)  # extruder on E1
        self.assertNotIn("[stepper_z2]", config)
        report = validate_config(config, selection)
        self.assertEqual(report.errors, [])

    def test_three_z_without_a_toolhead_is_refused(self):
        with self.assertRaises(ConfigError) as caught:
            self.resolve(z_motors=3)
        self.assertIn("shares its socket with the extruder", str(caught.exception))

    def test_four_z_motors_are_refused_with_a_hint(self):
        with self.assertRaises(ConfigError) as caught:
            self.resolve(z_motors=4)
        message = str(caught.exception)
        self.assertIn("3 Z driver", message)
        self.assertIn("--z-motors 3", message)

    def test_pins_match_the_klipper_reference(self):
        board = self.catalog.boards["manta_m5p"]
        self.assertEqual(board["pins"]["x"]["step_pin"], "PC8")
        self.assertEqual(board["pins"]["bed"]["heater_pin"], "PA5")
        self.assertEqual(board["can"]["native"], True)


if __name__ == "__main__":
    unittest.main()
