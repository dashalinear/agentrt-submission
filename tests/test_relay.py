"""Outbox retries, durable deduplication and cancellation compensation."""
import json
import sqlite3

from agentrt.cli import main
from agentrt.config import Config
from agentrt.harness import ThreadWorker
from agentrt.publisher import FakePublisherService
from agentrt.store import Store
from helpers import fast_cfg, spawn_worker, wait_for


def message(store):
    job, _ = store.create_job("t")
    store.cancel(job["job_id"])
    return next(row["message_id"] for row in store.pending_outbox() if row["job_id"] == job["job_id"])


def test_delete_and_post_in_both_orders_survive_restart(tmp_path):
    path = str(tmp_path / "pub.db")
    svc = FakePublisherService(path)
    assert svc.publish("first", {})[0] == 201
    assert svc.retract("first")
    assert not svc.retract("late")
    svc.conn.close()
    svc = FakePublisherService(path)
    for key in ("first", "late"):
        assert not svc.retract(key)
        assert svc.publish(key, {})[0] == 410
    assert svc.stats()["logical_publications"] == 1
    assert svc.stats()["retracted"] == 1 and svc.stats()["active_publications"] == 0


def test_outbox_migration_preserves_pending_and_acked_rows(tmp_path):
    db = str(tmp_path / "old.db")
    c = sqlite3.connect(db)
    c.executescript("""
        CREATE TABLE outbox (
            message_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, topic TEXT NOT NULL,
            payload TEXT NOT NULL, created_at REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
            delivered_at REAL, next_try_at REAL NOT NULL DEFAULT 0, last_error TEXT
        );
        INSERT INTO outbox VALUES('pending','j','job.cancelled','{}',1,1024,NULL,0,'offline');
        INSERT INTO outbox VALUES('sent','k','job.succeeded','{}',1,1,1,0,NULL);
    """)
    c.close()
    for _ in range(2):
        s = Store(db)
        assert [x["message_id"] for x in s.pending_outbox()] == ["pending"]
        assert s.conn.execute("SELECT delivered_at FROM outbox WHERE message_id='sent'").fetchone()[0] == 1
        s.close()
    s = Store(db)
    assert not s.claim_outbox("pending")
    assert s.dead_letters()[0]["attempts"] == 1024
    assert 0 < s.backoff(1025) <= s.cfg.backoff_cap_s
    assert not s.retry_dead_letter("sent")


def test_outbox_crashed_send_is_counted_and_stale_ack_ignored(tmp_path):
    db = str(tmp_path / "s.db")
    cfg = Config(outbox_max_attempts=2)
    s = Store(db, cfg)
    other = Store(db, cfg, init=False)
    mid = message(s)
    first = s.claim_outbox(mid)
    assert first and other.claim_outbox(mid) is None
    clock = s.now() + cfg.lease_timeout_s + 0.1
    other.now = lambda: clock
    second = other.claim_outbox(mid)
    assert second and second != first
    s.outbox_delivered(mid, first)
    s.outbox_failed(mid, "stale", first)
    clock += cfg.lease_timeout_s + 0.1
    assert other.claim_outbox(mid) is None
    assert other.counts()["outbox_dead"] == 1
    assert other.retry_dead_letter(mid)
    third = other.claim_outbox(mid)
    assert third and third != second
    other.outbox_failed(mid, "stale", second)
    other.outbox_delivered(mid, third)
    assert not other.pending_outbox() and not other.dead_letters()
    assert s.conn.execute("SELECT attempts FROM outbox WHERE delivered_at IS NOT NULL").fetchone()[0] == 1


def test_failed_message_goes_to_dlq_without_blocking_healthy_messages(tmp_path):
    from agentrt.errors import TransientError

    cfg = fast_cfg(outbox_max_attempts=3)
    db = str(tmp_path / "s.db")
    s = Store(db, cfg)
    bad, good = message(s), message(s)
    attempts = []

    class Notifier:
        async def notify(self, key, topic, payload):
            attempts.append(key)
            if key == bad:
                raise TransientError("offline")
            return True

    with ThreadWorker(db, cfg, publisher_client=Notifier()):
        wait_for(lambda: s.counts()["outbox_dead"] == 1 and s.conn.execute(
            "SELECT delivered_at FROM outbox WHERE message_id=?", (good,)).fetchone()[0] is not None)
    assert attempts.count(bad) == cfg.outbox_max_attempts and attempts.count(good) == 1
    assert not s.pending_outbox()
    s.close()
    reopened = Store(db, cfg)
    dead, = reopened.dead_letters()
    assert dead["message_id"] == bad and dead["last_error"] == "offline"
    assert not reopened.retry_dead_letter(good)
    assert reopened.retry_dead_letter(bad) and not reopened.retry_dead_letter(bad)
    with ThreadWorker(db, cfg, publisher_db=db + ".pub"):
        wait_for(lambda: reopened.conn.execute(
            "SELECT COUNT(*) FROM outbox WHERE delivered_at IS NULL").fetchone()[0] == 0)
    assert not reopened.dead_letters()
    assert FakePublisherService(db + ".pub").stats()["logical_notifications"] == 1


def test_relay_crash_after_delivery_reuses_message_id(tmp_path):
    db, cfg_path, pub = (str(tmp_path / name) for name in ("jobs.db", "cfg.json", "pub.db"))
    cfg = fast_cfg(faults={"crash_after_outbox_send": True}, lease_timeout_s=15)
    cfg.dump(cfg_path)
    s = Store(db, cfg)
    mid = message(s)
    relay = spawn_worker(db, cfg_path, "one", publisher_db=pub)
    try:
        assert relay.wait(timeout=15) == 137
    finally:
        if relay.poll() is None:
            relay.kill()
            relay.wait(timeout=5)
    assert s.conn.execute("SELECT delivered_at FROM outbox WHERE message_id=?", (mid,)).fetchone()[0] is None
    cfg.faults.clear()
    with ThreadWorker(db, cfg, publisher_db=pub):
        wait_for(lambda: s.conn.execute("SELECT delivered_at FROM outbox WHERE message_id=?", (mid,)).fetchone()[0])
    stats = FakePublisherService(pub).stats()
    assert stats["physical_notifications"] == 2 and stats["logical_notifications"] == 1


def test_dlq_cli_retries_exactly_one_dead_message(tmp_path):
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch

    db = str(tmp_path / "s.db")
    s = Store(db, Config(outbox_max_attempts=1))
    first, second = message(s), message(s)
    for mid in (first, second):
        s.outbox_failed(mid, "failed", s.claim_outbox(mid))
    stream = StringIO()
    with patch("agentrt.cli.setup_logging"), redirect_stdout(stream):
        assert main(["dlq", "--db", db]) == 0
    assert {m["message_id"] for m in json.loads(stream.getvalue())} == {first, second}
    with patch("agentrt.cli.setup_logging"), redirect_stdout(StringIO()):
        assert main(["dlq", "--db", db, "--retry", first]) == 0
        assert main(["dlq", "--db", db, "--retry", first]) == 1
    assert [m["message_id"] for m in s.dead_letters()] == [second]
    assert [m["message_id"] for m in s.pending_outbox()] == [first]
