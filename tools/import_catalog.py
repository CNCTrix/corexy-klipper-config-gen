"""Import machine records from ``klipper-machine-catalog`` into ``data/machines.json``.

    python tools/import_catalog.py                 # rewrite data/machines.json
    python tools/import_catalog.py --check         # fail when the file is stale
    python tools/import_catalog.py --catalog PATH  # read another catalog checkout

Mapping decisions
-----------------
The catalog describes *specific machines*: a maker, a model, a build volume, the
mainboard of each revision and the pin map transcribed from that vendor's Klipper
configuration. ``data/printers.json`` describes *parametric templates*: motion
defaults plus 250/300/350 geometry for a kinematics family. They are different
axes, so machine records are imported into their own catalog rather than merged
into ``printers.json``.

Per machine, this keeps only what the generator can act on or display:

* ``kinematics``, ``xy_motors``, ``z_motors`` -- the fields a template choice
  depends on.
* ``build_volume_mm`` -- lets a machine be matched to a template size later.
* ``klipper_status`` -- ``open`` (mainline Klipper config) or
  ``stock-board-capable`` (Klipper runs on the shipped board).
* ``revision_count`` and ``mainboards`` -- what a user has to choose between.
* ``has_pins`` -- whether the catalog actually carries a pin map for any
  revision. It is a boolean on purpose: the pins themselves belong to the
  vendor config, and copying them here would imply this generator validates
  wiring it has never seen.
* ``provenance_method`` / ``provenance_sources`` -- flattened from the nested
  provenance object so the record stays one level deep.

Deliberate non-mapping: pin maps, board ids and per-revision labels are *not*
turned into generator profiles. Doing so would claim these machines are
template-equivalent to a flying-gantry or moving-bed Voron, which the catalog
does not assert. A future step can propose a template per machine once the
geometry (gantry corners, probe points, park position) is known per machine;
guessing it here would generate configs that home into the wrong place.

The output is deterministic: machines sorted by id, keys in a fixed order, two
space indent and a trailing newline, so ``--check`` catches any manual edit.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DEFAULT_CATALOG = ROOT.parent / "klipper-machine-catalog" / "printers"

SCHEMA_VERSION = 1
DESCRIPTION = (
    "Prebuilt Klipper machines imported from the klipper-machine-catalog "
    "records: maker, model, kinematics, motor counts, build volume, Klipper "
    "status and provenance. Machine records are kept separate from the "
    "parametric templates in printers.json: a template supplies motion defaults "
    "and 250/300/350 geometry for a kinematics family, while a machine names one "
    "vendor product. Pin maps and per-revision labels deliberately stay in the "
    "catalog; this file only reports whether a pin map exists."
)

SOURCE_FIELDS = (
    "id",
    "maker",
    "model",
    "kinematics",
    "xy_motors",
    "z_motors",
    "build_volume_mm",
    "klipper_status",
    "revisions",
)


class CatalogError(ValueError):
    """The catalog carries a record this importer cannot express."""


def _text(value: object, fallback: str = "") -> str:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped:
            return stripped
    return fallback


def _count(value: object, field: str, source: Path) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CatalogError(f"{source.name}: {field} must be an integer, got {value!r}")
    return value


def _length(value: object, field: str, source: Path) -> int | float:
    """A build axis: whole millimetres usually, but some machines publish .5 mm."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CatalogError(f"{source.name}: {field} must be a number, got {value!r}")
    return value


def _volume(document: dict, source: Path) -> dict:
    volume = document.get("build_volume_mm")
    if not isinstance(volume, dict):
        raise CatalogError(f"{source.name}: build_volume_mm must be an object")
    axes = {}
    for axis in ("x", "y", "z"):
        if axis not in volume:
            raise CatalogError(f"{source.name}: build_volume_mm is missing {axis}")
        axes[axis] = _length(volume[axis], f"build_volume_mm.{axis}", source)
    return axes


