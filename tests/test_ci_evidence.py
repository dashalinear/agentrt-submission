"""Regression cases for incomplete, contradictory and historical measurements."""
import csv
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments import ci_check, real_llm_run


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results" / "raw"


class TestEvidence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def test_empty_input_is_failure(self):
        self.assertTrue(ci_check.check(self.base)[1])
        self.assertTrue(ci_check.check(self.base, load_only=True, smoke=True)[1])

    def test_historical_both_platforms_all_seeds(self):
        for folder in ("raw", "raw_linux"):
            lines, errors = ci_check.check(ROOT / "results" / folder, archived=True, reps=10, race_reps=300,
                                           with_load=True, approval=folder == "raw")
            self.assertFalse(errors, errors)
            self.assertTrue(any("Historical" in s for s in lines))

    def test_legacy_schema_cannot_pass_as_current(self):
        self.assertTrue(any("old event schema" in s for s in ci_check.check(ARCHIVE)[1]))

    def test_missing_recovery_case(self):
        for src in ARCHIVE.glob("recovery_*"):
            shutil.copyfile(src, self.base / src.name)
        rows = (self.base / "recovery_runs.csv").read_text().splitlines()
        (self.base / "recovery_runs.csv").write_text("\n".join(rows[:-1]) + "\n")
        with self.assertRaisesRegex(ValueError, "scenario/seed"):
            ci_check.validate_recovery(self.base, [], 10)

    def test_wrong_approval_count_or_restart_outcome(self):
        for src in ARCHIVE.glob("events_*"):
            shutil.copyfile(src, self.base / src.name)
        for file, field, invalid, expected in (
                ("events_e3_duplicates.csv", "applied", "0", "E3 delivery"),
                ("events_e6_restart_wait.csv", "final", "FAILED", "E6 restart")):
            with self.subTest(file=file):
                rows = ci_check.table(ARCHIVE / file)
                rows[0][field] = invalid
                with (self.base / file).open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                    writer.writeheader()
                    writer.writerows(rows)
                with self.assertRaisesRegex(ValueError, expected):
                    ci_check.validate_events(self.base, [], 300, archived=True)
                shutil.copyfile(ARCHIVE / file, self.base / file)

    def test_missing_transition_log_is_invalid(self):
        (self.base / "events_transitions.jsonl").write_text("")
        with self.assertRaisesRegex(ValueError, "missing or inconsistent"):
            ci_check.validate_history(self.base, {("e1", "job"): "SUCCEEDED"})

    def test_real_model_export_does_not_expose_endpoint(self):
        for name in ("https://example.invalid/v1", "test-token"):
            with patch.dict("os.environ", {"MODEL": name, "OPENAI_API_KEY": "test-token"}):
                self.assertEqual(real_llm_run.public_model_name(), "redacted")
