"""End-to-end guards for every option, data field and manifest variable.

The other test modules check behaviour case by case. These tests check that
nothing in the wiring is orphaned: every CLI flag reaches the resolver, every
resolver option has a flag, every `Selection` field survives a manifest round
trip, and every key the renderer reads exists in every profile, size table,
board, toolhead, probe, adapter, design and component. A new option, data key
or flag that is added in one place and forgotten in another fails here.
"""

from __future__ import annotations

import contextlib
import dataclasses
import inspect
import io
import json
import re
import unittest
from pathlib import Path

from generate import (
    build_parser,
    main,
    resolve_args,
    selection_from_manifest,
    write_bundle,
)
from corexycfg.model import Catalog, ConfigError, awd_needs_toolhead
from corexycfg.render import render_firmware_md, render_printer_cfg, render_verify_md
from corexycfg.validate import validate_config

ROOT = Path(__file__).resolve().parent.parent
TODAY = "2026-12-03"

# Every ``Catalog.resolve`` parameter and the flag that exposes it. A new
# parameter must be added here (and get a flag) or the test fails.
RESOLVE_FLAGS = {
    "printer_id": "--printer",
    "revision_id": "--revision",
    "bed": "--bed",
    "board_id": "--board",
    "variant_id": "--variant",
    "firmware_id": "--firmware",
    "toolhead_id": "--toolhead",
    "toolhead_variant_id": "--toolhead-variant",
    "connection": "--connection",
    "can_adapter_id": "--can-adapter",
    "toolhead_design_id": "--toolhead-design",
    "extruder_id": "--extruder",
    "hotend_id": "--hotend",
    "motor_id": "--motor",
    "fans_id": "--fans",
    "hotend_fan_id": "--hotend-fan",
    "rgb_id": "--rgb",
    "build_x": "--build-x",
    "build_y": "--build-y",
    "build_z": "--build-z",
    "starters": "--no-starters",
    "probe_id": "--probe",
    "probe_pin": "--probe-pin",
    "probe_control_pin": "--probe-control-pin",
    "probe_x_offset": "--probe-x-offset",
    "probe_y_offset": "--probe-y-offset",
    "xy_homing": "--xy-homing",
    "z_homing": "--z-homing",
    "xy_diag_x": "--xy-diag-x",
    "xy_diag_y": "--xy-diag-y",
    "z_endstop_x": "--z-endstop-x",
    "z_endstop_y": "--z-endstop-y",
    "bed_soak": "--bed-soak",
    "bed_power": "--bed-power",
    "bed_watts": "--bed-watts",
    "hotend_watts": "--hotend-watts",
    "psu_voltage": "--psu-voltage",
    "mains": "--mains",
    "enclosed": "--enclosed",
    "chamber_temp": "--chamber-temp",
    "xy_motor_mount": "--xy-motor-mount",
    "bed_thermistor": "--bed-thermistor",
    "xy_pulley": "--xy-pulley",
    "filament": "--filament",
    "z_motors": "--z-motors",
    "xy_drive": "--xy-drive",
    "gantry_corners": "--gantry-corners",
    "z_positions": "--z-positions",
    "level_points": "--level-points",
    "z_rotation_distance": "--z-rotation-distance",
    "z_gear_ratio": "--z-gear-ratio",
    "max_velocity": "--max-velocity",
    "max_accel": "--max-accel",
    "max_z_velocity": "--max-z-velocity",
    "max_z_accel": "--max-z-accel",
    "square_corner_velocity": "--square-corner-velocity",
    "motor_x": "--x-motor",
    "motor_y": "--y-motor",
    "motor_z": "--z-motor",
    "rated_x": "--x-rated-current",
    "rated_y": "--y-rated-current",
    "rated_z": "--z-rated-current",
    "frame_outer_x": "--frame-outer-x",
    "frame_outer_y": "--frame-outer-y",
    "frame_outer_z": "--frame-outer-z",
    "frame_inner_x": "--frame-inner-x",
    "frame_inner_y": "--frame-inner-y",
    "frame_inner_z": "--frame-inner-z",
    "frame_rail_x": "--rail-travel-x",
    "frame_rail_y": "--rail-travel-y",
    "frame_gantry_x": "--gantry-x",
    "frame_gantry_y": "--gantry-y",
    "frame_toolhead_width": "--toolhead-width",
    "frame_toolhead_depth": "--toolhead-depth",
    "frame_toolhead_clearances": "--toolhead-clearance",
    "frame_chamber_items": "--chamber-item",
    "frame_joint": "--frame-joint",
    "frame_corner_cube": "--frame-corner-cube",
    "frame_profile": "--frame-profile",
    "frame_derive": "--frame-derive",
    "frame_extrusion_width": "--extrusion-width",
    "frame_margin": "--frame-margin",
}

