"""The project reader keeps parsing every Klipper config it parsed before.

``tools/corpus_baseline.json`` records the outcome of running upstream Klipper's
own ``config/`` tree through ``corexycfg.validate._parse_sections`` (this repo's
reader) and through Klipper's ``ConfigFileReader`` (the oracle). These tests turn
that recording into a regression guard:

  * a file that parsed before must still parse, or a real-world form regressed
  * the baseline must cover every config in the checkout, so a corpus that grew
    is noticed instead of silently shrinking the coverage

Both Klipper-dependent checks skip cleanly when no checkout is present, which is
how the normal suite stays dependency free. Refresh the baseline with:

    python tools/corpus_check.py --json tools/corpus_baseline.json
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.corpus_check import (  # noqa: E402
    SCHEMA_VERSION,
    load_klipper_reader,
    read_project,
    default_corpus,
)

BASELINE_PATH = ROOT / "tools" / "corpus_baseline.json"


def corpus_dir() -> Path:
    klipper_dir = os.environ.get("KLIPPER_DIR")
    if klipper_dir:
        return Path(klipper_dir).resolve() / "config"
    return (ROOT.parent / "klipper" / "config").resolve()


class CorpusBaselineTests(unittest.TestCase):
    """Checks that need no Klipper checkout: the baseline's own consistency."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))

    def test_baseline_shape(self):
        self.assertEqual(self.baseline["schema_version"], SCHEMA_VERSION)
        self.assertEqual(self.baseline["count"], len(self.baseline["results"]))
        self.assertGreaterEqual(self.baseline["count"], 200)
        names = [record["file"] for record in self.baseline["results"]]
        self.assertEqual(names, sorted(names), "baseline must be sorted by file")

    def test_baseline_covers_every_config_in_the_checkout(self):
        corpus = corpus_dir()
        if not corpus.is_dir():
            self.skipTest(f"no Klipper corpus at {corpus}")
        on_disk = {path.name for path in corpus.glob("*.cfg")}
        recorded = {record["file"] for record in self.baseline["results"]}
        self.assertEqual(
            on_disk - recorded,
            set(),
            "configs exist that the baseline never saw; "
            "run python tools/corpus_check.py --json tools/corpus_baseline.json",
        )

    def test_every_recorded_file_is_still_present(self):
        corpus = corpus_dir()
        if not corpus.is_dir():
            self.skipTest(f"no Klipper corpus at {corpus}")
        on_disk = {path.name for path in corpus.glob("*.cfg")}
        recorded = {record["file"] for record in self.baseline["results"]}
        self.assertEqual(
            recorded - on_disk,
            set(),
            "the baseline records configs the checkout no longer has",
        )


class ProjectReaderCorpusTests(unittest.TestCase):
    """This repo's reader against the whole corpus, no Klipper needed."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = corpus_dir()
        cls.baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))

    def setUp(self) -> None:
        if not self.corpus.is_dir():
            self.skipTest(f"no Klipper corpus at {self.corpus}")

    def test_no_config_that_parsed_before_fails_now(self):
        regressions = []
        for record in self.baseline["results"]:
            if not record["project"]["ok"]:
                continue
            path = self.corpus / record["file"]
            if not path.is_file():
                continue
            result = read_project(path.read_text(encoding="utf-8", errors="replace"))
            if not result["ok"]:
                regressions.append(f"{record['file']}: {result['errors'][0]}")
        self.assertEqual(regressions, [], "these configs regressed:\n" + "\n".join(regressions))

    def test_section_counts_are_stable(self):
        drift = []
        for record in self.baseline["results"]:
            path = self.corpus / record["file"]
            if not path.is_file():
                continue
            result = read_project(path.read_text(encoding="utf-8", errors="replace"))
            if result["sections"] != record["project"]["sections"]:
                drift.append(
                    f"{record['file']}: {record['project']['sections']} -> {result['sections']}"
                )
        self.assertEqual(drift, [], "section counts changed:\n" + "\n".join(drift))


class KlipperOracleCorpusTests(unittest.TestCase):
    """Klipper's own parser as the oracle; skips without a checkout."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = corpus_dir()
        cls.reader_class, cls.reason = load_klipper_reader(cls.corpus)
        cls.baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))

    def setUp(self) -> None:
        if not self.corpus.is_dir():
            self.skipTest(f"no Klipper corpus at {self.corpus}")
        if self.reader_class is None:
            self.skipTest(f"Klipper reader unavailable: {self.reason}")

    def test_klipper_still_accepts_what_it_accepted_before(self):
        from tools.corpus_check import read_klipper

        failures = []
        for record in self.baseline["results"]:
            if not record.get("klipper", {}).get("ok"):
                continue
            path = self.corpus / record["file"]
            if not path.is_file():
                continue
            result = read_klipper(self.reader_class, path)
            if not result["ok"]:
                failures.append(f"{record['file']}: {result['error']}")
        self.assertEqual(failures, [], "Klipper rejected:\n" + "\n".join(failures))
