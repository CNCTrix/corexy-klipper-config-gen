"""Keep docs/HARDWARE.md in step with data/*.json."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_compat


class CompatPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.boards = build_compat.load("boards.json")["boards"]
        cls.toolheads = build_compat.load("toolheads.json")["toolheads"]
        cls.adapters = build_compat.load("can_adapters.json")["adapters"]

    def test_page_matches_the_data(self):
        self.assertTrue(build_compat.TARGET.exists(), "docs/HARDWARE.md is missing")
        current = build_compat.TARGET.read_text(encoding="utf-8")
        self.assertEqual(
            current,
            build_compat.build(),
            "run python tools/build_compat.py after changing data/*.json",
        )

    def test_check_mode_accepts_the_committed_page(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build_compat.main(["--check"]), 0)

    def test_check_mode_fails_when_the_page_is_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            stale = Path(tmp) / "HARDWARE.md"
            stale.write_text("stale\n", encoding="utf-8")
            original = build_compat.TARGET
            build_compat.TARGET = stale
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(build_compat.main(["--check"]), 1)
            finally:
                build_compat.TARGET = original

    def test_every_option_is_listed(self):
        text = build_compat.build()
        for item in [*self.boards, *self.toolheads, *self.adapters]:
            self.assertIn(f"`{item['id']}`", text)

    def test_can_marking_follows_native_can_support(self):
        native = next(board for board in self.boards if build_compat.can_state(board) is True)
        without = next(board for board in self.boards if build_compat.can_state(board) is False)
        can_only = next(t for t in self.toolheads if t["connections"] == ["can"])
        usb_only = next(t for t in self.toolheads if t["connections"] == ["usb"])
        self.assertEqual(build_compat.matrix_cell(native, can_only), "CAN")
        self.assertEqual(build_compat.matrix_cell(without, can_only), "CAN*")
        self.assertEqual(build_compat.matrix_cell(without, usb_only), "USB")
        self.assertIn("required", build_compat.adapter_label(without))
        self.assertEqual(build_compat.adapter_label(native), "not needed")


if __name__ == "__main__":
    unittest.main()
