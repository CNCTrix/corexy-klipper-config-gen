"""Render a selected configuration into Klipper config files and notes."""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any

from .model import (
    Selection,
    class_h_allowance_c,
    effective_extruder_current,
    motor_covers_chamber,
)

SERIAL_PLACEHOLDER = "/dev/serial/by-id/REPLACE_WITH_YOUR_MCU_ID"
THERMISTOR_PLACEHOLDER = "REPLACE_WITH_YOUR_THERMISTOR"


def _lines(values: list[str], indent: str = "   ") -> str:
    return "\n".join(f"{indent}{value}" for value in values)


def _current_role(name: str) -> str:
    if name[0] in ("x", "y"):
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


def _driver_type(driver: dict, name: str) -> str:
    """Return the driver type actually used for one motor."""
    return driver.get("per_motor", {}).get(name, {}).get("type", driver["type"])


def _driver_summary(driver: dict) -> str:
    base = f"{driver['type']} ({driver['mode']})"
    changed = [
        f"{name}={config['type']}"
        for name, config in driver.get("per_motor", {}).items()
        if config.get("type") and config["type"] != driver["type"]
    ]
    if changed:
        return base + "; per-motor: " + ", ".join(changed)
    return base


def _driver_section(
    name: str, pins: dict, driver: dict,
    sensorless: bool = False, diag_pin: str | None = None,
) -> str:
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
    # Klipper's tmc2240 takes rref and has no sense_resistor option; the data
    # keeps the value because the board does have a sense resistor.
    if driver_type != "tmc2240":
        lines.append(f"sense_resistor: {sense}")
    if sensorless:
        diag = diag_pin
        if "REPLACE_WITH" in (diag or ""):
            diag = "^" + (diag or "")
        elif diag and not diag.startswith(("^", "!", "~")):
            diag = "^" + diag
        if driver_type == "tmc5160":
            lines.append(f"diag1_pin: {diag}")
            lines.append("driver_SGT: -64  # tune with SET_TMC_FIELD")
        else:
            lines.append(f"diag_pin: {diag}")
            lines.append("driver_SGTHRS: 255  # 255 = most sensitive; tune with SET_TMC_FIELD")
    return "\n".join(lines) + "\n"


def _prefix_pin(pin: str | None, mcu: str) -> str | None:
    """Add an MCU prefix to a pin, preserving Klipper's ! ^ ~ modifiers."""
    if pin is None:
        return None
    lead = ""
    rest = pin
    while rest and rest[0] in "!^~":
        lead += rest[0]
        rest = rest[1:]
    if ":" in rest or rest.startswith("<"):
        return pin
    return f"{lead}{mcu}:{rest}"


def _toolhead_driver_section(driver: dict, pins: dict, mcu: str, run_current: str | None = None) -> str:
    driver_type = driver["type"]
    mode = driver["mode"]
    number = int(str(driver_type).replace("tmc", ""))
    lines = [f"[tmc{number} extruder]"]
    driver_pin = _prefix_pin(driver.get("driver_pin", pins["driver_pin"]), mcu)

    if mode == "uart":
        lines.append(f"uart_pin: {driver_pin}")
    elif mode == "spi_bus":
        lines.append(f"spi_bus: {driver['spi_bus']}")
        lines.append(f"cs_pin: {driver_pin}")
    elif mode == "spi_software":
        lines.append(f"cs_pin: {driver_pin}")
        spi = driver["spi"]
        lines.append(f"spi_software_miso_pin: {_prefix_pin(spi['miso'], mcu)}")
        lines.append(f"spi_software_mosi_pin: {_prefix_pin(spi['mosi'], mcu)}")
        lines.append(f"spi_software_sclk_pin: {_prefix_pin(spi['sclk'], mcu)}")
    else:
        raise ValueError(f"unsupported toolhead driver mode {mode!r}")

    for key, value in driver.get("extra", {}).items():
        lines.append(f"{key}: {_prefix_pin(value, mcu)}" if key.endswith("_pin") else f"{key}: {value}")
    lines.append(f"run_current: {run_current or driver['run_current']}")
    # Klipper's tmc2240 takes rref and has no sense_resistor option.
    if driver_type != "tmc2240":
        lines.append(f"sense_resistor: {driver['sense_resistor']}")
    return "\n".join(lines) + "\n"


def _stepper_section(
    name: str, pins: dict, defaults: dict, geometry: dict, leveling: str,
    virtual_endstop: bool = False, zero_homing_retract: bool = False,
    xy_virtual_endstop: str | None = None, full_steps: str = "200",
) -> str:
    lines = [f"[stepper_{_klipper_name(name)}]"]
    for key in ("step_pin", "dir_pin", "enable_pin"):
        lines.append(f"{key}: {pins[key]}")
    lines.append(f"microsteps: {defaults['microsteps']}")
    if str(full_steps) != "200":
        # Klipper defaults to 200; a 0.9 degree motor needs 400 or every move
        # comes out at half the commanded distance.
        lines.append(f"full_steps_per_rotation: {full_steps}")

    if name == "x" or name == "y":
        lines.append(f"rotation_distance: {defaults['xy_rotation_distance']}")
        if xy_virtual_endstop:
            lines.append(f"endstop_pin: {xy_virtual_endstop}:virtual_endstop")
        else:
            lines.append(f"endstop_pin: {pins['endstop_pin']}")
        lines.append("position_min: 0")
        limit = geometry.get(f"{name}_max", geometry["xy_max"])
        lines.append(f"position_endstop: {limit}")
        lines.append(f"position_max: {limit}")
        lines.append(f"homing_speed: {20 if xy_virtual_endstop else defaults['xy_homing_speed']}")
        lines.append(
            f"homing_retract_dist: {0 if xy_virtual_endstop else defaults['homing_retract_dist']}"
        )
        lines.append(f"homing_positive_dir: {defaults['homing_positive_dir']}")
    elif name.startswith("z"):
        lines.append(f"rotation_distance: {defaults['z_rotation_distance']}")
        if defaults.get("z_gear_ratio"):
            lines.append(f"gear_ratio: {defaults['z_gear_ratio']}")
        if name == "z0":
            if virtual_endstop:
                lines.append("endstop_pin: probe:z_virtual_endstop")
                if zero_homing_retract:
                    lines.append("homing_retract_dist: 0")
            else:
                lines.append(f"endstop_pin: {pins['endstop_pin']}")
                lines.append(f"position_endstop: {defaults['z_endstop_position']}")
            lines.append(f"position_max: {geometry['z_max']}")
            lines.append(f"position_min: {defaults['z_position_min']}")
            lines.append(f"homing_speed: {defaults['z_homing_speed']}")
            lines.append(f"second_homing_speed: {defaults['z_second_homing_speed']}")
            if not zero_homing_retract:
                lines.append(f"homing_retract_dist: {defaults['z_homing_retract_dist']}")
    return "\n".join(lines) + "\n"


# AWD uses Klipper's generic Cartesian kinematics: carriages hold the endstops
# and travel limits, and each of the four XY motors is a stepper that drives one
# or both carriages. See Config_Reference "Generic Cartesian Kinematics".


def _awd_carriage_sections(
    sel, defaults: dict, geometry: dict, virtual_probe: bool,
    zero_homing_retract: bool,
) -> list:
    pins = sel.pins
    x_limit = geometry.get("x_max", geometry["xy_max"])
    y_limit = geometry.get("y_max", geometry["xy_max"])
    out = []
    for axis, role, limit in (("x", "x", x_limit), ("y", "y", y_limit)):
        pinset = pins[role]
        out.extend([
            f"[carriage carriage_{axis}]",
            f"axis: {axis}",
            f"endstop_pin: {pinset['endstop_pin']}",
            "position_min: 0",
            f"position_endstop: {limit}",
            f"position_max: {limit}",
            f"homing_speed: {defaults['xy_homing_speed']}",
            f"homing_retract_dist: {defaults['homing_retract_dist']}",
            f"homing_positive_dir: {defaults['homing_positive_dir']}",
            "",
        ])
    z_lines = ["[carriage carriage_z]", "axis: z"]
    if virtual_probe:
        z_lines.append("endstop_pin: probe:z_virtual_endstop")
        if zero_homing_retract:
            z_lines.append("homing_retract_dist: 0")
    else:
        z_lines.append(f"endstop_pin: {pins['z0']['endstop_pin']}")
        z_lines.append(f"position_endstop: {defaults['z_endstop_position']}")
        z_lines.append(f"homing_retract_dist: {defaults['z_homing_retract_dist']}")
    if virtual_probe and not zero_homing_retract:
        z_lines.append(f"homing_retract_dist: {defaults['z_homing_retract_dist']}")
    z_lines.extend([
        f"position_max: {geometry['z_max']}",
        f"position_min: {defaults['z_position_min']}",
        f"homing_speed: {defaults['z_homing_speed']}",
        f"second_homing_speed: {defaults['z_second_homing_speed']}",
        "",
    ])
    out.extend(z_lines)
    return out


def _awd_stepper(
    name: str, pins: dict, carriages: str, defaults: dict,
    z: bool = False, full_steps: str = "200",
) -> list:
    lines = [f"[stepper {name}]", f"carriages: {carriages}"]
    for key in ("step_pin", "dir_pin", "enable_pin"):
        lines.append(f"{key}: {pins[key]}")
    lines.append(f"microsteps: {defaults['microsteps']}")
    if str(full_steps) != "200":
        lines.append(f"full_steps_per_rotation: {full_steps}")
    if z:
        lines.append(f"rotation_distance: {defaults['z_rotation_distance']}")
        if defaults.get("z_gear_ratio"):
            lines.append(f"gear_ratio: {defaults['z_gear_ratio']}")
    else:
        lines.append(f"rotation_distance: {defaults['xy_rotation_distance']}")
    lines.append("")
    return lines


def _awd_driver_section(stepper: str, role: str, pins: dict, driver: dict) -> str:
    """TMC section for a generic-kinematics stepper, named for that stepper."""

    rendered = _driver_section(role, pins, driver)
    rows = rendered.splitlines(True)
    header, rest = rows[0], rows[1:]
    driver_type = header[1:].split(" ")[0]
    return f"[{driver_type} stepper {stepper}]" + chr(10) + "".join(rest)


def _mesh_layout(sel: Selection):
    """The usable bed-mesh rectangle and the point count that fits it."""
    if (sel.probe or {}).get("id") in ("none", "sensorless"):
        return None, 0
    margin = 10.0
    bed_size = float(sel.bed)
    probe_x = float(sel.probe_x_offset)
    probe_y = float(sel.probe_y_offset)
    mesh_min_x = max(margin, margin + probe_x)
    mesh_max_x = min(bed_size - margin, float(sel.build_x) - margin + probe_x)
    mesh_min_y = max(margin, margin + probe_y)
    mesh_max_y = min(bed_size - margin, float(sel.build_y) - margin + probe_y)
    if mesh_min_x >= mesh_max_x or mesh_min_y >= mesh_max_y:
        return None, 0
    span = min(mesh_max_x - mesh_min_x, mesh_max_y - mesh_min_y)
    return (mesh_min_x, mesh_max_x, mesh_min_y, mesh_max_y), max(
        3, min(7, int(round(span / 60)) + 1)
    )


