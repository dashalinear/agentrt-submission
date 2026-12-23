# AgentRT · course acceptance audit

**The numbers in the headings are course weights.** The primary simulator study in [results/verified](results/verified) was published at `276114c`. It covers S1–S4, E1–E7 and five matched arrival traces. [CI for that revision](results/ci-276114c/README.md) recorded 90 passed Linux tests, two passing subtests, one Starlette test client deprecation warning and a successful Windows demo on Python 3.13.7. The newer runtime, demonstration and checks require their own CI results. [Later regression evidence](results/README.md) under `results/postfix/` stays outside the primary populations. Containers remain unverified locally.

✅ marks evidence within the stated scope. ⚠️ marks a partial check or significant limitation. ❌ marks a target run that was unavailable. A test link identifies what the test checks. See the [offline run log](results/verified/offline_tests.txt) for which tests ran locally.

[Environment](results/verified/recovery_meta.json) · [Evidence check](results/verified/evidence_check.txt) · [Report](REPORT.md) · [Architecture](docs/architecture.md) · [Fixes and limitations](FIXES_AND_LIMITATIONS.md)

## 1. Recovery and idempotency · 30

| Requirement | Implementation | Evidence and scope | Status |
|---|---|---|---|
| Multistep report, action selection and budgets | [Agent and decide](src/agentrt/agent.py), [budgets](src/agentrt/config.py) | [Successful path](tests/test_smoke.py), [budget exhaustion](tests/test_retry.py). The [tool choice test](tests/test_decide.py) uses a stubbed model response. No new live model example was available. | ⚠️ |
| Durable job ID, tenant ID, creation time, deadline, priority and limits | [Schema](src/agentrt/db.py), [creation and timer](src/agentrt/store.py) | The database retains version, next step, results and attempts. [Timer after restart](tests/test_timers_and_slots.py) covers a single-host process failure. | ✅ |
| Repeated creation with the same key | [Unique index](src/agentrt/db.py), [lookup before quota checks](src/agentrt/store.py) | The [CREATE demo](demo_recorded_output.txt) returned one `job_id`. The [full queue test](tests/test_admission.py) covers a saturated tenant. Keys are tenant-scoped and repeated creation does not compare request bodies. | ✅ |
| S1 · Crash between steps | [Scenario](experiments/exp_recovery.py), [step commit](src/agentrt/store.py) | [All 10 jobs succeeded](results/verified/recovery_runs.csv). The replacement process resumed without replaying committed steps or requiring a manual job edit. | ✅ |
| S2 · Crash during model call, lease loss and fencing | [Ownership checks](src/agentrt/store.py), [recovery](src/agentrt/store.py) | [S2a and S2b](results/verified/recovery_runs.csv) each produced 10 retries and 10 unknown outcomes across 10 jobs. Reusing the worker name gave no early claim. See [expiry and mismatched attempt tests](tests/test_ownership.py). | ✅ |
| S3 · External effect before ACK loss | [Stable key](src/agentrt/agent.py), [receiver key and hash](src/agentrt/publisher.py) | [S3a and S3b](results/verified/recovery_runs.csv) each recorded 20 requests, 10 logical publications and 0 duplicates. The local receiver simulates a lost response. Computation can repeat. | ✅ |
| S4 · Step timeout, temporary and permanent errors, finite budget | [Execution](src/agentrt/worker.py), [backoff](src/agentrt/store.py) | [All 10 S4 jobs](results/verified/recovery_runs.csv) reached FAILED with a reason after four attempts each. S4 injects transient errors. The [timeout regression](tests/test_defense_regressions.py) tests actual timeout exhaustion. Separate [retry tests](tests/test_retry.py) cover permanent errors and delay intervals. | ✅ |
| Recovery and completion times with and without faults, repeated model or tool calls, logical duplicates | [Measurement code](experiments/exp_recovery.py), [step log](results/verified/recovery_step_runs.jsonl) | [Part 1 tables](REPORT.md) distinguish process launch from worker readiness. The baseline and six variants use 10 jobs each, seeds 1000–1009. Medians and ranges summarize small samples. | ✅ |
| Extra tokens and cost | [Call log](results/verified/recovery_calls.jsonl), [calculation](experiments/exp_recovery.py) | Estimated additional tokens totalled 2,994 in each of S2a and S2b. Pricing is illustrative. A request without a response reveals neither the actual charge nor a strict upper bound. | ⚠️ |

