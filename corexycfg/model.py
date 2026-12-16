"""Load and resolve the data files into a concrete configuration selection."""

from __future__ import annotations

import copy
from copy import deepcopy
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .geometry import (
    ChamberItem,
    ToolheadClearance,
    derive_geometry,
    frame_fit,
    parse_pairs,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# RMS current a stepper driver can carry continuously. Boards and toolheads run
# well below these, but a hand-edited value or a new board entry should not ask
# the driver for more than 80% of its rating.
TMC_RUN_CURRENT_LIMIT = {
    "tmc2208": 1.4,
    "tmc2209": 1.4,
    "tmc2240": 2.1,
    "tmc5160": 3.0,
}

# Highest supply a driver IC tolerates. A 48 V driver rail needs a TMC5160,
# TMC2160 or another 48 V part in every HV socket; the rest are 24 V parts.
TMC_SUPPLY_LIMIT = {
    "tmc2208": 36,
    "tmc2209": 29,
    "tmc2240": 36,
}
HV_DRIVER_TYPES = {"tmc5160", "tmc2160"}
# Mains supply assumed when the user does not name one; only sizes the AC bed
# parts and the PSU input note, so every other selection keeps its output.
DEFAULT_MAINS = "na_120_60"


def driver_roles(pins: dict[str, Any], xy_drive: str, z_motors: int) -> list[str]:
    """Motor roles that use the mainboard's own driver sockets."""
    roles = ["x", "y"]
    if xy_drive == "awd":
        roles += ["x1", "y1"]
    roles += [f"z{index}" for index in range(z_motors)]
    if "e" in pins:
        roles.append("e")
    return roles


def hv_driver_roles(driver: dict[str, Any], roles: list[str]) -> list[str]:
    """Roles whose configured driver is rated for a 48 V supply."""
    hv = driver.get("hv") or {}
    if hv.get("type") in HV_DRIVER_TYPES:
        covered = hv.get("roles")
        return [role for role in roles if covered is None or role in covered]
    per_motor = driver.get("per_motor") or {}
    return [
        role
        for role in roles
        if (per_motor.get(role) or {}).get("type", driver["type"]) in HV_DRIVER_TYPES
    ]


def hv_driver_config(
    driver: dict[str, Any], hv_roles: list[str]
) -> dict[str, Any] | None:
    """The driver data a 48 V build uses: ``driver.hv`` overrides on its roles."""
    hv = driver.get("hv") or {}
    if not hv or not hv_roles:
        return None
    if hv.get("roles") is None:
        # Every socket takes the HV driver, so the base type changes too.
        merged = dict(driver)
        merged.update({"type": hv["type"], "mode": hv["mode"]})
        if hv.get("spi_bus"):
            merged["spi_bus"] = hv["spi_bus"]
        if hv.get("spi"):
            merged["spi"] = hv["spi"]
        if hv.get("sense_resistor"):
            merged["sense_resistor"] = {"default": hv["sense_resistor"]}
        return merged
    merged = dict(driver)
    per_motor = dict(driver.get("per_motor") or {})
    for role in hv_roles:
        entry = {
            key: value for key, value in hv.items() if key not in ("roles", "spi")
        }
        for key in ("run_current", "sense_resistor"):
            value = entry.get(key)
            if isinstance(value, dict):
                resolved = value.get(role) or value.get("default")
                if resolved is None:
                    entry.pop(key)
                else:
                    entry[key] = resolved
        per_motor[role] = entry
    merged["per_motor"] = per_motor
    if hv.get("spi"):
        merged["spi"] = hv["spi"]
    return merged

# Motion motors are NEMA 17/23 steppers; a much larger rating is almost always a
# typo in the label, and it would silence the warning instead of raising it.
MOTION_RATED_CURRENT_MAX = 10.0
DEFAULT_MOTION_MOTOR = "nema17_1_5"
# Practical chamber range; outside it is a typo, not a 3D printer.
MIN_CHAMBER_TEMP = -20.0
MAX_CHAMBER_TEMP = 100.0
# Class H (>= 180 °C) motors sold for enclosed 3D printers often publish no
# ambient rating. Treat them as usable to 60 °C, a conservative chamber figure
# that leaves at least 120 °C of the insulation class for winding rise. This is an
# engineering allowance, not a vendor ambient rating; a published maximum wins.
CLASS_H_CHAMBER_ALLOWANCE_C = 60.0


def _celsius(value: Any) -> float | None:
    """Parse a catalog temperature, returning ``None`` when it is not published."""
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def thermistor_limit_c(thermistor: dict[str, Any] | None) -> float | None:
    """Return a thermistor's top usable temperature, or ``None`` when unrecorded.

    The figure is the published part rating or, where Klipper only has a
    calibration table, the top of that table. A hotend may be rated hotter than
    the sensor fitted to it, so the driver limit is the lower of the two.
    """
    return _celsius((thermistor or {}).get("max_temp_c"))


def class_h_allowance_c(motor: dict[str, Any]) -> float | None:
    """The 60 °C engineering allowance for a chamber-rated Class H motor.

    Returns ``None`` when the motor publishes a maximum ambient (that figure
    wins) or is not a chamber-rated Class H motor.
    """
    if motor.get("max_ambient_c") is not None or not motor.get("chamber_rated"):
        return None
    insulation = _celsius(motor.get("insulation_class_c"))
    if insulation is None or insulation < 180.0:
        return None
    return CLASS_H_CHAMBER_ALLOWANCE_C


def motor_covers_chamber(motor: dict[str, Any], chamber_c: float | None) -> bool:
    """True when the motor's published range or Class H allowance covers it.

    A published maximum ambient is authoritative for any motor, even one that
    is not marked as high-temperature. Without one, a chamber-rated Class H
    motor gets the documented 60 °C allowance; Class H insulation alone does
    not cover a hotter chamber.
    """
    if chamber_c is None:
        return False
    minimum = _celsius(motor.get("min_ambient_c"))
    if minimum is not None and chamber_c < minimum:
        return False
    maximum = _celsius(motor.get("max_ambient_c"))
    if maximum is not None:
        return chamber_c <= maximum
    if not motor.get("chamber_rated"):
        return False
    allowance = class_h_allowance_c(motor)
    return allowance is not None and chamber_c <= allowance


def _current_amps(driver: dict[str, Any], role: str | None) -> float | None:
    """Read one driver's ``run_current``, or its only value for a toolhead."""
    currents = driver.get("run_current")
    if isinstance(currents, dict):
        value = currents.get("e" if role is None else role)
    else:
        value = currents if role is None else None
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def driver_current_warning(
    driver: dict[str, Any],
    role: str | None,
    label: str,
    current: str | float | None = None,
) -> str | None:
    """Return a warning when ``driver`` asks for too much current on ``role``.

    ``role`` is ``xy``, ``z`` or ``e`` for a mainboard driver and ``None`` for a
    toolhead driver, whose ``run_current`` is a single value. ``current`` is the
    effective value when the extruder motor overrides the driver default.
    """
    limit = TMC_RUN_CURRENT_LIMIT.get(str(driver.get("type")))
    if limit is None:
        return None
    amps = float(current) if current is not None else _current_amps(driver, role)
    if amps is None:
        return None
    ceiling = limit * 0.8
    if amps <= ceiling:
        return None
    return (
        f"{label}: run_current {amps:g} A is above 80% of the "
        f"{driver.get('type')} rating ({limit:g} A); the driver may overheat. "
        "Lower run_current or fit a driver with more headroom."
    )


def typical_bed_watts(printer: dict[str, Any], bed: str, power: str) -> str:
    """A planning wattage for the bed heater.

    The printer profile carries the typical heater for each preset bed size;
    a custom bed is estimated from its area (0.4 W/cm2 for a 24 V DC pad,
    0.6 W/cm2 for a mains silicone heater). Both are starting points for the
    power budget - the heater label is the authority.
    """
    values = (printer.get("sizes", {}).get(str(bed)) or {}).get("bed_heaters") or {}
    value = values.get(f"{power}_watts")
    if value:
        return str(value)
    area_cm2 = (float(bed) / 10.0) ** 2
    rate = 0.6 if power == "ac" else 0.4
    return f"{int(round(area_cm2 * rate / 10.0) * 10)}"


def effective_extruder_current(
    motor: dict[str, Any] | None, extruder: dict[str, Any] | None
) -> str | None:
    """Return the lower of the extruder recommendation and the motor current.

    The extruder catalog records the manufacturer's recommended run current;
    the motor catalog records what the selected motor itself can take. Neither
    may be exceeded, so the effective value is the smaller of the two. When one
    side is missing, the other is used unchanged.
    """
    candidates: list[tuple[float, str]] = []
    for config in (extruder, motor):
        if not config or config.get("run_current") is None:
            continue
        try:
            candidates.append((float(config["run_current"]), str(config["run_current"])))
        except (TypeError, ValueError):
            continue
    if not candidates:
        return None
    return min(candidates, key=lambda item: item[0])[1]


def motor_current_warning(
    motor: dict[str, Any],
    driver: dict[str, Any] | None,
    role: str | None,
    current: str | float | None = None,
) -> str | None:
    """Warn when the effective motor current exceeds the motor's rating.

    ``rated_current`` is the vendor's rating (continuous for an extruder motor,
    per phase for a motion motor), not its peak. A motor's own ``run_current``
    overrides the driver default, and ``driver``/``role`` supply the fallback
    when it has none.
    """
    try:
        rated = float(motor.get("rated_current"))
    except (TypeError, ValueError):
        return None
    amps = float(current) if current is not None else None
    if amps is None and motor.get("run_current") is not None:
        amps = _current_amps({"run_current": motor["run_current"]}, None)
    if amps is None and driver is not None:
        amps = _current_amps(driver, role)
    if amps is None or amps <= rated:
        return None
    return (
        f"{motor.get('name', motor.get('id'))}: run_current {amps:g} A is above the "
        f"motor's {rated:g} A rated current; lower run_current or fit the "
        "motor the design expects."
    )


class ConfigError(ValueError):
    """Raised for an invalid selection or malformed data file.

    ``reason`` is a stable code (``unknown-board``, ``awd-needs-toolhead``,
    ``z-drivers``) that the CLI's ``--explain`` and the guided form use to send
    the user to the step that caused the rejection.
    """

    def __init__(
        self,
        message: str,
        *,
        reason: str = "invalid",
        field: str = "",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.field = field
        self.details = details or {}

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"reason": self.reason, "message": str(self)}
        if self.field:
            payload["field"] = self.field
        if self.details:
            payload["details"] = self.details
        return payload


def _load(filename: str) -> dict[str, Any]:
    path = DATA_DIR / filename
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"missing data file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {path}: {exc}") from exc


def deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _number(value: Any, label: str, positive: bool = False) -> float:
    """Parse a finite number, raising ConfigError with a readable label."""
    try:
        number = float(str(value))
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{label} must be a number") from exc
    if not math.isfinite(number):
        raise ConfigError(f"{label} must be a finite number")
    if positive and number <= 0:
        raise ConfigError(f"{label} must be greater than zero")
    return number


def _number_text(value: Any, label: str, positive: bool = False) -> str:
    """Normalise a numeric override while keeping it a string for rendering."""
    return f"{_number(value, label, positive=positive):g}"


def _optional_text(value: Any, label: str, positive: bool = True) -> str:
    """Normalise an optional measurement, keeping an empty value empty."""
    if value is None or str(value).strip() == "":
        return ""
    return _number_text(value, label, positive=positive)


def _gear_ratio(value: Any) -> str:
    """Validate a Klipper gear ratio, with ``none`` clearing the profile value."""
    text = str(value).strip().lower()
    if text in ("", "none", "off"):
        return ""
    match = re.fullmatch(r"(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)", text)
    if not match or float(match.group(2)) == 0:
        raise ConfigError("--z-gear-ratio must look like 80:16, or none to omit it")
    return f"{float(match.group(1)):g}:{float(match.group(2)):g}"


@dataclass(frozen=True)
class Selection:
    printer: dict[str, Any]
    revision: dict[str, Any]
    bed: str
    geometry: dict[str, Any]
    board: dict[str, Any]
    variant: dict[str, Any]
    firmware: dict[str, Any]
    pins: dict[str, Any]
    driver: dict[str, Any]
    hv_driver: dict[str, Any] | None = None
    toolhead: dict[str, Any] | None = None
    toolhead_variant: dict[str, Any] | None = None
    toolhead_driver: dict[str, Any] | None = None
    toolhead_pins: dict[str, Any] | None = None
    connection: str | None = None
    can_adapter: dict[str, Any] | None = None
    toolhead_mcu: str = "toolhead"
    design: dict[str, Any] | None = None
    extruder: dict[str, Any] | None = None
    hotend: dict[str, Any] | None = None
    motor: dict[str, Any] | None = None
    motion_motors: dict[str, dict[str, Any]] | None = None
    motion_ratings: dict[str, str] | None = None
    fans: dict[str, Any] | None = None
    hotend_fan: dict[str, Any] | None = None
    rgb: dict[str, Any] | None = None
    build_x: str = ""
    build_y: str = ""
    build_z: str = ""
    custom_bed: bool = False
    build_overridden: bool = False
    build_warnings: list[str] | None = None
    compat_warnings: list[str] | None = None
    starters: bool = True
    bed_soak: int = 120
    bed_power: str = "dc"
    bed_watts: str = ""
    hotend_watts: str = ""
    psu_voltage: str = "24"
    mains: dict[str, Any] | None = None
    enclosed: bool = False
    chamber_temp: str = ""
    xy_motor_mount: str = "chamber"
    bed_thermistor: dict[str, Any] | None = None
    xy_pulley: str = ""
    filament: str = "1.75"
    hv_roles: list[str] | None = None
    probe: dict[str, Any] | None = None
    probe_pin: str | None = None
    probe_control_pin: str | None = None
    # True when the probe (and BLTouch control) wire to the toolhead MCU.
    probe_on_toolhead: bool = False
    probe_x_offset: str = "0"
    probe_y_offset: str = "25.0"
    xy_homing: str = "endstop"
    z_homing: str = "probe"
    xy_diag_x: str = "REPLACE_WITH_X_DIAG_PIN"
    xy_diag_y: str = "REPLACE_WITH_Y_DIAG_PIN"
    z_endstop_x: str = ""
    z_endstop_y: str = ""
    frame_outer_x: str = ""
    frame_outer_y: str = ""
    frame_outer_z: str = ""
    frame_inner_x: str = ""
    frame_inner_y: str = ""
    frame_inner_z: str = ""
    frame_rail_x: str = ""
    frame_rail_y: str = ""
    frame_gantry_x: str = ""
    frame_gantry_y: str = ""
    frame_toolhead_width: str = ""
    frame_toolhead_depth: str = ""
    frame_toolhead_clearances: list[str] | None = None
    frame_chamber_items: list[str] | None = None
    frame_extrusion_width: str = ""
    frame_margin: str = ""
    frame_fit: dict[str, Any] | None = None
    z_motor_count: int | None = None
    xy_drive: str = "ab"
    geometry_overrides: dict[str, list[str]] | None = None
    defaults_overrides: dict[str, str] | None = None
    # Nested groups mirroring the flat fields above. Populated by
    # Catalog.resolve alongside the flat fields; the flat fields remain the
    # source of truth for render/validate consumers during the transition.
    power: PowerSettings | None = None
    frame: FrameMeasurements | None = None
    motion: MotionRatings | None = None
    probe_settings: ProbeSettings | None = None
    homing: HomingSettings | None = None

    @property
    def defaults(self) -> dict[str, Any]:
        values = dict(self.printer["defaults"])
        if self.defaults_overrides:
            values.update(self.defaults_overrides)
        return values

    @property
    def z_motors(self) -> int:
        return int(self.z_motor_count or self.printer["z_motors"])

    @property
    def wiring(self) -> str:
        """How the toolhead is connected: `direct`, `can` or `usb`."""

        if not self.toolhead:
            return "direct"
        return self.connection or "usb"

    @property
    def z_switch_xy(self) -> tuple[str, str] | None:
        """Measured X,Y of the physical Z endstop, when both were supplied."""
        if self.z_endstop_x and self.z_endstop_y:
            return (self.z_endstop_x, self.z_endstop_y)
        return None

    @property
    def name(self) -> str:
        return (
            f"{self.printer['name']} {self.revision['label']} "
            f"{self.bed}mm on {self.board['name']} ({self.variant['label']})"
        )

    @property
    def slug(self) -> str:
        parts = [
            self.printer["id"],
            self.revision["id"],
            f"{self.bed}mm",
            self.board["id"],
            self.variant["id"],
            self.firmware["id"],
        ]
        if self.xy_drive != "ab":
            parts.append(self.xy_drive)
        if self.toolhead:
            parts.extend([self.toolhead["id"], self.connection])
            if self.toolhead_variant and self.toolhead_variant["id"] != "default":
                parts.append(self.toolhead_variant["id"])
        if self.design:
            parts.append(self.design["id"])
        if self.custom_bed or self.build_overridden:
            parts.extend([f"x{self.build_x}", f"y{self.build_y}", f"z{self.build_z}"])
        return "-".join(str(p) for p in parts)


@dataclass(frozen=True)
class PowerSettings:
    bed_power: str = "dc"
    bed_watts: str = ""
    hotend_watts: str = ""
    psu_voltage: str = "24"
    mains: dict[str, Any] | None = None
    enclosed: bool = False
    chamber_temp: str = ""
    xy_motor_mount: str = "chamber"
    bed_thermistor: dict[str, Any] | None = None


