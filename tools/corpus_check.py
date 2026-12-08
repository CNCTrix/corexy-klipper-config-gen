"""Run a Klipper config corpus through this project's config reader.

The generator only ever sees the configs it renders itself, so a form it cannot
read stays invisible until a user pastes a real `printer.cfg`. This walks
upstream Klipper's own `config/` tree (228 files as of the pinned checkout) and
reports, per file:

  project  this repo's ``corexycfg.validate._parse_sections`` — the reader the
           generator relies on, reported twice: strictly (its default, what its
           own output must satisfy) and leniently (Klipper's merge semantics,
           for ingesting a config someone else wrote)
  klipper  Klipper's own ``klippy.configfile.ConfigFileReader``, the oracle,
           which also resolves ``[include ...]``

The two disagree on purpose: Klipper accepts forms the project reader rejects.
Recording that in ``tools/corpus_baseline.json`` turns "what real configs look
like" into a regression test instead of folklore.

Usage:
    python tools/corpus_check.py                      # summary for the sibling checkout
    python tools/corpus_check.py --limit 20
    python tools/corpus_check.py --json tools/corpus_baseline.json
    python tools/corpus_check.py --corpus /path/to/klipper/config

Stdlib only. Deterministic output: files sorted, no timestamps in the payload.
Exit codes: 0 = ran, 2 = corpus not found, 3 = Klipper checkout unusable.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from corexycfg.validate import _parse_sections  # noqa: E402

SCHEMA_VERSION = 1


def default_corpus() -> Path:
    """The sibling Klipper checkout, or the one named by KLIPPER_DIR."""
    klipper_dir = os.environ.get("KLIPPER_DIR")
    if klipper_dir:
        return Path(klipper_dir).resolve() / "config"
    return (ROOT.parent / "klipper" / "config").resolve()


def klipper_root(corpus: Path) -> Path:
    """The checkout a corpus directory belongs to."""
    return corpus.resolve().parent


def classify(error: str) -> str:
    """Bucket a project-reader error so the baseline can be summarised."""
    lowered = error.lower()
    if "duplicate section" in lowered:
        return "duplicate-section"
    if "outside any section" in lowered:
        return "outside-section"
    if "malformed entry" in lowered:
        return "malformed-entry"
    return "other"


def read_project(text: str) -> dict:
    """Read one config strictly, and again in the lenient ingestion mode.

    ``ok`` stays the strict reading, because that is what the generator's own
    output must satisfy. ``lenient`` is how the same text fares with Klipper's
    merge semantics, which is what a config someone else wrote needs.
    """
    sections, errors = _parse_sections(text)
    reasons = sorted({classify(e) for e in errors})
    duplicates: list[str] = []
    lenient_sections, lenient_errors = _parse_sections(
        text, strict=False, duplicates=duplicates
    )
    return {
        "ok": not errors,
        "sections": len(sections),
        "errors": errors,
        "reasons": reasons,
        "lenient": {
            "ok": not lenient_errors,
            "sections": len(lenient_sections),
            "errors": lenient_errors,
            "merged": duplicates,
        },
    }


def load_klipper_reader(corpus: Path):
    """Import Klipper's ConfigFileReader, or explain why it is unavailable."""
    root = klipper_root(corpus)
    if not (root / "klippy" / "configfile.py").is_file():
        return None, f"no klippy/configfile.py under {root}"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from klippy.configfile import ConfigFileReader  # noqa: WPS433
    except Exception as exc:  # pragma: no cover - environment dependent
        return None, f"{type(exc).__name__}: {exc}"
    return ConfigFileReader, None


def read_klipper(reader_class, path: Path) -> dict:
    try:
        reader = reader_class()
        data = reader.read_config_file(str(path))
        fileconfig = reader.build_fileconfig_with_includes(data, str(path))
    except Exception as exc:  # noqa: BLE001 - any failure is the finding
        message = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        return {"ok": False, "error": message, "sections": 0}
    return {"ok": True, "error": None, "sections": len(fileconfig.sections())}


def check(corpus: Path, limit: int | None = None) -> tuple[dict, str | None]:
    files = sorted(corpus.glob("*.cfg"))
    if limit is not None:
        files = files[:limit]
    reader_class, reader_error = load_klipper_reader(corpus)

    results = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        record = {"file": path.name, "project": read_project(text)}
        if reader_class is not None:
            record["klipper"] = read_klipper(reader_class, path)
        results.append(record)

    payload = {
        "schema_version": SCHEMA_VERSION,
        "corpus": "klipper/config",
        "count": len(results),
        "klipper_available": reader_class is not None,
        "results": results,
    }
    return payload, reader_error


def summarise(payload: dict) -> list[str]:
    results = payload["results"]
    project_ok = sum(1 for r in results if r["project"]["ok"])
    reasons: dict[str, int] = {}
    for record in results:
        for reason in record["project"]["reasons"]:
            reasons[reason] = reasons.get(reason, 0) + 1
    lenient_ok = sum(1 for r in results if r["project"]["lenient"]["ok"])
    merged = sum(1 for r in results if r["project"]["lenient"]["merged"])
    lines = [
        f"corpus: {payload['corpus']} ({payload['count']} files)",
        f"project reader (strict): {project_ok} ok, {payload['count'] - project_ok} failed",
        f"project reader (lenient, Klipper merge): {lenient_ok} ok, "
        f"{payload['count'] - lenient_ok} failed; {merged} file(s) merged a "
        "repeated section",
    ]
    for reason in sorted(reasons):
        lines.append(f"  {reason}: {reasons[reason]}")
    if payload["klipper_available"]:
        klipper_ok = sum(1 for r in results if r["klipper"]["ok"])
        lines.append(
            f"klipper reader: {klipper_ok} ok, {payload['count'] - klipper_ok} failed"
        )
        for record in results:
            if not record["klipper"]["ok"]:
                lines.append(f"  {record['file']}: {record['klipper']['error']}")
    else:
        lines.append("klipper reader: unavailable, project results only")
    failing = [r for r in results if not r["project"]["ok"]]
    if failing:
        lines.append("")
        lines.append("project-reader failures (first error each):")
        for record in failing:
            lines.append(f"  {record['file']}: {record['project']['errors'][0]}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpus", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--json", type=Path, default=None, dest="json_path")
    args = parser.parse_args(argv)

    corpus = args.corpus.resolve() if args.corpus else default_corpus()
    if not corpus.is_dir():
        print(f"corpus not found: {corpus}", file=sys.stderr)
        return 2

    payload, reader_error = check(corpus, args.limit)
    for line in summarise(payload):
        print(line)
    if reader_error:
        print(f"klipper reader unavailable: {reader_error}")

    if args.json_path:
        args.json_path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(f"wrote {args.json_path}")

    if not payload["klipper_available"]:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
