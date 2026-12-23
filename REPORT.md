# AgentRT

## How an agent resumes after a crash

The agent collects documents, drafts a report, chooses the next action, waits for approval when required and registers the publication. A model or a set of rules proposes the action. The runtime limits steps, attempts, tool calls and revisions. It checks token estimates before sending. A provider can report higher usage.

**Findings.** After a worker crash, a replacement worker resumed from the saved step. When an acknowledgement (ACK) was lost, the receiver returned the existing publication on retry. Deficit round robin (DRR) changed how tenants shared execution time. Both light tenants saw shorter tail waits, while the largest wait increased for the heavy tenant.

### Experiment coverage

| Experiment | Sample | Scope |
| --- | --- | --- |
| Recovery | 70 runs | Baseline and four failure types with a local receiver |
| Lifecycle | 300 races | E1–E7, transition log and actual state at cancellation |
| Scheduling | 15 runs | 6145 successful jobs across 18 groups |
| Approval | 5 runs | Separate workload with approval delays |
| Offline tests | 51 checks | Offline subset only. Full pytest was unavailable here. |

### Environment and scope

The primary measurements at commit 276114c in `results/verified/` use simulators on macOS-26.3-arm64-arm-64bit with 8 logical CPUs, 8.0 GB RAM, Python 3.12.16 and SQLite 3.55.0. Other checks ran concurrently during some experiments. Timing depends on OS scheduling and resource contention. First-in, first-out (FIFO) and DRR used identical arrivals and resource limits.

Section 4 covers real models separately. The original Windows and Linux experiments predate the fixes. On Python 3.13.7, commit 57499ee passed 95 pytest tests, including concurrent HTTP requests. Bash and Windows PowerShell demos passed. See `results/ci-57499ee/`. Later revisions require their own CI. See `results/postfix/` for separate regression trials.

> `python -m experiments.make_report` generates the numerical tables. Section 6 explains reproduction and validation. See `docs/audit/` and `ACCEPTANCE_AUDIT.md` for independent checks.

<!-- page -->

## 1. Recovery after a crash

Each scenario uses seeds 1000–1009. Job duration includes downtime. Δ is the difference from the baseline median. Ready and Spawn give the median time to the first resumed step, measured from worker readiness and process launch, respectively. A dash means the worker did not restart.

| Scenario | N | Outcome | p50, s | min–max, s | Δ p50, s | Ready, s | Spawn, s |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline | 10 | SUCCEEDED | 2.724 | 2.720–2.735 | 0.000 | – | – |
| S1 • Between steps | 10 | SUCCEEDED | 3.041 | 3.019–3.075 | 0.317 | 0.000 | 0.102 |
| S2a • LLM, new name | 10 | SUCCEEDED | 5.131 | 5.125–5.168 | 2.407 | 2.007 | 2.102 |
| S2b • LLM, same name | 10 | SUCCEEDED | 5.156 | 4.989–5.189 | 2.432 | 2.006 | 2.117 |
| S3a • After publish | 10 | SUCCEEDED | 4.772 | 4.725–4.787 | 2.048 | 1.809 | 1.919 |
| S3b • Lost ACK | 10 | SUCCEEDED | 3.289 | 3.112–3.334 | 0.565 | – | – |
| S4 • Retry limit | 10 | FAILED | 7.335 | 6.476–7.624 | 4.611 | – | – |

![Time to a terminal state in all seven scenarios](charts/recovery.png)

In S1 the worker stops after saving the `extract` result. The ready-to-resume time rounds to 0.000 s at millisecond precision. Across all scenarios, workers repeated 0 steps that already had a checkpoint. In S2a and S2b the lease lasts 2.0 s. Reusing the worker name gives the new process no right to take over an active step.

> See `results/verified/recovery_runs.csv`, `recovery_meta.json` and `experiments/exp_recovery.py`. These small samples describe this machine and give limited information about rare delays.

<!-- page -->

## 1.1. What repeats after a lost ACK?

