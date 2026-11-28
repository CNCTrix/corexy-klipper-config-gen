"""Render a selected configuration into Klipper config files and notes."""

from __future__ import annotations

from datetime import date

from .model import Selection

SERIAL_PLACEHOLDER = "/dev/serial/by-id/REPLACE_WITH_YOUR_MCU_ID"
THERMISTOR_PLACEHOLDER = "REPLACE_WITH_YOUR_THERMISTOR"
SAFE_Z_PLACEHOLDER = "-10,-10"


def _lines(values: list[str], indent: str = "   ") -> str:
    return "\n".join(f"{indent}{value}" for value in values)


def _current_role(name: str) -> str:
    if name in ("x", "y"):
        return "xy"
    if name.startswith("z"):
        return "z"
    return "e"


def _klipper_name(name: str) -> str:
    """Map an internal motor key to its Klipper section name."""
    if name == "z0":
        return "z"
    if name == "e":
        return "extruder"
    return name


def _driver_section(name: str, pins: dict, driver: dict) -> str:
    role = _current_role(name)
    override = driver.get("per_motor", {}).get(name, {})
    driver_type = override.get("type", driver["type"])
    mode = override.get("mode", driver["mode"])
    run_current = override.get("run_current", driver["run_current"][role])
    sense = override.get(
        "sense_resistor",
        driver["sense_resistor"].get(role, driver["sense_resistor"].get("default")),
    )
    if sense is None or run_current is None:
        raise ValueError(f"no driver current/sense data for {name}")

    target = "extruder" if name == "e" else f"stepper_{_klipper_name(name)}"
    lines = [f"[tmc{int(str(driver_type).replace('tmc', ''))} {target}]"]
    if mode == "uart":
        lines.append(f"uart_pin: {pins['driver_pin']}")
    elif mode == "spi_bus":
        lines.append(f"spi_bus: {override.get('spi_bus', driver.get('spi_bus', 'spi4'))}")
        lines.append(f"cs_pin: {pins['driver_pin']}")
    elif mode == "spi_software":
        lines.append(f"cs_pin: {pins['driver_pin']}")
        spi = driver["spi"]
        lines.append(f"spi_software_miso_pin: {spi['miso']}")
        lines.append(f"spi_software_mosi_pin: {spi['mosi']}")
        lines.append(f"spi_software_sclk_pin: {spi['sclk']}")
    else:
        raise ValueError(f"unsupported driver mode {mode!r} for {name}")

    for key, value in override.get("extra", driver.get("extra", {})).items():
        lines.append(f"{key}: {value}")
    lines.append(f"run_current: {run_current}")
    lines.append(f"sense_resistor: {sense}")
    return "\n".join(lines) + "\n"


def _stepper_section(name: str, pins: dict, defaults: dict, geometry: dict, leveling: str) -> str:
    lines = [f"[stepper_{_klipper_name(name)}]"]
    for key in ("step_pin", "dir_pin", "enable_pin"):
        lines.append(f"{key}: {pins[key]}")
    lines.append(f"microsteps: {defaults['microsteps']}")

    if name == "x" or name == "y":
        lines.append(f"rotation_distance: {defaults['xy_rotation_distance']}")
        lines.append(f"endstop_pin: {pins['endstop_pin']}")
        lines.append("position_min: 0")
        lines.append(f"position_endstop: {geometry['xy_max']}")
        lines.append(f"position_max: {geometry['xy_max']}")
        lines.append(f"homing_speed: {defaults['xy_homing_speed']}")
        lines.append(f"homing_retract_dist: {defaults['homing_retract_dist']}")
        lines.append(f"homing_positive_dir: {defaults['homing_positive_dir']}")
    elif name.startswith("z"):
        lines.append(f"rotation_distance: {defaults['z_rotation_distance']}")
        if defaults.get("z_gear_ratio"):
            lines.append(f"gear_ratio: {defaults['z_gear_ratio']}")
        if name == "z0":
            lines.append(f"endstop_pin: {pins['endstop_pin']}")
            lines.append(f"position_endstop: {defaults['z_endstop_position']}")
            lines.append(f"position_max: {geometry['z_max']}")
            lines.append(f"position_min: {defaults['z_position_min']}")
            lines.append(f"homing_speed: {defaults['z_homing_speed']}")
            lines.append(f"second_homing_speed: {defaults['z_second_homing_speed']}")
            lines.append(f"homing_retract_dist: {defaults['z_homing_retract_dist']}")
    return "\n".join(lines) + "\n"


