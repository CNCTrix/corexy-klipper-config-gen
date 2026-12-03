"""USB-to-CAN adapter tests for mainboards without native CAN."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from generate import build_parser, resolve_args, write_bundle
from corexycfg.model import Catalog, ConfigError
from corexycfg.render import render_firmware_md, render_printer_cfg, render_verify_md
from corexycfg.validate import validate_config


class CanAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.today = "2026-11-28"

    def select(self, board="spider", toolhead="btt_ebb36_42_can_v1_2",
               connection="can", adapter=None):
        args = build_parser().parse_args(
            [
                "--printer", "flying_gantry",
                "--bed", "300",
                "--board", board,
            ]
        )
        if toolhead:
            args.toolhead = toolhead
            args.connection = connection
        args.can_adapter = adapter
        return resolve_args(self.catalog, args)

    def test_catalog_covers_the_requested_brands(self):
        adapters = self.catalog.can_adapters
        for expected in (
            "btt_u2c_v2_1", "mellow_utoc_1", "mellow_utoc_3",
            "fysetc_ucan", "isiks_pican", "isiks_toquecan",
        ):
            self.assertIn(expected, adapters)
        brands = {adapter["manufacturer"] for adapter in adapters.values()}
        self.assertTrue(
            {"BigTreeTech", "Mellow (FLY)", "FYSETC", "Isik's Tech"}.issubset(brands)
        )
        for adapter in adapters.values():
            self.assertTrue(adapter["mcu"])
            self.assertTrue(adapter["firmware"])
            self.assertTrue(adapter["sources"])

    def test_adapter_is_rendered_for_a_board_without_native_can(self):
        selection = self.select(adapter="fysetc_ucan")
        config = render_printer_cfg(selection, self.today)
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertEqual(selection.can_adapter["id"], "fysetc_ucan")
        self.assertIn(
            "# CAN adapter: FYSETC UCAN (STM32F072CBT6)", config
        )
        self.assertIn("USB-to-CAN adapter: **FYSETC UCAN**", firmware)
        self.assertIn("USB-to-CAN adapter FYSETC UCAN is flashed", verify)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_missing_adapter_warns_on_a_board_without_native_can(self):
        selection = self.select()
        self.assertIsNone(selection.can_adapter)
        joined = " ".join(selection.compat_warnings)
        self.assertIn("no native CAN bus", joined)
        self.assertIn("--can-adapter", joined)

    def test_adapter_on_a_native_can_board_warns(self):
        selection = self.select(
            board="octopus_v1_1", adapter="btt_u2c_v2_1"
        )
        self.assertIn("native CAN bus", " ".join(selection.compat_warnings))
        self.assertIn("not required", " ".join(selection.compat_warnings))

    def test_manifest_records_the_adapter(self):
        selection = self.select(adapter="fysetc_ucan")
        with tempfile.TemporaryDirectory() as tmp:
            manifest = write_bundle(selection, Path(tmp), self.today)
            stored = json.loads(
                (Path(tmp) / "manifest.json").read_text(encoding="utf-8")
            )
        self.assertEqual(manifest["selection"]["can_adapter"], "fysetc_ucan")
        self.assertEqual(stored["selection"]["can_adapter"], "fysetc_ucan")

        without = self.select()
        with tempfile.TemporaryDirectory() as tmp:
            manifest = write_bundle(without, Path(tmp), self.today)
        self.assertIsNone(manifest["selection"]["can_adapter"])

    def test_adapter_requires_a_can_toolhead(self):
        with self.assertRaises(ConfigError):
            self.select(toolhead=None, adapter="btt_u2c_v2_1")
        with self.assertRaises(ConfigError):
            self.select(connection="usb", adapter="fysetc_ucan")
        with self.assertRaises(ConfigError):
            self.select(adapter="not_an_adapter")


if __name__ == "__main__":
    unittest.main()
