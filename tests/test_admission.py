"""Admission reservations and real cross-process step concurrency."""
from agentrt.config import Config
from agentrt.scheduler import make_policy
from agentrt.store import Rejected, StepCompletion, Store
from helpers import fast_cfg, spawn_worker, wait_for


def test_approval_keeps_both_admission_reservations_without_a_slot(tmp_path):
    cfg = Config(max_queue_size=2, max_queue_per_tenant=1, global_concurrency=1)
    s = Store(str(tmp_path / "s.db"), cfg)
    j, _ = s.create_job("one", "first")
    pol = make_policy(cfg)
    claim = s.claim_next("w:1", pol)
    assert s.complete_step(claim, StepCompletion({}, action="wait_approval",
                                                 job_updates={"approval_id": "id"})) == "ok"
    assert not s.conn.execute("SELECT 1 FROM step_runs WHERE ended_at IS NULL").fetchone()

    def reject(tenant, reason):
        try:
            s.create_job(tenant, "extra")
        except Rejected as e:
            assert e.reason == reason
        else:
            raise AssertionError("waiting job lost its admission reservation")

    reject("one", "tenant_queue_full")
    second, _ = s.create_job("two", "second")
    assert s.claim_next("w:2", pol)["job_id"] == second["job_id"]
    reject("three", "queue_full")
    assert s.create_job("one", "first")[1] is False
    r = s.submit_event(j["job_id"], "event", "approval", {"approval_id": "id"})
    assert r["outcome"] == "applied"
    assert r["returned_at"] >= r["committed_at"] >= r["received_at"]
    counts = s.counts()
    assert counts["WAITING_EVENT"] == 0 and counts["QUEUED"] == counts["RUNNING"] == 1
    assert s.claim_next("w:1", pol) is None
    assert s.cancel(j["job_id"])["outcome"] == "cancelled"
    assert s.create_job("one", "another")[1] is True


def test_limits_with_two_processes_same_worker_label(tmp_path):
    db, cfg_path, pub = (str(tmp_path / name) for name in ("jobs.db", "cfg.json", "pub.db"))
    cfg = fast_cfg(time_scale=0.1, worker_concurrency=1, global_concurrency=2, per_tenant_concurrency=1,
                   lease_timeout_s=20, heartbeat_interval_s=1)
    cfg.dump(cfg_path)
    store = Store(db, cfg)
    workers = []
    try:
        # Start each independent CLI before offering work. Each local pool has only one slot.
        for n in (1, 2):
            workers.append(spawn_worker(db, cfg_path, "same", publisher_db=pub))
            wait_for(lambda: store.conn.execute(
                "SELECT COUNT(DISTINCT pid) FROM workers WHERE ready_at IS NOT NULL").fetchone()[0] == n)
        for i in range(24):
            store.create_job("abc"[i % 3], str(i), params={"require_approval": False})
        wait_for(lambda: store.counts()["SUCCEEDED"] == 24, timeout=30)
        rows = store.conn.execute("SELECT worker,tenant_id,started_at,ended_at,outcome FROM step_runs").fetchall()
        assert len({r["worker"] for r in rows}) == 2
        assert all(r["outcome"] == "ok" for r in rows)
    finally:
        for p in workers:
            if p.poll() is None:
                p.kill()
            p.wait(timeout=10)

    def peak(tenant=None):
        events = [(r[field], delta) for r in rows if tenant is None or r["tenant_id"] == tenant
                  for field, delta in (("started_at", 1), ("ended_at", -1))]
        current = highest = 0
        for _, change in sorted(events):
            current += change
            highest = max(current, highest)
        assert current == 0
        return highest

    assert peak() == 2
    for tenant in "abc":
        assert peak(tenant) == 1