REQUIRED_DATA_KEYS = {
    "boards": {
        "id", "name", "pins", "driver", "can", "variants", "firmware_options",
        "confidence", "sources",
    },
    "toolheads": {
        "id", "name", "manufacturer", "connections", "pins", "driver",
        "firmware", "confidence", "sources",
    },
    "probes": {"id", "name", "section", "x_offset", "y_offset", "uses_pin"},
    "can_adapters": {"id", "name", "manufacturer", "mcu", "firmware", "sources"},
    "designs": {
        "id", "name", "designer", "url", "license", "printers", "typical_fans",
        "source_list",
    },
}

REQUIRED_COMPONENT_KEYS = {
    "extruders": {"rotation_distance", "gear_ratio", "run_current", "full_steps_per_rotation"},
    "hotends": {"thermistor", "max_temp", "nozzle_diameter"},
    "motors": {"run_current", "full_steps_per_rotation"},
    "fans": {"count"},
    "hotend_fans": {"size"},
    "rgb": {"chain_count", "color_order"},
}


def load(name: str) -> dict:
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def items_of(payload: dict) -> list[dict]:
    return next(value for value in payload.values() if isinstance(value, list))


def parser_flags() -> set[str]:
    return {
        action.option_strings[0]
        for action in build_parser()._actions
        if action.option_strings
    }


