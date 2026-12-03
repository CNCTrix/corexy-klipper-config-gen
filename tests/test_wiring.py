"""Toolhead wiring: a cable bundle to the mainboard, CAN, or USB plus a power harness."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import generate
from corexycfg.model import Catalog
from corexycfg.render import render_firmware_md, render_verify_md


class ToolheadWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def selection(self, toolhead: str | None = None, connection: str | None = None):
        # Spider has no native CAN, so the CAN case has to mention an adapter.
        return self.catalog.resolve(
            "flying_gantry",
            None,
            "300",
            "spider",
            None,
            None,
            toolhead_id=toolhead,
            connection=connection,
        )

    def test_direct_wiring_needs_no_toolhead_board(self):
        selection = self.selection()
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertEqual(selection.wiring, "direct")
        self.assertIn("Traditional wiring", firmware)
        self.assertIn("mainboard supplies the extruder driver", firmware)
        self.assertIn("cable bundle", verify)

    def test_can_wiring_documents_the_power_feed(self):
        selection = self.selection("btt_ebb36_42_can_v1_0", "can")
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertEqual(selection.wiring, "can")
        self.assertIn("CAN carries data only", firmware)
        self.assertIn("power feed", verify)

    def test_usb_wiring_documents_the_power_harness(self):
        selection = self.selection("btt_ebb36_gen2", "usb")
        firmware = render_firmware_md(selection)
        verify = render_verify_md(selection)
        self.assertEqual(selection.wiring, "usb")
        self.assertIn("power harness", firmware)
        self.assertIn("USB data cable", verify)

    def test_manifest_records_the_wiring_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            direct = generate.write_bundle(self.selection(), Path(tmp) / "direct", "2026-12-03")
            usb = generate.write_bundle(
                self.selection("btt_ebb36_gen2", "usb"), Path(tmp) / "usb", "2026-12-03"
            )
        self.assertEqual(direct["selection"]["wiring"], "direct")
        self.assertEqual(usb["selection"]["wiring"], "usb")


if __name__ == "__main__":
    unittest.main()
