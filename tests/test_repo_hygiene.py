"""Repository hygiene: tracked files must not carry stray carriage returns.

A CR that is part of a CRLF line ending is harmless because git normalises it,
but a CR that is followed by another CRLF (``\r\r\n``) survives normalisation
as a literal character. It then shows up in every later diff of that file, and
because git re-adds a CR on checkout, the file stays broken on every machine.
``docs/app.js`` and ``tests/browser/form.spec.js`` both drifted that way, so
this test reads the staged/committed blobs and fails if any text file has a CR.
"""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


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
            " (`.gitattributes` keeps *.js and *.sh on LF)",
        )


if __name__ == "__main__":
    unittest.main()
