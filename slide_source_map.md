# AgentRT · slide evidence

Paths start at the repository root. Each section gives the slide claim, figures in table order and supporting evidence. `defence/slides.py` builds the tables from the measurements. Real model records and simulator trials are reported separately.

## 01 · AgentRT

How a report-writing agent recovers after a crash

After losing an ACK, the worker can retry without publishing twice.

Evidence · [src/agentrt/agent.py:48-84](src/agentrt/agent.py#L48-L84) · [src/agentrt/agent.py:130-199](src/agentrt/agent.py#L130-L199) · [src/agentrt/store.py:353-392](src/agentrt/store.py#L353-L392) · [src/agentrt/publisher.py:136-159](src/agentrt/publisher.py#L136-L159) · [tests/test_recovery.py:120-137](tests/test_recovery.py#L120-L137) · [tests/test_events.py:22-39](tests/test_events.py#L22-L39) · [experiments/exp_load.py:27-43](experiments/exp_load.py#L27-L43) · [results/verified/recovery_runs.csv:52-61](results/verified/recovery_runs.csv#L52-L61).

## 02 · What survives a worker crash?

A report can take longer to approve than the worker process lives

- The agent · Retrieves documents, drafts a report and decides whether to fetch more evidence, ask for approval or finish.
- The harness · Saves each completed step, schedules the next attempt and limits retries, tokens and tool calls.
- After a restart · A new worker reads the pending step. An approval request keeps its original ID and deadline.

Evidence · [src/agentrt/agent.py:86-162](src/agentrt/agent.py#L86-L162) · [src/agentrt/worker.py:56-137](src/agentrt/worker.py#L56-L137) · [src/agentrt/store.py:205-240](src/agentrt/store.py#L205-L240) · [src/agentrt/store.py:353-392](src/agentrt/store.py#L353-L392) · [experiments/exp_events.py:306-359](experiments/exp_events.py#L306-L359) · [tests/test_timers_and_slots.py:22-52](tests/test_timers_and_slots.py#L22-L52) · [src/agentrt/config.py:16-28](src/agentrt/config.py#L16-L28) · [results/verified/events_e6_restart_wait.csv:1-16](results/verified/events_e6_restart_wait.csv#L1-L16).

## 03 · Why I chose SQLite for a single host

One local transaction can save a checkpoint and the work it triggers

- SQLite in WAL mode · Serializes writes, enforces unique keys and runs the transition triggers defined by the application.
- Python and asyncio · Workers claim a step, release the write lock and call the provider. The runtime manages timers, retries and quotas.
- Failure boundary · A committed step survives a process exit. With synchronous=NORMAL, a power loss can still erase recent commits.

Evidence · [src/agentrt/db.py:44-96](src/agentrt/db.py#L44-L96) · [src/agentrt/db.py:213-255](src/agentrt/db.py#L213-L255) · [src/agentrt/states.py:17-36](src/agentrt/states.py#L17-L36) · [src/agentrt/store.py:426-474](src/agentrt/store.py#L426-L474) · [tests/test_recovery.py:45-89](tests/test_recovery.py#L45-L89) · [src/agentrt/db.py:1-36](src/agentrt/db.py#L1-L36) · [src/agentrt/worker.py:56-137](src/agentrt/worker.py#L56-L137).

## 04 · The worker calls providers outside the transaction

The API and worker share a state file. The receiver owns its publication records

Compose uses HTTP. The recovery test uses a local client and a separate receiver database.

The component diagram follows `docs/architecture.md`, from the API and CLI through the store and worker to the external services.

Evidence · [docker-compose.yml:3-35](docker-compose.yml#L3-L35) · [src/agentrt/runtime.py:11-25](src/agentrt/runtime.py#L11-L25) · [src/agentrt/cli.py:116-152](src/agentrt/cli.py#L116-L152) · [src/agentrt/api.py:56-98](src/agentrt/api.py#L56-L98) · [src/agentrt/worker.py:90-100](src/agentrt/worker.py#L90-L100) · [src/agentrt/worker.py:156-184](src/agentrt/worker.py#L156-L184) · [src/agentrt/publisher.py:203-249](src/agentrt/publisher.py#L203-L249) · [experiments/exp_recovery.py:1-8](experiments/exp_recovery.py#L1-L8) · [src/agentrt/logs.py:12-29](src/agentrt/logs.py#L12-L29) · [results/verified/recovery_meta.json:1-19](results/verified/recovery_meta.json#L1-L19) · [src/agentrt/publisher.py:194-250](src/agentrt/publisher.py#L194-L250).

## 05 · The queue connects steps and retries

Workers claim queued jobs. The four terminal states have no outgoing transitions

- From · Other allowed destinations
- QUEUED · CANCELLED or TIMED_OUT
- RUNNING · SUCCEEDED, FAILED, CANCELLED or TIMED_OUT
- WAITING_EVENT · FAILED, CANCELLED or TIMED_OUT

The arrows between active states and the table of other transitions account for all 13 pairs in `ALLOWED_TRANSITIONS`.

Evidence · [src/agentrt/states.py:12-36](src/agentrt/states.py#L12-L36) · [src/agentrt/db.py:66-96](src/agentrt/db.py#L66-L96) · [src/agentrt/store.py:205-240](src/agentrt/store.py#L205-L240) · [src/agentrt/store.py:373-391](src/agentrt/store.py#L373-L391) · [tests/test_states.py:16-66](tests/test_states.py#L16-L66) · [src/agentrt/states.py:13-36](src/agentrt/states.py#L13-L36).

## 06 · An approval has to match the current draft

The job ID comes from the route. The event body carries event_id, type and payload

- Incoming event · Decision recorded in the same transaction
- Repeated event_id · Record a duplicate receipt. Skip the transition.
- Approval outside the wait · Record ignored_state for an active job in the wrong state.
- Old approval_id · Record ignored_stale_approval. Keep the current draft.
- Valid approval or rejection · Queue the next step or fail if revisions are exhausted.
- Job already terminal · Record ignored_terminal for a new event. Preserve the result.

An approval must include the current approval_id. A corrected event needs a new ID.

Evidence · [src/agentrt/api.py:24-27](src/agentrt/api.py#L24-L27) · [src/agentrt/api.py:80-93](src/agentrt/api.py#L80-L93) · [src/agentrt/db.py:128-151](src/agentrt/db.py#L128-L151) · [src/agentrt/store.py:163-229](src/agentrt/store.py#L163-L229) · [tests/test_events.py:22-63](tests/test_events.py#L22-L63) · [results/verified/events_summary.json:86-121](results/verified/events_summary.json#L86-L121) · [src/agentrt/api.py:35-97](src/agentrt/api.py#L35-L97) · [src/agentrt/store.py:175-240](src/agentrt/store.py#L175-L240).

## 07 · The receiver makes publication retries safe

A worker can crash after the external write but before saving its own checkpoint

- Create once · A tenant and an idempotency key identify one job. A repeated create returns the original job ID.
- Publish again · The worker reuses the saved report body and the key job_id:publish. The receiver compares the content hash.
- Check the result · Matching content returns the original publication ID. A different body under the same key causes a conflict.

This guarantee depends on the receiver retaining the key.

Evidence · [src/agentrt/db.py:43-48](src/agentrt/db.py#L43-L48) · [src/agentrt/store.py:116-136](src/agentrt/store.py#L116-L136) · [src/agentrt/agent.py:171-199](src/agentrt/agent.py#L171-L199) · [src/agentrt/publisher.py:69-112](src/agentrt/publisher.py#L69-L112) · [tests/test_idempotency.py:15-23](tests/test_idempotency.py#L15-L23) · [tests/test_idempotency.py:56-84](tests/test_idempotency.py#L56-L84) · [tests/test_recovery.py:120-137](tests/test_recovery.py#L120-L137).

## 08 · Recovery time depends on the failed step

Simulator with a local receiver. Each case has 10 jobs. S4 ends in FAILED

- Case · Job p50 (s) · Ready p50 (s)
- Control · 2.724 · –
- S1   Between steps · 3.041 · 0.000
- S2a  Mid-call, new name · 5.131 · 2.007
- S2b  Mid-call, same name · 5.156 · 2.006
- S3a  After publishing · 4.772 · 1.809
- S3b  Lost ACK · 3.289 · –
- S4   Retry limit · 7.335 · –

Each S3 case produced 20 requests, 10 publications and 0 duplicates. Ready measures the delay to the next step.

Evidence · [experiments/exp_recovery.py:27-47](experiments/exp_recovery.py#L27-L47) · [experiments/exp_recovery.py:78-107](experiments/exp_recovery.py#L78-L107) · [experiments/exp_recovery.py:113-132](experiments/exp_recovery.py#L113-L132) · [experiments/exp_recovery.py:147-173](experiments/exp_recovery.py#L147-L173) · [tests/test_recovery.py:45-89](tests/test_recovery.py#L45-L89) · [tests/test_retry.py:14-29](tests/test_retry.py#L14-L29) · [tests/test_ownership.py:60-83](tests/test_ownership.py#L60-L83) · [results/verified/recovery_runs.csv:1-71](results/verified/recovery_runs.csv#L1-L71) · [results/verified/recovery_meta.json:1-80](results/verified/recovery_meta.json#L1-L80) · [experiments/report_data.py:53-94](experiments/report_data.py#L53-L94).

## 09 · A lease cannot tell us what the model billed

Both mid-call crashes leave an unfinished provider record

- Uncertain outcome · Each variant has 10 calls with no recorded response and 10 repeated LLM calls. The provider may have processed both attempts.
- Fencing · The database verifies the worker instance, lease token, open attempt and expiry before it accepts a result.
- Cost estimate · An assumed 200 output tokens per interruption gives 2,994 extra tokens per variant including prompts. Actual usage is unknown.

Evidence · [src/agentrt/ledger.py:38-61](src/agentrt/ledger.py#L38-L61) · [src/agentrt/store.py:280-330](src/agentrt/store.py#L280-L330) · [src/agentrt/store.py:353-369](src/agentrt/store.py#L353-L369) · [tests/test_ownership.py:11-58](tests/test_ownership.py#L11-L58) · [experiments/exp_recovery.py:124-145](experiments/exp_recovery.py#L124-L145) · [tests/test_recovery.py:68-89](tests/test_recovery.py#L68-L89) · [results/verified/recovery_runs.csv:1-71](results/verified/recovery_runs.csv#L1-L71) · [results/verified/recovery_meta.json:82-96](results/verified/recovery_meta.json#L82-L96) · [src/agentrt/store.py:290-326](src/agentrt/store.py#L290-L326).

## 10 · The first valid terminal transition wins

E1–E6 cover approval, timeout, duplicates, late replies, races and restart

- Approval · The job must be waiting and the approval ID must match. If the deadline has passed, the job times out.
- Cancel or finish · Cancel can win before the timer commits, even past the deadline. Completion checks the deadline and the active lease.
- Late work · The worker discards a late result. If publication began, the outbox records a withdrawal. The receiver blocks a delayed write.

E5 scheduled cancel at deadline ±50 ms. 20 publications were withdrawn across 300 races.

Evidence · [experiments/exp_events.py:197-211](experiments/exp_events.py#L197-L211) · [src/agentrt/store.py:163-173](src/agentrt/store.py#L163-L173) · [src/agentrt/store.py:205-229](src/agentrt/store.py#L205-L229) · [src/agentrt/store.py:353-369](src/agentrt/store.py#L353-L369) · [src/agentrt/store.py:400-413](src/agentrt/store.py#L400-L413) · [tests/test_races.py:35-58](tests/test_races.py#L35-L58) · [src/agentrt/store.py:475-490](src/agentrt/store.py#L475-L490) · [src/agentrt/publisher.py:114-131](src/agentrt/publisher.py#L114-L131) · [results/verified/events_summary.json:123-171](results/verified/events_summary.json#L123-L171) · [results/verified/events_e6_restart_wait.csv:1-16](results/verified/events_e6_restart_wait.csv#L1-L16) · [tests/test_relay.py](tests/test_relay.py) · [src/agentrt/store.py:162-240](src/agentrt/store.py#L162-L240) · [src/agentrt/store.py:353-394](src/agentrt/store.py#L353-L394).

## 11 · Local cancellation can outlast the state change

E3 detected 200 duplicates. E4 ignored 40 late approvals. No terminal state changed

- Local interval · p50 (ms) · p95 in ms (N) · Range (ms)
- Receipt to transition · 0.035 · 1.312 (100) · 0.015–19.748
- Receipt to commit return · 0.165 · 2.602 (100) · 0.085–19.839
- Receipt to next step · 1.706 · 3.943 (100) · 0.261–20.977
- Cancel in RUNNING · 47.545 · 94.945 (16) · 14.330–95.020
- Cancel in QUEUED · 0.000 · 0.000 (14) · 0.000–0.000
- Cancel in WAITING_EVENT · 0.000 · 0.000 (15) · 0.000–0.000

The running sample is small. Zero means no step was active. A remote call may continue.

Evidence · [experiments/exp_events.py:69-95](experiments/exp_events.py#L69-L95) · [experiments/exp_events.py:361-400](experiments/exp_events.py#L361-L400) · [src/agentrt/store.py:176-203](src/agentrt/store.py#L176-L203) · [results/verified/events_summary.json:19-55](results/verified/events_summary.json#L19-L55) · [results/verified/events_summary.json:462-490](results/verified/events_summary.json#L462-L490) · [results/verified/events_e1_approval.csv:1-101](results/verified/events_e1_approval.csv#L1-L101) · [results/verified/events_e7_cancel_stop.csv:1-46](results/verified/events_e7_cancel_stop.csv#L1-L46) · [results/verified/events_summary.json:86-121](results/verified/events_summary.json#L86-L121) · [results/verified/events_transitions.jsonl](results/verified/events_transitions.jsonl).

## 12 · Waiting for approval frees an execution slot

Admission still counts the waiting job because it may return to the queue

- One-slot test · Job A waits for approval. Job B belongs to the same tenant and finishes while A is still waiting.
- Restart test · All 15 restart cases kept their deadline and approval ID. No execution attempt stayed open during the wait.
- Under load · At most 29 jobs were waiting in a sample. Admitted jobs peaked at 150 with a limit of 150.

Evidence · [tests/test_timers_and_slots.py:38-52](tests/test_timers_and_slots.py#L38-L52) · [tests/test_admission.py:8-38](tests/test_admission.py#L8-L38) · [src/agentrt/store.py:125-143](src/agentrt/store.py#L125-L143) · [src/agentrt/store.py:252-267](src/agentrt/store.py#L252-L267) · [src/agentrt/store.py:377-392](src/agentrt/store.py#L377-L392) · [results/verified/loadappr_timeseries.csv](results/verified/loadappr_timeseries.csv) · [results/verified/loadappr_meta.json](results/verified/loadappr_meta.json) · [results/verified/events_e6_restart_wait.csv:1-16](results/verified/events_e6_restart_wait.csv#L1-L16).

## 13 · Scheduling and admission solve different problems

The scheduler chooses among eligible steps. Admission can reject a job before that choice

- Policy · Next step · Limits per tenant
- FIFO · The earliest ready step goes first. Priority has no effect. · 6 slots and a shared queue
- DRR · Each tenant earns credit and spends the estimated cost of a step. Waiting raises priority. · 6 slots and a shared queue
- DRR ISO · The same scheduler also enforces two tenant quotas. · 3 slots and 100 admitted jobs

Every policy has 6 global slots and an admission limit of 150. A full queue returns HTTP 429.

Evidence · [src/agentrt/scheduler.py:17-97](src/agentrt/scheduler.py#L17-L97) · [src/agentrt/store.py:124-145](src/agentrt/store.py#L124-L145) · [src/agentrt/api.py:56-67](src/agentrt/api.py#L56-L67) · [experiments/exp_load.py:35-43](experiments/exp_load.py#L35-L43) · [tests/test_scheduling.py:65-77](tests/test_scheduling.py#L65-L77) · [tests/test_scheduling.py:96-116](tests/test_scheduling.py#L96-L116) · [experiments/exp_load.py:27-78](experiments/exp_load.py#L27-L78) · [src/agentrt/api.py](src/agentrt/api.py).

## 14 · Five arrival traces drive all three policies

Seeds 11–15 give 2,994 arrivals per policy. One virtual second lasts 0.1 wall-clock seconds

- Phase · Virtual time (s) · heavy · light1 · light2
- Steady load · 0 to 150 · 0.5 · 0.2 · 0.2
- Burst · 150 to 240 · 3.0 · 0.2 · 0.2
- Recovery · 240 to 480 · 0.3 · 0.2 · 0.2

Rates are jobs per virtual second. Short and long jobs need about 1 and 9.5 seconds of work. Their deadlines are 60 and 200 seconds.

Evidence · [experiments/exp_load.py:27-74](experiments/exp_load.py#L27-L74) · [experiments/exp_load.py:99-113](experiments/exp_load.py#L99-L113) · [experiments/exp_load.py:223-231](experiments/exp_load.py#L223-L231) · [experiments/exp_load.py:243-264](experiments/exp_load.py#L243-L264) · [experiments/part3_audit.py:158-190](experiments/part3_audit.py#L158-L190) · [experiments/part3_audit.py:205-231](experiments/part3_audit.py#L205-L231) · [results/verified/load_meta.json:13-84](results/verified/load_meta.json#L13-L84) · [results/tables/current/runs.csv:1-16](results/tables/current/runs.csv#L1-L16) · [results/tables/current/checks.json](results/tables/current/checks.json).

## 15 · DRR cuts tail waits for both smaller tenants

Each cell shows p50 / p95 (N) in virtual seconds. Each successful job contributes one total wait

- Tenant and class · FIFO · DRR · DRR ISO
- heavy short · 0.46 / 53.92 (730) · 0.06 / 53.53 (629) · 0.24 / 45.36 (463)
- heavy long · 64.25 / 107.15 (533) · 88.31 / 145.66 (572) · 103.48 / 181.73 (466)
- light1 short · 0.04 / 47.80 (301) · 0.06 / 1.19 (345) · 0.03 / 1.01 (362)
- light1 long · 0.14 / 100.15 (127) · 0.40 / 3.67 (129) · 0.08 / 1.80 (132)
- light2 short · 0.04 / 49.37 (277) · 0.06 / 1.42 (320) · 0.03 / 0.79 (332)
- light2 long · 1.03 / 101.07 (140) · 0.91 / 4.11 (140) · 0.06 / 2.45 (147)

Long jobs from heavy wait longer under DRR. Small samples make individual seed estimates uncertain.

Evidence · [experiments/exp_load.py:174-196](experiments/exp_load.py#L174-L196) · [experiments/part3_audit.py:37-46](experiments/part3_audit.py#L37-L46) · [experiments/part3_audit.py:64-92](experiments/part3_audit.py#L64-L92) · [experiments/part3_audit.py:254-269](experiments/part3_audit.py#L254-L269) · [experiments/part3_audit.py:298-328](experiments/part3_audit.py#L298-L328) · [results/tables/current/groups.csv:1-19](results/tables/current/groups.csv#L1-L19) · [results/tables/current/by_seed.csv:1-91](results/tables/current/by_seed.csv#L1-L91) · [results/verified/load_jobs.csv](results/verified/load_jobs.csv).

## 16 · Tenant quotas protect admission at a cost

DRR rejected 20 jobs from light1 and 19 from light2. DRR ISO accepted every job from both

- Across five traces · FIFO · DRR · DRR ISO
- Successful jobs · 2108 · 2135 · 1902
- Jobs per virtual second · 0.870 · 0.882 · 0.785
- Rejected at admission · 354 · 228 · 505
- Expired after admission · 532 · 631 · 587
- Max successful wait (s) · 111.06 · 152.58 · 190.11
- Oldest queued job (s) · 120.24 · 161.71 · 200.04
- Burst work by tenant (%) · 85.6 / 5.9 / 8.5 · 76.8 / 9.9 / 13.3 · 64.2 / 15.2 / 20.6

Burst shares list heavy, light1 and light2 in order. They measure time spent on successful steps.

Evidence · [experiments/part3_audit.py:253-296](experiments/part3_audit.py#L253-L296) · [experiments/part3_audit.py:298-328](experiments/part3_audit.py#L298-L328) · [experiments/exp_load.py:99-113](experiments/exp_load.py#L99-L113) · [experiments/exp_load.py:165-201](experiments/exp_load.py#L165-L201) · [results/tables/current/policies.csv:1-4](results/tables/current/policies.csv#L1-L4) · [experiments/part3_audit.py:270-299](experiments/part3_audit.py#L270-L299).

## 17 · The queue drains as the burst subsides

Seed 11, five-second means. The burst lasts from 150 to 240 virtual seconds

Means of `queued_total` and `active_total` for seed 11 by policy in 96 half-open windows of five virtual seconds each. The final window is [475, 480).

Evidence · [experiments/exp_load.py:115-143](experiments/exp_load.py#L115-L143) · [experiments/exp_load.py:210-227](experiments/exp_load.py#L210-L227) · [experiments/exp_load.py:257-264](experiments/exp_load.py#L257-L264) · [experiments/part3_audit.py:50-58](experiments/part3_audit.py#L50-L58) · [experiments/part3_audit.py:205-240](experiments/part3_audit.py#L205-L240) · [results/verified/load_timeseries.csv](results/verified/load_timeseries.csv) · [results/tables/current/runs.csv:1-16](results/tables/current/runs.csv#L1-L16) · [defence/slides.py](defence/slides.py).

## 18 · The comparison changes with the set of jobs

A running step keeps its slot. A short job must also compete again after each step

- Heavy tenant, short jobs · FIFO p95 (N) · DRR p95 (N)
- All successful arrivals · 53.92 (730) · 53.53 (629)
- Same arrivals successful in both · 29.35 (585) · 53.62 (585)

Waits are in virtual seconds. Neither comparison includes rejected jobs. Aging reduces the risk of starvation but gives no fixed wait bound.

Evidence · [src/agentrt/worker.py:90-100](src/agentrt/worker.py#L90-L100) · [src/agentrt/store.py:373-391](src/agentrt/store.py#L373-L391) · [experiments/part3_audit.py:270-296](experiments/part3_audit.py#L270-L296) · [experiments/part3_audit.py:298-328](experiments/part3_audit.py#L298-L328) · [experiments/part3_audit.py:339-354](experiments/part3_audit.py#L339-L354) · [results/tables/current/matched.csv:1-2](results/tables/current/matched.csv#L1-L2) · [results/tables/current/by_priority.csv](results/tables/current/by_priority.csv) · [src/agentrt/scheduler.py:18-100](src/agentrt/scheduler.py#L18-L100).

## 19 · Six questions about the execution contract

- Course question · Answer for this implementation
- 1   Where is state? · SQLite stores jobs, attempts, timers and step results.
- 2   What if sending fails? · The outbox survives commit. A relay retries pending messages.
- 3   What can repeat? · Model and tool calls can repeat. The receiver deduplicates writes.
- 4   Which event wins? · The first valid terminal commit wins after the relevant time checks.
- 5   What limits overload? · DRR shares work. Admission quotas reject excess demand.
- 6   Who guarantees what? · SQLite commits atomically. Application code defines the policy.

Evidence · [src/agentrt/db.py:11-48](src/agentrt/db.py#L11-L48) · [src/agentrt/db.py:98-166](src/agentrt/db.py#L98-L166) · [src/agentrt/db.py:244-255](src/agentrt/db.py#L244-L255) · [src/agentrt/store.py:70-109](src/agentrt/store.py#L70-L109) · [src/agentrt/store.py:124-145](src/agentrt/store.py#L124-L145) · [src/agentrt/store.py:353-392](src/agentrt/store.py#L353-L392) · [src/agentrt/worker.py:113-137](src/agentrt/worker.py#L113-L137) · [src/agentrt/scheduler.py:37-97](src/agentrt/scheduler.py#L37-L97) · [src/agentrt/publisher.py:69-112](src/agentrt/publisher.py#L69-L112) · [docs/answers.md](docs/answers.md) · [REPORT.md](REPORT.md).

## 20 · What the test runs establish

The local subset passed 51 checks. Linux CI passed 90 tests on commit 276114c

- Automated tests · python -m pytest -q CI used Python 3.13.7. Verify each new commit separately.
- Experiments · python -m experiments.exp_load The 15 main runs took 727.66 wall-clock seconds in total.
- Rebuild · python -m experiments.make_report The report reads the versioned measurements and checks each cohort.

From the repo root, set PYTHONPATH to src. Start the demo with bash demo.sh.

Evidence · [.python-version:1-1](.python-version#L1-L1) · [requirements.txt:1-34](requirements.txt#L1-L34) · [tests/test_ownership.py:11-39](tests/test_ownership.py#L11-L39) · [tests/test_admission.py:41-73](tests/test_admission.py#L41-L73) · [experiments/ci_check.py:46-99](experiments/ci_check.py#L46-L99) · [experiments/ci_check.py:115-200](experiments/ci_check.py#L115-L200) · [experiments/ci_check.py:207-323](experiments/ci_check.py#L207-L323) · [results/verified/events_summary.json:2-17](results/verified/events_summary.json#L2-L17) · [results/verified/submission_checks.txt](results/verified/submission_checks.txt) · [tests/test_submission.py](tests/test_submission.py) · [results/ci-276114c/actions.json:1-12](results/ci-276114c/actions.json#L1-L12) · [results/ci-276114c/linux-checks.txt:1-99](results/ci-276114c/linux-checks.txt#L1-L99) · [results/ci-276114c/windows-demo.txt:1-41](results/ci-276114c/windows-demo.txt#L1-L41) · [results/verified/offline_tests.txt](results/verified/offline_tests.txt) · [results/tables/current/checks.json](results/tables/current/checks.json) · [README.md](README.md) · [.github/workflows/ci.yml](.github/workflows/ci.yml) · [demo.sh](demo.sh).

## 21 · Two archived runs used real language models

Failure injection and load testing used simulators. The model evidence comes from separate runs

- Model · Jobs · LLM calls · Draft calls · Decision calls
- qwen3.5:4b · 3 · 9 · 6 · 3
- qwen3.8-27b · 3 · 6 · 6 · 0

All three recorded model decisions requested approval. The server run has no recorded model decision. Tests exercise the tool branch.

Evidence · [results/real_llm/summary.json:1-5](results/real_llm/summary.json#L1-L5) · [results/real_llm/summary.json:26-108](results/real_llm/summary.json#L26-L108) · [results/real_llm/calls.jsonl:1-9](results/real_llm/calls.jsonl#L1-L9) · [results/real_llm_server/summary.json:26-80](results/real_llm_server/summary.json#L26-L80) · [results/real_llm_server/calls.jsonl:1-6](results/real_llm_server/calls.jsonl#L1-L6) · [tests/test_decide.py:40-73](tests/test_decide.py#L40-L73) · [experiments/exp_recovery.py:27-47](experiments/exp_recovery.py#L27-L47) · [experiments/exp_load.py:70-98](experiments/exp_load.py#L70-L98) · [tests/test_decide.py](tests/test_decide.py).

## 22 · What would change in production?

The experiments cover process failure on a single host

- Storage · Test a replicated store under failover. Recheck transaction isolation, lease ownership and recovery after power loss.
- External effects · Require durable receiver keys, audit unknown calls against provider records and alert on dead letters.
- Capacity · Repeat at real speed with more independent traces. Test sustained overload and measure provider cost separately.

Evidence · [src/agentrt/db.py:213-255](src/agentrt/db.py#L213-L255) · [docker-compose.yml:3-35](docker-compose.yml#L3-L35) · [src/agentrt/api.py:30-100](src/agentrt/api.py#L30-L100) · [src/agentrt/store.py:501-548](src/agentrt/store.py#L501-L548) · [src/agentrt/publisher.py:69-134](src/agentrt/publisher.py#L69-L134) · [experiments/exp_recovery.py:124-145](experiments/exp_recovery.py#L124-L145) · [FIXES_AND_LIMITATIONS.md](FIXES_AND_LIMITATIONS.md) · [src/agentrt/store.py:493-549](src/agentrt/store.py#L493-L549).

## 23 · What the live demo can establish

The course assigns the weights below. Each claim has an observable check

- Assessment area · Weight · Evidence to inspect
- Recovery and idempotency · 30 · Kill the worker, then compare attempts with receiver records.
- Event lifecycle · 25 · Replay approval and send a late event after cancellation.
- Backpressure and fairness · 25 · Fill the queue and compare access for a second tenant.
- Reproducibility and analysis · 20 · Recompute wait times and counts from successful jobs.

The receiver recorded one publication per key even when the worker sent the request twice.

Evidence · [tests/test_recovery.py:45-89](tests/test_recovery.py#L45-L89) · [tests/test_events.py:22-39](tests/test_events.py#L22-L39) · [tests/test_admission.py:8-38](tests/test_admission.py#L8-L38) · [tests/test_scheduling.py:65-77](tests/test_scheduling.py#L65-L77) · [experiments/part3_audit.py:254-269](experiments/part3_audit.py#L254-L269) · [experiments/part3_audit.py:298-328](experiments/part3_audit.py#L298-L328) · [demo_script.md](demo_script.md) · [ACCEPTANCE_AUDIT.md](ACCEPTANCE_AUDIT.md) · [results/verified/recovery_runs.csv:42-61](results/verified/recovery_runs.csv#L42-L61).

## 24 · Backup  /  How to trace a single job

Start with job_id. Follow the step key, attempt number and event ID across the two databases

- Record · What to inspect
- jobs · State, version, next step, deadline, approval ID and lease.
- step_results and step_runs · The saved result for each key and the history of physical attempts.
- transitions and timers · State changes and deadlines that survive a restart.
- events and event_receipts · One inbox record per event ID and a receipt for each delivery.
- outbox · Message ID, attempt count, delivery ID and final disposition.
- Receiver database · Publication key, content hash and record of any withdrawal.

Evidence · [src/agentrt/db.py:11-48](src/agentrt/db.py#L11-L48) · [src/agentrt/db.py:55-96](src/agentrt/db.py#L55-L96) · [src/agentrt/db.py:98-166](src/agentrt/db.py#L98-L166) · [src/agentrt/publisher.py:22-43](src/agentrt/publisher.py#L22-L43) · [src/agentrt/publisher.py:136-159](src/agentrt/publisher.py#L136-L159) · [experiments/exp_recovery.py:113-132](experiments/exp_recovery.py#L113-L132) · [src/agentrt/db.py](src/agentrt/db.py) · [src/agentrt/publisher.py](src/agentrt/publisher.py).

## 25 · Backup  /  Retries have separate limits

These are the normal runtime settings. The experiments override some timeouts

- Scope · Default · How the limit works
- Step · 4 attempts · A permanent error fails immediately.
- Lease · 3 seconds · A worker aims to renew every 250 ms.
- Retry delay · 0.5 s base, 8 s cap · Exponential backoff with jitter uses a capped delay.
- Outbox · 8 attempts · Missing ACKs can send a message to the DLQ.
- Operator replay · One message · A replay keeps the original message ID.

Inspect dead letters with python -m agentrt.cli dlq --db state.db before replaying a message.

Evidence · [src/agentrt/config.py:17-26](src/agentrt/config.py#L17-L26) · [src/agentrt/config.py:35-62](src/agentrt/config.py#L35-L62) · [src/agentrt/store.py:394-451](src/agentrt/store.py#L394-L451) · [src/agentrt/store.py:492-548](src/agentrt/store.py#L492-L548) · [src/agentrt/cli.py:82-85](src/agentrt/cli.py#L82-L85) · [src/agentrt/cli.py:129-135](src/agentrt/cli.py#L129-L135) · [src/agentrt/publisher.py:132-140](src/agentrt/publisher.py#L132-L140) · [tests/test_relay.py:59-116](tests/test_relay.py#L59-L116) · [tests/test_relay.py:119-158](tests/test_relay.py#L119-L158) · [src/agentrt/config.py:16-64](src/agentrt/config.py#L16-L64) · [src/agentrt/cli.py](src/agentrt/cli.py) · [tests/test_relay.py](tests/test_relay.py).