Each row totals all runs of one scenario. The question mark counts calls with unknown outcomes. POST counts requests that reached the test publisher, including local calls. Records and duplicates count logical publications.

| Scenario | LLM | Tool | LLM retries | Tool retries | ? | POST | Records | Duplicates |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline | 20 | 10 | 0 | 0 | 0 | 10 | 10 | 0 |
| S1 • Between steps | 20 | 10 | 0 | 0 | 0 | 10 | 10 | 0 |
| S2a • LLM, new name | 30 | 10 | 10 | 0 | 10 | 10 | 10 | 0 |
| S2b • LLM, same name | 30 | 10 | 10 | 0 | 10 | 10 | 10 | 0 |
| S3a • After publish | 20 | 10 | 0 | 0 | 0 | 20 | 10 | 0 |
| S3b • Lost ACK | 20 | 10 | 0 | 0 | 0 | 20 | 10 | 0 |
| S4 • Retry limit | 40 | 10 | 30 | 0 | 0 | 0 | 0 | 0 |

### Two ways to lose an acknowledgement

In S3a the worker crashes after the receiver replies but before the worker saves its checkpoint. In S3b the test injects an error after the receiver accepts the data. On retry the receiver compares the publication key and the body hash. It returns the existing ID if the body matches and rejects conflicting content. This guarantee depends on the receiver retaining its keys. Other services may offer different guarantees.

### Unknown outcomes and estimated costs

S2a recorded 10 calls without a known outcome and 10 repeats. S2b recorded 10 and 10, respectively. Each series recorded 0 confirmed extra tokens. A remote server may continue processing after the connection drops.

The cost estimate for S2a is 2994 tokens and USD 0.0013491. For S2b it is 2994 tokens and USD 0.0013491. The calculation uses an estimated prompt length and 200 output tokens per interrupted call. The legacy `upper` suffix implies no strict bound. Prices are illustrative and no bill was available.

### When retries stop

S4 recorded 40 transient failures across 10 jobs. Median pauses between attempts were 0.398 / 0.875 / 1.452 seconds. Once attempts run out, the job enters FAILED with a reason. A permanent failure ends the step immediately. The experiment cannot establish whether an external provider respects the local token budget.

> See `recovery_calls.jsonl`, `recovery_step_runs.jsonl` and `recovery_runs.csv` in `results/verified/`. See also `experiments/exp_recovery.py`, `src/agentrt/publisher.py`, `tests/test_retry.py` and `tests/test_recovery.py`.

<!-- page -->

## 2. Events, races and cancellation

| Scenario | Observations | Outcome |
| --- | --- | --- |
| E1 • On time | 100 | 100 jobs succeeded |
| E2 • No response | 40 | 40 jobs timed out |
| E3 • Duplicates | 250 | 50 applied, 200 duplicates, 50 publications |
| E4 • Late event | 40 | 40 ignored, 0 version changes |
| E5 • Race | 300 | 189 succeeded, 59 cancelled, 52 timed out |
| E6 • Restart | 15 | 15 retained the deadline and approval_id |
| E7 • Stop | 45 | Grouped by actual state at cancellation |

### Latency in milliseconds

| Measurement | p50 | p95 (N) | min–max |
| --- | --- | --- | --- |
| E1 • Transition | 0.035 | 1.312 (100) | 0.015–19.748 |
| E1 • Return after commit | 0.165 | 2.602 (100) | 0.085–19.839 |
| E1 • Next step starts | 1.706 | 3.943 (100) | 0.261–20.977 |
| E7 • Cancel from QUEUED | 0.000 | 0.000 (14) | 0.000–0.000 |
| E7 • Cancel from RUNNING | 47.545 | 94.945 (16) | 14.330–95.020 |
| E7 • Cancel from WAITING_EVENT | 0.000 | 0.000 (15) | 0.000–0.000 |

