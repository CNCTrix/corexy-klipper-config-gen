"""AWD (four XY motors) and the four-motor moving bed."""

from __future__ import annotations

import unittest

from corexycfg.model import Catalog, ConfigError
from corexycfg.render import render_printer_cfg

BOARD = "mellow_flyboard_407zg"


def entries(block: str) -> list[str]:
    return [
        line.strip()
        for line in block.splitlines()
        if line.strip() and line.strip()[0].isdigit() or line.strip().startswith("-")
    ]


class AwdTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def resolve(self, printer="flying_gantry", board=BOARD, **kwargs):
        return self.catalog.resolve(printer, None, "300", board, None, None, **kwargs)

    def test_awd_uses_generic_cartesian_with_four_xy_steppers(self):
        config = render_printer_cfg(self.resolve(xy_drive="awd"), "2026-12-03")
        self.assertIn("kinematics: generic_cartesian", config)
        for stepper in ("a0", "a1", "b0", "b1"):
            self.assertIn(f"[stepper {stepper}]", config)
        self.assertIn("carriages: carriage_x-carriage_y", config)
        self.assertIn("carriages: carriage_x+carriage_y", config)
        self.assertNotIn("[stepper_x]", config)
        for axis in ("x", "y", "z"):
            self.assertIn(f"[carriage carriage_{axis}]", config)
        self.assertIn("[quad_gantry_level]", config)

    def test_awd_drivers_use_both_extra_xy_slots(self):
        config = render_printer_cfg(self.resolve(xy_drive="awd"), "2026-12-03")
        for stepper in ("a0", "a1", "b0", "b1"):
            self.assertIn(f"[tmc2209 stepper {stepper}]", config)
        self.assertIn("run_current: 0.8", config)

    def test_awd_needs_a_board_with_extra_xy_slots(self):
        with self.assertRaises(ConfigError) as caught:
            self.resolve(board="leviathan_v1_2", xy_drive="awd")
        self.assertIn("four XY drivers", str(caught.exception))

    def test_eight_driver_board_needs_a_toolhead_for_awd(self):
        with self.assertRaises(ConfigError) as caught:
            self.resolve(board="octopus_v1_1", xy_drive="awd")
        self.assertIn("toolhead board", str(caught.exception))

    def test_eight_driver_board_puts_awd_in_the_e_sockets(self):
        selection = self.resolve(
            board="spider",
            xy_drive="awd",
            toolhead_id="btt_ebb_sb2209_usb",
            connection="usb",
        )
        config = render_printer_cfg(selection, "2026-12-03")
        self.assertIn("[stepper a1]", config)
        self.assertIn("[stepper b1]", config)
        self.assertIn("step_pin: PD5", config)  # E0 socket moves the second X
        self.assertIn("step_pin: PE1", config)  # spare socket moves the second Y
        self.assertNotIn("[tmc2209 stepper e]", config)
        # The board's probe stays on the mainboard; only toolhead pins are prefixed.
        self.assertIn("pin: ^PA3", config)
        self.assertNotIn("toolhead:PA3", config)

    def test_ten_driver_board_keeps_the_onboard_extruder(self):
        selection = self.resolve(board="octopus_max_ez", xy_drive="awd")
        config = render_printer_cfg(selection, "2026-12-03")
        self.assertIn("step_pin: PA10", config)  # Motor-8 drives the second X
        self.assertIn("step_pin: PA8", config)  # Motor-9 drives the second Y
        # The extruder stays on the mainboard's own driver.
        self.assertIn("[tmc2209 extruder]", config)
        self.assertIn("uart_pin: PG10", config)

    def test_awd_rejects_sensorless_homing(self):
        with self.assertRaises(ConfigError) as caught:
            self.resolve(xy_drive="awd", xy_homing="sensorless")
        self.assertIn("wired X and Y endstops", str(caught.exception))

    def test_ab_remains_the_default(self):
        config = render_printer_cfg(self.resolve(), "2026-12-03")
        self.assertIn("kinematics: corexy", config)
        self.assertIn("[stepper_x]", config)
        self.assertNotIn("[carriage carriage_x]", config)

    def test_four_z_motors_on_the_moving_bed_get_four_corners(self):
        config = render_printer_cfg(self.resolve("moving_bed", "spider", z_motors=4), "2026-12-03")
        block = config.split("[z_tilt]")[1].split("speed:")[0]
        positions, points = block.split("points:")
        self.assertEqual(entries(positions), ["-66,11", "366,11", "-66,352", "366,352"])
        self.assertEqual(entries(points), ["30,5", "270,5", "30,245", "270,245"])

    def test_matrix_gives_awd_bundles_their_own_directory(self):
        from generate import matrix_selections

        selections = list(matrix_selections(self.catalog))
        slugs = [selection.slug for selection in selections]
        self.assertEqual(len(slugs), len(set(slugs)), "duplicate matrix bundle")
        self.assertTrue(any(selection.xy_drive == "awd" for selection in selections))
        # Eight-driver boards only reach AWD with the extruder on a toolhead.
        self.assertTrue(
            any(
                selection.xy_drive == "awd"
                and selection.board["id"] == "octopus_v1_1"
                and selection.toolhead
                for selection in selections
            )
        )
        self.assertTrue(
            any(
                selection.xy_drive == "awd"
                and selection.board["id"] == "octopus_max_ez"
                and not selection.toolhead
                for selection in selections
            )
        )

    def test_nine_driver_board_exposes_all_slots(self):
        board = self.catalog.boards[BOARD]
        drivers = [role for role in board["pins"] if role[:1] in "xyze"]
        self.assertEqual(len(drivers), 9)
        self.assertIn("x1", board["pins"])
        self.assertIn("y1", board["pins"])


if __name__ == "__main__":
    unittest.main()
