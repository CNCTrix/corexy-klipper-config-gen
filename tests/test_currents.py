"""Driver current sanity: warn before a board or toolhead exceeds its driver."""

from __future__ import annotations

import unittest

from corexycfg.model import Catalog, TMC_RUN_CURRENT_LIMIT, driver_current_warning


class DriverCurrentTests(unittest.TestCase):
    def test_a_current_inside_the_rating_is_quiet(self):
        driver = {"type": "tmc2209", "run_current": {"xy": "0.8", "z": "0.8", "e": "0.5"}}
        self.assertIsNone(driver_current_warning(driver, "xy", "board XY"))
        # 80% of 1.4 A is 1.12 A, so 1.0 A still passes.
        self.assertIsNone(
            driver_current_warning({"type": "tmc2209", "run_current": {"xy": "1.0"}}, "xy", "board XY")
        )

    def test_a_current_above_eighty_percent_warns(self):
        driver = {"type": "tmc2209", "run_current": {"xy": "1.3"}}
        warning = driver_current_warning(driver, "xy", "board XY")
        self.assertIsNotNone(warning)
        self.assertIn("1.3 A", warning)
        self.assertIn("1.4 A", warning)
        self.assertIn("80%", warning)

    def test_a_toolhead_driver_uses_its_single_value(self):
        toolhead = {"type": "tmc2209", "run_current": "1.2"}
        self.assertIsNotNone(driver_current_warning(toolhead, None, "toolhead extruder"))
        self.assertIsNone(driver_current_warning({"type": "tmc2209", "run_current": "0.65"}, None, "ok"))

    def test_5160_has_more_headroom(self):
        self.assertIsNone(
            driver_current_warning({"type": "tmc5160", "run_current": {"xy": "2.0"}}, "xy", "board XY")
        )
        self.assertIsNotNone(
            driver_current_warning({"type": "tmc5160", "run_current": {"xy": "2.5"}}, "xy", "board XY")
        )

    def test_unknown_driver_or_value_is_ignored(self):
        self.assertIsNone(driver_current_warning({"type": "a4988", "run_current": {"xy": "2"}}, "xy", "x"))
        self.assertIsNone(driver_current_warning({"type": "tmc2209"}, "xy", "x"))
        self.assertIsNone(
            driver_current_warning({"type": "tmc2209", "run_current": {"xy": "REPLACE"}}, "xy", "x")
        )

    def test_the_catalog_boards_stay_under_their_limits(self):
        catalog = Catalog()
        for board_id, board in catalog.boards.items():
            for role in ("xy", "z", "e"):
                with self.subTest(board=board_id, role=role):
                    self.assertIsNone(
                        driver_current_warning(board["driver"], role, board_id)
                    )

    def test_a_normal_build_carries_no_current_warning(self):
        catalog = Catalog()
        selection = catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None
        )
        self.assertFalse(
            [w for w in selection.compat_warnings if "run_current" in w],
            selection.compat_warnings,
        )
        self.assertIn("tmc2209", TMC_RUN_CURRENT_LIMIT)


if __name__ == "__main__":
    unittest.main()
