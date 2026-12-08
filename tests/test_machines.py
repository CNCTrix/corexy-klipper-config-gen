"""``data/machines.json`` is a loaded catalog and is visible from ``--list``.

The machines are imported records with their own stock boards and pin maps.
Nothing generates from them yet, so these tests pin the two things that matter
today: the loader exposes every record, and ``--list`` reports them without
touching the printer, board or option sections.
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from corexycfg.model import Catalog, ConfigError, index_by_id

ROOT = Path(__file__).resolve().parent.parent
MACHINES_FILE = ROOT / "data" / "machines.json"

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


class MachineCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.document = json.loads(MACHINES_FILE.read_text(encoding="utf-8"))
        cls.records = cls.document["machines"]

    def test_every_record_is_loaded(self):
        self.assertGreater(len(self.records), 0)
        self.assertEqual(list(self.catalog.machines), [r["id"] for r in self.records])
        self.assertEqual(len(self.catalog.machines), len(self.records))

    def test_machine_options_lists_every_id(self):
        self.assertEqual(self.catalog.machine_options(), list(self.catalog.machines))

    def test_records_keep_their_fields(self):
        for record in self.records:
            with self.subTest(machine=record["id"]):
                self.assertTrue(REQUIRED_KEYS <= set(record))
                # Loaded as-is: every field survives, nothing is rebuilt.
                self.assertEqual(self.catalog.machines[record["id"]], record)

    def test_a_duplicate_id_is_rejected(self):
        # The same validation every other catalog goes through.
        with self.assertRaises(ConfigError):
            index_by_id([{"id": "a"}, {"id": "a"}], "machine")

    def test_machines_are_not_printer_ids(self):
        self.assertTrue(
            set(self.catalog.machine_options()).isdisjoint(self.catalog.printer_options())
        )
        with self.assertRaises(ConfigError):
            self.catalog.resolve(
                self.records[0]["id"], None, 300, "octopus_v1_1", None, None
            )

    def test_list_reports_every_machine(self):
        result = subprocess.run(
            [sys.executable, "generate.py", "--list"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        output = result.stdout
        header = "Machines (imported catalog, listed only - not a generation input):"
        self.assertIn(header, output)
        section = output.split(header, 1)[1]
        for record in self.records:
            with self.subTest(machine=record["id"]):
                self.assertIn(record["id"], section)
                self.assertIn(record["maker"], section)
                self.assertIn(record["kinematics"], section)
                self.assertIn(record["klipper_status"], section)

    def test_list_still_reports_the_generation_catalogs(self):
        result = subprocess.run(
            [sys.executable, "generate.py", "--list"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        before_machines = result.stdout.split(
            "Machines (imported catalog, listed only", 1
        )[0]
        for heading in ("Printers:", "Boards:", "Toolheads:", "Components:", "Probes:"):
            with self.subTest(heading=heading):
                self.assertIn(heading, before_machines)
        # The machine section is last: the generation catalogs keep their shape.
        self.assertNotIn("Machines (imported catalog", before_machines)


if __name__ == "__main__":
    unittest.main()
