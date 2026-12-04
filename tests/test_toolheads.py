"""Toolhead board tests. Run with: python -m unittest discover -s tests -v"""

from __future__ import annotations

import unittest

from generate import build_parser, resolve_args
from corexycfg.model import Catalog, ConfigError
from corexycfg.render import (
    _firmware_field,
    render_firmware_md,
    render_printer_cfg,
    render_verify_md,
)
from corexycfg.validate import validate_config


class ToolheadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.today = "2026-11-28"

    def select(self, toolhead, connection=None, variant=None, board="octopus_v1_1"):
        args = build_parser().parse_args(
            [
                "--printer", "flying_gantry",
                "--bed", "300",
                "--board", board,
                "--toolhead", toolhead,
            ]
        )
        if connection:
            args.connection = connection
        if variant:
            args.toolhead_variant = variant
        return resolve_args(self.catalog, args)

    def test_catalog_has_all_toolhead_families(self):
        ids = set(self.catalog.toolhead_options())
        for expected in (
            "btt_ebb36_42_can_v1_0",
            "btt_ebb36_42_can_v1_1",
            "btt_ebb36_42_can_v1_2",
            "btt_ebb_sb2209_can_rp2040",
            "btt_ebb_sb2240_2209_can",
            "btt_ebb36_gen2",
            "btt_ebb42_gen2",
            "btt_ebb_sb2209_usb",
            "btt_hermit_crab_can",
            "mellow_sb2040_v1_v2",
            "mellow_sb2040_pro",
            "mellow_sb2040_pro_v3",
            "mellow_sht36_v3",
            "mellow_sht36_pro",
            "mellow_sht36_v2",
            "mellow_sht36_lis3dh",
            "ldo_nitehawk_sb",
            "ldo_nitehawk_36",
            "fysetc_sb_can_toolhead",
            "fysetc_sb_combo_v2",
            "mellow_sht36_v1",
            "fysetc_h36_combo_v2",
            "fysetc_h42_combo",
            "ldo_nitehawk_sb_v2",
        ):
            self.assertIn(expected, ids)
        self.assertEqual(len(ids), 24)

    def test_ebb_v1_2_can(self):
        selection = self.select("btt_ebb36_42_can_v1_2", "can")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("[mcu toolhead]", config)
        self.assertIn("canbus_uuid: REPLACE_WITH_YOUR_TOOLHEAD_CAN_UUID", config)
        self.assertIn("step_pin: toolhead:PD0", config)
        self.assertIn("heater_pin: toolhead:PB13", config)
        self.assertIn("uart_pin: toolhead:PA15", config)
        self.assertNotIn("[tmc2209 extruder]\nuart_pin: PE1", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_ebb_usb(self):
        selection = self.select("btt_ebb36_42_can_v1_1", "usb")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("serial: /dev/serial/by-id/REPLACE_WITH_YOUR_TOOLHEAD_ID", config)
        self.assertNotIn("canbus_uuid", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_nitehawk_usb_moves_probe_and_endstops(self):
        selection = self.select("ldo_nitehawk_sb", "usb")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("pin: toolhead:gpio10", config)
        self.assertIn("# [toolhead] endstop alternative for X: endstop_pin: toolhead:gpio13", config)
        self.assertIn("[adxl345]", config)
        self.assertIn("cs_pin: toolhead:gpio21", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_mellow_tmc2240_spi(self):
        selection = self.select("mellow_sb2040_pro", "can")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("[tmc2240 extruder]", config)
        self.assertIn("cs_pin: toolhead:gpio11", config)
        self.assertIn("spi_software_miso_pin: toolhead:gpio2", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_sht36_pro_tmc5160(self):
        selection = self.select("mellow_sht36_pro", "can")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("[tmc5160 extruder]", config)
        self.assertIn("sense_resistor: 0.075", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_sb2240_driver_variant(self):
        selection = self.select("btt_ebb_sb2240_2209_can", "can", variant="tmc2240")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("[tmc2240 extruder]", config)
        self.assertIn("spi_bus: spi2_PB2_PB11_PB10", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_spider_can_warning(self):
        selection = self.select("btt_ebb36_42_can_v1_2", "can", board="spider")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("no native CAN bus", config)
        report = validate_config(config, selection)
        self.assertTrue(any("USB-to-CAN adapter" in w for w in report.warnings))
        self.assertEqual(report.errors, [])

    def test_invalid_connection_and_variant(self):
        with self.assertRaises(ConfigError):
            self.select("ldo_nitehawk_sb", "can")
        with self.assertRaises(ConfigError):
            self.select("btt_ebb_sb2240_2209_can", "can", variant="does_not_exist")

    def test_verify_md_lists_the_pin_map_to_measure(self):
        verify = render_verify_md(self.select("mellow_sht36_v2", "can"))
        self.assertIn("### Pin map to measure", verify)
        self.assertIn("| mainboard | X step | `PF13` |", verify)
        self.assertIn("| toolhead | Extruder heater | `PA8` |", verify)
        self.assertIn("| toolhead | adxl345 CS | `PA9` |", verify)

    def test_rp2040_toolheads_name_their_flashing_method(self):
        for toolhead_id, toolhead in self.catalog.toolheads.items():
            fw = toolhead.get("firmware") or {}
            if "RP2040" not in str(fw.get("mcu")):
                continue
            if "Katapult" in str(fw.get("bootloader")):
                continue
            self.assertEqual(
                fw.get("bootloader"),
                "None (RP2040 UF2)",
                f"{toolhead_id} must say how an RP2040 is flashed",
            )

    def test_toolhead_firmware_is_complete(self):
        for toolhead_id, toolhead in self.catalog.toolheads.items():
            fw = toolhead.get("firmware") or {}
            for field in ("bootloader", "clock"):
                self.assertTrue(fw.get(field), f"{toolhead_id} has no {field}")
                self.assertNotIn("see board documentation", fw[field], toolhead_id)
            if "can" in (toolhead.get("connections") or []):
                self.assertTrue(fw.get("can_pins"), f"{toolhead_id} has no CAN pins")
                self.assertNotIn("see board documentation", fw["can_pins"], toolhead_id)

    def test_board_firmware_is_complete(self):
        for board_id, board in self.catalog.boards.items():
            for option in board.get("firmware_options") or []:
                label = f"{board_id} {option.get('id')}"
                for field in ("bootloader", "clock"):
                    self.assertTrue(option.get(field), f"{label} has no {field}")
                    self.assertNotIn("see board documentation", option[field], label)

    def test_firmware_metadata_mismatches_are_rejected(self):
        selection = self.select("mellow_sht36_v2", "can")
        config = render_printer_cfg(selection)
        firmware = selection.toolhead["firmware"]
        try:
            firmware["bootloader_offset_kib"] = 4
            errors = validate_config(config, selection).errors
            self.assertTrue(any("bootloader" in error for error in errors), errors)
            firmware["bootloader_offset_kib"] = 8
            firmware["can_pins"] = "PA11/PA12"
            errors = validate_config(config, selection).errors
            self.assertTrue(any("CAN pins" in error for error in errors), errors)
        finally:
            firmware["bootloader_offset_kib"] = 8
            firmware["can_pins"] = "PB8/PB9"

    def test_rotated_axes_maps_record_whether_they_were_confirmed(self):
        for toolhead_id, toolhead in self.catalog.toolheads.items():
            adxl = (toolhead.get("pins") or {}).get("adxl") or {}
            if not adxl.get("chip"):
                continue
            self.assertIn("axes_map_confirmed", adxl, toolhead_id)

    def test_vendor_specific_firmware_links_to_the_board_page(self):
        self.assertEqual(
            _firmware_field("see board documentation", ["https://example.com/board"]),
            "see the [board documentation](https://example.com/board)",
        )
        self.assertEqual(_firmware_field("8KiB", ["https://example.com/board"]), "8KiB")

    def test_verify_md_lists_the_powered_off_pin_checks(self):
        verify = render_verify_md(self.select("mellow_sht36_lis3dh", "usb"))
        self.assertIn("## Before applying power", verify)
        self.assertIn("Continuity from each connector", verify)
        self.assertIn("24 V or ground", verify)
        self.assertLess(
            verify.index("## Before applying power"),
            verify.index("## Specific warnings for this build"),
        )

    def test_notes_include_toolhead(self):
        selection = self.select("btt_ebb36_42_can_v1_2", "can")
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertIn("EBB36/42 CAN V1.2", firmware)
        self.assertIn("canbus_query.py", firmware)
        self.assertIn("can0", verify)
        self.assertIn("Toolhead MCU", verify)

    def test_verify_md_checks_the_accelerometer_before_shaping(self):
        selection = self.select("fysetc_h42_combo", "can")
        verify = render_verify_md(selection)
        self.assertIn("ACCELEROMETER_QUERY", verify)
        self.assertIn("`axes_map: -y,z,-x`", verify)
        self.assertLess(
            verify.index("ACCELEROMETER_QUERY"),
            verify.index("SHAPER_CALIBRATE"),
            "the orientation check must come before the calibration command",
        )
        plain = render_verify_md(
            self.catalog.resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", "default", "f446_12mhz"
            )
        )
        self.assertNotIn("ACCELEROMETER_QUERY", plain)

    def test_full_toolhead_matrix(self):
        checked = 0
        for toolhead_id, toolhead in self.catalog.toolheads.items():
            variants = self.catalog.toolhead_variant_options(toolhead_id)
            for variant in variants:
                for connection in toolhead["connections"]:
                    selection = self.catalog.resolve(
                        "flying_gantry", "r2_d", "300", "octopus_v1_1", "default",
                        "f446_12mhz", toolhead_id, variant, connection,
                    )
                    config = render_printer_cfg(selection, self.today)
                    report = validate_config(config, selection)
                    self.assertEqual(report.errors, [], f"errors for {selection.slug}: {report.errors}")
                    checked += 1
        self.assertGreaterEqual(checked, 20)


if __name__ == "__main__":
    unittest.main()
