"""Repository hygiene: tracked files must not carry stray carriage returns.

A CR that is part of a CRLF line ending is harmless because git normalises it,
but a CR that is followed by another CRLF (``\r\r\n``) survives normalisation
as a literal character. It then shows up in every later diff of that file, and
because git re-adds a CR on checkout, the file stays broken on every machine.
``docs/app.js`` and ``tests/browser/form.spec.js`` both drifted that way, so
this test reads the staged/committed blobs and fails if any text file has a CR,
and a second test keeps the ``.gitattributes`` rule for shell, JS, Python and
markdown in place so checkouts stay on LF.
"""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Every text type the repository tracks; the tests below keep them on LF.
LF_PATTERNS = (
    "*.sh", "*.js", "*.py", "*.md", "*.json", "*.yml", "*.yaml", "*.cfg",
    "*.txt", "*.html", "*.css", ".gitignore", "LICENSE", ".gitattributes",
    "docs/.nojekyll",
)


class LineEndingTests(unittest.TestCase):
    def test_tracked_text_files_carry_no_stray_carriage_returns(self):
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        result = subprocess.run(
            ["git", "grep", "-I", "--cached", "-l", "-F", "\r"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        # 0 = matches found, 1 = none; anything else means this is not a git
        # checkout (an unpacked archive), where the check cannot run.
        if result.returncode not in (0, 1):
            self.skipTest(f"git grep is unavailable here: {result.stderr.strip()}")
        offenders = [line for line in result.stdout.splitlines() if line]
        self.assertEqual(
            offenders,
            [],
            "these tracked files contain a carriage return that is not a line"
            " ending, so every edit produces a whole-file diff; save them with LF"
            " (`.gitattributes` pins every text type to LF)",
        )


    def test_gitattributes_pins_text_files_to_lf(self):
        rules = {}
        for line in (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and not line.lstrip().startswith("#"):
                rules[parts[0]] = set(parts[1:])
        for pattern in LF_PATTERNS:
            attributes = rules.get(pattern, set())
            self.assertIn(
                "text",
                attributes,
                f"{pattern} needs a text rule so git normalises it on commit",
            )
            self.assertIn(
                "eol=lf",
                attributes,
                f"{pattern} needs eol=lf so every checkout is on LF",
            )

    def test_every_tracked_text_file_is_covered_by_an_lf_rule(self):
        rules = {}
        for line in (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and not line.lstrip().startswith("#"):
                rules[parts[0]] = set(parts[1:])
        tracked = subprocess.run(
            ["git", "ls-files"], cwd=str(ROOT), capture_output=True, text=True
        ).stdout.split()
        if not tracked:
            self.skipTest("not a git checkout")
        uncovered = []
        for name in tracked:
            covered = any(
                (pattern == name) or (pattern.startswith("*.") and name.endswith(pattern[1:]))
                for pattern, attributes in rules.items()
                if "eol=lf" in attributes
            )
            suffix = Path(name).suffix
            if suffix in {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip"}:
                continue
            if not covered:
                uncovered.append(name)
        self.assertEqual(
            uncovered,
            [],
            "these tracked files are not pinned to LF, so Windows can check them"
            " out as CRLF; add a rule to .gitattributes",
        )


if __name__ == "__main__":
    unittest.main()
