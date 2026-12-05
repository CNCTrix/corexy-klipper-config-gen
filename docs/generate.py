#!/usr/bin/env python3
"""Generate Klipper configuration bundles for CoreXY printers.

Examples:
    python generate.py --list
    python generate.py --printer flying_gantry --revision r2_d --bed 300 \
        --board octopus_v1_1 --out out/my-printer
    python generate.py --matrix --out out/matrix
"""

from __future__ import annotations

import re
import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

from corexycfg import __version__
from corexycfg.geometry import FRAME_PROFILES
from corexycfg.model import Catalog, ConfigError, awd_needs_toolhead

# Bump only when the manifest layout changes in a way that can break a reader.
MANIFEST_SCHEMA_VERSION = 1
from corexycfg.render import (
    render_firmware_md,
    render_frame_fit_md,
    render_cut_list_md,
    render_macros_cfg,
    render_wiring_md,
    render_printer_cfg,
    render_verify_md,
)
from corexycfg.validate import validate_config


class CorexyArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that accepts coordinate pairs starting with a minus sign.

    ``--z-positions "-66,190;486,190"`` is a value, but argparse only recognises
    plain negative numbers, so on Python 3.12 and older it takes the token for an
    option and fails with "expected one argument". Measured corners and Z
    positions routinely start below zero, so treat any single-dash token with a
    comma in it as a value.
    """

    def _parse_optional(self, arg_string):
        if arg_string.startswith("-") and not arg_string.startswith("--") and "," in arg_string:
            return None
        return super()._parse_optional(arg_string)


def build_parser() -> argparse.ArgumentParser:
    parser = CorexyArgumentParser(
        description="Generate CoreXY / Klipper printer.cfg bundles from verified board and geometry data.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--version", action="version", version=f"corexy-config-gen {__version__}")
    parser.add_argument("--list", action="store_true", help="list available printers, boards and options")
    parser.add_argument(
        "--from-manifest",
        help=(
            "regenerate a bundle from its manifest.json instead of passing options; "
            "--gantry-corners, --z-positions, --level-points and the frame "
            "measurements still apply"
        ),
    )
    parser.add_argument("--printer", help="printer id (see --list)")
    parser.add_argument("--revision", help="revision id (default: first for the printer)")
    parser.add_argument("--bed", help="bed size in mm (presets: 250, 300, 350; other values are custom)")
    parser.add_argument("--build-x", help="build area X in mm (default: bed size)")
    parser.add_argument("--build-y", help="build area Y in mm (default: bed size)")
    parser.add_argument("--build-z", help="build area Z in mm (default: family preset)")
    parser.add_argument(
        "--frame-outer-x",
        metavar="MM",
        help="measured frame outer width in mm (outside faces of the extrusions)",
    )
    parser.add_argument(
        "--frame-outer-y",
        metavar="MM",
        help="measured frame outer depth in mm (outside faces of the extrusions)",
    )
    parser.add_argument(
        "--frame-outer-z",
        metavar="MM",
        help="measured frame outer height in mm (outside faces of the extrusions)",
    )
    parser.add_argument(
        "--frame-inner-x",
        metavar="MM",
        help="measured clear frame opening in X in mm (between the extrusions)",
    )
    parser.add_argument(
        "--frame-inner-y",
        metavar="MM",
        help="measured clear frame opening in Y in mm (between the extrusions)",
    )
    parser.add_argument(
        "--frame-inner-z",
        metavar="MM",
        help="measured clear internal frame height in mm (between top and bottom extrusions)",
    )
    parser.add_argument(
        "--rail-travel-x",
        metavar="MM",
        help="usable X linear-rail travel in mm (not the rail's overall length)",
    )
    parser.add_argument(
        "--rail-travel-y",
        metavar="MM",
        help="usable Y linear-rail travel in mm (not the rail's overall length)",
    )
    parser.add_argument(
        "--gantry-x",
        metavar="MM",
        help="measured X gantry extrusion cut length in mm",
    )
    parser.add_argument(
        "--gantry-y",
        metavar="MM",
        help="measured Y gantry extrusion cut length in mm",
    )
    parser.add_argument(
        "--toolhead-width",
        metavar="MM",
        help="measured toolhead carriage width in mm, including fans and probe",
    )
    parser.add_argument(
        "--toolhead-depth",
        metavar="MM",
        help="measured toolhead carriage depth in mm, including fans and probe",
    )
    parser.add_argument(
        "--toolhead-clearance",
        action="append",
        metavar="NAME,LEFT,RIGHT,FRONT,BACK[,HEIGHT]",
        help=(
            "per-toolhead clearance from the nozzle to each carriage edge in mm; "
            "repeat for a toolchanger. Do not combine with --toolhead-width/depth"
        ),
    )
    parser.add_argument(
        "--chamber-item",
        action="append",
        metavar="NAME,WALL,WIDTH,DEPTH,HEIGHT[,QTY]",
        help=(
            "measured chamber equipment envelope; wall is left, right, front, rear, "
            "floor, ceiling or external. Repeat for a PTC heater, filter, fan, CPAP "
            "blower or other item"
        ),
    )
    parser.add_argument(
        "--extrusion-width",
        metavar="MM",
        help="frame extrusion profile width in mm, used to convert outer and inner sizes",
    )
    parser.add_argument(
        "--frame-margin",
        metavar="MM",
        help="clearance to leave at each bed edge in the frame fit check (default 0)",
    )
    parser.add_argument(
        "--frame-joint",
        choices=["x_continuous", "y_continuous", "corner_cube"],
        help=(
            "frame joint convention for the cut list: X rails continuous (default), "
            "Y rails continuous, or corner cubes"
        ),
    )
    parser.add_argument(
        "--frame-corner-cube",
        metavar="MM",
        help="corner cube size in mm, required when --frame-joint corner_cube is used",
    )
    parser.add_argument(
        "--frame-profile",
        choices=list(FRAME_PROFILES),
        help=(
            "extrusion profile for the cut list: 2020, 2040_upright, 2040_flat, "
            "3030 or 4040; omitted uses the square extrusion width"
        ),
    )
    parser.add_argument(
        "--frame-derive",
        action="store_true",
        help=(
            "derive the outside frame size from the measured/selected bed, build, "
            "toolhead and chamber clearance instead of measured outer dimensions; "
            "requires --frame-inner-z and an extrusion width or profile"
        ),
    )
    parser.add_argument("--board", help="mainboard id (see --list)")
    parser.add_argument("--variant", help="board variant id (default: first for the board)")
    parser.add_argument("--firmware", help="firmware option id (default: variant default)")
    parser.add_argument(
        "--toolhead",
        help="toolhead board id (omit for traditional wiring: a cable bundle to the mainboard)",
    )
    parser.add_argument("--toolhead-variant", help="toolhead variant id, e.g. tmc2209 / tmc2240")
    parser.add_argument(
        "--connection",
        choices=["can", "usb"],
        help=(
            "toolhead data link: can (native CAN or a USB-to-CAN adapter) or "
            "usb (USB data cable plus the toolhead's power harness)"
        ),
    )
    parser.add_argument(
        "--can-adapter",
        help="USB-to-CAN adapter id for mainboards without native CAN (see --list)",
    )
    parser.add_argument("--toolhead-design", help="mechanical toolhead design id (Stealthburner, A4T, Dragon Burner, ...)")
    parser.add_argument("--extruder", help="extruder id (Clockwork 2, Sherpa Mini, ...)")
    parser.add_argument("--hotend", help="hotend id (Dragon HF, E3D V6, ...)")
    parser.add_argument("--motor", help="extruder motor id (NEMA 17 1.8/0.9, ...)")
    parser.add_argument("--fans", help="part cooling fan configuration id")
    parser.add_argument(
        "--hotend-fan",
        help="hotend cooling fan id (hotend_2510, hotend_3007, hotend_3010, "
        "hotend_4010, hotend_4020)",
    )
    parser.add_argument("--rgb", help="RGB/neopixel configuration id")
    parser.add_argument(
        "--bed-power",
        choices=["dc", "ac"],
        help=(
            "bed heater supply: dc (24 V through the mainboard) or ac (mains "
            "through an SSR); default dc"
        ),
    )
    parser.add_argument(
        "--bed-watts",
        help="bed heater rating in W (default: the typical heater for the bed size)",
    )
    parser.add_argument(
        "--hotend-watts",
        help="hotend heater cartridge rating in W (default: 100)",
    )
    parser.add_argument(
        "--psu-voltage",
        choices=["24", "48"],
        help=(
            "motor supply voltage: 24 (default) or 48 for a mainboard with an HV "
            "driver input; 48 V feeds the drivers only"
        ),
    )
    parser.add_argument(
        "--mains",
        help=(
            "mains supply id for the AC bed parts and PSU input, e.g. "
            "na_120_60 (default), eu_230_50, jp_100_50, jp_100_60; "
            "see --list"
        ),
    )
    parser.add_argument(
        "--enclosed",
        action="store_true",
        help=(
            "the printer lives in an enclosure: notes to mount the supply outside "
            "the chamber and check motor temperatures (supply sizing stays at the "
            "80 %% load rule)"
        ),
    )
    parser.add_argument(
        "--chamber-temp",
        help=(
            "peak air temperature around the X/Y motors in °C (-20–100); the "
            "enclosure warning clears only when their published ambient "
            "rating covers it"
        ),
    )
    parser.add_argument(
        "--xy-motor-mount",
        choices=["chamber", "outside"],
        help=(
            "where the X/Y motors sit: inside the heated chamber (default) or "
            "outside it, for example on rails extended through the chamber wall; "
            "outside skips the chamber ambient check"
        ),
    )
    parser.add_argument(
        "--bed-thermistor",
        help=(
            "bed thermistor id for the [heater_bed] sensor_type "
            "(default: leave the placeholder to fill in); see --list"
        ),
    )
    parser.add_argument(
        "--xy-pulley",
        choices=["16", "20"],
        help="XY pulley teeth (16 or 20; default keeps the printer profile, 20T)",
    )
    parser.add_argument(
        "--filament",
        choices=["1.75", "2.85"],
        help="filament diameter in mm for [extruder] (default 1.75)",
    )
    parser.add_argument(
        "--x-motor",
        help="X motor id for the rated-current check (see --list; default nema17_1_5)",
    )
    parser.add_argument(
        "--y-motor",
        help="Y motor id for the rated-current check (see --list; default nema17_1_5)",
    )
    parser.add_argument(
        "--z-motor",
        help="Z motor id for the rated-current check (see --list; default nema17_1_5)",
    )
    parser.add_argument(
        "--x-rated-current",
        help="custom X motor rated current in A, from its label, instead of --x-motor",
    )
    parser.add_argument(
        "--y-rated-current",
        help="custom Y motor rated current in A, from its label, instead of --y-motor",
    )
    parser.add_argument(
        "--z-rated-current",
        help="custom Z motor rated current in A, from its label, instead of --z-motor",
    )
    parser.add_argument(
        "--xy-drive",
        choices=("ab", "awd"),
        help="XY motors: ab (two) or awd (four, generic_cartesian kinematics)",
    )
    parser.add_argument(
        "--z-motors",
        type=int,
        help="Z motors the bed uses: 2 or 3 on the moving-bed CoreXY, 4 on the flying gantry",
    )
    parser.add_argument("--probe", help="probe/sensor type: inductive, klicky, tap, bltouch, beacon, cartographer, none, sensorless")
    parser.add_argument("--probe-pin", help="override the probe sensor pin")
    parser.add_argument("--probe-control-pin", help="override the BLTouch control pin")
    parser.add_argument("--probe-x-offset", help="override probe X offset in mm")
    parser.add_argument("--probe-y-offset", help="override probe Y offset in mm")
    parser.add_argument("--xy-homing", choices=["endstop", "sensorless"], default="endstop", help="X/Y homing method")
    parser.add_argument("--z-homing", choices=["endstop", "probe"], default="probe", help="Z homing method")
    parser.add_argument("--xy-diag-x", help="X driver DIAG pin for sensorless homing")
    parser.add_argument("--xy-diag-y", help="Y driver DIAG pin for sensorless homing")
    parser.add_argument("--z-endstop-x", help="measured X of the physical Z endstop in mm")
    parser.add_argument("--z-endstop-y", help="measured Y of the physical Z endstop in mm")
    parser.add_argument(
        "--gantry-corners",
        help="QGL gantry corners as x,y;x,y (default: derived from the build area)",
    )
    parser.add_argument(
        "--z-positions",
        help="Z-tilt motor positions as x,y;x,y;... (default: derived from the build area)",
    )
    parser.add_argument(
        "--level-points",
        help="leveling probe points as x,y;... (default: derived from the build area)",
    )
    parser.add_argument(
        "--z-rotation-distance",
        metavar="MM",
        help="Z rotation distance in mm per revolution (default: printer profile; TR8x8=8, TR8x4=4)",
    )
    parser.add_argument(
        "--z-gear-ratio",
        metavar="A:B",
        help="Z gear ratio such as 80:16, or none to omit it (default: printer profile)",
    )
    parser.add_argument("--max-velocity", metavar="MM/S", help="printer max_velocity override")
    parser.add_argument("--max-accel", metavar="MM/S2", help="printer max_accel override")
    parser.add_argument("--max-z-velocity", metavar="MM/S", help="printer max_z_velocity override")
    parser.add_argument("--max-z-accel", metavar="MM/S2", help="printer max_z_accel override")
    parser.add_argument(
        "--square-corner-velocity",
        metavar="MM/S",
        help="printer square_corner_velocity override",
    )
    parser.add_argument("--out", default="out", help="output directory (default: out)")
    parser.add_argument("--no-starters", action="store_true", help="omit starter macros and calibration sections")
    parser.add_argument(
        "--bed-soak",
        metavar="SECONDS",
        help="bed heat soak in PRINT_START in seconds (default: 120, 0 disables)",
    )
    parser.add_argument(
        "--matrix",
        action="store_true",
        help="generate every valid printer/revision/bed/board/firmware combination",
    )
    parser.add_argument(
        "--fail-on-errors",
        action="store_true",
        help="exit non-zero if generated configs fail structural validation",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit non-zero while the bundle still contains REPLACE_WITH values",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="print a machine-readable reason when a selection is rejected",
    )
    return parser


def show_catalog(catalog: Catalog) -> None:
    print("Printers:")
    for printer_id, printer in catalog.printers.items():
        revisions = ", ".join(printer["revisions"][i]["id"] for i in range(len(printer["revisions"])))
        beds = ", ".join(catalog.bed_options(printer_id))
        print(f"  {printer_id:12} {printer['name']:16} revisions: {revisions} | beds: {beds}")
    print("\nBoards:")
    for board_id, board in catalog.boards.items():
        print(f"  {board_id:20} {board['name']} [{board['confidence']}]")
        for variant in board["variants"]:
            firmwares = ", ".join(f["id"] for f in board["firmware_options"])
            print(f"      variant {variant['id']:10} firmware options: {firmwares}")
    print("\nToolheads:")
    for toolhead_id, toolhead in catalog.toolheads.items():
        variants = catalog.toolhead_variant_options(toolhead_id)
        suffix = f" variants: {', '.join(variants)}" if variants else ""
        print(
            f"  {toolhead_id:30} {toolhead['manufacturer']:14} {toolhead['name']:26} "
            f"connections: {', '.join(toolhead['connections'])}{suffix}"
        )
    print("\nToolhead designs:")
    for design_id, design in catalog.designs.items():
        print(f"  {design_id:22} {design['name']:22} by {design['designer']}")
    print("\nComponents:")
    for kind in ("extruders", "hotends", "motors", "fans", "hotend_fans", "rgb"):
        print(f"  {kind:10}: {', '.join(catalog.component_options(kind))}")
    print("\nMotion motors (X, Y, Z):")
    for motor_id, motor in catalog.motion_motors.items():
        print(f"  {motor_id:24} {motor['name']} | {motor['rated_current']} A")
    print("\nCAN adapters (USB-to-CAN, for mainboards without native CAN):")
    for adapter_id, adapter in catalog.can_adapters.items():
        print(f"  {adapter_id:22} {adapter['manufacturer']} {adapter['name']} ({adapter['mcu']})")
    print("\nProbes: " + ", ".join(catalog.probe_options()))
    print("\nBed thermistors (for the [heater_bed] sensor_type):")
    for thermistor_id, thermistor in catalog.thermistors.items():
        print(f"  {thermistor_id:16} {thermistor['sensor_type']}")
    print("\nMains supplies (for the AC bed parts and the PSU input):")
    for mains_id, mains in catalog.mains.items():
        print(f"  {mains_id:14} {mains['label']}")


def _manifest_assumptions(selection) -> dict:
    """Data the bundle relied on at build time, kept for later audits."""
    toolhead = selection.toolhead or {}
    adxl = ((toolhead.get("pins") or {}).get("adxl") or {})
    return {
        "toolhead_accelerometer": (
            {"chip": adxl.get("chip"), "axes_map": adxl.get("axes_map") or "x,y,z"}
            if adxl
            else None
        )
    }


ROOT = Path(__file__).resolve().parent
# Kept in step with tools/clone_klipper.sh; a manifest names the Klipper it was checked against.
KLIPPER_PINNED = "e6c3e65fd583f2759f60dbec20a559e45d08fbd3"


def data_digest() -> str:
    """Hash the catalog files so a manifest can name the data it was built from."""
    digest = hashlib.sha256()
    for path in sorted((ROOT / "data").glob("*.json")):
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\x00")
        digest.update(path.read_bytes())
        digest.update(b"\x00")
    return digest.hexdigest()


def write_bundle(selection, out_dir: Path, generated_on: str) -> dict:
    config = render_printer_cfg(selection, generated_on)
    macros = render_macros_cfg(selection, generated_on)
    # Validate both files together: bed mesh and the starter macros moved out of
    # printer.cfg, but Klipper still loads them through the include.
    report = validate_config(config + ("\n" + macros if macros else ""), selection)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "printer.cfg").write_text(config, encoding="utf-8")
    macros_path = out_dir / "essential_macros.cfg"
    if macros:
        macros_path.write_text(macros, encoding="utf-8")
    elif macros_path.exists():
        # Regenerating with --no-starters must not leave a stale include target.
        macros_path.unlink()
    (out_dir / "FIRMWARE.md").write_text(render_firmware_md(selection), encoding="utf-8")
    (out_dir / "WIRING_AND_BOM.md").write_text(render_wiring_md(selection), encoding="utf-8")
    (out_dir / "VERIFY.md").write_text(
        render_verify_md(selection, str(out_dir)), encoding="utf-8"
    )
    frame_report = render_frame_fit_md(selection)
    frame_path = out_dir / "FRAME_FIT.md"
    if frame_report:
        frame_path.write_text(frame_report, encoding="utf-8")
    elif frame_path.exists():
        # Regenerating without frame measurements must not leave a stale report.
        frame_path.unlink()
    cut_report = render_cut_list_md(selection)
    cut_path = out_dir / "CUT_LIST.md"
    if cut_report:
        cut_path.write_text(cut_report, encoding="utf-8")
    elif cut_path.exists():
        # Regenerating without a cut list must not leave a stale one.
        cut_path.unlink()
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "generator_version": __version__,
        "provenance": {"klipper": KLIPPER_PINNED, "data_sha256": data_digest()},
        "generated_on": generated_on,
        "selection": {
            "printer": selection.printer["id"],
            "revision": selection.revision["id"],
            "bed_mm": selection.bed,
            "z_motors": selection.z_motors,
            "xy_drive": selection.xy_drive,
            "build_area_mm": {
                "x": selection.build_x,
                "y": selection.build_y,
                "z": selection.build_z,
            },
            "custom_bed": selection.custom_bed,
            "build_overridden": selection.build_overridden,
            "board": selection.board["id"],
            "variant": selection.variant["id"],
            "firmware": selection.firmware["id"],
            "toolhead": selection.toolhead["id"] if selection.toolhead else None,
            "toolhead_variant": selection.toolhead_variant["id"] if selection.toolhead_variant else None,
            "connection": selection.connection,
            "wiring": selection.wiring,
            "can_adapter": selection.can_adapter["id"] if selection.can_adapter else None,
            "starters": selection.starters,
            "homing": {
                "xy": selection.xy_homing,
                "z": selection.z_homing,
            },
            "probe": selection.probe["id"] if selection.probe else None,
            "probe_pins": {
                "sensor": selection.probe_pin,
                "control": selection.probe_control_pin,
            },
            "probe_offsets": {
                "x": selection.probe_x_offset,
                "y": selection.probe_y_offset,
            },
            "diag_pins": {"x": selection.xy_diag_x, "y": selection.xy_diag_y},
            "z_endstop": {"x": selection.z_endstop_x, "y": selection.z_endstop_y},
            "bed_soak": selection.bed_soak,
            "power": {
                "bed": {"type": selection.bed_power, "watts": selection.bed_watts},
                "hotend_watts": selection.hotend_watts,
                "psu_voltage": selection.psu_voltage,
                "mains": (selection.mains or {}).get("id"),
                "enclosed": selection.enclosed,
                "chamber_temp": selection.chamber_temp,
                "xy_motor_mount": selection.xy_motor_mount,
            },
            "filament": selection.filament,
            "xy_pulley": selection.xy_pulley,
            "frame": {
                "outer_x": selection.frame_outer_x,
                "outer_y": selection.frame_outer_y,
                "outer_z": selection.frame_outer_z,
                "inner_x": selection.frame_inner_x,
                "inner_y": selection.frame_inner_y,
                "inner_z": selection.frame_inner_z,
                "rail_x": selection.frame_rail_x,
                "rail_y": selection.frame_rail_y,
                "gantry_x": selection.frame_gantry_x,
                "gantry_y": selection.frame_gantry_y,
                "toolhead_width": selection.frame_toolhead_width,
                "toolhead_depth": selection.frame_toolhead_depth,
                "toolheads": selection.frame_toolhead_clearances or [],
                "chamber_items": selection.frame_chamber_items or [],
                "joint": selection.frame_joint,
                "corner_cube": selection.frame_corner_cube,
                "profile": selection.frame_profile,
                "derive": selection.frame_derive,
                "extrusion_width": selection.frame_extrusion_width,
                "margin": selection.frame_margin,
            },
            "geometry": selection.geometry_overrides,
            "machine": selection.defaults_overrides,
            "motion_motors": {
                axis: (
                    {"id": "custom", "rated_current": selection.motion_ratings[axis]}
                    if axis in selection.motion_ratings
                    else {"id": selection.motion_motors[axis]["id"]}
                )
                for axis in ("x", "y", "z")
            },
            "toolhead_design": selection.design["id"] if selection.design else None,
            "components": {
                "bed_thermistor": (
                    selection.bed_thermistor["id"] if selection.bed_thermistor else None
                ),
                "extruder": selection.extruder["id"] if selection.extruder else None,
                "hotend": selection.hotend["id"] if selection.hotend else None,
                "motor": selection.motor["id"] if selection.motor else None,
                "fans": selection.fans["id"] if selection.fans else None,
            "hotend_fan": selection.hotend_fan["id"] if selection.hotend_fan else None,
                "rgb": selection.rgb["id"] if selection.rgb else None,
            },
        },
        "assumptions": _manifest_assumptions(selection),
        "pin_data_confidence": selection.board["confidence"],
        "sources": selection.board["sources"],
        "validation": {
            "errors": report.errors,
            "warnings": report.warnings,
            "required_input": report.required_input,
        },
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def resolve_args(catalog: Catalog, args: argparse.Namespace):
    if not args.printer or not args.board or not args.bed:
        raise ConfigError("--printer, --bed and --board are required (or use --list / --matrix)")
    return catalog.resolve(
        args.printer,
        args.revision,
        args.bed,
        args.board,
        args.variant,
        args.firmware,
        args.toolhead,
        args.toolhead_variant,
        args.connection,
        args.can_adapter,
        args.toolhead_design,
        args.extruder,
        args.hotend,
        args.motor,
        args.fans,
        args.hotend_fan,
        args.rgb,
        args.build_x,
        args.build_y,
        args.build_z,
        not args.no_starters,
        args.probe,
        args.probe_pin,
        args.probe_control_pin,
        args.probe_x_offset,
        args.probe_y_offset,
        args.xy_homing,
        args.z_homing,
        args.xy_diag_x,
        args.xy_diag_y,
        args.z_endstop_x,
        args.z_endstop_y,
        args.bed_soak,
        z_motors=args.z_motors,
        xy_drive=args.xy_drive,
        gantry_corners=args.gantry_corners,
        z_positions=args.z_positions,
        level_points=args.level_points,
        z_rotation_distance=args.z_rotation_distance,
        z_gear_ratio=args.z_gear_ratio,
        max_velocity=args.max_velocity,
        max_accel=args.max_accel,
        max_z_velocity=args.max_z_velocity,
        max_z_accel=args.max_z_accel,
        square_corner_velocity=args.square_corner_velocity,
        bed_power=args.bed_power,
        bed_watts=args.bed_watts,
        hotend_watts=args.hotend_watts,
        psu_voltage=args.psu_voltage,
        mains=args.mains,
        enclosed=args.enclosed,
        chamber_temp=args.chamber_temp,
        xy_motor_mount=args.xy_motor_mount,
        bed_thermistor=args.bed_thermistor,
        xy_pulley=args.xy_pulley,
        filament=args.filament,
        motor_x=args.x_motor,
        motor_y=args.y_motor,
        motor_z=args.z_motor,
        rated_x=args.x_rated_current,
        rated_y=args.y_rated_current,
        rated_z=args.z_rated_current,
        frame_outer_x=args.frame_outer_x,
        frame_outer_y=args.frame_outer_y,
        frame_outer_z=args.frame_outer_z,
        frame_inner_x=args.frame_inner_x,
        frame_inner_y=args.frame_inner_y,
        frame_inner_z=args.frame_inner_z,
        frame_rail_x=args.rail_travel_x,
        frame_rail_y=args.rail_travel_y,
        frame_gantry_x=args.gantry_x,
        frame_gantry_y=args.gantry_y,
        frame_toolhead_width=args.toolhead_width,
        frame_toolhead_depth=args.toolhead_depth,
        frame_toolhead_clearances=args.toolhead_clearance,
        frame_chamber_items=args.chamber_item,
        frame_joint=args.frame_joint,
        frame_corner_cube=args.frame_corner_cube,
        frame_profile=args.frame_profile,
        frame_derive=args.frame_derive,
        frame_extrusion_width=args.extrusion_width,
        frame_margin=args.frame_margin,
    )



DIAG_PLACEHOLDERS = {"REPLACE_WITH_X_DIAG_PIN", "REPLACE_WITH_Y_DIAG_PIN"}


def _manifest_override(value, default):
    """Keep a recorded override, but drop values that are just the default."""
    if value is None or value == "":
        return None
    if default is not None and str(value) == str(default):
        return None
    return value


def _manifest_present(block: dict, key: str):
    """Read an optional manifest key, preserving an explicit empty override."""
    return block[key] if key in block else None


def read_manifest(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"could not read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path} is not valid JSON: {exc}") from exc


def _motion_choice(block: dict, axis: str) -> tuple[str | None, str | None]:
    """Read one axis's motor id or custom rating from a manifest block."""
    entry = block.get(axis) or {}
    if entry.get("id") == "custom":
        return None, entry.get("rated_current")
    return entry.get("id"), None


