# AgentRT · evidence by slide

The order covers 12 main slides and 13 backups. Compare the slide text, table cells and chart observations below against the listed source fields. Slide numbers and axis ticks are navigation and scale marks. The implementation and units are in `defence/slides.py` and `defence/build.mjs`. The English script is in `defence/notes.json`.

The simulator study uses `results/verified/` on macOS, with separate historical Windows and Linux minimum sample counts on slide 10. The real-model archives and CI runs are independent. The PR evidence covers `57499ee`. Later local changes are identified on slide 24. All paths start at the repository root. Slide 12 uses the course rubric supplied by the instructor.

## 01 · AgentRT

Long-running agent tasks and an event-driven harness

S1 checks checkpoint reuse. S3b compares requests with logical receiver records. Compare successful waits by tenant and class for FIFO and DRR.

- **Recovery**  A new worker resumes from a durable checkpoint.
- **Redelivery**  The test receiver records one publication after a lost reply.
- **Scheduling**  DRR shortens the longest waits for light tenants at a cost to heavy jobs.

**Evidence**

- results/verified/recovery_runs.csv, grouped by case. N counts jobs. Repeats sum repeated_llm_calls and repeated_tool_calls separately.
- REPORT.md, sections 1 and 1.1. Recovery starts at worker readiness. results/verified/recovery_calls.jsonl and recovery_step_runs.jsonl.
- results/verified/load_jobs.csv, wait_total_v by policy, tenant and job_class. results/tables/current/groups.csv, p50_v, p95_v, N_wait, max_v and admitted_* with N_admitted.
- REPORT.md, sections 3 and 3.1. experiments/part3_audit.py. One observation per job. Time unit is the virtual second.

[results/verified/recovery_runs.csv](results/verified/recovery_runs.csv) · [results/tables/current/groups.csv](results/tables/current/groups.csv) · [tests/test_recovery.py](tests/test_recovery.py)

## 02 · Why run the agent on SQLite?

A report can outlive its worker, its approval request or the connection to the publisher

The agent chooses actions in `step_decide`. Database triggers validate transitions. The store claims and commits steps, while the worker coordinates execution.

- **Report agent**  Fetch documents and draft a report. A decision step can request more evidence, ask for approval or finish.
- **SQLite WAL**  Transactions commit a step and its checkpoint together. Database triggers reject illegal transitions. One writer serializes changes.
- **AgentRT**  The harness decides when to retry, which worker may write and who gets the next execution slot.

A single host makes process failures easy to reproduce. Losing the host is outside this experiment.

**Evidence**

- README.md, Why build a runtime? src/agentrt/agent.py, decision and publication steps.
- src/agentrt/db.py, connection and triggers. src/agentrt/store.py, _cas and complete_step.

[src/agentrt/agent.py](src/agentrt/agent.py) · [src/agentrt/db.py](src/agentrt/db.py) · [src/agentrt/store.py](src/agentrt/store.py) · [src/agentrt/worker.py](src/agentrt/worker.py)

## 03 · What survives a worker restart?

The store records the next step, completed results, deadlines and approval identity

The HTTP API and CLI enter the store. A worker calls tools, the model and the separate test publisher. The diagram shows QUEUED to RUNNING and back, RUNNING to WAITING_EVENT and WAITING_EVENT back to QUEUED. Repeated QUEUED labels denote one state. See `ALLOWED_TRANSITIONS` for terminal edges, including failure on rejection after the revision budget runs out.

Any active job can cancel or time out. Running and waiting jobs can fail. Only a running job can succeed.

**Evidence**

- src/agentrt/states.py, ALLOWED_TRANSITIONS. src/agentrt/db.py, jobs and step_results.
- src/agentrt/store.py, claim_next, _apply_event and complete_step. src/agentrt/worker.py, outbox relay. src/agentrt/publisher.py, receiver storage.

[src/agentrt/api.py](src/agentrt/api.py) · [src/agentrt/cli.py](src/agentrt/cli.py) · [src/agentrt/runtime.py](src/agentrt/runtime.py) · [src/agentrt/states.py](src/agentrt/states.py) · [src/agentrt/store.py](src/agentrt/store.py) · [src/agentrt/db.py](src/agentrt/db.py) · [src/agentrt/publisher.py](src/agentrt/publisher.py)

## 04 · Which retries can change the result?

An approval carries event_id, job_id, type and payload. The payload identifies the approval request

`create_job` looks up the tenant and key. `submit_event` records an event and its receipt. `_apply_event` checks `approval_id`. `_cas` inserts outbox messages. The test receiver checks the key and request body before replay.

| Boundary | Identity | What happens on replay |
| --- | --- | --- |
| Create | Tenant and key | The same key returns the existing job within that tenant. |
| Approval | event_id and approval_id | The inbox detects duplicates. A wrong state or stale approval cannot advance the job. |
| Notification | Outbox message ID | One transaction writes the state and outbox row. A relay retries delivery. |
| Publication | Idempotency-Key | After a lost ACK, the receiver returns the existing record for job_id:publish. |

LLM and tool attempts can repeat. The receiver’s durable key limits the logical publication to one.

**Evidence**

- src/agentrt/api.py, EventIn and routes. src/agentrt/store.py, create_job, submit_event and _outbox.
- src/agentrt/publisher.py, publish and notify. tests/test_idempotency.py, tests/test_relay.py.
- results/verified/recovery_runs.csv, grouped by case. N counts jobs. Repeats sum repeated_llm_calls and repeated_tool_calls separately.
- REPORT.md, sections 1 and 1.1. Recovery starts at worker readiness. results/verified/recovery_calls.jsonl and recovery_step_runs.jsonl.

[src/agentrt/store.py](src/agentrt/store.py) · [src/agentrt/publisher.py](src/agentrt/publisher.py) · [tests/test_events.py](tests/test_events.py) · [tests/test_idempotency.py](tests/test_idempotency.py) · [tests/test_relay.py](tests/test_relay.py)

## 05 · A retry can repeat work without a second publication

Simulator, 10 jobs per row. Resume time is the median from worker readiness to the next step

For each `case`, count jobs and sum `repeated_llm_calls`, `repeated_tool_calls`, `logical_duplicates`, `unknown_outcome_calls`, `publish_physical` and `publish_logical`. Take the median of recorded `resume_after_ready_s`. A displayed zero may reflect rounding. A dash means no replacement worker. S4 counts retries following the first failure.

| Failure scenario | N | LLM repeats | Tool repeats | Duplicates | Resume (s) |
| --- | --- | --- | --- | --- | --- |
| S1   Between steps | 10 | 0 | 0 | 0 | 0.000 |
| S2a   LLM call, new worker label | 10 | 10 | 0 | 0 | 2.007 |
| S2b   LLM call, same label | 10 | 10 | 0 | 0 | 2.006 |
| S3a   After publisher commit | 10 | 0 | 0 | 0 | 1.809 |
| S3b   Lost ACK, worker alive | 10 | 0 | 0 | 0 | – |
| S4   Repeated transient errors | 10 | 30 | 0 | 0 | – |

Each interrupted-call group had 10 unknown outcomes. Each lost-reply group sent 20 requests for 10 records.

**Evidence**

