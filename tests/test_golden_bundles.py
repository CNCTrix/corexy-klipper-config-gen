"""Byte-for-byte snapshots of representative bundles.

Structural tests and Klipper's loader prove a config is *valid*; these snapshots
prove it has not *changed*. Anything that alters a pin, a default, a section
order or a comment fails here until the fixture is regenerated on purpose.

Regenerate after an intended change:

    UPDATE_GOLDEN=1 python -m unittest tests.test_golden_bundles

Then read the diff before committing it.
"""

from __future__ import annotations

import os
import unittest
from pathlib import Path

from corexycfg.model import Catalog
from corexycfg.render import render_printer_cfg
from corexycfg.validate import validate_config

GOLDEN = Path(__file__).resolve().parent / "golden"
TODAY = "2026-11-28"

# name -> resolve() arguments. Keep one case per feature that has bitten us:
# a Voron with CAN, a moving bed with a BLTouch, AWD, and sensorless homing.
CASES = {
    "flying_gantry_350_m8p_ab": dict(
        printer_id="flying_gantry",
        revision_id="r2_d",
        bed=350,
        board_id="manta_m8p_v2_0",
        variant_id=None,
        firmware_id=None,
        toolhead_id="btt_ebb_sb2209_can_rp2040",
        connection="can",
    ),
    "moving_bed_300_octopus_bltouch": dict(
        printer_id="moving_bed",
        revision_id=None,
        bed=300,
        board_id="octopus_v1_1",
        variant_id=None,
        firmware_id=None,
        probe_id="bltouch",
    ),
    "flying_gantry_350_max_ez_awd": dict(
        printer_id="flying_gantry",
        revision_id="r2_d",
        bed=350,
        board_id="octopus_max_ez",
        variant_id=None,
        firmware_id=None,
        xy_drive="awd",
    ),
    "moving_bed_250_spider_sensorless": dict(
        printer_id="moving_bed",
        revision_id=None,
        bed=250,
        board_id="spider",
        variant_id=None,
        firmware_id=None,
        xy_homing="sensorless",
        xy_diag_x="PE4",
        xy_diag_y="PE3",
    ),
}


class GoldenBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def test_bundles_match_their_snapshots(self):
        GOLDEN.mkdir(exist_ok=True)
        update = os.environ.get("UPDATE_GOLDEN") == "1"
        for name, kwargs in CASES.items():
            with self.subTest(name=name):
                selection = self.catalog.resolve(**kwargs)
                config = render_printer_cfg(selection, TODAY)
                report = validate_config(config, selection)
                self.assertEqual(report.errors, [], f"{name}: {report.errors}")

                path = GOLDEN / f"{name}.cfg"
                if update:
                    path.write_text(config, encoding="utf-8", newline="\n")
                    continue
                self.assertTrue(
                    path.exists(),
                    f"missing snapshot {path.name}; run UPDATE_GOLDEN=1 "
                    "python -m unittest tests.test_golden_bundles",
                )
                expected = path.read_text(encoding="utf-8")
                if expected == config:
                    continue
                actual_lines = config.splitlines()
                expected_lines = expected.splitlines()
                for index, (want, got) in enumerate(
                    zip(expected_lines, actual_lines), start=1
                ):
                    if want != got:
                        self.fail(
                            f"{name} drifted at line {index}:\n"
                            f"  snapshot: {want!r}\n"
                            f"  rendered: {got!r}\n"
                            "If the change is intended, rerun with UPDATE_GOLDEN=1 "
                            "and review the diff."
                        )
                self.fail(
                    f"{name} changed length: snapshot {len(expected_lines)} lines, "
                    f"rendered {len(actual_lines)} lines; rerun with UPDATE_GOLDEN=1 "
                    "if intended."
                )

    def test_every_case_has_a_snapshot(self):
        for name in CASES:
            self.assertTrue(
                (GOLDEN / f"{name}.cfg").exists(),
                f"{name}.cfg is missing; run UPDATE_GOLDEN=1 python -m unittest "
                "tests.test_golden_bundles",
            )


if __name__ == "__main__":
    unittest.main()
