"""Portable, isolated, fail-closed AgentRT demo. Each worker is a separate CLI process."""
from __future__ import annotations

import argparse
import json
import os
import platform
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from agentrt.config import Config
from agentrt.publisher import FakePublisherService

STAGES = ("create", "restart", "approval", "logs", "late", "ack", "fairness", "admission")
CLI = [sys.executable, "-B", "-m", "agentrt.cli"]
ENV = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONUTF8="1", AGENTRT_LOG_LEVEL="INFO")
ENV.pop("AGENTRT_LOG_FILE", None)
TERMINAL = ("SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT")


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def check_until(fn, process, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        require(process.poll() is None, f"worker exited unexpectedly ({process.returncode})")
        value = fn()
        if value:
            return value
        time.sleep(0.02)
    raise TimeoutError(f"condition not met within {timeout}s")


class Scenario:
    """One runtime and one independent publisher DB. All job mutations go through the CLI."""
    def __init__(self, base, label, config="overload"):
        self.path = base / label
        self.path.mkdir()
        self.db = self.path / "state.db"
        self.pub = self.path / "publisher.db"
        self.config = ROOT / "configs" / f"demo_{config}.json"

    def cli(self, op, *args):
        env = dict(ENV, AGENTRT_LOG_FILE=str(self.path / "cli.jsonl"))
        result = subprocess.run([*CLI, op, "--db", self.db, *args], env=env, cwd=ROOT,
                                text=True, encoding="utf-8", capture_output=True, timeout=25)
        if result.returncode not in (0, 2):
            raise RuntimeError(f"{op}: {result.stderr[-500:] or result.stdout[-300:]}")
        # A parser error can also have exit code 2. Accept only the explicit rejection response.
        record = json.loads(result.stdout)
        require((result.returncode == 2) == (op == "create" and record.get("status") == "REJECTED"),
                f"unexpected exit from {op}: {result.returncode}")
        return record

    def create(self, tenant, key, job_class="short", approval=False, deadline=6000):
        return self.cli("create", "--config", self.config, "--tenant", tenant, "--key", key,
                        "--class", job_class, "--deadline", str(deadline),
                        *([] if approval else ["--no-approval"]))

    def event(self, job, event_id):
        return self.cli("event", job["job_id"], "--event-id", event_id,
                        "--approval-id", job["approval_id"], "--decision", "approve")["outcome"]

    def rows(self, query, *params, publisher=False):
        with closing(sqlite3.connect(self.pub if publisher else self.db, timeout=3)) as c:
            return c.execute(query, params).fetchall()

    def count(self, table, condition="1", *params, publisher=False):
        return self.rows(f"SELECT COUNT(*) FROM {table} WHERE {condition}", *params,
                         publisher=publisher)[0][0]

    @contextmanager
    def worker(self, name, pause_after_extract=False):
        config = self.config
        if pause_after_extract:
            # A large checkpoint barrier removes races with human timing. No manual DB edits.
            cfg = Config.load(config)
            cfg.faults = {"pause_after_step": {"extract": 120}}
            config = self.path / "checkpoint.json"
            cfg.dump(str(config))
        log = self.path / (name + ".jsonl")
        with (self.path / (name + ".stderr")).open("wb") as errors:
            proc = subprocess.Popen([*CLI, "worker", "--db", self.db, "--name", name,
                                     "--config", config, "--llm", "sim", "--publisher-db", self.pub,
                                     "--log-file", log], env=ENV, cwd=ROOT, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=errors)
            try:
                check_until(lambda: self.count("workers", "pid=? AND ready_at IS NOT NULL", proc.pid), proc)
                yield proc
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=10)

    def state(self, jid, state, proc):
        def reached():
            current = self.rows("SELECT state FROM jobs WHERE job_id=?", jid)[0][0]
            if current in TERMINAL and current != state:
                raise RuntimeError(f"expected {state}, got {current}")
            return current == state
        check_until(reached, proc)
        return self.cli("status", jid)

    def drain(self, proc):
        check_until(lambda: not self.count("outbox", "delivered_at IS NULL"), proc)

    def counts(self):
        requests = self.count("requests", "kind='publish'", publisher=True)
        logical = self.count("publications", publisher=True)
        return requests, logical

    def check_terminal(self, waiting, final, proc):
        """A new event ID exercises terminal handling, not the duplicate-event path."""
        state, jid = final["state"], waiting["job_id"]
        expected = 1 if state == "SUCCEEDED" else 0
        self.drain(proc)
        reply = self.event(waiting, "late-" + state)
        cancel = self.cli("cancel", jid)
        self.drain(proc)
        after = self.cli("status", jid)
        active = self.count("publications", "retracted_at IS NULL", publisher=True)
        require(reply == "ignored_terminal" and cancel["outcome"] == "already_terminal"
                and cancel["state"] == after["state"] == state
                and after["version"] == final["version"]
                and self.counts() == (expected, expected) and active == expected,
                f"late event or cancel changed {state} or its publication")
        print(f"  {state} -> approval={reply} cancel={cancel['outcome']}")
        print(f"  {after['state']}  version={final['version']}->{after['version']}  active publications={active}")


