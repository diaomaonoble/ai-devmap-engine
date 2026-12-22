"""Offline unit tests for AI DevMap Engine using the fictional OpenBookstore demo."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_ROOT = REPO_ROOT / "examples" / "open_bookstore"


class TestAIDevMapEngine(unittest.TestCase):
    def _run(self, *args: str) -> dict:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "devmap.py"), "--root", str(DEMO_ROOT), *args],
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        return json.loads(proc.stdout)

    def test_validate_context_impact_and_calibrate(self) -> None:
        v = self._run("validate")
        self.assertTrue(v["valid"], v)
        self.assertEqual(v["counts"]["entities"], 3)

        ctx = self._run("context", "--entity", "book")
        self.assertEqual(ctx["entity"]["id"], "entity.book")

        imp = self._run("impact", "entity.book.status_code")
        self.assertIn("op.checkout_book", imp["operations"])
        self.assertIn("rule.no_double_checkout", imp["rules"])

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "calibrated_candidate"
            cal = self._run("calibrate", "--dictionary", str(DEMO_ROOT / "sample_dictionary.json"), "--out", str(out_dir))
            self.assertEqual(cal["candidate_changes"], 1)
            self.assertEqual(cal["conflicts"], 0)
            self.assertTrue((out_dir / "calibration" / "report.json").is_file())


if __name__ == "__main__":
    unittest.main()
