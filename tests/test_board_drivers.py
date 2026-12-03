"""Board driver requirements: Z count, and E only when the toolhead cannot drive it."""

from __future__ import annotations

import copy
import unittest

from corexycfg.model import Catalog, ConfigError


class BoardDriverRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.base = cls.catalog.boards["octopus_v1_1"]

    def board_without(self, *roles: str) -> dict:
        board = copy.deepcopy(self.base)
        board["id"] = "test_board"
        board["name"] = "Test board"
        for role in roles:
            board["pins"].pop(role, None)
        self.catalog.boards["test_board"] = board
        return board

    def resolve(self, printer: str = "flying_gantry", **kwargs):
        board = self.catalog.boards["test_board"]
        return self.catalog.resolve(
            printer,
            None,
            "300",
            "test_board",
            board["variants"][0]["id"],
            board["firmware_options"][0]["id"],
            **kwargs,
        )

    def test_mainboard_e_pins_are_optional_when_a_toolhead_drives_the_extruder(self):
        self.board_without("e")
        selection = self.resolve(toolhead_id="btt_ebb36_42_can_v1_0")
        self.assertNotIn("e", selection.pins)
        self.assertIsNotNone(selection.toolhead_pins["extruder"])

    def test_mainboard_e_pins_are_required_without_a_toolhead(self):
        self.board_without("e")
        with self.assertRaises(ConfigError) as caught:
            self.resolve()
        self.assertIn("extruder driver", str(caught.exception))

    def test_missing_z_driver_reports_the_available_and_needed_counts(self):
        self.board_without("z3")
        with self.assertRaises(ConfigError) as caught:
            self.resolve(printer="flying_gantry")
        message = str(caught.exception)
        self.assertIn("3 Z driver", message)
        self.assertIn("needs 4", message)

    def test_three_z_board_still_drives_the_moving_bed(self):
        self.board_without("z3")
        selection = self.resolve(printer="moving_bed", toolhead_id="btt_ebb36_42_can_v1_0")
        self.assertNotIn("z3", selection.pins)


if __name__ == "__main__":
    unittest.main()