@dataclass(frozen=True)
class FrameMeasurements:
    outer_x: str = ""
    outer_y: str = ""
    outer_z: str = ""
    inner_x: str = ""
    inner_y: str = ""
    inner_z: str = ""
    rail_x: str = ""
    rail_y: str = ""
    gantry_x: str = ""
    gantry_y: str = ""
    toolhead_width: str = ""
    toolhead_depth: str = ""
    toolhead_clearances: list[str] | None = None
    chamber_items: list[str] | None = None
    extrusion_width: str = ""
    margin: str = ""
    fit: dict[str, Any] | None = None


@dataclass(frozen=True)
class MotionRatings:
    motors: dict[str, dict[str, Any]] | None = None
    ratings: dict[str, str] | None = None


@dataclass(frozen=True)
class ProbeSettings:
    probe: dict[str, Any] | None = None
    pin: str | None = None
    control_pin: str | None = None
    on_toolhead: bool = False
    x_offset: str = "0"
    y_offset: str = "25.0"


@dataclass(frozen=True)
class HomingSettings:
    xy: str = "endstop"
    z: str = "probe"
    diag_x: str = "REPLACE_WITH_X_DIAG_PIN"
    diag_y: str = "REPLACE_WITH_Y_DIAG_PIN"
    endstop_x: str = ""
    endstop_y: str = ""
