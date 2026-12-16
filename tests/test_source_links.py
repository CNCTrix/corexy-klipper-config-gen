"""Keep the provenance links in data/*.json alive."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from datetime import date
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import check_sources


def write_catalog(directory: Path, payload: dict, name: str = "boards.json") -> Path:
    (directory / name).write_text(json.dumps(payload), encoding="utf-8")
    return directory


def fake_fetcher(statuses: dict[str, int], default: tuple[int | None, str] = (None, "boom")):
    def fetch(url, **kwargs):
        status = statuses.get(url)
        if status is None:
            return default
        return status, ""

    return fetch


class WriteStatusTests(unittest.TestCase):
    def test_status_records_the_date_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_catalog(
                Path(tmp),
                {"boards": [{"id": "a", "sources": ["https://example.test/ok"]}]},
            )
            status = Path(tmp) / "status.json"
            code = check_sources.main(
                ["--data-dir", tmp, "--write-status", str(status)],
                fetcher=fake_fetcher({"https://example.test/ok": 200}),
            )
            document = json.loads(status.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertRegex(document["checked"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(document["urls"], 1)
        self.assertEqual(document["ok"], 1)
        self.assertEqual(document["problems"], [])

    def test_a_dead_link_is_written_and_still_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_catalog(
                Path(tmp),
                {"boards": [{"id": "a", "sources": ["https://example.test/gone"]}]},
            )
            status = Path(tmp) / "status.json"
            code = check_sources.main(
                ["--data-dir", tmp, "--write-status", str(status)],
                fetcher=fake_fetcher({"https://example.test/gone": 404}),
            )
            document = json.loads(status.read_text(encoding="utf-8"))
        self.assertEqual(code, 1)
        self.assertEqual(document["dead"], 1)
        self.assertEqual(len(document["problems"]), 1)


class CollectSourcesTests(unittest.TestCase):
    def test_urls_and_reference_files_are_separated_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_catalog(
                Path(tmp),
                {
                    "boards": [
                        {"id": "a", "sources": ["https://example.test/x", "reference/a.cfg"]},
                        {"id": "b", "sources": ["https://example.test/x"]},
                    ]
                },
            )
            urls, paths = check_sources.collect_sources(tmp)
        self.assertEqual(list(urls), ["https://example.test/x"])
        self.assertEqual(sorted(urls["https://example.test/x"]), ["data/boards.json:a", "data/boards.json:b"])
        self.assertEqual(list(paths), ["reference/a.cfg"])

    def test_singular_source_and_temperature_source_are_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_catalog(
                Path(tmp),
                {
                    "motors": [
                        {
                            "id": "a",
                            "source": "https://example.test/part",
                            "temperature_source": "https://example.test/thermal",
                        },
                        {"id": "b", "source": "community designs"},
                    ]
                },
            )
            urls, paths = check_sources.collect_sources(tmp)
        self.assertIn("https://example.test/part", urls)
        self.assertIn("https://example.test/thermal", urls)
        self.assertEqual(paths, {})

    def test_nested_sources_are_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_catalog(
                Path(tmp),
                {"boards": [{"id": "a", "docs": {"links": [{"sources": ["https://example.test/deep"]}]}}]},
            )
            urls, _ = check_sources.collect_sources(tmp)
        self.assertIn("https://example.test/deep", urls)

    def test_committed_catalogs_have_no_missing_reference_files(self):
        urls, paths = check_sources.collect_sources(ROOT / "data")
        self.assertGreater(len(urls), 0, "expected at least one URL source in data/*.json")
        self.assertEqual(check_sources.missing_references(paths), [])


class AllowlistTests(unittest.TestCase):
    def test_missing_file_allows_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(check_sources.load_allowlist(Path(tmp) / "absent.json"), {})

    def test_hosts_are_normalised(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "allow.json"
            path.write_text(
                json.dumps({"allow": [{"host": "WWW.Example.test", "reason": "blocks bots"}]}),
                encoding="utf-8",
            )
            allowlist = check_sources.load_allowlist(path)
        self.assertEqual(
            allowlist,
            {"example.test": {"reason": "blocks bots", "review_after": None}},
        )

    def test_review_after_is_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "allow.json"
            path.write_text(
                json.dumps(
                    {"allow": [{"host": "e.test", "reason": "blocks bots", "review_after": "not-a-date"}]}
                ),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                check_sources.load_allowlist(path)

    def test_entry_without_host_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "allow.json"
            path.write_text(json.dumps({"allow": [{"reason": "oops"}]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                check_sources.load_allowlist(path)


class ClassifyTests(unittest.TestCase):
    def test_success_is_ok(self):
        self.assertEqual(check_sources.classify("https://e.test/a", 200, "", {}), ("ok", ""))

    def test_gone_page_is_dead(self):
        self.assertEqual(check_sources.classify("https://e.test/a", 404, "", {}), ("dead", "HTTP 404"))
        self.assertEqual(check_sources.classify("https://e.test/a", 410, "", {}), ("dead", "HTTP 410"))

    def test_allowlist_does_not_excuse_a_gone_page(self):
        state, _ = check_sources.classify(
            "https://e.test/a", 404, "", {"e.test": {"reason": "blocks bots", "review_after": None}}
        )
        self.assertEqual(state, "dead")

    def test_bot_block_needs_the_allowlist(self):
        self.assertEqual(
            check_sources.classify("https://e.test/a", 403, "", {})[0], "blocked"
        )
        state, detail = check_sources.classify(
            "https://www.e.test/a",
            403,
            "",
            {"e.test": {"reason": "blocks bots", "review_after": None}},
        )
        self.assertEqual((state, detail), ("allowed", "blocks bots"))

    def test_network_failure_is_unreachable(self):
        state, detail = check_sources.classify("https://e.test/a", None, "URLError: timed out", {})
        self.assertEqual(state, "unreachable")
        self.assertIn("timed out", detail)

    def test_allowlisted_host_may_be_unreachable(self):
        state, _ = check_sources.classify(
            "https://e.test/a",
            None,
            "URLError: timed out",
            {"e.test": {"reason": "slow", "review_after": None}},
        )
        self.assertEqual(state, "allowed")

    def test_expired_allowance_fails(self):
        state, detail = check_sources.classify(
            "https://e.test/a",
            403,
            "",
            {"e.test": {"reason": "blocks bots", "review_after": date(2020, 1, 1)}},
            today=date(2021, 1, 1),
        )
        self.assertEqual(state, "expired")
        self.assertIn("expired on 2020-01-01", detail)

    def test_allowance_not_yet_expired_passes(self):
        state, _ = check_sources.classify(
            "https://e.test/a",
            403,
            "",
            {"e.test": {"reason": "blocks bots", "review_after": date(2030, 1, 1)}},
            today=date(2021, 1, 1),
        )
        self.assertEqual(state, "allowed")


class RunTests(unittest.TestCase):
    def make_catalog(self, tmp: str, sources: list[str]) -> tuple[Path, Path]:
        directory = write_catalog(
            Path(tmp), {"boards": [{"id": "a", "sources": sources}]}, "catalog.json"
        )
        return directory, Path(tmp) / "allow.json"

    def run_main(self, catalog: Path, allowlist: Path, statuses: dict[str, int], *extra: str):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = check_sources.main(
                ["--data-dir", str(catalog), "--allowlist", str(allowlist), *extra],
                fetcher=fake_fetcher(statuses),
            )
        return code, out.getvalue()

    def test_dead_link_fails_the_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog, allowlist = self.make_catalog(tmp, ["https://ok.test/a", "https://dead.test/b"])
            code, output = self.run_main(
                catalog, allowlist, {"https://ok.test/a": 200, "https://dead.test/b": 404}
            )
        self.assertEqual(code, 1)
        self.assertIn("https://dead.test/b", output)

    def test_all_links_answering_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog, allowlist = self.make_catalog(tmp, ["https://ok.test/a", "https://ok.test/b"])
            code, output = self.run_main(
                catalog, allowlist, {"https://ok.test/a": 200, "https://ok.test/b": 204}
            )
        self.assertEqual(code, 0, output)
        self.assertIn("2 ok", output)

    def test_allowlisted_bot_block_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog, allowlist = self.make_catalog(tmp, ["https://blocked.test/a"])
            allowlist.write_text(
                json.dumps({"allow": [{"host": "blocked.test", "reason": "blocks bots"}]}),
                encoding="utf-8",
            )
            code, output = self.run_main(catalog, allowlist, {"https://blocked.test/a": 403})
        self.assertEqual(code, 0, output)
        self.assertIn("1 allowlisted", output)

    def test_unlisted_bot_block_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog, allowlist = self.make_catalog(tmp, ["https://blocked.test/a"])
            code, output = self.run_main(catalog, allowlist, {"https://blocked.test/a": 403})
        self.assertEqual(code, 1)
        self.assertIn("blocked", output)

    def test_expired_allowance_fails_the_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog, allowlist = self.make_catalog(tmp, ["https://blocked.test/a"])
            allowlist.write_text(
                json.dumps(
                    {
                        "allow": [
                            {
                                "host": "blocked.test",
                                "reason": "blocks bots",
                                "review_after": "2020-01-01",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            code, output = self.run_main(
                catalog, allowlist, {"https://blocked.test/a": 403}
            )
        self.assertEqual(code, 1)
        self.assertIn("expired", output)

    def test_missing_reference_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog, allowlist = self.make_catalog(tmp, ["reference/not-there.cfg"])
            code, output = self.run_main(catalog, allowlist, {})
        self.assertEqual(code, 1)
        self.assertIn("reference/not-there.cfg", output)

    def test_list_mode_does_not_fetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog, allowlist = self.make_catalog(tmp, ["https://ok.test/a"])

            def explode(url, **kwargs):
                raise AssertionError("--list must not fetch")

            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = check_sources.main(
                    ["--data-dir", str(catalog), "--allowlist", str(allowlist), "--list"],
                    fetcher=explode,
                )
        self.assertEqual(code, 0)
        self.assertIn("https://ok.test/a", out.getvalue())


if __name__ == "__main__":
    unittest.main()
