"""Compare an ACCELEROMETER_QUERY reading with the axes_map a bundle uses.

    python tools/accel_check.py out/<bundle>/manifest.json 0.02,9.79,0.11

With no reading it prints what the map expects; with a reading it says which
printer axis the gravity vector landed on and whether that is the orientation
the config assumes. A wrong axes_map raises no Klipper error, so this is the
cheap way to catch one before SHAPER_CALIBRATE measures the wrong axes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

AXES = ("x", "y", "z")


def parse_axes_map(value: str) -> dict[str, tuple[int, int]]:
    """'y,z,-x' -> printer axis -> (sensor axis index, sign)."""
    entries = [entry.strip().lower() for entry in value.split(",")]
    if len(entries) != 3:
        raise ValueError(f"axes_map needs three axes, got {value!r}")
    mapping: dict[str, tuple[int, int]] = {}
    used = set()
    for printer_axis, entry in zip(AXES, entries):
        sign = -1 if entry.startswith("-") else 1
        sensor_axis = entry.lstrip("+-")
        if sensor_axis not in AXES:
            raise ValueError(f"unknown sensor axis in {value!r}: {entry}")
        if AXES.index(sensor_axis) in used:
            raise ValueError(f"axes_map repeats a sensor axis: {value!r}")
        used.add(AXES.index(sensor_axis))
        mapping[printer_axis] = (AXES.index(sensor_axis), sign)
    return mapping


def analyse(
    axes_map: str, reading: tuple[float, float, float]
) -> tuple[bool, str]:
    mapping = parse_axes_map(axes_map)
    sensor_index, gravity = max(enumerate(reading), key=lambda item: abs(item[1]))
    if abs(gravity) < 0.8:
        return False, (
            "no axis reads about 1 g; hold the toolhead still and retry, "
            f"readings were x={reading[0]:.2f} y={reading[1]:.2f} z={reading[2]:.2f}"
        )
    printer_axis = next(
        (axis for axis, (index, _) in mapping.items() if index == sensor_index),
        None,
    )
    if printer_axis != "z":
        return False, (
            f"gravity is on sensor {AXES[sensor_index]}, which axes_map sends to "
            f"printer {printer_axis.upper()}; it must land on printer Z"
        )
    z_sign = mapping["z"][1]
    if (gravity > 0) != (z_sign > 0):
        return False, (
            f"gravity is on sensor {AXES[sensor_index]} with the wrong sign; "
            f"axes_map {axes_map} declares printer Z as "
            f"{'-' if z_sign < 0 else '+'}sensor {AXES[mapping['z'][0]]}"
        )
    return True, (
        f"gravity is on sensor {AXES[sensor_index]} and axes_map {axes_map} "
        f"puts it on printer Z, as configured"
    )


def main(argv: list[str]) -> int:
    if len(argv) < 2 or len(argv) > 3:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    manifest = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    record = (manifest.get("assumptions") or {}).get("toolhead_accelerometer")
    if not record:
        print("this bundle has no toolhead accelerometer", file=sys.stderr)
        return 2
    axes_map = record.get("axes_map") or "x,y,z"
    print(f"Toolhead sensor: {record.get('chip')}, axes_map {axes_map}")
    mapping = parse_axes_map(axes_map)
    for printer_axis in AXES:
        index, sign = mapping[printer_axis]
        print(f"  printer {printer_axis.upper()} <- {'-' if sign < 0 else '+'}sensor {AXES[index]}")
    if len(argv) == 2:
        print("With the toolhead at rest, one sensor axis must read about 1 g on printer Z.")
        return 0
    try:
        reading = tuple(float(value) for value in argv[2].split(","))
    except ValueError:
        print("reading must be three comma-separated numbers", file=sys.stderr)
        return 2
    if len(reading) != 3:
        print("reading must be three comma-separated numbers", file=sys.stderr)
        return 2
    ok, message = analyse(axes_map, reading)  # type: ignore[arg-type]
    print(("PASS: " if ok else "FAIL: ") + message)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