def index_by_id(items: list[dict[str, Any]], kind: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in items:
        key = item.get("id")
        if not key:
            raise ConfigError(f"{kind} entry without an id")
        if key in result:
            raise ConfigError(f"duplicate {kind} id: {key}")
        result[key] = item
    return result


def awd_needs_toolhead(board: dict) -> bool:
    """True when AWD's second X and Y motors take the extruder's socket.

    An eight-driver board has no spare socket once X, Y and the printer's Z
    motors are wired, so ``x1`` and ``y1`` reuse the E sockets and the extruder
    has to run on a toolhead board instead.
    """
    pins = board["pins"]
    e_step = (pins.get("e") or {}).get("step_pin")
    return bool(e_step) and any(
        (pins.get(role) or {}).get("step_pin") == e_step for role in ("x1", "y1")
    )


class Catalog:
    def __init__(self) -> None:
        self.printers = index_by_id(_load("printers.json")["printers"], "printer")
        self.boards = index_by_id(_load("boards.json")["boards"], "board")
        self.toolheads = index_by_id(_load("toolheads.json")["toolheads"], "toolhead")
        self.designs = index_by_id(
            _load("toolhead_designs.json")["designs"], "toolhead design"
        )
        self.components = _load("toolhead_components.json")
        self.motion_motors = index_by_id(
            _load("motion_motors.json")["motors"], "motion motor"
        )
        self.probes = index_by_id(_load("probes.json")["probes"], "probe")
        self.can_adapters = index_by_id(
            _load("can_adapters.json")["adapters"], "CAN adapter"
        )
        self.mains = index_by_id(_load("mains.json")["mains"], "mains supply")
        # Imported catalog data: prebuilt machines with their stock boards and pin
        # maps. Nothing generates from it yet, so it is listed, never resolved.
        self.machines = index_by_id(_load("machines.json")["machines"], "machine")
        thermistor_data = _load("thermistors.json")["thermistors"]
        self.thermistors = index_by_id(thermistor_data, "thermistor")
        self.thermistors_by_sensor = {
            str(item["sensor_type"]): item for item in thermistor_data
        }

    def printer_options(self) -> list[str]:
        return list(self.printers)

    def revision_options(self, printer_id: str) -> list[str]:
        return [r["id"] for r in self.printers[printer_id]["revisions"]]

    def bed_options(self, printer_id: str) -> list[str]:
        return list(self.printers[printer_id]["sizes"])

    def board_options(self) -> list[str]:
        return list(self.boards)

    def variant_options(self, board_id: str) -> list[str]:
        return [v["id"] for v in self.boards[board_id]["variants"]]

    def firmware_options(self, board_id: str) -> list[str]:
        return [f["id"] for f in self.boards[board_id]["firmware_options"]]

    def toolhead_options(self) -> list[str]:
        return list(self.toolheads)

    def toolhead_variant_options(self, toolhead_id: str) -> list[str]:
        variants = self.toolheads[toolhead_id].get("variants")
        return [v["id"] for v in variants] if variants else ["default"]

    def connection_options(self, toolhead_id: str) -> list[str]:
        return list(self.toolheads[toolhead_id]["connections"])

    def design_options(self) -> list[str]:
        return list(self.designs)

    def component_options(self, kind: str) -> list[str]:
        return [item["id"] for item in self.components[kind]]

    def motion_motor_options(self) -> list[str]:
        return list(self.motion_motors)

    def probe_options(self) -> list[str]:
        return list(self.probes)

    def can_adapter_options(self) -> list[str]:
        return list(self.can_adapters)

    def machine_options(self) -> list[str]:
        return list(self.machines)

    def resolve(
        self,
        printer_id: str,
        revision_id: str | None,
        bed: str | int,
        board_id: str,
        variant_id: str | None,
        firmware_id: str | None,
        toolhead_id: str | None = None,
        toolhead_variant_id: str | None = None,
        connection: str | None = None,
        can_adapter_id: str | None = None,
        toolhead_design_id: str | None = None,
        extruder_id: str | None = None,
        hotend_id: str | None = None,
        motor_id: str | None = None,
        fans_id: str | None = None,
        hotend_fan_id: str | None = None,
        rgb_id: str | None = None,
        build_x: str | int | None = None,
        build_y: str | int | None = None,
        build_z: str | int | None = None,
        starters: bool = True,
        probe_id: str | None = None,
        probe_pin: str | None = None,
        probe_control_pin: str | None = None,
        probe_x_offset: str | None = None,
        probe_y_offset: str | None = None,
        xy_homing: str = "endstop",
        z_homing: str = "probe",
        xy_diag_x: str | None = None,
        xy_diag_y: str | None = None,
        z_endstop_x: str | None = None,
        z_endstop_y: str | None = None,
        bed_soak: str | None = None,
        z_motors: int | None = None,
        xy_drive: str | None = None,
        gantry_corners: str | None = None,
        z_positions: str | None = None,
        level_points: str | None = None,
        z_rotation_distance: str | None = None,
        z_gear_ratio: str | None = None,
        max_velocity: str | None = None,
        max_accel: str | None = None,
        max_z_velocity: str | None = None,
        max_z_accel: str | None = None,
        square_corner_velocity: str | None = None,
        motor_x: str | None = None,
        motor_y: str | None = None,
        motor_z: str | None = None,
        rated_x: str | None = None,
        rated_y: str | None = None,
        rated_z: str | None = None,
        bed_power: str | None = None,
        bed_watts: str | None = None,
        hotend_watts: str | None = None,
        psu_voltage: str | None = None,
        mains: str | None = None,
        enclosed: bool = False,
        bed_thermistor: str | None = None,
        xy_pulley: str | None = None,
        filament: str | None = None,
        chamber_temp: str | None = None,
        xy_motor_mount: str | None = None,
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
        frame_extrusion_width: str | None = None,
        frame_margin: str | None = None,
    ) -> Selection:
        bed = str(bed)
        if printer_id not in self.printers:
            raise ConfigError(
                f"unknown printer {printer_id!r}; choose from {', '.join(self.printer_options())}",
                reason="unknown-printer",
                field="printer",
                details={"printer": printer_id},
            )
        printer = self.printers[printer_id]

        drive_options = [entry["id"] for entry in printer.get("xy_drives", [{"id": "ab"}])]
        resolved_drive = (xy_drive or drive_options[0]).strip().lower()
        if resolved_drive not in drive_options:
            offered = ", ".join(option.upper() for option in drive_options)
            raise ConfigError(
                f"{printer['name']} offers {offered} XY drive, not "
                f"{resolved_drive.upper()}",
                reason="xy-drive",
                field="printer",
                details={
                    "printer": printer_id,
                    "drive": resolved_drive,
                    "allowed": drive_options,
                },
            )

        revisions = index_by_id(printer["revisions"], "revision")
        revision_id = revision_id or printer["revisions"][0]["id"]
        if revision_id not in revisions:
            raise ConfigError(
                f"unknown revision {revision_id!r} for {printer_id}; "
                f"choose from {', '.join(revisions)}",
                reason="unknown-revision",
                field="printer",
                details={"printer": printer_id, "revision": revision_id},
            )
        revision = revisions[revision_id]

        build_warnings: list[str] = []
        requested_z = int(printer["z_motors"]) if z_motors is None else int(z_motors)
        z_options = printer.get("z_motor_options", [int(printer["z_motors"])])
        if requested_z not in z_options:
            listed = str(z_options)[1:-1]
            raise ConfigError(
                f"{printer['name']} supports {listed} Z motors, not {requested_z}",
                reason="z-motor-option",
                field="printer",
                details={
                    "printer": printer_id,
                    "requested": requested_z,
                    "allowed": z_options,
                },
            )
        custom_bed = bed not in printer["sizes"]
        if custom_bed:
            bed_value = _number(bed, "bed size", positive=True)
            nearest = min(
                printer["sizes"], key=lambda key: abs(float(key) - bed_value)
            )
            geometry = deepcopy(printer["sizes"][nearest])
            geometry["x_max"] = str(bed_value)
            geometry["y_max"] = str(bed_value)
            geometry["xy_max"] = str(bed_value)
            if printer.get("derive_geometry"):
                geometry["z_max"] = f"{bed_value:g}"
            geometry["park"] = [
                f"{bed_value / 2:g}",
                f"{max(1, bed_value - 5):g}",
            ]
            build_warnings.append(
                f"Custom bed {bed}mm: leveling geometry is derived from the build "
                "dimensions. Measure the gantry corners and Z positions before relying "
                "on it."
            )
        else:
            geometry = deepcopy(printer["sizes"][bed])

        xy_overridden = build_x is not None or build_y is not None
        build_overridden = xy_overridden or build_z is not None
        if build_x is not None:
            _number(build_x, "build X", positive=True)
            geometry["x_max"] = str(build_x)
        if build_y is not None:
            _number(build_y, "build Y", positive=True)
            geometry["y_max"] = str(build_y)
        if build_z is not None:
            _number(build_z, "build Z", positive=True)
            geometry["z_max"] = str(build_z)
        if build_overridden:
            geometry["xy_max"] = geometry["x_max"]
            geometry["park"] = [
                f"{float(geometry['x_max']) / 2:g}",
                f"{float(geometry['y_max']) - 5:g}",
            ]
        if (
            custom_bed
            or xy_overridden
            or build_z is not None
            or printer.get("derive_geometry")
        ):
            geometry = derive_geometry(
                printer["leveling"],
                float(geometry["x_max"]),
                float(geometry["y_max"]),
                float(geometry["z_max"]),
                probe_x=float(bed),
                probe_y=float(bed),
            )
        if xy_overridden and not custom_bed:
            build_warnings.append(
                "QGL/Z-tilt corners, points and Z positions were derived from the "
                "custom build dimensions; measure them on the frame before leveling."
            )
        elif printer.get("derive_geometry") and not custom_bed:
            build_warnings.append(
                "Leveling geometry is derived from the build dimensions, not a "
                "preset table; measure it on the frame before leveling."
            )

        build_x = geometry["x_max"]
        build_y = geometry["y_max"]
        build_z = geometry["z_max"]

        if requested_z != int(printer["z_motors"]):
            geometry = deepcopy(geometry)
            positions = geometry.get("z_positions") or []
            points = geometry.get("points") or []
            mid_y = float(geometry["y_max"]) / 2
            if positions and points:
                # The two motors sit centre-left and centre-right: same X as the outer
                # screws, both at the middle of the bed in Y.
                left_x = positions[0].split(",")[0].strip()
                right_x = positions[-1].split(",")[0].strip()
                geometry["z_positions"] = [f"{left_x},{mid_y:g}", f"{right_x},{mid_y:g}"]
                left_point = points[0].split(",")[0].strip()
                right_point = points[-1].split(",")[0].strip()
                geometry["points"] = [f"{left_point},{mid_y:g}", f"{right_point},{mid_y:g}"]
            if requested_z == 4 and len(positions) >= 2 and len(points) >= 2:
                # Four corner screws: outer X of the 3-screw table, front and back Y.
                left_x = positions[0].split(",")[0].strip()
                right_x = positions[-1].split(",")[0].strip()
                ys = [float(entry.split(",")[1]) for entry in positions[:2]]
                xs = [float(entry.split(",")[0]) for entry in points]
                probe_ys = [float(entry.split(",")[1]) for entry in points]
                front_y, back_y = min(ys), max(ys)
                front_probe, back_probe = min(probe_ys), max(probe_ys)
                left_probe, right_probe = min(xs), max(xs)
                geometry["z_positions"] = [
                    f"{left_x},{front_y:g}", f"{right_x},{front_y:g}",
                    f"{left_x},{back_y:g}", f"{right_x},{back_y:g}",
                ]
                geometry["points"] = [
                    f"{left_probe:g},{front_probe:g}", f"{right_probe:g},{front_probe:g}",
                    f"{left_probe:g},{back_probe:g}", f"{right_probe:g},{back_probe:g}",
                ]
                build_warnings.append(
                    "4 Z motors are placed at the four corners, derived from the 3-screw "
                    "table: the Z positions and the four probe points need checking "
                    "against your bed before printing."
                )
            elif requested_z == 2:
                build_warnings.append(
                    "2 Z motors sit centre-left and centre-right: the config drives 2 Z "
                    "steppers, probes at mid-depth, then meshes the bed. "
                    "Z_TILT_ADJUST corrects left/right tilt only, so tram front/back by "
                    "hand and verify the screw and probe positions for your bed."
                )

        geometry_overrides: dict[str, list[str]] = {}
        try:
            if gantry_corners:
                if printer["leveling"] != "quad_gantry_level":
                    raise ConfigError("--gantry-corners is only used with QGL printers")
                pairs = parse_pairs(gantry_corners, "--gantry-corners")
                if len(pairs) != 2:
                    raise ConfigError("--gantry-corners needs exactly two X,Y pairs")
                geometry["gantry_corners"] = pairs
                geometry_overrides["gantry_corners"] = pairs
            if z_positions:
                if printer["leveling"] != "z_tilt":
                    raise ConfigError("--z-positions is only used with Z-tilt printers")
                pairs = parse_pairs(z_positions, "--z-positions")
                if len(pairs) != requested_z:
                    raise ConfigError(
                        f"--z-positions needs {requested_z} X,Y pairs for "
                        f"{requested_z} Z motors"
                    )
                geometry["z_positions"] = pairs
                geometry_overrides["z_positions"] = pairs
            if level_points:
                pairs = parse_pairs(level_points, "--level-points")
                expected = 4 if printer["leveling"] == "quad_gantry_level" else requested_z
                if len(pairs) != expected:
                    raise ConfigError(
                        f"--level-points needs {expected} X,Y pairs for this printer"
                    )
                geometry["points"] = pairs
                geometry_overrides["points"] = pairs
        except ValueError as exc:
            raise ConfigError(str(exc)) from exc

        defaults_overrides: dict[str, str] = {}
        if z_rotation_distance is not None:
            defaults_overrides["z_rotation_distance"] = _number_text(
                z_rotation_distance, "--z-rotation-distance", positive=True
            )
        if z_gear_ratio is not None:
            defaults_overrides["z_gear_ratio"] = _gear_ratio(z_gear_ratio)
        for key, value, label in (
            ("max_velocity", max_velocity, "--max-velocity"),
            ("max_accel", max_accel, "--max-accel"),
            ("max_z_velocity", max_z_velocity, "--max-z-velocity"),
            ("max_z_accel", max_z_accel, "--max-z-accel"),
        ):
            if value is not None:
                defaults_overrides[key] = _number_text(value, label, positive=True)
        if square_corner_velocity is not None:
            corner = _number(square_corner_velocity, "--square-corner-velocity")
            if corner < 0:
                raise ConfigError("--square-corner-velocity cannot be negative")
            defaults_overrides["square_corner_velocity"] = f"{corner:g}"

        resolved_pulley = str(xy_pulley or "").strip().lower().rstrip("t").strip()
        if resolved_pulley not in ("", "16", "20"):
            raise ConfigError(
                "--xy-pulley must be 16 or 20 teeth",
                reason="xy-pulley",
                field="xy_pulley",
                details={"xy_pulley": str(xy_pulley)},
            )
        if resolved_pulley:
            # 2 mm pitch GT2 belt: one pulley turn moves teeth x 2 mm.
            defaults_overrides["xy_rotation_distance"] = f"{int(resolved_pulley) * 2}"

        resolved_filament = (
            str(filament or "1.75").strip().lower().replace("mm", "").strip()
        )
        resolved_chamber_temp = ""
        if chamber_temp is not None and str(chamber_temp).strip() != "":
            if not enclosed:
                raise ConfigError(
                    "--chamber-temp requires --enclosed",
                    reason="chamber-temp",
                    field="enclosed",
                )
            chamber_c = _number(chamber_temp, "chamber temperature")
            if not MIN_CHAMBER_TEMP <= chamber_c <= MAX_CHAMBER_TEMP:
                raise ConfigError(
                    f"chamber temperature must be between {MIN_CHAMBER_TEMP:g} "
                    f"and {MAX_CHAMBER_TEMP:g} °C",
                    reason="chamber-temp",
                    field="enclosed",
                    details={"chamber_temp": str(chamber_temp)},
                )
            resolved_chamber_temp = f"{chamber_c:g}"

        resolved_motor_mount = str(xy_motor_mount or "chamber").strip().lower()
        if resolved_motor_mount not in ("chamber", "outside"):
            raise ConfigError(
                "--xy-motor-mount must be chamber or outside",
                reason="xy-motor-mount",
                field="enclosed",
                details={"xy_motor_mount": str(xy_motor_mount)},
            )
        if resolved_motor_mount == "outside" and not enclosed:
            raise ConfigError(
                "--xy-motor-mount outside requires --enclosed",
                reason="xy-motor-mount",
                field="enclosed",
            )

        if resolved_filament not in ("1.75", "2.85"):
            raise ConfigError(
                "--filament must be 1.75 or 2.85 mm",
                reason="filament",
                field="filament",
                details={"filament": str(filament)},
            )

        resolved_thermistor: dict[str, Any] | None = None
        if bed_thermistor not in (None, ""):
            thermistor_id = str(bed_thermistor).strip().lower()
            if thermistor_id not in self.thermistors:
                raise ConfigError(
                    f"unknown bed thermistor {thermistor_id!r}; choose from "
                    f"{', '.join(self.thermistors)}",
                    reason="bed-thermistor",
                    field="bed_thermistor",
                    details={"bed_thermistor": thermistor_id},
                )
            resolved_thermistor = self.thermistors[thermistor_id]

        compat_warnings: list[str] = []
        bed_limit = thermistor_limit_c(resolved_thermistor)
        if bed_limit is not None and bed_limit < 120:
            compat_warnings.append(
                f"The {resolved_thermistor['label']} bed thermistor is limited to "
                f"{bed_limit:g} °C, but [heater_bed] sets max_temp: 120; fit a sensor "
                "rated for the bed temperature."
            )
        bed_number = float(bed)
        for axis, value in (("X", build_x), ("Y", build_y)):
            travel = float(value)
            if travel > bed_number + 1:
                compat_warnings.append(
                    f"Build {axis} ({value} mm) exceeds the bed size ({bed} mm); "
                    "verify frame clearance and homing positions."
                )
            elif travel < bed_number - 1:
                compat_warnings.append(
                    f"Bed ({bed} mm) is larger than build {axis} ({value} mm); "
                    "confirm the usable print area."
                )

        # Frame fit is a measured planning check, never a generated frame
        # design: every dimension comes from the builder and the report only
        # compares clearances and cut lengths with the selected build.
        resolved_frame = {
            "outer_x": _optional_text(frame_outer_x, "frame outer X"),
            "outer_y": _optional_text(frame_outer_y, "frame outer Y"),
            "outer_z": _optional_text(frame_outer_z, "frame outer Z"),
            "inner_x": _optional_text(frame_inner_x, "frame inner X"),
            "inner_y": _optional_text(frame_inner_y, "frame inner Y"),
            "inner_z": _optional_text(frame_inner_z, "frame inner Z"),
            "rail_x": _optional_text(frame_rail_x, "rail travel X"),
            "rail_y": _optional_text(frame_rail_y, "rail travel Y"),
            "gantry_x": _optional_text(frame_gantry_x, "X gantry length"),
            "gantry_y": _optional_text(frame_gantry_y, "Y gantry length"),
            "toolhead_width": _optional_text(frame_toolhead_width, "toolhead width"),
            "toolhead_depth": _optional_text(frame_toolhead_depth, "toolhead depth"),
            "extrusion_width": _optional_text(
                frame_extrusion_width, "extrusion width"
            ),
            "margin": _optional_text(frame_margin, "frame margin", positive=False),
        }
        toolhead_clearances: list[ToolheadClearance] = []
        for entry in frame_toolhead_clearances or []:
            if str(entry).strip():
                try:
                    toolhead_clearances.append(ToolheadClearance.parse(str(entry)))
                except ValueError as exc:
                    raise ConfigError(
                        str(exc), reason="frame-fit", field="frame"
                    ) from exc
        chamber_items: list[ChamberItem] = []
        for entry in frame_chamber_items or []:
            if str(entry).strip():
                try:
                    chamber_items.append(ChamberItem.parse(str(entry)))
                except ValueError as exc:
                    raise ConfigError(
                        str(exc), reason="frame-fit", field="frame"
                    ) from exc
        if toolhead_clearances and (
            resolved_frame["toolhead_width"] or resolved_frame["toolhead_depth"]
        ):
            raise ConfigError(
                "use either per-toolhead clearance or toolhead width/depth, not both",
                reason="frame-fit",
                field="frame",
            )
        try:
            fit = frame_fit(
                bed_x=bed_number,
                bed_y=bed_number,
                build_x=float(build_x),
                build_y=float(build_y),
                outer_x=(
                    float(resolved_frame["outer_x"])
                    if resolved_frame["outer_x"]
                    else None
                ),
                outer_y=(
                    float(resolved_frame["outer_y"])
                    if resolved_frame["outer_y"]
                    else None
                ),
                outer_z=(
                    float(resolved_frame["outer_z"])
                    if resolved_frame["outer_z"]
                    else None
                ),
                inner_x=(
                    float(resolved_frame["inner_x"])
                    if resolved_frame["inner_x"]
                    else None
                ),
                inner_y=(
                    float(resolved_frame["inner_y"])
                    if resolved_frame["inner_y"]
                    else None
                ),
                inner_z=(
                    float(resolved_frame["inner_z"])
                    if resolved_frame["inner_z"]
                    else None
                ),
                rail_travel_x=(
                    float(resolved_frame["rail_x"])
                    if resolved_frame["rail_x"]
                    else None
                ),
                rail_travel_y=(
                    float(resolved_frame["rail_y"])
                    if resolved_frame["rail_y"]
                    else None
                ),
                gantry_x=(
                    float(resolved_frame["gantry_x"])
                    if resolved_frame["gantry_x"]
                    else None
                ),
                gantry_y=(
                    float(resolved_frame["gantry_y"])
                    if resolved_frame["gantry_y"]
                    else None
                ),
                toolhead_width=(
                    float(resolved_frame["toolhead_width"])
                    if resolved_frame["toolhead_width"]
                    else None
                ),
                toolhead_depth=(
                    float(resolved_frame["toolhead_depth"])
                    if resolved_frame["toolhead_depth"]
                    else None
                ),
                toolheads=toolhead_clearances,
                chamber_items=chamber_items,
                extrusion_width=(
                    float(resolved_frame["extrusion_width"])
                    if resolved_frame["extrusion_width"]
                    else None
                ),
                margin=(
                    float(resolved_frame["margin"])
                    if resolved_frame["margin"]
                    else 0.0
                ),
            )
        except ValueError as exc:
            raise ConfigError(str(exc), reason="frame-fit", field="frame") from exc
        if fit is not None:
            compat_warnings.extend(fit.warnings)

        if board_id not in self.boards:
            raise ConfigError(
                f"unknown board {board_id!r}; choose from {', '.join(self.board_options())}",
                reason="unknown-board",
                field="board",
                details={"board": board_id},
            )
        board = self.boards[board_id]

        variants = index_by_id(board["variants"], "variant")
        variant_id = variant_id or board["variants"][0]["id"]
        if variant_id not in variants:
            raise ConfigError(
                f"unknown variant {variant_id!r} for {board_id}; "
                f"choose from {', '.join(variants)}",
                reason="board-variant",
                field="board",
                details={"board": board_id, "variant": variant_id},
            )
        variant = variants[variant_id]

        firmwares = index_by_id(board["firmware_options"], "firmware option")
        firmware_id = firmware_id or variant.get("firmware")
        if firmware_id not in firmwares:
            raise ConfigError(
                f"unknown firmware option {firmware_id!r} for {board_id}; "
                f"choose from {', '.join(firmwares)}",
                reason="firmware-option",
                field="board",
                details={"board": board_id, "firmware": firmware_id},
            )
        firmware = firmwares[firmware_id]

        toolhead = None
        toolhead_variant = None
        toolhead_driver = None
        toolhead_pins = None
        if toolhead_id:
            if toolhead_id not in self.toolheads:
                raise ConfigError(
                    f"unknown toolhead {toolhead_id!r}; "
                    f"choose from {', '.join(self.toolhead_options())}",
                    reason="unknown-toolhead",
                    field="toolhead",
                    details={"toolhead": toolhead_id},
                )
            toolhead = self.toolheads[toolhead_id]

            variants = index_by_id(
                toolhead.get("variants", [{"id": "default", "label": "Default"}]),
                "toolhead variant",
            )
            toolhead_variant_id = toolhead_variant_id or next(iter(variants))
            if toolhead_variant_id not in variants:
                raise ConfigError(
                    f"unknown toolhead variant {toolhead_variant_id!r} for {toolhead_id}; "
                    f"choose from {', '.join(variants)}",
                    reason="toolhead-variant",
                    field="toolhead",
                    details={"toolhead": toolhead_id, "variant": toolhead_variant_id},
                )
            toolhead_variant = variants[toolhead_variant_id]

            connection = connection or toolhead["connections"][0]
            if connection not in toolhead["connections"]:
                raise ConfigError(
                    f"connection {connection!r} is not supported by {toolhead_id}; "
                    f"choose from {', '.join(toolhead['connections'])}",
                    reason="toolhead-connection",
                    field="toolhead",
                    details={
                        "toolhead": toolhead_id,
                        "connection": connection,
                        "allowed": list(toolhead["connections"]),
                    },
                )

            override = toolhead_variant.get("override")
            if override is None:
                override = {
                    key: toolhead_variant[key]
                    for key in ("pins", "driver")
                    if key in toolhead_variant
                }
            toolhead_pins = deep_merge(toolhead["pins"], override.get("pins", {}))
            toolhead_driver = deep_merge(toolhead["driver"], override.get("driver", {}))
        elif connection and connection != "auto":
            raise ConfigError(
                "--connection requires --toolhead",
                reason="connection-without-toolhead",
                field="toolhead",
            )

        can_adapter = None
        if can_adapter_id:
            if can_adapter_id not in self.can_adapters:
                raise ConfigError(
                    f"unknown CAN adapter {can_adapter_id!r}; "
                    f"choose from {', '.join(self.can_adapter_options())}",
                    reason="can-adapter",
                    field="toolhead",
                    details={"adapter": can_adapter_id},
                )
            can_adapter = self.can_adapters[can_adapter_id]
            if connection != "can":
                raise ConfigError(
                    "--can-adapter requires a CAN toolhead (--toolhead with --connection can)",
                    reason="can-adapter-connection",
                    field="toolhead",
                )
            if board["can"]["native"] is True:
                compat_warnings.append(
                    f"{board['name']} has a native CAN bus; the "
                    f"{can_adapter['name']} adapter is not required."
                )
        elif connection == "can" and board["can"]["native"] is False:
            compat_warnings.append(
                f"{board['name']} has no native CAN bus; add a USB-to-CAN adapter "
                "(--can-adapter) between the host and the toolhead."
            )

        pins = deep_merge(board["pins"], variant.get("override", {}).get("pins", {}))
        driver = deep_merge(board["driver"], variant.get("override", {}).get("driver", {}))
        # A version can record its own supply facts (the Spider 1.x has no 60 V
        # socket), so the 48 V checks and the wiring plan follow the variant.
        variant_supply = variant.get("override", {}).get("supply")
        if variant_supply:
            board = dict(board)
            board["supply"] = deep_merge(board.get("supply") or {}, variant_supply)

        design = None
        if toolhead_design_id:
            if toolhead_design_id not in self.designs:
                raise ConfigError(
                    f"unknown toolhead design {toolhead_design_id!r}; "
                    f"choose from {', '.join(self.design_options())}",
                    reason="unknown-design",
                    field="design",
                    details={"design": toolhead_design_id},
                )
            design = self.designs[toolhead_design_id]

        component_values: dict[str, Any] = {}
        if design or any(
            value is not None
            for value in (extruder_id, hotend_id, motor_id, fans_id, hotend_fan_id, rgb_id)
        ):
            typical = (design or {}).get("typical_fans", "")
            fan_default = next(
                (value for key, value in {
                    "dual 4010": "dual_4010",
                    "dual 5015": "dual_5015",
                    "single 4010": "single_4010",
                    "single 5015": "single_5015",
                    "dual 3628": "dual_3628",
                    "cpap": "cpap",
                }.items() if key in typical.lower()),
                "dual_5015",
            )
            defaults = {
                "extruders": extruder_id
                or ((design or {}).get("extruder_options") or ["clockwork2"])[0],
                "hotends": hotend_id
                or ((design or {}).get("hotend_options") or ["dragon_hf"])[0],
                "motors": motor_id or "nema14_pancake_20",
                "fans": fans_id or fan_default,
                "rgb": rgb_id or ("sb_3" if ((design or {}).get("typical_rgb_count") or 3) else "none"),
            }
            design_hotend_fan = (design or {}).get("hotend_fan")
            if hotend_fan_id or design_hotend_fan:
                defaults["hotend_fans"] = hotend_fan_id or design_hotend_fan
            for kind, key in defaults.items():
                index = index_by_id(self.components[kind], kind)
                if key not in index:
                    raise ConfigError(
                        f"unknown {kind[:-1]} {key!r}; choose from {', '.join(index)}",
                        reason="unknown-component",
                        field="design",
                        details={"kind": kind, "id": key},
                    )
                component_values[kind] = index[key]

            if design:
                for kind, plural in (("extruders", "extruder"), ("hotends", "hotend")):
                    item = component_values.get(kind)
                    supported = design.get(f"{plural}_options", [])
                    if item and supported and item["id"] not in supported:
                        compat_warnings.append(
                            f"{design['name']} does not list {item['name']} among its "
                            f"supported {plural}s; verify mounting and clearance."
                        )
                selected_fans = component_values.get("fans")
                if selected_fans and selected_fans["id"] != fan_default:
                    compat_warnings.append(
                        f"Fan setup {selected_fans['name']} differs from the design's typical "
                        f"{fan_default.replace('_', ' ')} configuration; verify ducts and wiring."
                    )
                selected_hotend_fan = component_values.get("hotend_fans")
                design_hotend_fan = (design or {}).get("hotend_fan")
                if (
                    selected_hotend_fan
                    and design_hotend_fan
                    and selected_hotend_fan["id"] != design_hotend_fan
                ):
                    compat_warnings.append(
                        f"Hotend fan {selected_hotend_fan['name']} differs from the "
                        f"{design['name']} design's typical hotend fan; verify the "
                        "shroud and mounting."
                    )
                if toolhead:
                    compat_warnings.append(
                        f"Physical fit of {toolhead['name']} on {design['name']} is not "
                        "verified; check carriage and board mounting."
                    )

        # A hotend is only usable to the lower of its own rating and the sensor
        # fitted to it: a 350 °C hotend with a 300 °C thermistor is a 300 °C
        # hotend in printer.cfg. Keep the catalog rating and clamp the copy the
        # renderer reads, so the form and docs still show what the part supports.
        hotend_cfg = component_values.get("hotends")
        if hotend_cfg:
            sensor = self.thermistors_by_sensor.get(
                str(hotend_cfg.get("thermistor") or "")
            )
            limit = thermistor_limit_c(sensor)
            hotend_c = _celsius(hotend_cfg.get("max_temp"))
            if limit is not None and hotend_c is not None and hotend_c > limit:
                adjusted = dict(hotend_cfg)
                adjusted["max_temp"] = f"{limit:g}"
                component_values["hotends"] = adjusted
                compat_warnings.append(
                    f"{hotend_cfg['name']} is rated to {hotend_c:g} °C, but its "
                    f"{sensor['sensor_type']} thermistor is limited to {limit:g} °C; "
                    f"printer.cfg sets max_temp to {limit:g} °C. Fit a higher-temperature "
                    "sensor (PT1000 or thermocouple) to use the full hotend rating."
                )

        if xy_homing not in ("endstop", "sensorless"):
            raise ConfigError(
                "xy_homing must be 'endstop' or 'sensorless'",
                reason="homing",
                field="probe",
                details={"xy_homing": xy_homing},
            )
        if z_homing not in ("endstop", "probe"):
            raise ConfigError(
                "z_homing must be 'endstop' or 'probe'",
                reason="homing",
                field="probe",
                details={"z_homing": z_homing},
            )
        if probe_id and probe_id not in self.probes:
            raise ConfigError(
                f"unknown probe {probe_id!r}; choose from {', '.join(self.probe_options())}",
                reason="unknown-probe",
                field="probe",
                details={"probe": probe_id},
            )
        probe = self.probes[probe_id or "inductive"]
        if probe["id"] in ("none", "sensorless"):
            z_homing = "endstop"
            compat_warnings.append(
                "No Z probe is fitted; Z homing uses the board's physical endstop."
            )

        if bool(z_endstop_x) != bool(z_endstop_y):
            raise ConfigError(
                "--z-endstop-x and --z-endstop-y must be given together (the switch XY)"
            )
        resolved_z_x = resolved_z_y = ""
        if z_endstop_x and z_endstop_y:
            switch_x = _number(z_endstop_x, "Z switch X")
            switch_y = _number(z_endstop_y, "Z switch Y")
            if z_homing == "endstop":
                resolved_z_x = f"{switch_x:g}"
                resolved_z_y = f"{switch_y:g}"
            else:
                compat_warnings.append(
                    "Z switch coordinates are ignored because Z homes on the probe; "
                    "use them with --z-homing endstop."
                )

        resolved_soak = 120
        if bed_soak is not None and str(bed_soak).strip() != "":
            try:
                soak = int(str(bed_soak).strip())
            except ValueError as exc:
                raise ConfigError(
                    "--bed-soak must be a whole number of seconds"
                ) from exc
            if soak < 0:
                raise ConfigError("--bed-soak must be zero or more seconds")
            resolved_soak = soak

        supply = board.get("supply") or {}
        resolved_psu_voltage = str(psu_voltage or "24").strip().lower().rstrip("v")
        if resolved_psu_voltage not in ("24", "48"):
            raise ConfigError(
                "--psu-voltage must be 24 or 48",
                reason="psu-voltage",
                field="board",
            )
        if resolved_psu_voltage == "48" and not supply.get("driver_hv"):
            raise ConfigError(
                f"{board['name']} has no recorded 48 V driver input; use 24 V or a "
                "mainboard with an HV driver supply",
                reason="psu-voltage",
                field="board",
                details={"board": board_id},
            )
        hv_roles: list[str] = []
        hv_driver: dict[str, Any] | None = None
        if resolved_psu_voltage == "48":
            roles = driver_roles(pins, resolved_drive, requested_z)
            if toolhead is not None and "e" in roles:
                # The toolhead board drives the extruder, so that motor is never
                # on the mainboard's HV sockets.
                roles.remove("e")
            hv_roles = hv_driver_roles(board["driver"], roles)
            hv_driver = hv_driver_config(board["driver"], hv_roles)
            if not hv_roles:
                driver_type = str(board["driver"]["type"]).lower()
                limit = TMC_SUPPLY_LIMIT.get(driver_type)
                volts = f", a {limit} V part" if limit else ""
                raise ConfigError(
                    f"{board['name']} configures {driver_type.upper()} drivers{volts}; "
                    "48 V needs HV-rated drivers (TMC5160 or TMC2160) in the HV "
                    "sockets. Use 24 V, or a board whose data records HV drivers.",
                    reason="psu-voltage",
                    field="board",
                    details={"board": board_id},
                )
            declared = supply.get("hv_drivers")
            # A board may have more HV sockets than this role map fills (the
            # Spider King's fourth 55 V socket is unused); only more HV roles
            # than sockets is a data error.
            if declared and len(hv_roles) > int(declared):
                raise ConfigError(
                    f"{board['name']} records {declared} HV sockets but "
                    f"{len(hv_roles)} driver roles use HV-rated drivers",
                    reason="psu-voltage",
                    field="board",
                    details={"board": board_id},
                )

        resolved_bed_power = str(bed_power or "dc").strip().lower()
        if resolved_bed_power not in ("ac", "dc"):
            raise ConfigError(
                "--bed-power must be 'ac' or 'dc'",
                reason="bed-power",
                field="printer",
                details={"bed_power": resolved_bed_power},
            )
        mains_id = str(mains or DEFAULT_MAINS).strip().lower()
        if mains_id not in self.mains:
            raise ConfigError(
                f"unknown mains supply {mains_id!r}; choose from "
                f"{', '.join(self.mains)}",
                reason="mains",
                field="mains",
                details={"mains": mains_id, "allowed": list(self.mains)},
            )
        resolved_mains = self.mains[mains_id]
        if bed_watts is not None and str(bed_watts).strip() != "":
            watts = _number(bed_watts, "bed heater rating", positive=True)
        else:
            watts = _number(
                typical_bed_watts(printer, bed, resolved_bed_power),
                "bed heater rating",
                positive=True,
            )
        if watts > 3000:
            raise ConfigError("--bed-watts is above 3000 W; check the heater label")
        resolved_bed_watts = f"{watts:g}"
        if hotend_watts is not None and str(hotend_watts).strip() != "":
            hotend_amps_watts = _number(
                hotend_watts, "hotend heater rating", positive=True
            )
        else:
            # A conservative cartridge size for the 24 V hotends in the catalog.
            hotend_amps_watts = 100.0
        if hotend_amps_watts > 500:
            raise ConfigError("--hotend-watts is above 500 W; check the heater label")
        resolved_hotend_watts = f"{hotend_amps_watts:g}"

        default_probe_pin = None
        probe_on_toolhead = False
        if probe["section"] == "bltouch" and toolhead and toolhead_pins.get("bltouch"):
            default_probe_pin = toolhead_pins["bltouch"]["sensor_pin"]
            probe_on_toolhead = True
        elif toolhead and toolhead_pins.get("probe_pin"):
            default_probe_pin = toolhead_pins["probe_pin"]
            probe_on_toolhead = True
        elif pins.get("probe_pin"):
            default_probe_pin = pins["probe_pin"]
        if probe_pin:
            # An explicit pin wins; a bare one keeps the default's MCU, while a
            # prefixed pin already names its own.
            probe_on_toolhead = ":" in str(probe_pin) or probe_on_toolhead
        resolved_probe_pin = deep_merge(
            {"pin": default_probe_pin}, {"pin": probe_pin} if probe_pin else {}
        )["pin"]

        default_control = None
        if toolhead and toolhead_pins.get("bltouch"):
            default_control = toolhead_pins["bltouch"]["control_pin"]
        if probe.get("needs_control_pin"):
            default_control = default_control or "REPLACE_WITH_YOUR_BLTOUCH_CONTROL_PIN"
        resolved_control = deep_merge(
            {"pin": default_control}, {"pin": probe_control_pin} if probe_control_pin else {}
        )["pin"]

        # X, Y and Z motors: a listed motor supplies its vendor rating, while a
        # custom rating covers a motor that is not in the catalog. The rating is
        # only used for the current-safety check; run_current stays the board's.
        motion_motors: dict[str, dict[str, Any]] = {}
        motion_ratings: dict[str, str] = {}
        for axis, choice, custom in (
            ("x", motor_x, rated_x),
            ("y", motor_y, rated_y),
            ("z", motor_z, rated_z),
        ):
            label = f"{axis.upper()} motor"
            custom_text = "" if custom is None else str(custom).strip()
            if choice and custom_text:
                raise ConfigError(
                    f"choose --{axis}-motor or --{axis}-rated-current for the "
                    f"{label}, not both",
                    reason="motion-motor",
                    field="printer",
                    details={"axis": axis},
                )
            if custom_text:
                amps = _number(
                    custom_text, f"{label} rated current", positive=True
                )
                if amps > MOTION_RATED_CURRENT_MAX:
                    raise ConfigError(
                        f"{label} rated current {amps:g} A is above "
                        f"{MOTION_RATED_CURRENT_MAX:g} A; check the label on the motor"
                    )
                motion_motors[axis] = {
                    "id": f"custom_{axis}",
                    "name": f"Custom {label}",
                    "rated_current": f"{amps:g}",
                    # A custom rating names no model, so keep Klipper's 1.8 degree
                    # default; a listed 0.9 degree motor carries its own 400.
                    "full_steps_per_rotation": "200",
                }
                motion_ratings[axis] = f"{amps:g}"
                continue
            motor_choice = choice or DEFAULT_MOTION_MOTOR
            if motor_choice not in self.motion_motors:
                raise ConfigError(
                    f"unknown {label.lower()} {motor_choice!r}; choose from "
                    f"{', '.join(self.motion_motor_options())}",
                    reason="motion-motor",
                    field="printer",
                    details={"axis": axis, "motor": motor_choice},
                )
            motion_motors[axis] = self.motion_motors[motor_choice]

        chamber_c = _celsius(resolved_chamber_temp)
        if enclosed and resolved_motor_mount == "chamber":
            gantry = (motion_motors["x"], motion_motors["y"])
            if not all(motor_covers_chamber(motor, chamber_c) for motor in gantry):
                if chamber_c is None:
                    compat_warnings.append(
                        "Enclosed: no chamber temperature was supplied, so the X/Y "
                        "gantry motors' published ambient ratings cannot be checked. "
                        "The X/Y motors run inside the chamber (AB or AWD); set the "
                        "chamber temperature and fit HT motors whose published ambient "
                        "rating covers it."
                    )
                else:
                    compat_warnings.append(
                        f"Enclosed: chamber {resolved_chamber_temp} °C. The selected "
                        "X/Y gantry motors are not covered by a published ambient "
                        "rating or by the 60 °C Class H allowance. The X/Y motors run "
                        "inside the chamber (AB or AWD); fit a motor rated for at least "
                        "the chamber temperature or mount them outside the heated volume."
                    )

        # A toolhead board drives the extruder itself, so with one fitted the
        # mainboard only needs X, Y and the printer's Z drivers. E is required
        # on the mainboard only when the extruder motor is wired there.
        toolhead_drives_extruder = bool(toolhead_pins and toolhead_pins.get("extruder"))
        motor_cfg = component_values.get("motors") or {}
        motor_run = effective_extruder_current(
            motor_cfg, component_values.get("extruders")
        )
        for role, label in (
            ("xy", f"{board['name']} XY drivers"),
            ("z", f"{board['name']} Z drivers"),
        ):
            warning = driver_current_warning(driver, role, label)
            if warning:
                compat_warnings.append(warning)
        if toolhead_driver is not None:
            warning = driver_current_warning(
                toolhead_driver, None, f"{toolhead['name']} extruder driver", motor_run
            )
            if warning:
                compat_warnings.append(warning)
        elif not toolhead_drives_extruder:
            warning = driver_current_warning(
                driver, "e", f"{board['name']} extruder driver", motor_run
            )
            if warning:
                compat_warnings.append(warning)
        if motor_cfg:
            warning = motor_current_warning(
                motor_cfg,
                toolhead_driver or driver,
                None if toolhead_driver is not None else "e",
                motor_run,
            )
            if warning:
                compat_warnings.append(warning)
        for axis, role in (("x", "xy"), ("y", "xy"), ("z", "z")):
            motor = motion_motors[axis]
            per_motor = (driver.get("per_motor") or {}).get(axis) or {}
            current = per_motor.get("run_current")
            label = (
                motor["name"]
                if motor["id"].startswith("custom_")
                else f"{axis.upper()} motor ({motor['name']})"
            )
            warning = motor_current_warning(
                {**motor, "name": label}, driver, role, current
            )
            if warning:
                compat_warnings.append(warning)

        if resolved_drive == "awd":
            if xy_homing == "sensorless":
                raise ConfigError(
                    "AWD needs wired X and Y endstops; sensorless homing has one DIAG "
                    "pin per motor and this generator only knows X and Y",
                    reason="awd-endstops",
                    field="probe",
                    details={"printer": printer_id, "drive": "awd"},
                )
            for extra in ("x1", "y1"):
                if extra not in pins:
                    raise ConfigError(
                        f"board {board_id} has no {extra.upper()} driver slot; AWD needs "
                        "four XY drivers (a nine-driver board such as the Mellow "
                        "Flyboard FLY407ZG has them)",
                        reason="awd-slots",
                        field="board",
                        details={"board": board_id, "missing": extra},
                    )
            if not toolhead_drives_extruder and awd_needs_toolhead(board):
                raise ConfigError(
                    f"board {board_id} has no free driver socket once X, Y and the "
                    "Z motors are wired, so AWD moves the second X and Y motors into "
                    "the E sockets; add a toolhead board that drives the extruder, or "
                    "choose a board with nine or more driver sockets",
                    reason="awd-needs-toolhead",
                    field="toolhead",
                    details={"board": board_id, "drive": "awd"},
                )
        needed = ["x", "y"] + (["x1", "y1"] if resolved_drive == "awd" else []) + ["z0", "bed"]
        if not toolhead_drives_extruder:
            needed.append("e")
        for key in needed:
            if key in pins:
                continue
            if key == "e":
                raise ConfigError(
                    f"board {board_id} has no extruder driver pins; add a toolhead "
                    "board with its own extruder driver or choose a board with an E driver",
                    reason="extruder-driver",
                    field="board",
                    details={"board": board_id},
                )
            raise ConfigError(
                f"board {board_id} is missing pin role {key!r}",
                reason="missing-role",
                field="board",
                details={"board": board_id, "role": key},
            )

        z_needed = requested_z
        z_roles = sorted(role for role in pins if re.fullmatch(r"z\d+", role))
        if len(z_roles) < z_needed or any(f"z{index}" not in pins for index in range(z_needed)):
            raise ConfigError(
                f"board {board_id} exposes {len(z_roles)} Z driver(s); "
                f"{printer['name']} needs {z_needed}",
                reason="z-drivers",
                field="board",
                details={
                    "board": board_id,
                    "available": len(z_roles),
                    "needed": z_needed,
                },
            )

        resolved_probe_x = str(
            probe_x_offset if probe_x_offset is not None else probe["x_offset"]
        )
        resolved_probe_y = str(
            probe_y_offset if probe_y_offset is not None else probe["y_offset"]
        )
        _number(resolved_probe_x, "probe X offset")
        _number(resolved_probe_y, "probe Y offset")

        return Selection(
            printer=printer,
            revision=revision,
            bed=bed,
            geometry=geometry,
            z_motor_count=requested_z,
            xy_drive=resolved_drive,
            board=board,
            variant=variant,
            firmware=firmware,
            pins=pins,
            driver=driver,
            hv_driver=hv_driver,
            toolhead=toolhead,
            toolhead_variant=toolhead_variant,
            toolhead_driver=toolhead_driver,
            toolhead_pins=toolhead_pins,
            connection=connection,
            can_adapter=can_adapter,
            design=design,
            extruder=component_values.get("extruders"),
            hotend=component_values.get("hotends"),
            motor=component_values.get("motors"),
            motion_motors=motion_motors,
            motion_ratings=motion_ratings,
            fans=component_values.get("fans"),
            hotend_fan=component_values.get("hotend_fans"),
            rgb=component_values.get("rgb"),
            build_x=str(build_x),
            build_y=str(build_y),
            build_z=str(build_z),
            custom_bed=custom_bed,
            build_overridden=build_overridden,
            build_warnings=build_warnings,
            compat_warnings=compat_warnings,
            starters=starters,
            probe=probe,
            probe_pin=resolved_probe_pin,
            probe_control_pin=resolved_control,
            probe_on_toolhead=probe_on_toolhead,
            probe_x_offset=resolved_probe_x,
            probe_y_offset=resolved_probe_y,
            xy_homing=xy_homing,
            z_homing=z_homing,
            xy_diag_x=xy_diag_x or "REPLACE_WITH_X_DIAG_PIN",
            xy_diag_y=xy_diag_y or "REPLACE_WITH_Y_DIAG_PIN",
            z_endstop_x=resolved_z_x,
            z_endstop_y=resolved_z_y,
            bed_soak=resolved_soak,
            bed_power=resolved_bed_power,
            bed_watts=resolved_bed_watts,
            hotend_watts=resolved_hotend_watts,
            psu_voltage=resolved_psu_voltage,
            mains=resolved_mains,
            enclosed=bool(enclosed),
            chamber_temp=resolved_chamber_temp,
            xy_motor_mount=resolved_motor_mount,
            bed_thermistor=resolved_thermistor,
            xy_pulley=resolved_pulley,
            filament=resolved_filament,
            frame_outer_x=resolved_frame["outer_x"],
            frame_outer_y=resolved_frame["outer_y"],
            frame_outer_z=resolved_frame["outer_z"],
            frame_inner_x=resolved_frame["inner_x"],
            frame_inner_y=resolved_frame["inner_y"],
            frame_inner_z=resolved_frame["inner_z"],
            frame_rail_x=resolved_frame["rail_x"],
            frame_rail_y=resolved_frame["rail_y"],
            frame_gantry_x=resolved_frame["gantry_x"],
            frame_gantry_y=resolved_frame["gantry_y"],
            frame_toolhead_width=resolved_frame["toolhead_width"],
            frame_toolhead_depth=resolved_frame["toolhead_depth"],
            frame_toolhead_clearances=(
                [toolhead.as_text() for toolhead in toolhead_clearances] or None
            ),
            frame_chamber_items=(
                [item.as_text() for item in chamber_items] or None
            ),
            frame_extrusion_width=resolved_frame["extrusion_width"],
            frame_margin=resolved_frame["margin"],
            frame_fit=fit.as_dict() if fit is not None else None,
            hv_roles=hv_roles,
            geometry_overrides=geometry_overrides or None,
            defaults_overrides=defaults_overrides or None,
            power=PowerSettings(
                bed_power=resolved_bed_power,
                bed_watts=resolved_bed_watts,
                hotend_watts=resolved_hotend_watts,
                psu_voltage=resolved_psu_voltage,
                mains=resolved_mains,
                enclosed=bool(enclosed),
                chamber_temp=resolved_chamber_temp,
                xy_motor_mount=resolved_motor_mount,
                bed_thermistor=resolved_thermistor,
            ),
            frame=FrameMeasurements(
                outer_x=resolved_frame["outer_x"],
                outer_y=resolved_frame["outer_y"],
                outer_z=resolved_frame["outer_z"],
                inner_x=resolved_frame["inner_x"],
                inner_y=resolved_frame["inner_y"],
                inner_z=resolved_frame["inner_z"],
                rail_x=resolved_frame["rail_x"],
                rail_y=resolved_frame["rail_y"],
                gantry_x=resolved_frame["gantry_x"],
                gantry_y=resolved_frame["gantry_y"],
                toolhead_width=resolved_frame["toolhead_width"],
                toolhead_depth=resolved_frame["toolhead_depth"],
                toolhead_clearances=(
                    [toolhead.as_text() for toolhead in toolhead_clearances] or None
                ),
                chamber_items=(
                    [item.as_text() for item in chamber_items] or None
                ),
                extrusion_width=resolved_frame["extrusion_width"],
                margin=resolved_frame["margin"],
                fit=fit.as_dict() if fit is not None else None,
            ),
            motion=MotionRatings(
                motors=motion_motors,
                ratings=motion_ratings,
            ),
            probe_settings=ProbeSettings(
                probe=probe,
                pin=resolved_probe_pin,
                control_pin=resolved_control,
                on_toolhead=probe_on_toolhead,
                x_offset=resolved_probe_x,
                y_offset=resolved_probe_y,
            ),
            homing=HomingSettings(
                xy=xy_homing,
                z=z_homing,
                diag_x=xy_diag_x or "REPLACE_WITH_X_DIAG_PIN",
                diag_y=xy_diag_y or "REPLACE_WITH_Y_DIAG_PIN",
                endstop_x=resolved_z_x,
                endstop_y=resolved_z_y,
            ),
        )