def selection_from_manifest(
    catalog: Catalog,
    manifest: dict,
    gantry_corners: str | None = None,
    z_positions: str | None = None,
    level_points: str | None = None,
    frame_outer_x: str | None = None,
    frame_outer_y: str | None = None,
    frame_outer_z: str | None = None,
    frame_inner_x: str | None = None,
    frame_inner_y: str | None = None,
    frame_inner_z: str | None = None,
    frame_rail_x: str | None = None,
    frame_rail_y: str | None = None,
    frame_gantry_x: str | None = None,
    frame_gantry_y: str | None = None,
    frame_toolhead_width: str | None = None,
    frame_toolhead_depth: str | None = None,
    frame_toolhead_clearances: list[str] | None = None,
    frame_chamber_items: list[str] | None = None,
    frame_joint: str | None = None,
    frame_corner_cube: str | None = None,
    frame_profile: str | None = None,
    frame_derive: bool = False,
    frame_extrusion_width: str | None = None,
    frame_margin: str | None = None,
):
    """Rebuild a selection from a bundle's manifest.json.

    The geometry flags replace the coordinates the manifest recorded, so a
    measured frame can be applied without retyping the rest of the selection.
    """
    version = manifest.get("schema_version")
    if version != MANIFEST_SCHEMA_VERSION:
        raise ConfigError(
            f"manifest schema_version {version!r} is not supported by this generator "
            f"(expected {MANIFEST_SCHEMA_VERSION}); regenerate the bundle from the form or CLI"
        )
    selection = manifest.get("selection")
    if not isinstance(selection, dict):
        raise ConfigError("manifest has no selection block; regenerate the bundle")
    build = selection.get("build_area_mm") or {}
    # Only pass travel limits back when the bundle overrode them; passing the
    # preset values would look like a custom build area and rescale QGL/Z-tilt.
    overridden = bool(selection.get("build_overridden"))
    homing = selection.get("homing") or {}
    pins = selection.get("probe_pins") or {}
    offsets = selection.get("probe_offsets") or {}
    diag = selection.get("diag_pins") or {}
    switch = selection.get("z_endstop") or {}
    geometry = selection.get("geometry") or {}
    machine = selection.get("machine") or {}
    components = selection.get("components") or {}
    motion = selection.get("motion_motors") or {}
    motor_x, rated_x = _motion_choice(motion, "x")
    motor_y, rated_y = _motion_choice(motion, "y")
    motor_z, rated_z = _motion_choice(motion, "z")
    power = selection.get("power") or {}
    bed_power = (power.get("bed") or {}).get("type")
    bed_watts = (power.get("bed") or {}).get("watts")
    hotend_watts = power.get("hotend_watts")
    psu_voltage = power.get("psu_voltage")
    mains = power.get("mains")
    enclosed = bool(power.get("enclosed"))
    chamber_temp = power.get("chamber_temp")
    xy_motor_mount = power.get("xy_motor_mount")
    bed_thermistor = components.get("bed_thermistor")
    xy_pulley = selection.get("xy_pulley")
    filament = selection.get("filament")
    frame = selection.get("frame") or {}
    probe = catalog.probes.get(selection.get("probe")) or {}
    return catalog.resolve(
        selection.get("printer"),
        selection.get("revision"),
        selection.get("bed_mm"),
        selection.get("board"),
        selection.get("variant"),
        selection.get("firmware"),
        selection.get("toolhead"),
        selection.get("toolhead_variant"),
        selection.get("connection"),
        selection.get("can_adapter"),
        selection.get("toolhead_design"),
        components.get("extruder"),
        components.get("hotend"),
        components.get("motor"),
        components.get("fans"),
        components.get("hotend_fan"),
        components.get("rgb"),
        build.get("x") if overridden else None,
        build.get("y") if overridden else None,
        build.get("z") if overridden else None,
        selection.get("starters", True),
        selection.get("probe"),
        pins.get("sensor"),
        pins.get("control"),
        _manifest_override(offsets.get("x"), probe.get("x_offset")),
        _manifest_override(offsets.get("y"), probe.get("y_offset")),
        homing.get("xy") or "endstop",
        homing.get("z") or "probe",
        None if diag.get("x") in (None, "") or diag.get("x") in DIAG_PLACEHOLDERS else diag["x"],
        None if diag.get("y") in (None, "") or diag.get("y") in DIAG_PLACEHOLDERS else diag["y"],
        switch.get("x") or None,
        switch.get("y") or None,
        selection.get("bed_soak"),
        z_motors=selection.get("z_motors"),
        xy_drive=selection.get("xy_drive"),
        gantry_corners=gantry_corners
        or ";".join(geometry.get("gantry_corners") or [])
        or None,
        z_positions=z_positions or ";".join(geometry.get("z_positions") or []) or None,
        level_points=level_points or ";".join(geometry.get("points") or []) or None,
        z_rotation_distance=_manifest_present(machine, "z_rotation_distance"),
        z_gear_ratio=_manifest_present(machine, "z_gear_ratio"),
        max_velocity=_manifest_present(machine, "max_velocity"),
        max_accel=_manifest_present(machine, "max_accel"),
        max_z_velocity=_manifest_present(machine, "max_z_velocity"),
        max_z_accel=_manifest_present(machine, "max_z_accel"),
        square_corner_velocity=_manifest_present(machine, "square_corner_velocity"),
        motor_x=motor_x,
        motor_y=motor_y,
        motor_z=motor_z,
        rated_x=rated_x,
        rated_y=rated_y,
        rated_z=rated_z,
        bed_power=bed_power,
        bed_watts=bed_watts,
        hotend_watts=hotend_watts,
        psu_voltage=psu_voltage,
        mains=mains,
        enclosed=enclosed,
        chamber_temp=chamber_temp,
        xy_motor_mount=xy_motor_mount,
        bed_thermistor=bed_thermistor,
        xy_pulley=xy_pulley,
        filament=filament,
        frame_outer_x=(
            frame_outer_x if frame_outer_x is not None else frame.get("outer_x")
        ),
        frame_outer_y=(
            frame_outer_y if frame_outer_y is not None else frame.get("outer_y")
        ),
        frame_outer_z=(
            frame_outer_z if frame_outer_z is not None else frame.get("outer_z")
        ),
        frame_inner_x=(
            frame_inner_x if frame_inner_x is not None else frame.get("inner_x")
        ),
        frame_inner_y=(
            frame_inner_y if frame_inner_y is not None else frame.get("inner_y")
        ),
        frame_inner_z=(
            frame_inner_z if frame_inner_z is not None else frame.get("inner_z")
        ),
        frame_rail_x=(
            frame_rail_x if frame_rail_x is not None else frame.get("rail_x")
        ),
        frame_rail_y=(
            frame_rail_y if frame_rail_y is not None else frame.get("rail_y")
        ),
        frame_gantry_x=(
            frame_gantry_x if frame_gantry_x is not None else frame.get("gantry_x")
        ),
        frame_gantry_y=(
            frame_gantry_y if frame_gantry_y is not None else frame.get("gantry_y")
        ),
        frame_toolhead_width=(
            frame_toolhead_width
            if frame_toolhead_width is not None
            else frame.get("toolhead_width")
        ),
        frame_toolhead_depth=(
            frame_toolhead_depth
            if frame_toolhead_depth is not None
            else frame.get("toolhead_depth")
        ),
        frame_toolhead_clearances=(
            frame_toolhead_clearances
            if frame_toolhead_clearances is not None
            else frame.get("toolheads")
        ),
        frame_chamber_items=(
            frame_chamber_items
            if frame_chamber_items is not None
            else frame.get("chamber_items")
        ),
        frame_joint=(
            frame_joint if frame_joint is not None else frame.get("joint")
        ),
        frame_corner_cube=(
            frame_corner_cube
            if frame_corner_cube is not None
            else frame.get("corner_cube")
        ),
        frame_profile=(
            frame_profile if frame_profile is not None else frame.get("profile")
        ),
        frame_derive=frame_derive or bool(frame.get("derive")),
        frame_extrusion_width=(
            frame_extrusion_width
            if frame_extrusion_width is not None
            else frame.get("extrusion_width")
        ),
        frame_margin=(
            frame_margin if frame_margin is not None else frame.get("margin")
        ),
    )