E1 starts when the event enters Store. It times the transition inside the transaction, return after commit and the start of the next step separately. Store writes the receipt's `committed_at` inside the transaction. E7 measures time from `jobs.finished_at` to the end of the last attempt. With no active step the delay is zero by definition. Observed queued, running and waiting groups contain 14, 16, 15 jobs respectively. The E7 tail estimate is tentative.

E5 uses seed 7 and schedules cancellation at T + U(−50, +50) ms. Actual dispatch times can vary. The receiver retracted 20 publications. There were 0 publications left without a successful job. Reruns check invariants because OS scheduling affects the outcome mix.

E6 covers events during downtime, deadline expiry and continued waiting. We checked 7313 transitions across E1–E7, including job creation. The log shows 0 invalid transitions and 0 changes from terminal states. E6 has only 5 runs per variant, which limits reliability estimates.

> See `results/verified/events_e*.csv`, `events_summary.json`, `events_transitions.jsonl`, `experiments/ci_check.py`, `tests/test_events.py`, `tests/test_races.py` and `tests/test_timers_and_slots.py`.

<!-- page -->

## 3. Queueing time for successful jobs

Each policy received 2994 arrivals across five paired traces with seeds 11, 12, 13, 14, 15. Each SUCCEEDED job contributes one `wait_total_v`, the sum of its waits for ready steps. One virtual second equals 0.1 real seconds. The final column retains the earlier definition, which includes expired jobs. Rejected arrivals receive no synthetic zero.

| Policy and group | p50 | p95 (N) | Max | 95% interval | Admitted p95 (N) |
| --- | --- | --- | --- | --- | --- |
| FIFO • heavy short | 0.46 | 53.92 (730) | 58.71 | 53.39–55.06 | 59.15 (1185) |
| FIFO • heavy long | 64.25 | 107.15 (533) | 111.06 | 96.93–109.04 | 107.15 (533) |
| FIFO • light1 short | 0.04 | 47.80 (301) | 58.31 | 39.99–49.75 | 59.09 (339) |
| FIFO • light1 long | 0.14 | 100.15 (127) | 110.95 | 87.26–103.44 | 100.15 (127) |
| FIFO • light2 short | 0.04 | 49.37 (277) | 58.51 | 44.06–52.21 | 59.09 (316) |
| FIFO • light2 long | 1.03 | 101.07 (140) | 108.61 | 90.22–105.79 | 101.07 (140) |
| DRR • heavy short | 0.06 | 53.53 (629) | 58.82 | 48.76–55.36 | 59.68 (1260) |
| DRR • heavy long | 88.31 | 145.66 (572) | 152.58 | 134.01–150.85 | 145.66 (572) |
| DRR • light1 short | 0.06 | 1.19 (345) | 4.12 | 1.06–1.34 | 1.19 (345) |
| DRR • light1 long | 0.40 | 3.67 (129) | 4.77 | 2.55–3.98 | 3.67 (129) |
| DRR • light2 short | 0.06 | 1.42 (320) | 4.29 | 1.11–1.51 | 1.42 (320) |
| DRR • light2 long | 0.91 | 4.11 (140) | 5.49 | 2.34–5.21 | 4.11 (140) |
| ISO • heavy short | 0.24 | 45.36 (463) | 58.82 | 37.51–50.21 | 59.70 (1024) |
| ISO • heavy long | 103.48 | 181.73 (466) | 190.11 | 161.93–187.63 | 190.13 (492) |
| ISO • light1 short | 0.03 | 1.01 (362) | 4.29 | 0.50–1.57 | 1.01 (362) |
| ISO • light1 long | 0.08 | 1.80 (132) | 3.48 | 1.46–2.35 | 1.80 (132) |
| ISO • light2 short | 0.03 | 0.79 (332) | 4.82 | 0.64–1.26 | 0.79 (332) |
| ISO • light2 long | 0.06 | 2.45 (147) | 4.27 | 1.03–3.70 | 2.45 (147) |

