"""Independent acceptance regressions. Run with unittest or pytest."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import csv
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Barrier
import unittest

from agentrt.config import Config
from agentrt.scheduler import make_policy
from agentrt.store import Rejected, StepCompletion, Store
from experiments import ci_check

ROOT = Path(__file__).resolve().parents[1]
VERIFIED = ROOT / "results" / "verified"


class TestSubmission(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    @unittest.skipUnless(shutil.which("make"), "make is only needed for the convenience target")
    def test_test_target_propagates_exit_status(self):
        shutil.copyfile(ROOT / "Makefile", self.work / "Makefile")
        (self.work / "results").mkdir()
        for code in (0, 9):
            with self.subTest(code=code):
                stub = self.work / "interpreter"
                stub.write_text(f'#!/bin/sh\necho "invoked $@"\nexit {code}\n')
                stub.chmod(0o755)
                result = subprocess.run(["make", "test", "PY=./interpreter"], cwd=self.work,
                                        capture_output=True, text=True, timeout=20)
                self.assertIn("invoked -m pytest", result.stdout)
                self.assertEqual(result.returncode == 0, code == 0, result.stderr)

    def test_one_admission_position_stays_reserved_during_approval(self):
        cfg = Config(max_queue_size=1, global_concurrency=1)
        with closing(Store(str(self.work / "state.db"), cfg)) as store:
            job, _ = store.create_job("A", "1")
            claim = store.claim_next("worker", make_policy(cfg))
            step = StepCompletion({}, action="wait_approval", job_updates={"approval_id": "original"})
            self.assertEqual(store.complete_step(claim, step), "ok")
            self.assertEqual(store.counts()["WAITING_EVENT"], 1)
            for tenant in ("B", "C"):
                with self.assertRaises(Rejected) as exc:
                    store.create_job(tenant, "1")
                self.assertEqual(exc.exception.reason, "queue_full")
            event = store.submit_event(job["job_id"], "event", "approval", {"approval_id": "original"})
            self.assertEqual(event["outcome"], "applied")
            self.assertEqual(store.counts()["QUEUED"], 1)
            self.assertEqual(store.cancel(job["job_id"])["outcome"], "cancelled")
            self.assertTrue(store.create_job("B", "1")[1])

    def test_parallel_request_connections_on_disk(self):
        db = str(self.work / "parallel.db")
        Store(db).close()
        gate = Barrier(8, timeout=12)

        def create(_):
            gate.wait()
            with closing(Store(db, init=False)) as s:
                return s.create_job("tenant", "idempotency-key")

        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(create, range(8)))
        self.assertEqual(len({j["job_id"] for j, _ in outcomes}), 1)
        self.assertEqual(sum(created for _, created in outcomes), 1)

    def test_evidence_checker_rejects_wrong_p95_and_population(self):
        for path in VERIFIED.glob("events_*"):
            shutil.copyfile(path, self.work / path.name)
        for group, metric in (("e1", "p95"), ("e7", "n")):
            with self.subTest(group=group, metric=metric):
                data = json.loads((VERIFIED / "events_summary.json").read_text())
                target = data["e1"]["latency"][0] if group == "e1" else data["e7"]["by_state"]["RUNNING"]
                target[metric] += 1
                (self.work / "events_summary.json").write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, "distribution"):
                    ci_check.validate_events(self.work, [], 300, archived=False)

    def test_evidence_checker_rejects_missing_age_and_truncated_run(self):
        smoke = ROOT / "results" / "smoke"
        for path in smoke.glob("load_*"):
            shutil.copyfile(path, self.work / path.name)
        samples = ci_check.table(smoke / "load_timeseries.csv")
        for defect in ("age", "time"):
            with self.subTest(defect=defect):
                fields = list(samples[0])
                rows = samples
                if defect == "age":
                    fields.remove("oldest_job_age_light1_short_v")
                else:
                    rows = [r for r in samples if float(r["t_v"]) < 200]
                with (self.work / "load_timeseries.csv").open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(rows)
                self.assertTrue(ci_check.check(self.work, load_only=True, smoke=True)[1])