def matrix_selections(catalog: Catalog):
    """Yield the selections used by ``--matrix``: every printer, revision,
    bed size, board, firmware option and XY drive the hardware supports."""
    for printer_id, printer in catalog.printers.items():
        for revision in printer["revisions"]:
            for bed in printer["sizes"]:
                for board_id in catalog.boards:
                    board = catalog.boards[board_id]
                    has_awd_slots = {"x1", "y1"} <= set(board["pins"])
                    drives = [
                        drive["id"]
                        for drive in printer.get("xy_drives", [{"id": "ab"}])
                        if drive["id"] == "ab" or has_awd_slots
                    ]
                    for firmware in board["firmware_options"]:
                        for drive in drives:
                            toolhead = {}
                            if drive == "awd" and awd_needs_toolhead(board):
                                # The second X and Y motors take the E sockets, so the
                                # extruder has to move to a toolhead board. A USB
                                # board needs no CAN adapter, so it suits every board.
                                toolhead = {
                                    "toolhead_id": "btt_ebb_sb2209_usb",
                                    "connection": "usb",
                                }
                            yield catalog.resolve(
                                printer_id,
                                revision["id"],
                                bed,
                                board_id,
                                board["variants"][0]["id"],
                                firmware["id"],
                                xy_drive=drive,
                                **toolhead,
                            )


