"""The imported machine catalog matches its source, its schema and itself.

The source of truth is a checkout of ``klipper-machine-catalog`` next to this
repository. Tests that need it skip when it is absent, so a lone clone still
validates the committed ``data/machines.json``.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.gen_schemas import DATA_DIR, SCHEMA_DIR
from tools.import_catalog import DEFAULT_CATALOG, CatalogError, build_document, render
from tools.schema_lite import validate

MACHINES_FILE = DATA_DIR / "machines.json"
SCHEMA_FILE = SCHEMA_DIR / "machines.schema.json"

HAS_SOURCE = DEFAULT_CATALOG.is_dir()
skips_without_source = unittest.skipUnless(
    HAS_SOURCE, f"no catalog checkout at {DEFAULT_CATALOG}"
)

REQUIRED_KEYS = {
    "id",
    "maker",
    "model",
    "kinematics",
    "xy_motors",
    "z_motors",
    "build_volume_mm",
    "klipper_status",
    "revision_count",
    "mainboards",
    "has_pins",
    "provenance_method",
    "provenance_sources",
}


def load_machines() -> dict:
    return json.loads(MACHINES_FILE.read_text(encoding="utf-8"))


def source_records() -> list[dict]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(DEFAULT_CATALOG.glob("*.json"))
    ]


class CommittedFileTests(unittest.TestCase):
    def test_file_is_present_and_shaped(self):
        document = load_machines()
        self.assertEqual(document["schema_version"], 1)
        self.assertIsInstance(document["description"], str)
        self.assertGreater(len(document["description"]), 100)
        self.assertGreater(len(document["machines"]), 0)

    def test_every_record_has_the_declared_keys(self):
        for machine in load_machines()["machines"]:
            with self.subTest(machine=machine["id"]):
                self.assertEqual(set(machine), REQUIRED_KEYS)
                self.assertIsInstance(machine["has_pins"], bool)
                self.assertIsInstance(machine["revision_count"], int)
                self.assertEqual(
                    set(machine["build_volume_mm"]), {"x", "y", "z"}
                )

    def test_every_record_validates_against_the_generated_schema(self):
        self.assertTrue(SCHEMA_FILE.exists(), "run python tools/gen_schemas.py")
        schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
        document = load_machines()
        validate(document, schema)
        for machine in document["machines"]:
            with self.subTest(machine=machine["id"]):
                validate(machine, schema["properties"]["machines"]["items"])

    def test_ids_are_unique_and_sorted(self):
        ids = [machine["id"] for machine in load_machines()["machines"]]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(len(ids), len(set(ids)))


@skips_without_source
class SourceAgreementTests(unittest.TestCase):
    def test_every_source_record_imports(self):
        document = build_document(DEFAULT_CATALOG)
        self.assertEqual(len(document["machines"]), len(source_records()))

    def test_counts_match_the_source(self):
        machines = load_machines()["machines"]
        by_status: dict[str, int] = {}
        by_kinematics: dict[str, int] = {}
        for machine in machines:
            by_status[machine["klipper_status"]] = by_status.get(machine["klipper_status"], 0) + 1
            by_kinematics[machine["kinematics"]] = by_kinematics.get(machine["kinematics"], 0) + 1

        self.assertEqual(len(machines), 101)
        self.assertEqual(by_status, {"stock-board-capable": 98, "open": 3})
        self.assertEqual(by_kinematics, {"cartesian": 90, "corexy": 11})

    def test_the_committed_file_is_exactly_what_the_importer_produces(self):
        expected = render(build_document(DEFAULT_CATALOG))
        actual = MACHINES_FILE.read_text(encoding="utf-8")
        self.assertEqual(actual, expected, "run python tools/import_catalog.py")

    def test_import_is_stable_across_runs(self):
        first = render(build_document(DEFAULT_CATALOG))
        second = render(build_document(DEFAULT_CATALOG))
        self.assertEqual(first, second)
        document = json.loads(first)
        blob = json.dumps(document)
        # Nothing time- or machine-dependent may leak into a committed catalog.
        self.assertNotIn("generated_at", blob)
        self.assertIn("\n", first)
        self.assertTrue(first.endswith("\n"))


class ImporterRuleTests(unittest.TestCase):
    def _record(self, **overrides) -> dict:
        record = {
            "id": "test-machine",
            "maker": "Test Maker",
            "model": "Test Model",
            "kinematics": "corexy",
            "xy_motors": 2,
            "z_motors": 2,
            "build_volume_mm": {"x": 200, "y": 200, "z": 200},
            "klipper_status": "open",
            "revisions": [
                {
                    "id": "stock",
                    "label": "stock",
                    "mainboard": {"id": "b", "mcu": "STM32F407", "flash": "sd"},
                    "pins": {"x_motors": [{"stepper": "PA0"}]},
                }
            ],
            "provenance": {"method": "written by a test", "sources": ["https://example.invalid"]},
        }
        record.update(overrides)
        return record

    def test_a_minimal_record_maps_to_one_flat_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = Path(tmp)
            (catalog / "test-machine.json").write_text(
                json.dumps(self._record()), encoding="utf-8"
            )
            document = build_document(catalog)
        machine = document["machines"][0]
        self.assertEqual(machine["id"], "test-machine")
        self.assertEqual(machine["mainboards"], ["STM32F407"])
        self.assertTrue(machine["has_pins"])
        self.assertEqual(machine["revision_count"], 1)
        self.assertEqual(machine["provenance_method"], "written by a test")

    def test_a_missing_required_field_is_reported(self):
        record = self._record()
        del record["klipper_status"]
        with tempfile.TemporaryDirectory() as tmp:
            catalog = Path(tmp)
            (catalog / "broken.json").write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaises(CatalogError):
                build_document(catalog)

    def test_duplicate_ids_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = Path(tmp)
            for name in ("a.json", "b.json"):
                (catalog / name).write_text(json.dumps(self._record()), encoding="utf-8")
            with self.assertRaises(CatalogError):
                build_document(catalog)

    def test_a_missing_catalog_directory_is_reported(self):
        with self.assertRaises(CatalogError):
            build_document(Path("definitely-not-a-catalog"))


if __name__ == "__main__":
    unittest.main()