def render_printer_cfg(selection: Selection, generated_on: str | None = None) -> str:
    sel = selection
    defaults = sel.defaults
    pins = sel.pins
    driver = sel.hv_driver or sel.driver
    geometry = sel.geometry
    awd = sel.xy_drive == "awd"
    generated_on = generated_on or date.today().isoformat()
    mcu = sel.toolhead_mcu
    th = sel.toolhead
    adapter = sel.can_adapter
    tp = sel.toolhead_pins
    extruder_cfg = sel.extruder or {}
    hotend_cfg = sel.hotend or {}
    motor_cfg = sel.motor or {}
    fans_cfg = sel.fans or {}
    hotend_fan_cfg = sel.hotend_fan or {}
    rgb_cfg = sel.rgb or {}
    probe_cfg = sel.probe or {}
    probe_id = probe_cfg.get("id", "inductive")
    no_probe = probe_id in ("none", "sensorless")
    virtual_probe = sel.z_homing == "probe"
    zero_homing_retract = probe_id in ("cartographer", "beacon")
    xy_virtual = {
        "x": f"tmc{int(str(_driver_type(driver, 'x')).replace('tmc', ''))}_stepper_x",
        "y": f"tmc{int(str(_driver_type(driver, 'y')).replace('tmc', ''))}_stepper_y",
    } if sel.xy_homing == "sensorless" else {}

    mesh_bounds, mesh_points = _mesh_layout(sel)

    warnings = []
    if sel.xy_drive == "awd":
        warnings.append(
            "AWD uses kinematics: generic_cartesian with carriage and stepper sections; it "
            "needs a Klipper version that supports generic Cartesian kinematics. Both "
            "motors on a belt must drive the same carriage in the same direction, so check "
            "belt paths and motor direction before homing."
        )
    if sel.board["confidence"] != "verified":
        warnings.append(
            f"BOARD DATA IS {sel.board['confidence'].upper()}: {sel.board['name']} "
            "has no official upstream template. Verify every pin on hardware."
        )
    if sel.printer["id"] == "moving_bed" and sel.bed == "350":
        warnings.append("A 350mm moving-bed CoreXY is unusual; confirm the frame and bed support are suitable.")
    if sel.printer["leveling"] == "z_tilt":
        warnings.append(
            "moving-bed CoreXY Z rotation_distance defaults to 8 (TR8x8). Use 4 for TR8x4 or 2 for TR8x2."
        )
    if sel.board["id"] == "octopus_pro_v1_0":
        warnings.append(
            "Octopus Pro V1.0 was sold with several MCUs. Confirm the chip marking before flashing."
        )
    if th:
        if th["confidence"] != "verified":
            warnings.append(f"TOOLHEAD DATA IS {th['confidence'].upper()}: verify every pin.")
        if sel.connection == "can":
            can_state = sel.board["can"]["native"]
            if can_state is False:
                warnings.append(
                    f"{sel.board['name']} has no native CAN bus; "
                    + (
                        f"CAN runs through the {adapter['manufacturer']} "
                        f"{adapter['name']} adapter."
                        if adapter
                        else "a USB-to-CAN adapter is required (--can-adapter)."
                    )
                )
            elif can_state == "unknown":
                warnings.append(
                    f"CAN support on {sel.board['name']} is not documented; verify before wiring."
                )
        if th.get("variants") and (not sel.toolhead_variant or sel.toolhead_variant["id"] == "default"):
            warnings.append("Toolhead driver variant must match the driver fitted to the board.")
    if sel.design:
        warnings.append(
            "Mechanical toolhead component values are starting points; calibrate extruder "
            "rotation_distance and verify hotend thermistor and temperature limits."
        )
    warnings.extend(sel.build_warnings or [])
    warnings.extend(sel.compat_warnings or [])
    if sel.starters:
        warnings.append(
            "Essential start macros, bed mesh and input-shaper starters are in "
            "essential_macros.cfg; tune them for your slicer and machine before printing."
        )
    if "REPLACE_WITH" in (sel.probe_control_pin or ""):
        warnings.append("BLTouch control pin is a placeholder; supply it with --probe-control-pin.")
    if probe_id in ("beacon", "cartographer"):
        warnings.append(
            f"{probe_cfg['name']} serial/UUID is a placeholder; fill it from "
            "ls /dev/serial/by-id/ or canbus_query.py."
        )
    if probe_id == "sensorless":
        warnings.append("Sensorless homing requires real diag pins and SGTHRS tuning before use.")
    if mesh_bounds is None:
        warnings.append(
            "Bed mesh omitted: no Z probe is fitted."
            if no_probe
            else "Bed mesh omitted: probe offsets leave no usable mesh area inside the bed."
        )
    if sel.xy_homing == "sensorless":
        if "REPLACE_WITH" in sel.xy_diag_x or "REPLACE_WITH" in sel.xy_diag_y:
            warnings.append(
                "XY uses TMC stall homing with placeholder diag pins; supply "
                "--xy-diag-x/--xy-diag-y before homing."
            )
        warnings.append(
            "Tune driver_SGTHRS / driver_SGT with SET_TMC_FIELD before relying on XY stall homing."
        )
    if sel.z_homing == "endstop" and probe_cfg.get("virtual_endstop"):
        warnings.append(
            f"{probe_cfg['name']} normally requires Z virtual-endstop homing; "
            "confirm a physical Z endstop is wired."
        )

    out: list[str] = [
        "# ===========================================================================",
        "# DRAFT CONFIGURATION - REVIEW EVERY SECTION BEFORE POWERING THE PRINTER",
        "# ===========================================================================",
        f"# Generated: {generated_on} by corexy-klipper-config-gen",
        f"# Machine: {sel.name}",
        f"# Bed: {sel.bed}mm | Build area: {sel.build_x} x {sel.build_y} x {sel.build_z} mm",
        f"# Leveling: {sel.printer['leveling']} | Z motors: {sel.z_motors}",
        f"# Homing: XY={sel.xy_homing} | Z={sel.z_homing} via {probe_cfg.get('name', 'probe')}",
        f"# Mainboard: {sel.board['name']} / {sel.variant['label']}",
        f"# Firmware: {sel.firmware['label']}",
        f"# Pin data confidence: {sel.board['confidence']}",
        "# Sources: " + ", ".join(sel.board["sources"]),
    ]
    if th:
        out.extend([
            f"# Toolhead: {th['manufacturer']} {th['name']} "
            f"({sel.toolhead_variant['label'] if sel.toolhead_variant else 'default'})",
            f"# Toolhead connection: {sel.connection.upper()} (MCU name: [{mcu}])",
            *(
                [
                    f"# CAN adapter: {adapter['manufacturer']} {adapter['name']} "
                    f"({adapter['mcu']}) - USB to host, CAN to the toolhead"
                ]
                if adapter
                else []
            ),
            "# Toolhead sources: " + ", ".join(th["sources"]),
        ])
    if sel.design:
        out.extend([
            f"# Toolhead design: {sel.design['name']} by {sel.design['designer']}",
            f"#   design link: {sel.design['url']} (license: {sel.design['license']})",
            "#   components: "
            + ", ".join(
                f"{label}={value['name']}"
                for label, value in (
                    ("extruder", extruder_cfg), ("hotend", hotend_cfg),
                    ("motor", motor_cfg), ("fans", fans_cfg),
                    ("hotend fan", hotend_fan_cfg), ("rgb", rgb_cfg),
                )
                if value
            ),
        ])
    out.extend([
        "#",
        "# REQUIRED USER INPUT:",
        "#   1. [mcu] serial -> actual /dev/serial/by-id/... entry",
    ])
    if th:
        if sel.connection == "can":
            out.append(f"#   2. [{mcu}] canbus_uuid -> actual UUID from scripts/canbus_query.py can0")
        else:
            out.append(f"#   2. [{mcu}] serial -> actual USB serial entry")
        out.append("#   3. Thermistor types, safe Z home XY, probe offset, PID and rotation distances")
    else:
        out.extend([
            f"#   2. Thermistor types for extruder and bed (currently {THERMISTOR_PLACEHOLDER})",
            (
                "#   3. [safe_z_home] home_xy_position -> bed centre by default; "
                "enter a custom Z switch position if yours is elsewhere"
            ),
            "#   4. PROBE_CALIBRATE for z_offset, then PID tuning and rotation_distance checks",
        ])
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
    if th:
        out.extend(["", f"[mcu {mcu}]"])
        if sel.connection == "can":
            out.append("canbus_uuid: REPLACE_WITH_YOUR_TOOLHEAD_CAN_UUID")
            out.append("# Linux can0 interface must be configured before starting Klipper.")
        else:
            out.append("serial: /dev/serial/by-id/REPLACE_WITH_YOUR_TOOLHEAD_ID")
        if tp.get("endstop_x"):
            out.append(f"# [{mcu}] endstop alternative for X: endstop_pin: {_prefix_pin(tp['endstop_x'], mcu)}")
        if tp.get("endstop_y"):
            out.append(f"# [{mcu}] endstop alternative for Y: endstop_pin: {_prefix_pin(tp['endstop_y'], mcu)}")
    if probe_cfg.get("id") == "cartographer":
        out.extend([
            "",
            "[mcu cartographer]",
            f"serial: {probe_cfg['serial_placeholder']}",
            "# For CAN variants replace serial with canbus_uuid.",
            "restart_method: command",
        ])
    out.extend([
        "",
        "[printer]",
        f"kinematics: {'generic_cartesian' if awd else sel.printer['kinematics']}",
        f"max_velocity: {defaults['max_velocity']}",
        f"max_accel: {defaults['max_accel']}",
        f"max_z_velocity: {defaults['max_z_velocity']}",
        f"max_z_accel: {defaults['max_z_accel']}",
        f"square_corner_velocity: {defaults['square_corner_velocity']}",
        "",
    ])

    if th:
        e_pins = {key: _prefix_pin(value, mcu) for key, value in tp["extruder"].items()}
    else:
        e_pins = pins["e"]

    if awd:
        out.extend(
            _awd_carriage_sections(sel, defaults, geometry, virtual_probe, zero_homing_retract)
        )
        awd_steppers = [
            ("a0", "x", "carriage_x-carriage_y"),
            ("a1", "x1", "carriage_x-carriage_y"),
            ("b0", "y", "carriage_x+carriage_y"),
            ("b1", "y1", "carriage_x+carriage_y"),
        ]
        for stepper, role_name, carriages in awd_steppers:
            axis = "x" if role_name.startswith("x") else "y"
            out.extend(
                _awd_stepper(
                    stepper, pins[role_name], carriages, defaults,
                    full_steps=_motion_full_steps(sel, axis),
                )
            )
        for index in range(sel.z_motors):
            stepper = "z" if index == 0 else f"z{index}"
            out.extend(
                _awd_stepper(
                    stepper, pins[f"z{index}"], "carriage_z", defaults, z=True,
                    full_steps=_motion_full_steps(sel, "z"),
                )
            )
    stepper_names = ["e"] if awd else (
        ["x", "y"] + [f"z{i}" for i in range(sel.z_motors)] + ["e"]
    )
    for name in stepper_names:
        if name == "e":
            out.extend([
                "[extruder]",
                f"step_pin: {e_pins['step_pin']}",
                f"dir_pin: {e_pins['dir_pin']}",
                f"enable_pin: {e_pins['enable_pin']}",
                f"microsteps: {defaults['microsteps']}",
                f"rotation_distance: {extruder_cfg.get('rotation_distance', defaults['extruder_rotation_distance'])}",
                f"gear_ratio: {extruder_cfg.get('gear_ratio', defaults['extruder_gear_ratio'])}",
                "full_steps_per_rotation: "
                f"{motor_cfg.get('full_steps_per_rotation', extruder_cfg.get('full_steps_per_rotation', defaults['full_steps_per_rotation']))}",
                f"nozzle_diameter: {hotend_cfg.get('nozzle_diameter', '0.400')}",
                f"filament_diameter: {float(sel.filament):.3f}",
                "min_extrude_temp: 170",
                f"heater_pin: {e_pins['heater_pin']}",
                f"sensor_type: {hotend_cfg.get('thermistor', THERMISTOR_PLACEHOLDER)}",
                f"sensor_pin: {e_pins['sensor_pin']}",
                "min_temp: 10",
                f"max_temp: {hotend_cfg.get('max_temp', '270')}",
                "control: pid",
                "",
            ])
        else:
            out.append(
                _stepper_section(
                    name, pins[name], defaults, geometry, sel.printer["leveling"],
                    virtual_endstop=virtual_probe and name == "z0",
                    zero_homing_retract=zero_homing_retract and name == "z0",
                    xy_virtual_endstop=xy_virtual.get(name),
                    full_steps=_motion_full_steps(
                        sel, name if name in ("x", "y") else "z"
                    ),
                )
            )

    effective_driver = deepcopy(driver)
    extruder_current = effective_extruder_current(motor_cfg, extruder_cfg)
    if extruder_current:
        effective_driver.setdefault("run_current", {})["e"] = extruder_current
    if awd:
        awd_drivers = [("a0", "x"), ("a1", "x1"), ("b0", "y"), ("b1", "y1")] + [
            ("z" if index == 0 else f"z{index}", f"z{index}")
            for index in range(sel.z_motors)
        ]
        for stepper, role_name in awd_drivers:
            out.append(
                _awd_driver_section(stepper, role_name, pins[role_name], effective_driver)
            )
    for name in stepper_names:
        if name == "e" and th:
            continue
        out.append(
            _driver_section(
                name, pins["e" if name == "e" else name], effective_driver,
                sensorless=sel.xy_homing == "sensorless" and name in ("x", "y"),
                diag_pin=sel.xy_diag_x if name == "x" else sel.xy_diag_y,
            )
        )
    if th:
        out.append(
            _toolhead_driver_section(
                sel.toolhead_driver, tp["extruder"], mcu, extruder_current
            )
        )

    out.extend([
        "[heater_bed]",
        f"heater_pin: {pins['bed']['heater_pin']}",
        f"sensor_type: {(sel.bed_thermistor or {}).get('sensor_type') or THERMISTOR_PLACEHOLDER}",
        f"sensor_pin: {pins['bed']['sensor_pin']}",
        "max_power: 0.6",
        "min_temp: 0",
        "max_temp: 120",
        "control: pid",
        "",
    ])

    probe_id = probe_cfg.get("id", "inductive")
    probe_pin = sel.probe_pin
    if probe_pin and th and sel.probe_on_toolhead and not probe_pin.startswith(("^", "~", "!")):
        probe_pin = _prefix_pin(probe_pin, mcu)
    elif probe_pin and th and sel.probe_on_toolhead and ":" not in probe_pin:
        # Preserve modifiers while adding the MCU name.
        lead = ""
        rest = probe_pin
        while rest and rest[0] in "!^~":
            lead += rest[0]
            rest = rest[1:]
        probe_pin = f"{lead}{mcu}:{rest}"

    if probe_id == "bltouch":
        control_pin = sel.probe_control_pin
        if (
            th
            and sel.probe_on_toolhead
            and control_pin
            and ":" not in control_pin
            and "REPLACE_WITH" not in control_pin
        ):
            control_pin = _prefix_pin(control_pin, mcu)
        sensor = probe_pin or "REPLACE_WITH_YOUR_BLTOUCH_SENSOR_PIN"
        if not sensor.startswith("^"):
            sensor = "^" + sensor
        out.extend([
            "[bltouch]",
            f"sensor_pin: {sensor}",
            f"control_pin: {control_pin or 'REPLACE_WITH_YOUR_BLTOUCH_CONTROL_PIN'}",
            f"x_offset: {sel.probe_x_offset}",
            f"y_offset: {sel.probe_y_offset}",
            "z_offset: 0",
            "speed: 10.0",
            "samples: 3",
            "sample_retract_dist: 3.0",
            "",
        ])
    elif probe_id == "beacon":
        out.extend([
            "[beacon]",
            f"serial: {probe_cfg['serial_placeholder']}",
            f"x_offset: {sel.probe_x_offset}",
            f"y_offset: {sel.probe_y_offset}",
            "trigger_distance: 2",
            "# Calibrate with BEACON_CALIBRATE; set home_xy_position in [safe_z_home].",
            "",
        ])
    elif probe_id == "cartographer":
        out.extend([
            "[cartographer]",
            "mcu: cartographer",
            f"x_offset: {sel.probe_x_offset}",
            f"y_offset: {sel.probe_y_offset}",
            "verbose: no",
            "# Calibrate with CARTOGRAPHER_CALIBRATE.",
            "",
        ])
    elif no_probe:
        out.append("# No Z probe is fitted: [stepper_z] uses the mainboard Z endstop.")
        if probe_id == "sensorless":
            out.extend([
                "# XY stall homing is available with xy_homing=sensorless; fill in the real DIAG",
                "# pins and tune driver_SGTHRS (TMC2209/2240) or driver_SGT (TMC5160) first.",
                "# The generated stepper_x/stepper_y sections already use the TMC virtual endstop",
                "# when sensorless XY homing is selected.",
            ])
        else:
            out.append(
                "# X/Y home on their endstops; choose sensorless XY homing to use TMC stall guard."
            )
        out.append("")
    else:
        out.extend([
            "[probe]",
            f"pin: {probe_pin}",
            f"x_offset: {sel.probe_x_offset}",
            f"y_offset: {sel.probe_y_offset}",
            "z_offset: 0",
            "speed: 10.0",
            "samples: 3",
            "samples_result: median",
            "sample_retract_dist: 3.0",
            "samples_tolerance: 0.006",
            "samples_tolerance_retries: 3",
            "",
        ])

    fan_pin = _prefix_pin(tp.get("fan_pin"), mcu) if th and tp.get("fan_pin") else pins.get("fan_pin")
    hotend_fan_pin = (
        _prefix_pin(tp.get("hotend_fan_pin"), mcu)
        if th and tp.get("hotend_fan_pin") else pins.get("hotend_fan_pin")
    )
    if fan_pin:
        out.extend(["[fan]", f"pin: {fan_pin}", "kick_start_time: 0.5", ""])
        if fans_cfg.get("count", 1) >= 2:
            out.extend([
                f"# Second part-cooling fan ({fans_cfg.get('name', 'extra fan')}) is configured in your slicer.",
                "# Wire it to a free output and add a [fan_generic part_fan_2] section with its pin.",
                "# Do not reuse the hotend fan pin.",
                "",
            ])
    if hotend_fan_pin:
        out.append(
            f"# Hotend fan: {hotend_fan_cfg['name']}"
            if hotend_fan_cfg
            else "# Hotend fan: size not specified; check the design's shroud"
        )
        out.extend([
            "[heater_fan hotend_fan]",
            f"pin: {hotend_fan_pin}",
            "kick_start_time: 0.5",
            "heater: extruder",
            "heater_temp: 50.0",
            "",
        ])
    if not th and pins.get("controller_fan_pin"):
        out.extend([
            "[heater_fan controller_fan]",
            f"pin: {pins['controller_fan_pin']}",
            "kick_start_time: 0.5",
            "heater: heater_bed",
            "heater_temp: 45.0",
            "",
        ])
    neopixel = _prefix_pin(tp.get("neopixel_pin"), mcu) if th else None
    if neopixel and rgb_cfg.get("chain_count"):
        out.extend([
            "[neopixel sb_leds]",
            f"pin: {neopixel}",
            f"chain_count: {rgb_cfg['chain_count']}",
            f"color_order: {rgb_cfg.get('color_order') or 'GRB'}",
            "initial_RED: 0.4",
            "initial_GREEN: 0.8",
            "initial_BLUE: 1.0",
            "",
        ])
    elif sel.design and rgb_cfg.get("chain_count"):
        out.append(
            f"# RGB: {rgb_cfg['name']} ({rgb_cfg['chain_count']} LEDs, "
            f"{rgb_cfg.get('color_order') or 'GRB'}) is selected, but this toolhead board "
            "has no neopixel pin in its pin map. Add [neopixel sb_leds] manually."
        )
    if th and tp.get("adxl"):
        adxl = tp["adxl"]
        out.append(f"[{adxl['chip']}]")
        out.append(f"cs_pin: {_prefix_pin(adxl['cs_pin'], mcu)}")
        if adxl.get("spi_bus"):
            out.append(f"spi_bus: {adxl['spi_bus']}")
        elif adxl.get("spi"):
            for name, value in adxl["spi"].items():
                out.append(f"spi_software_{name}_pin: {_prefix_pin(value, mcu)}")
        if adxl.get("axes_map"):
            out.append(f"axes_map: {adxl['axes_map']}")
        out.extend([
            "",
            "[resonance_tester]",
            f"accel_chip: {adxl['chip']}",
            f"probe_points: {float(sel.build_x) / 2:g}, {float(sel.build_y) / 2:g}, 20",
            "",
        ])
    if not th and pins.get("caselight_pin"):
        out.extend([
            "[output_pin caselight]",
            f"pin: {pins['caselight_pin']}",
            "pwm: true",
            "shutdown_value: 0",
            "value: 1",
            "cycle_time: 0.01",
            "",
        ])

    out.extend(["[idle_timeout]", "timeout: 1800", ""])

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

    safe_x = min(float(sel.bed), float(sel.build_x)) / 2
    safe_y = min(float(sel.bed), float(sel.build_y)) / 2
    home_command = "HOME_SEQ" if sel.xy_homing == "sensorless" else "G28"
    if sel.xy_homing == "sensorless":
        sequence = [
            "[gcode_macro HOME_SEQ]",
            "gcode:",
            "    G90",
            "    G28 Y0",
            "    G0 Y5 F1200",
            "    G4 P2000",
            "    G28 X0",
            "    G0 X5 F1200",
        ]
        if virtual_probe:
            # Z homes on the probe: reach the bed centre before probing.
            sequence.append(f"    G0 X{safe_x:g} Y{safe_y:g} F6000")
        sequence.extend(["    G28 Z0", ""])
        out.extend(sequence)

    if virtual_probe:
        home_xy = (safe_x, safe_y)
        home_note = (
            "# Probe homing: usable-area centre; refine after PROBE_CALIBRATE "
            "if the probe is far from the nozzle."
        )
    elif sel.z_switch_xy:
        switch_x, switch_y = sel.z_switch_xy
        home_xy = (float(switch_x), float(switch_y))
        home_note = "# Physical Z switch: Z homes at the measured switch position."
    else:
        home_xy = (safe_x, safe_y)
        home_note = (
            "# Physical Z endstop: bed centre by default. Enter a custom switch "
            "position only if yours is elsewhere."
        )
    out.extend([
        "[safe_z_home]",
        home_note,
        f"home_xy_position: {home_xy[0]:g},{home_xy[1]:g}",
        f"speed: {defaults['safe_z_speed']}",
        f"z_hop: {defaults['safe_z_hop']}",
        "",
    ])
    final_home = ["    G28 Z0"]
    destination = (
        "the probe position" if virtual_probe
        else "the switch position" if sel.z_switch_xy
        else "the bed centre"
    )
    final_note = (
        f"# Final Z home after leveling: the safe Z home returns to {destination}."
    )
    out.extend([
        "[gcode_macro G32]",
        final_note,
        "gcode:",
        f"    {home_command}",
        f"    {level_command}",
        *final_home,
        f"    G0 X{geometry['park'][0]} Y{geometry['park'][1]} Z20 F6000",
        "",
        "[gcode_macro PARK]",
        "gcode:",
        "    G90",
        f"    G0 X{geometry['park'][0]} Y{geometry['park'][1]} Z20 F6000",
        "",
    ])
    if sel.starters:
        out.extend([
            "",
            "# Essential start macros, bed mesh and input-shaper starter live in their",
            "# own file so they can be edited or replaced without touching this one.",
            "[include essential_macros.cfg]",
        ])
    else:
        out.extend([
            "# Slicer-specific PRINT_START / PRINT_END macros are intentionally omitted.",
            "# Add your own after the basic commissioning checks in VERIFY.md pass.",
        ])
    return "\n".join(out).rstrip() + "\n"


