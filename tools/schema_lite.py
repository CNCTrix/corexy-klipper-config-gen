"""A tiny JSON Schema validator for the subset ``gen_schemas.py`` emits.

The project is standard-library only, so instead of adding ``jsonschema`` this
module understands exactly what the generated catalog schemas use: ``type``
(a string or list), ``required``, ``properties``, ``items`` and
``additionalProperties: false``. That is enough to catch a mistyped key, a
string where a number belongs, or a missing required field in ``data/*.json``.
"""

from __future__ import annotations

from typing import Any

_TYPE_CHECKS = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "null": lambda value: value is None,
}


class SchemaError(ValueError):
    """A document did not match its schema."""


def _check_type(value: Any, expected: str | list[str], path: str) -> None:
    options = expected if isinstance(expected, list) else [expected]
    for option in options:
        check = _TYPE_CHECKS.get(option)
        if check and check(value):
            return
    raise SchemaError(f"{path}: expected {' or '.join(options)}, got {type(value).__name__}")


def validate(document: Any, schema: dict[str, Any], path: str = "$") -> None:
    expected = schema.get("type")
    if expected is not None:
        _check_type(document, expected, path)

    if isinstance(document, dict):
        for key in schema.get("required", []):
            if key not in document:
                raise SchemaError(f"{path}: missing required key {key!r}")
        properties = schema.get("properties", {})
        for key, value in document.items():
            child = properties.get(key)
            if child is None:
                if schema.get("additionalProperties") is False:
                    raise SchemaError(f"{path}: unexpected key {key!r}")
                continue
            validate(value, child, f"{path}.{key}")

    if isinstance(document, list) and "items" in schema:
        for index, item in enumerate(document):
            validate(item, schema["items"], f"{path}[{index}]")
