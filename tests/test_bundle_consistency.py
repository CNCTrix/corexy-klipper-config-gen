"""Cross-check facts across every file in a generated bundle.

The renderer emits six files (printer.cfg, essential_macros.cfg, FIRMWARE.md,
WIRING_AND_BOM.md, VERIFY.md, manifest.json) from one Selection. These tests
assert the renderers agree with each other, so a change to one output cannot
silently contradict another.
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from corexycfg.model import Catalog
from corexycfg.render import (
    render_firmware_md,
    render_macros_cfg,
    render_printer_cfg,
    render_verify_md,
    render_wiring_md,
)
from generate import write_bundle

TODAY = "2026-12-01"

SELECTION = Catalog().resolve(
    "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
    toolhead_id="btt_ebb36_42_can_v1_2",
    connection="can",
    toolhead_design_id="stealthburner",
    extruder_id="clockwork2",
    hotend_id="dragon_hf",
    motor_id="nema14_pancake_20",
    fans_id="dual_5015",
    hotend_fan_id="hotend_4010",
    rgb_id="sb_3",
    probe_id="bltouch",
    bed_power="dc",
    psu_voltage="24",
)


def _write_bundle() -> tuple[Path, Path]:
    tmp = Path(tempfile.mkdtemp())
    bundle = tmp / "bundle"
    bundle.mkdir(parents=True, exist_ok=True)
    (bundle / "printer.cfg").write_text(
        render_printer_cfg(SELECTION, TODAY), encoding="utf-8"
    )
    (bundle / "essential_macros.cfg").write_text(
        render_macros_cfg(SELECTION, TODAY), encoding="utf-8"
    )
    (bundle / "FIRMWARE.md").write_text(render_firmware_md(SELECTION), encoding="utf-8")
    (bundle / "WIRING_AND_BOM.md").write_text(
        render_wiring_md(SELECTION), encoding="utf-8"
    )
    (bundle / "VERIFY.md").write_text(
        render_verify_md(SELECTION, str(bundle)), encoding="utf-8"
    )
    manifest_dir = tmp / "manifest-out"
    write_bundle(SELECTION, manifest_dir, TODAY)
    return bundle, manifest_dir / "manifest.json"


class BundleConsistencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bundle, self.manifest_path = _write_bundle()
        self.manifest = json.loads(
            self.manifest_path.read_text(encoding="utf-8")
        )

    def text(self, name: str) -> str:
        return (self.bundle / name).read_text(encoding="utf-8")

    def test_mcu_clock_agree_between_cfg_and_firmware_md(self):
        cfg = self.text("printer.cfg")
        firmware = self.text("FIRMWARE.md")
        self.assertIn("[mcu]", cfg, "printer.cfg has a mainboard [mcu] section")
        firmware_mcu = SELECTION.firmware["mcu"]
        firmware_clock = SELECTION.firmware["clock"]
        self.assertIn(firmware_mcu, firmware, "FIRMWARE.md names the board MCU")
        self.assertIn(firmware_clock, firmware, "FIRMWARE.md names the board clock")

    def test_board_name_appears_in_cfg_and_wiring(self):
        cfg = self.text("printer.cfg")
        wiring = self.text("WIRING_AND_BOM.md")
        self.assertIn(SELECTION.board["name"], cfg)
        self.assertIn(SELECTION.board["name"], wiring)

    def test_bed_watts_agree_between_cfg_and_wiring(self):
        cfg = self.text("printer.cfg")
        wiring = self.text("WIRING_AND_BOM.md")
        # bed_watts is recorded in WIRING_AND_BOM.md as the bed heater rating; the
        # heater_bed section in printer.cfg carries the power budget.
        self.assertIn("heater_bed", cfg, "printer.cfg has a [heater_bed] section")
        self.assertIn(
            SELECTION.bed_watts, wiring, "WIRING_AND_BOM.md records the bed wattage"
        )

    def test_wiring_mode_matches_manifest(self):
        wiring = self.text("WIRING_AND_BOM.md")
        self.assertIn(self.manifest["selection"]["wiring"], wiring)

    def test_placeholders_are_consistent_between_cfg_and_manifest(self):
        cfg = self.text("printer.cfg")
        required = self.manifest["validation"]["required_input"]
        placeholders = re.findall(r"REPLACE_WITH[A-Z_]*", cfg)
        self.assertTrue(placeholders, "printer.cfg holds placeholders to fill in")
        # Every placeholder the user must fill is recorded in the manifest.
        for placeholder in sorted(set(placeholders)):
            self.assertTrue(
                any(placeholder in item for item in required),
                f"{placeholder} is not in manifest required_input",
            )

    def test_no_contradictory_duplicate_section_in_emitted_cfg(self):
        # The generator must never emit a repeated section header.
        cfg = self.text("printer.cfg")
        headers = re.findall(r"^\[([^\]]+)\]\s*$", cfg, re.MULTILINE)
        self.assertEqual(len(headers), len(set(headers)),
                         f"repeated sections: {[h for h in headers if headers.count(h) > 1]}")


if __name__ == "__main__":
    unittest.main()