def render_macros_cfg(selection: Selection, generated_on: str | None = None) -> str:
    """Render the essential start macros and calibration starters as their own file."""
    sel = selection
    if not sel.starters:
        return ""
    geometry = sel.geometry
    generated_on = generated_on or date.today().isoformat()
    mesh_bounds, mesh_points = _mesh_layout(sel)
    probe_id = (sel.probe or {}).get("id", "inductive")
    no_probe = probe_id in ("none", "sensorless")
    level_command = (
        "QUAD_GANTRY_LEVEL"
        if sel.printer["leveling"] == "quad_gantry_level"
        else "Z_TILT_ADJUST"
    )
    home_command = "HOME_SEQ" if sel.xy_homing == "sensorless" else "G28"
    park_x, park_y = geometry["park"]
    out = [
        "# ===== Essential start macros and calibration starters - review and tune =====",
        f"# Generated: {generated_on} by corexy-klipper-config-gen",
        f"# Machine: {sel.name}",
        "# printer.cfg includes this file; copy it next to printer.cfg and keep both.",
        "",
        "[gcode_macro PRINT_START]",
        "# Heat soak in seconds: edit variable_soak, or pass SOAK= from the slicer.",
        f"variable_soak: {sel.bed_soak}",
        "gcode:",
        "    {% set BED = params.BED|default(60)|int %}",
        "    {% set EXTRUDER = params.EXTRUDER|default(220)|int %}",
        "    {% set SOAK = params.SOAK|default(soak)|int %}",
        "    M140 S{BED}",
        "    M190 S{BED}",
        "    G4 P{SOAK * 1000}",
        "    M104 S0",
        f"    {home_command}",
        f"    {level_command}",
        "    G28 Z0",
        *(["    BED_MESH_CALIBRATE"] if mesh_bounds else []),
        f"    G0 X{park_x} Y{park_y} Z20 F6000",
        "    M109 S{EXTRUDER}",
        "    # Add your slicer purge/prime line here.",
        "",
        "[gcode_macro PRINT_END]",
        "gcode:",
        "    M400",
        "    G92 E0",
        "    G1 E-4 F3600",
        "    G91",
        "    G1 Z2 F1200",
        "    G90",
        f"    G0 X{park_x} Y{park_y} Z20 F6000",
        "    M104 S0",
        "    M140 S0",
        "    M106 S0",
        "    M84",
        "",
        *(
            [
                "[bed_mesh]",
                f"mesh_min: {mesh_bounds[0]:g},{mesh_bounds[2]:g}",
                f"mesh_max: {mesh_bounds[1]:g},{mesh_bounds[3]:g}",
                f"probe_count: {mesh_points},{mesh_points}",
                "algorithm: bicubic",
                "speed: 200",
                "horizontal_move_z: 5",
                "",
            ]
            if mesh_bounds
            else [
                "# [bed_mesh] omitted: no Z probe fitted."
                if no_probe
                else "# [bed_mesh] omitted: probe offsets leave no usable mesh area.",
                "",
            ]
        ),
        "[input_shaper]",
        "# Tune with RESONANCE_TEST / MEASURE_AXES_NOISE after fitting an accelerometer:",
        "# shaper_type: mzv",
        "# shaper_freq_x: 0.0",
        "# shaper_freq_y: 0.0",
        "",
        "# Tune pressure advance with PRESSURE_ADVANCE_CALIBRATE, then add",
        "# pressure_advance to [extruder] in printer.cfg.",
        "# [include mainsail.cfg]  # uncomment if using Mainsail",
        "# [include fluidd.cfg]    # uncomment if using Fluidd",
        "",
    ]
    return "\n".join(out).rstrip() + "\n"


def _firmware_field(value: str, sources: list[str] | None) -> str:
    """Point a vendor-specific firmware value at the board's own page."""
    if "see board documentation" not in str(value):
        return str(value)
    for source in sources or []:
        if str(source).startswith("http"):
            return f"see the [board documentation]({source})"
    return str(value)


def render_firmware_md(selection: Selection) -> str:
    sel = selection
    fw = sel.firmware
    adapter = sel.can_adapter
    lines = [
        f"# Firmware notes: {sel.board['name']} ({sel.variant['label']})",
        "",
        "| Parameter | Value |",
        "| --- | --- |",
        f"| MCU | {fw['mcu']} |",
        f"| Bootloader | {_firmware_field(fw['bootloader'], sel.board.get('sources'))} |",
        f"| Clock reference | {_firmware_field(fw['clock'], sel.board.get('sources'))} |",
        f"| Driver | {_driver_summary(sel.hv_driver or sel.driver)} |",
        f"| Pin data confidence | {sel.board['confidence']} |",
        f"| Bed | {sel.bed} mm |",
        f"| Build area (X x Y x Z) | {sel.build_x} x {sel.build_y} x {sel.build_z} mm |",
        "",
    ]
    lines += [f"> {warning}" for warning in (sel.build_warnings or [])]
    lines += [f"> {warning}" for warning in (sel.compat_warnings or [])]
    if fw.get("note"):
        lines += [f"> {fw['note']}", ""]
    if sel.board.get("host"):
        lines += [f"Host: {sel.board['host']}", ""]
    lines += ["## Pin data sources", ""]
    lines += [f"- `{source}`" for source in sel.board["sources"]]
    lines += ["", "## Board-specific notes", ""]
    lines += [f"- {note}" for note in sel.board.get("notes", [])]

    lines += ["", "## Toolhead wiring", ""]
    if not sel.toolhead:
        lines += [
            "Traditional wiring: no toolhead board. The extruder motor, hotend heater and "
            "thermistor, part-cooling and hotend fans, probe and LEDs are wired to the "
            "mainboard through the cable bundle, so the mainboard supplies the extruder "
            "driver and the `[extruder]` section uses its pins.",
        ]
    elif sel.connection == "can":
        lines += [
            f"{sel.toolhead['manufacturer']} {sel.toolhead['name']} works as an extra MCU "
            "on the CAN bus and drives the extruder, hotend, fans and probe itself.",
            "",
            "CAN carries data only: the toolhead still needs its own power feed, normally a "
            "24V pair in the harness. On a mainboard without native CAN the bus comes from a "
            "USB-to-CAN adapter (U2C or equivalent) on the host.",
        ]
    else:
        lines += [
            f"{sel.toolhead['manufacturer']} {sel.toolhead['name']} works as an extra MCU "
            "over USB and drives the extruder, hotend, fans and probe itself.",
            "",
            "USB carries data and logic power only: the heater, fans and motors need the "
            "toolhead's separate power harness, so plan for two cables to the toolhead.",
        ]

    if sel.toolhead:
        th = sel.toolhead
        tfw = th["firmware"]
        lines += [
            "",
            f"## Toolhead: {th['manufacturer']} {th['name']}",
            "",
            "| Parameter | Value |",
            "| --- | --- |",
            f"| Connection | {sel.connection.upper()} |",
            f"| MCU | {tfw['mcu']} |",
            f"| Bootloader | {_firmware_field(tfw['bootloader'], th['sources'])} |",
            f"| Clock reference | {_firmware_field(tfw['clock'], th['sources'])} |",
            f"| Driver | {sel.toolhead_driver['type']} ({sel.toolhead_driver['mode']}) |",
            f"| Pin data confidence | {th['confidence']} |",
            "",
            "Toolhead sources: " + ", ".join(f"`{source}`" for source in th["sources"]),
            "",
            "Toolhead notes:",
        ]
        lines += [f"- {note}" for note in th.get("notes", [])]
        lines += ["", f"### {sel.connection.upper()} setup", ""]
        if sel.connection == "can":
            can_state = sel.board["can"]["native"]
            lines.append(f"Mainboard CAN capability: {can_state}. {sel.board['can']['note']}")
            if adapter:
                lines += [
                    "",
                    f"USB-to-CAN adapter: **{adapter['manufacturer']} {adapter['name']}** ({adapter['mcu']}). "
                    f"Firmware: {adapter['firmware']}.",
                ]
                lines += [f"- {note}" for note in adapter.get("notes", [])]
            lines += [
                "",
                "Klipper has no `[canbus]` printer.cfg section. Configure the host `can0` interface "
                "(see https://www.klipper3d.org/CANBUS.html) and find the UUID with "
                "`~/klippy-env/bin/python ~/klipper/scripts/canbus_query.py can0`.",
                "If the mainboard is used as the USB-to-CAN bridge, it must be flipped to "
                "USB-to-CAN bridge firmware; it then appears as a CAN node and uses "
                "`canbus_uuid` instead of `serial` in its own `[mcu]` section.",
                f"CAN speed: {tfw.get('can_speed')}; CAN pins on the toolhead: "
                f"{_firmware_field(tfw.get('can_pins') or 'see board documentation', th['sources'])}.",
                "Verify there are exactly two 120-ohm terminating resistors on the bus (~60 ohms measured).",
            ]
        else:
            lines += [
                "Connect the toolhead USB cable to the Klipper host and copy the real "
                "`/dev/serial/by-id/` entry into the generated `[mcu toolhead]` section.",
                f"Toolhead USB pins: {tfw.get('usb_pins')}.",
            ]
    lines += [
        "",
        "## Homing",
        "",
        f"- XY: {sel.xy_homing}",
        f"- Z: {sel.z_homing}",
        "- Order: home X/Y, bed centre, initial Z home, leveling, final Z home.",
    ]
    if sel.xy_homing == "sensorless":
        lines += [
            "- Sensorless homing uses TMC StallGuard DIAG pins. Tune `driver_SGTHRS` "
            "(TMC2209/2240) or `driver_SGT` (TMC5160) with `SET_TMC_FIELD`.",
            "- Use the generated `HOME_SEQ` macro: home Y, move away, pause 2 seconds, "
            "home X, move to the bed centre, then home Z.",
            "- Reference: https://www.klipper3d.org/TMC_Drivers.html#sensorless-homing",
        ]
    if sel.probe:
        lines += ["", "## Probe / sensing", "", f"- Type: {sel.probe['name']}"]
        if sel.probe["id"] in ("none", "sensorless"):
            lines += [
                "- Klipper section: none (no Z probe; [stepper_z] uses the mainboard Z endstop)",
                (
                    "- XY stall homing: configure diag pins and tune driver_SGTHRS/driver_SGT"
                    if sel.probe["id"] == "sensorless"
                    else "- XY homing: physical X/Y endstops"
                ),
            ]
        else:
            lines += [
                f"- Klipper section: [{sel.probe['section']}]",
                f"- X/Y offsets: {sel.probe_x_offset}, {sel.probe_y_offset} mm (measure with PROBE_CALIBRATE)",
                f"- Source: {sel.probe['source']}",
            ]
        lines += [f"- {note}" for note in sel.probe.get("notes", [])]
    if sel.design:
        lines += [
            "",
            f"## Mechanical toolhead: {sel.design['name']}",
            "",
            f"- Designer: {sel.design['designer']}",
            f"- Project: {sel.design['url']}",
            f"- License: {sel.design['license']}",
            f"- Suitable for: {sel.design['printers']}",
            f"- Typical cooling: {sel.design['typical_fans']}",
            f"- Curated list: {sel.design['source_list']}",
            f"- Notes: {sel.design['notes']}",
            "",
            "### Selected components (starting values)",
            "",
            "| Component | Selection | Source |",
            "| --- | --- | --- |",
        ]
        for label, item in (
            ("Extruder", sel.extruder),
            ("Hotend", sel.hotend),
            ("Motor", sel.motor),
            ("Fans", sel.fans),
            ("Hotend fan", sel.hotend_fan),
            ("RGB", sel.rgb),
        ):
            if item:
                lines.append(
                    f"| {label} | {item['name']} | {item.get('source') or 'see project'} |"
                )
        lines.append("")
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


def _split_pair(pair: str) -> tuple[str, str]:
    x, y = (part.strip() for part in str(pair).split(",", 1))
    return x, y


def _geometry_origin(sel: Selection) -> str:
    """Explain where the leveling coordinates came from."""
    if sel.custom_bed or sel.build_overridden or sel.printer.get("derive_geometry"):
        return "derived from the build dimensions"
    if sel.z_motors != int(sel.printer["z_motors"]):
        return "derived from the selected Z motor count"
    return "from the printer profile"