We interpolate linearly at zero-based position (N−1)q in the sorted sample. N matches the number of unique successful jobs. The p95 interval spans the 2.5th to 97.5th percentiles of all 3,125 resamples of whole seeds with replacement. Jobs within each trace are dependent. With only five blocks, the interval is exploratory.

> See `results/tables/current/groups.csv`, `ecdf.csv` and `results/verified/load_jobs.csv`. The calculation is in `experiments/part3_audit.py`. `scripts/check_report.py` checks current results independently. `tests/test_analysis.py` checks the historical sample.

<!-- page -->

## 3.1. How much does the seed matter?

Each cell shows p95 (N) for successful jobs in virtual seconds. Compare policies within a column. The seed fixes arrival rates, job classes, priorities, arrival times and the simulator key. Policies run in a fixed order. OS scheduling and disk contention still affect the measurements.

| Policy and group | 11 | 12 | 13 | 14 | 15 |
| --- | --- | --- | --- | --- | --- |
| FIFO • heavy short | 53.48 (129) | 55.62 (171) | 50.22 (133) | 54.37 (149) | 53.43 (148) |
| FIFO • heavy long | 109.86 (112) | 89.86 (108) | 103.47 (115) | 107.32 (102) | 92.43 (96) |
| FIFO • light1 short | 39.11 (54) | 20.49 (50) | 54.45 (61) | 41.06 (61) | 49.14 (75) |
| FIFO • light1 long | 106.15 (23) | 84.12 (34) | 101.85 (17) | 96.07 (28) | 87.75 (25) |
| FIFO • light2 short | 47.86 (60) | 41.64 (57) | 50.31 (68) | 52.66 (41) | 47.04 (51) |
| FIFO • light2 long | 106.81 (23) | 88.00 (27) | 91.77 (24) | 101.61 (38) | 90.45 (28) |
| DRR • heavy short | 54.00 (113) | 54.31 (146) | 45.10 (120) | 38.53 (120) | 57.16 (130) |
| DRR • heavy long | 145.40 (117) | 119.23 (114) | 142.28 (128) | 151.34 (109) | 125.25 (104) |
| DRR • light1 short | 1.30 (64) | 0.92 (57) | 1.38 (70) | 1.09 (70) | 1.09 (84) |
| DRR • light1 long | 3.88 (23) | 2.38 (34) | 2.85 (17) | 4.02 (30) | 3.58 (25) |
| DRR • light2 short | 1.92 (73) | 1.13 (62) | 1.10 (75) | 1.72 (51) | 1.12 (59) |
| DRR • light2 long | 5.28 (24) | 2.26 (28) | 1.72 (22) | 4.17 (37) | 3.17 (29) |
| ISO • heavy short | 28.58 (76) | 35.36 (101) | 48.62 (89) | 47.51 (101) | 51.19 (96) |
| ISO • heavy long | 180.67 (101) | 157.38 (98) | 184.42 (94) | 188.59 (87) | 160.91 (86) |
| ISO • light1 short | 1.16 (68) | 1.77 (60) | 0.08 (72) | 1.26 (76) | 0.47 (86) |
| ISO • light1 long | 1.69 (24) | 1.59 (35) | 0.75 (17) | 1.84 (31) | 3.07 (25) |
| ISO • light2 short | 1.31 (75) | 1.04 (66) | 0.53 (77) | 1.30 (54) | 0.75 (60) |
| ISO • light2 long | 3.65 (25) | 0.86 (29) | 0.52 (24) | 3.41 (38) | 1.97 (31) |

A group contains 17 to 171 successful jobs per run. At N near 20, about one observation falls in the top 5%. Long jobs from light tenants therefore have especially unstable tail estimates. Even pooling all five traces cannot guarantee an accurate estimate of a rare event.

> `results/tables/current/by_seed.csv` also reports p50, maxima and losses. `runs.csv` checks arrivals and limits. `charts/part3.html` shows empirical distributions and time series for each combination.

<!-- page -->

## 3.2. Work, rejections and expirations