def render_printer_cfg(selection: Selection, generated_on: str | None = None) -> str:
    sel = selection
    defaults = sel.defaults
    pins = sel.pins
    driver = sel.driver
    geometry = sel.geometry
    generated_on = generated_on or date.today().isoformat()

    warnings = []
    if sel.board["confidence"] != "verified":
        warnings.append(
            f"BOARD DATA IS {sel.board['confidence'].upper()}: {sel.board['name']} "
            "has no official Voron template. Verify every pin on hardware."
        )
    if sel.printer["id"] == "trident" and sel.bed == "350":
        warnings.append("A 350mm Trident is unusual; confirm the frame and bed support are suitable.")
    if sel.printer["id"] == "trident":
        warnings.append(
            "Trident Z rotation_distance defaults to 8 (TR8x8). Use 4 for TR8x4 or 2 for TR8x2."
        )
    if sel.board["id"] == "octopus_pro_v1_0":
        warnings.append(
            "Octopus Pro V1.0 was sold with several MCUs. Confirm the chip marking before flashing."
        )

    out: list[str] = [
        "# ===========================================================================",
        "# DRAFT CONFIGURATION - REVIEW EVERY SECTION BEFORE POWERING THE PRINTER",
        "# ===========================================================================",
        f"# Generated: {generated_on} by voron-config-gen",
        f"# Machine: {sel.name}",
        f"# Bed: {sel.bed}mm | Leveling: {sel.printer['leveling']} | Z motors: {sel.z_motors}",
        f"# Mainboard: {sel.board['name']} / {sel.variant['label']}",
        f"# Firmware: {sel.firmware['label']}",
        f"# Pin data confidence: {sel.board['confidence']}",
        "# Sources: " + ", ".join(sel.board["sources"]),
        "#",
        "# REQUIRED USER INPUT:",
        f"#   1. [mcu] serial -> actual /dev/serial/by-id/... entry",
        f"#   2. Thermistor types for extruder and bed (currently {THERMISTOR_PLACEHOLDER})",
        f"#   3. [safe_z_home] home_xy_position -> actual Z endstop XY (currently {SAFE_Z_PLACEHOLDER})",
        "#   4. PROBE_CALIBRATE for z_offset, then PID tuning and rotation_distance checks",
    ]
    for warning in warnings:
        out.append(f"# WARNING: {warning}")
    out.extend([
        "# ===========================================================================",
        "",
        "[mcu]",
        f"serial: {SERIAL_PLACEHOLDER}",
    ])
    if sel.board.get("host"):
        out.append(f"# Host note: {sel.board['host']}")
    out.extend([
        "",
        "[printer]",
        f"kinematics: {sel.printer['kinematics']}",
        f"max_velocity: {defaults['max_velocity']}",
        f"max_accel: {defaults['max_accel']}",
        f"max_z_velocity: {defaults['max_z_velocity']}",
        f"max_z_accel: {defaults['max_z_accel']}",
        f"square_corner_velocity: {defaults['square_corner_velocity']}",
        "",
    ])

    stepper_names = ["x", "y"] + [f"z{i}" for i in range(sel.z_motors)] + ["e"]
    for name in stepper_names:
        role_key = "e" if name == "e" else name
        role_pins = pins[role_key]
        if name == "e":
            out.extend([
                "[extruder]",
                f"step_pin: {role_pins['step_pin']}",
                f"dir_pin: {role_pins['dir_pin']}",
                f"enable_pin: {role_pins['enable_pin']}",
                f"microsteps: {defaults['microsteps']}",
                f"rotation_distance: {defaults['extruder_rotation_distance']}",
                f"gear_ratio: {defaults['extruder_gear_ratio']}",
                f"full_steps_per_rotation: {defaults['full_steps_per_rotation']}",
                "nozzle_diameter: 0.400",
                "filament_diameter: 1.750",
                "min_extrude_temp: 170",
                f"heater_pin: {role_pins['heater_pin']}",
                f"sensor_type: {THERMISTOR_PLACEHOLDER}",
                f"sensor_pin: {role_pins['sensor_pin']}",
                "min_temp: 10",
                "max_temp: 270",
                "control: pid",
                "",
            ])
        else:
            out.append(_stepper_section(name, role_pins, defaults, geometry, sel.printer["leveling"]))

    for name in stepper_names:
        out.append(_driver_section(name, pins["e" if name == "e" else name], driver))

    out.extend([
        "[heater_bed]",
        f"heater_pin: {pins['bed']['heater_pin']}",
        f"sensor_type: {THERMISTOR_PLACEHOLDER}",
        f"sensor_pin: {pins['bed']['sensor_pin']}",
        "max_power: 0.6",
        "min_temp: 0",
        "max_temp: 120",
        "control: pid",
        "",
        "[probe]",
        f"pin: {pins['probe_pin']}",
        "x_offset: 0",
        "y_offset: 25.0",
        "z_offset: 0",
        "speed: 10.0",
        "samples: 3",
        "samples_result: median",
        "sample_retract_dist: 3.0",
        "samples_tolerance: 0.006",
        "samples_tolerance_retries: 3",
        "",
        "[fan]",
        f"pin: {pins['fan_pin']}",
        "kick_start_time: 0.5",
        "",
        "[heater_fan hotend_fan]",
        f"pin: {pins['hotend_fan_pin']}",
        "kick_start_time: 0.5",
        "heater: extruder",
        "heater_temp: 50.0",
    ])
    if pins.get("controller_fan_pin"):
        out.extend([
            "",
            "[heater_fan controller_fan]",
            f"pin: {pins['controller_fan_pin']}",
            "kick_start_time: 0.5",
            "heater: heater_bed",
            "heater_temp: 45.0",
        ])
    if pins.get("caselight_pin"):
        out.extend([
            "",
            "[output_pin caselight]",
            f"pin: {pins['caselight_pin']}",
            "pwm: true",
            "shutdown_value: 0",
            "value: 1",
            "cycle_time: 0.01",
        ])

    out.extend(["", "[idle_timeout]", "timeout: 1800", ""])

    if sel.printer["leveling"] == "quad_gantry_level":
        out.extend([
            "[quad_gantry_level]",
            "gantry_corners:",
            _lines(geometry["gantry_corners"]),
            "points:",
            _lines(geometry["points"]),
            f"speed: {defaults['qgl_speed']}",
            f"horizontal_move_z: {defaults['qgl_horizontal_move_z']}",
            f"retries: {defaults['qgl_retries']}",
            f"retry_tolerance: {defaults['qgl_retry_tolerance']}",
            f"max_adjust: {defaults['qgl_max_adjust']}",
            "",
        ])
        level_command = "QUAD_GANTRY_LEVEL"
    else:
        out.extend([
            "[z_tilt]",
            "z_positions:",
            _lines(geometry["z_positions"]),
            "points:",
            _lines(geometry["points"]),
            f"speed: {defaults['qgl_speed']}",
            f"horizontal_move_z: {defaults['qgl_horizontal_move_z']}",
            f"retries: {defaults['qgl_retries']}",
            f"retry_tolerance: {defaults['qgl_retry_tolerance']}",
            "",
        ])
        level_command = "Z_TILT_ADJUST"

    out.extend([
        "[safe_z_home]",
        "# TODO: replace with the measured XY coordinates of your Z endstop switch.",
        f"home_xy_position: {SAFE_Z_PLACEHOLDER}",
        f"speed: {defaults['safe_z_speed']}",
        f"z_hop: {defaults['safe_z_hop']}",
        "",
        "[gcode_macro G32]",
        "gcode:",
        "    G28",
        f"    {level_command}",
        f"    G0 X{geometry['park'][0]} Y{geometry['park'][1]} Z20 F6000",
        "",
        "[gcode_macro PARK]",
        "gcode:",
        "    G90",
        f"    G0 X{geometry['park'][0]} Y{geometry['park'][1]} Z20 F6000",
        "",
        "# Slicer-specific PRINT_START / PRINT_END macros are intentionally omitted.",
        "# Add your own after the basic commissioning checks in VERIFY.md pass.",
    ])
    return "\n".join(out).rstrip() + "\n"