**Finding.** With the receiver database intact, repeating the original key and body yielded one logical publication. This depends on the test receiver’s contract. A model or tool call can run again even when only the current attempt may commit a local checkpoint.

## 2. Event-driven lifecycle · 25

| Requirement | Implementation | Evidence and scope | Status |
|---|---|---|---|
| Create a job, read status, send an event and cancel | [CLI](src/agentrt/cli.py), [HTTP API](src/agentrt/api.py), [commands](README.md) | See the [CLI recording](demo_recorded_output.txt) and [driver](demo). The [concurrent HTTP test](tests/test_idempotency.py) ran under [CI for `276114c`](results/ci-276114c/README.md). The test client exercises the application in process. | ⚠️ |
| Event schema, correlation and rejection | [Format](docs/architecture.md), [handling](src/agentrt/store.py) | The path holds `job_id`. The body carries `event_id`, `type` and `payload`. [Tests](tests/test_events.py) cover stale `approval_id`, the wrong state, revision and rejection after all revisions are used. | ✅ |
| Post-commit delivery, ACKs and bounded retries | [Inbox and outbox](src/agentrt/db.py), [relay](src/agentrt/worker.py) | [Relay tests](tests/test_relay.py) cover migration, a crash after sending, a stale ACK, the DLQ and manual replay. The default [budget](src/agentrt/config.py) is 8 attempts. Undelivered compensation may need operator intervention. | ✅ |
| E1 · Timely approval and latency | [Measurement](experiments/exp_events.py) | [100 successful approvals](results/verified/events_e1_approval.csv). Time to the transition timestamp had p50 0.035 ms and p95 1.312 ms (N=100). Time to return after commit had p95 2.602 ms (N=100). These are local Store calls. | ✅ |
| E2 · Deadline while waiting or queued | [Timers](src/agentrt/store.py) | [All 40 unanswered jobs](results/verified/events_e2_timeout.csv) reached TIMED_OUT. A [separate test](tests/test_timers_and_slots.py) checks expiry in the queue and restart. | ✅ |
| E3 · Repeated event | [Global event_id](src/agentrt/store.py) | [250 deliveries](results/verified/events_summary.json) produced 50 applications, 200 duplicates and 50 publications. No transition occurred twice. | ✅ |
| E4 · Late response | [Terminal state protection](src/agentrt/db.py) | [40 late events](results/verified/events_e4_late.csv) were ignored after cancellation or timeout. State and version stayed unchanged. | ✅ |
| E5 · Approval, cancellation and completion near the deadline | [Scenario](experiments/exp_events.py), [targeted checks](tests/test_races.py) | [300 races](results/verified/events_summary.json) used seed 7 and planned cancellation offsets within ±50 ms. Outcomes were 189 successes, 59 cancellations and 52 timeouts. After 20 withdrawals, 0 unsuccessful jobs retained an active publication. | ✅ |
| E6 · Restart during approval wait | [Recovery](src/agentrt/worker.py) | [15 observations](results/verified/events_e6_restart_wait.csv), 5 each for a response during downtime, a response after restart and expiry. `approval_id` and deadline survived. Each group is small. | ✅ |
| E7 · Cancellation in each nonterminal state and time to stop | [Final attempt measurement](experiments/exp_events.py), [tests](tests/test_cancel.py) | [Observed groups](results/verified/events_summary.json) were QUEUED 14, WAITING_EVENT 15 and RUNNING 16. For RUNNING, p50 was 47.545 ms and exploratory p95 was 94.945 ms (N=16). This measures local attempt closure. Remote stop time is unknown. | ⚠️ |
| Prevent invalid transitions and updates to terminal rows | [Transition table](src/agentrt/states.py), [triggers](src/agentrt/db.py) | E1–E7 recorded [7,313 entries](results/verified/events_transitions.jsonl), including creation. The [checker](experiments/ci_check.py) found 0 invalid transitions and 0 terminal changes. [Direct SQL tests](tests/test_states.py) belong to full pytest. | ✅ |
| Correlate logs | [Structured records](src/agentrt/logs.py), [worker log](src/agentrt/worker.py) | In [LOGS](demo_recorded_output.txt), `job_id` links a step carrying `attempt` to an event carrying `event_id`. Approval events can arrive without an active step. | ✅ |

