"""Regenerate a bundle from its own manifest.json."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from generate import (
    MANIFEST_SCHEMA_VERSION,
    main,
    selection_from_manifest,
    write_bundle,
)
from corexycfg.model import Catalog, ConfigError
from corexycfg.render import render_printer_cfg

TODAY = "2026-12-03"


class FromManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def write_bundle(self, out_dir: Path, **overrides) -> dict:
        base = {
            "printer_id": "flying_gantry",
            "revision_id": "r2_d",
            "bed": "300",
            "board_id": "spider",
            "variant_id": None,
            "firmware_id": None,
        }
        selection = self.catalog.resolve(**{**base, **overrides})
        return write_bundle(selection, out_dir, TODAY)

    def test_round_trip_reproduces_the_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = self.write_bundle(
                Path(tmp),
                toolhead_id="btt_ebb36_42_can_v1_2",
                connection="can",
                can_adapter_id="fysetc_ucan",
                hotend_fan_id="hotend_4010",
            )
            original = (Path(tmp) / "printer.cfg").read_text(encoding="utf-8")
            self.assertEqual(manifest["selection"]["components"]["hotend_fan"], "hotend_4010")
            rebuilt = selection_from_manifest(self.catalog, manifest)
        self.assertEqual(render_printer_cfg(rebuilt, TODAY), original)
        self.assertEqual(rebuilt.can_adapter["id"], "fysetc_ucan")
        self.assertEqual(rebuilt.hotend_fan["id"], "hotend_4010")

    def test_manifest_records_the_accelerometer_it_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = self.write_bundle(
                Path(tmp),
                toolhead_id="btt_hermit_crab_can",
                connection="can",
                can_adapter_id="fysetc_ucan",
            )
            config = (Path(tmp) / "printer.cfg").read_text(encoding="utf-8")
        record = manifest["assumptions"]["toolhead_accelerometer"]
        self.assertEqual(record["axes_map"], "y,z,-x")
        self.assertIn("axes_map: y,z,-x", config)
        self.assertTrue(record["chip"])

    def test_geometry_flags_replace_the_manifest_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = self.write_bundle(
                Path(tmp),
                printer_id="moving_bed",
                revision_id="r2",
                bed="350",
                board_id="octopus_v1_1",
                build_x="420",
                build_y="380",
                z_motors=2,
            )
            rebuilt = selection_from_manifest(
                self.catalog,
                manifest,
                z_positions="0,100;420,100",
                level_points="40,100;380,100",
            )
            self.assertEqual(rebuilt.z_motors, 2)
            self.assertEqual(rebuilt.build_x, "420")
            self.assertEqual(rebuilt.geometry["z_positions"], ["0,100", "420,100"])
            self.assertEqual(rebuilt.geometry["points"], ["40,100", "380,100"])
            config = render_printer_cfg(rebuilt, TODAY)
            self.assertIn("0,100", config)
            self.assertIn("380,100", config)
            with self.assertRaises(ConfigError):
                selection_from_manifest(
                    self.catalog, manifest, z_positions="0,100;200,100;400,100"
                )

    def test_round_trip_restores_probe_and_homing_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = self.write_bundle(
                Path(tmp),
                board_id="octopus_v1_1",
                probe_id="bltouch",
                probe_pin="PA2",
                probe_control_pin="PA1",
                probe_x_offset="-5",
                probe_y_offset="30",
                xy_homing="sensorless",
                xy_diag_x="PG6",
                xy_diag_y="PG9",
                z_homing="endstop",
                z_endstop_x="125",
                z_endstop_y="125",
                bed_soak="180",
            )
            original = (Path(tmp) / "printer.cfg").read_text(encoding="utf-8")
            recorded = manifest["selection"]
            self.assertEqual(recorded["probe_pins"], {"sensor": "PA2", "control": "PA1"})
            self.assertEqual(recorded["probe_offsets"], {"x": "-5", "y": "30"})
            self.assertEqual(recorded["diag_pins"], {"x": "PG6", "y": "PG9"})
            self.assertEqual(recorded["z_endstop"], {"x": "125", "y": "125"})
            self.assertEqual(recorded["bed_soak"], 180)
            rebuilt = selection_from_manifest(self.catalog, manifest)
        self.assertEqual(render_printer_cfg(rebuilt, TODAY), original)

    def test_manifest_without_the_override_blocks_still_rebuilds(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = self.write_bundle(Path(tmp))
        for key in ("probe_offsets", "diag_pins", "z_endstop", "bed_soak"):
            manifest["selection"].pop(key, None)
        selection = selection_from_manifest(self.catalog, manifest)
        self.assertEqual(selection.xy_diag_x, "REPLACE_WITH_X_DIAG_PIN")
        self.assertEqual(selection.probe_x_offset, "0")

    def test_unknown_schema_version_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = self.write_bundle(Path(tmp))
        manifest["schema_version"] = MANIFEST_SCHEMA_VERSION + 1
        with self.assertRaises(ConfigError) as caught:
            selection_from_manifest(self.catalog, manifest)
        self.assertIn("schema_version", str(caught.exception))

    def test_retired_board_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = self.write_bundle(Path(tmp))
        manifest["selection"]["board"] = "retired_board"
        with self.assertRaises(ConfigError) as caught:
            selection_from_manifest(self.catalog, manifest)
        self.assertIn("retired_board", str(caught.exception))

    def test_cli_regenerates_a_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "first"
            manifest = self.write_bundle(source)
            target = Path(tmp) / "second"
            with contextlib.redirect_stdout(io.StringIO()):
                rc = main(
                    [
                        "--from-manifest",
                        str(source / "manifest.json"),
                        "--out",
                        str(target),
                        "--fail-on-errors",
                    ]
                )
            self.assertEqual(rc, 0)
            regenerated = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(regenerated["selection"], manifest["selection"])
            self.assertEqual(regenerated["schema_version"], MANIFEST_SCHEMA_VERSION)
            self.assertTrue((target / "printer.cfg").exists())
            self.assertTrue((target / "FIRMWARE.md").exists())
            self.assertTrue((target / "WIRING_AND_BOM.md").exists())

    def test_missing_manifest_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                rc = main(
                    [
                        "--from-manifest",
                        str(Path(tmp) / "missing.json"),
                        "--out",
                        str(Path(tmp) / "out"),
                    ]
                )
            self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