Age is the maximum time from job creation to its last queue exit, including completed steps. For a job that expires in the queue, we use its actual finish time. Q is the highest sampled queue length. A is the maximum number of overlapping attempts. These peaks may occur at different times.

| Policy and group | Success | Rejected | Expired | Age, s | Jobs per s | Q | A | P2, % | All, % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FIFO • heavy short | 730 | 206 | 455 | 60.22 | 0.301 | 89 | 5 | 20.13 | 12.53 |
| FIFO • heavy long | 533 | 97 | 0 | 120.24 | 0.220 | 55 | 6 | 65.48 | 53.48 |
| FIFO • light1 short | 301 | 23 | 38 | 60.03 | 0.124 | 15 | 3 | 1.62 | 3.73 |
| FIFO • light1 long | 127 | 5 | 0 | 120.00 | 0.052 | 9 | 4 | 4.30 | 12.73 |
| FIFO • light2 short | 277 | 16 | 39 | 60.02 | 0.114 | 14 | 3 | 1.30 | 3.48 |
| FIFO • light2 long | 140 | 7 | 0 | 117.63 | 0.058 | 14 | 5 | 7.17 | 14.04 |
| DRR • heavy short | 629 | 131 | 631 | 60.57 | 0.260 | 105 | 6 | 19.07 | 11.74 |
| DRR • heavy long | 572 | 58 | 0 | 161.71 | 0.236 | 72 | 6 | 57.74 | 55.12 |
| DRR • light1 short | 345 | 17 | 0 | 5.08 | 0.142 | 2 | 3 | 2.61 | 3.74 |
| DRR • light1 long | 129 | 3 | 0 | 13.75 | 0.053 | 3 | 4 | 7.28 | 12.41 |
| DRR • light2 short | 320 | 12 | 0 | 5.26 | 0.132 | 3 | 3 | 2.03 | 3.49 |
| DRR • light2 long | 140 | 7 | 0 | 14.82 | 0.058 | 3 | 4 | 11.26 | 13.49 |
| ISO • heavy short | 463 | 367 | 561 | 60.14 | 0.191 | 70 | 3 | 15.13 | 9.32 |
| ISO • heavy long | 466 | 138 | 26 | 200.04 | 0.192 | 62 | 3 | 49.07 | 52.49 |
| ISO • light1 short | 362 | 0 | 0 | 5.24 | 0.149 | 2 | 3 | 4.31 | 4.37 |
| ISO • light1 long | 132 | 0 | 0 | 12.66 | 0.054 | 2 | 3 | 10.90 | 14.10 |
| ISO • light2 short | 332 | 0 | 0 | 5.77 | 0.137 | 3 | 3 | 3.27 | 4.00 |
| ISO • light2 long | 147 | 0 | 0 | 13.28 | 0.061 | 2 | 3 | 17.33 | 15.73 |

Throughput equals successful jobs divided by the combined duration of five runs in virtual seconds. The final columns give each group's share of step time with `outcome=ok` during the burst (P2) and the entire experiment (All). This includes steps of jobs that later expired. The burst calculation clips intervals at both boundaries.

> See `results/tables/current/groups.csv`, `timeseries.csv`, `results/verified/load_step_runs.csv`, `load_rejections.csv` and `load_timeseries.csv`. The step age resets at `ready_at`, while job age continues to increase.

<!-- page -->

## 3.3. Overload and recovery

Arrivals follow a Poisson process. The heavy tenant sends 0.5 jobs per virtual second in [0,150), 3 in [150,240) and 0.3 in [240,480). Each light tenant sends 0.2 throughout. Each arrival has a 30% chance of being long and a 10% chance of having high priority. Short and long jobs require a nominal 1 and 9.5 s of work, with deadlines of 60 and 200 s. Each policy allows 6 slots and 150 admitted jobs at a time. ISO (DRR with isolation) also limits each tenant to 3 slots and 100 jobs.

