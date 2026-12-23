"""Keep run classification and cost assumptions explicit without calling a model."""
import unittest
from unittest.mock import patch
from experiments.exp_recovery import real_prices, validate_real_recovery


class ExperimentBoundaries(unittest.TestCase):
    def test_only_explicit_prices_support_an_estimate(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(real_prices())
        with patch.dict("os.environ", PRICE_PER_1K_PROMPT="0", PRICE_PER_1K_COMPLETION="0"):
            self.assertEqual(real_prices(), (0, 0))
        with patch.dict("os.environ", PRICE_PER_1K_PROMPT="0.5", PRICE_PER_1K_COMPLETION="2"):
            self.assertEqual(real_prices(), (0.5, 2))
        with patch.dict("os.environ", PRICE_PER_1K_PROMPT="nan", PRICE_PER_1K_COMPLETION="2"):
            with self.assertRaises(ValueError):
                real_prices()

    def test_incomplete_or_unexercised_fault_must_fail(self):
        cases = ["baseline", "s2b_kill_during_llm_restart", "s3a_crash_after_publish"]
        rows = [dict(case=name, rep=0, final_state="SUCCEEDED", publish_logical=1,
                     checkpointed_step_reexecuted=0, logical_duplicates=0, repeated_llm_calls=1,
                     unknown_outcome_calls=1, publish_physical=2) for name in cases]
        validate_real_recovery(rows, cases, 1)
        with self.assertRaises(ValueError):
            validate_real_recovery(rows[:2], cases, 1)
        for index, key, value in [(0, "final_state", "FAILED"), (1, "unknown_outcome_calls", 0),
                                  (1, "repeated_llm_calls", 0), (2, "publish_physical", 1),
                                  (0, "publish_logical", 0), (2, "logical_duplicates", 1)]:
            with self.subTest(field=key), patch.dict(rows[index], {key: value}):
                with self.assertRaises(ValueError):
                    validate_real_recovery(rows, cases, 1)