class CliWiringTests(unittest.TestCase):
    def test_every_cli_flag_is_consumed(self):
        source = (ROOT / "generate.py").read_text(encoding="utf-8")
        for action in build_parser()._actions:
            if not action.option_strings or action.dest in ("help", "version"):
                continue
            self.assertTrue(
                f"args.{action.dest}" in source,
                f"{action.option_strings[0]} parses into args.{action.dest}, "
                "but nothing in generate.py reads it",
            )

    def test_every_resolve_option_has_a_cli_flag(self):
        parameters = set(inspect.signature(Catalog.resolve).parameters) - {"self"}
        self.assertEqual(
            parameters - set(RESOLVE_FLAGS),
            set(),
            "Catalog.resolve gained options that no flag exposes",
        )
        self.assertEqual(
            set(RESOLVE_FLAGS) - parameters,
            set(),
            "RESOLVE_FLAGS lists options Catalog.resolve does not take",
        )
        missing = set(RESOLVE_FLAGS.values()) - parser_flags()
        self.assertEqual(missing, set(), f"flags not in build_parser(): {missing}")

    def test_negative_coordinates_are_values_not_options(self):
        """Measured corners and Z positions often start below zero."""
        args = build_parser().parse_args(
            [
                "--printer", "moving_bed", "--bed", "350",
                "--board", "octopus_v1_1", "--z-motors", "2",
                "--z-positions", "-66,190;486,190",
                "--level-points", "30,190;320,190",
                "--probe-x-offset", "-10",
                "--z-endstop-x", "-5", "--z-endstop-y", "345",
            ]
        )
        self.assertEqual(args.z_positions, "-66,190;486,190")
        self.assertEqual(args.level_points, "30,190;320,190")
        self.assertEqual(args.probe_x_offset, "-10")
        self.assertEqual(args.z_endstop_x, "-5")

        selection = resolve_args(Catalog(), args)
        self.assertEqual(selection.geometry["z_positions"], ["-66,190", "486,190"])
        self.assertEqual(selection.geometry["points"], ["30,190", "320,190"])
        self.assertEqual(selection.probe_x_offset, "-10")
        report = validate_config(render_printer_cfg(selection, TODAY), selection)
        self.assertEqual(report.errors, [])

    def test_every_cli_flag_is_documented_in_the_readme(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        undocumented = [
            flag for flag in parser_flags() if flag not in ("-h",) and flag not in readme
        ]
        self.assertEqual(undocumented, [], f"flags missing from README.md: {undocumented}")

    def test_every_web_form_and_actions_flag_exists(self):
        app = (ROOT / "docs/app.js").read_text(encoding="utf-8")
        workflow = (ROOT / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        used = set(re.findall(r"'(--[a-z-]+)'", app))
        used |= set(re.findall(r"args\+=\((--[a-z-]+)", workflow))
        unknown = used - parser_flags()
        self.assertEqual(unknown, set(), f"form/workflow pass unknown flags: {unknown}")

    def test_every_actions_choice_exists_in_the_data(self):
        workflow = (ROOT / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        lists = re.findall(r"        options:\n((?:          - '.*\n)+)", workflow)
        self.assertTrue(lists, "no choice inputs found in generate.yml")
        catalog = Catalog()
        known = set(catalog.printers) | set(catalog.boards) | set(catalog.toolheads)
        known |= set(catalog.designs) | set(catalog.probes) | set(catalog.can_adapters)
        known |= {r["id"] for p in catalog.printers.values() for r in p["revisions"]}
        known |= {v["id"] for b in catalog.boards.values() for v in b["variants"]}
        known |= {
            f["id"] for b in catalog.boards.values() for f in b["firmware_options"]
        }
        known |= {
            v["id"] for t in catalog.toolheads.values() for v in t.get("variants", [])
        }
        known |= {
            item["id"]
            for items in catalog.components.values()
            if isinstance(items, list)
            for item in items
        }
        # Choice inputs that are modes rather than data ids.
        known |= {
            "none", "auto", "can", "usb", "ab", "awd", "endstop",
            "sensorless", "probe", "yes", "no", "true", "false",
        }
        for block in lists:
            offered = set(re.findall(r"          - '([\w.-]+)'", block))
            self.assertEqual(
                offered - known,
                set(),
                f"generate.yml offers ids that are not in data/: {offered - known}",
            )


def _reference_accelerometer(path: Path) -> tuple[str, dict[str, str]] | None:
    """The accelerometer section of a reference toolhead config."""

    def bare_pin(value: str | None) -> str | None:
        if value is None:
            return None
        return value.split(":", 1)[-1].strip().lstrip("!^~")

    section = None
    options: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            if section is not None:
                break
            name = line[1:-1].strip()
            if name in ("adxl345", "lis2dw", "lis3dh"):
                section = name
            continue
        if section is not None and ":" in line:
            key, _, value = line.partition(":")
            if key.strip().startswith("spi_software_") or key.strip() == "cs_pin":
                options[key.strip()] = bare_pin(value) or ""
            else:
                options[key.strip()] = value.strip()
    return (section, options) if section else None


class HostCoverageTests(unittest.TestCase):
    """The documented host classes must match what CI actually runs."""

    def test_host_guide_names_every_supported_host_class(self):
        guide = (ROOT / "docs/HOST_SETUP.md").read_text(encoding="utf-8")
        for host in ("x86_64", "arm64", "32-bit", "Raspberry Pi", "CB1", "CB2",
                     "CM4", "CM5"):
            self.assertIn(host, guide, f"HOST_SETUP.md does not mention {host}")

    def test_ci_runs_the_host_classes(self):
        workflow = (ROOT / ".github/workflows/test.yml").read_text(encoding="utf-8")
        # x86_64 and arm64 Linux runners, plus a 32-bit armv7 container.
        self.assertIn("ubuntu-latest", workflow)
        self.assertIn("ubuntu-24.04-arm", workflow)
        self.assertIn("linux/arm/v7", workflow)
        self.assertIn("docker/setup-qemu-action", workflow)
        # Klipper's parser and loader run on both Linux architectures: the
        # x86_64 leg runs the steps, the arm64 leg runs tools/host_check.sh.
        self.assertIn("matrix.os == 'ubuntu-latest'", workflow)
        self.assertIn("tools/host_check.sh", workflow)
        self.assertIn("KLIPPER_DIR", workflow)
        self.assertIn("KLIPPER_DICTS", workflow)
        self.assertIn("tests/test_klipper_load.py", workflow)

    def test_every_board_that_carries_a_host_says_so(self):
        catalog = Catalog()
        hosts = {b["id"]: b["host"] for b in catalog.boards.values() if "host" in b}
        self.assertTrue(hosts, "no board documents its integrated host")
        for board_id, text in hosts.items():
            self.assertIn("host", text.lower(), board_id)
            self.assertTrue(
                any(module in text for module in ("CB1", "CB2", "CM4", "CM5")), text
            )


    def test_host_check_script_runs_the_same_stages(self):
        script = (ROOT / "tools/host_check.sh").read_text(encoding="utf-8")
        self.assertTrue(script.startswith("#!/usr/bin/env bash"))
        # A CRLF checkout would break the shebang and every line continuation.
        self.assertNotIn("\r", script, "tools/host_check.sh has CRLF line endings")
        for stage in (
            "unittest discover",
            "generate.py --matrix",
            "tools/build_compat.py --check",
            "test_klipper_parse.py",
            "test_klipper_load.py",
            "arm-none-eabi-gcc",
        ):
            self.assertIn(stage, script, stage)
        guide = (ROOT / "docs/HOST_SETUP.md").read_text(encoding="utf-8")
        self.assertIn("tools/host_check.sh", guide)

    def test_every_board_mcu_has_a_klipper_dictionary(self):
        import sys

        if str(ROOT / "tools") not in sys.path:
            sys.path.insert(0, str(ROOT / "tools"))
        import klipper_dicts

        for board_id, board in Catalog().boards.items():
            for option in board["firmware_options"]:
                self.assertIn(
                    option["mcu"],
                    klipper_dicts.MCU_CONFIGS,
                    f"{board_id} option {option['id']} has no Klipper dictionary",
                )
        loader = (ROOT / "tests/test_klipper_load.py").read_text(encoding="utf-8")
        self.assertIn("klipper_dicts.MCU_CONFIGS", loader)
        self.assertIn("KLIPPER_DICTS", loader)
        guide = (ROOT / "docs/HOST_SETUP.md").read_text(encoding="utf-8")
        self.assertIn("tools/klipper_dicts.py", guide)

    def test_every_toolhead_mcu_has_a_klipper_dictionary(self):
        import sys

        if str(ROOT / "tools") not in sys.path:
            sys.path.insert(0, str(ROOT / "tools"))
        import klipper_dicts

        unnamed = []
        for toolhead_id, toolhead in Catalog().toolheads.items():
            chip = (toolhead.get("firmware") or {}).get("mcu")
            config = klipper_dicts.toolhead_config(chip)
            if config is None:
                unnamed.append(f"{toolhead_id} ({chip})")
                continue
            self.assertIn(
                config,
                set(klipper_dicts.TOOLHEAD_CHIPS.values()),
                f"{toolhead_id} maps to {config}, which is not built",
            )
        self.assertEqual(
            unnamed,
            [],
            "these toolheads name no loadable MCU, so no dictionary can be built",
        )

    def test_load_tests_cannot_skip_in_ci(self):
        workflow = (ROOT / ".github/workflows/test.yml").read_text(encoding="utf-8")
        self.assertIn("KLIPPER_REQUIRE_LOAD", workflow)
        script = (ROOT / "tools/host_check.sh").read_text(encoding="utf-8")
        self.assertIn("KLIPPER_REQUIRE_LOAD", script)
        loader = (ROOT / "tests/test_klipper_load.py").read_text(encoding="utf-8")
        self.assertIn('os.environ.get("KLIPPER_REQUIRE_LOAD")', loader)
        self.assertIn("skip_or_fail", loader)

    def test_every_toolhead_accelerometer_names_its_spi_pins(self):
        for toolhead_id, toolhead in Catalog().toolheads.items():
            pins = toolhead.get("pins") or {}
            if "adxl" not in pins:
                # A board with no accelerometer omits the key entirely.
                continue
            adxl = pins["adxl"]
            self.assertTrue(
                adxl,
                f"{toolhead_id} has an empty adxl entry, so its config would"
                f" silently have no accelerometer section; fill in the chip,"
                f" cs_pin and bus, or drop the key if the board has none",
            )
            self.assertTrue(
                adxl.get("chip"), f"{toolhead_id} names no accelerometer chip"
            )
            self.assertTrue(
                adxl.get("cs_pin"), f"{toolhead_id} has no accelerometer cs_pin"
            )
            self.assertTrue(
                adxl.get("spi") or adxl.get("spi_bus"),
                f"{toolhead_id} has no accelerometer SPI bus or pins, so Klipper"
                f" would fall back to its MCU's first bus",
            )

    def test_tmc2240_sections_have_no_sense_resistor(self):
        selection = Catalog().resolve(
            "flying_gantry", "r2_d", "300", "octopus_v1_1", None, None,
            toolhead_id="mellow_sb2040_pro", connection="usb",
        )
        text = render_printer_cfg(selection, "2026-01-01")
        blocks = [block for block in text.split("[") if block.startswith("tmc2240")]
        self.assertTrue(blocks, "no tmc2240 section to check")
        for block in blocks:
            self.assertNotIn("sense_resistor", block[:600])

    def test_toolhead_accelerometers_match_their_reference_configs(self):
        checked = 0
        for toolhead_id, toolhead in Catalog().toolheads.items():
            data = (toolhead.get("pins") or {}).get("adxl")
            references = [
                source
                for source in toolhead.get("sources") or []
                if source.startswith("reference/") and source.endswith(".cfg")
            ]
            if not data or not references:
                continue
            parsed = _reference_accelerometer(ROOT / references[0])
            self.assertIsNotNone(
                parsed, f"{references[0]} has no accelerometer section"
            )
            chip, options = parsed
            self.assertEqual(data["chip"], chip, toolhead_id)
            self.assertEqual(options.get("cs_pin"), data["cs_pin"], toolhead_id)
            if data.get("spi_bus"):
                reference_bus = options.get("spi_bus", "")
                # A bare `spi2` is Klipper's deprecated alias for the same bus
                # instance; data pins the instance down with its pin names.
                if re.fullmatch(r"spi\d+", reference_bus):
                    self.assertTrue(
                        data["spi_bus"].startswith(reference_bus + "_"),
                        f"{toolhead_id} {data['spi_bus']} vs reference {reference_bus}",
                    )
                else:
                    self.assertEqual(reference_bus, data["spi_bus"], toolhead_id)
            else:
                for name in ("sclk", "mosi", "miso"):
                    self.assertEqual(
                        options.get(f"spi_software_{name}_pin"),
                        data["spi"][name],
                        f"{toolhead_id} {name} pin",
                    )
            self.assertEqual(
                options.get("axes_map", "x,y,z"),
                data.get("axes_map", "x,y,z"),
                f"{toolhead_id} accelerometer axes_map",
            )
            checked += 1
        self.assertGreaterEqual(
            checked, 15, "too few toolheads have a reference config to compare"
        )

class ManifestVariableTests(unittest.TestCase):
    """Every field of a resolved selection must survive manifest round trip."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        awd_board = next(
            board_id
            for board_id, board in cls.catalog.boards.items()
            if "x1" in board["pins"] and not awd_needs_toolhead(board)
        )
        cls.selections = {
            "kitchen-sink": cls.catalog.resolve(
                "moving_bed", "r1", "350", "octopus_v1_1", None, None,
                toolhead_id="btt_ebb36_gen2",
                connection="usb",
                toolhead_design_id="stealthburner",
                extruder_id="clockwork2",
                hotend_id="dragon_hf",
                motor_id="nema14_pancake_20",
                fans_id="dual_5015",
                hotend_fan_id="hotend_4010",
                rgb_id="sb_3",
                build_x="360",
                build_y="340",
                build_z="300",
                starters=False,
                probe_id="bltouch",
                probe_pin="PA1",
                probe_control_pin="PA2",
                probe_x_offset="-10",
                probe_y_offset="20",
                xy_homing="sensorless",
                z_homing="endstop",
                xy_diag_x="PG6",
                xy_diag_y="PG9",
                z_endstop_x="5",
                z_endstop_y="345",
                bed_soak="0",
                bed_power="ac",
                bed_watts="600",
                hotend_watts="120",
                enclosed=True,
                chamber_temp="55",
                xy_motor_mount="outside",
                psu_voltage="24",
                z_motors=2,
                z_positions="0,100;360,100",
                level_points="40,100;320,100",
                z_rotation_distance="4",
                z_gear_ratio="none",
                max_velocity="450",
                max_accel="6000",
                max_z_velocity="20",
                max_z_accel="400",
                square_corner_velocity="8",
                motor_x="ldo_42sth40_1684ac",
                motor_z="ldo_42sth48_2004ac",
                rated_y="1.2",
            ),
            "awd": cls.catalog.resolve(
                "flying_gantry", "r2_d", "300", awd_board, None, None,
                xy_drive="awd",
                gantry_corners="-50,-10;350,360",
                level_points="60,30;60,260;240,260;240,30",
            ),
            "custom": cls.catalog.resolve(
                "flying_gantry", "r2_d", "400", "spider", None, None,
                build_x="420", build_y="380", build_z="350",
            ),
        }

    def test_every_selection_field_survives_the_manifest(self):
        import tempfile

        for name, selection in self.selections.items():
            with tempfile.TemporaryDirectory() as tmp:
                manifest = write_bundle(selection, Path(tmp), TODAY)
                rebuilt = selection_from_manifest(self.catalog, manifest)
            for field in dataclasses.fields(selection):
                self.assertEqual(
                    getattr(rebuilt, field.name),
                    getattr(selection, field.name),
                    f"{name}: {field.name} changed across the manifest",
                )

    def test_every_manifest_key_is_read_back(self):
        selector = (ROOT / "generate.py").read_text(encoding="utf-8")
        block = selector.split("def selection_from_manifest", 1)[1]
        block = block.split("\ndef ", 1)[0]
        for name, selection in self.selections.items():
            with __import__("tempfile").TemporaryDirectory() as tmp:
                manifest = write_bundle(selection, Path(tmp), TODAY)
            stored = set(manifest["selection"])
            # custom_bed is derived from bed_mm and wiring restates the toolhead
            # connection; both are covered by the field round-trip test above.
            derived = ("wiring", "custom_bed")
            unread = [
                key
                for key in stored
                if key not in derived and f'"{key}"' not in block
            ]
            self.assertEqual(unread, [], f"{name}: manifest keys never read back")


class DataVariableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def test_every_data_entry_has_the_keys_its_consumers_read(self):
        for kind, required in REQUIRED_DATA_KEYS.items():
            key = {
                "designs": "toolhead_designs",
            }.get(kind, kind)
            for item in items_of(load(f"{key}.json")):
                missing = required - set(item)
                self.assertEqual(missing, set(), f"{kind} {item['id']} is missing {missing}")
        for kind, required in REQUIRED_COMPONENT_KEYS.items():
            for item in self.catalog.components[kind]:
                missing = required - set(item)
                self.assertEqual(
                    missing, set(), f"component {kind} {item['id']} is missing {missing}"
                )

    def test_host_notes_are_text_when_present(self):
        for board_id, board in self.catalog.boards.items():
            if "host" in board:
                self.assertIsInstance(board["host"], str, board_id)
                self.assertTrue(board["host"].strip(), board_id)

    def test_every_confidence_value_is_known(self):
        for board_id, board in self.catalog.boards.items():
            self.assertIn(
                board["confidence"],
                {"verified", "documented", "unverified", "inferred"},
                board_id,
            )
        for toolhead_id, toolhead in self.catalog.toolheads.items():
            self.assertIn(
                toolhead["confidence"],
                {"verified", "documented", "unverified", "inferred"},
                toolhead_id,
            )

    def test_every_design_reference_resolves(self):
        for design in self.catalog.designs.values():
            for kind, key in (
                ("extruders", "extruder_options"),
                ("hotends", "hotend_options"),
            ):
                known = {item["id"] for item in self.catalog.components[kind]}
                unknown = set(design.get(key) or []) - known
                self.assertEqual(unknown, set(), f"{design['id']} {key}: {unknown}")
            if design.get("hotend_fan"):
                known = {item["id"] for item in self.catalog.components["hotend_fans"]}
                self.assertIn(design["hotend_fan"], known, design["id"])

    def test_every_profile_key_read_by_the_code_exists(self):
        code = "".join(
            (ROOT / "corexycfg" / name).read_text(encoding="utf-8")
            for name in ("model.py", "render.py", "validate.py", "geometry.py")
        )
        printer_keys = set(re.findall(r'printer\["([a-z_]+)"\]', code))
        printer_keys |= set(re.findall(r'sel\.printer\["([a-z_]+)"\]', code))
        for printer_id, printer in self.catalog.printers.items():
            missing = printer_keys - set(printer)
            self.assertEqual(missing, set(), f"{printer_id} is missing {missing}")

    def test_every_profile_default_read_by_the_renderer_exists(self):
        render = (ROOT / "corexycfg/render.py").read_text(encoding="utf-8")
        keys = set(re.findall(r'defaults(?:\.get\(|\[)"([a-z_]+)"', render))
        self.assertTrue(keys, "no defaults keys found in render.py")
        for printer_id, printer in self.catalog.printers.items():
            missing = keys - set(printer["defaults"])
            self.assertEqual(
                missing, set(), f"{printer_id} defaults are missing {missing}"
            )

    def test_every_size_table_has_the_keys_the_resolver_reads(self):
        model = (ROOT / "corexycfg/model.py").read_text(encoding="utf-8")
        geometry = (ROOT / "corexycfg/geometry.py").read_text(encoding="utf-8")
        keys = set(re.findall(r'geometry\["([a-z_]+)"\]', model + geometry))
        for printer_id, printer in self.catalog.printers.items():
            for bed, table in printer["sizes"].items():
                missing = keys - set(table) - {"points", "gantry_corners", "z_positions"}
                self.assertEqual(
                    missing, set(), f"{printer_id} size {bed} is missing {missing}"
                )
                if printer["leveling"] == "quad_gantry_level" and not printer.get(
                    "derive_geometry"
                ):
                    self.assertIn("gantry_corners", table, f"{printer_id} {bed}")
                if printer["leveling"] == "z_tilt" and not printer.get("derive_geometry"):
                    self.assertIn("z_positions", table, f"{printer_id} {bed}")


class SelectionSweepTests(unittest.TestCase):
    """No combination may render an invalid config silently."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def test_every_z_motor_option_renders_on_every_capable_board(self):
        rendered: dict[int, int] = {}
        for printer_id in ("moving_bed",):
            printer = self.catalog.printers[printer_id]
            revision = printer["revisions"][0]["id"]
            for z_motors in printer["z_motor_options"]:
                for board_id, board in self.catalog.boards.items():
                    for firmware in board["firmware_options"]:
                        try:
                            selection = self.catalog.resolve(
                                printer_id, revision, "300", board_id,
                                board["variants"][0]["id"], firmware["id"],
                                z_motors=z_motors,
                            )
                        except ConfigError:
                            continue
                        config = render_printer_cfg(selection, TODAY)
                        report = validate_config(config, selection)
                        self.assertEqual(
                            report.errors, [], f"{selection.slug}: {report.errors}"
                        )
                        rendered[z_motors] = rendered.get(z_motors, 0) + 1
        for z_motors in self.catalog.printers["moving_bed"]["z_motor_options"]:
            self.assertGreater(
                rendered.get(z_motors, 0), 0, f"no board renders {z_motors} Z motors"
            )

    def test_cli_accepts_every_resolve_option(self):
        """Every flag in RESOLVE_FLAGS parses and reaches Catalog.resolve."""
        args = build_parser().parse_args(
            [
                "--printer", "moving_bed", "--revision", "r1", "--bed", "350",
                "--board", "octopus_v1_1", "--variant", "default",
                "--firmware", "f446_12mhz", "--toolhead", "btt_ebb36_gen2",
                "--connection", "usb", "--toolhead-design", "stealthburner",
                "--extruder", "clockwork2", "--hotend", "dragon_hf",
                "--motor", "nema14_pancake_20", "--fans", "dual_5015",
                "--hotend-fan", "hotend_4010", "--rgb", "sb_3",
                "--build-x", "360", "--build-y", "340", "--build-z", "300",
                "--probe", "klicky", "--probe-pin", "PA1",
                "--probe-control-pin", "PA2", "--probe-x-offset", "-10",
                "--probe-y-offset", "20", "--xy-homing", "sensorless",
                "--z-homing", "endstop", "--xy-diag-x", "PG6",
                "--xy-diag-y", "PG9", "--z-endstop-x", "5",
                "--z-endstop-y", "345", "--bed-soak", "0",
                "--bed-power", "ac", "--bed-watts", "600",
                "--hotend-watts", "120", "--mains", "eu_230_50",
                "--enclosed", "--chamber-temp", "55",
                "--xy-motor-mount", "outside",
                "--bed-thermistor", "semitec_104gt",
                "--xy-pulley", "16", "--filament", "2.85",
                "--z-motors", "2",
                "--z-positions", "0,100;360,100",
                "--level-points", "40,100;320,100",
                "--z-rotation-distance", "4", "--z-gear-ratio", "none",
                "--max-velocity", "450", "--max-accel", "6000",
                "--max-z-velocity", "20", "--max-z-accel", "400",
                "--square-corner-velocity", "8", "--no-starters",
                "--frame-outer-x", "460", "--frame-outer-y", "460",
                "--frame-outer-z", "500",
                "--frame-inner-x", "420", "--frame-inner-y", "420",
                "--frame-inner-z", "460",
                "--rail-travel-x", "360", "--rail-travel-y", "340",
                "--gantry-x", "420", "--gantry-y", "420",
                "--toolhead-clearance", "Stealthburner,45,45,55,45,60",
                "--chamber-item", "PTC heater,rear,120,60,140,1",
                "--frame-joint", "corner_cube",
                "--frame-corner-cube", "20",
                "--extrusion-width", "20", "--frame-margin", "5",
            ]
        )
        selection = resolve_args(self.catalog, args)
        self.assertEqual(selection.starters, False)
        self.assertEqual(selection.bed_soak, 0)
        self.assertEqual(selection.bed_power, "ac")
        self.assertEqual(selection.bed_watts, "600")
        self.assertEqual(selection.hotend_watts, "120")
        self.assertEqual(selection.mains["id"], "eu_230_50")
        self.assertTrue(selection.enclosed)
        self.assertEqual(selection.chamber_temp, "55")
        self.assertEqual(selection.xy_motor_mount, "outside")
        self.assertEqual(selection.bed_thermistor["id"], "semitec_104gt")
        self.assertEqual(selection.xy_pulley, "16")
        self.assertEqual(selection.filament, "2.85")
        self.assertEqual(selection.z_motors, 2)
        self.assertEqual(selection.xy_homing, "sensorless")
        self.assertEqual(selection.z_homing, "endstop")
        self.assertEqual(selection.z_endstop_x, "5")
        self.assertEqual(selection.probe["id"], "klicky")
        self.assertEqual(selection.geometry["z_positions"], ["0,100", "360,100"])
        self.assertEqual(selection.defaults["z_rotation_distance"], "4")
        self.assertEqual(selection.defaults["z_gear_ratio"], "")
        self.assertEqual(selection.frame_outer_x, "460")
        self.assertEqual(selection.frame_inner_y, "420")
        self.assertEqual(selection.frame_rail_x, "360")
        self.assertEqual(selection.frame_gantry_y, "420")
        self.assertEqual(selection.frame_toolhead_width, "")
        self.assertEqual(selection.frame_fit["toolhead_mm"]["width"], 90.0)
        self.assertEqual(selection.frame_fit["toolhead_mm"]["depth"], 100.0)
        self.assertEqual(
            selection.frame_toolhead_clearances,
            ["Stealthburner,45,45,55,45,60"],
        )
        self.assertEqual(
            selection.frame_chamber_items,
            ["PTC heater,rear,120,60,140,1"],
        )
        self.assertEqual(selection.frame_outer_z, "500")
        self.assertEqual(selection.frame_inner_z, "460")
        self.assertEqual(selection.frame_joint, "corner_cube")
        self.assertEqual(selection.frame_corner_cube, "20")
        self.assertEqual(selection.frame_cut["corner_cube_mm"], 20.0)
        self.assertEqual(selection.frame_extrusion_width, "20")
        self.assertEqual(selection.frame_margin, "5")
        self.assertTrue(selection.frame_fit["checks"])
        config = render_printer_cfg(selection, TODAY)
        self.assertEqual(validate_config(config, selection).errors, [])


if __name__ == "__main__":
    unittest.main()


class CombinationSweepTests(unittest.TestCase):
    """Every documented variant, firmware option and connection must render."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def test_every_board_variant_with_every_firmware_option_renders(self):
        checked = 0
        for board_id, board in self.catalog.boards.items():
            for variant in board["variants"]:
                for firmware in board["firmware_options"]:
                    for printer_id in ("flying_gantry", "moving_bed"):
                        selection = self.catalog.resolve(
                            printer_id, None, "300", board_id,
                            variant["id"], firmware["id"],
                        )
                        config = render_printer_cfg(selection, TODAY)
                        report = validate_config(config, selection)
                        self.assertEqual(
                            report.errors, [], f"{selection.slug}: {report.errors}"
                        )
                        checked += 1
        self.assertGreater(checked, 40)

    def test_every_toolhead_variant_on_every_connection_renders(self):
        checked = 0
        for toolhead_id, toolhead in self.catalog.toolheads.items():
            for variant in toolhead.get("variants") or [None]:
                for connection in toolhead["connections"]:
                    selection = self.catalog.resolve(
                        "flying_gantry", "r2_d", "300", "octopus_v1_1", "default",
                        "f446_12mhz",
                        toolhead_id=toolhead_id,
                        toolhead_variant_id=variant["id"] if variant else None,
                        connection=connection,
                    )
                    config = render_printer_cfg(selection, TODAY)
                    report = validate_config(config, selection)
                    self.assertEqual(
                        report.errors, [], f"{selection.slug}: {report.errors}"
                    )
                    checked += 1
        self.assertGreater(checked, 20)

    def test_every_board_with_every_toolhead_connection_and_probe_renders(self):
        """The whole input space in one sweep: 6000+ bundles, all three files."""
        checked = 0
        for board_id, board in self.catalog.boards.items():
            for toolhead_id, toolhead in self.catalog.toolheads.items():
                for connection in toolhead["connections"]:
                    for probe_id in self.catalog.probes:
                        selection = self.catalog.resolve(
                            "flying_gantry", "r2_d", "300", board_id,
                            board["variants"][0]["id"],
                            board["firmware_options"][0]["id"],
                            toolhead_id=toolhead_id,
                            connection=connection,
                            probe_id=probe_id,
                        )
                        config = render_printer_cfg(selection, TODAY)
                        render_firmware_md(selection)
                        render_verify_md(selection)
                        report = validate_config(config, selection)
                        self.assertEqual(
                            report.errors, [], f"{selection.slug}: {report.errors}"
                        )
                        checked += 1
        self.assertGreater(checked, 5000)


class ManifestFlagGuardTests(unittest.TestCase):
    """Selection flags must not be silently ignored with --from-manifest."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.selection = cls.catalog.resolve(
            "moving_bed", "r2", "350", "octopus_v1_1", None, None,
            build_x="420", build_y="380", z_motors=2,
        )

    def manifest(self, tmp: Path) -> str:
        write_bundle(self.selection, tmp, TODAY)
        return str(tmp / "manifest.json")

    def run_main(self, argv: list[str]) -> tuple[int, str]:
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = main(argv)
        return code, err.getvalue()

    def test_selection_flags_are_rejected_with_from_manifest(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            manifest = self.manifest(Path(tmp))
            for flag, value in (
                ("--printer", "moving_bed"),
                ("--bed", "300"),
                ("--board", "spider"),
                ("--z-motors", "3"),
                ("--xy-drive", "ab"),
                ("--probe", "klicky"),
                ("--build-x", "400"),
                ("--z-gear-ratio", "1:1"),
                ("--no-starters", None),
            ):
                argv = ["--from-manifest", manifest, flag]
                if value is not None:
                    argv.append(value)
                code, err = self.run_main(argv)
                self.assertEqual(code, 2, f"{flag} was not rejected")
                self.assertIn(flag, err, f"{flag} should be named in the error")

    def test_geometry_flags_are_accepted_with_from_manifest(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            manifest = self.manifest(Path(tmp))
            out = str(Path(tmp) / "rebuilt")
            code, err = self.run_main([
                "--from-manifest", manifest, "--out", out,
                "--z-positions", "30,95;320,95",
                "--level-points", "40,95;300,95",
                "--frame-inner-x", "420", "--frame-inner-y", "420",
                "--toolhead-width", "100", "--toolhead-depth", "100",
                "--frame-margin", "5",
            ])
            self.assertEqual(code, 0, err)
            config = (Path(out) / "printer.cfg").read_text(encoding="utf-8")
            self.assertIn("30,95", config)
            self.assertIn("300,95", config)
            report = (Path(out) / "FRAME_FIT.md").read_text(encoding="utf-8")
            self.assertIn("Frame inner X", report)
            self.assertIn("420 mm", report)

    def test_matrix_and_manifest_cannot_be_combined(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            manifest = self.manifest(Path(tmp))
            code, err = self.run_main(
                ["--matrix", "--from-manifest", manifest, "--out", str(Path(tmp) / "o")]
            )
            self.assertEqual(code, 2)
            self.assertIn("cannot be combined", err)


if __name__ == "__main__":
    unittest.main()