def render_firmware_md(selection: Selection) -> str:
    sel = selection
    fw = sel.firmware
    lines = [
        f"# Firmware notes: {sel.board['name']} ({sel.variant['label']})",
        "",
        "| Parameter | Value |",
        "| --- | --- |",
        f"| MCU | {fw['mcu']} |",
        f"| Bootloader | {fw['bootloader']} |",
        f"| Clock reference | {fw['clock']} |",
        f"| Driver | {sel.driver['type']} ({sel.driver['mode']}) |",
        f"| Pin data confidence | {sel.board['confidence']} |",
        "",
    ]
    if fw.get("note"):
        lines += [f"> {fw['note']}", ""]
    if sel.board.get("host"):
        lines += [f"Host: {sel.board['host']}", ""]
    lines += ["## Pin data sources", ""]
    lines += [f"- `{source}`" for source in sel.board["sources"]]
    lines += ["", "## Board-specific notes", ""]
    lines += [f"- {note}" for note in sel.board.get("notes", [])]
    lines += [
        "",
        "## Flashing",
        "",
        "Build Klipper (and, if used, Katapult) with the exact MCU and clock values above.",
        "Do not reuse a firmware binary from a different board or board revision.",
        "Flash the bootloader first when required, then Klipper at the bootloader's application offset.",
        "",
    ]
    return "\n".join(lines)


