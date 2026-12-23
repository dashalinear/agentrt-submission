"""Regression cases for a stale worker, independent of exact code line numbers."""
from contextlib import contextmanager
from unittest.mock import patch

from agentrt.config import Config
from agentrt.db import tx
from agentrt.scheduler import make_policy
from agentrt.store import StepCompletion, Store


def test_owner_changes_between_claim_commit_and_caller_resuming(tmp_path):
    """Simulate a pause after COMMIT. Never let run 1 borrow run 2's lease."""
    db = str(tmp_path / "jobs.db")
    first = Store(db)
    second = Store(db, init=False)
    initial, _ = first.create_job("t")
    policy = make_policy(first.cfg)
    replacement = []

    @contextmanager
    def pause_after_commit(connection):
        with tx(connection) as c:
            yield c
        if connection is first.conn:
            until = second.get_job(initial["job_id"])["lease_expires_at"]
            second.now = lambda: until + 0.1
            assert second.reap_expired() == [initial["job_id"]]
            replacement.append(second.claim_next("B:1", policy))

    with patch("agentrt.store.tx", pause_after_commit):
        old = first.claim_next("A:1", policy)
    current, = replacement
    assert old["_run_id"] != current["_run_id"]
    assert old["lease_token"] != current["lease_token"]
    assert old["lease_owner"] == "A:1" and current["lease_owner"] == "B:1"
    assert first.complete_step(old, StepCompletion({"source": "old"}, next_step="extract#0")) == "fenced"
    assert second.complete_step(current, StepCompletion({"source": "new"}, next_step="extract#0")) == "ok"
    assert first.step_result(initial["job_id"], old["next_step"]) == {"source": "new"}


def test_mixed_attempt_identity_cannot_write_or_close_someone_elses_run(tmp_path):
    s = Store(str(tmp_path / "s.db"))
    a, _ = s.create_job("a")
    s.create_job("b")
    policy = make_policy(s.cfg)
    first, other = s.claim_next("w:1", policy), s.claim_next("w:2", policy)
    assert first["job_id"] == a["job_id"]
    assert not s.heartbeat(first["job_id"], first["lease_token"], other["_run_id"])
    for field in ("_run_id", "lease_token", "lease_owner"):
        mixed = dict(first, **{field: other[field]})
        assert s.complete_step(mixed, StepCompletion({}, next_step="extract#0")) == "fenced"
        assert s.fail_step(mixed, "late failure", transient=False) == "fenced"
        s.abort_attempt(mixed, "late")
    assert s.conn.execute("SELECT COUNT(*) FROM step_runs WHERE ended_at IS NULL").fetchone()[0] == 2
    for job in (first, other):
        assert s.heartbeat(job["job_id"], job["lease_token"], job["_run_id"])
        assert s.complete_step(job, StepCompletion({}, next_step="extract#0")) == "ok"


def test_reused_or_wildcard_worker_name_does_not_invalidate_live_attempt(tmp_path):
    s = Store(str(tmp_path / "s.db"))
    s.create_job("t")
    job = s.claim_next("wA:old", make_policy(s.cfg))
    for label in ("wA", "w_", "%"):
        assert not s.recover_own(label, label + ":new")
    assert s.heartbeat(job["job_id"], job["lease_token"], job["_run_id"])
    assert s.complete_step(job, StepCompletion({}, next_step="extract#0")) == "ok"


def test_expired_lease_cannot_be_extended_or_commit_even_before_reaper(tmp_path):
    s = Store(str(tmp_path / "s.db"))
    s.create_job("t")
    policy = make_policy(s.cfg)
    job = s.claim_next("w:1", policy)
    s.now = lambda: job["lease_expires_at"]
    assert not s.heartbeat(job["job_id"], job["lease_token"], job["_run_id"])
    assert not s.is_owner(job["job_id"], job["lease_token"])
    assert s.complete_step(job, StepCompletion({}, next_step="extract#0")) == "fenced"
    assert s.get_job(job["job_id"])["state"] == "QUEUED"
    assert s.step_result(job["job_id"], job["next_step"]) is None
    again = s.claim_next("w:2", policy)
    assert again["attempt"] == 2 and again["next_step"] == job["next_step"]


def test_deadline_precedes_late_failure_and_recovery_exhaustion(tmp_path):
    for mode in ("permanent", "transient", "recovery"):
        s = Store(str(tmp_path / (mode + ".db")), Config(lease_timeout_s=3))
        s.create_job("t", limits={"deadline_s": 1, "max_attempts": 1})
        job = s.claim_next("w:1", make_policy(s.cfg))
        if mode == "recovery":
            s.now = lambda: job["lease_expires_at"] + 1
            assert s.reap_expired() == [job["job_id"]]
        else:
            s.now = lambda: job["deadline"]
            assert s.fail_step(job, "late", transient=mode == "transient") == "deadline"
        assert s.get_job(job["job_id"])["state"] == "TIMED_OUT"
        assert not s.conn.execute("SELECT 1 FROM step_runs WHERE ended_at IS NULL").fetchone()