**Race rule.** The first valid terminal transition to commit wins. Valid approval and step completion check the deadline inside the transaction. Cancellation can commit `CANCELLED` after the wall-clock deadline while the timer is pending. Late results are discarded. An unsuccessful job that started publication requires compensation. [The receiver remembers a withdrawal even when DELETE precedes POST](tests/test_relay.py). Repeat runs check these invariants. The proportions of outcomes can vary.

## 3. Backpressure and scheduling · 25

The main experiment uses a simulator. Durations below are in virtual seconds at `time_scale=0.1`. Seeds 11, 12, 13, 14 and 15 define arrival plans of 607, 605, 599, 639 and 544 requests respectively, totalling 2,994 per policy. Actual admission timestamps depend on operating system scheduling. [Parameters](results/verified/load_meta.json) · [Validation summary](results/tables/current/checks.json)

| Requirement | Implementation | Evidence and scope | Status |
|---|---|---|---|
| Global and per-tenant concurrency limits | [Transactional claim](src/agentrt/store.py) | [Two processes sharing a database](tests/test_admission.py). [Overlapping attempt intervals](results/tables/current/runs.csv) stayed within 6 global and 6 per-tenant slots under FIFO and DRR, and 6 global and 3 per-tenant slots under `drr_iso`. | ✅ |
| Admission limits and visible rejection | [Quota checks](src/agentrt/store.py), [rejections](results/verified/load_rejections.csv) | QUEUED, RUNNING and WAITING_EVENT share a limit of 150. `drr_iso` also caps each tenant at 100. The [CLI](demo_recorded_output.txt) returns exit code 2 and a reason. The API implements [HTTP 429](src/agentrt/api.py). | ✅ |
| Approval waits release the slot | [Attempt closure](src/agentrt/store.py) | [One-slot test](tests/test_timers_and_slots.py), [return within quota](tests/test_admission.py). A separate [five-run DRR study](results/tables/current_approval/runs.csv) used a 50% approval probability and a 20 s delay. | ✅ |
| FIFO and a fair scheduler on the same input | [DRR and aging](src/agentrt/scheduler.py), [generator](experiments/exp_load.py) | [15 runs with matched inputs](results/tables/current/runs.csv), three tenants and two classes. Steady load to 150 s, a heavy-tenant burst to 240 s and recovery to 480 s. FIFO and DRR share limits. `drr_iso` changes two quotas. | ✅ |
| p50, p95 with group N and maximum | [Observations](results/verified/load_jobs.csv), [aggregation](experiments/part3_audit.py) | [18 rows](results/tables/current/groups.csv) by policy, tenant and class. Each successful job contributes the total wait of its ready steps. `N_wait` equals `succeeded`. `N_admitted` counts all admissions. | ✅ |
| Distributions and variation across seeds | [ECDF](results/tables/current/ecdf.csv), [90 per-seed rows](results/tables/current/by_seed.csv), [matched comparison](results/tables/current/matched.csv) | Groups have 127–730 successes pooled across five traces and 17–171 per trace. Bootstrap samples draw entire traces. Five original traces support exploratory intervals only. Rare tails remain uncertain. | ⚠️ |
| Oldest job age, queue and active steps over time | [Direct samples](results/verified/load_timeseries.csv), [group breakdown](results/tables/current/timeseries.csv) | Job age since creation differs from time since the step became ready. [Age at final queue exit](experiments/part3_audit.py) includes expiry in the queue. Samples can miss brief peaks. | ✅ |
| Throughput, rejection, expiry and resource shares | [Group results](results/tables/current/groups.csv), [policy results](results/tables/current/policies.csv) | Throughput divides completions by total run duration. Burst shares use time within the burst spent on steps with `outcome=ok`, including steps of jobs that later expired. | ✅ |
| Starvation risk, priorities, long steps and isolation | [Priority breakdown](results/tables/current/by_priority.csv), [analysis](REPORT.md) | DRR allocates estimated work across tenants. Aging raises priority within a tenant. Running steps cannot be preempted. A finite experiment gives no upper bound on waiting under sustained overload. | ⚠️ |

