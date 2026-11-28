"""Load and resolve the data files into a concrete configuration selection."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class ConfigError(ValueError):
    """Raised for an invalid selection or malformed data file."""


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

    @property
    def defaults(self) -> dict[str, Any]:
        return self.printer["defaults"]

    @property
    def z_motors(self) -> int:
        return int(self.printer["z_motors"])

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
        return "-".join(str(p) for p in parts)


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


class Catalog:
    def __init__(self) -> None:
        self.printers = index_by_id(_load("printers.json")["printers"], "printer")
        self.boards = index_by_id(_load("boards.json")["boards"], "board")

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

    def resolve(
        self,
        printer_id: str,
        revision_id: str | None,
        bed: str | int,
        board_id: str,
        variant_id: str | None,
        firmware_id: str | None,
    ) -> Selection:
        bed = str(bed)
        if printer_id not in self.printers:
            raise ConfigError(
                f"unknown printer {printer_id!r}; choose from {', '.join(self.printer_options())}"
            )
        printer = self.printers[printer_id]

        revisions = index_by_id(printer["revisions"], "revision")
        revision_id = revision_id or printer["revisions"][0]["id"]
        if revision_id not in revisions:
            raise ConfigError(
                f"unknown revision {revision_id!r} for {printer_id}; "
                f"choose from {', '.join(revisions)}"
            )
        revision = revisions[revision_id]

        if bed not in printer["sizes"]:
            raise ConfigError(
                f"unsupported bed {bed!r} for {printer_id}; choose from {', '.join(printer['sizes'])}"
            )
        geometry = printer["sizes"][bed]

        if board_id not in self.boards:
            raise ConfigError(
                f"unknown board {board_id!r}; choose from {', '.join(self.board_options())}"
            )
        board = self.boards[board_id]

        variants = index_by_id(board["variants"], "variant")
        variant_id = variant_id or board["variants"][0]["id"]
        if variant_id not in variants:
            raise ConfigError(
                f"unknown variant {variant_id!r} for {board_id}; "
                f"choose from {', '.join(variants)}"
            )
        variant = variants[variant_id]

        firmwares = index_by_id(board["firmware_options"], "firmware option")
        firmware_id = firmware_id or variant.get("firmware")
        if firmware_id not in firmwares:
            raise ConfigError(
                f"unknown firmware option {firmware_id!r} for {board_id}; "
                f"choose from {', '.join(firmwares)}"
            )
        firmware = firmwares[firmware_id]

        pins = deep_merge(board["pins"], variant.get("override", {}).get("pins", {}))
        driver = deep_merge(board["driver"], variant.get("override", {}).get("driver", {}))

        needed = ["x", "y", "z0", "e", "bed"]
        for key in needed:
            if key not in pins:
                raise ConfigError(f"board {board_id} is missing pin role {key!r}")
        for index in range(1, int(printer["z_motors"])):
            key = f"z{index}"
            if key not in pins:
                raise ConfigError(
                    f"board {board_id} has no {key} pins; it cannot drive "
                    f"{printer['name']} with {printer['z_motors']} Z motors"
                )

        return Selection(
            printer=printer,
            revision=revision,
            bed=bed,
            geometry=geometry,
            board=board,
            variant=variant,
            firmware=firmware,
            pins=pins,
            driver=driver,
        )
