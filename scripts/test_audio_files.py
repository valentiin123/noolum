#!/usr/bin/env python3
"""The lock holds every sound Audio.swift asks for, and the check really fails.
`python3 scripts/test_audio_files.py`."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "audio"))
import files  # noqa: E402


class Sounds(unittest.TestCase):
    def test_lock_covers_the_app(self):
        swift = (ROOT / "app/Sources/Audio.swift").read_text()
        locked = set(json.loads(files.LOCK.read_text())["files"])
        for zone in ("village", "forest", "water", "night"):
            self.assertIn(f"mus_{zone}.m4a", locked)
        for name in ("wind", "stream", "fire", "crickets", "leaves"):
            self.assertIn(f"amb_{name}.m4a", locked)
        banks = re.findall(r'"(\w+)"', swift.split("static let banks = [")[1].split("]")[0])
        self.assertEqual(len(banks), 25)
        for bank in banks:
            # The app stops at the first gap in the numbering.
            takes = sorted(int(n[len(bank) + 1:-4]) for n in locked if re.fullmatch(bank + r"_\d+\.m4a", n))
            self.assertTrue(takes, bank)
            self.assertEqual(takes, list(range(len(takes))), bank)
        self.assertEqual(len(locked), 144)

    def test_check_fails(self):
        with tempfile.TemporaryDirectory() as d:
            want = {"a.m4a": files.digest(b"a"), "b.m4a": files.digest(b"b")}
            (Path(d) / "a.m4a").write_bytes(b"x")
            (Path(d) / "c.m4a").write_bytes(b"c")
            self.assertEqual(files.problems(d, want), ["missing b.m4a", "not locked c.m4a", "changed a.m4a"])
            with self.assertRaises(SystemExit):
                files.check(d, want)


if __name__ == "__main__":
    unittest.main()