def _pin_worksheet_lines(sel: Selection) -> list[str]:
    """Every pin by function, so a meter can be used without reading printer.cfg."""
    rows: list[tuple[str, str, str]] = []
    pins = sel.pins
    for role in ("x", "y", "x1", "y1", "z0", "z1", "z2", "z3", "e"):
        motor = pins.get(role) or {}
        if not motor:
            continue
        for key, label in (
            ("step_pin", "step"),
            ("dir_pin", "dir"),
            ("enable_pin", "enable"),
            ("driver_pin", "driver"),
        ):
            if motor.get(key):
                rows.append(("mainboard", f"{role.upper()} {label}", str(motor[key])))
        if motor.get("endstop_pin"):
            rows.append(("mainboard", f"{role.upper()} endstop", str(motor["endstop_pin"])))
    bed = pins.get("bed") or {}
    if bed.get("heater_pin"):
        rows.append(("mainboard", "Bed heater", str(bed["heater_pin"])))
    if bed.get("sensor_pin"):
        rows.append(("mainboard", "Bed thermistor", str(bed["sensor_pin"])))
    for key, label in (
        ("probe_pin", "Probe signal"),
        ("fan_pin", "Part fan"),
        ("hotend_fan_pin", "Hotend fan"),
        ("controller_fan_pin", "Controller fan"),
        ("caselight_pin", "Case light"),
    ):
        if pins.get(key):
            rows.append(("mainboard", label, str(pins[key])))
    toolhead = sel.toolhead or {}
    tp = sel.toolhead_pins or toolhead.get("pins") or {}
    extruder = tp.get("extruder") or {}
    for key, label in (
        ("step_pin", "Extruder step"),
        ("dir_pin", "Extruder dir"),
        ("enable_pin", "Extruder enable"),
        ("driver_pin", "Extruder driver"),
        ("heater_pin", "Extruder heater"),
        ("sensor_pin", "Extruder thermistor"),
    ):
        if extruder.get(key):
            rows.append(("toolhead", label, str(extruder[key])))
    for key, label in (
        ("fan_pin", "Part fan"),
        ("hotend_fan_pin", "Hotend fan"),
        ("neopixel_pin", "RGB"),
        ("probe_pin", "Probe signal"),
        ("endstop_x", "X endstop"),
        ("endstop_y", "Y endstop"),
    ):
        if tp.get(key):
            rows.append(("toolhead", label, str(tp[key])))
    adxl = tp.get("adxl") or {}
    if adxl.get("cs_pin"):
        rows.append(("toolhead", f"{adxl.get('chip')} CS", str(adxl["cs_pin"])))
    if adxl.get("spi_bus"):
        rows.append(("toolhead", f"{adxl.get('chip')} SPI bus", str(adxl["spi_bus"])))
    bltouch = tp.get("bltouch") or {}
    for key, label in (("sensor_pin", "BLTouch signal"), ("control_pin", "BLTouch control")):
        if bltouch.get(key):
            rows.append(("toolhead", label, str(bltouch[key])))
    if not rows:
        return []
    lines = [
        "",
        "### Pin map to measure",
        "",
        "| Where | Function | Pin |",
        "| --- | --- | --- |",
    ]
    lines.extend(f"| {where} | {function} | `{pin}` |" for where, function, pin in rows)
    return lines


def _power_check_lines(sel: Selection) -> list[str]:
    """The powered-off checks that catch a wrong pin before anything burns."""
    return [
        "## Before applying power",
        "",
        "Pin data in this bundle is matched to the board vendor's documentation; "
        "no board in this catalogue has been measured, so a wrong pin can put "
        "24 V on a signal or fire a heater. Do these with mains and 24 V "
        "disconnected.",
        "",
        "- [ ] Continuity from each connector to the pin named in `printer.cfg`: "
        "heater to `heater_pin`, hotend and bed thermistors to their "
        "`sensor_pin`, every fan to its `[fan]`/`[heater_fan]` pin, probe signal "
        "to `probe_pin`",
        "- [ ] No continuity between any of those pins and 24 V or ground",
        "- [ ] Hotend and bed thermistors read about 100 kOhm at room "
        "temperature and fall when warmed by hand; a shorted one reads near 0",
        "- [ ] 24 V input and heater polarity checked a second time, then power "
        "up with heaters off and confirm `STATUS` reports no errors",
    ] + _pin_worksheet_lines(sel)


def _shaping_lines(sel: Selection) -> list[str]:
    """The orientation check that has to pass before input shaping."""
    adxl = ((sel.toolhead or {}).get("pins") or {}).get("adxl") or {}
    if not adxl.get("chip"):
        return []
    chip = adxl["chip"]
    axes_map = adxl.get("axes_map", "x,y,z")
    return [
        "## Input shaping (accelerometer)",
        "",
        f"`[resonance_tester]` measures with the onboard {chip} using "
        f"`axes_map: {axes_map}`. A wrong map raises no error: it reports "
        "resonance on the wrong axes, so the shaper is calibrated from "
        "mislabelled data. Prove the orientation before measuring.",
        "",
        "- [ ] Home the machine and run `ACCELEROMETER_QUERY` with the toolhead at "
        "rest: one axis reads roughly 1 g (positive or negative) and the other "
        f"two are near 0. With `axes_map: {axes_map}` the 1 g must land on the "
        "sensor axis mapped to printer Z.",
        "- [ ] Move the toolhead a few millimetres in X, then in Y, and watch the "
        "readings: the axis `axes_map` sends to that direction must change, with "
        "the sign the map declares. If another axis moves, or the sign is "
        "inverted, fix `axes_map` in `printer.cfg` before measuring.",
        "- [ ] Only after both checks pass run `SHAPER_CALIBRATE`, confirm the "
        "reported frequencies look plausible for this frame, then `SAVE_CONFIG`; "
        "`TEST_RESONANCES AXIS=X` and `AXIS=Y` give the raw plots.",
        "",
        "Paste an `ACCELEROMETER_QUERY` reading into "
        "`python tools/accel_check.py <bundle>/manifest.json x,y,z` and it names "
        "the axis that must be carrying gravity for this map.",
    ]


def _leveling_geometry_lines(sel: Selection, bundle_dir: str) -> list[str]:
    """List the leveling coordinates and the checks that prove they work."""
    qgl = sel.printer["leveling"] == "quad_gantry_level"
    geometry = sel.geometry
    overrides = sel.geometry_overrides or {}
    origin = _geometry_origin(sel)
    defaults = sel.defaults
    command = "QUAD_GANTRY_LEVEL" if qgl else "Z_TILT_ADJUST"
    section = "[quad_gantry_level]" if qgl else "[z_tilt]"
    lines = [
        "## Leveling geometry",
        "",
        f"`{command}` uses these coordinates from {section}. X0,Y0 is the",
        "front-left corner of the bed, +X is right and +Y is back; home the",
        "machine, move the nozzle to `X0 Y0` once and confirm the axes match",
        "before trusting them.",
        "",
    ]
    if qgl:
        lines += [
            "### Gantry corners (Z belt anchors)",
            "",
            "| Corner | X (mm) | Y (mm) |",
            "| --- | --- | --- |",
        ]
        for index, pair in enumerate(geometry["gantry_corners"], start=1):
            x, y = _split_pair(pair)
            lines.append(f"| {index} | {x} | {y} |")
    else:
        lines += [
            "### Z positions (screw or belt centres)",
            "",
            "| Stepper | X (mm) | Y (mm) |",
            "| --- | --- | --- |",
        ]
        for index, pair in enumerate(geometry["z_positions"], start=1):
            x, y = _split_pair(pair)
            label = "Z" if index == 1 else f"Z{index - 1}"
            lines.append(f"| {label} | {x} | {y} |")
    lines += [
        "",
        "### Probe points",
        "",
        "Probe positions, not nozzle positions: the probe offset must keep the",
        "nozzle over the bed at each point.",
        "",
        "| Point | X (mm) | Y (mm) |",
        "| --- | --- | --- |",
    ]
    for index, pair in enumerate(geometry["points"], start=1):
        x, y = _split_pair(pair)
        lines.append(f"| {index} | {x} | {y} |")
    lines.append("")
    if qgl:
        lines.append(
            "Gantry corners: measured override."
            if "gantry_corners" in overrides
            else f"Gantry corners: {origin}."
        )
    else:
        lines.append(
            "Z positions: measured override."
            if "z_positions" in overrides
            else f"Z positions: {origin}."
        )
    lines.append(
        "Probe points: measured override."
        if "points" in overrides
        else f"Probe points: {origin}."
    )
    # The manifest carries the dimensions, Z motor count and wiring, so one
    # command rebuilds the bundle; the coordinate flags replace only the
    # leveling geometry. Both stay on one line: the block is copied out of a
    # file whose line endings differ per platform, and cmd/PowerShell have no
    # `\` continuation.
    rebuild = [
        "python", "generate.py",
        "--from-manifest", f"{bundle_dir}/manifest.json",
        "--out", bundle_dir,
    ]
    if qgl:
        coordinates = ["--gantry-corners", ";".join(geometry["gantry_corners"])]
    else:
        coordinates = ["--z-positions", ";".join(geometry["z_positions"])]
    coordinates += ["--level-points", ";".join(geometry["points"])]
    measured = rebuild + coordinates

    def one_line(tokens: list[str]) -> str:
        return " ".join(f'"{token}"' if ";" in token else token for token in tokens)

    lines += [
        "",
        "### Check the values against the frame",
        "",
        "Measure the frame anchors at these coordinates from the same X0,Y0 origin,",
        "then put the measured pairs in the first command; it rewrites this bundle",
        "with them, keeping its build dimensions, Z motor count and wiring:",
        "",
        "```sh",
        one_line(measured),
        "```",
        "",
        "Without the coordinate flags the same command regenerates this bundle",
        "unchanged, which is the one to use after a generator or data update:",
        "",
        "```sh",
        one_line(rebuild),
        "```",
        "",
        "The advanced mode of the guided form accepts the same values. Leveling cannot",
        "correct a twisted frame or an unflat bed, so fix those mechanically first.",
        "",
        "### Convergence and acceptance",
        "",
        "Heat the bed to the first-layer temperature and soak it for "
        f"{sel.bed_soak} s",
        "before leveling; the frame moves as it warms.",
        "",
        "- [ ] `PROBE_ACCURACY SAMPLES=10` reports a range under 0.05 mm; a wider",
        "  spread is probe mount or trigger noise, not a geometry error.",
        f"- [ ] `{command}` completes without a retries-abort error",
        f"  (`retries: {defaults.get('qgl_retries', '5')}`, "
        f"`retry_tolerance: {defaults.get('qgl_retry_tolerance', '0.0075')}` mm).",
    ]
    if qgl:
        lines += [
            f"- [ ] Every motor correction stays below `max_adjust: "
            f"{defaults.get('qgl_max_adjust') or '10'}` mm; a larger",
            "  correction means a gantry corner or Z position is wrong.",
        ]
    lines += [
        f"- [ ] A second `{command}` immediately after the first makes no correction",
        "  larger than `retry_tolerance` and leaves the corners within 0.05 mm of",
        "  each other; the frame and probe set the real limit.",
        "- [ ] `BED_MESH_CALIBRATE`, then `BED_MESH_OUTPUT`, shows a total range within",
        "  about 0.2 mm with no single corner standing out.",
        "- [ ] A first layer covering all four corners and the centre has even squish;",
        "  set `z_offset` at the centre, then re-check the corners.",
        "",
        "If one corner is always high or low, or leveling keeps retrying, re-measure",
        "these coordinates. Do not hide the error with `z_offset` or a bed mesh.",
    ]
    return lines


def _motion_full_steps(sel: Selection, axis: str) -> str:
    """Steps per revolution for that axis: 400 on a 0.9 degree motor."""
    motor = (sel.motion_motors or {}).get(axis) or {}
    return str(motor.get("full_steps_per_rotation", "200"))


def _motion_motor_summary(sel: Selection) -> str:
    """One line naming the X, Y and Z motors and their rated currents."""
    motors = sel.motion_motors or {}
    parts = [
        f"{axis.upper()} {motors[axis]['rated_current']} A"
        for axis in ("x", "y", "z")
        if axis in motors
    ]
    return ", ".join(parts)


def _chamber_celsius(sel: Selection) -> float | None:
    """The chamber temperature the user entered, or ``None``."""
    try:
        return float(sel.chamber_temp) if sel.chamber_temp else None
    except (TypeError, ValueError):
        return None


def _xy_motors_cover_chamber(sel: Selection) -> bool:
    """True when both X/Y motors publish an ambient range for the chamber."""
    motors = sel.motion_motors or {}
    chamber = _chamber_celsius(sel)
    return chamber is not None and all(
        motor_covers_chamber(motors.get(axis) or {}, chamber) for axis in ("x", "y")
    )


def _enclosure_note(sel: Selection) -> str:
    """The wiring note for an enclosure and the X/Y motor location."""
    if sel.xy_motor_mount == "outside":
        return (
            "- Enclosed: the X/Y motors are mounted outside the heated chamber, so "
            "the chamber air temperature does not set their rating; measure the air "
            "at each motor with the chamber hot and keep it within the vendor's "
            "published ambient range."
        )
    chamber = _chamber_celsius(sel)
    if chamber is None:
        return (
            "- Enclosed: no chamber temperature was supplied, so the X/Y gantry "
            "motors' published ambient ratings cannot be checked; set it and fit "
            "HT motors rated for the chamber air temperature."
        )
    return (
        f"- Enclosed: the X/Y gantry motors are not covered by a published ambient "
        f"rating or the 60 °C Class H allowance for the {chamber:g} °C chamber; fit "
        "motors rated for at least that air temperature, or mount them outside the "
        "heated volume."
    )


def _motor_temperature_text(motor: dict[str, Any]) -> str:
    """The vendor's published temperature data for one motor."""
    parts: list[str] = []
    if motor.get("insulation_class_c"):
        value = str(motor["insulation_class_c"])
        letters = {"130": "B", "155": "F", "180": "H", "185": "H"}
        if value in letters:
            parts.append(f"Class {letters[value]} {value} °C")
        else:
            parts.append(f"insulation rated {value} °C")
    minimum = motor.get("min_ambient_c")
    maximum = motor.get("max_ambient_c")
    if minimum is not None and maximum is not None:
        parts.append(f"published ambient {minimum} to {maximum} °C")
    elif maximum is not None:
        parts.append(f"published ambient up to {maximum} °C")
    else:
        allowance = class_h_allowance_c(motor)
        parts.append(
            f"no published ambient; Class H allowance to {allowance:g} °C"
            if allowance is not None
            else "no published ambient"
        )
    return ", ".join(parts)


def _frame_value(value: Any, unit: str = "mm") -> str:
    if value is None:
        return "not supplied"
    if unit == "mm²":
        return f"{value:,.0f} mm²"
    return f"{value:g} {unit}"


