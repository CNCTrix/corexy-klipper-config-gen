"""Run with: python -m unittest discover -s tests -v"""

from __future__ import annotations

import contextlib
import io
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from generate import (
    MANIFEST_SCHEMA_VERSION,
    build_parser,
    main,
    resolve_args,
    selection_from_manifest,
    write_bundle,
)
from corexycfg.model import Catalog, ConfigError
from corexycfg.render import render_firmware_md, render_printer_cfg, render_verify_md
from corexycfg.validate import validate_config


class GeneratorTests(unittest.TestCase):
    def test_strict_fails_while_placeholders_remain(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = [
                "--printer", "flying_gantry", "--bed", "300",
                "--board", "octopus_v1_1", "--out", str(Path(tmp) / "b"),
            ]
            self.assertEqual(main(base), 0)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(main(base + ["--strict"]), 1)
            config = (Path(tmp) / "b" / "printer.cfg").read_text(encoding="utf-8")
            self.assertRegex(config, r"REPLACE_WITH[A-Z_]*")
            self.assertIn("REPLACE_WITH", err.getvalue())

    def test_strict_refuses_the_matrix(self):
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(err):
            self.assertEqual(
                main(["--matrix", "--strict", "--out", str(Path(tmp) / "m")]), 2
            )
        self.assertIn("--strict", err.getvalue())

    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.today = "2026-11-28"

    def select(self, **overrides):
        args = build_parser().parse_args(
            [
                "--printer", overrides.get("printer", "flying_gantry"),
                "--bed", str(overrides.get("bed", 300)),
                "--board", overrides.get("board", "octopus_v1_1"),
            ]
        )
        if "revision" in overrides:
            args.revision = overrides["revision"]
        if "variant" in overrides:
            args.variant = overrides["variant"]
        if "firmware" in overrides:
            args.firmware = overrides["firmware"]
        return resolve_args(self.catalog, args)

    def test_manifest_records_the_schema_version(self):
        selection = self.select()
        with tempfile.TemporaryDirectory() as tmp:
            manifest = write_bundle(selection, Path(tmp), self.today)
            stored = json.loads(
                (Path(tmp) / "manifest.json").read_text(encoding="utf-8")
            )
        self.assertEqual(manifest["schema_version"], MANIFEST_SCHEMA_VERSION)
        self.assertEqual(stored["schema_version"], MANIFEST_SCHEMA_VERSION)
        self.assertEqual(stored["schema_version"], 1)
        for key in ("generator_version", "generated_on", "selection",
                    "pin_data_confidence", "sources", "validation", "provenance"):
            self.assertIn(key, stored)
        provenance = stored["provenance"]
        self.assertEqual(len(provenance["klipper"]), 40)
        self.assertEqual(len(provenance["data_sha256"]), 64)

    def test_flying_gantry_300_octopus_geometry(self):
        selection = self.select()
        config = render_printer_cfg(selection, self.today)
        self.assertIn("kinematics: corexy", config)
        self.assertIn("position_endstop: 300", config)
        self.assertIn("position_max: 260", config)
        self.assertIn("-60,-10", config)
        self.assertIn("360,370", config)
        self.assertIn("50,225", config)
        self.assertIn("[quad_gantry_level]", config)
        self.assertIn("QUAD_GANTRY_LEVEL", config)
        self.assertIn("[tmc2209 stepper_z]", config)
        self.assertIn("[tmc2209 extruder]", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_moving_bed_350_z_tilt_geometry(self):
        selection = self.select(printer="moving_bed", bed=350, board="kraken")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("[z_tilt]", config)
        self.assertIn("z_positions:", config)
        self.assertIn("-66,11", config)
        self.assertIn("416,11", config)
        self.assertIn("320,5", config)
        self.assertIn("position_max: 250", config)
        self.assertIn("Z_TILT_ADJUST", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_kraken_uses_tmc5160_software_spi(self):
        selection = self.select(board="kraken")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("[tmc5160 stepper_x]", config)
        self.assertIn("spi_software_sclk_pin: PC6", config)
        self.assertIn("sense_resistor: 0.022", config)
        self.assertIn("sense_resistor: 0.075", config)

    def test_m8p_v2_firmware_is_h723(self):
        selection = self.select(board="manta_m8p_v2_0", bed=300)
        self.assertEqual(selection.firmware["mcu"], "STM32H723")
        firmware_md = render_firmware_md(selection)
        self.assertIn("STM32H723", firmware_md)
        self.assertIn("8KiB", firmware_md)

    def test_octopus_pro_v1_0_variant_selection(self):
        selection = self.select(board="octopus_pro_v1_0", firmware="h723_25mhz")
        self.assertEqual(selection.firmware["mcu"], "STM32H723")
        report = validate_config(render_printer_cfg(selection, self.today), selection)
        self.assertTrue(any("chip marking" in warning for warning in report.warnings))

    def test_leviathan_is_verified_against_ldo(self):
        selection = self.select(board="leviathan_v1_2")
        config = render_printer_cfg(selection, self.today)
        self.assertIn("confidence: verified", config)
        self.assertIn("[tmc5160 stepper_x]", config)
        self.assertIn("spi_bus: spi4", config)
        self.assertIn("uart_pin: PD0", config)
        self.assertIn("sensor_pin: PA1", config)
        self.assertIn("sensor_pin: PA2", config)
        report = validate_config(config, selection)
        self.assertFalse(any("not verified" in warning for warning in report.warnings))

    def test_bad_selection_raises(self):
        custom = self.catalog.resolve("flying_gantry", "r2_d", "500", "octopus_v1_1", None, None)
        self.assertTrue(custom.custom_bed)
        self.assertEqual(custom.build_x, "500")
        with self.assertRaises(ConfigError):
            self.catalog.resolve("flying_gantry", "r2_d", "abc", "octopus_v1_1", None, None)
        with self.assertRaises(ConfigError):
            self.catalog.resolve("flying_gantry", "r2_d", "300", "nonexistent", None, None)
        for build in ("abc", "0", "-5"):
            with self.assertRaises(ConfigError):
                self.catalog.resolve(
                    "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
                    build_x=build,
                )
        with self.assertRaises(ConfigError):
            self.catalog.resolve(
                "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
                probe_x_offset="not-a-number",
            )

    def test_build_area_overrides(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            build_x="320", build_y="310", build_z="280",
        )
        config = render_printer_cfg(selection, self.today)
        self.assertIn("Build area: 320 x 310 x 280 mm", config)
        x_section = config.split("[stepper_x]")[1].split("[")[0]
        y_section = config.split("[stepper_y]")[1].split("[")[0]
        z_section = config.split("[stepper_z]")[1].split("[")[0]
        self.assertIn("position_max: 320", x_section)
        self.assertIn("position_max: 310", y_section)
        self.assertIn("position_max: 280", z_section)
        self.assertIn("derived from the custom build dimensions", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_smaller_build_derives_leveling_points(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            build_x="240", build_y="240",
        )
        config = render_printer_cfg(selection, self.today)
        self.assertIn("   48,24", config)
        self.assertIn("   192,168", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_validator_rejects_bad_leveling_and_safe_z(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None
        )
        config = render_printer_cfg(selection, self.today)
        bad_points = config.replace("   50,25", "   500,25", 1)
        report = validate_config(bad_points, selection)
        self.assertTrue(any("outside the bed" in error for error in report.errors))
        bad_safe = config.replace(
            "home_xy_position: 150,150", "home_xy_position: 500,150", 1
        )
        report = validate_config(bad_safe, selection)
        self.assertTrue(any("home_xy_position" in error and "outside" in error for error in report.errors))

    def test_validator_checks_mesh_bounds(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None
        )
        config = render_printer_cfg(selection, self.today)
        self.assertIn("mesh_min: 10,35", config)
        self.assertIn("probe_count: 5,5", config)
        self.assertEqual(validate_config(config, selection).errors, [])
        inverted = config.replace("mesh_min: 10,35", "mesh_min: 290,35")
        self.assertTrue(any(
            "mesh_min must be smaller" in error
            for error in validate_config(inverted, selection).errors
        ))
        outside = config.replace("mesh_max: 290,290", "mesh_max: 390,290")
        self.assertTrue(any(
            "mesh_max" in error and "outside the" in error
            for error in validate_config(outside, selection).errors
        ))
        counts = config.replace("probe_count: 5,5", "probe_count: 1,5")
        self.assertTrue(any(
            "probe_count" in error for error in validate_config(counts, selection).errors
        ))

    def test_mesh_handles_negative_probe_offset(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            probe_y_offset="-10",
        )
        config = render_printer_cfg(selection, self.today)
        self.assertIn("mesh_min: 10,10", config)
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_no_probe_rejects_mesh_section(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            probe_id="none",
        )
        config = render_printer_cfg(selection, self.today)
        report = validate_config(
            config + "\n[bed_mesh]\nmesh_min: 10,10\nmesh_max: 200,200\n", selection
        )
        self.assertTrue(any("no Z probe is fitted" in error for error in report.errors))

    def test_custom_bed_derives_geometry(self):
        selection = self.catalog.resolve("moving_bed", "r2", "400", "kraken", None, None)
        config = render_printer_cfg(selection, self.today)
        self.assertIn("Bed: 400mm", config)
        self.assertIn("geometry is derived from the build dimensions", config)
        self.assertIn("   200,452", config)
        self.assertIn("   370,5", config)
        self.assertIn("position_max: 400", config.split("[stepper_x]")[1].split("[")[0])
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_custom_flying_printer_derives_geometry_from_build(self):
        selection = self.catalog.resolve(
            "custom_flying", "custom", "400", "octopus_v1_1", None, None,
            build_x="420", build_y="380", build_z="350",
        )
        config = render_printer_cfg(selection, self.today)
        self.assertIn("   480,450", config)
        self.assertIn("   350,305", config)
        self.assertIn("position_max: 420", config.split("[stepper_x]")[1].split("[")[0])
        self.assertEqual(validate_config(config, selection).errors, [])

    def test_custom_moving_printer_supports_two_three_and_four_z(self):
        for motors, expected in ((2, 2), (3, 3), (4, 4)):
            selection = self.catalog.resolve(
                "custom_moving", "custom", "350", "octopus_v1_1", None, None,
                z_motors=motors,
            )
            config = render_printer_cfg(selection, self.today)
            section = config.split("[z_tilt]")[1].split("[")[0]
            self.assertEqual(section.count(","), expected * 2)
            self.assertEqual(validate_config(config, selection).errors, [])

    def test_geometry_overrides_round_trip_through_manifest(self):
        selection = self.catalog.resolve(
            "custom_flying", "custom", "300", "octopus_v1_1", None, None,
            gantry_corners="-50,-10;350,360",
            level_points="60,30;60,260;240,260;240,30",
        )
        with tempfile.TemporaryDirectory() as tmp:
            manifest = write_bundle(selection, Path(tmp), self.today)
            stored = json.loads((Path(tmp) / "manifest.json").read_text(encoding="utf-8"))
        geometry = stored["selection"]["geometry"]
        self.assertEqual(geometry["gantry_corners"], ["-50,-10", "350,360"])
        self.assertEqual(geometry["points"][0], "60,30")
        restored = selection_from_manifest(self.catalog, manifest)
        self.assertEqual(restored.geometry["gantry_corners"][0], "-50,-10")
        self.assertIn("   240,30", render_printer_cfg(restored, self.today))

    def test_geometry_overrides_validate_pair_counts(self):
        with self.assertRaises(ConfigError):
            self.catalog.resolve(
                "custom_flying", "custom", "300", "octopus_v1_1", None, None,
                gantry_corners="-50,-10",
            )
        with self.assertRaises(ConfigError):
            self.catalog.resolve(
                "custom_moving", "custom", "300", "octopus_v1_1", None, None,
                z_positions="0,0;300,0",
            )
        with self.assertRaises(ConfigError):
            self.catalog.resolve(
                "custom_moving", "custom", "300", "octopus_v1_1", None, None,
                gantry_corners="-50,-10;350,360",
            )

    def test_validator_rejects_degenerate_leveling_geometry(self):
        gantry = self.catalog.resolve(
            "custom_flying", "custom", "300", "octopus_v1_1", None, None,
            gantry_corners="-50,-10;350,-10",
        )
        report = validate_config(render_printer_cfg(gantry, self.today), gantry)
        self.assertTrue(any("zero area" in error for error in report.errors))

        collinear = self.catalog.resolve(
            "custom_moving", "custom", "300", "octopus_v1_1", None, None,
            z_positions="0,0;150,0;300,0",
        )
        report = validate_config(render_printer_cfg(collinear, self.today), collinear)
        self.assertTrue(any("collinear" in error for error in report.errors))

        duplicate = self.catalog.resolve(
            "custom_moving", "custom", "300", "octopus_v1_1", None, None,
            z_positions="0,0;0,0;300,0",
        )
        report = validate_config(render_printer_cfg(duplicate, self.today), duplicate)
        self.assertTrue(any("distinct" in error for error in report.errors))

    def test_verify_md_lists_derived_qgl_geometry_and_checks(self):
        selection = self.catalog.resolve(
            "custom_flying", "custom", "400", "octopus_v1_1", None, None,
            build_x="420", build_y="380", build_z="350",
        )
        verify = render_verify_md(selection)
        self.assertIn("## Leveling geometry", verify)
        self.assertIn("### Gantry corners", verify)
        self.assertIn("| 1 | -60 | -10 |", verify)
        self.assertIn("| 2 | 480 | 450 |", verify)
        for pair in selection.geometry["points"]:
            x, y = pair.split(",")
            self.assertIn(f"| {x} | {y} |", verify)
        self.assertIn("derived from the build dimensions", verify)
        self.assertIn(
            f"--from-manifest out/{selection.slug}/manifest.json --out out/{selection.slug}",
            verify,
        )
        self.assertIn("`QUAD_GANTRY_LEVEL`", verify)
        self.assertIn("`PROBE_ACCURACY SAMPLES=10`", verify)
        self.assertIn("`BED_MESH_CALIBRATE`", verify)
        self.assertIn("retry_tolerance", verify)

    def test_verify_md_lists_z_positions_for_each_z_motor(self):
        selection = self.catalog.resolve(
            "custom_moving", "custom", "350", "octopus_v1_1", None, None,
            z_motors=3,
        )
        verify = render_verify_md(selection)
        self.assertIn("### Z positions", verify)
        self.assertNotIn("### Gantry corners", verify)
        for pair in selection.geometry["z_positions"]:
            x, y = pair.split(",")
            self.assertIn(f"| {x} | {y} |", verify)
        self.assertIn("| Z2 |", verify)
        self.assertIn("`Z_TILT_ADJUST`", verify)

    def test_verify_md_marks_measured_geometry_and_matches_printer_cfg(self):
        selection = self.catalog.resolve(
            "custom_flying", "custom", "300", "octopus_v1_1", None, None,
            gantry_corners="-50,-10;350,360",
            level_points="60,30;60,260;240,260;240,30",
        )
        verify = render_verify_md(selection)
        self.assertIn("| 1 | -50 | -10 |", verify)
        self.assertIn("| 2 | 350 | 360 |", verify)
        self.assertIn("| 1 | 60 | 30 |", verify)
        self.assertIn("Gantry corners: measured override.", verify)
        self.assertIn("Probe points: measured override.", verify)
        self.assertIn('--gantry-corners "-50,-10;350,360"', verify)
        self.assertIn(
            '--level-points "60,30;60,260;240,260;240,30"', verify
        )
        config = render_printer_cfg(selection, self.today)
        for pair in selection.geometry["gantry_corners"]:
            self.assertIn(f"   {pair}", config)
        for pair in selection.geometry["points"]:
            self.assertIn(f"   {pair}", config)

    def test_verify_md_regeneration_command_reproduces_a_custom_build(self):
        selection = self.catalog.resolve(
            "custom_moving", "custom", "350", "octopus_v1_1", None, None,
            build_x="420", build_y="380", build_z="400",
            z_motors=2,
        )
        verify = render_verify_md(selection)
        section = verify.split("### Check the values against the frame", 1)[1]
        measured, rebuild = (
            block.strip()
            for block in section.split("```sh")[1:]
        )
        measured = measured.split("```")[0].strip()
        rebuild = rebuild.split("```")[0].strip()
        # One line each: a `\` continuation breaks in cmd and PowerShell.
        for command in (measured, rebuild):
            self.assertNotIn("\\", command)
            self.assertNotIn("\n", command)
        expected = f"--from-manifest out/{selection.slug}/manifest.json --out out/{selection.slug}"
        self.assertIn(expected, measured)
        self.assertIn(expected, rebuild)
        # The manifest carries the build dimensions and the Z motor count; the
        # coordinate flags carry this selection's leveling geometry.
        self.assertIn(
            '--z-positions "' + ";".join(selection.geometry["z_positions"]) + '"',
            measured,
        )
        self.assertIn(
            '--level-points "' + ";".join(selection.geometry["points"]) + '"',
            measured,
        )
        for flag in ("--z-positions", "--level-points"):
            self.assertNotIn(flag, rebuild)

    def test_verify_md_printed_command_rebuilds_the_config(self):
        selection = self.catalog.resolve(
            "custom_moving", "custom", "350", "octopus_v1_1", None, None,
            build_x="420", build_y="380", build_z="400",
            z_motors=2,
            toolhead_id="btt_ebb36_gen2",
            connection="usb",
            probe_id="klicky",
        )
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "bundle"
            write_bundle(selection, bundle, self.today)
            verify = (bundle / "VERIFY.md").read_text(encoding="utf-8")
            section = verify.split("### Check the values against the frame", 1)[1]
            command = section.split("```sh", 1)[1].split("```", 1)[0].strip()
            result = subprocess.run(
                [sys.executable, *shlex.split(command)[1:]],
                cwd=Path(__file__).resolve().parent.parent,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rebuilt = (bundle / "printer.cfg").read_text(encoding="utf-8")
        expected = render_printer_cfg(selection, self.today)

        def without_date(text: str) -> str:
            return "\n".join(
                line for line in text.splitlines() if not line.startswith("# Generated")
            )

        self.assertEqual(without_date(rebuilt), without_date(expected))

    def test_every_profile_gets_leveling_geometry_and_checks(self):
        for printer_id, printer in self.catalog.printers.items():
            for bed in printer["sizes"]:
                selection = self.catalog.resolve(
                    printer_id, printer["revisions"][0]["id"], bed,
                    "octopus_v1_1", None, None,
                )
                verify = render_verify_md(selection)
                self.assertIn("## Leveling geometry", verify, selection.slug)
                self.assertIn("### Probe points", verify, selection.slug)
                self.assertIn("Convergence and acceptance", verify, selection.slug)

    def test_machine_overrides_render_and_round_trip(self):
        selection = self.catalog.resolve(
            "custom_flying", "custom", "300", "octopus_v1_1", None, None,
            z_rotation_distance="4",
            z_gear_ratio="2:1",
            max_velocity="500",
            max_accel="8000",
            max_z_velocity="20",
            max_z_accel="400",
            square_corner_velocity="8",
        )
        config = render_printer_cfg(selection, self.today)
        printer = config.split("[printer]")[1].split("[")[0]
        z = config.split("[stepper_z]")[1].split("[")[0]
        self.assertIn("max_velocity: 500", printer)
        self.assertIn("max_accel: 8000", printer)
        self.assertIn("max_z_velocity: 20", printer)
        self.assertIn("max_z_accel: 400", printer)
        self.assertIn("square_corner_velocity: 8", printer)
        self.assertIn("rotation_distance: 4", z)
        self.assertIn("gear_ratio: 2:1", z)
        self.assertEqual(validate_config(config, selection).errors, [])

        with tempfile.TemporaryDirectory() as tmp:
            manifest = write_bundle(selection, Path(tmp), self.today)
            stored = json.loads((Path(tmp) / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["selection"]["machine"]["z_rotation_distance"], "4")
        restored = selection_from_manifest(self.catalog, manifest)
        self.assertEqual(restored.defaults["z_rotation_distance"], "4")
        self.assertEqual(restored.defaults["z_gear_ratio"], "2:1")
        self.assertEqual(restored.defaults["max_accel"], "8000")

    def test_z_gear_ratio_none_removes_the_profile_ratio(self):
        selection = self.catalog.resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            z_gear_ratio="none",
        )
        z = render_printer_cfg(selection, self.today).split("[stepper_z]")[1].split("[")[0]
        self.assertNotIn("gear_ratio:", z)

    def test_machine_overrides_are_validated(self):
        for options in (
            {"z_rotation_distance": "0"},
            {"z_rotation_distance": "abc"},
            {"z_gear_ratio": "80-16"},
            {"max_velocity": "0"},
            {"max_accel": "fast"},
            {"max_z_velocity": "-5"},
            {"max_z_accel": "0"},
            {"square_corner_velocity": "-1"},
        ):
            with self.assertRaises(ConfigError):
                self.catalog.resolve(
                    "custom_moving", "custom", "300", "octopus_v1_1", None, None,
                    **options,
                )

    def test_cli_passes_machine_and_geometry_overrides(self):
        args = build_parser().parse_args([
            "--printer", "custom_moving", "--bed", "300",
            "--board", "octopus_v1_1",
            "--z-rotation-distance", "4", "--z-gear-ratio", "1:1",
            "--max-velocity", "450", "--max-accel", "6000",
            "--z-positions", "0,0;150,352;300,0",
            "--level-points", "30,5;150,245;270,5",
        ])
        selection = resolve_args(self.catalog, args)
        self.assertEqual(selection.defaults["z_rotation_distance"], "4")
        self.assertEqual(selection.defaults["z_gear_ratio"], "1:1")
        self.assertEqual(selection.defaults["max_velocity"], "450")
        self.assertEqual(selection.geometry["z_positions"], ["0,0", "150,352", "300,0"])

    def test_notes_are_generated(self):
        selection = self.select(bed=300)
        verify = render_verify_md(selection)
        self.assertIn("PROBE_CALIBRATE", verify)
        self.assertIn("FIRMWARE_RESTART", verify)
        self.assertIn("300mm", verify)

    def test_full_matrix_renders_without_structural_errors(self):
        checked = 0
        for printer_id, printer in self.catalog.printers.items():
            for revision in printer["revisions"]:
                for bed in printer["sizes"]:
                    for board_id, board in self.catalog.boards.items():
                        for firmware in board["firmware_options"]:
                            max_z = int(board.get("z_motors_max", 4))
                            if max_z < int(printer["z_motors"]) or board.get("shared_sockets"):
                                # A 5-socket board such as the M5P cannot serve a
                                # 4-Z printer; only test the printers it fits.
                                if max_z not in [int(z) for z in printer.get("z_motor_options", [])]:
                                    continue
                                selection = self.catalog.resolve(
                                    printer_id,
                                    revision["id"],
                                    bed,
                                    board_id,
                                    board["variants"][0]["id"],
                                    firmware["id"],
                                    z_motors=max_z,
                                    toolhead_id="btt_ebb_sb2209_usb",
                                    connection="usb",
                                )
                            else:
                                selection = self.catalog.resolve(
                                    printer_id,
                                    revision["id"],
                                    bed,
                                    board_id,
                                    board["variants"][0]["id"],
                                    firmware["id"],
                                )
                            config = render_printer_cfg(selection, self.today)
                            report = validate_config(config, selection)
                            self.assertEqual(
                                report.errors,
                                [],
                                f"errors for {selection.slug}: {report.errors}",
                            )
                            checked += 1
        self.assertGreater(checked, 200)


if __name__ == "__main__":
    unittest.main()
