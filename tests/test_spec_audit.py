"""Assertions for hardware facts that were previously wrong.

These guard against regressions of documented specifications, so a bad value
fails CI before it reaches a generated config or the live web form.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path


class SpecAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        root = Path(__file__).resolve().parent.parent
        raw = {
            name: json.loads((root / "data" / f"{name}.json").read_text(encoding="utf-8"))
            for name in (
                "printers", "boards", "toolheads", "toolhead_designs",
                "toolhead_components", "probes",
            )
        }
        cls.data = {
            "printers": raw["printers"]["printers"],
            "boards": raw["boards"]["boards"],
            "toolheads": raw["toolheads"]["toolheads"],
            "toolhead_designs": raw["toolhead_designs"]["designs"],
            "toolhead_components": raw["toolhead_components"],
            "probes": raw["probes"]["probes"],
        }

    def by_id(self, collection, item_id):
        return next(item for item in self.data[collection] if item["id"] == item_id)

    def test_nema14_pancake_motor_specs(self):
        # Verified from Klipper TMC autotune motor_database.cfg: LDO 36STH20
        # is 1.8 deg / 200 steps/rev, 1.0 A rated, NEMA 14 36 mm pancake.
        for motor_id in ("nema14_pancake_20", "ldo_36sth20",
                         "nema14_pancake_17", "ldo_36sth17"):
            motor = next(m for m in self.data["toolhead_components"]["motors"] if m["id"] == motor_id)
            self.assertEqual(motor["full_steps_per_rotation"], "200")
            self.assertLessEqual(float(motor["run_current"]), 1.0)
        default_motor = next(m for m in self.data["toolhead_components"]["motors"]
                             if m["id"] == "nema14_pancake_20")
        self.assertIn("36 mm", default_motor["name"])

    def test_default_motor_is_not_nema17(self):
        model = (Path(__file__).resolve().parent.parent / "corexycfg/model.py").read_text(encoding="utf-8")
        self.assertIn('motors": motor_id or "nema14_pancake_20"', model)
        self.assertNotIn('motors": motor_id or "nema17_1_8"', model)

    def test_printer_family_kinematics(self):
        flying = self.by_id("printers", "flying_gantry")
        moving = self.by_id("printers", "moving_bed")
        self.assertEqual(flying["z_motors"], 4)
        self.assertEqual(flying["leveling"], "quad_gantry_level")
        self.assertEqual(moving["z_motors"], 3)
        self.assertEqual(moving["leveling"], "z_tilt")

    def test_bed_presets_and_z_rules(self):
        for bed in ("250", "300", "350"):
            self.assertIn(bed, self.by_id("printers", "flying_gantry")["sizes"])
            self.assertIn(bed, self.by_id("printers", "moving_bed")["sizes"])
        flying = self.by_id("printers", "flying_gantry")["sizes"]
        self.assertEqual([flying[b]["z_max"] for b in ("250", "300", "350")], ["210", "260", "310"])
        moving = self.by_id("printers", "moving_bed")["sizes"]
        self.assertEqual([moving[b]["z_max"] for b in ("250", "300", "350")], ["250", "250", "250"])

    def test_can_capability(self):
        self.assertFalse(self.by_id("boards", "spider")["can"]["native"])
        self.assertTrue(self.by_id("boards", "octopus_v1_1")["can"]["native"])

    def test_probe_options(self):
        ids = {p["id"] for p in self.data["probes"]}
        self.assertEqual(ids, {
            "inductive", "klicky", "tap", "bltouch",
            "beacon", "cartographer", "sensorless",
        })

    def test_reference_sources_exist(self):
        root = Path(__file__).resolve().parent.parent
        for name in ("boards",):
            boards = json.loads(
                (root / "data" / f"{name}.json").read_text(encoding="utf-8")
            )["boards"]
            for board in boards:
                for source in board.get("sources", []):
                    if source.startswith("reference/"):
                        self.assertTrue((root / source).exists(), source)


if __name__ == "__main__":
    unittest.main()
