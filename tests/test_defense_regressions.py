"""Interleavings and input boundaries found during the defense audit."""
import asyncio
import tempfile
import unittest
from pathlib import Path

from agentrt.config import Config
from agentrt.runtime import build_worker
from agentrt.store import Store
from helpers import run_until


class DefenseRegressions(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = str(Path(folder.name) / "state.db")
        steps = ("fetch_documents", "extract", "draft", "decide", "save_report", "publish")
        cfg = Config(sim={"short": dict.fromkeys(steps, 0)}, poll_interval_s=0.003)
        self.worker = build_worker(self.db, cfg, "test")
        self.addCleanup(self.worker.publisher.svc.conn.close)
        self.store = self.worker.store
        self.addCleanup(self.store.close)

    async def publish_claim(self):
        job, _ = self.store.create_job("A", params={"require_approval": False}, limits={"deadline_s": 2})
        self.worker._wake = asyncio.Event()
        for _ in range(5):
            claim = self.store.claim_next(self.worker.incarnation, self.worker.policy)
            await self.worker._execute(claim)
        claim = self.store.claim_next(self.worker.incarnation, self.worker.policy)
        self.assertEqual((claim["job_id"], claim["next_step"]), (job["job_id"], "publish#0"))
        return claim

    async def test_cancel_during_local_preparation_prevents_send(self):
        claim = await self.publish_claim()

        async def cancel_before_send(_):
            self.store.cancel(claim["job_id"])

        self.worker.agent._work = cancel_before_send
        await self.worker._execute(claim)
        self.assertEqual(self.worker.publisher.svc.stats()["physical_publish_requests"], 0)
        self.assertEqual(self.store.get_job(claim["job_id"])["state"], "CANCELLED")
        self.assertIn("compensate.retract_publication", [m["topic"] for m in self.store.pending_outbox()])

    async def test_deadline_before_send_closes_attempt_without_timer(self):
        claim = await self.publish_claim()
        # Keep the lease valid while crossing only the deadline.
        self.assertLess(claim["deadline"], claim["lease_expires_at"])

        async def expire_before_send(_):
            self.store.now = lambda: claim["deadline"]

        self.worker.agent._work = expire_before_send
        await self.worker._execute(claim)
        self.assertEqual(self.worker.publisher.svc.stats()["physical_publish_requests"], 0)
        self.assertEqual(self.store.get_job(claim["job_id"])["state"], "TIMED_OUT")
        self.assertIsNone(self.store.conn.execute("SELECT id FROM step_runs WHERE ended_at IS NULL").fetchone())

    async def test_cancel_after_receiver_commit_still_compensates(self):
        claim = await self.publish_claim()
        send = self.worker.publisher.publish

        async def cancel_before_return(key, body):
            response = await send(key, body)
            self.store.cancel(claim["job_id"])
            return response

        self.worker.publisher.publish = cancel_before_return
        await self.worker._execute(claim)
        stats = self.worker.publisher.svc.stats()
        self.assertEqual((stats["physical_publish_requests"], stats["retracted"], stats["active_publications"]),
                         (1, 1, 0))
        self.assertEqual(self.store.get_job(claim["job_id"])["state"], "CANCELLED")
        self.assertIn("compensate.retract_publication", [m["topic"] for m in self.store.pending_outbox()])

    async def test_worker_step_timeout_is_retried_and_then_exhausted(self):
        self.worker.cfg.sim["short"]["fetch_documents"] = 0.15
        self.worker.cfg.backoff_base_s = 0.02
        job, _ = self.store.create_job("tenant", limits={"step_timeout_s": 0.02, "max_attempts": 2})
        await run_until(self.worker, lambda: self.store.get_job(job["job_id"])["state"] == "FAILED")
        self.assertIn("step timeout", self.store.get_job(job["job_id"])["error"])
        attempts = self.store.conn.execute("SELECT outcome FROM step_runs").fetchall()
        self.assertEqual([r[0] for r in attempts], ["transient_error", "transient_error"])

    async def test_decision_preflight_includes_system_message_and_exact_limit(self):
        params = {"decide_mode": "llm", "require_approval": False, "max_output_tokens": 10}
        # Derive the limit from this simulator's prompt and reply instead of
        # assuming its exact wording stays constant across Python versions.
        self.worker._wake = asyncio.Event()

        async def execute(budget):
            job, _ = self.store.create_job("A", params=params, limits={"max_tokens": budget})
            for _ in range(7):
                claim = self.store.claim_next(self.worker.incarnation, self.worker.policy)
                if claim is None:
                    break
                await self.worker._execute(claim)
            return self.store.get_job(job["job_id"])

        baseline = await execute(20_000)
        usage = baseline["tokens_used"]
        self.assertEqual(baseline["state"], "SUCCEEDED")
        too_small = await execute(usage - 1)
        self.assertEqual(too_small["state"], "FAILED")
        self.assertIn("BudgetExceeded", too_small["error"])
        self.assertIsNone(self.store.step_result(too_small["job_id"], "decide#0"))
        self.assertLess(too_small["tokens_used"], usage)
        self.assertEqual(self.worker.publisher.svc.stats()["physical_publish_requests"], 1)
        exact = await execute(usage)
        self.assertEqual((exact["state"], exact["tokens_used"]), ("SUCCEEDED", usage))

    async def test_provider_usage_overrun_never_advances_or_publishes(self):
        from agentrt.llm import LLMResult

        async def oversized(*args, **kwargs):
            return LLMResult("result", 999, 2, "stub", 0)

        self.worker.agent.llm.complete = oversized
        job, _ = self.store.create_job("A", params={"require_approval": False}, limits={"max_tokens": 1000})
        jid = job["job_id"]
        await run_until(self.worker, lambda: self.store.get_job(jid)["state"] in ("SUCCEEDED", "FAILED"))
        actual = self.store.get_job(jid)
        self.assertEqual((actual["state"], actual["tokens_used"]), ("FAILED", 1001))
        self.assertIn("BudgetExceeded", actual["error"])
        self.assertIsNone(self.store.step_result(jid, "draft#0.0"))
        self.assertEqual(self.worker.publisher.svc.stats()["physical_publish_requests"], 0)
        self.assertEqual(self.store.conn.execute("SELECT outcome FROM step_runs ORDER BY id DESC").fetchone()[0],
                         "budget_exceeded")

    async def test_decision_accepts_only_one_label_and_preserves_simulation_key(self):
        from agentrt.llm import LLMResult

        params = {"require_approval": False, "decide_mode": "llm", "min_docs": 5, "simulation_key": "seed-11"}
        job, _ = self.store.create_job("A", params=params)
        job.update(next_step="decide#0", attempt=1)

        async def answer(prompt, *, meta, **kwargs):
            self.assertEqual(meta.simulation_key, "seed-11")
            return LLMResult(text, 20, 1, "stub", 0)

        self.worker.agent.llm.complete = answer
        for text in ("DO NOT FINISH", "CALL_TOOL or FINISH", "UNFINISHED", "  finish.\n"):
            result = (await self.worker.agent.step_decide(job, "0")).result
            expected = ("finish", "llm") if text.strip() == "finish." else ("call_tool", "fallback_unparseable")
            self.assertEqual((result["action"], result["decision_source"]), expected)

    def test_status_uses_one_read_snapshot_across_competing_write(self):
        job, _ = self.store.create_job("A")
        jid = job["job_id"]
        other = Store(self.db, init=False)
        self.addCleanup(other.close)
        read_steps = self.store.step_results

        def cancel_between_reads(job_id):
            self.assertEqual(other.cancel(job_id)["outcome"], "cancelled")
            return read_steps(job_id)

        self.store.step_results = cancel_between_reads
        status = self.store.status(jid)
        self.assertNotIn("lease_token", status)
        self.assertEqual((status["state"], status["version"]), ("QUEUED", 1))
        self.assertEqual(status["transitions"][-1]["version"], status["version"])
        self.assertFalse(self.store.conn.in_transaction)
        self.store.step_results = read_steps
        self.assertEqual(self.store.status(jid, history=False)["state"], "CANCELLED")
        self.assertIsNone(self.store.status("missing"))
        self.assertFalse(self.store.conn.in_transaction)

    def test_new_weight_applies_to_future_quanta_on_restart(self):
        from agentrt.scheduler import make_policy
        from agentrt.store import StepCompletion

        self.store.create_job("A")
        claim = self.store.claim_next("w", make_policy(Config()))
        self.store.complete_step(claim, StepCompletion({}, next_step="extract#0"))
        self.store.close()
        for weights, expected in (({"A": 3.0}, 3.0), ({}, 1.0)):
            store = Store(self.db, Config(tenant_weights=weights))
            self.addCleanup(store.close)
            claim = store.claim_next("w", make_policy(store.cfg))
            self.assertEqual(store.conn.execute("SELECT weight FROM scheduler").fetchone()[0], expected)
            self.assertGreater(store.conn.execute("SELECT served_work FROM scheduler").fetchone()[0], 0)
            store.complete_step(claim, StepCompletion({}, next_step="draft#0.0"))
            store.close()

    def test_invalid_controls_rejected_before_registration(self):
        for limits in ({"max_token": 10}, {"max_attempts": 0}, {"max_steps": -1},
                       {"step_timeout_s": "slow"}, {"deadline_s": float("inf")}, {"max_tokens": True}):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                self.store.create_job("A", limits=limits)
        for params in ({"require_approval": "false"}, {"max_output_tokens": -700}, {"decide_mode": "raw"}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                self.store.create_job("A", params=params)
        self.assertEqual(self.store.counts()["QUEUED"], 0)
        first, _ = self.store.create_job("A", "k", limits={"max_tool_calls": 0, "max_revisions": 0})
        replay, created = self.store.create_job("A", "k", limits={"max_attempts": 0})
        self.assertFalse(created)
        self.assertEqual(replay["job_id"], first["job_id"])

    def test_invalid_profile_rejected_and_defaults_preserved(self):
        self.assertEqual(Config.from_dict({}), Config())
        self.assertEqual(Config.from_dict(Config().to_dict()), Config())
        for profile in ({"time_scale": 0}, {"global_concurrency": -1}, {"tenant_weights": {"A": 0}},
                        {"max_queue_per_user": 2}, {"max_queue_size": True}, {"outbox_max_attempts": None}):
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                Config.from_dict(profile)

    async def test_unexpected_heartbeat_failure_stops_worker_and_permits_recovery(self):
        def fail_renewal(*args):
            raise RuntimeError("injected renewal failure")

        self.worker.cfg.heartbeat_interval_s = 0.01
        self.worker.cfg.sim["short"]["fetch_documents"] = 10
        self.store.heartbeat = fail_renewal
        job, _ = self.store.create_job("A")
        with self.assertRaisesRegex(RuntimeError, "step heartbeat failed") as raised:
            await asyncio.wait_for(self.worker.run(), timeout=3)
        self.assertIn("injected renewal failure", str(raised.exception.__cause__))
        abandoned = self.store.get_job(job["job_id"])
        self.assertEqual(abandoned["state"], "RUNNING")
        self.store.now = lambda: abandoned["lease_expires_at"] + 0.001
        self.assertEqual(self.store.reap_expired(), [job["job_id"]])
        self.assertEqual(self.store.get_job(job["job_id"])["state"], "QUEUED")

    def test_missing_usage_is_estimated_but_reported_zero_is_preserved(self):
        from agentrt.errors import PermanentError
        from agentrt.llm import _usage_count, estimate_tokens

        prompt = "Reply with one word only." + "Decide."
        self.assertEqual(_usage_count({}, "prompt_tokens", prompt), estimate_tokens(prompt))
        self.assertEqual(_usage_count({"completion_tokens": 0}, "completion_tokens", ""), 0)
        with self.assertRaises(PermanentError):
            _usage_count({"prompt_tokens": -77}, "prompt_tokens", prompt)