class Show:
    def __init__(self, base, stage, auto):
        self.base, self.stage, self.auto = base, stage, auto
        self.shown = 0

    def next(self, stage, title):
        if self.shown and not self.auto:
            input("  [Enter] continue  ")
        self.shown += 1
        print(f"\n[{STAGES.index(stage)+1}/8] {stage.upper()} | {title}")

    def lifecycle(self):
        s = Scenario(self.base, "lifecycle")
        self.next("create", "One tenant, one key")
        one = s.create("student", "report-1", approval=True)
        two = s.create("student", "report-1", approval=True)
        jid = one["job_id"]
        require(one["created"] and not two["created"] and jid == two["job_id"]
                and s.count("jobs") == 1, "duplicate create")
        print(f"  create #1 {jid} created=true")
        print(f"  create #2 {two['job_id']} created=false  jobs=1")
        if self.stage == "create":
            return

        self.next("restart", "Stop after extract COMMIT, start a different worker")
        with s.worker("before", pause_after_extract=True) as proc:
            check_until(lambda: s.count("step_results", "step_key='extract#0'"), proc)
            proc.kill()
            proc.wait(timeout=10)
        stopped = s.cli("status", jid)
        saved = sorted(stopped["steps_done"])
        require(stopped["state"] == "QUEUED" and saved == ["extract#0", "fetch_documents#0"],
                f"missed barrier: {saved}")
        print(f"  killed pid={proc.pid}  {stopped['state']}  checkpoints={','.join(saved)}")
        with s.worker("after") as proc:
            job = s.state(jid, "WAITING_EVENT", proc)
            attempts = Counter(x[0] for x in s.rows("SELECT step_key FROM step_runs"))
            open_runs = s.count("step_runs", "ended_at IS NULL")
            require(all(attempts[x] == 1 for x in saved) and open_runs == 0 and job["approval_id"],
                    "checkpoint repeated or waiting job holds slot")
            print(f"  new pid={proc.pid}  WAITING_EVENT  approval_id={job['approval_id']}")
            print(f"  fetch starts={attempts['fetch_documents#0']}  extract starts={attempts['extract#0']}  open runs={open_runs}")
            if self.stage == "restart":
                return

            self.next("approval", "Same event_id, same approval_id")
            results = [s.event(job, "approval-1") for _ in range(2)]
            require(results == ["applied", "duplicate"], f"event receipts: {results}")
            final = s.state(jid, "SUCCEEDED", proc)
            s.drain(proc)
            moved = s.count("transitions", "src='WAITING_EVENT' AND dst='QUEUED'")
            physical, logical = s.counts()
            require((moved, physical, logical) == (1, 1, 1), "approval count mismatch")
            print(f"  approval-1: {results[0]} -> {results[1]}  transitions={moved}")
            print(f"  SUCCEEDED  publish requests={physical}  logical={logical}")
            s.check_terminal(job, final, proc)
        if self.stage == "approval":
            return

        self.next("logs", "Correlate actual JSON records by job_id")
        for file, msg in [("after", "step start"), ("cli", "event applied"), ("cli", "event duplicate")]:
            lines = (s.path / (file + ".jsonl")).read_text(encoding="utf-8").splitlines()
            event = next(r for r in map(json.loads, lines) if r["msg"] == msg and r["job_id"] == jid)
            fields = ("job_id", "step", "attempt", "event_id")
            print(f"  {msg}: " + " ".join(f"{k}={event[k]}" for k in fields if event[k] is not None))
            if file == "after":
                require(event["attempt"] == 1 and event["step"].startswith("draft")
                        and event["worker"] and event["worker"].startswith("after:"),
                        "missing attempt or replacement worker identity")
                print(f"              worker={event['worker']}")
            else:
                require(event["event_id"] == "approval-1", "missing event ID")

    def late(self):
        self.next("late", "Late approvals and cancellations after cancel and timeout")
        s = Scenario(self.base, "late")
        for expected, limit in [("CANCELLED", 6000), ("TIMED_OUT", 40)]:
            jid = s.create("student", expected, approval=True, deadline=limit)["job_id"]
            with s.worker("late-" + expected) as proc:
                waiting = s.state(jid, "WAITING_EVENT", proc)
                if expected == "CANCELLED":
                    require(s.cli("cancel", jid)["outcome"] == "cancelled", "cancel failed")
                final = s.state(jid, expected, proc)
                s.check_terminal(waiting, final, proc)

    def ack(self):
        self.next("ack", "Lose one reply after committing a publication")
        s = Scenario(self.base, "ack")
        from_db = FakePublisherService(str(s.pub))
        from_db.set_faults(lose_ack_first_n=1)
        from_db.conn.close()
        jid = s.create("student", "lose-ack")["job_id"]
        with s.worker("retry") as proc:
            s.state(jid, "SUCCEEDED", proc)
            s.drain(proc)
            physical, logical = s.counts()
            events = s.rows("SELECT idempotency_key, outcome FROM requests WHERE kind='publish' ORDER BY id",
                            publisher=True)
            require((physical, logical) == (2, 1) and len({key for key, _ in events}) == 1
                    and events[0][1].endswith("ack_lost") and events[1][1] == "replay", "ACK test failed")
            print(f"  {events[0][0]}  {events[0][1]} -> {events[1][1]}")
            print(f"  SUCCEEDED  publish requests={physical}  logical={logical}")

    def fairness(self):
        self.next("fairness", "Identical backlog: heavy x3 long, then light1 and light2 short")
        for policy, variant in [("fifo", "fifo"), ("drr", "overload")]:
            s = Scenario(self.base, policy, variant)
            for i, t in enumerate(["heavy"] * 3 + ["light1", "light2"]):
                require(s.create(t, str(i), "long" if t == "heavy" else "short")["created"], "unexpected rejection")
            with s.worker("schedule") as proc:
                check_until(lambda: s.count("jobs", "state='SUCCEEDED'") == 5, proc)
                s.drain(proc)
                runs = s.rows("SELECT tenant_id, started_at, ended_at FROM step_runs ORDER BY id")
                first = [t for t, _, _ in runs[:2]]
                points = [(a, 1, t) for t, a, b in runs] + [(b, -1, t) for t, a, b in runs]
                active = Counter()
                peak, tenant_peak = 0, 0
                for _, delta, t in sorted(points):
                    active[t] += delta
                    peak = max(peak, sum(active.values()))
                    tenant_peak = max(tenant_peak, active[t])
                require(first == (["heavy", "light1"] if policy == "fifo" else ["light1", "light2"]),
                        f"{policy}: unexpected claim order {first}")
                require(peak == 2 and tenant_peak == 1 and s.counts() == (5, 5), "limits or publications")
                print(f"  {policy:<4} first two claims={','.join(first)}  peak global={peak} tenant={tenant_peak}  SUCCEEDED=5")

    def admission(self):
        self.next("admission", "Eight creates without draining: heavy x6, light1, light2")
        for label, variant in [("drr", "overload"), ("drr_iso", "overload_iso")]:
            s = Scenario(self.base, label + "-admission", variant)
            attempts = [s.create(t, str(i)) for i, t in enumerate(["heavy"] * 6 + ["light1", "light2"])]
            accepted = sum(r.get("created", False) for r in attempts[:6])
            light = ["accepted" if r.get("created") else r["reason"] for r in attempts[-2:]]
            reasons = Counter(r["reason"] for r in attempts if "reason" in r)
            if label == "drr":
                require(accepted == 6 and reasons == {"queue_full": 2} and light == ["queue_full"] * 2, label)
            else:
                require(accepted == 3 and reasons == {"tenant_queue_full": 3} and light == ["accepted"] * 2, label)
            require(s.count("rejections") == sum(reasons.values()), "rejection ledger mismatch")
            print(f"  {label:<7} heavy={accepted}/6  light1={light[0]}  light2={light[1]}")
            print(f"          REJECTED={sum(reasons.values())}  reason={next(iter(reasons))}  CLI exit=2")

    def run(self):
        if self.stage == "all" or self.stage in STAGES[:4]:
            self.lifecycle()
        for stage in STAGES[4:]:
            if self.stage in ("all", stage):
                getattr(self, stage)()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("all", *STAGES), default="all")
    parser.add_argument("--auto", action="store_true", help="skip Enter pauses")
    args = parser.parse_args()
    start = time.monotonic()
    work = ROOT / "results" / "work"
    work.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix="demo-", dir=work))
    print("AgentRT | CLI + worker processes | simulated LLM | local test publisher")
    print(f"{platform.system()} | Python {platform.python_version()} | SQLite {sqlite3.sqlite_version}")
    print(f"Evidence: {base.relative_to(ROOT)}")
    Show(base, args.stage, args.auto).run()
    print(f"\nPASS | stage={args.stage} | elapsed={time.monotonic() - start:.2f} s including pauses")


if __name__ == "__main__":
    main()