- results/verified/recovery_runs.csv, grouped by case. N counts jobs. Repeats sum repeated_llm_calls and repeated_tool_calls separately.
- REPORT.md, sections 1 and 1.1. Recovery starts at worker readiness. results/verified/recovery_calls.jsonl and recovery_step_runs.jsonl.
- experiments/exp_recovery.py, CASES. S4 exhausted all four attempts. A dash means no replacement worker.

[results/verified/recovery_runs.csv](results/verified/recovery_runs.csv) · [results/verified/recovery_calls.jsonl](results/verified/recovery_calls.jsonl) · [results/verified/recovery_step_runs.jsonl](results/verified/recovery_step_runs.jsonl) · [experiments/exp_recovery.py](experiments/exp_recovery.py)

## 06 · When cancellation and completion race

The first terminal transaction wins. Approval and completion also check the deadline inside the transaction

E1 to E6 map to driver functions for timely approval, no reply, duplication, late delivery, races and restart. For E5 inspect `terminal_from`, `final` and `terminal_ts_minus_deadline_ms`. Check the withdrawal marker independently of job state.

- **E1 and E2**  A matching approval resumes work. Without a reply, the deadline covers both queueing and waiting.
- **E3 and E4**  The inbox filters a repeated event. A late approval leaves a cancelled or timed-out job unchanged.
- **E5 and E6**  Cancel can win after the deadline if the timer has yet to commit. Restart preserves the approval ID and deadline.

After cancel, new claims stop. A remote call may finish. The receiver can retract a publication and reject a late POST.

**Evidence**

- REPORT.md, section 2. results/verified/events_e1_approval.csv through events_e7_cancel_stop.csv. experiments/exp_events.py, e1_approval_on_time through e7_cancel_stop.
- results/verified/events_transitions.jsonl, src/agentrt/store.py, cancel, _apply_event and complete_step.
- tests/test_races.py and tests/test_relay.py. src/agentrt/publisher.py, retract and publish.

[results/verified/events_e1_approval.csv](results/verified/events_e1_approval.csv) · [results/verified/events_e2_timeout.csv](results/verified/events_e2_timeout.csv) · [results/verified/events_e3_duplicates.csv](results/verified/events_e3_duplicates.csv) · [results/verified/events_e4_late.csv](results/verified/events_e4_late.csv) · [results/verified/events_e5_races.csv](results/verified/events_e5_races.csv) · [results/verified/events_e6_restart_wait.csv](results/verified/events_e6_restart_wait.csv) · [tests/test_races.py](tests/test_races.py) · [tests/test_relay.py](tests/test_relay.py) · [src/agentrt/store.py](src/agentrt/store.py)

## 07 · An approval changes state before work resumes

200 duplicate and 40 late deliveries. No illegal transitions or terminal changes in 7,313 records

For E1 use `event_to_transition_ms`, `event_to_commit_return_ms` and `event_to_next_step_start_ms`. Take E7 `stop_latency_ms` where `cancel_in=RUNNING`. Each row gives the median, interpolated 95th percentile, sample count and extremes. Sum E3 `duplicates`, count E4 late rows and inspect `version_changed`. Count all transition records including creation and check edges and terminal states.

| Measured interval | p50 (ms) | p95 (ms) and N | Range (ms) |
| --- | --- | --- | --- |
| E1   Event to transition | 0.035 | 1.312 (100) | 0.015–19.748 |
| E1   Return after commit | 0.165 | 2.602 (100) | 0.085–19.839 |
| E1   Next step starts | 1.706 | 3.943 (100) | 0.261–20.977 |
| E7   Running attempt stops | 47.545 | 94.945 (16) | 14.330–95.020 |

The stop-time tail is indicative. WAITING_EVENT reserves admission capacity and releases the execution slot.

**Evidence**

- REPORT.md, section 2. results/verified/events_e1_approval.csv through events_e7_cancel_stop.csv. experiments/exp_events.py, e1_approval_on_time through e7_cancel_stop.
- results/verified/events_transitions.jsonl, src/agentrt/store.py, cancel, _apply_event and complete_step.
- tests/test_timers_and_slots.py, tests/test_admission.py. E7 measures local closure after jobs.finished_at.

[results/verified/events_e1_approval.csv](results/verified/events_e1_approval.csv) · [results/verified/events_e3_duplicates.csv](results/verified/events_e3_duplicates.csv) · [results/verified/events_e4_late.csv](results/verified/events_e4_late.csv) · [results/verified/events_e7_cancel_stop.csv](results/verified/events_e7_cancel_stop.csv) · [results/verified/events_transitions.jsonl](results/verified/events_transitions.jsonl) · [tests/test_timers_and_slots.py](tests/test_timers_and_slots.py) · [tests/test_admission.py](tests/test_admission.py)

## 08 · What changes between FIFO and DRR?

Three tenants submit short and long jobs. Five seeds (11–15) generate 2,994 arrivals per policy

`PHASES` defines steady load 0–150 s, burst 150–240 s and recovery 240–480 s. `GLOBAL_CONC`, `MAX_QUEUE` and `POLICIES` set the limits. Compare `offered` with the sum of the five arrival traces. `load_meta.json` supplies `seeds` and `time_scale`. The HTTP response is in the create route.

| Policy | Which ready step runs next? | Limits per tenant |
| --- | --- | --- |
| FIFO | The oldest eligible ready step goes first. | 6 slots, shared admission |
| DRR | Tenants earn credit and pay estimated step costs. Waiting raises priority within a tenant. | 6 slots, shared admission |
| DRR ISO | DRR with two additional quotas. This comparison measures isolation as well as scheduling. | 3 slots, 100 admissions |

All policies allow 6 slots and 150 unfinished jobs. Full capacity returns HTTP 429. Scale 0.1 means 1 virtual second takes 0.1 real seconds.

**Evidence**

- results/tables/current/policies.csv, jobs_per_v_s, max_wait_success_v, oldest_job_exit_v, rejected, expired, share_*_pct. REPORT.md, sections 3.2 to 3.4.
- results/verified/load_meta.json, load_jobs.csv, load_rejections.csv and load_step_runs.csv. experiments/exp_load.py, PHASES and POLICIES.
- src/agentrt/scheduler.py, DRR. src/agentrt/api.py, HTTP 429. src/agentrt/store.py, create_job.

[experiments/exp_load.py](experiments/exp_load.py) · [results/verified/load_meta.json](results/verified/load_meta.json) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [src/agentrt/scheduler.py](src/agentrt/scheduler.py) · [src/agentrt/api.py](src/agentrt/api.py)

## 09 · DRR cuts tail waits for both light tenants

Waiting time in virtual seconds, p95 (N). Success counts completed jobs. All includes admitted jobs that expired

Each job contributes one `wait_total_v` across its ready intervals. Use `policy`, `tenant` and `job_class` to locate the row. Successful jobs use `p50_v`, `p95_v`, `N_wait` and `max_v`. All admitted jobs use `admitted_p50_v`, `admitted_p95_v` and `N_admitted`. The last unclaimed interval counts when a queued job expires. Rejected arrivals have no observed wait. Each displayed pair is p95 (N). Read FIFO, DRR and ISO success and admitted columns independently.

