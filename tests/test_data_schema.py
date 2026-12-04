"""Every catalog matches its generated schema, and the schema is current."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tools.gen_schemas import DATA_DIR, SCHEMA_DIR, check, schema_path, schema_text
from tools.schema_lite import SchemaError, validate


class DataSchemaTests(unittest.TestCase):
    def test_every_catalog_matches_its_schema(self):
        files = sorted(DATA_DIR.glob("*.json"))
        self.assertGreaterEqual(len(files), 7)
        for source in files:
            with self.subTest(file=source.name):
                document = json.loads(source.read_text(encoding="utf-8"))
                schema = json.loads(schema_path(source).read_text(encoding="utf-8"))
                validate(document, schema)

    def test_schemas_are_regenerated_when_data_changes(self):
        self.assertEqual(check(), 0, "schemas/ is stale; run python tools/gen_schemas.py")

    def test_an_unknown_key_is_rejected(self):
        source = DATA_DIR / "probes.json"
        document = json.loads(source.read_text(encoding="utf-8"))
        schema = json.loads(schema_path(source).read_text(encoding="utf-8"))
        document["probes"][0]["probe_typ"] = "typo"
        with self.assertRaises(SchemaError):
            validate(document, schema)

    def test_a_wrong_scalar_type_is_rejected(self):
        source = DATA_DIR / "probes.json"
        document = json.loads(source.read_text(encoding="utf-8"))
        schema = json.loads(schema_path(source).read_text(encoding="utf-8"))
        document["schema_version"] = "one"
        with self.assertRaises(SchemaError):
            validate(document, schema)

    def test_schema_text_is_stable(self):
        source = DATA_DIR / "probes.json"
        document = json.loads(source.read_text(encoding="utf-8"))
        self.assertEqual(
            schema_text(document),
            (SCHEMA_DIR / "probes.schema.json").read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
