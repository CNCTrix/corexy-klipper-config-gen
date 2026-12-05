"""Measured frame fit check: conversions, warnings, manifest round trip and report."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from corexycfg.geometry import frame_fit
from corexycfg.model import Catalog, ConfigError
from corexycfg.render import render_frame_fit_md
from generate import selection_from_manifest, write_bundle

TODAY = "2026-12-05"


class FrameFitMathTests(unittest.TestCase):
    def test_outer_and_inner_convert_with_the_extrusion_width(self):
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=300,
            build_y=300,
            outer_x=440,
            outer_y=440,
            extrusion_width=20,
        )
        self.assertEqual(fit.inner_x, 400)
        self.assertEqual(fit.inner_y, 400)
        self.assertEqual(fit.outer_x, 440)

    def test_inner_can_produce_the_outer_envelope(self):
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=300,
            build_y=300,
            inner_x=400,
            inner_y=400,
            extrusion_width=20,
        )
        self.assertEqual(fit.outer_x, 440)

    def test_supplied_outer_and_inner_check_each_other(self):
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=300,
            build_y=300,
            outer_x=440,
            inner_x=400,
            extrusion_width=20,
        )
        self.assertEqual(fit.warnings, [])
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=300,
            build_y=300,
            outer_x=460,
            inner_x=400,
            extrusion_width=20,
        )
        self.assertTrue(any("check the measurements" in warning for warning in fit.warnings))

    def test_clearance_uses_bed_build_toolhead_and_both_margins(self):
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=320,
            build_y=300,
            inner_x=440,
            inner_y=440,
            toolhead_width=100,
            toolhead_depth=100,
            margin=5,
        )
        self.assertEqual(fit.required_inner_x, 430)
        self.assertEqual(fit.required_inner_y, 410)
        self.assertTrue(all(check["ok"] for check in fit.checks))

    def test_a_small_opening_warns_instead_of_inventing_a_frame(self):
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=300,
            build_y=300,
            inner_x=360,
            inner_y=360,
            toolhead_width=100,
            toolhead_depth=100,
        )
        self.assertFalse(all(check["ok"] for check in fit.checks))
        self.assertTrue(any("Frame inner X" in warning for warning in fit.warnings))
        self.assertTrue(any("Frame inner Y" in warning for warning in fit.warnings))

    def test_rail_travel_and_gantry_are_checked_separately(self):
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=300,
            build_y=300,
            inner_x=400,
            inner_y=400,
            rail_travel_x=290,
            rail_travel_y=300,
            gantry_x=390,
            gantry_y=400,
        )
        results = {check["label"]: check["ok"] for check in fit.checks}
        self.assertFalse(results["Rail travel X"])
        self.assertTrue(results["Rail travel Y"])
        self.assertFalse(results["X gantry cut length"])
        self.assertTrue(results["Y gantry cut length"])

    def test_no_measurements_means_no_report(self):
        self.assertIsNone(
            frame_fit(bed_x=300, bed_y=300, build_x=300, build_y=300)
        )

    def test_invalid_measurements_are_rejected(self):
        with self.assertRaises(ValueError):
            frame_fit(
                bed_x=300, bed_y=300, build_x=300, build_y=300,
                outer_x=400, inner_x=400, extrusion_width=20,
            )
        with self.assertRaises(ValueError):
            frame_fit(
                bed_x=300, bed_y=300, build_x=300, build_y=300,
                inner_x=400, margin=-1,
            )


class FrameFitSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.selection = cls.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            frame_outer_x="460",
            frame_outer_y="460",
            frame_extrusion_width="20",
            frame_gantry_x="420",
            frame_gantry_y="420",
            frame_toolhead_width="100",
            frame_toolhead_depth="100",
            frame_margin="5",
        )

    def test_resolved_values_are_normalised(self):
        self.assertEqual(self.selection.frame_outer_x, "460")
        self.assertEqual(self.selection.frame_margin, "5")
        self.assertEqual(self.selection.frame_fit["inner_mm"], {"x": 420.0, "y": 420.0})
        self.assertTrue(
            all(check["ok"] for check in self.selection.frame_fit["checks"])
        )

    def test_manifest_round_trip_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            manifest = write_bundle(self.selection, bundle, TODAY)
            self.assertTrue((bundle / "FRAME_FIT.md").exists())
            self.assertIn("Frame fit check", render_frame_fit_md(self.selection))
            self.assertEqual(
                manifest["selection"]["frame"]["outer_x"], "460"
            )
            restored = selection_from_manifest(self.catalog, manifest)
        self.assertEqual(restored.frame_fit, self.selection.frame_fit)
        for field in (
            "frame_outer_x", "frame_outer_y", "frame_inner_x", "frame_inner_y",
            "frame_rail_x", "frame_rail_y", "frame_gantry_x", "frame_gantry_y",
            "frame_toolhead_width", "frame_toolhead_depth",
            "frame_extrusion_width", "frame_margin",
        ):
            self.assertEqual(getattr(restored, field), getattr(self.selection, field))

    def test_regenerating_without_measurements_removes_the_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            write_bundle(self.selection, bundle, TODAY)
            self.assertTrue((bundle / "FRAME_FIT.md").exists())
            plain = self.catalog.resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None
            )
            write_bundle(plain, bundle, TODAY)
            self.assertFalse((bundle / "FRAME_FIT.md").exists())

    def test_a_bad_frame_measurement_is_a_config_error(self):
        with self.assertRaises(ConfigError):
            self.catalog.resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
                frame_outer_x="400", frame_inner_x="400",
            )


if __name__ == "__main__":
    unittest.main()