# Flags that describe the selection. With --from-manifest the manifest owns
# them, so passing one would be silently ignored; reject the mix instead.
SELECTION_FLAGS = (
    ("printer", "--printer"),
    ("revision", "--revision"),
    ("bed", "--bed"),
    ("board", "--board"),
    ("variant", "--variant"),
    ("firmware", "--firmware"),
    ("toolhead", "--toolhead"),
    ("toolhead_variant", "--toolhead-variant"),
    ("connection", "--connection"),
    ("can_adapter", "--can-adapter"),
    ("toolhead_design", "--toolhead-design"),
    ("extruder", "--extruder"),
    ("hotend", "--hotend"),
    ("motor", "--motor"),
    ("x_motor", "--x-motor"),
    ("y_motor", "--y-motor"),
    ("z_motor", "--z-motor"),
    ("x_rated_current", "--x-rated-current"),
    ("y_rated_current", "--y-rated-current"),
    ("z_rated_current", "--z-rated-current"),
    ("bed_power", "--bed-power"),
    ("bed_watts", "--bed-watts"),
    ("hotend_watts", "--hotend-watts"),
    ("psu_voltage", "--psu-voltage"),
    ("mains", "--mains"),
    ("enclosed", "--enclosed"),
    ("chamber_temp", "--chamber-temp"),
    ("xy_motor_mount", "--xy-motor-mount"),
    ("bed_thermistor", "--bed-thermistor"),
    ("xy_pulley", "--xy-pulley"),
    ("filament", "--filament"),
    ("fans", "--fans"),
    ("hotend_fan", "--hotend-fan"),
    ("rgb", "--rgb"),
    ("build_x", "--build-x"),
    ("build_y", "--build-y"),
    ("build_z", "--build-z"),
    ("probe", "--probe"),
    ("probe_pin", "--probe-pin"),
    ("probe_control_pin", "--probe-control-pin"),
    ("probe_x_offset", "--probe-x-offset"),
    ("probe_y_offset", "--probe-y-offset"),
    ("xy_homing", "--xy-homing"),
    ("z_homing", "--z-homing"),
    ("xy_diag_x", "--xy-diag-x"),
    ("xy_diag_y", "--xy-diag-y"),
    ("z_endstop_x", "--z-endstop-x"),
    ("z_endstop_y", "--z-endstop-y"),
    ("bed_soak", "--bed-soak"),
    ("z_motors", "--z-motors"),
    ("xy_drive", "--xy-drive"),
    ("z_rotation_distance", "--z-rotation-distance"),
    ("z_gear_ratio", "--z-gear-ratio"),
    ("max_velocity", "--max-velocity"),
    ("max_accel", "--max-accel"),
    ("max_z_velocity", "--max-z-velocity"),
    ("max_z_accel", "--max-z-accel"),
    ("square_corner_velocity", "--square-corner-velocity"),
    ("no_starters", "--no-starters"),
)