| Policy | Offered | Admitted | Success | Rejected | Expired | Jobs per s | Max wait, s | Age, s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FIFO | 2994 | 2640 | 2108 | 354 | 532 | 0.870 | 111.06 | 120.24 |
| DRR | 2994 | 2766 | 2135 | 228 | 631 | 0.882 | 152.58 | 161.71 |
| ISO | 2994 | 2489 | 1902 | 505 | 587 | 0.785 | 190.11 | 200.04 |

![Queue length and active slots for seed 11](charts/queue_and_active.png)

| Policy | heavy, % | light1, % | light2, % | P2 slots, % | Expired, % | P2 jobs per s |
| --- | --- | --- | --- | --- | --- | --- |
| FIFO | 85.61 | 5.92 | 8.47 | 98.94 | 5.14 | 0.789 |
| DRR | 76.82 | 9.89 | 13.29 | 98.85 | 4.95 | 0.904 |
| ISO | 64.19 | 15.21 | 20.60 | 76.16 | 6.48 | 0.664 |

The tenant columns show shares of successful step time in the burst. P2 slot utilization counts all attempts. The Expired column gives the share of occupied slot time spent on expired jobs over the full run. DRR rejected 20 arrivals from light1 and 19 from light2. ISO rejected 0 and 0, respectively. The tenant cap can leave slots idle when only one tenant has queued jobs.

> See `experiments/exp_load.py` and `results/tables/current/policies.csv`. Samples can miss instantaneous peaks. `runs.csv` checks all attempt intervals.

<!-- page -->

## 3.4. Who benefits from DRR?

![Wait times at p95 with sample size by tenant and class](charts/waits.png)

Both light tenants saw shorter tails for both classes under DRR. Median waits for short jobs rose for both. For long jobs the median rose for light1 and fell for light2. For heavy long jobs both the median and the tail rose. The maximum wait across all successful jobs rose from 111.06 to 152.58 s. DRR completed 27 more jobs and let 99 more expire. Five traces cannot establish a lasting throughput gain.

### How selection affects the result

For heavy short jobs, pooled p95 fell from 53.92 (N=730) to 53.53 (N=629) s. The interval for the difference [-5.25, 1.49] includes zero. For arrivals that succeeded under both policies, p95 rose from 29.35 (N=585) to 53.62 (N=585) s. Both estimates depend on which jobs succeeded. Potential waits for rejected jobs are unknown.

Of the heavy short jobs DRR admitted from burst arrivals, 574 of 702 at priority 0 and 6 of 72 at priority 1 eventually expired. The burst itself saw 154 heavy short expirations under DRR. Another 426 burst arrivals expired later. ISO changes two quotas together, so we cannot separate their effects.

> See `results/tables/current/matched.csv` and `by_priority.csv`. Matching uses seed, arrival time, tenant, class, priority and phase, with a uniqueness check.

<!-- page -->

## 3.5. Waiting for approval under load

A separate DRR experiment reused the same seeds with an approval probability of 50% and a scheduled delay of 20 virtual seconds. In total, 1158 jobs entered WAITING_EVENT. At most 29 were waiting at any sample. Peak sampled admissions, including waiting jobs, reached 150 against a limit of 150.

| Policy | Offered | Admitted | Success | Rejected | Expired | Jobs per s | Max wait, s | Age, s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DRR without approval | 2994 | 2766 | 2135 | 228 | 631 | 0.882 | 152.58 | 161.71 |
| DRR with approval | 2994 | 2724 | 2073 | 270 | 651 | 0.823 | 151.13 | 175.67 |

A waiting job retains admission capacity because a reply can return it to the queue immediately. The worker closes the active attempt and releases the slot. The single-slot test shows this directly. A second job from the same tenant can finish before the first receives approval. Under load, handling replies adds work, and waiting leaves less time before the deadline.

> See `tests/test_timers_and_slots.py`, `tests/test_admission.py` and `results/verified/loadappr_*.csv`. `results/tables/current_approval/` covers all six groups by seed.

## 4. Archived runs with real models