### Interpreting the comparison

All times in the policy table use virtual seconds. The [five-trace summary](results/tables/current/policies.csv) measures maximum wait among successful jobs. Age is the longest time from creation to final queue exit among admitted jobs. Resource shares refer to the burst phase.

| Policy | Succeeded | Rejected | Expired | Successes/s | Max wait, s | Max age, s | heavy / light1 / light2, % |
|---|---:|---:|---:|---:|---:|---:|---|
| FIFO | 2,108 | 354 | 532 | 0.870 | 111.06 | 120.24 | 85.61 / 5.92 / 8.47 |
| DRR | 2,135 | 228 | 631 | 0.882 | 152.58 | 161.71 | 76.82 / 9.89 / 13.29 |
| drr_iso | 1,902 | 505 | 587 | 0.785 | 190.11 | 200.04 | 64.19 / 15.21 / 20.60 |

- DRR reduced tail waits for both light tenants in both classes. For `light1` short jobs, p95 fell from 47.80 s (N=301) to 1.19 s (N=345) while the median rose from 0.0404 to 0.0554 s. For `heavy` long jobs, the median rose from 64.25 to 88.31 s and p95 rose from 107.15 s (N=533) to 145.66 s (N=572). See [all groups](results/tables/current/groups.csv).
- For `heavy` short jobs, selection matters. Among the same successful arrivals, p95 rose from 29.35 s (N=585) to 53.62 s (N=585). This distribution excludes rejections. With a shared limit, DRR rejected 20 `light1` and 19 `light2` submissions. Under `drr_iso` both had 0 rejections and overall throughput fell. See [matched arrivals](results/tables/current/matched.csv) and [rejections](results/tables/current/policies.csv).
- Recalculation from raw CSVs confirmed successes, p50, p95, maxima, rejections and expirations for all 18 pooled and 90 per-seed rows. The approval series has separate checks for [6 groups](results/tables/current_approval/groups.csv) and [30 per-seed rows](results/tables/current_approval/by_seed.csv). The main series contains 6,145 successful jobs and 50,106 [step attempts](results/verified/load_step_runs.csv). Counting attempts would give extra weight to jobs with more steps.

**Why counts can differ from admitted jobs.** An [approval snapshot](results/verified/loadappr_timeseries.csv) for seed 12 at 216.267 s shows 130 ready jobs, 6 open attempts and 14 jobs awaiting approval, but only 149 unfinished jobs. [One job](results/verified/loadappr_jobs.csv) had already expired. Its [attempt](results/verified/loadappr_step_runs.csv) closed at 216.2727 s and occupied a slot until then. Another [18 snapshots](results/tables/current_approval/threshold_cases.csv) show free slots alongside queued jobs and pending approvals. A single sample cannot explain idle capacity. A separate test checks whether approval waits consume slots.

