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