def machine_record(document: dict, source: Path) -> dict:
    """Return one flat machine record, or raise CatalogError with the reason."""
    for field in SOURCE_FIELDS:
        if field not in document:
            raise CatalogError(f"{source.name}: missing required field {field}")

    revisions = document["revisions"]
    if not isinstance(revisions, list):
        raise CatalogError(f"{source.name}: revisions must be a list")

    mainboards = set()
    has_pins = False
    for revision in revisions:
        if not isinstance(revision, dict):
            continue
        board = revision.get("mainboard")
        if isinstance(board, dict):
            mcu = _text(board.get("mcu"))
            if mcu:
                mainboards.add(mcu)
        pins = revision.get("pins")
        if isinstance(pins, dict) and pins:
            has_pins = True

    provenance = document.get("provenance")
    if not isinstance(provenance, dict):
        provenance = {}
    sources = [
        source_url.strip()
        for source_url in (provenance.get("sources") or [])
        if isinstance(source_url, str) and source_url.strip()
    ]

    machine_id = _text(document["id"])
    maker = _text(document["maker"], "unknown maker")
    model = _text(document["model"])
    # A few catalog records carry only a year suffix (" (2018)") in model.
    if not model or model.startswith("("):
        model = f"{maker} {model}".strip()

    return {
        "id": machine_id,
        "maker": maker,
        "model": model,
        "kinematics": _text(document["kinematics"], "unknown"),
        "xy_motors": _count(document["xy_motors"], "xy_motors", source),
        "z_motors": _count(document["z_motors"], "z_motors", source),
        "build_volume_mm": _volume(document, source),
        "klipper_status": _text(document["klipper_status"], "unknown"),
        "revision_count": len(revisions),
        "mainboards": sorted(mainboards),
        "has_pins": has_pins,
        "provenance_method": _text(provenance.get("method"), "no provenance recorded"),
        "provenance_sources": sources,
    }


def build_document(catalog_dir: Path) -> dict:
    if not catalog_dir.is_dir():
        raise CatalogError(f"catalog directory not found: {catalog_dir}")
    files = sorted(catalog_dir.glob("*.json"))
    if not files:
        raise CatalogError(f"no *.json under {catalog_dir}")

    machines = []
    seen: dict[str, str] = {}
    for path in files:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise CatalogError(f"{path.name}: invalid JSON ({error})") from error
        if not isinstance(document, dict):
            raise CatalogError(f"{path.name}: expected an object")
        record = machine_record(document, path)
        if record["id"] in seen:
            raise CatalogError(
                f"duplicate machine id {record['id']!r} in "
                f"{seen[record['id']]} and {path.name}"
            )
        seen[record["id"]] = path.name
        machines.append(record)

    machines.sort(key=lambda machine: machine["id"])
    return {
        "schema_version": SCHEMA_VERSION,
        "description": DESCRIPTION,
        "machines": machines,
    }


def render(document: dict) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def summarise(document: dict) -> str:
    machines = document["machines"]
    by_kinematics: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for machine in machines:
        by_kinematics[machine["kinematics"]] = by_kinematics.get(machine["kinematics"], 0) + 1
        by_status[machine["klipper_status"]] = by_status.get(machine["klipper_status"], 0) + 1
    kinematics = ", ".join(f"{count} {name}" for name, count in sorted(by_kinematics.items()))
    status = ", ".join(f"{count} {name}" for name, count in sorted(by_status.items()))
    with_pins = sum(1 for machine in machines if machine["has_pins"])
    return (
        f"{len(machines)} machines ({kinematics}; {status}); "
        f"{with_pins} carry a pin map"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_CATALOG,
        help=f"directory of catalog records (default: {DEFAULT_CATALOG})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DATA_DIR / "machines.json",
        help="output file (default: data/machines.json)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not write; exit 1 if the output file is stale",
    )
    args = parser.parse_args(argv)

    try:
        document = build_document(args.catalog)
    except CatalogError as error:
        print(f"import failed: {error}", file=sys.stderr)
        return 2

    expected = render(document)
    current = args.out.read_text(encoding="utf-8") if args.out.exists() else None
    summary = summarise(document)

    if args.check:
        if current == expected:
            print(f"{args.out.name} is current: {summary}")
            return 0
        print(
            f"stale {args.out.name}; run python tools/import_catalog.py",
            file=sys.stderr,
        )
        return 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(expected)
    print(f"wrote {args.out.name}: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
