"""Regression checks for population labels and timing boundaries."""
import unittest
from experiments.make_report import expiry_window, stop_population


class TestReportScope(unittest.TestCase):
    def test_arrival_phase_is_distinct_from_expiry(self):
        def row(created, duration, phase="P2_burst", tenant="heavy"):
            return dict(policy="drr", tenant=tenant, job_class="short", state="TIMED_OUT",
                        phase=phase, created_v=created, e2e_v=duration)
        sample = [row(100, 50, "P1_below"), row(175, 60), row(180, 60),
                  row(200, 61), row(250, 40, "P3_recovery"), row(175, 40, tenant="light1")]
        self.assertEqual(expiry_window(sample, 150, 240), (2, 2))

    def test_observed_mix_instead_of_one_fixed_race(self):
        self.assertIn("0, 2, 1 jobs", stop_population(
            [{"cancel_in": s} for s in ("RUNNING", "RUNNING", "WAITING_EVENT")]))
        self.assertIn("1, 0, 0 jobs", stop_population([{"cancel_in": "QUEUED"}]))

