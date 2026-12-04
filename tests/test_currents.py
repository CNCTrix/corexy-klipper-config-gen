"""Driver current sanity: warn before a board or toolhead exceeds its driver."""

from __future__ import annotations

import unittest

from corexycfg.model import (
    Catalog,
    ConfigError,
    TMC_RUN_CURRENT_LIMIT,
    driver_current_warning,
    motor_current_warning,
)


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

    def test_a_motor_above_its_continuous_rating_warns(self):
        motor = {"id": "m", "name": "Test motor", "rated_current": "0.75"}
        self.assertIsNone(motor_current_warning(motor, None, None, "0.6"))
        warning = motor_current_warning(motor, None, None, "0.8")
        self.assertIsNotNone(warning)
        self.assertIn("0.8 A", warning)
        self.assertIn("0.75 A", warning)

    def test_a_motor_falls_back_to_the_driver_current(self):
        motor = {"id": "m", "name": "Test motor", "rated_current": "0.75"}
        driver = {"type": "tmc2209", "run_current": {"e": "0.9"}}
        self.assertIsNotNone(motor_current_warning(motor, driver, "e"))
        self.assertIsNone(motor_current_warning(motor, None, None))

    def test_every_catalog_motor_records_a_rating_above_its_default(self):
        catalog = Catalog()
        for motor in catalog.components["motors"]:
            with self.subTest(motor=motor["id"]):
                self.assertIn("rated_current", motor)
                self.assertLessEqual(
                    float(motor["run_current"]), float(motor["rated_current"])
                )

    def test_a_resolved_build_checks_the_chosen_motor(self):
        catalog = Catalog()
        selection = catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            motor_id="ldo_36sth17",
        )
        self.assertFalse([w for w in selection.compat_warnings if "36STH17" in w])
        catalog.components["motors"] = [
            motor if motor["id"] != "ldo_36sth17" else {**motor, "rated_current": "0.4"}
            for motor in catalog.components["motors"]
        ]
        selection = catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            motor_id="ldo_36sth17",
        )
        self.assertTrue([w for w in selection.compat_warnings if "36STH17" in w])

    def test_every_motion_motor_records_a_rating_and_a_source(self):
        catalog = Catalog()
        self.assertIn("nema17_1_5", catalog.motion_motors)
        for motor in catalog.motion_motors.values():
            with self.subTest(motor=motor["id"]):
                self.assertGreater(float(motor["rated_current"]), 0)
                self.assertTrue(motor["source"].startswith("https://"))
                self.assertIn("1.8", motor["name"])

    def test_a_motion_motor_that_outruns_its_rating_warns_by_axis(self):
        selection = Catalog().resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            rated_x="0.5",
        )
        warnings = [w for w in selection.compat_warnings if "X motor" in w]
        self.assertTrue(warnings, selection.compat_warnings)
        self.assertIn("0.8 A", warnings[0])
        self.assertIn("0.5 A", warnings[0])
        self.assertEqual(selection.motion_ratings, {"x": "0.5"})
        self.assertEqual(selection.motion_motors["x"]["name"], "Custom X motor")
        # Y and Z keep the quiet default.
        self.assertFalse([w for w in selection.compat_warnings if "Y motor" in w])

    def test_a_listed_motion_motor_uses_its_vendor_rating(self):
        selection = Catalog().resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            motor_x="ldo_42sth48_2504ac", motor_z="ldo_42sth40_1684ac",
        )
        self.assertEqual(
            selection.motion_motors["x"]["rated_current"], "2.5"
        )
        self.assertFalse([w for w in selection.compat_warnings if "motor" in w])

    def test_an_unknown_motion_motor_is_rejected(self):
        with self.assertRaises(ConfigError) as caught:
            Catalog().resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
                motor_y="nema99",
            )
        self.assertEqual(caught.exception.reason, "motion-motor")
        self.assertIn("nema17_1_5", str(caught.exception))

    def test_a_motor_and_a_custom_rating_are_exclusive(self):
        with self.assertRaises(ConfigError) as caught:
            Catalog().resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
                motor_z="nema17_1_5", rated_z="1.2",
            )
        self.assertEqual(caught.exception.reason, "motion-motor")

    def test_a_custom_rating_must_be_plausible(self):
        with self.assertRaises(ConfigError):
            Catalog().resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
                rated_x="0",
            )
        with self.assertRaises(ConfigError):
            Catalog().resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
                rated_x="12",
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
