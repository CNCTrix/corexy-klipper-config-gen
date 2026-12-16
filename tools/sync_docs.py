"""Copy the runtime generator and data into docs/ for GitHub Pages.

Run after changing generate.py, corexycfg/*.py or data/*.json:
    python tools/sync_docs.py
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = (
    "generate.py",
    "corexycfg/__init__.py",
    "corexycfg/flags.py",
    "corexycfg/geometry.py",
    "corexycfg/ingest.py",
    "corexycfg/model.py",
    "corexycfg/render.py",
    "corexycfg/validate.py",
)


def main() -> int:
    for relative in RUNTIME:
        target = ROOT / "docs" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
        print(f"{relative} -> docs/{relative}")
    for source in sorted((ROOT / "data").glob("*.json")):
        target = ROOT / "docs" / "data" / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        print(f"data/{source.name} -> docs/data/{source.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
