"""Verify the live demo against its SQLite and JSON evidence, without an HTTP service."""
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path

from demo.run import Show


class TestDefenseDemo(unittest.TestCase):
    def run_stage(self, stage, folder):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        base = Path(work.name)
        output = io.StringIO()
        with redirect_stdout(output):
            Show(base, stage, auto=True).run()
        return base / folder, output.getvalue()

    def assert_terminal(self, folder, output, states, active):
        with closing(sqlite3.connect(folder / "state.db")) as db:
            rows = db.execute("SELECT state, version FROM jobs").fetchall()
            self.assertCountEqual([state for state, _ in rows], states)
            for state, version in rows:
                self.assertIn(f"{state}  version={version}->{version}  active publications={active}", output)
            receipts = db.execute("SELECT state_before, state_after FROM event_receipts "
                                  "WHERE outcome = 'ignored_terminal'").fetchall()
            self.assertCountEqual(receipts, [(state, state) for state in states])
            self.assertEqual(db.execute("SELECT value FROM counters WHERE key='cancel_after_terminal'")
                             .fetchone(), (len(states),))
        with closing(sqlite3.connect(folder / "publisher.db")) as publisher:
            self.assertEqual(publisher.execute("SELECT COUNT(*) FROM publications WHERE retracted_at IS NULL")
                             .fetchone(), (active,))

    def test_worker_and_late_cancel_after_success(self):
        folder, output = self.run_stage("logs", "lifecycle")
        lines = (folder / "after.jsonl").read_text(encoding="utf-8").splitlines()
        start = next(row for row in map(json.loads, lines) if row["msg"] == "step start")
        self.assertTrue(start["worker"].startswith("after:"))
        for field in ("job_id", "worker", "step", "attempt"):
            self.assertIn(f"{field}={start[field]}", output)
        self.assertEqual(output.count("event_id=approval-1"), 2)
        self.assert_terminal(folder, output, ["SUCCEEDED"], 1)

    def test_late_approval_and_cancel_after_cancel_or_timeout(self):
        folder, output = self.run_stage("late", "late")
        self.assertEqual(output.count("approval=ignored_terminal cancel=already_terminal"), 2)
        self.assert_terminal(folder, output, ["CANCELLED", "TIMED_OUT"], 0)
