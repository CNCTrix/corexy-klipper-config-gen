"""The accelerometer orientation checker and the guidance it prints."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import accel_check  # noqa: E402

from corexycfg.model import Catalog  # noqa: E402
from generate import write_bundle  # noqa: E402


class AccelCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def test_axes_map_is_parsed_into_sensor_axes(self):
        self.assertEqual(
            accel_check.parse_axes_map("y,z,-x"),
            {"x": (1, 1), "y": (2, 1), "z": (0, -1)},
        )
        with self.assertRaises(ValueError):
            accel_check.parse_axes_map("x,x,y")
        with self.assertRaises(ValueError):
            accel_check.parse_axes_map("x,y")

    def test_gravity_on_the_mapped_axis_passes(self):
        ok, message = accel_check.analyse("y,z,-x", (-1.0, 0.02, 0.03))
        self.assertTrue(ok, message)

    def test_gravity_on_another_axis_fails(self):
        ok, message = accel_check.analyse("y,z,-x", (0.01, 0.99, 0.02))
        self.assertFalse(ok)
        self.assertIn("must land on printer Z", message)

    def test_inverted_sign_fails(self):
        ok, message = accel_check.analyse("y,z,-x", (1.0, 0.01, 0.02))
        self.assertFalse(ok)
        self.assertIn("wrong sign", message)

    def test_a_resting_reading_with_no_gravity_fails(self):
        ok, message = accel_check.analyse("y,z,-x", (0.02, 0.01, 0.03))
        self.assertFalse(ok)
        self.assertIn("no axis reads about 1 g", message)

    def test_cli_uses_the_bundle_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            selection = self.catalog.resolve(
                "flying_gantry",
                "r2_d",
                "300",
                "octopus_v1_1",
                None,
                None,
                "btt_hermit_crab_can",
                None,
                "can",
                "fysetc_ucan",
            )
            write_bundle(selection, Path(tmp), "2026-12-03")
            manifest = Path(tmp) / "manifest.json"
            self.assertEqual(accel_check.main(["accel_check", str(manifest)]), 0)
            self.assertEqual(
                accel_check.main(["accel_check", str(manifest), "-0.98,0.01,0.02"]),
                0,
            )
            self.assertEqual(
                accel_check.main(["accel_check", str(manifest), "0.01,0.99,0.02"]),
                1,
            )


if __name__ == "__main__":
    unittest.main()