| Model | Jobs | Calls | draft | decide | Model choice |
| --- | --- | --- | --- | --- | --- |
| qwen3.5:4b | 3 | 9 | 6 | 3 | 3 × approval |
| qwen3.8-27b | 3 | 6 | 6 | 0 | No record |

Both samples predate the runtime changes. The first model always chose `request_approval`. The second log confirms only `draft` calls. A `decide` step alone does not establish that the model ran. Tests and rules cover the `call_tool` branch. No model was available to expand the sample.

The `recovery_runs_real.csv` files cover separate crash scenarios and are excluded from these totals. Missing responses prevent an accurate count of billed tokens. Simulated latency guarantees do not extend to HTTP.

> We checked `summary.json` against `calls.jsonl` separately in `results/real_llm/` and `results/real_llm_server/`. See also `tests/test_decide.py`.

<!-- page -->

## 5. Six assignment questions

### Q1. Where is job state stored?

A file-backed SQLite database in WAL mode stores each job's version, next step, deadline, limits and lease in `jobs`. The `step_results` table keys results by `job_id` and `step_key`. The `step_runs` table keeps the attempt history. A single `BEGIN IMMEDIATE` transaction commits a transition, its checkpoint and related records. The next worker reads the saved continuation. When a lease expires, the reaper closes the abandoned attempt and applies the retry policy.

> See `claim_next`, `complete_step` and `reap_expired` in `src/agentrt/store.py`, the schema in `src/agentrt/db.py` and `tests/test_recovery.py`.

### Q2. What happens if a failure occurs between a state update and publication of the next event?

The database stores the next step directly. For notifications and compensation, the runtime writes an outbox entry with the transition. A crash before commit rolls back both. After commit the relay can read the message even after restart. The relay reserves an attempt before sending and may resend after a lost ACK. The receiver stores `message_id`. A stale `delivery_id` cannot acknowledge a new attempt. By default, eight failed attempts send a message to the dead-letter queue (DLQ) for inspection and explicit retry.

Incoming `event_id` values are unique across the database. The runtime atomically records the inbox entry, any transition and the receipt. A repeated ID produces a `duplicate` receipt. The caller also receives an explicit outcome for a wrong state or stale `approval_id`. A corrected event needs a new ID.

> See `_cas`, `submit_event` and `claim_outbox` in `src/agentrt/store.py`, `_outbox_loop` in `src/agentrt/worker.py`, `tests/test_relay.py` and `tests/test_events.py`.

### Q3. Which operations may be repeated, and how do you limit the consequences of retries?

Repeating `create` with the same tenant and key returns the existing job. Work without a checkpoint may repeat, including LLM and tool calls. The runtime caps attempts and applies exponential backoff with jitter. Before accepting a write, it checks the lease and the identity of the current attempt. This check cannot stop an in-flight network request.

Publication is a separate step keyed by `job_id:publish`. The test receiver deduplicates requests. Two physical attempts produced one logical effect in the lost-ACK tests. This result applies only to receivers with that contract. The workflow as a whole offers no exactly-once guarantee.

> See `src/agentrt/agent.py`, `src/agentrt/publisher.py`, `tests/test_idempotency.py` and `tests/test_ownership.py`.

<!-- page -->

## 5.1. Races and limits of the guarantees

### Q4. How do you resolve races between cancellation, deadline expiry, and completion?

SQLite serializes writes. Each transition checks the job version and verifies that the job is still active. The first committed terminal transition wins. Valid approval, completion, failure and lease-loss handling check the deadline inside the transaction. Cancellation can win even after the deadline if the timer has yet to commit TIMED_OUT. The outcome depends on transaction order and time checks. Packet dispatch time alone cannot determine it.

After cancellation, workers cannot claim a new step and late results cannot advance the job. An HTTP call already in progress may finish. If publication started, the runtime records a compensating action. The receiver retains a retraction marker even if DELETE arrives before POST. Irreversible operations require a different contract.

> See `cancel`, `_apply_event`, `complete_step` and `fail_step` in `src/agentrt/store.py`, `tests/test_races.py`, `tests/test_relay.py` and experiment E5.

