"""Pin and firmware checks for the added mainboard brands.

Run with: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import unittest

from corexycfg.model import Catalog
from corexycfg.render import render_printer_cfg
from corexycfg.validate import validate_config

# board id -> (firmware option id, distinctive step pins, expected driver type)
NEW_BOARDS = {
    "octopus_max_ez": (
        "h723_25mhz",
        {"x": "PC13", "z0": "PE1", "z1": "PB8", "z2": "PG15", "z3": "PD3", "e": "PB5"},
        "tmc2209",
    ),
    "monster8_v1_0": (
        "f407_8mhz",
        {"x": "PC14", "z0": "PE1", "z1": "PD6", "z2": "PD2", "z3": "PC7", "e": "PB5"},
        "tmc2209",
    ),
    "mellow_super8_hv": (
        "f407_8mhz",
        {"x": "PE2", "z0": "PE4", "z1": "PE15", "z2": "PE1", "z3": "PE0", "e": "PE14"},
        "tmc2208",
    ),
    "spider_king": (
        "f407_32kib_8mhz",
        {"x": "PG7", "z0": "PE5", "z1": "PE3", "z2": "PF15", "z3": "PE1", "e": "PF4"},
        "tmc2209",
    ),
    "monster8_v2_0": (
        "f407_8mhz",
        {"x": "PC14", "z0": "PE1", "z1": "PD6", "z2": "PD2", "z3": "PC7", "e": "PB5"},
        "tmc2209",
    ),
    "mellow_super8": (
        "f407_8mhz",
        {"x": "PE2", "z0": "PE14", "z1": "PE15", "z2": "PE1", "z3": "PE0", "e": "PE4"},
        "tmc2208",
    ),
    "mellow_super8_pro": (
        "h723_25mhz",
        {"x": "PE2", "z0": "PE14", "z1": "PE15", "z2": "PE1", "z3": "PE0", "e": "PE4"},
        "tmc2208",
    ),
    "spider_v3_0": (
        "f446_12mhz",
        {"x": "PE11", "z0": "PD14", "z1": "PE6", "z2": "PE2", "z3": "PD12", "e": "PD5"},
        "tmc2209",
    ),
}


class BrandBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.today = "2026-12-03"

    def render(self, printer: str, board_id: str, bed: str = "300"):
        board = self.catalog.boards[board_id]
        selection = self.catalog.resolve(
            printer,
            None,
            bed,
            board_id,
            board["variants"][0]["id"],
            board["firmware_options"][0]["id"],
        )
        config = render_printer_cfg(selection, self.today)
        return selection, config, validate_config(config, selection)

    def test_added_boards_are_in_the_catalog(self):
        for board_id in NEW_BOARDS:
            self.assertIn(board_id, self.catalog.boards)

    def test_pins_and_firmware_are_sourced(self):
        for board_id, (firmware_id, pins, driver_type) in NEW_BOARDS.items():
            board = self.catalog.boards[board_id]
            self.assertEqual(board["firmware_options"][0]["id"], firmware_id, board_id)
            self.assertEqual(board["driver"]["type"], driver_type, board_id)
            for motor, step_pin in pins.items():
                self.assertEqual(
                    board["pins"][motor]["step_pin"], step_pin, f"{board_id} {motor}"
                )
            for motor in ("z0", "z1", "z2", "z3"):
                self.assertIn(motor, board["pins"], f"{board_id} is missing {motor}")
            self.assertTrue(board["sources"], board_id)
            self.assertTrue(board["can"], board_id)

    def test_each_added_board_drives_every_printer_family(self):
        for board_id in NEW_BOARDS:
            for printer in ("flying_gantry", "moving_bed"):
                selection, config, report = self.render(printer, board_id)
                self.assertEqual(
                    report.errors, [], f"{board_id} on {printer}: {report.errors}"
                )
                z_motors = 4 if printer == "flying_gantry" else 3
                for index in range(1, z_motors):
                    self.assertIn(f"[stepper_z{index}]", config, board_id)
                self.assertIn("[fan]", config, board_id)
                self.assertIn("[heater_bed]", config, board_id)
                # The generated [extruder] must use the board's own e pins.
                self.assertIn(
                    f"step_pin: {selection.pins['e']['step_pin']}", config, board_id
                )

    def test_board_specific_notes_reach_the_bundle(self):
        _, config, _ = self.render("flying_gantry", "monster8_v1_0")
        self.assertIn("48KiB", config)
        self.assertIn("8MHz", config)
        _, config, _ = self.render("flying_gantry", "mellow_super8_hv")
        self.assertIn("Pin data confidence: verified", config)
        selection, config, _ = self.render("flying_gantry", "mellow_super8_pro")
        self.assertIn("128KiB", config)
        self.assertIs(selection.board["can"]["native"], True)

    def test_super8_hv_uses_the_vendor_driver_table(self):
        board = self.catalog.boards["mellow_super8_hv"]
        self.assertEqual(board["confidence"], "verified")
        self.assertEqual(board["pins"]["z0"]["step_pin"], "PE4")
        self.assertEqual(board["pins"]["e"]["step_pin"], "PE14")
        self.assertIn(
            "https://mellow.klipper.cn/en/docs/ProductDoc/MainBoard/fly-super/fly-super8/pin",
            board["sources"],
        )

    def test_super8_hv_maps_all_sockets_to_48v_tmc5160(self):
        board = self.catalog.boards["mellow_super8_hv"]
        hv = board["driver"]["hv"]
        self.assertEqual(hv["type"], "tmc5160")
        self.assertEqual(hv["spi_bus"], "spi3_PB5_PB4_PB3")
        self.assertNotIn("roles", hv)
        self.assertIn("all eight driver sockets", board["supply"]["driver_hv"])

    def test_spider_v3_maps_48v_to_m1_and_m2(self):
        board = self.catalog.boards["spider_v3_0"]
        hv = board["driver"]["hv"]
        self.assertEqual(hv["type"], "tmc5160")
        self.assertEqual(hv["roles"], ["x", "y"])
        self.assertEqual(
            hv["spi"], {"miso": "PE13", "mosi": "PE14", "sclk": "PE12"}
        )
        self.assertEqual(board["supply"]["hv_drivers"], 2)
        self.assertIn("M1 and M2", board["supply"]["driver_hv"])
        self.assertIn(
            "https://github.com/FYSETC/FYSETC-SPIDER/blob/main/hardware/V3.0/"
            "VORON2.4R2_SPIDER_V30_WIRING.pdf",
            board["sources"],
        )

    def test_every_48v_capable_board_has_a_hv_driver_map(self):
        hv_types = {"tmc5160", "tmc2160"}
        for board_id, board in self.catalog.boards.items():
            supply = board.get("supply") or {}
            if not supply.get("driver_hv"):
                continue
            driver = board["driver"]
            mapped = driver.get("type") in hv_types
            mapped = mapped or (driver.get("hv") or {}).get("type") in hv_types
            mapped = mapped or any(
                (entry or {}).get("type") in hv_types
                for entry in (driver.get("per_motor") or {}).values()
            )
            self.assertTrue(
                mapped, f"{board_id} advertises 48 V but records no HV driver map"
            )
            declared = supply.get("hv_drivers")
            roles = (driver.get("hv") or {}).get("roles")
            if declared and roles:
                self.assertLessEqual(len(roles), int(declared), board_id)

    def test_spider_king_maps_48v_to_its_55v_sockets(self):
        board = self.catalog.boards["spider_king"]
        hv = board["driver"]["hv"]
        self.assertEqual(hv["roles"], ["x", "y", "x1"])
        self.assertEqual(
            hv["spi"], {"miso": "PE13", "mosi": "PE14", "sclk": "PE12"}
        )
        self.assertIn("MOT1-MOT4", board["supply"]["driver_hv"])

    def test_vendor_verified_boards_cite_their_vendor_config(self):
        for board_id, reference in (
            ("leviathan_v1_2", "reference/ldo-leviathan-voron2.cfg"),
            ("octopus_max_ez", "reference/btt-octopus-max-ez.cfg"),
            ("monster8_v2_0", "reference/mks-monster8-v2.cfg"),
            ("mellow_super8", "reference/mellow-super8-printer.cfg"),
            ("mellow_super8_pro", "reference/mellow-super8-printer.cfg"),
            ("spider_v3_0", "reference/klipper-spider.cfg"),
        ):
            board = self.catalog.boards[board_id]
            self.assertEqual(board["confidence"], "verified", board_id)
            self.assertIn(reference, board["sources"], board_id)

    def test_leviathan_follows_the_ldo_template(self):
        board = self.catalog.boards["leviathan_v1_2"]
        self.assertEqual(board["pins"]["z1"]["driver_pin"], "PD0")
        self.assertEqual(board["pins"]["e"]["sensor_pin"], "PA1")
        self.assertEqual(board["pins"]["bed"]["sensor_pin"], "PA2")
        self.assertEqual(board["pins"]["controller_fan_pin"], "PF7")

    def test_new_boards_keep_their_can_capability(self):
        expected = {
            "monster8_v2_0": True,
            "mellow_super8": "unknown",
            "mellow_super8_pro": True,
            "spider_v3_0": True,
        }
        for board_id, native in expected.items():
            self.assertEqual(
                self.catalog.boards[board_id]["can"]["native"],
                native,
                board_id,
            )


if __name__ == "__main__":
    unittest.main()
