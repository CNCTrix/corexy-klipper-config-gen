"""Parse representative generated configs with Klipper's config parser.

Set KLIPPER_DIR to a Klipper checkout to run this test; CI does that on one
Linux job. Without it the test is skipped so the normal suite stays dependency
free.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from corexycfg.model import Catalog
from corexycfg.render import render_printer_cfg

KLIPPER_DIR = os.environ.get("KLIPPER_DIR")


@unittest.skipUnless(KLIPPER_DIR, "set KLIPPER_DIR to a Klipper checkout")
class KlipperParseSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        sys.path.insert(0, str(Path(KLIPPER_DIR).resolve()))
        from klippy.configfile import ConfigFileReader

        cls.reader_class = ConfigFileReader
        cls.catalog = Catalog()

    def parse(self, selection):
        text = render_printer_cfg(selection, "2026-01-01")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "printer.cfg"
            path.write_text(text, encoding="utf-8")
            reader = self.reader_class()
            data = reader.read_config_file(str(path))
            fileconfig = reader.build_fileconfig(data, str(path))
        self.assertIn("printer", fileconfig.sections())
        return fileconfig

    def test_representative_configs_parse(self):
        base = {
            "printer_id": "flying_gantry",
            "revision_id": "r2_d",
            "bed": "300",
            "board_id": "octopus_v1_1",
            "variant_id": None,
            "firmware_id": None,
        }
        cases = {
            "default": {},
            "moving_bed": {"printer_id": "moving_bed", "revision_id": "r2"},
            "sensorless_no_probe": {"probe_id": "sensorless"},
            "no_probe": {"probe_id": "none"},
            "sensorless_xy_probe_z": {"xy_homing": "sensorless"},
            "leviathan_sensorless": {
                "board_id": "leviathan_v1_2",
                "xy_homing": "sensorless",
            },
            "bltouch": {"probe_id": "bltouch"},
            "beacon": {"probe_id": "beacon"},
            "cartographer": {"probe_id": "cartographer"},
            "custom_bed": {"bed": "150"},
            "custom_build": {"build_x": "240", "build_y": "240", "build_z": "200"},
            "no_starters": {"starters": False},
            "toolhead_can": {
                "toolhead_id": "mellow_sb2040_v1_v2",
                "connection": "can",
            },
        }
        for name, overrides in cases.items():
            with self.subTest(name=name):
                selection = self.catalog.resolve(**{**base, **overrides})
                fileconfig = self.parse(selection)
                self.assertTrue(fileconfig.has_section("stepper_z"))


if __name__ == "__main__":
    unittest.main()