### Q5. What ensures fairness, and what happens during sustained overload?

FIFO picks the earliest ready eligible step. DRR persists each tenant's credit and the scheduling cursor. A tenant earns a weighted quantum and pays the estimated cost of a step based on its class. Within a tenant, effective priority increases with wait time divided by the aging interval. With sustained demand and bounded priorities, aging reduces the risk of starvation. Wait time has no guaranteed upper bound. Long steps run without preemption and short jobs compete again at every step boundary.

Global and per-tenant quotas cap open attempts. The admission limit includes jobs waiting for events. When capacity runs out, the API returns HTTP 429. Admission isolation also requires `max_queue_per_tenant`. Quotas can leave slots idle. Persistent overload can lead to rejections and missed deadlines.

> See `src/agentrt/scheduler.py`, `create_job` and `claim_next` in `src/agentrt/store.py`, `tests/test_admission.py`, `tests/test_scheduling.py` and `results/tables/current/`.

### Q6. Which guarantees come from your chosen infrastructure, and which do you implement in application code?

SQLite provides atomicity, unique constraints and enforcement of application-defined triggers. WAL with `synchronous=NORMAL` supports process restarts. A power loss can discard recent commits. SQLite allows one writer at a time. There is no external broker. HTTP carries requests and Docker runs processes and mounts volumes. The application defines legal transitions, timers, attempt ownership, outbox delivery, the DLQ and scheduling. The receiver must deduplicate remote effects.

> See `src/agentrt/db.py`, `states.py`, `publisher.py`, `docker-compose.yml` and `tests/test_states.py`. For the oral version see `docs/answers.md`.

<!-- page -->

## 6. Reproduction and acceptance checks

From the repository root in a Python 3.13.7 virtual environment, run `python -m pip install -r requirements.txt -r requirements-report.txt`. Set `export PYTHONPATH=src` in Bash or `$env:PYTHONPATH = "src"` in Windows PowerShell. Run `python -m pytest -q`. The offline subset runs with `python scripts/test_offline.py`.

### Collect new measurements

Use a fresh `results/work/recheck` directory. These commands reproduce the local receiver experiment. To test HTTP separately, use `--publisher http` and a different output directory.

`python -m experiments.exp_recovery --publisher local --reps 10 --out results/work/recheck`

`python -m experiments.exp_events --race-reps 300 --seed 7 --out results/work/recheck`

`python -m experiments.exp_load --seeds 11,12,13,14,15 --policies fifo,drr,drr_iso --scale 0.1 --out results/work/recheck`

`python -m experiments.exp_load --seeds 11,12,13,14,15 --policies drr --scale 0.1 --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --out results/work/recheck`

`python -m experiments.ci_check results/work/recheck --reps 10 --race-reps 300 --with-load --approval`

The main and approval load experiments took 727.66 and 252.17 real seconds, respectively. The single-seed run in `results/smoke` is excluded from the final tables.

### Rebuild from the published measurements

`python -m experiments.make_report` validates `results/verified/` and rebuilds the tables, figures, interactive page, report and one-page guide. Run `python scripts/check_report.py` for an independent check. To compare a new run without replacing the saved data, use `python -m experiments.part3_audit --source results/work/recheck --output results/work/comparison`.

| Criterion | Weight | Evidence and limitations |
| --- | --- | --- |
| Recovery | 30 | S1–S4 and tests/test_ownership.py. HTTP ran on 57499ee. |
| Lifecycle | 25 | E1–E7 and tests/test_relay.py. Remote cancellation remains unverified. |
| Scheduling | 25 | Paired traces and slot measurements on five seeds at accelerated speed. |
| Analysis | 20 | Raw data, scripts and 51 offline checks. Check CI for the exact revision. |

> The instructor assigns the weights. This report assigns no final grade. See `ACCEPTANCE_AUDIT.md` and `FIXES_AND_LIMITATIONS.md` for full coverage and limitations.