def render_frame_fit_md(selection: Selection) -> str:
    """Render the measured frame/toolhead fit check.

    This is a planning report over values the builder supplied. It does not
    generate a frame, a cut list or a structural recommendation.
    """
    fit = selection.frame_fit
    if not fit:
        return ""
    outer = fit.get("outer_mm") or {}
    inner = fit.get("inner_mm") or {}
    rail = fit.get("rail_travel_mm") or {}
    gantry = fit.get("gantry_mm") or {}
    required = fit.get("required_inner_mm") or {}
    toolheads = fit.get("toolheads") or []
    toolhead_needs = fit.get("toolhead_needs") or []
    chamber_items = fit.get("chamber_items") or []
    wall_service = fit.get("wall_service_mm") or {}
    checks = fit.get("checks") or []
    warnings = fit.get("warnings") or []
    notes = fit.get("notes") or []
    lines = [
        f"# Frame fit check: {selection.name}",
        f"Bed: {selection.bed} mm | Build area: "
        f"{selection.build_x} x {selection.build_y} x {selection.build_z} mm",
        "",
        "This is a measured planning check, not a frame design or a cut list. "
        "Every dimension below came from the builder or the selected profile.",
        "",
        "## Measurements",
        "",
        "| Item | X / width | Y / depth | Z / height |",
        "| --- | --- | --- | --- |",
        f"| Frame outer envelope | {_frame_value(outer.get('x'))} | {_frame_value(outer.get('y'))} | {_frame_value(outer.get('z'))} |",
        f"| Frame clear opening | {_frame_value(inner.get('x'))} | {_frame_value(inner.get('y'))} | {_frame_value(inner.get('z'))} |",
        f"| Rail travel (usable) | {_frame_value(rail.get('x'))} | {_frame_value(rail.get('y'))} | — |",
        f"| Gantry extrusion cut length | {_frame_value(gantry.get('x'))} | {_frame_value(gantry.get('y'))} | — |",
        f"| Required clear opening | {_frame_value(required.get('x'))} | {_frame_value(required.get('y'))} | — |",
        "",
        f"Extrusion width: {_frame_value(fit.get('extrusion_width_mm'))}  ",
        f"Edge margin: {_frame_value(fit.get('margin_mm'))}",
        "",
        "The required opening is `max(bed, build) + toolhead left/right (or "
        "front/back) clearance + wall equipment protrusion + 2 x margin`. "
        "The toolhead values are measured from the nozzle with the fans, probe and "
        "cable chain fitted.",
        "",
    ]
    if toolheads:
        lines += [
            "## Toolhead clearances",
            "",
            "| Toolhead | Left | Right | Front | Back | Height | Needs X | Needs Y |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for index, toolhead in enumerate(toolheads):
            need = toolhead_needs[index] if index < len(toolhead_needs) else {}
            lines.append(
                f"| {toolhead.get('name')} | {_frame_value(toolhead.get('left'))} "
                f"| {_frame_value(toolhead.get('right'))} "
                f"| {_frame_value(toolhead.get('front'))} "
                f"| {_frame_value(toolhead.get('back'))} "
                f"| {_frame_value(toolhead.get('height'))} "
                f"| {_frame_value(need.get('required_x_mm'))} "
                f"| {_frame_value(need.get('required_y_mm'))} |"
            )
        lines.append("")
    if chamber_items:
        lines += [
            "## Chamber equipment",
            "",
            "| Item | Wall | Width | Depth | Height | Qty | Protrusion |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
        for item in chamber_items:
            wall = item.get("wall")
            protrusion = wall_service.get(wall)
            lines.append(
                f"| {item.get('name')} | {wall} | {_frame_value(item.get('width'))} "
                f"| {_frame_value(item.get('depth'))} "
                f"| {_frame_value(item.get('height'))} "
                f"| {item.get('quantity', 1)} "
                f"| {_frame_value(protrusion) if wall != 'external' else 'not counted'} |"
            )
        lines.append("")
        if wall_service:
            lines += [
                "| Wall | Equipment protrusion into the chamber |",
                "| --- | --- |",
            ]
            for wall, depth in sorted(wall_service.items()):
                lines.append(f"| {wall} | {_frame_value(depth)} |")
            lines.append("")
    lines += ["## Checks", ""]
    if checks:
        lines += [
            "| Check | Available | Required | Result |",
            "| --- | --- | --- | --- |",
        ]
        for check in checks:
            result = "PASS" if check.get("ok") else "CHECK"
            unit = check.get("unit", "mm")
            lines.append(
                f"| {check.get('label')} | {_frame_value(check.get('available_mm'), unit)} "
                f"| {_frame_value(check.get('required_mm'), unit)} | {result} |"
            )
        lines.append("")
        for check in checks:
            if not check.get("ok"):
                lines.append(f"- **{check.get('label')}**: {check.get('detail')}")
        if not any(not check.get("ok") for check in checks):
            lines.append("All supplied measurements pass the planning check.")
    else:
        lines.append(
            "No check could run: supply a toolhead clearance or chamber item and "
            "a frame opening, rail travel or gantry cut length."
        )
    lines += ["", "## Assumptions and limits", ""]
    lines += [
        "- The outer and inner sizes are converted with the extrusion width; "
        "supply both to have the measurement checked instead.",
        "- Gantry cut lengths are compared with the clear opening. The actual "
        "corner or joint overlap depends on your frame design.",
        "- Rail travel is the usable carriage travel, not the rail's overall length.",
        "- Wall items add their protrusion to the required opening; external "
        "items such as a CPAP blower are recorded but not counted.",
        "- Wall length and floor/ceiling area checks are totals, not a mounting "
        "layout or a packing check. Keep airflow, service access and heat "
        "clearance around each item.",
        "- Chamber height checks the tallest measured item against the inner "
        "frame height. It does not include the bed stack, gantry, cable chain, "
        "electronics bay, panels, doors or structural extrusion sizing.",
        "- Extrusion series (2020, 3030, 4040) and wall thickness are structural "
        "choices; verify them with the printer design or an engineer.",
    ]
    for note in notes:
        lines.append(f"- {note}")
    if warnings:
        lines += ["", "## Warnings", ""]
        lines += [f"- {warning}" for warning in warnings]
    lines.append("")
    return "\n".join(lines)


def render_cut_list_md(selection: Selection) -> str:
    """Render the measured extrusion cut list for the selected joint."""
    cut = selection.frame_cut
    if not cut:
        return ""
    outer = cut.get("outer_mm") or {}
    pieces = cut.get("pieces") or []
    measured = cut.get("measured") or []
    joint_labels = {
        "x_continuous": "X rails continuous (Y rails and posts between them)",
        "y_continuous": "Y rails continuous (X rails and posts between them)",
        "corner_cube": "Corner cubes (all members butt into the cubes)",
    }
    lines = [
        f"# Extrusion cut list: {selection.name}",
        f"Frame outside: {_frame_value(outer.get('x'))} x "
        f"{_frame_value(outer.get('y'))} x {_frame_value(outer.get('z'))}",
        f"Extrusion profile: {_frame_value(cut.get('extrusion_width_mm'))}",
        f"Joint: {joint_labels.get(cut.get('joint'), cut.get('joint'))}",
        "Source: " + (
            "derived minimum outside size from the selected bed/build, toolhead "
            "and chamber clearances"
            if cut.get("derived")
            else "measured outside frame size"
        ),
        "",
        "This list is arithmetic from the "
        + ("derived minimum" if cut.get("derived") else "measured")
        + " outside frame size and the selected joint. It is not a structural "
        "check or a CAD drawing.",
        "",
        "## Cuts",
        "",
        "| Part | Qty | Cut length | Notes |",
        "| --- | --- | --- | --- |",
    ]
    profile_dims = cut.get("profile_dims") or {}
    if profile_dims:
        lines.insert(
            4,
            f"Section: {_frame_value(profile_dims.get('width_mm'))} transverse x "
            f"{_frame_value(profile_dims.get('height_mm'))} vertical",
        )
    for piece in pieces:
        lines.append(
            f"| {piece.get('name')} | {piece.get('quantity')} "
            f"| {_frame_value(piece.get('length_mm'))} | {piece.get('note', '')} |"
        )
    lines += [
        "",
        f"Frame extrusion total: {_frame_value(cut.get('frame_total_mm'))} "
        f"({(cut.get('frame_total_mm') or 0) / 1000:.2f} m)",
    ]
    if measured:
        lines += [
            "",
            "## Measured gantry pieces",
            "",
            "| Part | Qty | Length | Notes |",
            "| --- | --- | --- | --- |",
        ]
        for piece in measured:
            lines.append(
                f"| {piece.get('name')} | {piece.get('quantity')} "
                f"| {_frame_value(piece.get('length_mm'))} | {piece.get('note', '')} |"
            )
        lines.append(
            f"\nMeasured gantry total: {_frame_value(cut.get('measured_total_mm'))}"
        )
    lines += ["", "## How the cuts were calculated", ""]
    for note in cut.get("notes") or []:
        lines.append(f"- {note}")
    lines += [
        "- All dimensions are outside dimensions; the cut length is measured "
        "along the extrusion, not the outside corner-to-corner diagonal.",
        "- For a corner-cube frame, the cube size is subtracted from both ends "
        "of every member.",
        "",
        "## Before cutting",
        "",
        "- Check the joint against your actual corner brackets or cubes; a "
        "different joint changes the lengths.",
        *(
            [
                "- The outside size is a minimum derived from the fit "
                "requirement, with no extra structural safety factor. It is "
                "not a recommendation to use that profile or size.",
            ]
            if cut.get("derived")
            else []
        ),
        "- Add your saw kerf, tapping depth, panel grooves and any deliberate "
        "end clearance before cutting. This list does not include them.",
        "- The list assumes square ends and no mitres. A mitred frame needs a "
        "different cut plan.",
        "- This does not certify 2020, 2040 or any other section as strong "
        "enough. Section, orientation, span, joints, bracing and panel shear "
        "determine deflection; check the design or use a proven frame.",
        "",
    ]
    return "\n".join(lines)


def render_verify_md(selection: Selection, bundle_dir: str | None = None) -> str:
    """Render the checklist. ``bundle_dir`` is where the bundle is written, so the
    regeneration and ``--from-manifest`` commands point at the real paths."""
    sel = selection
    bundle_dir = (bundle_dir or f"out/{sel.slug}").replace("\\", "/").rstrip("/")
    adapter = sel.can_adapter
    lines = [
        f"# Commissioning checklist: {sel.name}",
        f"Bed: {sel.bed} mm | Build area: {sel.build_x} x {sel.build_y} x {sel.build_z} mm",
        "",
        "Derived from Klipper's Configuration checks: "
        "https://www.klipper3d.org/Config_checks.html",
        "",
        "- [ ] MCU serial in `printer.cfg` matches `ls /dev/serial/by-id/`",
        "- [ ] Firmware was built for "
        f"{sel.firmware['mcu']} / "
        f"{_firmware_field(sel.firmware['bootloader'], sel.board.get('sources'))} / "
        f"{_firmware_field(sel.firmware['clock'], sel.board.get('sources'))}",
        "- [ ] Thermistor types for hotend and bed match the installed sensors",
        "- [ ] Hotend and bed heaters are on the correct output; temperatures rise and fall correctly",
        "- [ ] Each X/Y/Z motor direction moves the toolhead the expected way (test one axis at a time, low current)",
        *(
            [
                f"- [ ] Motor rated currents: {_motion_motor_summary(sel)}; check "
                "each against the label on the motor and lower `run_current` if a "
                "motor runs hot"
            ]
            if _motion_motor_summary(sel)
            else []
        ),
        *(
            [
                "- [ ] With the chamber at temperature, measure the air at the X/Y "
                "motors; they are mounted outside the heated chamber, and their local "
                "air must stay within the published ambient range rather than the "
                "chamber setpoint"
            ]
            if sel.enclosed and sel.xy_motor_mount == "outside"
            else []
        ),
        "- [ ] X and Y endstops trigger when manually actuated (`QUERY_ENDSTOPS`)",
        "- [ ] Z endstop triggers at the expected height",
        *(
            [
                "- [ ] `essential_macros.cfg` is next to `printer.cfg`, which includes it"
            ]
            if sel.starters
            else []
        ),
        (
            (
                "- [ ] `home_xy_position` in `[safe_z_home]` reaches the measured Z "
                "switch, and `G32`/`PRINT_START` finish with a `G28 Z0`"
                if sel.z_switch_xy
                else "- [ ] `home_xy_position` in `[safe_z_home]` reaches the bed "
                "centre, where the physical Z endstop homes; set a custom switch "
                "position if yours is elsewhere"
            )
            if sel.z_homing == "endstop"
            else "- [ ] `home_xy_position` in `[safe_z_home]` reaches the probe safely"
        ),
        (
            "- [ ] No Z probe fitted; confirm the physical Z endstop is wired and triggers"
            if sel.probe and sel.probe["id"] in ("none", "sensorless")
            else f"- [ ] Probe type is {sel.probe['name'] if sel.probe else 'inductive'}; "
            "section and pins match the installed hardware. Run `PROBE_CALIBRATE` and save `z_offset`"
        ),
        f"- [ ] XY homing is {sel.xy_homing} and Z homing is {sel.z_homing}; endstops/probe verified",
        f"- [ ] {'QGL' if sel.printer['leveling'] == 'quad_gantry_level' else 'Z_TILT_ADJUST'} points are inside the bed and ports are reachable",
        "- [ ] PID tune hotend and bed",
        "- [ ] Extruder `rotation_distance` calibrated; Z `rotation_distance` matches the installed leadscrew",
        "- [ ] `FIRMWARE_RESTART` reports Klipper Ready and `STATUS` shows no errors",
        f"- [ ] Software endstops / position_max match the {sel.build_x} x {sel.build_y} x {sel.build_z} mm build area",
        *(
            [
                "- [ ] Frame fit: "
                + (
                    "one or more supplied measurements need attention; see `FRAME_FIT.md`"
                    if not all(
                        check.get("ok")
                        for check in (sel.frame_fit or {}).get("checks", [])
                    )
                    else "all supplied measurements pass; see `FRAME_FIT.md`"
                )
            ]
            if sel.frame_fit and (sel.frame_fit or {}).get("checks")
            else []
        ),
        *(
            [
                "- [ ] Extrusion cut list: check the joint and add saw kerf, "
                "tapping, panel grooves and end clearance before cutting; see "
                "`CUT_LIST.md`"
            ]
            if sel.frame_cut
            else []
        ),
    ]
    if not sel.toolhead:
        lines.append(
            "- [ ] Toolhead cable bundle is seated at both ends and carries the extruder, "
            "hotend heater and thermistor, fans and probe; no toolhead MCU should appear in "
            "`ls /dev/serial/by-id/`"
        )
    if sel.toolhead:
        lines += [
            f"- [ ] Toolhead MCU [{sel.toolhead_mcu}] is detected ("
            + ("CAN UUID from `canbus_query.py can0`" if sel.connection == "can" else "USB serial from `ls /dev/serial/by-id/`")
            + ")",
            f"- [ ] Toolhead firmware was built for {sel.toolhead['firmware']['mcu']} in {sel.connection.upper()} mode",
            "- [ ] Extruder motor direction verified with the toolhead connected (low current)",
            "- [ ] Toolhead thermistor and heater outputs verified; hotend heats and cools correctly",
            (
                "- [ ] USB data cable and the separate power harness are both connected; USB alone does not power the heater"
                if sel.connection == "usb"
                else "- [ ] Toolhead has its own power feed; CAN carries data only"
            ),
            "- [ ] Toolhead fans and LEDs are on the expected outputs",
        ]
        if sel.connection == "can":
            lines.append("- [ ] `can0` is up, two 120-ohm terminators are present, and toolhead UUID is stable")
            if adapter:
                lines.append(
                    f"- [ ] USB-to-CAN adapter {adapter['manufacturer']} {adapter['name']} is flashed and seen by the host"
                )
    if sel.design:
        lines += [
            f"- [ ] Toolhead design matches the selected printer: {sel.design['name']} ({sel.design['printers']})",
            "- [ ] Extruder `rotation_distance` and `gear_ratio` calibrated for the fitted extruder",
            "- [ ] Hotend thermistor type and max temperature match the fitted hotend",
            "- [ ] Part-cooling fan count matches the design; second fan configured if needed",
            "- [ ] Hotend cooling fan matches the design's shroud and is on the heater fan output",
            "- [ ] RGB chain count and colour order match the installed LEDs",
        ]
    lines += _leveling_geometry_lines(sel, bundle_dir)
    lines += _shaping_lines(sel)
    lines += _power_check_lines(sel)
    lines += [
        "",
        "## Specific warnings for this build",
        "",
    ]
    for warning in (sel.build_warnings or []) + (sel.compat_warnings or []):
        lines.append(f"- {warning}")
    if sel.xy_homing == "sensorless":
        if "REPLACE_WITH" in sel.xy_diag_x or "REPLACE_WITH" in sel.xy_diag_y:
            lines.append(
                "- XY sensorless homing uses placeholder DIAG pins; supply --xy-diag-x/y."
            )
        lines.append(
            "- Tune XY StallGuard thresholds with SET_TMC_FIELD before relying on stall homing."
        )
    if sel.board["confidence"] != "verified":
        lines.append(
            f"- **{sel.board['confidence'].upper()} PIN DATA** - {sel.board['name']} "
            "has no official upstream template. Verify every pin before enabling motors."
        )
    for note in sel.board.get("notes", []):
        lines.append(f"- {note}")
    if sel.toolhead:
        if sel.toolhead["confidence"] != "verified":
            lines.append(
                f"- **{sel.toolhead['confidence'].upper()} PIN DATA** - "
                f"{sel.toolhead['name']} pin data is not verified; confirm every pin."
            )
        for note in sel.toolhead.get("notes", []):
            lines.append(f"- {note}")
        if sel.connection == "can" and sel.board["can"]["native"] is False:
            lines.append(f"- {sel.board['name']} has no native CAN: a USB-to-CAN adapter is required.")
        if sel.connection == "can" and sel.board["can"]["native"] == "unknown":
            lines.append(f"- CAN support on {sel.board['name']} is unverified; check the board.")
    if sel.printer["leveling"] == "z_tilt":
        lines.append("- moving-bed CoreXY Z `rotation_distance` assumes TR8x8 (8). TR8x4 = 4, TR8x2 = 2.")
    if sel.printer["leveling"] == "quad_gantry_level":
        lines.append(
            "- QGL gantry corners must match the frame; see Leveling geometry above if leveling behaves oddly."
        )
    if sel.printer["id"] == "moving_bed" and sel.bed == "350":
        lines.append("- 350mm moving-bed CoreXY: confirm the frame and bed support are actually suitable.")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Wiring and BOM

# Conservative continuous ampacity for copper in a bundled harness (the NEC
# 60-75 °C column), not the higher free-air chassis ratings. A load at or below
# the number may use that gauge, and a fuse may never exceed it.
WIRE_GAUGES = (
    (7, "18 AWG"), (10, "16 AWG"), (15, "14 AWG"), (20, "12 AWG"),
    (30, "10 AWG"), (40, "8 AWG"), (55, "6 AWG"), (70, "4 AWG"),
)
STANDARD_PSU_WATTS = (250, 300, 350, 500, 600, 750, 1000)
HV_PSU_WATTS = (200, 350, 500)
FUSE_SIZES = (5, 6, 10, 13, 15, 16, 20, 25, 30, 40, 50, 60, 80, 100, 125, 150, 200)
# Most boards switch the bed through a 10 A (12 A peak) MOSFET even when the
# supply behind it is larger. `supply.bed_output_amps` overrides this.
DEFAULT_BED_OUTPUT_AMPS = 10.0
WIRE_BASIS = (
    "Wire gauges are conservative bundled-harness ampacities (60-75 °C "
    "insulation), not free-air chassis ratings."
)


def _wire_for(amps: float) -> str:
    for limit, gauge in WIRE_GAUGES:
        if amps <= limit:
            return gauge
    return "larger than 4 AWG"


def _next_fuse(amps: float) -> str:
    for size in FUSE_SIZES:
        if amps <= size:
            return str(size)
    return str(FUSE_SIZES[-1])


def _fuse_and_wire(amps: float, headroom: float = 1.25) -> tuple[str, str]:
    """A fuse just above the load and wire that the fuse cannot overheat."""
    fuse = _next_fuse(max(amps, 0.1) * headroom)
    return fuse, _wire_for(float(fuse))


def _role_label(role: str) -> str:
    """Human label for a motor role: x -> X, z1 -> Z2, x1 -> X2, e -> E."""
    if role == "e":
        return "E"
    if role.startswith("z") and role[1:].isdigit():
        return f"Z{int(role[1:]) + 1}"
    if role in ("x1", "y1"):
        return role[0].upper() + "2"
    return role.upper()


def _power_budget(sel: Selection) -> dict[str, Any]:
    """Planning budget for the 24 V rail, from the selected hardware."""
    bed = float(sel.bed_watts) if sel.bed_power == "dc" else 0.0
    hotend = float(sel.hotend_watts)
    # The extruder driver lives on the toolhead board when one is selected, so
    # that motor never draws from the mainboard's driver sockets.
    motors = (2 if sel.xy_drive == "ab" else 4) + sel.z_motors + 1
    board_motors = motors - (1 if sel.toolhead else 0)
    motor_watts = motors * 7
    pins = sel.pins or {}
    part_fans = int((sel.fans or {}).get("count", 1)) * 5
    hotend_fan = 5 if (sel.hotend_fan or {}).get("id") != "none" else 0
    controller_fan = 5 if pins.get("controller_fan_pin") else 0
    case_light = 10 if pins.get("caselight_pin") else 0
    rgb = 2 if (sel.rgb or {}).get("id") not in (None, "none") else 0
    fans = part_fans + hotend_fan + controller_fan + case_light + rgb
    electronics = 20 + (3 if sel.toolhead else 0)
    total = bed + hotend + motor_watts + fans + electronics
    # Size for an 80 % continuous load (1 / 0.8 = 1.25); the supply is mounted
    # outside the printer, so an enclosure does not change the budget.
    headroom = 1.25

    def size_for(watts: float) -> int:
        wanted = watts * headroom
        return next(
            (size for size in STANDARD_PSU_WATTS if wanted <= size),
            int((wanted + 99) // 100 * 100),
        )

    hv = sel.psu_voltage == "48"
    supply = sel.board.get("supply") or {}
    hv_roles = list(sel.hv_roles or []) if hv else []
    hv_motors = len(hv_roles)
    hv_watts = hv_motors * 7
    lv_motor_watts = motor_watts - hv_watts
    low_voltage_total = bed + hotend + fans + electronics + lv_motor_watts
    recommended = size_for(low_voltage_total)
    aux_total = low_voltage_total - bed
    aux_recommended = size_for(aux_total)
    hv_recommended = 0
    if hv:
        hv_recommended = next(
            (size for size in HV_PSU_WATTS if hv_watts * headroom <= size),
            int((hv_watts * headroom + 49) // 50 * 50),
        )
    bed_amps = bed / 24.0
    bed_fuse, bed_wire = _fuse_and_wire(bed_amps) if bed else ("", "")
    board_branch_watts = (
        electronics
        + controller_fan
        + lv_motor_watts
        + (0 if sel.toolhead else hotend + part_fans + hotend_fan + rgb)
    )
    # A mainboard branch never needs less than a 10 A fuse in practice.
    board_fuse, board_wire = _fuse_and_wire(max(board_branch_watts / 24.0, 8.0))
    toolhead_amps = 0.0
    if sel.toolhead:
        toolhead_amps = (
            hotend + part_fans + hotend_fan + rgb
        ) / 24.0 + 1.5
    toolhead_fuse, toolhead_wire = (
        _fuse_and_wire(toolhead_amps) if sel.toolhead else ("", "")
    )
    psu_fuse, psu_wire = _fuse_and_wire(recommended / 24.0, 1.2)
    aux_fuse, aux_wire = _fuse_and_wire(aux_recommended / 24.0)
    hv_fuse, hv_wire = _fuse_and_wire(hv_watts / 48.0) if hv else ("", "")
    bed_output_amps = float(supply.get("bed_output_amps", DEFAULT_BED_OUTPUT_AMPS))
    return {
        "bed": bed,
        "bed_amps": bed_amps,
        "bed_fuse": bed_fuse,
        "bed_wire": bed_wire,
        "bed_output_amps": bed_output_amps,
        "needs_bed_mosfet": sel.bed_power == "dc" and bed_amps > bed_output_amps,
        "hotend": hotend,
        "motors": motors,
        "board_motors": board_motors,
        "motor_watts": motor_watts,
        "fans": fans,
        "part_fans": part_fans,
        "electronics": electronics,
        "total": low_voltage_total,
        "headroom": headroom,
        "recommended": recommended,
        "psu_fuse": psu_fuse,
        "psu_wire": psu_wire,
        "board_fuse": board_fuse,
        "board_wire": board_wire,
        "toolhead_amps": toolhead_amps,
        "toolhead_fuse": toolhead_fuse,
        "toolhead_wire": toolhead_wire,
        "aux_total": aux_total,
        "aux_recommended": aux_recommended,
        "aux_fuse": aux_fuse,
        "aux_wire": aux_wire,
        "hv": hv,
        "hv_motors": hv_motors,
        "hv_roles": hv_roles,
        "lv_motor_watts": lv_motor_watts,
        "hv_watts": hv_watts,
        "hv_fuse": hv_fuse,
        "hv_wire": hv_wire,
        "hv_recommended": hv_recommended,
        "total_amps": low_voltage_total / 24.0,
        "recommended_amps": recommended / 24.0,
        "aux_amps": aux_recommended / 24.0,
        "hv_amps": hv_recommended / 48.0 if hv else 0.0,
    }


def _stepper_pins(motor: dict) -> str:
    return " · ".join(
        f"{key.replace('_pin', '')} `{motor[key]}`"
        for key in ("step_pin", "dir_pin", "enable_pin")
        if motor.get(key)
    )


def _mainboard_wiring_rows(sel: Selection) -> list[tuple[str, str, str]]:
    pins = sel.pins or {}
    rows: list[tuple[str, str, str]] = []
    motors = [("x", "X motor"), ("y", "Y motor")]
    if sel.xy_drive == "awd":
        motors += [("x1", "X motor 2"), ("y1", "Y motor 2")]
    motors += [(f"z{index}", f"Z motor {index + 1}") for index in range(sel.z_motors)]
    if not sel.toolhead:
        motors.append(("e", "Extruder motor"))
    for role, label in motors:
        motor = pins.get(role) or {}
        if not motor:
            continue
        note = "4-wire cable to the driver socket"
        if motor.get("driver_pin"):
            note += f"; TMC signal `{motor['driver_pin']}`"
        rows.append((label, _stepper_pins(motor), note))
    for role, label in (("x", "X endstop"), ("y", "Y endstop")):
        motor = pins.get(role) or {}
        if motor.get("endstop_pin"):
            rows.append((label, f"`{motor['endstop_pin']}`", "signal and ground to the switch"))
    if sel.z_homing == "endstop" and (pins.get("z0") or {}).get("endstop_pin"):
        rows.append(("Z endstop", f"`{pins['z0']['endstop_pin']}`", "physical Z switch"))
    probe = sel.probe or {}
    if sel.probe_pin and not sel.probe_on_toolhead:
        rows.append(("Probe signal", f"`{sel.probe_pin}`", "probe output, 3.3/5 V logic"))
        if probe.get("id") == "bltouch":
            rows.append(
                ("BLTouch control", f"`{sel.probe_control_pin}`", "servo control, 5 V logic")
            )
    extruder = pins.get("e") or {}
    if not sel.toolhead:
        rows.append(
            ("Hotend heater", f"`{extruder.get('heater_pin')}`", "heater cartridge, observe the connector polarity")
        )
        rows.append(
            ("Hotend thermistor", f"`{extruder.get('sensor_pin')}`", "no polarity; check the reading before heating")
        )
    tp = sel.toolhead_pins or {}
    if pins.get("fan_pin") and not tp.get("fan_pin"):
        rows.append(("Part-cooling fan", f"`{pins['fan_pin']}`", "24 V fan, PWM switched"))
    if pins.get("hotend_fan_pin") and not tp.get("hotend_fan_pin"):
        rows.append(("Hotend fan", f"`{pins['hotend_fan_pin']}`", "24 V fan, on with the heater"))
    if pins.get("controller_fan_pin"):
        rows.append(("Controller fan", f"`{pins['controller_fan_pin']}`", "24 V fan for the electronics bay"))
    if pins.get("caselight_pin"):
        rows.append(("Case light", f"`{pins['caselight_pin']}`", "LED strip or 24 V light"))
    bed = pins.get("bed") or {}
    bed_note = (
        "BED output → SSR DC control input"
        if sel.bed_power == "ac"
        else "BED output switches the bed's negative lead"
    )
    rows.append(("Bed heater", f"`{bed.get('heater_pin')}`", bed_note))
    rows.append(("Bed thermistor", f"`{bed.get('sensor_pin')}`", "no polarity; check the reading before heating"))
    if (
        sel.toolhead
        and sel.connection == "can"
        and (sel.board.get("can") or {}).get("native") is True
    ):
        rows.append(("Toolhead CAN", "CANH / CANL / GND", "native CAN header; keep the 120 Ω termination jumper"))
    rows.append(("Host link", "USB", "Klipper host to mainboard; USB data only on most boards"))
    return rows


def _toolhead_wiring_rows(sel: Selection) -> list[tuple[str, str, str]]:
    tp = sel.toolhead_pins or {}
    extruder = tp.get("extruder") or {}
    rows: list[tuple[str, str, str]] = []
    if extruder:
        note = "stepper motor cable"
        if extruder.get("driver_pin"):
            note += f"; TMC signal `{extruder['driver_pin']}`"
        rows.append(("Extruder motor", _stepper_pins(extruder), note))
        rows.append(("Extruder heater", f"`{extruder.get('heater_pin')}`", "heater cartridge"))
        rows.append(("Extruder thermistor", f"`{extruder.get('sensor_pin')}`", "no polarity"))
    for key, label in (
        ("fan_pin", "Part-cooling fan"),
        ("hotend_fan_pin", "Hotend fan"),
        ("neopixel_pin", "RGB LEDs"),
        ("probe_pin", "Probe signal"),
        ("endstop_x", "X endstop"),
        ("endstop_y", "Y endstop"),
    ):
        if tp.get(key):
            rows.append((label, f"`{tp[key]}`", "toolhead MCU pin"))
    adxl = tp.get("adxl") or {}
    if adxl.get("cs_pin"):
        rows.append((f"{adxl.get('chip')} CS", f"`{adxl['cs_pin']}`", "accelerometer"))
        if adxl.get("spi_bus"):
            rows.append((f"{adxl.get('chip')} SPI", f"`{adxl['spi_bus']}`", "accelerometer bus"))
    rows.append(("Toolhead 24 V", "`+24 V / GND`", "power input for the heater, fans and motor"))
    if sel.connection == "can":
        can_pins = (sel.toolhead.get("firmware") or {}).get("can_pins")
        rows.append(("CAN transceiver", f"`{can_pins}`" if can_pins else "CANH / CANL", "MCU CAN pins"))
    else:
        usb_pins = (sel.toolhead.get("firmware") or {}).get("usb_pins")
        rows.append(("USB data", f"`{usb_pins}`" if usb_pins else "D+ / D−", "MCU USB pins"))
    return rows


def _direct_toolhead_rows(sel: Selection) -> list[tuple[str, str, str]]:
    """Toolhead parts and the mainboard pins a cable bundle must carry."""
    pins = sel.pins or {}
    extruder = pins.get("e") or {}
    rows = [
        ("Extruder motor", _stepper_pins(extruder), "4-wire cable plus the TMC signal if used"),
        ("Hotend heater", f"`{extruder.get('heater_pin')}`", "heater cartridge"),
        ("Hotend thermistor", f"`{extruder.get('sensor_pin')}`", "temperature sensor"),
    ]
    if pins.get("fan_pin"):
        rows.append(("Part-cooling fan", f"`{pins['fan_pin']}`", "24 V PWM fan"))
    if pins.get("hotend_fan_pin"):
        rows.append(("Hotend fan", f"`{pins['hotend_fan_pin']}`", "24 V fan"))
    if sel.probe_pin:
        rows.append(("Probe signal", f"`{sel.probe_pin}`", "probe output"))
        if (sel.probe or {}).get("id") == "bltouch":
            rows.append(("BLTouch control", f"`{sel.probe_control_pin}`", "servo control"))
    for role, label in (("x", "X endstop"), ("y", "Y endstop")):
        endstop = (pins.get(role) or {}).get("endstop_pin")
        if endstop:
            rows.append((label, f"`{endstop}`", "switch signal and ground"))
    return rows


def _mains_values(sel: Selection) -> tuple[float, str]:
    """Mains voltage and frequency for the AC bed parts and the PSU note."""
    mains = sel.mains or {}
    return float(mains.get("voltage") or 230), str(mains.get("frequency") or "50")


def _mains_label(sel: Selection) -> str:
    volts, hz = _mains_values(sel)
    return str((sel.mains or {}).get("label") or f"{volts:g} V / {hz} Hz")


# Standard inlet fuse/breaker sizes, in amps.
MAINS_FUSES = (5.0, 6.3, 10.0, 13.0, 15.0, 16.0, 20.0, 25.0)


def _mains_supply(sel: Selection, budget: dict[str, Any]) -> dict[str, Any]:
    """Mains draw of the supplies and bed, with an inlet fuse and circuit check."""
    volts, hz = _mains_values(sel)
    psu_watts = budget["recommended"] + budget.get("hv_recommended", 0)
    # Supplies are typically 85-90 % efficient; use the conservative end.
    amps = psu_watts / (volts * 0.85)
    wanted = max(amps, 0.1) * 1.25
    fuse = next(
        (size for size in MAINS_FUSES if wanted <= size),
        float((int(wanted) // 5 + 1) * 5),
    )
    mains_id = str((sel.mains or {}).get("id") or "")
    circuit = 20.0 if mains_id == "na_240_60" else (15.0 if volts <= 127 else 16.0)
    next_circuit = next(
        (size for size in (10.0, 15.0, 16.0, 20.0, 30.0, 32.0) if size > circuit),
        32.0,
    )
    bed = float(sel.bed_watts) if sel.bed_power == "ac" else 0.0
    load = (psu_watts + bed) / (volts * 0.85)
    lines = [
        f"- The supply draws about {amps:.1f} A at {volts:g} V / {hz} Hz "
        f"({psu_watts} W at 85 % efficiency; a 90 % supply draws a little less); "
        f"fit a {fuse:g} A inlet fuse or breaker.",
    ]
    if load > circuit * 0.8:
        lines.append(
            f"- The bed and supply together draw about {load:.1f} A on the mains, "
            f"over the 80 % rule for a {circuit:g} A branch at {volts:g} V; use a "
            f"{next_circuit:g} A circuit (or a smaller bed) instead."
        )
    return {"volts": volts, "hz": hz, "watts": psu_watts, "amps": amps,
            "fuse": fuse, "circuit": circuit, "load": load, "lines": lines}


def _bed_wiring_lines(sel: Selection) -> list[str]:
    watts = float(sel.bed_watts)
    bed_pin = (sel.pins.get("bed") or {}).get("heater_pin")
    sensor_pin = (sel.pins.get("bed") or {}).get("sensor_pin")
    if sel.bed_power == "ac":
        volts, hz = _mains_values(sel)
        amps = watts / volts
        fuse, _ = _fuse_and_wire(amps)
        # A zero-cross SSR is usually derated heavily by its heatsink, so a
        # 25 A part is the sensible minimum even for a 300 W bed.
        ssr = max(25, int(fuse))
        return [
            "### AC bed: mains silicone heater through an SSR",
            "",
            f"The bed is a {watts:g} W mains heater, so it is not connected to the "
            f"24 V rail. On your {volts:g} V / {hz} Hz supply it draws {amps:.1f} A.",
            "",
            f"The wattage is the heater's rating at {volts:g} V. A heater rated for "
            "another mains voltage delivers that voltage ratio squared of its "
            "rating, so check the label before relying on the number above.",
            "",
            "| Part | Requirement |",
            "| --- | --- |",
            f"| SSR | At least {ssr} A at {volts:g} V, zero-cross type, on a heatsink |",
            f"| Fuse or breaker | {fuse} A on the live conductor, matched to the mains wire |",
            "| Mains wire | 14 AWG minimum (or the local code minimum), with a protective earth conductor |",
            "| Earth | Bond the bed plate and the frame to protective earth |",
            "| Thermal fuse | Fit one against the bed if the heater does not have one |",
            "",
            "**Wiring**",
            "",
            "1. Mains live → fuse or breaker → SSR load terminal 1.",
            "2. SSR load terminal 2 → bed heater live.",
            "3. Mains neutral → bed heater neutral.",
            "4. Protective earth → bed plate and frame, on bare metal.",
            f"5. Mainboard `{bed_pin}` (BED output) → SSR `DC+`; mainboard GND → SSR `DC-`.",
            "   Check the SSR control range (3–32 V DC is typical).",
            f"6. Bed thermistor → `{sensor_pin}` and GND; the thermistor has no polarity.",
            "",
            "`printer.cfg` keeps `max_power: 0.6`, which limits the bed to 60 % duty. "
            "That is deliberate and does not change any of the wiring above.",
        ]
    amps = watts / 24.0
    fuse, wire = _fuse_and_wire(amps)
    supply = sel.board.get("supply") or {}
    bed_output = float(supply.get("bed_output_amps", DEFAULT_BED_OUTPUT_AMPS))
    bed_output_watts = bed_output * 24.0
    bed_output_text = f"{bed_output_watts:g} W ({bed_output:g} A at 24 V)"
    bed_source = (
        ""
        if "bed_output_amps" in supply
        else "; the board's rating is not recorded, so this is the planning threshold"
    )
    mosfet = amps > bed_output
    mosfet_row = (
        f"| Bed MOSFET | Required: the bed draws {watts:g} W at 24 V ({amps:.1f} A), "
        f"above the board's {bed_output_text} BED output{bed_source}. Fit an external "
        f"MOSFET or SSR rated for at least {fuse} A |"
        if mosfet
        else f"| Bed MOSFET | Not needed: the bed draws {watts:g} W at 24 V "
        f"({amps:.1f} A), within the board's {bed_output_text} BED output{bed_source} |"
    )
    lines = [
        "### DC bed: 24 V heater through the BED output",
        "",
        f"The bed is a {watts:g} W 24 V heater and draws {amps:.1f} A. It is the "
        "largest load in the printer.",
        "",
        "| Part | Requirement |",
        "| --- | --- |",
        f"| Fuse | {fuse} A on the positive lead, close to the supply (the next "
        "standard size above 1.25× the draw, no larger than the wire's rating) |",
        f"| Wire | {wire} minimum for the {fuse} A fuse |",
        f"| Connector | Rated for at least {fuse} A, the fuse rating (XT60, Anderson "
        "or a terminal block, not a JST) |",
        mosfet_row,
        "| Thermal fuse | Fit one against the bed if the heater does not have one |",
        "",
        "**Wiring**",
        "",
        "1. 24 V supply + → fuse → bed heater +.",
        f"2. Bed heater - → mainboard `{bed_pin}` (BED-, the output switches the low side).",
    ]
    if mosfet:
        lines.append(
            f"3. This bed draws {watts:g} W at 24 V ({amps:.1f} A), above the "
            f"board's {bed_output_text} BED output{bed_source}: wire the bed through "
            f"an external MOSFET or SSR rated for at least {fuse} A and drive it "
            "from the BED output instead."
        )
    else:
        lines.append(
            "3. If the mainboard's BED output is rated below the bed wattage at 24 V, "
            "wire the bed through an external MOSFET or SSR and drive that from the "
            "same BED output."
        )
    lines += [
        f"4. Bed thermistor → `{sensor_pin}` and GND; the thermistor has no polarity.",
        "",
        WIRE_BASIS,
        "",
        "Keep the 24 V bed wiring short and separate from signal wiring; a loose "
        "bed connection is a fire risk, so crimp and strain-relieve it properly.",
    ]
    return lines


def _link_lines(sel: Selection) -> list[str]:
    if not sel.toolhead:
        return []
    th = sel.toolhead
    adapter = sel.can_adapter
    native = (sel.board.get("can") or {}).get("native") is True
    if sel.connection == "can":
        firmware = th.get("firmware") or {}
        can_pins = firmware.get("can_pins") or "CANH / CANL"
        lines = ["### Toolhead link: CAN", ""]
        if adapter and not native:
            lines += [
                f"The mainboard has no native CAN bus, so the host talks to the "
                f"{adapter['manufacturer']} {adapter['name']} over USB and the adapter "
                "bridges to CAN.",
                "",
                "1. USB: Klipper host → adapter.",
                "2. CANH / CANL: adapter → toolhead board (twisted pair, GND alongside).",
                "3. Power: 24 V supply → toolhead power input; CAN carries data only.",
                "4. Fit a 120 Ω terminator at each end of the CAN bus (many boards have a jumper).",
                "5. Flash the adapter and the toolhead, then read the UUID with `canbus_query.py can0`.",
            ]
        else:
            lines += [
                f"{sel.board['name']} has a native CAN bus, so no USB adapter is needed.",
            ]
            if adapter:
                lines.append(
                    f"The selected {adapter['manufacturer']} {adapter['name']} is "
                    "optional here; leave it out unless you prefer it to the "
                    "board's CAN header."
                )
            lines += [
                "",
                "1. CANH / CANL and GND: mainboard CAN header → toolhead board.",
                "2. Power: 24 V supply → toolhead power input; CAN carries data only.",
                "3. Keep the mainboard's 120 Ω termination jumper fitted and fit a "
                "terminator at the toolhead end if the board has none.",
                "4. Flash the toolhead, then read the UUID with `canbus_query.py can0`.",
            ]
        lines += [
            "",
            f"The toolhead firmware is built for {firmware.get('mcu', 'the toolhead MCU')} "
            f"with CAN on `{can_pins}` at "
            f"{firmware.get('can_speed', 1000000) // 1000} kbit/s.",
        ]
        return lines
    usb_pins = (th.get("firmware") or {}).get("usb_pins") or "D+ / D-"
    return [
        "### Toolhead link: USB data plus a power harness", "",
        "USB carries data and logic power only: the heater, fans and motor need 24 V, "
        "so the toolhead also gets its own power harness from the supply.",
        "",
        "1. USB: Klipper host → toolhead USB port.",
        "2. Power: 24 V supply → toolhead `+24 V / GND` input, fused or taken from a "
        "fused distribution block.",
        f"3. The toolhead firmware is built for {(th.get('firmware') or {}).get('mcu', 'the toolhead MCU')} with USB on `{usb_pins}`.",
        "4. Find the serial with `ls /dev/serial/by-id/` and put it in `[mcu toolhead]`.",
    ]


def _part_name(value: dict[str, Any] | None, fallback: str = "not specified") -> str:
    return (value or {}).get("name") or fallback


def _bom_rows(sel: Selection, budget: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    """Every part the bundle's choices imply, and what is still to buy."""
    rows: list[tuple[str, str, str, str]] = []

    def add(item: str, qty: str, status: str, note: str = "") -> None:
        rows.append((item, qty, status, note))

    board = sel.board
    driver = sel.hv_driver or board["driver"]
    driver_note = (
        f"{driver['type'].upper()} drivers, "
        f"{driver['mode'].upper()}"
    )
    per_motor = driver.get("per_motor") or {}
    changed = [
        f"{_role_label(role)}={str(config['type']).upper()}"
        for role, config in per_motor.items()
        if config.get("type")
    ]
    if changed:
        driver_note += "; " + ", ".join(changed)
    if budget["hv"]:
        hv_labels = ", ".join(_role_label(role) for role in budget["hv_roles"])
        driver_note += f"; {hv_labels} on the 48 V rail"
    add(f"Mainboard: {board['name']}", "1", "chosen", driver_note)
    if sel.toolhead:
        add(
            f"Toolhead board: {sel.toolhead['manufacturer']} {sel.toolhead['name']}",
            "1",
            "chosen",
            f"{(sel.connection or 'auto').upper()} link",
        )
        if sel.connection == "can" and sel.can_adapter:
            native = (board.get("can") or {}).get("native") is True
            add(
                f"USB-to-CAN adapter: {sel.can_adapter['manufacturer']} {sel.can_adapter['name']}",
                "1",
                "chosen",
                "board has no native CAN" if not native else "optional: the board has native CAN",
            )
    xy_qty = "2" if sel.xy_drive == "ab" else "4"
    motion = sel.motion_motors or {}
    chamber = _chamber_celsius(sel)
    if sel.enclosed and sel.xy_motor_mount == "outside":
        motor_note = (
            "mounted outside the heated chamber; measure the air at the motors and "
            "keep it within their published ambient range"
        )
    elif sel.enclosed and not _xy_motors_cover_chamber(sel):
        x_motor = motion.get("x") or {}
        where = (
            f"the {chamber:g} °C chamber" if chamber is not None
            else "the chamber (temperature not set)"
        )
        motor_note = (
            f"not cleared for {where}: {_motor_temperature_text(x_motor)}; "
            "fit a motor rated for it or mount the motors outside the heated volume"
        )
    elif sel.enclosed:
        x_motor = motion.get("x") or {}
        y_motor = motion.get("y") or {}
        chamber_text = f"{chamber:g} °C"
        if x_motor.get("id") != y_motor.get("id"):
            motor_note = (
                f"HT motors cover the {chamber_text} chamber; "
                "check each motor's temperature rating"
            )
        else:
            motor_note = (
                f"HT motor for the {chamber_text} chamber: "
                + _motor_temperature_text(x_motor)
            )
    else:
        motor_note = "set run_current for the motor; driver voltage per section 3"
    add(
        f"X/Y stepper motors: {_part_name(motion.get('x'))}",
        xy_qty,
        "chosen",
        motor_note,
    )
    add(f"Z stepper motors: {_part_name(motion.get('z'))}", str(sel.z_motors), "chosen", "")
    add(
        "Stepper motor cables",
        str(budget["board_motors"]),
        "needed",
        "4-wire, drag-chain rated",
    )
    add(f"Extruder motor: {_part_name(sel.motor, 'default for design')}", "1", "chosen", "")
    add(f"Extruder: {_part_name(sel.extruder, 'default for design')}", "1", "chosen", "")
    add(f"Hotend: {_part_name(sel.hotend, 'default for design')}", "1", "chosen", "")
    add(
        "Hotend heater wiring and fuse",
        "1 set",
        "needed",
        f"{budget['hotend'] / 24.0:.1f} A at 24 V",
    )
    fans = int((sel.fans or {}).get("count", 1) or 1)
    add(f"Part-cooling fans: {_part_name(sel.fans, 'single fan')}", str(fans), "chosen", "24 V")
    add(f"Hotend fan: {_part_name(sel.hotend_fan, 'one 24 V fan')}", "1", "chosen", "24 V")
    if (sel.rgb or {}).get("id") not in (None, "none"):
        add(f"Toolhead LEDs: {_part_name(sel.rgb)}", "1", "chosen", "5 V data, 24 V/5 V supply")
    add(f"Probe: {_part_name(sel.probe, 'none')}", "1", "chosen", "")
    adxl = (sel.toolhead_pins or {}).get("adxl") or {}
    if adxl.get("chip"):
        add(f"Accelerometer: {adxl['chip']}", "1", "chosen", "on the toolhead board")
    watts = float(sel.bed_watts)
    if sel.bed_power == "ac":
        add(f"Bed heater: {watts:g} W, AC", "1", "chosen", "mains silicone heater")
        add("SSR, heatsink and thermal fuse", "1", "needed", "see section 2")
        add("Mains fuse or breaker and mains wire", "1 set", "needed", "see section 2")
    else:
        add(f"Bed heater: {watts:g} W, 24 V DC", "1", "chosen", "")
        add(
            "Bed fuse, wire and connector",
            "1 set",
            "needed",
            f"{budget['bed_fuse']} A fuse, {budget['bed_wire']}",
        )
        add("Bed thermal fuse", "1", "needed", "if the heater does not have one")
        if budget["needs_bed_mosfet"]:
            amps = budget["bed_output_amps"]
            output = f"switches {amps * 24:g} W at 24 V ({amps:g} A)"
            if "bed_output_amps" not in (sel.board.get("supply") or {}):
                output += " on the planning threshold (the board's rating is not recorded)"
            add(
                "External bed MOSFET or SSR",
                "1",
                "needed",
                f"the BED output {output}; rate it for at least "
                f"{budget['bed_fuse']} A",
            )
    add(
        f"24 V PSU: {budget['recommended']} W",
        "1",
        "needed",
        f"{budget['recommended_amps']:.1f} A, fuse and feed wire in section 3",
    )
    add(
        "24 V PSU feed fuse, wire and distribution block",
        "1 set",
        "needed",
        f"{budget['psu_fuse']} A main fuse, {budget['psu_wire']}, fused branches",
    )
    mains_volts, mains_hz = _mains_values(sel)
    mains_supply = _mains_supply(sel, budget)
    add(
        "Mains inlet, switch, cable and earth bonding kit",
        "1 set",
        "needed",
        (
            f"one switched inlet for both supplies ({mains_volts:g} V / {mains_hz} Hz), "
            f"{mains_supply['fuse']:g} A fuse"
            if budget["hv"]
            else f"one switched inlet for the {mains_volts:g} V / {mains_hz} Hz supply, "
            f"{mains_supply['fuse']:g} A fuse"
        ),
    )
    if budget["hv"]:
        add(
            f"48 V PSU: {budget['hv_recommended']} W",
            "1",
            "needed",
            f"{budget['hv_amps']:.1f} A, driver HV input only",
        )
        add(
            "48 V rail fuse and wire",
            "1 set",
            "needed",
            f"{budget['hv_fuse']} A fuse, {budget['hv_wire']}",
        )
    if sel.toolhead:
        add(
            "Toolhead data cable" if sel.connection != "can" else "Toolhead CAN cable",
            "1",
            "needed",
            "twisted pair with GND" if sel.connection == "can" else "USB",
        )
        if sel.connection == "can":
            add(
                "120 Ω CAN terminator",
                "1",
                "needed",
                "if the toolhead board has none",
            )
        add(
            "Toolhead power harness",
            "1",
            "needed",
            f"24 V, fused at {budget['toolhead_fuse']} A, {budget['toolhead_wire']}",
        )
    else:
        add("Toolhead cable bundle", "1", "needed", "drag-chain rated")
    add("USB cable, host to mainboard", "1", "needed", "data only")
    add("Klipper host (Pi, CM4 or CB1)", "1", "needed", "not part of the bundle")
    add(
        "5 V supply for the Klipper host",
        "1",
        "needed",
        "unless the mainboard powers the host",
    )
    pins = sel.pins or {}
    if pins.get("caselight_pin"):
        add(
            "Case light (24 V LED strip)",
            "1",
            "needed",
            f"switched by `{pins['caselight_pin']}`",
        )
    if sel.design:
        add(
            f"Printed parts and fasteners: {sel.design['name']}",
            "1 set",
            "needed",
            "toolhead design, printed by you",
        )
    if sel.probe and sel.probe.get("id") != "none":
        add("Probe mount and wiring", "1 set", "needed", "")
    add(
        "Crimp terminals, ferrules, ties and strain relief",
        "1 set",
        "needed",
        "for every power and motor connection",
    )
    add(
        "microSD card",
        "1",
        "needed",
        "for firmware flashing unless the board has USB mass storage",
    )
    return rows


def render_wiring_md(selection: Selection, generated_on: str | None = None) -> str:
    """Render the wiring plan: power, bed, mainboard and toolhead connections."""
    sel = selection
    generated_on = generated_on or date.today().isoformat()
    budget = _power_budget(sel)
    watts = float(sel.bed_watts)
    th = sel.toolhead
    adapter = sel.can_adapter
    lines: list[str] = [
        f"# Wiring and BOM: {sel.name}",
        "",
        f"Generated {generated_on} from the same selections as `printer.cfg`. "
        "It is a planning document: check the board silkscreen, the part "
        "datasheets and your local electrical code before connecting anything.",
        "",
        "> **Mains voltage can kill and start fires.** Only a competent person",
        "> should wire the mains side. Work with the printer unplugged and the",
        "> supply discharged, bond the bed plate and frame to protective earth,",
        "> fuse the live conductor, and keep mains wiring in its own",
        "> strain-relieved compartment away from low-voltage wiring.",
        "",
        f"Mains supply: **{_mains_label(sel)}**. The AC bed parts, the PSU input "
        "note and the mains BOM assume this supply.",
        "",
        "## 1. How the parts connect",
        "",
        "```text",
    ]
    if sel.bed_power == "ac":
        lines.append("mains ── fuse/breaker ── SSR ── bed heater")
        lines.append(f"mainboard `{(sel.pins.get('bed') or {}).get('heater_pin')}` ── SSR DC control")
    else:
        mosfet_link = "external MOSFET ── " if budget["needs_bed_mosfet"] else ""
        lines.append(
            f"24 V supply ── fuse ── bed heater ── {mosfet_link}mainboard BED output"
        )
    if budget["hv"]:
        lines += [
            "24 V supply ── mainboard ── hotend, fans, toolhead power",
            "48 V supply ── driver HV input ── X/Y/Z motors",
        ]
    else:
        lines += ["24 V supply ── mainboard ── X/Y/Z motors, hotend, fans"]
    if th is None:
        lines.append("mainboard ── toolhead cable bundle ── extruder, hotend, fans, probe")
    elif sel.connection == "can" and adapter and not (
        (sel.board.get("can") or {}).get("native") is True
    ):
        lines.append(f"host ── USB ── {adapter['name']} ── CAN H/L ── toolhead board")
        lines.append("24 V supply ── toolhead power harness")
    elif sel.connection == "can":
        lines.append("mainboard CAN header ── CAN H/L ── toolhead board")
        lines.append("24 V supply ── toolhead power harness")
    else:
        lines.append("host ── USB ── toolhead board")
        lines.append("24 V supply ── toolhead power harness")
    lines += ["host ── USB ── mainboard", "```", "", "## 2. Bed heater", ""]
    lines += _bed_wiring_lines(sel)
    lines += [
        "",
        "## 3. Power supplies" if budget["hv"] else "## 3. 24 V power supply",
        "",
    ]
    if budget["hv"]:
        labels = [_role_label(role) for role in budget["hv_roles"]]
        if budget["hv_motors"] == budget["motors"]:
            motor_scope = "All steppers run from a 48 V driver supply."
        else:
            named = (
                " and ".join(labels)
                if len(labels) <= 2
                else ", ".join(labels[:-1]) + " and " + labels[-1]
            )
            motor_scope = (
                f"The {named} steppers run from a 48 V driver supply; the rest stay "
                "on 24 V."
            )
        lines += [
            f"{motor_scope} {sel.board['name']} feeds only its driver sockets from "
            "the HV input, so the board input, bed, hotend"
            + (", fans and toolhead" if sel.toolhead else " and fans")
            + " stay on 24 V.",
            "",
            "### 24 V rail",
            "",
        ]
    branches = []
    if budget["bed_fuse"]:
        branches.append(f"bed {budget['bed_fuse']} A")
    branches.append(f"mainboard {budget['board_fuse']} A")
    if sel.toolhead:
        branches.append(f"toolhead {budget['toolhead_fuse']} A")
    branch_line = "- Fused branches from the block: " + ", ".join(branches) + "."
    lines += ["| 24 V load | Watts | Note |", "| --- | --- | --- |"]
    if sel.bed_power == "dc":
        lines.append(f"| Bed heater | {budget['bed']:.0f} | {watts / 24.0:.1f} A at 24 V |")
    else:
        lines.append("| Bed heater | 0 | on mains, not on the 24 V supply |")
    lines.append(f"| Hotend heater | {budget['hotend']:.0f} | cartridge |")
    if budget["hv"]:
        if budget["lv_motor_watts"]:
            remaining = budget["motors"] - budget["hv_motors"]
            stays = []
            if budget["hv_motors"] < budget["board_motors"]:
                stays.append("the non-HV drivers")
            if sel.toolhead:
                stays.append("the toolhead's extruder driver")
            note = " and ".join(stays)
            singular = stays == ["the toolhead's extruder driver"]
            note += (" stays" if singular else " stay") + " on 24 V"
            lines.append(
                f"| {remaining} stepper motor{'s' if remaining != 1 else ''} "
                f"| {budget['lv_motor_watts']:.0f} | {note} |"
            )
        else:
            lines.append("| Stepper motors | 0 | on the 48 V rail |")
    else:
        lines.append(
            f"| {budget['motors']:.0f} stepper motors | {budget['motor_watts']:.0f} "
            "| 7 W each, planning allowance |"
        )
    lines += [
        f"| Fans and LEDs | {budget['fans']:.0f} | part, hotend and controller fans plus lights |",
        f"| Mainboard, toolhead, probe | {budget['electronics']:.0f} | electronics allowance |",
        f"| **Total** | **{budget['total']:.0f}** | |",
        f"| **At 80 % load** | "
        f"**{budget['total'] * budget['headroom']:.0f}** | "
        f"**{budget['recommended']} W at 24 V ({budget['recommended_amps']:.1f} A)** |",
        "",
        f"Use a 24 V supply rated for at least {budget['recommended']} W "
        f"({budget['recommended_amps']:.1f} A) continuous. At full load the supply then "
        "runs at no more than 80 % of its rating, which keeps it cool and leaves room "
        "for modest growth; its own soft start handles inrush. Check that the "
        "nameplate rating is continuous, not peak.",
        "",
        "**24 V and PSU wiring**",
        "",
        f"- PSU + → main fuse or breaker of {budget['psu_fuse']} A → a distribution "
        "block or busbar.",
        f"- Feed wire: {budget['psu_wire']} minimum for the {budget['psu_fuse']} A fuse.",
        branch_line,
        "- The PSU's mains input needs its own fuse or switch, protective earth and a "
        "strain-relieved compartment separate from the low-voltage side.",
        f"- It must accept your {_mains_values(sel)[0]:g} V / {_mains_values(sel)[1]} Hz "
        "supply: most supplies are 100–240 V, 50/60 Hz, and a 115/230 V selector "
        "model must be set to the matching voltage.",
        *_mains_supply(sel, budget)["lines"],
        *(
            [_enclosure_note(sel)]
            if sel.enclosed
            and (sel.xy_motor_mount == "outside" or not _xy_motors_cover_chamber(sel))
            else []
        ),
        "",
    ]
    if budget["hv"]:
        supply = sel.board.get("supply") or {}
        hv_driver = sel.hv_driver or sel.driver
        hv_types = sorted(
            {
                str(
                    ((hv_driver.get("per_motor") or {}).get(role) or {}).get(
                        "type", hv_driver["type"]
                    )
                ).upper()
                for role in budget["hv_roles"]
            }
        )
        hv_type_text = " or ".join(hv_types)
        onboard_hv = (
            str(sel.driver.get("type", "")).lower() in {"tmc5160", "tmc2160"}
            and not sel.driver.get("hv")
            and not sel.driver.get("per_motor")
        )
        if onboard_hv:
            driver_bullet = (
                "- The board's onboard 48 V drivers run from the HV rail; do not fit "
                "a 24 V driver module in its HV sockets."
            )
        else:
            named_roles = ", ".join(_role_label(role) for role in budget["hv_roles"])
            driver_bullet = (
                f"- `printer.cfg` configures {hv_type_text} for the {named_roles} "
                "sockets; fit that module, or another 48 V-rated driver, there. A "
                "TMC2209 (29 V) or TMC2208/TMC2240 (36 V) module must not go in an "
                "HV socket."
            )
        lines += [
            "### 48 V driver rail",
            "",
            "| 48 V load | Watts | Note |",
            "| --- | --- | --- |",
            f"| {budget['hv_motors']:.0f} stepper motors | {budget['hv_watts']:.0f} "
            "| 7 W each, planning allowance |",
            f"| **At 80 % load** | "
            f"**{budget['hv_watts'] * budget['headroom']:.0f}** "
            f"| **{budget['hv_recommended']} W at 48 V ({budget['hv_amps']:.1f} A)** |",
            "",
            f"Use a 48 V supply rated for at least {budget['hv_recommended']} W "
            f"({budget['hv_amps']:.1f} A) for the drivers, fused at "
            f"{budget['hv_fuse']} A with {budget['hv_wire']} wire.",
            "",
            driver_bullet,
            *(
                [
                    "- Most TMC5160 modules use a 0.075 Ω sense resistor; change "
                    "`sense_resistor` to match yours (a TMC5160T PRO uses 0.022 Ω)."
                ]
                if not onboard_hv
                else []
            ),
            "- Set the board's driver voltage jumpers to HV. Never feed 48 V into VIN: "
            f"the {sel.board['name']} input, bed and fan outputs stay 12/24 V.",
            "- Keep each driver's `run_current` set for its motor; the higher voltage "
            "raises the speed ceiling, not the motor current.",
            "- Bond the 48 V supply's 0 V output to the 24 V supply's 0 V and earth "
            "both chassis. The HV input is referenced to the board's ground, so a "
            "floating 48 V rail can destroy the drivers.",
            "- Give each supply its own fused, switched mains input.",
        ]
        if budget["hv_motors"] < budget["board_motors"]:
            hv_names = ", ".join(_role_label(role) for role in budget["hv_roles"])
            lines.append(
                f"- The bundle puts 48 V on the {hv_names} sockets only; wire the "
                "remaining drivers to the 24 V rail and check that mapping against "
                "the board manual's HV sockets."
            )
        lines += [
            "",
        ]
        if supply.get("note"):
            lines.append(f"Board note: {supply['note']}")
        if supply.get("source"):
            lines.append(f"Board source: {supply['source']}")
    if budget["hv"]:
        lines.append("")
    if sel.bed_power == "ac":
        lines.append(
            "The bed runs from mains through the SSR and does not load the 24 V "
            "supply, so this budget is the whole 24 V side."
        )
    if sel.bed_power == "dc" and watts > 350:
        lines.append(
            f"The DC bed alone is {watts:g} W ({watts / 24.0:.1f} A). Either size "
            f"one supply for everything, as above, or give the bed its own supply "
            f"of at least {watts * 1.25:.0f} W and run the rest on "
            f"{budget['aux_recommended']} W ({budget['aux_amps']:.1f} A)."
        )
    lines += [
        "",
        "Budget assumptions: 7 W per stepper at the configured run current (roughly "
        "double at a 1.5 A/phase motor's rating), 5 W per fan, 10 W for a case light, "
        "2 W for LEDs, 20 W for the mainboard and probe, 3 W for a toolhead board, "
        "and 100 W for the hotend unless you set a rating. Replace them with measured "
        "values when you have them.",
    ]
    if budget["hotend"] / 24.0 > 5.5:
        lines += [
            "",
            f"The {budget['hotend']:.0f} W hotend draws {budget['hotend'] / 24.0:.1f} A "
            "at 24 V, above the roughly 5.5 A heater output most boards and toolhead "
            "boards rate: check the rating and switch it through an external MOSFET "
            "if it is lower.",
        ]
    lines += [
        "",
        "The Klipper host (Pi, CM4 or CB1) needs its own 5 V supply unless the "
        "mainboard powers it; check your board's host notes.",
        "",
        "## 4. Mainboard connections",
        "",
        f"Mainboard: **{sel.board['name']}**. Pins are as printed on the board; "
        "`!` reverses a signal, `^` enables a pull-up and `~` is an output.",
        "",
        "| Function | Pins | Note |",
        "| --- | --- | --- |",
    ]
    for function, pins_text, note in _mainboard_wiring_rows(sel):
        lines.append(f"| {function} | {pins_text} | {note} |")
    lines += [
        "",
        "Power the board from the 24 V supply through its branch fuse and a "
        "strain-relieved terminal; keep the supply's earth connected.",
        "",
    ]
    if th is None:
        lines += [
            "## 5. Toolhead wiring: direct to the mainboard",
            "",
            "No toolhead board is selected, so every toolhead part runs back to the "
            "mainboard in one cable bundle.",
            "",
            "| Toolhead part | Mainboard connection | Note |",
            "| --- | --- | --- |",
        ]
        for part, pins_text, note in _direct_toolhead_rows(sel):
            lines.append(f"| {part} | {pins_text} | {note} |")
        lines += [
            "",
            "Use a drag-chain-rated bundle, strain-relieve both ends and keep the "
            "heater wiring separated from the thermistor and probe signals.",
        ]
    else:
        lines += [
            f"## 5. Toolhead board: {th['manufacturer']} {th['name']}",
            "",
            "| Function | Pin | Note |",
            "| --- | --- | --- |",
        ]
        for function, pins_text, note in _toolhead_wiring_rows(sel):
            lines.append(f"| {function} | {pins_text} | {note} |")
        lines.append("")
        lines += _link_lines(sel)
    lines += [
        "",
        "## 6. Bill of materials",
        "",
        "Everything this bundle's choices imply. **Chosen** parts come from the "
        "selections, **needed** parts are the supporting hardware; check the exact "
        "sizes in the sections above before ordering.",
        "",
        "| Part | Qty | Status | Note |",
        "| --- | --- | --- | --- |",
    ]
    for item, qty, status, note in _bom_rows(sel, budget):
        lines.append(f"| {item} | {qty} | {status} | {note} |")
    lines += [
        "",
        "## 7. Before applying power",
        "",
        "- [ ] Supply unplugged and mains isolated; no work on live wiring.",
        "- [ ] Every fuse is no larger than the wire and terminal it protects.",
        "- [ ] Protective earth bonded to the frame and the PSU chassis.",
        "- [ ] PSU output voltage checked before the board is connected.",
        "- [ ] No stray strands at the PSU or board terminals; all connectors latched.",
        "- [ ] Thermistor readings are plausible at room temperature before any heater is enabled.",
        "- [ ] Bed current measured with a clamp meter and within the BED output or MOSFET rating.",
        "- [ ] First power-up with heaters off: `STATUS` shows no errors and the MCUs are found.",
    ]
    if sel.bed_power == "ac":
        lines += [
            "- [ ] Bed plate earthed; SSR on a heatsink, control polarity correct, terminals tight.",
            "- [ ] Thermal fuse fitted against the bed if the heater has none.",
        ]
    else:
        lines += [
            "- [ ] Bed polarity and its fuse checked; thermal fuse fitted if the heater has none.",
        ]
    if budget["hv"]:
        lines += [
            "- [ ] Every HV socket holds a 48 V-rated driver before its jumper goes to HV.",
            "- [ ] 48 V supply 0 V bonded to the 24 V supply 0 V; both chassis earthed.",
        ]
    lines += [
        "",
        "Then follow `VERIFY.md` for the pin, endstop, heater and motion checks.",
    ]
    if sel.board["confidence"] != "verified":
        lines += [
            "",
            f"> **{sel.board['confidence'].upper()} PIN DATA**: {sel.board['name']} "
            "has no official upstream template; measure every pin before connecting.",
        ]
    if th is not None and th["confidence"] != "verified":
        lines += [
            "",
            f"> **{th['confidence'].upper()} PIN DATA**: {th['name']} pin data is "
            "not verified; confirm every connector against the board.",
        ]
    lines.append("")
    return "\n".join(lines)