def rejected_with_manifest(args: argparse.Namespace, parser: argparse.ArgumentParser) -> list[str]:
    """Selection flags the user passed that --from-manifest would ignore."""
    return [
        flag
        for dest, flag in SELECTION_FLAGS
        if getattr(args, dest) != parser.get_default(dest)
    ]


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    catalog = Catalog()
    generated_on = date.today().isoformat()

    try:
        if args.list:
            show_catalog(catalog)
            return 0

        if args.matrix and args.from_manifest:
            raise ConfigError(
                "--matrix and --from-manifest cannot be combined: --matrix "
                "generates every combination, --from-manifest rebuilds one bundle"
            )
        if args.matrix and args.strict:
            raise ConfigError(
                "--strict checks one bundle; use --fail-on-errors with --matrix"
            )
        if args.matrix:
            root = Path(args.out)
            count = 0
            had_errors = False
            for selection in matrix_selections(catalog):
                manifest = write_bundle(
                    selection, root / selection.slug, generated_on
                )
                errors = manifest["validation"]["errors"]
                if errors:
                    had_errors = True
                    print(
                        f"ERROR {selection.slug}: {'; '.join(errors)}",
                        file=sys.stderr,
                    )
                count += 1
            print(f"Generated {count} bundles in {root}")
            return 1 if had_errors and args.fail_on_errors else 0

        if args.from_manifest:
            ignored = rejected_with_manifest(args, parser)
            if ignored:
                raise ConfigError(
                    f"--from-manifest reads the selection from the manifest, so "
                    f"{', '.join(ignored)} would be ignored; drop "
                    f"{'them' if len(ignored) > 1 else 'it'}. Only --out, "
                    "--gantry-corners, --z-positions, --level-points and the frame "
                    "measurements apply"
                )
            manifest_payload = read_manifest(Path(args.from_manifest))
            selection = selection_from_manifest(
                catalog,
                manifest_payload,
                gantry_corners=args.gantry_corners,
                z_positions=args.z_positions,
                level_points=args.level_points,
                frame_outer_x=args.frame_outer_x,
                frame_outer_y=args.frame_outer_y,
                frame_outer_z=args.frame_outer_z,
                frame_inner_x=args.frame_inner_x,
                frame_inner_y=args.frame_inner_y,
                frame_inner_z=args.frame_inner_z,
                frame_rail_x=args.rail_travel_x,
                frame_rail_y=args.rail_travel_y,
                frame_gantry_x=args.gantry_x,
                frame_gantry_y=args.gantry_y,
                frame_toolhead_width=args.toolhead_width,
                frame_toolhead_depth=args.toolhead_depth,
                frame_toolhead_clearances=args.toolhead_clearance,
                frame_chamber_items=args.chamber_item,
                frame_joint=args.frame_joint,
                frame_corner_cube=args.frame_corner_cube,
                frame_profile=args.frame_profile,
                frame_derive=args.frame_derive,
                frame_extrusion_width=args.extrusion_width,
                frame_margin=args.frame_margin,
            )
            out_dir = Path(args.out)
            if args.out == parser.get_default("out"):
                out_dir = out_dir / selection.slug
        else:
            selection = resolve_args(catalog, args)
            out_dir = Path(args.out)
        manifest = write_bundle(selection, out_dir, generated_on)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        if args.explain:
            payload = json.dumps(exc.as_dict(), sort_keys=True)
            print(f"reason: {payload}", file=sys.stderr)
        return 2

    report = manifest["validation"]
    print(f"Wrote bundle for {selection.name}")
    print(f"  output: {out_dir}")
    print(f"  errors: {len(report['errors'])}  warnings: {len(report['warnings'])}")
    for error in report["errors"]:
        print(f"  ERROR: {error}", file=sys.stderr)
    for warning in report["warnings"]:
        print(f"  warning: {warning}")
    print(f"  user input still required: {', '.join(report['required_input'])}")
    if args.strict:
        config = (out_dir / "printer.cfg").read_text(encoding="utf-8")
        missing = sorted(set(re.findall(r"REPLACE_WITH[A-Z_]*", config)))
        if missing:
            print(
                f"ERROR {out_dir.name}: still needs {', '.join(missing)}",
                file=sys.stderr,
            )
            return 1
    return 1 if report["errors"] and args.fail_on_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
