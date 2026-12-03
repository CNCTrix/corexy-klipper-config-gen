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
            self.resolve(board="spider", xy_drive="awd")
        self.assertIn("four XY drivers", str(caught.exception))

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

    def test_nine_driver_board_exposes_all_slots(self):
        board = self.catalog.boards[BOARD]
        drivers = [role for role in board["pins"] if role[:1] in "xyze"]
        self.assertEqual(len(drivers), 9)
        self.assertIn("x1", board["pins"])
        self.assertIn("y1", board["pins"])


if __name__ == "__main__":
    unittest.main()