| Tenant / class | FIFO success | FIFO all | DRR success | DRR all | ISO success | ISO all |
| --- | --- | --- | --- | --- | --- | --- |
| heavy / short | 53.92 (730) | 59.15 (1185) | 53.53 (629) | 59.68 (1260) | 45.36 (463) | 59.70 (1024) |
| heavy / long | 107.15 (533) | 107.15 (533) | 145.66 (572) | 145.66 (572) | 181.73 (466) | 190.13 (492) |
| light1 / short | 47.80 (301) | 59.09 (339) | 1.19 (345) | 1.19 (345) | 1.01 (362) | 1.01 (362) |
| light1 / long | 100.15 (127) | 100.15 (127) | 3.67 (129) | 3.67 (129) | 1.80 (132) | 1.80 (132) |
| light2 / short | 49.37 (277) | 59.09 (316) | 1.42 (320) | 1.42 (320) | 0.79 (332) | 0.79 (332) |
| light2 / long | 101.07 (140) | 101.07 (140) | 4.11 (140) | 4.11 (140) | 2.45 (147) | 2.45 (147) |

Heavy long jobs wait longer. Each job contributes one total wait across its steps. Rejected arrivals have no wait measurement.

**Evidence**

- results/verified/load_jobs.csv, wait_total_v by policy, tenant and job_class. results/tables/current/groups.csv, p50_v, p95_v, N_wait, max_v and admitted_* with N_admitted.
- REPORT.md, sections 3 and 3.1. experiments/part3_audit.py. One observation per job. Time unit is the virtual second.

