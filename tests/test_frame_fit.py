"""Measured frame fit check: conversions, warnings, manifest round trip and report."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from corexycfg.geometry import (
    ChamberItem,
    FRAME_PROFILES,
    ToolheadClearance,
    frame_cut_list,
    frame_fit,
)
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

    def test_required_opening_includes_travel_beyond_the_bed(self):
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=300,
            build_y=300,
            rail_travel_x=340,
            rail_travel_y=320,
            toolhead_width=100,
            toolhead_depth=100,
            margin=5,
        )
        self.assertEqual(fit.required_inner_x, 450)
        self.assertEqual(fit.required_inner_y, 430)

    def test_directional_toolhead_clearance_and_the_governing_toolhead(self):
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=300,
            build_y=300,
            inner_x=450,
            inner_y=450,
            toolheads=[
                ToolheadClearance("Stealthburner", 45, 45, 55, 45, 60),
                ToolheadClearance("Galileo", 40, 40, 50, 42, 55),
            ],
        )
        self.assertEqual(fit.required_inner_x, 390)
        self.assertEqual(fit.required_inner_y, 400)
        self.assertEqual(
            [entry["name"] for entry in fit.toolhead_needs],
            ["Stealthburner", "Galileo"],
        )
        self.assertEqual(fit.toolhead_needs[0]["required_x_mm"], 390)
        self.assertTrue(all(check["ok"] for check in fit.checks))

    def test_wall_equipment_consumes_opening_and_external_does_not(self):
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=300,
            build_y=300,
            inner_x=420,
            inner_y=420,
            toolheads=[ToolheadClearance("Toolhead", 45, 45, 45, 45)],
            chamber_items=[
                ChamberItem("PTC heater", "rear", 120, 60, 140),
                ChamberItem("Circulation fan", "left", 25, 120, 120, 2),
                ChamberItem("CPAP blower", "external", 120, 100, 80),
            ],
            margin=5,
        )
        self.assertEqual(fit.required_inner_x, 300 + 90 + 25 + 10)
        self.assertEqual(fit.required_inner_y, 300 + 90 + 60 + 10)
        self.assertEqual(fit.wall_service_mm, {"left": 25, "rear": 60})
        self.assertTrue(any("CPAP blower" in note for note in fit.notes))
        self.assertFalse(any("CPAP" in warning for warning in fit.warnings))

    def test_wall_length_height_and_floor_area_are_checked(self):
        fit = frame_fit(
            bed_x=300,
            bed_y=300,
            build_x=300,
            build_y=300,
            inner_x=420,
            inner_y=420,
            inner_z=460,
            chamber_items=[
                ChamberItem("Filter A", "rear", 300, 60, 500),
                ChamberItem("Filter B", "rear", 300, 60, 120),
                ChamberItem("Electronics", "floor", 300, 300, 100),
            ],
        )
        results = {check["label"]: check["ok"] for check in fit.checks}
        self.assertFalse(results["Rear wall length"])
        self.assertFalse(results["Chamber height"])
        self.assertTrue(results["Floor equipment footprint"])

    def test_invalid_toolhead_and_chamber_lines_are_rejected(self):
        with self.assertRaises(ValueError):
            ToolheadClearance.parse("Toolhead,45,45")
        with self.assertRaises(ValueError):
            ToolheadClearance.parse("Toolhead,-1,45,45,45")
        with self.assertRaises(ValueError):
            ChamberItem.parse("Filter,side,120,60,120")
        with self.assertRaises(ValueError):
            ChamberItem.parse("Filter,rear,0,60,120")

    def test_x_continuous_cut_list(self):
        cut = frame_cut_list(
            outer_x=480, outer_y=520, outer_z=500, extrusion_width=20,
            joint="x_continuous", gantry_x=440, gantry_y=480,
        )
        self.assertEqual(
            [(piece.name, piece.quantity, piece.length_mm) for piece in cut.pieces],
            [
                ("X rail, full width", 4, 480),
                ("Y rail, between X rails", 4, 480),
                ("Corner post", 4, 460),
            ],
        )
        self.assertEqual(cut.frame_total_mm, 5680)
        self.assertEqual(cut.measured_total_mm, 920)

    def test_y_continuous_and_corner_cube_cut_lists(self):
        y_cut = frame_cut_list(
            outer_x=480, outer_y=520, outer_z=500, extrusion_width=20,
            joint="y_continuous",
        )
        self.assertEqual(y_cut.pieces[0].length_mm, 520)
        self.assertEqual(y_cut.pieces[1].length_mm, 440)
        cube_cut = frame_cut_list(
            outer_x=480, outer_y=520, outer_z=500, extrusion_width=20,
            joint="corner_cube", corner_cube=20,
        )
        self.assertEqual(
            [piece.length_mm for piece in cube_cut.pieces], [440, 480, 460]
        )
        self.assertEqual(cube_cut.frame_total_mm, 5520)

    def test_a_rectangular_profile_changes_the_fitted_member_lengths(self):
        profile = FRAME_PROFILES["2040_upright"]
        cut = frame_cut_list(
            outer_x=480, outer_y=520, outer_z=500, extrusion_width=20,
            profile=profile, joint="x_continuous",
        )
        self.assertEqual(
            [piece.length_mm for piece in cut.pieces], [480, 480, 420]
        )
        self.assertEqual(cut.frame_total_mm, 5520)
        self.assertEqual(cut.profile, "2040_upright")
        self.assertEqual(cut.profile_dims, {
            "width_mm": 20, "depth_mm": 20, "height_mm": 40,
        })

    def test_cut_list_rejects_an_unknown_joint_or_too_large_cube(self):
        with self.assertRaises(ValueError):
            frame_cut_list(
                outer_x=480, outer_y=520, outer_z=500, extrusion_width=20,
                joint="miter",
            )
        with self.assertRaises(ValueError):
            frame_cut_list(
                outer_x=480, outer_y=520, outer_z=500, extrusion_width=20,
                joint="corner_cube", corner_cube=300,
            )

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
            frame_outer_y="520",
            frame_outer_z="500",
            frame_extrusion_width="20",
            frame_gantry_x="420",
            frame_gantry_y="480",
            frame_toolhead_clearances=[
                "Stealthburner,45,45,55,45,60",
                "Galileo,40,40,50,42,55",
            ],
            frame_chamber_items=[
                "PTC heater,rear,120,60,140,1",
                "Carbon filter,rear,120,60,120,1",
                "CPAP blower,external,120,100,80,1",
            ],
            frame_margin="5",
            frame_joint="x_continuous",
        )

    def test_resolved_values_are_normalised(self):
        self.assertEqual(self.selection.frame_outer_x, "460")
        self.assertEqual(self.selection.frame_margin, "5")
        self.assertEqual(
            self.selection.frame_fit["inner_mm"],
            {"x": 420.0, "y": 480.0, "z": 460.0},
        )
        self.assertTrue(
            all(check["ok"] for check in self.selection.frame_fit["checks"])
        )
        self.assertEqual(self.selection.frame_cut["frame_total_mm"], 5600.0)

    def test_manifest_round_trip_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            manifest = write_bundle(self.selection, bundle, TODAY)
            self.assertTrue((bundle / "FRAME_FIT.md").exists())
            self.assertTrue((bundle / "CUT_LIST.md").exists())
            self.assertIn("Frame fit check", render_frame_fit_md(self.selection))
            self.assertIn("Extrusion cut list", (bundle / "CUT_LIST.md").read_text(encoding="utf-8"))
            self.assertEqual(
                manifest["selection"]["frame"]["outer_x"], "460"
            )
            self.assertEqual(manifest["selection"]["frame"]["joint"], "x_continuous")
            self.assertEqual(manifest["selection"]["frame"]["profile"], "")
            self.assertFalse(manifest["selection"]["frame"]["derive"])
            restored = selection_from_manifest(self.catalog, manifest)
        self.assertEqual(restored.frame_fit, self.selection.frame_fit)
        self.assertEqual(restored.frame_cut, self.selection.frame_cut)
        for field in (
            "frame_outer_x", "frame_outer_y", "frame_inner_x", "frame_inner_y",
            "frame_outer_z", "frame_inner_z",
            "frame_rail_x", "frame_rail_y", "frame_gantry_x", "frame_gantry_y",
            "frame_toolhead_width", "frame_toolhead_depth",
            "frame_toolhead_clearances", "frame_chamber_items",
            "frame_joint", "frame_corner_cube", "frame_cut",
            "frame_profile", "frame_derive",
            "frame_extrusion_width", "frame_margin",
        ):
            self.assertEqual(getattr(restored, field), getattr(self.selection, field))

    def test_regenerating_without_measurements_removes_the_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            write_bundle(self.selection, bundle, TODAY)
            self.assertTrue((bundle / "FRAME_FIT.md").exists())
            self.assertTrue((bundle / "CUT_LIST.md").exists())
            plain = self.catalog.resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None
            )
            write_bundle(plain, bundle, TODAY)
            self.assertFalse((bundle / "FRAME_FIT.md").exists())
            self.assertFalse((bundle / "CUT_LIST.md").exists())

    def test_a_derived_cut_list_uses_the_required_opening(self):
        derived = self.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            frame_inner_z="460",
            frame_derive=True,
            frame_profile="2020",
            frame_toolhead_clearances=["Stealthburner,45,45,55,45,60"],
            frame_margin="5",
        )
        self.assertTrue(derived.frame_cut["derived"])
        self.assertEqual(derived.frame_cut["profile"], "2020")
        self.assertEqual(
            derived.frame_cut["outer_mm"], {"x": 440.0, "y": 450.0, "z": 500.0}
        )
        self.assertEqual(
            [piece["length_mm"] for piece in derived.frame_cut["pieces"]],
            [440, 410, 460],
        )
        with tempfile.TemporaryDirectory() as tmp:
            manifest = write_bundle(derived, Path(tmp), TODAY)
            restored = selection_from_manifest(self.catalog, manifest)
        self.assertEqual(restored.frame_cut, derived.frame_cut)
        self.assertTrue(restored.frame_derive)
        self.assertEqual(restored.frame_profile, "2020")

    def test_a_bad_frame_measurement_is_a_config_error(self):
        with self.assertRaises(ConfigError):
            self.catalog.resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
                frame_outer_x="400", frame_inner_x="400",
            )
        with self.assertRaises(ConfigError):
            self.catalog.resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
                frame_joint="miter",
            )


if __name__ == "__main__":
    unittest.main()
