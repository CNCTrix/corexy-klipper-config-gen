"""Render the hardware compatibility page from ``data/*.json``.

    python tools/build_compat.py          # write docs/HARDWARE.md and README.md
    python tools/build_compat.py --check  # fail if either is out of date

The page is committed so it can be read on GitHub Pages; ``--check`` and
``tests/test_compat_page.py`` keep it in step with the data. Every catalog the
generator reads is listed: printers, mainboards and their firmware options,
toolhead boards and their firmware, USB-to-CAN adapters, probes and homing,
mechanical toolhead designs, and the extruder/hotend/motor/fan/RGB components.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "docs" / "HARDWARE.md"
README = ROOT / "README.md"
CREDITS_BEGIN = "<!-- BEGIN GENERATED: toolhead-credits -->"
CREDITS_END = "<!-- END GENERATED: toolhead-credits -->"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from corexycfg.model import awd_needs_toolhead


def load(name: str):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def escape(text: object) -> str:
    return str(text).replace("|", "\\|")


def can_state(board: dict) -> object:
    return board.get("can", {}).get("native")


def board_name(board: dict) -> str:
    return f"{escape(board['name'])} (`{board['id']}`)"


def source_status() -> dict | None:
    """The weekly source check's last run, written by ``check_sources.py``."""
    try:
        return json.loads((ROOT / "tools" / "source_status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def source_status_line() -> str:
    status = source_status()
    if not status:
        return (
            "Source links have not been checked yet; run "
            "`python tools/check_sources.py --write-status tools/source_status.json`."
        )
    problems = len(status.get("problems") or [])
    detail = "all reachable" if not problems else f"{problems} need attention"
    return (
        f"Source links last checked **{escape(status['checked'])}**: "
        f"{status['urls']} URLs and {status['references']} reference files, {detail}. "
        "The weekly `source-links` workflow rewrites this date."
    )


def board_source(board: dict) -> str:
    """First provenance entry: a clickable URL or the vendored reference path."""
    for source in board.get("sources") or []:
        text = str(source)
        if text.startswith(("http://", "https://")):
            return f"[link]({text})"
        return f"`{escape(text)}`"
    return "—"


def bed_output_label(board: dict) -> str:
    """The wattage a 24 V DC bed may draw through the BED output."""
    amps = (board.get("supply") or {}).get("bed_output_amps")
    return f"{amps * 24:g} W" if amps else "—"


def can_label(board: dict) -> str:
    state = can_state(board)
    if state is True:
        return "yes"
    if state is False:
        return "no"
    return "undocumented"


def awd_label(board: dict) -> str:
    """How the board reaches AWD: directly, through a toolhead, or not at all."""

    pins = board["pins"]
    if "x1" not in pins or "y1" not in pins:
        return "—"
    return "toolhead board required" if awd_needs_toolhead(board) else "direct"


def adapter_label(board: dict) -> str:
    state = can_state(board)
    if state is True:
        return "not needed"
    if state is False:
        return "required for CAN toolheads"
    return "recommended for CAN toolheads"


def toolhead_name(toolhead: dict) -> str:
    name = toolhead["name"]
    if name.startswith(toolhead["manufacturer"]):
        return f"{escape(name)} (`{toolhead['id']}`)"
    return f"{escape(toolhead['manufacturer'])} {escape(name)} (`{toolhead['id']}`)"


def connections_label(toolhead: dict) -> str:
    return ", ".join(connection.upper() for connection in toolhead["connections"])


def accelerometer_label(toolhead: dict) -> str:
    adxl = (toolhead.get("pins") or {}).get("adxl") or {}
    return f"`{adxl['chip']}`" if adxl.get("chip") else "none"


def measured_label(toolhead: dict) -> str:
    return toolhead.get("hardware_verified") or "no"


def axes_map_label(toolhead: dict) -> str:
    adxl = (toolhead.get("pins") or {}).get("adxl") or {}
    if not adxl.get("chip"):
        return "not applicable"
    return f"`{adxl.get('axes_map', 'x,y,z')}`"


def axes_confirmed_label(toolhead: dict) -> str:
    adxl = (toolhead.get("pins") or {}).get("adxl") or {}
    if not adxl.get("chip"):
        return "not applicable"
    return adxl.get("axes_map_confirmed") or "not yet"


def matrix_cell(board: dict, toolhead: dict) -> str:
    parts = []
    if "can" in toolhead["connections"]:
        parts.append("CAN" if can_state(board) is True else "CAN*")
    if "usb" in toolhead["connections"]:
        parts.append("USB")
    return " + ".join(parts) or "—"


def ids(values: list[str]) -> str:
    return ", ".join(f"`{escape(value)}`" for value in values) or "—"


def optional(value: object) -> str:
    return escape(value) if value not in (None, "") else "—"


def size_label(printer: dict) -> str:
    sizes = printer.get("sizes", {})
    if not sizes:
        return "—"
    labels = []
    for size, geometry in sizes.items():
        z = geometry.get("z_max")
        labels.append(f"{size} x {size} x {z}" if z else f"{size} x {size}")
    return ", ".join(labels)


def revision_label(printer: dict) -> str:
    revisions = printer.get("revisions", [])
    return ", ".join(escape(revision["label"]) for revision in revisions) or "—"


def firmware_label(option: dict) -> str:
    parts = [option.get("mcu"), option.get("bootloader"), option.get("clock")]
    return ", ".join(escape(part) for part in parts if part)


def can_speed_label(speed: object) -> str:
    try:
        value = int(speed)
    except (TypeError, ValueError):
        return optional(speed)
    if value and value % 1_000_000 == 0:
        return f"{value // 1_000_000} Mbit/s"
    if value and value % 1000 == 0:
        return f"{value // 1000} kbit/s"
    return str(value)


def probe_pins(probe: dict) -> str:
    if not probe.get("uses_pin"):
        return "none"
    if probe.get("needs_control_pin"):
        return "sensor + control"
    return "sensor"


def probe_name(probe: dict) -> str:
    source = probe.get("source")
    name = escape(probe["name"])
    linked = f"[{name}]({source})" if source else name
    return f"{linked} (`{probe['id']}`)"


def probe_note(probe: dict) -> str:
    notes = probe.get("notes") or []
    if isinstance(notes, str):
        notes = [notes]
    return escape(" ".join(notes)) if notes else "—"


def design_name(design: dict) -> str:
    name = escape(design["name"])
    url = design.get("url")
    linked = f"[{name}]({url})" if url else name
    return f"{linked} (`{design['id']}`)"


def design_printers(design: dict) -> str:
    printers = design.get("printers", "")
    if isinstance(printers, list):
        return escape(", ".join(printers)) or "—"
    return optional(printers)


def design_options(design: dict, key: str) -> str:
    options = design.get(key) or []
    return ", ".join(f"`{escape(option)}`" for option in options) or "—"


def design_link(design: dict) -> str:
    url = design.get("url")
    return f"[project]({url})" if url else "—"


def credits_block() -> str:
    """The README credit table, generated so it cannot drift from the catalog."""
    rows = [
        "| Design | Designer / project | Link | Licence |",
        "| --- | --- | --- | --- |",
    ]
    for design in load("toolhead_designs.json")["designs"]:
        rows.append(
            f"| {escape(design['name'])} | {optional(design.get('designer'))} | "
            f"{design_link(design)} | {optional(design.get('license'))} |"
        )
    return "\n".join(rows)


def render_readme(text: str) -> str:
    """Rewrite the marked region of README.md, leaving every other line alone."""
    start = text.index(CREDITS_BEGIN) + len(CREDITS_BEGIN)
    end = text.index(CREDITS_END)
    return text[:start] + "\n" + credits_block() + "\n" + text[end:]


def firmware_rows(boards: list[dict]) -> list[str]:
    rows = [
        "| Mainboard | MCU | Bootloader | Clock | Note |",
        "| --- | --- | --- | --- | --- |",
    ]
    for board in boards:
        for option in board.get("firmware_options") or []:
            note = optional(option.get("note"))
            rows.append(
                f"| {board_name(board)} `{escape(option['id'])}` | "
                f"{optional(option.get('mcu'))} | {optional(option.get('bootloader'))} | "
                f"{optional(option.get('clock'))} | {note} |"
            )
    return rows


def adapter_rows(adapters: list[dict]) -> list[str]:
    rows = [
        "| Adapter | MCU | Firmware |",
        "| --- | --- | --- |",
    ]
    for adapter in adapters:
        rows.append(
            f"| {escape(adapter['manufacturer'])} {escape(adapter['name'])} "
            f"(`{adapter['id']}`) | {escape(adapter['mcu'])} | {escape(adapter['firmware'])} |"
        )
    return rows


def build() -> str:
    printers = load("printers.json")["printers"]
    boards = load("boards.json")["boards"]
    toolheads = load("toolheads.json")["toolheads"]
    adapters = load("can_adapters.json")["adapters"]
    probes = load("probes.json")["probes"]
    designs = load("toolhead_designs.json")["designs"]
    components = load("toolhead_components.json")
    thermistors = load("thermistors.json")["thermistors"]
    firmware_option_count = sum(len(board.get("firmware_options") or []) for board in boards)

    native = [board for board in boards if can_state(board) is True]
    without = [board for board in boards if can_state(board) is not True]
    awd_boards = [board for board in boards if awd_label(board) != "—"]
    awd_direct = [board for board in awd_boards if awd_label(board) == "direct"]
    can_toolheads = [t for t in toolheads if "can" in t["connections"]]
    hotend_fan_names = {fan["id"]: fan["name"] for fan in components["hotend_fans"]}
    component_counts = [
        (label, key) for key, label in (
            ("extruders", "extruders"),
            ("hotends", "hotends"),
            ("motors", "motors"),
            ("fans", "part-cooling fans"),
            ("hotend_fans", "hotend fans"),
            ("rgb", "RGB options"),
        )
    ]

    lines = [
        "# Hardware compatibility",
        "",
        "<!-- Generated by tools/build_compat.py from data/*.json. Do not edit by hand. -->",
        "",
        f"This page lists everything the generator accepts: {len(printers)} printer families, "
        f"{len(boards)} mainboards with {firmware_option_count} firmware options, "
        f"{len(toolheads)} toolhead boards, {len(adapters)} USB-to-CAN adapters, "
        f"{len(probes)} probe/homing choices, {len(designs)} mechanical toolhead designs, "
        f"{sum(len(components[key]) for _, key in component_counts)} mechanical components "
        f"and {len(thermistors)} thermistors. "
        f"{len(native)} mainboards have a native CAN bus; the other {len(without)} need an "
        f"adapter for a CAN toolhead. USB toolheads work on every mainboard. "
        f"{len(awd_boards)} mainboards support AWD: {len(awd_direct)} directly and "
        f"{len(awd_boards) - len(awd_direct)} only with the extruder on a toolhead board.",
        "",
        "`CAN*` in the matrix marks a CAN toolhead on a mainboard without native CAN: it "
        "works, but only through a USB-to-CAN adapter from the table further down.",
        "",
        "## Printers",
        "",
        "Bed sizes are the `X x Y x Z` build volumes in mm that `--bed` accepts.",
        "",
        "| Printer | Kinematics | Leveling | Z motors | Bed sizes (mm) | Revisions |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for printer in printers:
        lines.append(
            f"| {escape(printer['name'])} (`{printer['id']}`) | {escape(printer['kinematics'])} | "
            f"{escape(printer['leveling'])} | {printer['z_motors']} | {size_label(printer)} | "
            f"{revision_label(printer)} |"
        )

    lines += [
        "",
        "## Mainboards",
        "",
        "AWD needs four XY drivers. On an eight-driver board the second X and Y motors "
        "take the E sockets, so AWD there requires a toolhead board that drives the "
        "extruder; a board without `x1`/`y1` roles cannot run AWD at all.",
        "",
        "`Max 24 V bed` is the wattage a 24 V DC bed may draw through the board's "
        "BED output (its vendor current rating × 24 V); an AC bed is not limited by "
        "it, because the board only switches an SSR. `—` means the vendor publishes "
        "no rating, so the wiring plan uses 240 W (10 A) as the planning threshold.",
        "",
        source_status_line(),
        "",
        "| Mainboard | Native CAN | USB-to-CAN adapter | AWD | Max 24 V bed | Source |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for board in boards:
        lines.append(
            f"| {board_name(board)} | {can_label(board)} | {adapter_label(board)} | "
            f"{awd_label(board)} | {bed_output_label(board)} | {board_source(board)} |"
        )

    lines += [
        "",
        "## Mainboard firmware",
        "",
        "Each row is one `--firmware` choice. Check the chip marking before flashing: an "
        "option list is not a promise that the board shipped with that MCU.",
        "",
        *firmware_rows(boards),
        "",
        "## Toolhead boards",
        "",
        "The accelerometer is the onboard sensor the board's config enables; "
        "`Axes map` is the `axes_map` that config uses, so a rotated sensor is "
        "measured on the right axes. Boards whose reference gives none use "
        "Klipper's default `x,y,z`. `Axes confirmed` is the date a rotated map "
        "was proven with `ACCELEROMETER_QUERY`. `Measured` is the date a board was "
        "checked pin by pin with a multimeter; `no` means the pins are only "
        "matched to the vendor's documentation.",
        "",
        "| Toolhead board | Connections | Accelerometer | Axes map | Axes confirmed | "
        "Measured | Adapter on boards without native CAN |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for toolhead in toolheads:
        needs = "yes (CAN)" if "can" in toolhead["connections"] else "no"
        lines.append(
            f"| {toolhead_name(toolhead)} | {connections_label(toolhead)} | "
            f"{accelerometer_label(toolhead)} | {axes_map_label(toolhead)} | "
            f"{axes_confirmed_label(toolhead)} | {measured_label(toolhead)} | {needs} |"
        )

    lines += [
        "",
        "## Toolhead board firmware",
        "",
        "CAN toolheads are flashed over CAN (CanBoot/Katapult); USB toolheads over USB.",
        "",
        "| Toolhead board | MCU | Bootloader | Clock | CAN pins | CAN speed | USB pins |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for toolhead in toolheads:
        firmware = toolhead.get("firmware") or {}
        lines.append(
            f"| {toolhead_name(toolhead)} | {optional(firmware.get('mcu'))} | "
            f"{optional(firmware.get('bootloader'))} | {optional(firmware.get('clock'))} | "
            f"{optional(firmware.get('can_pins'))} | {can_speed_label(firmware.get('can_speed'))} | "
            f"{optional(firmware.get('usb_pins'))} |"
        )

    lines += [
        "",
        "## Compatibility matrix",
        "",
        "Rows are toolhead boards, columns are mainboards by id.",
        "",
        "| Toolhead board | " + " | ".join(f"`{b['id']}`" for b in boards) + " |",
        "| --- |" + " --- |" * len(boards),
    ]
    for toolhead in toolheads:
        cells = [matrix_cell(board, toolhead) for board in boards]
        lines.append(f"| {toolhead_name(toolhead)} | " + " | ".join(cells) + " |")

    lines += [
        "",
        "## USB-to-CAN adapters",
        "",
        *adapter_rows(adapters),
        "",
        f"All {len(can_toolheads)} CAN toolheads need one of these adapters on a mainboard "
        "without native CAN; the generator records the chosen adapter in `printer.cfg`, "
        "`FIRMWARE.md`, `WIRING_AND_BOM.md`, `VERIFY.md` and `manifest.json`.",
        "",
        "## Probes and Z homing",
        "",
        "Offsets are starting values: run `PROBE_CALIBRATE` before printing. `--z-homing probe` "
        "homes Z on the probe; `--z-homing endstop` uses a physical Z endstop, which is what "
        "the `none` row below means.",
        "",
        "| Probe / homing choice | `[section]` | Pin | Virtual endstop | X offset | Y offset | Note |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for probe in probes:
        lines.append(
            f"| {probe_name(probe)} | `{escape(probe['section'])}` | {probe_pins(probe)} | "
            f"{'yes' if probe.get('virtual_endstop') else 'no'} | "
            f"{optional(probe.get('x_offset'))} | {optional(probe.get('y_offset'))} | "
            f"{probe_note(probe)} |"
        )

    lines += [
        "",
        "X/Y home on physical endstops, or on TMC sensorless homing when `--xy-diag-x` / "
        "`--xy-diag-y` are set; sensorless needs real DIAG pins and `SGTHRS` tuning. The "
        "`sensorless` row above is the X/Y virtual-endstop choice, not a Z probe.",
        "",
        "## Toolhead designs",
        "",
        "Mechanical toolheads, the extruders and hotends each accepts, and the fan/RGB setup "
        "it normally ships with. Values are editable starting points, not manufacturer "
        "specifications.",
        "",
        "| Design | Designer | License | Printers | Typical fans | Hotend fan | RGB LEDs | Extruder options | Hotend options |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for design in designs:
        lines.append(
            f"| {design_name(design)} | {optional(design.get('designer'))} | "
            f"{optional(design.get('license'))} | {design_printers(design)} | "
            f"{optional(design.get('typical_fans'))} | "
            f"{optional(hotend_fan_names.get(design.get('hotend_fan'), design.get('hotend_fan')))} | "
            f"{optional(design.get('typical_rgb_count'))} | "
            f"{design_options(design, 'extruder_options')} | "
            f"{design_options(design, 'hotend_options')} |"
        )

    lines += [
        "",
        "## Mechanical components",
        "",
        f"Starting values for {sum(len(components[key]) for _, key in component_counts)} "
        f"components and {len(thermistors)} thermistors. Run current, rotation distance "
        "and pressure advance are tuning points: calibrate them on the printer.",
        "",
        "### Extruders",
        "",
        "| Extruder | Gear ratio | Rotation distance | Full steps/rotation | Run current | Note |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for extruder in components["extruders"]:
        lines.append(
            f"| {escape(extruder['name'])} (`{extruder['id']}`) | "
            f"{optional(extruder.get('gear_ratio'))} | {optional(extruder.get('rotation_distance'))} | "
            f"{optional(extruder.get('full_steps_per_rotation'))} | "
            f"{optional(extruder.get('run_current'))} | {optional(extruder.get('notes'))} |"
        )

    lines += [
        "",
        "### Hotends",
        "",
        "Hotend max temp is the part's own rating. The sensor limit is the top of "
        "its thermistor's published range or Klipper table; `printer.cfg` uses the "
        "lower of the two and the generator warns when they differ.",
        "",
        "| Hotend | Max temp | Thermistor | Sensor limit | Nozzle | Note |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    sensor_limits = {
        str(thermistor["sensor_type"]): thermistor.get("max_temp_c")
        for thermistor in thermistors
    }
    for hotend in components["hotends"]:
        lines.append(
            f"| {escape(hotend['name'])} (`{hotend['id']}`) | {optional(hotend.get('max_temp'))} | "
            f"{optional(hotend.get('thermistor'))} | "
            f"{optional(sensor_limits.get(str(hotend.get('thermistor'))))} | "
            f"{optional(hotend.get('nozzle_diameter'))} | "
            f"{optional(hotend.get('notes'))} |"
        )

    lines += [
        "",
        "### Thermistors",
        "",
        "Bed-sensor choices, plus hotend sensors that are documented here for "
        "reference (the hotend thermistor comes from the selected hotend). The "
        "maximum is the published part rating or the top of Klipper's table.",
        "",
        "| Thermistor | Klipper sensor type | Max temp | Note |",
        "| --- | --- | --- | --- |",
    ]
    for thermistor in thermistors:
        lines.append(
            f"| {escape(thermistor['label'])} (`{thermistor['id']}`) | "
            f"`{thermistor['sensor_type']}` | {optional(thermistor.get('max_temp_c'))} | "
            f"{optional(thermistor.get('note'))} |"
        )

    lines += [
        "",
        "### Motors",
        "",
        "| Motor | Full steps/rotation | Run current | Rated current | Note |",
        "| --- | --- | --- | --- | --- |",
    ]
    for motor in components["motors"]:
        lines.append(
            f"| {escape(motor['name'])} (`{motor['id']}`) | "
            f"{optional(motor.get('full_steps_per_rotation'))} | "
            f"{optional(motor.get('run_current'))} | "
            f"{optional(motor.get('rated_current'))} | {optional(motor.get('notes'))} |"
        )

    motion = load("motion_motors.json")
    lines += [
        "",
        "### Motion motors (X, Y, Z)",
        "",
        "Rated currents for the X, Y and Z steppers. The form and the CLI use "
        "them to warn when a board's `run_current` is above the motor's rating; "
        "the generator never changes `run_current` itself. A custom rating covers "
        "a motor that is not listed.",
        "",
        "| Motor | Rated current | Steps/rev | Note |",
        "| --- | --- | --- | --- |",
    ]
    for motor in motion["motors"]:
        lines.append(
            f"| {escape(motor['name'])} (`{motor['id']}`) | "
            f"{optional(motor.get('rated_current'))} A | "
            f"{optional(motor.get('full_steps_per_rotation'))} | "
            f"{optional(motor.get('notes'))} |"
        )

    vendor_doc = load("motor_vendors.json")
    lines += [
        "",
        "### Motor vendors",
        "",
        "Sourcing reference for the NEMA 17 and NEMA 14 motors these vendors are "
        "known for. Only models with a published rated current appear in the "
        "extruder motor selector; a vendor listing does not mean a specific motor "
        "is supported.",
        "",
        "| Vendor | NEMA 17 | NEMA 14 | Role |",
        "| --- | --- | --- | --- |",
    ]
    for vendor in vendor_doc["vendors"]:
        lines.append(
            f"| {escape(vendor['name'])} | {escape(vendor['nema17'])} | "
            f"{escape(vendor['nema14'])} | {escape(vendor['position'])} |"
        )
    for vendor in vendor_doc["vendors"]:
        models = vendor.get("known_models") or []
        if models:
            listed = "; ".join(escape(model) for model in models)
            lines += ["", f"{escape(vendor['name'])} kit motors: {listed}."]

    lines += [
        "",
        "### Part-cooling fans",
        "",
        "| Fan | Count |",
        "| --- | --- |",
    ]
    for fan in components["fans"]:
        lines.append(f"| {escape(fan['name'])} (`{fan['id']}`) | {fan.get('count', '—')} |")

    lines += [
        "",
        "### Hotend fans",
        "",
        "| Hotend fan | Size |",
        "| --- | --- |",
    ]
    for fan in components["hotend_fans"]:
        lines.append(f"| {escape(fan['name'])} (`{fan['id']}`) | {optional(fan.get('size'))} |")

    lines += [
        "",
        "### RGB",
        "",
        "| Option | LEDs | Color order |",
        "| --- | --- | --- |",
    ]
    for rgb in components["rgb"]:
        lines.append(
            f"| {escape(rgb['name'])} (`{rgb['id']}`) | {optional(rgb.get('chain_count'))} | "
            f"{optional(rgb.get('color_order'))} |"
        )

    lines += [
        "",
        "Regenerate with `python tools/build_compat.py` after changing `data/*.json`; "
        "`tools/build_compat.py --check` fails when this page is out of date.",
        "",
    ]
    return "\n".join(lines)


def display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def stale_targets() -> list[Path]:
    """Files that no longer match what the data would render."""
    stale = []
    page = build()
    if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != page:
        stale.append(TARGET)
    readme = README.read_text(encoding="utf-8") if README.exists() else ""
    if not readme or render_readme(readme) != readme:
        stale.append(README)
    return stale


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    page = build()
    readme = README.read_text(encoding="utf-8")
    rendered = render_readme(readme)
    if "--check" in args:
        stale = stale_targets()
        if stale:
            for path in stale:
                print(f"{display_path(path)} is out of date; run python tools/build_compat.py")
            return 1
        print("docs/HARDWARE.md and the README credit table match the data")
        return 0
    TARGET.write_text(page, encoding="utf-8", newline="\n")
    print(f"wrote {display_path(TARGET)}")
    if rendered != readme:
        README.write_text(rendered, encoding="utf-8", newline="\n")
        print(f"wrote {display_path(README)} (toolhead credit table)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