## 4. Reproducibility and analysis · 20

| Requirement | Sources | Evidence and scope | Status |
|---|---|---|---|
| Technology choice, rationale, components, states and startup | [README](README.md), [quick reference](README.en.md), [architecture](docs/architecture.md) | Custom Python runtime, SQLite WAL, one writer. The guide covers transactions, direct database polling, retries and the power-loss risk of `synchronous=NORMAL`. | ✅ |
| Pinned versions and infrastructure | [Python](.python-version), [dependencies](requirements.txt), [report build](requirements-report.txt), [Dockerfile](Dockerfile), [Compose](docker-compose.yml), [CI](.github/workflows/ci.yml) | Python 3.13.7 is pinned in three places. Measurements used macOS arm64, Python 3.12.16 and SQLite 3.55.0. Linux installed the pinned dependencies for `276114c`. | ⚠️ |
| Commands for crashes, duplicates and load | [Instructions](README.md#experiments-and-results), [S1–S4](experiments/exp_recovery.py), [E1–E7](experiments/exp_events.py), [load](experiments/exp_load.py) | [Full dataset](results/verified) and a [separate smoke test](results/smoke/check.txt) for seed 11 across three policies. Smoke observations are excluded from the main series. | ✅ |
| Automated checks for key guarantees | [Tests](tests), [offline modules](scripts/test_offline.py), [saved run](results/verified/offline_tests.txt), [additional checks](results/verified/submission_checks.txt) | The 51-check offline subset passed repeatedly, with one run saved. It covers recovery, races, terminal states, events, cancellation, limits, DLQ and analysis. Five separate regression tests passed for admission, parallel SQLite connections, the Makefile and invalid evidence. | ⚠️ |
| Full pytest and CI for the changed revision | [Workflow](.github/workflows/ci.yml), [environment limits](FIXES_AND_LIMITATIONS.md) | The recorded CI covered `276114c`. Check Linux and Windows for the exact submitted SHA. The local machine lacked the pinned interpreter and package installation failed at the DNS lookup. | ⚠️ |
| Report, environment, raw measurements, tables and figures | [Report](REPORT.md), [build](experiments/make_report.py), [figures](charts/build.py), [interactive version](charts/part3.html) | Raw observations and parameters are available for each study. The planned inputs can be reproduced. Exact latencies depend on machine load. | ✅ |
| Real-model runs separate from simulation | [Local series](results/real_llm/calls.jsonl), [server series](results/real_llm_server/calls.jsonl), [analysis](REPORT.md) | Each archive has 3 ordinary jobs. The local run logged 9 calls, including 3 `request_approval` decisions. The server logged 6 draft calls. The revised runtime has no new live model series. | ⚠️ |
| Presentation readiness | [PPTX](presentation.pptx), [PDF](presentation.pdf), `AgentRT_Defense.html`, [demo](demo_script.md) | 12 main slides and 13 reserve slides. The [Bash recording](demo_recorded_output.txt) ran on macOS and Python 3.12.16 in 15.10 s. [Timed input](demo/rehearsal/README.md) produced a PASS after 201.43 s. Speech timing is an estimate. | ⚠️ |
| Windows PowerShell, Docker Compose and HTTP | [Readiness checks](docker-compose.yml), [Windows job](.github/workflows/ci.yml), [prerequisites](demo_script.md) | On `276114c` the [Windows run](results/ci-276114c/windows-demo.txt) completed all eight stages in 22.36 s. The Linux tests covered HTTP on `276114c`. Compose was unavailable locally. | ⚠️ |
| Exclude keys and private endpoints from exports | [Export test](tests/test_ci_evidence.py), [archive script](scripts/make_submission.py) | The offline run includes model export checks. Inspecting the current snapshot gives no assurance about earlier commits. | ⚠️ |

### Evidence after the primary study

- [Runtime regressions](tests/test_defense_regressions.py) cover cancellation both before a send and after the receiver commits, expiry, retry exhaustion, token accounting, invalid decisions, consistent HTTP status reads, configuration validation, worker failure and DRR weight refresh.
- The [demo tests](tests/test_defense_demo.py) compare terminal versions, publication counts and worker IDs with SQLite and JSON records. The [later Bash run](demo/rehearsal/bash_auto.txt) took 15.20 s without pauses at `269a2c9`. It is separate from the screenshot recording.
- [Experiment tests](tests/test_experiment_boundaries.py) require explicit model prices for monetary estimates and validate recovery fault coverage. [Report tests](tests/test_report_scope.py) distinguish expiry from arrival time and derive actual cancellation populations.
- The [DRR burst analysis](REPORT.md) counts 580 eventual heavy short expirations among jobs admitted from burst arrivals. Of these, 154 occurred during the burst and 426 later. Each refers to the same primary workload.

### Six required report questions

| Question | Report | Slide and oral answers | Evidence |
|---|---|---|---|
| Q1. Where is state stored? | [Storage](REPORT.md) | [Q1](docs/answers.md) | [Schema](src/agentrt/db.py) |
| Q2. What if a crash interrupts event delivery? | [Transactions](REPORT.md) | [Q2](docs/answers.md) | [Relay tests](tests/test_relay.py) |
| Q3. What can repeat? | [Retry boundaries](REPORT.md) | [Q3](docs/answers.md) | [Receiver](src/agentrt/publisher.py) |
| Q4. How are races resolved? | [Transition order](REPORT.md) | [Q4](docs/answers.md) | [Race tests](tests/test_races.py) |
| Q5. What supports fairness under overload? | [Quotas](REPORT.md) | [Q5](docs/answers.md) | [Scheduler](src/agentrt/scheduler.py) |
| Q6. What do the infrastructure and application each guarantee? | [Responsibilities](REPORT.md) | [Q6](docs/answers.md) | [Database transactions](src/agentrt/db.py), [worker](src/agentrt/worker.py) |

### Cross-checks against the original revision

Line references inside the two archived cross-check files refer to commit `43fdfc0`. The historical Windows and Linux observations remain separate from the current study.

- [Parts 1 and 2](docs/audit/part12_crosscheck.csv) contain 628 checks. The original E5 text said ±60 ms. The scheduler samples ±50 ms relative to the deadline. The observed dispatch can slip outside that window.
- [Part 3](docs/audit/part3_crosscheck.csv) contains 326 checks. The previous `drr_iso` summary gave age as 200.00 s. Using actual queue exit gave 200.07 s. The current series recomputes age from its own observations. Earlier wait samples included all admissions. The current tables separate successes from admissions.

### Outstanding checks

1. Install both pinned dependency sets in a clean Python 3.13.7 environment. Run full pytest and exercise concurrent HTTP requests. Check the Linux and Windows Actions jobs for the exact published branch SHA.
2. Recheck the Windows job on the new revision and start Compose with the HTTP receiver. Repeat a crash after external publication and verify that one logical record remains. See the [demo instructions](demo_script.md).
3. With model access, run a separate series and retain a decision log without secrets. Add independent arrival traces to refine tail estimates. Keep archived observations separate from the current series.

To check the saved observations again, run these commands from the repository root after [setting up the environment](README.md#installation-and-verification).

```text
python scripts/test_offline.py
python -m unittest discover -s tests -p test_submission.py -v
python -m unittest discover -s tests -p "test_defense*.py" -v
python -m unittest discover -s tests -p test_report_scope.py -v
python -m unittest discover -s tests -p test_experiment_boundaries.py -v
python -m experiments.ci_check results/verified --with-load --approval --reps 10 --race-reps 300
python -m experiments.ci_check results/smoke --load-only --smoke
```