def render_verify_md(selection: Selection) -> str:
    sel = selection
    lines = [
        f"# Commissioning checklist: {sel.name}",
        "",
        "Derived from Klipper's Configuration checks: "
        "https://www.klipper3d.org/Config_checks.html",
        "",
        "- [ ] MCU serial in `printer.cfg` matches `ls /dev/serial/by-id/`",
        "- [ ] Firmware was built for " f"{sel.firmware['mcu']} / {sel.firmware['bootloader']} / {sel.firmware['clock']}",
        "- [ ] Thermistor types for hotend and bed match the installed sensors",
        "- [ ] Hotend and bed heaters are on the correct output; temperatures rise and fall correctly",
        "- [ ] Each X/Y/Z motor direction moves the toolhead the expected way (test one axis at a time, low current)",
        "- [ ] X and Y endstops trigger when manually actuated (`QUERY_ENDSTOPS`)",
        "- [ ] Z endstop triggers at the expected height",
        "- [ ] `home_xy_position` in `[safe_z_home]` points at the real Z endstop location",
        "- [ ] Probe triggers reliably; run `PROBE_CALIBRATE` and save `z_offset`",
        f"- [ ] {'QGL' if sel.printer['leveling'] == 'quad_gantry_level' else 'Z_TILT_ADJUST'} points are inside the bed and ports are reachable",
        "- [ ] PID tune hotend and bed",
        "- [ ] Extruder `rotation_distance` calibrated; Z `rotation_distance` matches the installed leadscrew",
        "- [ ] `FIRMWARE_RESTART` reports Klipper Ready and `STATUS` shows no errors",
        "",
        "## Specific warnings for this build",
        "",
    ]
    if sel.board["confidence"] != "verified":
        lines.append(
            f"- **{sel.board['confidence'].upper()} PIN DATA** - {sel.board['name']} "
            "has no official Voron template. Verify every pin before enabling motors."
        )
    for note in sel.board.get("notes", []):
        lines.append(f"- {note}")
    if sel.printer["id"] == "trident":
        lines.append("- Trident Z `rotation_distance` assumes TR8x8 (8). TR8x4 = 4, TR8x2 = 2.")
    if sel.printer["id"] == "voron24":
        lines.append(
            "- QGL gantry corners are measured values; confirm them against your frame if leveling behaves oddly."
        )
    if sel.printer["id"] == "trident" and sel.bed == "350":
        lines.append("- 350mm Trident: confirm the frame and bed support are actually suitable.")
    lines.append("")
    return "\n".join(lines)
