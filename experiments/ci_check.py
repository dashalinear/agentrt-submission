"""Fail closed on missing, inconsistent, truncated or invalid experiment evidence.

python -m experiments.ci_check results_dir --reps 5 --race-reps 300
python -m experiments.ci_check results_dir --load-only --smoke
python -m experiments.ci_check results/raw --archived --with-load
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

from experiments.common import pct
from experiments.exp_load import POLICIES, TENANTS, make_trace, max_overlap
from experiments.exp_recovery import CASES
from agentrt.states import ALLOWED_TRANSITIONS, TERMINAL


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def number(value):
    x = float(value)
    require(math.isfinite(x), "non-finite measurement")
    return x


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def records(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def validate_recovery(base, lines, reps):
    meta = json.loads((base / "recovery_meta.json").read_text(encoding="utf-8"))
    n = meta["reps"]
    require(n > 0 and n == (reps if reps is not None else n), "wrong recovery sample size")
    seeds = set(range(1000, 1000+n))
    require(set(meta["seeds"]) == seeds, "recovery seed mismatch")
    rows = table(base / "recovery_runs.csv")
    require(Counter((r["case"], int(r["seed"])) for r in rows) ==
            Counter((case, seed) for case in CASES for seed in seeds), "missing or repeated recovery scenario/seed")
    job_ids = {r["job_id"] for r in rows}
    require(len(job_ids) == len(rows), "non-unique recovery job")
    runs, calls = defaultdict(list), defaultdict(list)
    for file, target in (("recovery_step_runs.jsonl", runs), ("recovery_calls.jsonl", calls)):
        for r in records(base / file):
            target[r["job_id"]].append(r)
        require(set(target) == job_ids, f"{file} missing jobs or contains unrelated jobs")
    for r in rows:
        case, jid = r["case"], r["job_id"]
        failure = case.startswith("s4")
        state = "FAILED" if failure else "SUCCEEDED"
        require(r["llm"] == "sim" and r["final_state"] == state, f"{case} wrong terminal outcome")
        require(number(r["total_time_s"]) > 0, f"{case} missing completion time")
        if CASES[case].get("restart_name"):
            require(number(r["resume_after_ready_s"]) >= 0, f"{case} missing recovery")
        require(int(r["publish_logical"]) == int(not failure) and int(r["logical_duplicates"]) == 0,
                f"{case} logical publication count")
        for field in ("tokens_total_ok", "extra_tokens_ok", "extra_tokens_upper_bound",
                      "cost_total_usd", "cost_extra_usd", "cost_extra_upper_usd"):
            require(number(r[field]) >= 0, f"{case} missing token or cost metric")
        physical = 0 if failure else 2 if case.startswith("s3") else 1
        require(int(r["publish_physical"]) == physical, f"{case} physical request count")
        require(len(runs[jid]) == int(r["step_runs"]), f"{case} step count")
        ok = set()
        for step in sorted(runs[jid], key=lambda v: v["id"]):
            require(step["step_key"] not in ok, f"{case} repeated checkpoint")
            if step["outcome"] == "ok":
                ok.add(step["step_key"])
        require(int(r["checkpointed_step_reexecuted"]) == 0, f"{case} repeated checkpointed call")
        calls_per_step = Counter((c["provider"], c["step_key"]) for c in calls[jid])
        for kind in ("llm", "tool"):
            counts = [v for (k, _), v in calls_per_step.items() if k == kind]
            require(sum(counts) == int(r[kind + "_calls"]), f"{case} {kind} ledger count")
            require(sum(counts) - len(counts) == int(r["repeated_" + kind + "_calls"]),
                    f"{case} {kind} repetition count")
        require(sum(c["ended_at"] is None for c in calls[jid]) == int(r["unknown_outcome_calls"])
                == int(case.startswith("s2")), f"{case} unknown outcome")
        expected_repeats = 3 if failure else int(case.startswith("s2"))
        require(int(r["repeated_llm_calls"]) == expected_repeats and not int(r["repeated_tool_calls"]),
                f"{case} unexpected retry")
        if failure:
            pauses = json.loads(r["retry_pauses_s"])
            require(r["error"] and int(r["transient_attempts"]) == 4 and len(pauses) == 3 and
                    all(number(p) > 0 for p in pauses), "retry exhaustion evidence missing")
    lines.append(f"Part 1 • {len(rows)} jobs, {len(CASES)} variants, publisher {meta.get('publisher', 'historical HTTP')}")


def validate_history(base, expected):
    last = {}
    for t in records(base / "events_transitions.jsonl"):
        key = (t["exp"], t["job_id"])
        prev, version = last.get(key, (None, 0))
        require(prev == t["src"] and t["version"] == version + 1 and prev not in TERMINAL,
                f"{key} discontinuous history or transition after terminal state")
        require((prev is None and t["dst"] == "QUEUED") or (prev, t["dst"]) in ALLOWED_TRANSITIONS,
                f"{key} invalid transition")
        last[key] = (t["dst"], t["version"])
    require({k: v[0] for k, v in last.items()} == expected, "missing or inconsistent final transitions")


def validate_events(base, lines, race_reps, archived):
    s = json.loads((base / "events_summary.json").read_text(encoding="utf-8"))
    strict = s.get("schema") == 2
    require(strict or archived, "old event schema lacks receiver, restart ID and transition evidence; use --archived only for historical data")
    sizes = [s.get("e1_n", 100), 40, 50, 40, s["e5"]["reps"], 15, 45]
    if race_reps is not None:
        require(sizes[4] == race_reps, "wrong E5 sample size")
    ev, expected = {}, {}
    for i, suffix in enumerate(("approval", "timeout", "duplicates", "late", "races", "restart_wait", "cancel_stop"), 1):
        key = f"e{i}"
        rows = table(base / f"events_{key}_{suffix}.csv")
        require(len(rows) == sizes[i-1] > 0 and len({r["job_id"] for r in rows}) == len(rows), f"{key} missing or repeated job")
        for r in rows:
            require(r["exp"] == key, f"{key} incorrect experiment name")
            expected[key, r["job_id"]] = r.get("final", r.get("state_after", "CANCELLED"))
        if i != 6:
            inv = s[key]["invariants"]
            require(inv["transitions_checked"] >= len(rows) and all(inv[k] == 0 for k in (
                "invalid_transitions", "terminal_changes", "version_gaps", "multiple_terminal", "log_state_mismatch")
            ), f"{key} invariant failure")
        if "final" in s[key]:
            require(Counter(r["final"] for r in rows) == s[key]["final"], f"{key} final counts disagree")
        ev[key] = rows
    if strict:
        validate_history(base, expected)
    for r in ev["e1"]:
        require(r["outcome"] == "applied" and r["final"] == "SUCCEEDED" and number(r["event_to_transition_ms"]) >= 0,
                "E1 approval or latency")
        if strict:
            require(number(r["event_to_commit_return_ms"]) >= number(r["event_to_transition_ms"]), "E1 clock order")
    for r in ev["e2"]:
        require(r["final"] == "TIMED_OUT" and r["waited_in"] == "WAITING_EVENT" and
                number(r["timeout_lateness_ms"]) >= 0 and int(r["step_runs_during_wait"]) == 0,
                "E2 timeout or consumed slot")
    for r in ev["e3"]:
        require(r["final"] == "SUCCEEDED" and
                tuple(int(r[k]) for k in ("copies", "applied", "duplicates", "other", "waiting_to_queued_transitions"))
                == (5, 1, 4, 0, 1), "E3 delivery or transition count")
        if strict:
            require(int(r["logical_publications"]) == 1 and int(r["publish_requests"]) >= 1, "E3 publication count")
    require(s["e3"]["duplicates_detected"] == 200 and s["e3"]["applied"] == 50, "E3 summary mismatch")
    late = {"after_cancel": "CANCELLED", "after_timeout": "TIMED_OUT"}
    require(Counter(r["kind"] for r in ev["e4"]) == {k: 20 for k in late}, "E4 missing variant")
    for r in ev["e4"]:
        require(r["state_before"] == r["state_after"] == late[r["kind"]] and r["version_changed"] == "False"
                and r["event_outcome"] == "ignored_terminal" and r["cancel_outcome"] == "already_terminal",
                "E4 terminal outcome changed")
    for r in ev["e5"]:
        outcome = r["final"]
        offset = number(r["terminal_ts_minus_deadline_ms"])
        require(outcome in ("CANCELLED", "TIMED_OUT", "SUCCEEDED") and int(r["n_terminal_transitions"]) == 1,
                "E5 multiple or unexpected terminal transitions")
        require((outcome == "CANCELLED") == (r["cancel_outcome"] == "cancelled"), "E5 cancel mismatch")
        if outcome == "SUCCEEDED":
            require(offset < 0 and r["approval_outcome"] == "applied", "E5 succeeded too late or without approval")
        if outcome == "TIMED_OUT":
            require(offset >= 0, "E5 early timeout")
        if r["approval_outcome"] == "deadline_won":
            require(outcome == "TIMED_OUT", "E5 incorrect approval deadline result")
        if r["approval_outcome"] == "applied":
            require(number(r["approve_sent_ms"]) < 0, "E5 late approval applied")
        if strict and r["cancel_was"] == "RUNNING":
            require(number(r["cancel_stop_ms"]) >= 0, "E5 missing active stop time")
        require(r["orphan_publication"] == r["succeeded_without_publication"] == "False" and
                (r["published"] == "True" and r["publication_retracted"] == "False") == (outcome == "SUCCEEDED"),
                "E5 publication mismatch")
    require(any(r["approval_outcome"] == "applied" for r in ev["e5"]), "E5 did not exercise approval")
    variants = {"approval_while_down": ("QUEUED", "SUCCEEDED", "applied"),
                "approval_after_restart": ("WAITING_EVENT", "SUCCEEDED", "applied"),
                "deadline_while_down": ("WAITING_EVENT", "TIMED_OUT", "")}
    require(Counter(r["variant"] for r in ev["e6"]) == {k: 5 for k in variants}, "E6 missing restart variant")
    for r in ev["e6"]:
        require((r["state_while_worker_down"], r["final"], r["event_outcome"]) == variants[r["variant"]] and
                int(r["open_step_runs_while_waiting"]) == 0, "E6 restart outcome")
        if strict:
            require(r["approval_id_before"] and r["approval_id_before"] == r["approval_id_persisted"] == r["approval_id_after"]
                    and number(r["deadline_before"]) == number(r["deadline_after"]), "E6 correlation/deadline changed")
    require({r["cancel_in"] for r in ev["e7"]} == {"QUEUED", "RUNNING", "WAITING_EVENT"}, "E7 missing state")
    for r in ev["e7"]:
        stop = number(r["stop_latency_ms"])
        require(r["outcome"] == "cancelled" and stop >= 0 and (r["cancel_in"] == "RUNNING" or stop == 0), "E7 stop time")
    if strict:
        validate_distributions(s, ev)
    lines += [f"Part 2 • E1–E7 jobs by scenario {sizes}", f"E5 final {s['e5']['final']}"]
    if not strict:
        lines.append("Historical data excludes direct E3 publication counts, E6 ID comparison and transition rows.")


def trace_key(row):
    return (number(row.get("t_v", row.get("arrival_v"))), row["tenant"], row["job_class"], int(row["priority"]), row["phase"])


def validate_load(base, lines, smoke=False, archived=False, approval=False):
    prefix = "loadappr_" if approval else "load_"
    meta = json.loads((base / (prefix + "meta.json")).read_text(encoding="utf-8"))
    seeds = [11] if smoke else [11, 12, 13, 14, 15]
    policies = ["drr"] if approval else list(POLICIES)
    require(meta["seeds"] == seeds and meta["time_scale"] == 0.1, "load seeds or scale mismatch")
    require(meta["approval_share"] == (0.5 if approval else 0), "approval ratio mismatch")
    keys = {(seed, policy) for seed in seeds for policy in policies}
    info = {(r["seed"], r["policy"]): r for r in meta["runs"]}
    require(len(info) == len(meta["runs"]) and set(info) == keys, "missing or repeated load runs")
    data = {}
    for name in ("jobs", "rejections", "step_runs", "timeseries"):
        grouped = defaultdict(list)
        for r in table(base / (prefix + name + ".csv")):
            grouped[int(r["seed"]), r["policy"]].append(r)
        require(set(grouped) <= keys, f"extra rows in {name}")
        data[name] = grouped
    for seed in seeds:
        trace = make_trace(seed)
        saved = table(base / f"load_arrivals_seed{seed}.csv")
        require(list(map(trace_key, saved)) == list(map(trace_key, trace)), "seeded arrival trace mismatch")
        for policy in policies:
            key = (seed, policy)
            m = info[key]
            jobs, reject, runs, samples = (data[k][key] for k in ("jobs", "rejections", "step_runs", "timeseries"))
            require(len(jobs) == m["admitted"] and len(reject) == m["rejected"] and
                    Counter(map(trace_key, jobs+reject)) == Counter(map(trace_key, trace)), "admission mismatch")
            require(len({r["job_id"] for r in jobs}) == len(jobs) and
                    all(r["state"] in ("SUCCEEDED", "TIMED_OUT") for r in jobs), "invalid load final states")
            require(all(r["reason"] for r in reject), "rejection without reason")
            require(runs and samples and number(m["makespan_v"]) > 0, "missing step runs or samples")
            limits = POLICIES[policy]
            if not archived:
                validate_observations(jobs, runs, samples, m, limits)
            for t in (None, *TENANTS):
                iv = [(number(r["start_v"]), number(r["end_v"])) for r in runs if t is None or t == r["tenant"]]
                limit = 6 if t is None else limits["per_tenant_concurrency"]
                observed = m["max_global_concurrency_observed"] if t is None else m["max_per_tenant_observed"][t]
                require(max_overlap(iv) == observed <= limit, "slot limit or measured peak mismatch")
            for r in samples:
                for kind in ("queued", "active"):
                    require(sum(int(r[f"{kind}_{t}"]) for t in TENANTS) == int(r[kind + "_total"]), "tenant totals")
                    if not archived:
                        for t in TENANTS:
                            require(sum(int(r[f"{kind}_{t}_{c}"]) for c in ("short", "long")) == int(r[f"{kind}_{t}"]),
                                    "class totals")
                if not archived:
                    require(int(r["admitted_total"]) <= 150, "admitted limit")
            ok = [r for r in jobs if r["state"] == "SUCCEEDED"]
            for t in TENANTS:
                for c in ("short", "long"):
                    waits = [number(r["wait_total_v"]) for r in ok if (r["tenant"], r["job_class"]) == (t, c)]
                    require(waits and min(waits) >= 0 and math.isfinite(pct(waits, 95)), "empty or invalid successful wait group")
            if approval:
                require(any(int(r["waiting_total"]) > 0 for r in samples), "approval not exercised")
    lines.append(f"Part 3 • {len(keys)} runs with {prefix} data, matched arrivals and checked slot limits")


def validate_distributions(summary, rows):
    """Match the displayed population and quantiles to individual jobs."""
    def distribution(item, values):
        expected = {"n": len(values)}
        for key, p in (("p50", 50), ("p95", 95), ("max", 100)):
            expected[key] = round(pct(values, p), 3) if values else None
        require(all(item[key] == value for key, value in expected.items()),
                f"distribution mismatch for {item['metric']}")

    latency = summary["e1"]["latency"]
    metrics = {"event_to_transition_ms", "event_to_commit_return_ms",
               "client_roundtrip_ms", "event_to_next_step_start_ms"}
    require(len(metrics) == len(latency) and metrics == {m["metric"] for m in latency},
            "E1 latency metric set")
    for item in latency:
        distribution(item, [number(r[item["metric"]]) for r in rows["e1"]])
    distribution(summary["e2"]["lateness"], [number(r["timeout_lateness_ms"]) for r in rows["e2"]])
    require(summary["e3"]["events_sent"] == 250 and summary["e3"]["logical_publications"] == 50,
            "E3 publication summary")
    require(summary["e4"]["late_events"] == 40 and summary["e4"]["state_changed"] == 0,
            "E4 late-event summary")
    require(all(abs(number(r["cancel_offset_ms"])) <= 50 for r in rows["e5"]), "E5 cancel jitter")
    distribution(summary["e5"]["cancel_stop"], [number(r["cancel_stop_ms"]) for r in rows["e5"]
                                                if r["cancel_stop_ms"]])
    for state in ("QUEUED", "RUNNING", "WAITING_EVENT"):
        distribution(summary["e7"]["by_state"][state],
                     [number(r["stop_latency_ms"]) for r in rows["e7"] if r["cancel_in"] == state])


def validate_observations(jobs, runs, samples, meta, limits):
    """Check all three phases and distinguish successfully executed steps from jobs."""
    stamps = [number(r["t_v"]) for r in samples]
    require(stamps == sorted(stamps) and stamps[0] < 150 and any(150 <= v < 240 for v in stamps)
            and stamps[-1] >= 240 and max(b - a for a, b in zip(stamps, stamps[1:] + [meta["makespan_v"]])) < 90,
            "incomplete load time series")
    require(meta["global_limit"] == 6 and meta["per_tenant_limit"] == limits["per_tenant_concurrency"],
            "resource settings differ")
    owner = {r["job_id"]: (r["tenant"], r["job_class"]) for r in jobs}
    successes = Counter()
    for r in runs:
        require(owner.get(r["job_id"]) == (r["tenant"], r["job_class"]) and r["outcome"]
                and number(r["start_v"]) <= number(r["end_v"]), "step interval or ownership")
        if r["outcome"] == "ok":
            successes[r["job_id"]] += 1
    for r in jobs:
        require(successes[r["job_id"]] == int(r["steps"]) and number(r["wait_total_v"]) >= 0
                and number(r["e2e_v"]) >= 0, "job waits or successful step count")
    for row in samples:
        # A terminal job may have an open attempt until its worker stops.
        # Admission is a direct count of unfinished jobs, not a sum of slot samples.
        require(0 <= int(row["waiting_total"]) <= int(row["admitted_total"]) - int(row["queued_total"])
                and 0 <= int(row["active_total"]) <= 6 and number(row["oldest_queued_age_v"]) >= 0,
                "load totals or oldest ready age")
        for t in TENANTS:
            for c in ("short", "long"):
                queued, active = (int(row[f"{kind}_{t}_{c}"]) for kind in ("queued", "active"))
                age = number(row[f"oldest_job_age_{t}_{c}_v"])
                require(queued >= 0 and active >= 0 and age >= 0 and (queued or not age),
                        "invalid class counts or oldest queued job age")


def check(base, *, archived=False, reps=None, race_reps=None, load_only=False, with_load=False,
          smoke=False, approval=False):
    base = Path(base)
    lines, errors = [], []
    checks = []
    if not load_only:
        checks.extend([(validate_recovery, (reps,)), (validate_events, (race_reps, archived))])
    if load_only or with_load:
        checks.append((validate_load, (smoke, archived, False)))
    if approval:
        checks.append((validate_load, (smoke, archived, True)))
    for fn, args in checks:
        try:
            fn(base, lines, *args)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            errors.append(f"{fn.__name__} failed ({exc})")
    return lines, errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--archived", action="store_true", help="allow missing fields in pre-fix data only")
    parser.add_argument("--reps", type=int)
    parser.add_argument("--race-reps", type=int)
    parser.add_argument("--with-load", action="store_true")
    parser.add_argument("--load-only", action="store_true")
    parser.add_argument("--smoke", action="store_true", help="require seed 11 instead of the full five seeds")
    parser.add_argument("--approval", action="store_true", help="also validate loadappr_* files")
    args = parser.parse_args(argv)
    if args.smoke and not (args.load_only or args.with_load):
        parser.error("--smoke requires --load-only or --with-load")
    lines, errors = check(**vars(args))
    out = "\n".join(["## AgentRT evidence checks", "", *lines, "",
                     ("FAILED • " + " | ".join(errors)) if errors else "All requested evidence checks passed.", ""])
    print(out)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(out)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
