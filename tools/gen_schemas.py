"""Generate JSON Schemas for ``data/*.json`` and check they are current.

    python tools/gen_schemas.py            # rewrite schemas/
    python tools/gen_schemas.py --check    # fail when a schema is stale

The schemas are inferred from the catalogs, so they record every key the data
actually uses, whether it is required (present in every entry) and its type.
Their value is the ``additionalProperties: false`` rule: a typo such as
``step_pn`` fails validation instead of being ignored at load time. After
editing data, regenerate the schema and review the key/type diff; tightening a
field by hand is fine as long as ``--check`` still passes.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SCHEMA_DIR = ROOT / "schemas"


def _scalar_type(value: Any) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if value is None:
        return "null"
    raise TypeError(f"cannot infer a schema for {type(value).__name__}")


def _merge_types(left: str | list[str], right: str) -> str | list[str]:
    existing = left if isinstance(left, list) else [left]
    if right in existing:
        return left
    if {*existing, right} == {"integer", "number"}:
        return "number"
    return [*existing, right]


def _merge(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Combine two inferred schemas of the same kind."""
    merged = dict(left)
    if "type" in right:
        merged["type"] = (
            _merge_types(merged["type"], right["type"])
            if "type" in merged
            else right["type"]
        )
    if "properties" in right:
        properties = dict(merged.get("properties", {}))
        for key, child in right["properties"].items():
            properties[key] = _merge(properties[key], child) if key in properties else child
        merged["properties"] = properties
        required = set(left.get("required", []))
        required &= set(right.get("required", []))
        if required:
            merged["required"] = sorted(required)
        else:
            merged.pop("required", None)
        merged["additionalProperties"] = False
    if "items" in right:
        merged["items"] = _merge(merged["items"], right["items"]) if "items" in merged else right["items"]
    return merged


def infer(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        properties = {key: infer(item) for key, item in value.items()}
        return {
            "type": "object",
            "properties": properties,
            "required": sorted(properties),
            "additionalProperties": False,
        }
    if isinstance(value, list):
        if not value:
            return {"type": "array"}
        schema = infer(value[0])
        for item in value[1:]:
            schema = _merge(schema, infer(item))
        return {"type": "array", "items": schema}
    return {"type": _scalar_type(value)}


def schema_text(document: Any) -> str:
    schema = infer(document)
    return json.dumps(schema, indent=2) + "\n"


def schema_path(source: Path) -> Path:
    return SCHEMA_DIR / f"{source.stem}.schema.json"


def check() -> int:
    failures = 0
    for source in sorted(DATA_DIR.glob("*.json")):
        expected = schema_path(source)
        actual = schema_text(json.loads(source.read_text(encoding="utf-8")))
        if not expected.exists():
            print(f"missing schema: {expected.relative_to(ROOT)}", file=sys.stderr)
            failures += 1
        elif expected.read_text(encoding="utf-8") != actual:
            print(
                f"stale schema: {expected.relative_to(ROOT)}; "
                "run python tools/gen_schemas.py",
                file=sys.stderr,
            )
            failures += 1
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail when a schema is stale")
    args = parser.parse_args(argv)
    if args.check:
        return check()
    SCHEMA_DIR.mkdir(exist_ok=True)
    for source in sorted(DATA_DIR.glob("*.json")):
        document = json.loads(source.read_text(encoding="utf-8"))
        target = schema_path(source)
        target.write_text(schema_text(document), encoding="utf-8", newline="\n")
        print(f"wrote {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
