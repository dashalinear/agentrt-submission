# AgentRT  /  One-page exam guide

## From documents to publication

API or CLI → Store → SQLite WAL. The worker claims a step. The agent calls tools or an LLM, saves results and selects an action. WAITING_EVENT retains admission capacity and frees the slot. Approval leads to save and publish. The receiver has its own database. See `docs/architecture.md`, `src/agentrt/store.py` and `publisher.py`.

**Lost ACK?** Create uses a tenant and key. The receiver compares `job_id:publish` and content. S3a and S3b each had 20 attempts, 10 records and 0 duplicates. LLM calls can repeat. S2a had 10 unknown outcomes. Median time to resume after readiness was 2.007 s. S4 exhausted four attempts. Seeds 1000–1009.

**Same worker name?** Check incarnation, open attempt, token and lease expiry. Defaults are a 3 s lease, 0.25 s heartbeat and backoff from a 0.5 s base up to 8 s. Part 1 uses a 2 s lease. The outbox commits with the transition. The relay retries up to eight total attempts before the DLQ. See `config.py`, `tests/test_ownership.py` and `tests/test_relay.py`.

**Race?** The first terminal commit wins. Approval checks `approval_id` and time. Cancellation can beat the timer. Late results cannot advance a job. Publication can be retracted. E5 scheduled 300 cancels within ±50 ms using seed 7. E3 detected 200 duplicates. E1 transition p50 / p95 (N) was 0.035 / 1.312 (100) ms. E7 RUNNING was 47.545 / 94.945 (16) ms. The tail estimate is tentative.

> See `results/verified/recovery_runs.csv` and `events_e*.csv`. Archived real LLM runs in `results/real_llm/summary.json` and `real_llm_server/summary.json` had 3 jobs each, with 9 and 6 calls respectively. Only the first series recorded model decisions, all `request_approval`.

## Wait time in virtual seconds, p50 / p95 (N)

| Group | FIFO | DRR | DRR ISO |
| --- | --- | --- | --- |
| heavy short | 0.46 / 53.92 (730) | 0.06 / 53.53 (629) | 0.24 / 45.36 (463) |
| heavy long | 64.25 / 107.15 (533) | 88.31 / 145.66 (572) | 103.48 / 181.73 (466) |
| light1 short | 0.04 / 47.80 (301) | 0.06 / 1.19 (345) | 0.03 / 1.01 (362) |
| light1 long | 0.14 / 100.15 (127) | 0.40 / 3.67 (129) | 0.08 / 1.80 (132) |
| light2 short | 0.04 / 49.37 (277) | 0.06 / 1.42 (320) | 0.03 / 0.79 (332) |
| light2 long | 1.03 / 101.07 (140) | 0.91 / 4.11 (140) | 0.06 / 2.45 (147) |

| Policy | Offered | Admitted | Success | Rejected | Expired | Jobs per s | Max wait, s | Age, s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FIFO | 2994 | 2640 | 2108 | 354 | 532 | 0.870 | 111.06 | 120.24 |
| DRR | 2994 | 2766 | 2135 | 228 | 631 | 0.882 | 152.58 | 161.71 |
| ISO | 2994 | 2489 | 1902 | 505 | 587 | 0.785 | 190.11 | 200.04 |

Seeds 11–15, scale 0.1. Phases span 0–150, 150–240 and 240–480 s. Limits are 6 slots and 150 admissions. ISO adds caps of 3 and 100 per tenant. N counts successful jobs, one total wait per job. Long jobs from the heavy tenant saw longer tail waits. DRR rejected 20 light1 and 19 light2 jobs. ISO rejected 0 and 0. DRR charges estimated step costs. Aging limits starvation risk. Long steps run without preemption.

> See `results/tables/current/groups.csv`, `policies.csv` and `experiments/exp_load.py`. Bootstrap estimates use only five seeds. SQLite has one writer. NORMAL can lose recent commits on power loss.

## Run from the repository root with PYTHONPATH=src

`bash demo.sh` or `.\demo.ps1` • `python -m pytest -q` • `python -m experiments.make_report`

`python -m experiments.ci_check results/verified --reps 10 --race-reps 300 --with-load --approval`

Local subset on Python 3.12.16 · 51 checks (`results/verified/offline_tests.txt`). CI for 57499ee on Python 3.13.7 · 95 pytest tests and both demos passed (`results/ci-57499ee/`). Check new commits separately. Fallback in `demo_recorded_output.txt`.