[results/tables/current/groups.csv](results/tables/current/groups.csv) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/verified/load_jobs.csv](results/verified/load_jobs.csv) · [results/verified/load_rejections.csv](results/verified/load_rejections.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 10 · Stricter isolation costs throughput

Smallest successful group across six tenant and class pairs per policy. The three datasets stay separate

Take the minimum `N_wait` over six tenant/class pairs within each policy and each operating system. The bar heights are `jobs_per_v_s` from the current macOS series. Check `succeeded`, `expired`, `rejected_light1` and `rejected_light2` before comparing rates.

| Minimum N | FIFO | DRR | ISO |
| --- | --- | --- | --- |
| Windows archive | 128 | 130 | 132 |
| Linux archive | 127 | 130 | 132 |
| macOS study | 127 | 129 | 132 |

Five runs per policy. ISO admitted every light arrival. A running step keeps its slot until it yields, so short jobs can still wait.

**Plotted observations**

| Policy | Successful jobs per virtual second |
| --- | --- |
| FIFO | 0.870 |
| DRR | 0.882 |
| ISO | 0.785 |

**Evidence**

- results/tables/current/policies.csv, jobs_per_v_s, max_wait_success_v, oldest_job_exit_v, rejected, expired, share_*_pct. REPORT.md, sections 3.2 to 3.4.
- results/verified/load_meta.json, load_jobs.csv, load_rejections.csv and load_step_runs.csv. experiments/exp_load.py, PHASES and POLICIES.
- results/tables/{windows,linux,current}/groups.csv, minimum N_wait over tenant and class, each policy separately. src/agentrt/scheduler.py.

[results/tables/windows/groups.csv](results/tables/windows/groups.csv) · [results/tables/linux/groups.csv](results/tables/linux/groups.csv) · [results/tables/current/groups.csv](results/tables/current/groups.csv) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/tables/current/runs.csv](results/tables/current/runs.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 11 · Which results can we reproduce?

The open PR and the default branch have different code. These checks belong to commit 57499ee

The test count and Python patch version come from the Linux job summary for 57499ee. Windows supplied demo evidence only. Simulator details come from `env` and the recovery row count. The two real-model samples count ordinary jobs and call records only. Reproduction commands assume the environment in the README.

- **Recovery checks**  Tests cover stale worker writes, duplicate publication and admission during approval. The PR remains open.
- **Pinned CI**  Python 3.13.7 ran 95 tests on Linux. Windows ran the PowerShell demo. The main simulator study used Python 3.12.16 on macOS.
- **Reproduce**  python -m pytest -q · python -m experiments.make_report · bash demo.sh --auto

Simulator recovery, N=70 jobs. Real models, 3 jobs each, with 9 local calls and 6 server calls.

**Evidence**

- results/ci-57499ee/linux-checks.txt and windows-demo.txt. .github/workflows/ci.yml, .python-version. tests/test_ownership.py, test_admission.py.
- results/verified/recovery_meta.json and recovery_runs.csv. README.md, setup.
- results/real_llm/summary.json and calls.jsonl, results/real_llm_server/summary.json and calls.jsonl. Count ordinary draft and decide calls only. REPORT.md, section 4.

[results/ci-57499ee/linux-checks.txt](results/ci-57499ee/linux-checks.txt) · [results/ci-57499ee/windows-demo.txt](results/ci-57499ee/windows-demo.txt) · [.github/workflows/ci.yml](.github/workflows/ci.yml) · [.python-version](.python-version) · [Dockerfile](Dockerfile) · [results/verified/recovery_meta.json](results/verified/recovery_meta.json) · [results/verified/recovery_runs.csv](results/verified/recovery_runs.csv) · [results/real_llm/summary.json](results/real_llm/summary.json) · [results/real_llm/calls.jsonl](results/real_llm/calls.jsonl) · [results/real_llm_server/summary.json](results/real_llm_server/summary.json) · [results/real_llm_server/calls.jsonl](results/real_llm_server/calls.jsonl) · [README.md](README.md)

## 12 · What the evidence supports

One SQLite host, simulated load and two small model samples limit what these results can establish

The four point weights come from the supplied course assignment, Acceptance and Grading Criteria. They are rubric weights. The evidence corresponds to the listed experiments and the live demo driver.

| Assessment area | Points | Evidence |
| --- | --- | --- |
| Recovery and idempotency | 30 | Process kills, checkpoint reuse and receiver records after ACK loss |
| Event-driven lifecycle | 25 | Correlated approvals, deadlines, cancellation and terminal-state checks |
| Backpressure and scheduling | 25 | Matched FIFO and DRR arrivals, admission limits and isolation costs |
| Reproducibility and analysis | 20 | Raw observations, test logs and separate model runs with sample sizes |

Now the demo. I will stop a worker, replay an approval and fill the queue.

**Evidence**

- Course acceptance criteria as supplied, REPORT.md, section 6. demo/run.py, demo_script.md.
- results/verified/recovery_runs.csv, grouped by case. N counts jobs. Repeats sum repeated_llm_calls and repeated_tool_calls separately.
- REPORT.md, sections 1 and 1.1. Recovery starts at worker readiness. results/verified/recovery_calls.jsonl and recovery_step_runs.jsonl.
- REPORT.md, section 2. results/verified/events_e1_approval.csv through events_e7_cancel_stop.csv. experiments/exp_events.py, e1_approval_on_time through e7_cancel_stop.
- results/verified/events_transitions.jsonl, src/agentrt/store.py, cancel, _apply_event and complete_step.
- results/tables/current/policies.csv, jobs_per_v_s, max_wait_success_v, oldest_job_exit_v, rejected, expired, share_*_pct. REPORT.md, sections 3.2 to 3.4.
- results/verified/load_meta.json, load_jobs.csv, load_rejections.csv and load_step_runs.csv. experiments/exp_load.py, PHASES and POLICIES.

[REPORT.md](REPORT.md) · [ACCEPTANCE_AUDIT.md](ACCEPTANCE_AUDIT.md) · [demo/run.py](demo/run.py) · [demo_script.md](demo_script.md)

## 13 · Where each record lives

SQLite holds the workflow state. A separate database holds the test publisher’s records

Runtime schema, transactions and receiver tables are in the source files below. The receiver has its own database.

| Tables | What the runtime can recover |
| --- | --- |
| jobs, transitions | State, version, next step, lease, deadline and transition history |
| step_results, step_runs | Checkpoint by job and step, plus an attempt history with ownership |
| events, event_receipts, timers | An event ID, the processing outcome and a durable deadline |
| outbox, compensations | Pending notifications, retry state and publication withdrawals |
| scheduler, scheduler_meta | Tenant credit, weight and the next scheduling position |
| reports, publications | The report lives in the runtime. The receiver stores the keyed publication. |

A write transaction commits state and its outbox row together. A receiver call crosses the transaction boundary.

**Evidence**

- src/agentrt/db.py, schema and tx. src/agentrt/store.py, _cas and complete_step. src/agentrt/publisher.py, receiver schema.

[src/agentrt/db.py](src/agentrt/db.py) · [src/agentrt/store.py](src/agentrt/store.py) · [src/agentrt/publisher.py](src/agentrt/publisher.py)

## 14 · How retries stop

Default configuration, before any experimental overrides

Read `JobLimits` and `Config` for default step, job, lease, retry and capacity limits. `claim_outbox` reserves a delivery attempt before I/O. `retry_dead_letter` preserves its message ID.

| Control | Value | Boundary |
| --- | --- | --- |
| Lease and heartbeat | 3 s and 0.25 s | Renewal requires a live attempt. Expiry permits recovery. |
| Step budget | 30 s, 4 attempts | Transient failures retry. A permanent failure ends the job. |
| Backoff with jitter | 0.5 s base, 8 s cap | The scheduler waits before another eligible attempt. |
| Outbox | 8 claims per cycle | A dead letter needs manual replay with the same ID. |
| Job budget | 30 steps, 600 s | The deadline includes time in the queue and approval wait. |

Default capacity is 4 global slots, 2 per tenant and 1,000 unfinished jobs. Load tests and the demo supply separate configurations.

**Evidence**

- src/agentrt/config.py, JobLimits and Config. src/agentrt/store.py, backoff, fail_step and outbox methods. tests/test_relay.py.

[src/agentrt/config.py](src/agentrt/config.py) · [src/agentrt/store.py](src/agentrt/store.py) · [tests/test_relay.py](tests/test_relay.py)

## 15 · How long recovery takes

Job duration in real seconds, 10 jobs per row. The total includes worker downtime

Group `total_time_s` by `case` and report median, minimum and maximum. The bars use the same medians. Sum `publish_physical` and `publish_logical`. `extra_tokens_ok` describes confirmed additional usage only.

| Case | p50 (s) | Range (s) | Sends / records |
| --- | --- | --- | --- |
| Control | 2.724 | 2.720–2.735 | 10 / 10 |
| S1 | 3.041 | 3.019–3.075 | 10 / 10 |
| S2a | 5.131 | 5.125–5.168 | 10 / 10 |
| S2b | 5.156 | 4.989–5.189 | 10 / 10 |
| S3a | 4.772 | 4.725–4.787 | 20 / 10 |
| S3b | 3.289 | 3.112–3.334 | 20 / 10 |
| S4 | 7.335 | 6.476–7.624 | 0 / 0 |

S4 exhausted four attempts per job. The interrupted groups each recorded zero confirmed extra tokens, with remote usage still unknown.

**Plotted observations**

| Case | Median duration in seconds |
| --- | --- |
| Control | 2.724 |
| S1 | 3.041 |
| S2a | 5.131 |
| S2b | 5.156 |
| S3a | 4.772 |
| S3b | 3.289 |
| S4 | 7.335 |

**Evidence**

- results/verified/recovery_runs.csv, grouped by case. N counts jobs. Repeats sum repeated_llm_calls and repeated_tool_calls separately.
- REPORT.md, sections 1 and 1.1. Recovery starts at worker readiness. results/verified/recovery_calls.jsonl and recovery_step_runs.jsonl.

[results/verified/recovery_runs.csv](results/verified/recovery_runs.csv) · [results/verified/recovery_calls.jsonl](results/verified/recovery_calls.jsonl) · [experiments/exp_recovery.py](experiments/exp_recovery.py)

## 16 · What happened in the event trials?

E5 schedules cancel within 50 ms on either side of the deadline. The operating system affects the outcome mix

Count rows per series. E3 sums `applied`, `duplicates` and `logical_publications`. E4 compares versions. E5 groups by `final` and sums `publication_retracted`. The scheduled jitter is in `e5_races`. E6 groups `worker_ready_to_terminal_ms` by `variant` and compares approval IDs and deadlines. E7 uses actual `cancel_in`.

| Series | Jobs | Observed outcome |
| --- | --- | --- |
| E1   Approval | 100 | All jobs resumed and succeeded. |
| E2   No response | 40 | All jobs timed out while waiting. |
| E3   Replays | 50 | 50 applied, 200 duplicates and 50 publications. |
| E4   Late events | 40 | No terminal job changed its version. |
| E5   Race | 300 | 189 successes, 59 cancellations, 52 timeouts and 20 retractions. |
| E6   Restart | 15 | All jobs retained their deadline and approval ID. |
| E7   Cancel | 45 | 14 queued, 16 running and 15 waiting at cancellation. |

E6 ready to terminal in ms, median [range], N=5 each. Approval during outage 34.47 [34.30, 38.48]. Expiry -0.29 [-0.33, -0.27]. Approval after restart 39.09 [35.84, 53.75].

**Evidence**

- REPORT.md, section 2. results/verified/events_e1_approval.csv through events_e7_cancel_stop.csv. experiments/exp_events.py, e1_approval_on_time through e7_cancel_stop.
- results/verified/events_transitions.jsonl, src/agentrt/store.py, cancel, _apply_event and complete_step.
- results/verified/events_e6_restart_wait.csv, worker_ready_to_terminal_ms by variant. Ready to terminal median [min, max], ms, N=5 each. [('approval_while_down', '34.47 [34.30, 38.48]'), ('deadline_while_down', '-0.29 [-0.33, -0.27]'), ('approval_after_restart', '39.09 [35.84, 53.75]')]

[results/verified/events_e1_approval.csv](results/verified/events_e1_approval.csv) · [results/verified/events_e2_timeout.csv](results/verified/events_e2_timeout.csv) · [results/verified/events_e3_duplicates.csv](results/verified/events_e3_duplicates.csv) · [results/verified/events_e4_late.csv](results/verified/events_e4_late.csv) · [results/verified/events_e5_races.csv](results/verified/events_e5_races.csv) · [results/verified/events_e6_restart_wait.csv](results/verified/events_e6_restart_wait.csv) · [results/verified/events_e7_cancel_stop.csv](results/verified/events_e7_cancel_stop.csv) · [experiments/exp_events.py](experiments/exp_events.py)

## 17 · FIFO waiting times by tenant and class

Each cell shows p50 / p95 (N) in virtual seconds. The maximum covers successful jobs

FIFO. Each job contributes one `wait_total_v` across its ready intervals. Use `policy`, `tenant` and `job_class` to locate the row. Successful jobs use `p50_v`, `p95_v`, `N_wait` and `max_v`. All admitted jobs use `admitted_p50_v`, `admitted_p95_v` and `N_admitted`. The last unclaimed interval counts when a queued job expires. Rejected arrivals have no observed wait. Counts of `rejected` and `expired` are group totals. The footer uses `succeeded`, `admitted` and `oldest_job_exit_v` for the entire policy. Age starts at creation and ends at the last queue exit. It differs from cumulative wait.

| Tenant / class | Success | All admitted | Max (s) | Rejected | Expired |
| --- | --- | --- | --- | --- | --- |
| heavy / short | 0.46 / 53.92 (730) | 35.06 / 59.15 (1185) | 58.71 | 206 | 455 |
| heavy / long | 64.25 / 107.15 (533) | 64.25 / 107.15 (533) | 111.06 | 97 | 0 |
| light1 / short | 0.04 / 47.80 (301) | 0.04 / 59.09 (339) | 58.31 | 23 | 38 |
| light1 / long | 0.14 / 100.15 (127) | 0.14 / 100.15 (127) | 110.95 | 5 | 0 |
| light2 / short | 0.04 / 49.37 (277) | 0.05 / 59.09 (316) | 58.51 | 16 | 39 |
| light2 / long | 1.03 / 101.07 (140) | 1.03 / 101.07 (140) | 108.61 | 7 | 0 |

Across five traces, 2,108 jobs succeeded out of 2,640 admissions. The oldest job left the queue at age 120.24 virtual seconds.

**Evidence**

- results/verified/load_jobs.csv, wait_total_v by policy, tenant and job_class. results/tables/current/groups.csv, p50_v, p95_v, N_wait, max_v and admitted_* with N_admitted.
- REPORT.md, sections 3 and 3.1. experiments/part3_audit.py. One observation per job. Time unit is the virtual second.
- results/tables/current/policies.csv, jobs_per_v_s, max_wait_success_v, oldest_job_exit_v, rejected, expired, share_*_pct. REPORT.md, sections 3.2 to 3.4.
- results/verified/load_meta.json, load_jobs.csv, load_rejections.csv and load_step_runs.csv. experiments/exp_load.py, PHASES and POLICIES.

[results/tables/current/groups.csv](results/tables/current/groups.csv) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/verified/load_jobs.csv](results/verified/load_jobs.csv) · [results/verified/load_rejections.csv](results/verified/load_rejections.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 18 · DRR waiting times by tenant and class

Each cell shows p50 / p95 (N) in virtual seconds. The maximum covers successful jobs

DRR. Each job contributes one `wait_total_v` across its ready intervals. Use `policy`, `tenant` and `job_class` to locate the row. Successful jobs use `p50_v`, `p95_v`, `N_wait` and `max_v`. All admitted jobs use `admitted_p50_v`, `admitted_p95_v` and `N_admitted`. The last unclaimed interval counts when a queued job expires. Rejected arrivals have no observed wait. Counts of `rejected` and `expired` are group totals. The footer uses `succeeded`, `admitted` and `oldest_job_exit_v` for the entire policy. Age starts at creation and ends at the last queue exit. It differs from cumulative wait.

| Tenant / class | Success | All admitted | Max (s) | Rejected | Expired |
| --- | --- | --- | --- | --- | --- |
| heavy / short | 0.06 / 53.53 (629) | 58.89 / 59.68 (1260) | 58.82 | 131 | 631 |
| heavy / long | 88.31 / 145.66 (572) | 88.31 / 145.66 (572) | 152.58 | 58 | 0 |
| light1 / short | 0.06 / 1.19 (345) | 0.06 / 1.19 (345) | 4.12 | 17 | 0 |
| light1 / long | 0.40 / 3.67 (129) | 0.40 / 3.67 (129) | 4.77 | 3 | 0 |
| light2 / short | 0.06 / 1.42 (320) | 0.06 / 1.42 (320) | 4.29 | 12 | 0 |
| light2 / long | 0.91 / 4.11 (140) | 0.91 / 4.11 (140) | 5.49 | 7 | 0 |

Across five traces, 2,135 jobs succeeded out of 2,766 admissions. The oldest job left the queue at age 161.71 virtual seconds.

**Evidence**

- results/verified/load_jobs.csv, wait_total_v by policy, tenant and job_class. results/tables/current/groups.csv, p50_v, p95_v, N_wait, max_v and admitted_* with N_admitted.
- REPORT.md, sections 3 and 3.1. experiments/part3_audit.py. One observation per job. Time unit is the virtual second.
- results/tables/current/policies.csv, jobs_per_v_s, max_wait_success_v, oldest_job_exit_v, rejected, expired, share_*_pct. REPORT.md, sections 3.2 to 3.4.
- results/verified/load_meta.json, load_jobs.csv, load_rejections.csv and load_step_runs.csv. experiments/exp_load.py, PHASES and POLICIES.

[results/tables/current/groups.csv](results/tables/current/groups.csv) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/verified/load_jobs.csv](results/verified/load_jobs.csv) · [results/verified/load_rejections.csv](results/verified/load_rejections.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 19 · ISO waiting times by tenant and class

Each cell shows p50 / p95 (N) in virtual seconds. The maximum covers successful jobs

DRR ISO. Each job contributes one `wait_total_v` across its ready intervals. Use `policy`, `tenant` and `job_class` to locate the row. Successful jobs use `p50_v`, `p95_v`, `N_wait` and `max_v`. All admitted jobs use `admitted_p50_v`, `admitted_p95_v` and `N_admitted`. The last unclaimed interval counts when a queued job expires. Rejected arrivals have no observed wait. Counts of `rejected` and `expired` are group totals. The footer uses `succeeded`, `admitted` and `oldest_job_exit_v` for the entire policy. Age starts at creation and ends at the last queue exit. It differs from cumulative wait.

| Tenant / class | Success | All admitted | Max (s) | Rejected | Expired |
| --- | --- | --- | --- | --- | --- |
| heavy / short | 0.24 / 45.36 (463) | 59.09 / 59.70 (1024) | 58.82 | 367 | 561 |
| heavy / long | 103.48 / 181.73 (466) | 120.48 / 190.13 (492) | 190.11 | 138 | 26 |
| light1 / short | 0.03 / 1.01 (362) | 0.03 / 1.01 (362) | 4.29 | 0 | 0 |
| light1 / long | 0.08 / 1.80 (132) | 0.08 / 1.80 (132) | 3.48 | 0 | 0 |
| light2 / short | 0.03 / 0.79 (332) | 0.03 / 0.79 (332) | 4.82 | 0 | 0 |
| light2 / long | 0.06 / 2.45 (147) | 0.06 / 2.45 (147) | 4.27 | 0 | 0 |

Across five traces, 1,902 jobs succeeded out of 2,489 admissions. The oldest job left the queue at age 200.04 virtual seconds.

**Evidence**

- results/verified/load_jobs.csv, wait_total_v by policy, tenant and job_class. results/tables/current/groups.csv, p50_v, p95_v, N_wait, max_v and admitted_* with N_admitted.
- REPORT.md, sections 3 and 3.1. experiments/part3_audit.py. One observation per job. Time unit is the virtual second.
- results/tables/current/policies.csv, jobs_per_v_s, max_wait_success_v, oldest_job_exit_v, rejected, expired, share_*_pct. REPORT.md, sections 3.2 to 3.4.
- results/verified/load_meta.json, load_jobs.csv, load_rejections.csv and load_step_runs.csv. experiments/exp_load.py, PHASES and POLICIES.

[results/tables/current/groups.csv](results/tables/current/groups.csv) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/verified/load_jobs.csv](results/verified/load_jobs.csv) · [results/verified/load_rejections.csv](results/verified/load_rejections.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 20 · How the queue drains after the burst

Seed 11, 607 arrivals per policy. Each point averages observations in a five-second window of virtual time

Count rows in the seed 11 arrival file. Each point below is the mean of `queued_total` or `active_total` for one policy in [t, t+5), rounded to three decimals. The three sample columns count time-series readings in each window for hover labels, distinct from completed jobs. The time column is `t_v`, the left edge in virtual seconds. The windows cover the planned trace through 480 s and exclude subsequent drain. The planner sets the burst end at 240 s.

The burst ends at 240 virtual seconds. ISO leaves slots idle when only one tenant has eligible work.

**Plotted observations**

| Time (s) | FIFO queue | DRR queue | ISO queue | FIFO active | DRR active | ISO active | FIFO samples | DRR samples | ISO samples |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 1 | 1 | 1 | 10 | 10 | 10 |
| 5 | 0 | 0 | 0.1 | 2 | 2 | 1.9 | 10 | 10 | 10 |
| 10 | 0 | 0 | 0 | 2.6 | 2.6 | 2.6 | 10 | 10 | 10 |
| 15 | 0 | 0 | 0 | 1.7 | 1.7 | 1.8 | 10 | 10 | 10 |
| 20 | 0 | 0 | 0 | 1.2 | 1.2 | 1.2 | 10 | 10 | 10 |
| 25 | 0 | 0 | 0 | 1.4 | 1.4 | 1.4 | 10 | 10 | 10 |
| 30 | 0 | 0 | 0 | 1.2 | 1.3 | 1.2 | 10 | 10 | 10 |
| 35 | 0 | 0 | 0 | 1.3 | 1.4 | 1.3 | 10 | 10 | 10 |
| 40 | 0 | 0 | 0 | 1.5 | 1.667 | 1.5 | 10 | 9 | 10 |
| 45 | 0.2 | 0.1 | 0.1 | 4.6 | 4.4 | 4.5 | 10 | 10 | 10 |
| 50 | 0.1 | 0 | 0.4 | 5.4 | 5.3 | 5 | 10 | 10 | 10 |
| 55 | 0.6 | 0.4 | 2.6 | 5.8 | 5.7 | 4.4 | 10 | 10 | 10 |
| 60 | 1.1 | 0.9 | 7.3 | 5.4 | 5.5 | 4 | 10 | 10 | 10 |
| 65 | 1.5 | 1.3 | 8.5 | 5.4 | 5.4 | 5.4 | 10 | 10 | 10 |
| 70 | 0 | 0.1 | 2.3 | 3.222 | 3.4 | 5.5 | 9 | 10 | 10 |
| 75 | 0.1 | 0 | 0 | 3.1 | 3.2 | 4 | 10 | 10 | 10 |
| 80 | 0 | 0.1 | 0.1 | 2.9 | 3.1 | 3.1 | 10 | 10 | 10 |
| 85 | 0.2 | 0.3 | 0.778 | 4.4 | 4.6 | 4.333 | 10 | 10 | 9 |
| 90 | 1.2 | 0.8 | 4.7 | 5.9 | 5.8 | 3.8 | 10 | 10 | 10 |
| 95 | 0 | 0 | 5.8 | 4 | 4 | 3.3 | 10 | 10 | 10 |
| 100 | 0 | 0 | 5.3 | 1.9 | 1.9 | 3 | 10 | 10 | 10 |
| 105 | 0 | 0 | 3 | 1.9 | 1.9 | 3.4 | 10 | 10 | 10 |
| 110 | 0 | 0 | 0 | 3 | 3 | 3.7 | 10 | 9 | 10 |
| 115 | 0 | 0 | 0 | 2.6 | 2.6 | 2.3 | 10 | 10 | 10 |
| 120 | 0 | 0 | 0 | 2 | 1.5 | 1.8 | 10 | 10 | 10 |
| 125 | 0 | 0 | 0 | 2.4 | 2.4 | 2.4 | 10 | 10 | 10 |
| 130 | 0 | 0 | 0 | 2.6 | 2.6 | 2.6 | 10 | 10 | 10 |
| 135 | 0 | 0 | 0 | 2.6 | 2.7 | 2.6 | 10 | 10 | 10 |
| 140 | 0 | 0 | 0.5 | 3.4 | 3.4 | 3.2 | 10 | 10 | 10 |
| 145 | 0 | 0 | 1.111 | 3.889 | 3.8 | 3 | 9 | 10 | 9 |
| 150 | 0.3 | 0.3 | 5.3 | 4.2 | 4.2 | 3 | 10 | 10 | 10 |
| 155 | 7.8 | 8.9 | 17.8 | 6 | 6 | 3.4 | 10 | 10 | 10 |
| 160 | 24 | 21.2 | 31.4 | 6 | 6 | 4.2 | 10 | 10 | 10 |
| 165 | 47 | 38.556 | 47 | 6 | 6 | 5.8 | 10 | 9 | 10 |
| 170 | 63.8 | 55.4 | 62.6 | 6 | 6 | 6 | 10 | 10 | 10 |
| 175 | 81.4 | 74.1 | 80.4 | 6 | 6 | 6 | 10 | 10 | 10 |
| 180 | 93.4 | 87.5 | 92.3 | 6 | 6 | 5.8 | 10 | 10 | 10 |
| 185 | 105.5 | 97 | 96.9 | 6 | 6 | 5.3 | 10 | 10 | 10 |
| 190 | 119.7 | 112.7 | 97.3 | 6 | 6 | 5.6 | 10 | 10 | 10 |
| 195 | 132.7 | 125 | 97 | 6 | 6 | 4.8 | 10 | 10 | 10 |
| 200 | 141.4 | 135.3 | 97 | 6 | 6 | 3.4 | 10 | 10 | 10 |
| 205 | 143.9 | 143.5 | 97 | 6 | 6 | 3.2 | 10 | 10 | 10 |
| 210 | 143.8 | 143.8 | 96.8 | 6 | 6 | 3.6 | 10 | 10 | 10 |
| 215 | 143.9 | 143.7 | 95.8 | 6 | 6 | 3.6 | 10 | 10 | 10 |
| 220 | 143.5 | 143.333 | 96.8 | 6 | 6 | 5.2 | 10 | 9 | 10 |
| 225 | 144.111 | 139.8 | 95 | 5.778 | 6 | 5.7 | 9 | 10 | 10 |
| 230 | 143.5 | 141.9 | 96.6 | 6 | 6 | 4.5 | 10 | 10 | 10 |
| 235 | 143.1 | 142.6 | 96.333 | 6 | 6 | 4.444 | 10 | 10 | 9 |
| 240 | 139.3 | 140.8 | 93 | 6 | 6 | 4.7 | 10 | 10 | 10 |
| 245 | 134.5 | 135.778 | 92.5 | 6 | 6 | 4.9 | 10 | 9 | 10 |
| 250 | 129.1 | 130.5 | 95.6 | 6 | 6 | 4.6 | 10 | 10 | 10 |
| 255 | 122.333 | 119.5 | 96.7 | 6 | 6 | 4.3 | 9 | 10 | 10 |
| 260 | 116.1 | 115.1 | 97 | 6 | 6 | 5.4 | 10 | 10 | 10 |
| 265 | 111.9 | 112.6 | 97.889 | 6 | 6 | 6 | 10 | 10 | 9 |
| 270 | 110.5 | 113.1 | 97.5 | 6 | 6 | 5.9 | 10 | 10 | 10 |
| 275 | 110.6 | 111.2 | 96.3 | 6 | 6 | 6 | 10 | 10 | 10 |
| 280 | 106.9 | 106.5 | 86.6 | 6 | 6 | 6 | 10 | 10 | 10 |
| 285 | 98.6 | 94.3 | 77.7 | 6 | 6 | 4 | 10 | 10 | 10 |
| 290 | 96 | 84.1 | 73 | 6 | 6 | 3.5 | 10 | 10 | 10 |
| 295 | 85.6 | 76.1 | 67 | 6 | 6 | 4.2 | 10 | 10 | 10 |
| 300 | 77.5 | 72.8 | 64.8 | 6 | 6 | 3.6 | 10 | 10 | 10 |
| 305 | 69.1 | 70 | 61.4 | 6 | 6 | 3.4 | 10 | 9 | 10 |
| 310 | 56.556 | 65.9 | 58.3 | 6 | 6 | 3 | 9 | 10 | 10 |
| 315 | 47 | 63.1 | 56.8 | 6 | 6 | 4.2 | 10 | 10 | 10 |
| 320 | 42 | 60.7 | 58 | 6 | 6 | 5.222 | 10 | 10 | 9 |
| 325 | 31.7 | 58.6 | 61.2 | 6 | 5.9 | 4.9 | 10 | 10 | 10 |
| 330 | 22.5 | 54.9 | 63.2 | 5.9 | 6 | 4.7 | 10 | 10 | 10 |
| 335 | 15.6 | 49.4 | 63.5 | 6 | 6 | 4.1 | 10 | 10 | 10 |
| 340 | 8 | 40.2 | 62.5 | 5.9 | 6 | 3.6 | 10 | 10 | 10 |
| 345 | 0.3 | 25.8 | 61.7 | 2.2 | 6 | 4.3 | 10 | 10 | 10 |
| 350 | 0 | 8.3 | 57.6 | 2 | 6 | 4.4 | 10 | 10 | 10 |
| 355 | 0 | 0.556 | 53.8 | 2.8 | 4.667 | 3.7 | 10 | 9 | 10 |
| 360 | 0 | 0 | 46.4 | 3 | 3.3 | 4.8 | 10 | 10 | 10 |
| 365 | 0 | 0 | 42.6 | 3.1 | 3.2 | 5.2 | 10 | 10 | 10 |
| 370 | 0 | 0 | 37.2 | 2 | 2.1 | 4 | 10 | 10 | 10 |
| 375 | 0 | 0 | 34.111 | 1 | 1.2 | 3.444 | 10 | 10 | 9 |
| 380 | 0 | 0 | 32.1 | 1.2 | 1.1 | 3.2 | 10 | 10 | 10 |
| 385 | 0 | 0 | 29.8 | 1.6 | 1.6 | 3 | 10 | 10 | 10 |
| 390 | 0 | 0 | 20.4 | 0.778 | 0.7 | 3.2 | 9 | 10 | 10 |
| 395 | 0 | 0 | 15.4 | 0.7 | 0.6 | 3 | 10 | 10 | 10 |
| 400 | 0 | 0 | 11.4 | 1.2 | 1.3 | 3.2 | 10 | 10 | 10 |
| 405 | 0 | 0 | 1.7 | 1.9 | 1.8 | 3.3 | 10 | 10 | 10 |
| 410 | 0 | 0 | 1.3 | 3.5 | 3.778 | 2.9 | 10 | 9 | 10 |
| 415 | 0 | 0 | 3 | 4.3 | 4.4 | 3 | 10 | 10 | 10 |
| 420 | 0 | 0 | 1.5 | 1.5 | 1.6 | 3.4 | 10 | 10 | 10 |
| 425 | 0 | 0 | 0 | 0.1 | 0.1 | 0.8 | 10 | 10 | 10 |
| 430 | 0 | 0 | 0 | 1 | 0.9 | 1 | 10 | 10 | 10 |
| 435 | 0 | 0 | 0 | 3.2 | 3.2 | 3.1 | 10 | 10 | 10 |
| 440 | 0 | 0 | 0 | 2.3 | 2.3 | 2.3 | 10 | 10 | 10 |
| 445 | 0 | 0 | 0 | 0.3 | 0.4 | 0.4 | 10 | 10 | 10 |
| 450 | 0 | 0 | 0 | 1.9 | 1.9 | 1.9 | 10 | 10 | 10 |
| 455 | 1.1 | 0.7 | 1.6 | 4.6 | 4.5 | 4.5 | 10 | 10 | 10 |
| 460 | 0.9 | 0.7 | 1.5 | 5.7 | 5.5 | 5.7 | 10 | 10 | 10 |
| 465 | 0 | 0.1 | 0 | 3 | 3.3 | 3.1 | 10 | 10 | 10 |
| 470 | 0 | 0 | 0 | 0.667 | 0.6 | 0.6 | 9 | 10 | 10 |
| 475 | 0 | 0 | 0.1 | 0.7 | 0.6 | 0.6 | 10 | 10 | 10 |

**Evidence**

- results/verified/load_timeseries.csv, queued_total and active_total where seed=11. Mean by policy in [t, t+5) at t=0,5,…,475.
- results/verified/load_arrivals_seed11.csv. experiments/exp_load.py, PHASES and POLICIES.

[results/verified/load_arrivals_seed11.csv](results/verified/load_arrivals_seed11.csv) · [results/verified/load_timeseries.csv](results/verified/load_timeseries.csv) · [experiments/exp_load.py](experiments/exp_load.py) · [defence/slides.py](defence/slides.py)

## 21 · Who receives execution time?

Shares use successful step duration inside the burst, including steps of jobs that expired later

`share_heavy_pct`, `share_light1_pct` and `share_light2_pct` use successful step time clipped to the burst. `rejected`, `expired`, `succeeded` and `max_wait_success_v` cover full runs. Subtract FIFO from DRR for the two footer differences.

| Policy | Heavy | Light 1 | Light 2 | Rejected | Expired | Max wait (s) |
| --- | --- | --- | --- | --- | --- | --- |
| FIFO | 85.61% | 5.92% | 8.47% | 354 | 532 | 111.06 |
| DRR | 76.82% | 9.89% | 13.29% | 228 | 631 | 152.58 |
| ISO | 64.19% | 15.21% | 20.60% | 505 | 587 | 190.11 |

Maximum wait covers successful jobs in virtual seconds. DRR completed 27 more jobs than FIFO, while 99 more expired.

**Evidence**

- results/tables/current/policies.csv, jobs_per_v_s, max_wait_success_v, oldest_job_exit_v, rejected, expired, share_*_pct. REPORT.md, sections 3.2 to 3.4.
- results/verified/load_meta.json, load_jobs.csv, load_rejections.csv and load_step_runs.csv. experiments/exp_load.py, PHASES and POLICIES.

[results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/verified/load_step_runs.csv](results/verified/load_step_runs.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 22 · What the real models actually did

Ordinary jobs only. Each archive contains three jobs and separate failure trials

The model name and ordinary `jobs[].e2e_s` give sample size, median and range. Count `draft` and `decide` in each ordinary call ledger. Exclude all separate recovery trials.

| Model | Jobs | Draft | Decide | Calls | p50 (s) | Job range (s) |
| --- | --- | --- | --- | --- | --- | --- |
| qwen3.5:4b | 3 | 6 | 3 | 9 | 91.871 | 91.762–95.393 |
| qwen3.8-27b | 3 | 6 | 0 | 6 | 6.282 | 6.244–6.362 |

The local model requested approval in all three decisions. The server log contains draft calls only. Tests exercise the tool branch.

**Evidence**

- results/real_llm/summary.json and calls.jsonl, results/real_llm_server/summary.json and calls.jsonl. Count ordinary draft and decide calls only. REPORT.md, section 4.
- summary.json, jobs[].e2e_s. tests/test_decide.py. No pricing or load inference from these small samples.

[results/real_llm/summary.json](results/real_llm/summary.json) · [results/real_llm/calls.jsonl](results/real_llm/calls.jsonl) · [results/real_llm_server/summary.json](results/real_llm_server/summary.json) · [results/real_llm_server/calls.jsonl](results/real_llm_server/calls.jsonl) · [tests/test_decide.py](tests/test_decide.py)

## 23 · Which denominator answers the question?

One job can have several attempts and several waits

`percentile` interpolates at (N−1)q. `boot` enumerates 5⁵ whole-seed resamples with replacement. Read `matched_fifo_p95_v`, `matched_other_p95_v` and both matched Ns in the DRR versus FIFO heavy/short row. Divide total successes by summed run durations including drain.

- **Wait**  Add each ready interval for one job. An expiry in the queue includes the last unclaimed interval. Rejected arrivals have no observed wait.
- **Tail uncertainty**  Interpolate at (N−1)q. Resample five whole seeds together across policies. The 3,125 ordered draws describe sensitivity to those seeds.
- **Throughput**  Divide total successes by summed makespans, including drain time. Queue snapshots may miss peaks. Attempt intervals establish concurrency.

For the same 585 heavy short successes, p95 rose from 29.35 s (N=585) under FIFO to 53.62 s (N=585) under DRR.

**Evidence**

- results/verified/load_jobs.csv, wait_total_v by policy, tenant and job_class. results/tables/current/groups.csv, p50_v, p95_v, N_wait, max_v and admitted_* with N_admitted.
- REPORT.md, sections 3 and 3.1. experiments/part3_audit.py. One observation per job. Time unit is the virtual second.
- results/tables/current/matched.csv, DRR heavy short. REPORT.md, section 3.4. tests/test_analysis.py.

[experiments/part3_audit.py](experiments/part3_audit.py) · [results/tables/current/matched.csv](results/tables/current/matched.csv) · [results/tables/current/runs.csv](results/tables/current/runs.csv) · [tests/test_analysis.py](tests/test_analysis.py)

## 24 · Which changes have regression tests?

Implementation history on the feature branch. These commits have not merged into main

Compare each short commit ID with its test via `git show <sha> -- tests`. Later local changes require their own verification. The archived CI evidence covers 57499ee only.

| Commit | Behavior under test | Test file |
| --- | --- | --- |
| 1df096d | Same-name workers cannot take a live claim. | test_ownership.py |
| 1df096d | A waiting job keeps its admission place. | test_admission.py |
| 1df096d | Withdrawal survives a late publication request. | test_relay.py |
| b0ce695 | The checker rejects inconsistent evidence. | test_submission.py |
| df8adc4 | The worker rechecks ownership before sending. | test_defense_regressions.py |
| 5e405d5 | An over-budget reply stops further work. | test_defense_regressions.py |
| b45db3f | Status reads share a snapshot. | test_defense_regressions.py |

The 95-test GitHub run covers 57499ee. Later local commits require their own CI result.

**Evidence**

- Git history, feature/agentrt-exam-ready. tests/test_ownership.py, test_admission.py, test_relay.py, test_submission.py and test_defense_regressions.py.
- results/ci-57499ee/linux-checks.txt. FIXES_AND_LIMITATIONS.md.

[tests/test_ownership.py](tests/test_ownership.py) · [tests/test_admission.py](tests/test_admission.py) · [tests/test_relay.py](tests/test_relay.py) · [tests/test_submission.py](tests/test_submission.py) · [tests/test_defense_regressions.py](tests/test_defense_regressions.py) · [results/ci-57499ee/linux-checks.txt](results/ci-57499ee/linux-checks.txt) · [results/ci-57499ee/windows-demo.txt](results/ci-57499ee/windows-demo.txt)

## 25 · Six questions about the design

The transaction boundary determines which guarantees the harness can offer

Question numbers follow the instructor’s six prompts in order. Match Q1 through Q6 to the report headings and the separate answers.

| Question | Answer |
| --- | --- |
| 1   Where is state? | SQLite holds the job, step checkpoints, attempt history and deadline. |
| 2   Crash before delivery? | The outbox commits with state. A relay retries the stable message ID. |
| 3   What can repeat? | LLM and tool calls can repeat. The receiver deduplicates publication. |
| 4   Which terminal action wins? | The first valid terminal commit wins. Approval and completion check expiry. |
| 5   What keeps scheduling fair? | DRR and aging reduce displacement. Hard quotas reject excess arrivals. |
| 6   Who provides each guarantee? | SQLite serializes writes. AgentRT implements leases, retries, deduplication and scheduling. |

An external request can outlive a worker lease. Correctness still depends on the receiver’s contract.

**Evidence**

- REPORT.md, sections 5 and 5.1, Q1–Q6. docs/answers.md. tests/test_recovery.py, test_events.py, test_scheduling.py and test_relay.py.

[REPORT.md](REPORT.md) · [docs/answers.md](docs/answers.md) · [tests/test_recovery.py](tests/test_recovery.py) · [tests/test_events.py](tests/test_events.py) · [tests/test_scheduling.py](tests/test_scheduling.py) · [tests/test_relay.py](tests/test_relay.py)
