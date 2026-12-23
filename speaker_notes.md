# AgentRT · speaker notes

The first 12 slides contain 1,167 spoken words. At 130 words per minute the script takes 538.6 seconds. The 600-second plan leaves 61.4 seconds for pauses. Only the English paragraphs count toward the estimate. Slide titles and references are silent. Each whitespace-separated token counts as one word. The timings are estimates.

Keep 10:00–14:00 for the live demo and 14:00–15:00 for transitions. Use slides 13–25 only for questions. See [the evidence index](slide_source_map.md) for all figures.

## 01 · AgentRT

Imagine approving a report and seeing the worker disappear just as it publishes the result. If I retry, will you receive a second report? If I do nothing, will you receive any report at all? I built AgentRT to answer that question experimentally. I killed workers, delivered approvals more than once, and let one customer fill the queue. I will show where a replacement worker resumes, why the publisher can recognize a retry, and which customers pay for shorter waits elsewhere. Then I will run the same failure and overload mechanisms live on my machine.

**00:00–00:50** · 95 words · 43.8 s at 130 wpm

Evidence · [results/verified/recovery_runs.csv](results/verified/recovery_runs.csv) · [results/tables/current/groups.csv](results/tables/current/groups.csv) · [tests/test_recovery.py](tests/test_recovery.py)

## 02 · Why run the agent on SQLite?

The agent fetches documents, extracts facts and drafts a report. It decides whether to fetch more material, seek approval or finish. The harness is everything that lets this decision survive beyond the current process. I chose a custom runtime because I wanted to expose the transaction behind each guarantee. SQLite gives me durable records across process restarts and serializes writers. The application defines which transitions are legal and when to retry a step. Keeping everything on one host makes failures easy to reproduce. It also means the experiment tells us little about losing the machine itself.

**00:50–01:40** · 96 words · 44.3 s at 130 wpm

Evidence · [src/agentrt/agent.py](src/agentrt/agent.py) · [src/agentrt/db.py](src/agentrt/db.py) · [src/agentrt/store.py](src/agentrt/store.py) · [src/agentrt/worker.py](src/agentrt/worker.py)

## 03 · What survives a worker restart?

Follow a job from left to right. An HTTP request or a CLI command enters the store. A worker claims one ready step, runs it outside the database transaction, and saves the outcome. The job can return to the queue many times. If it needs a person, the worker stores an approval identifier and releases its slot. A valid reply makes the job eligible again. The four terminal states have no outgoing transitions. Notice the separate publisher database. No SQLite transaction in the worker can commit both databases together. That boundary explains why retries need several different identities.

**01:40–02:30** · 98 words · 45.2 s at 130 wpm

Evidence · [src/agentrt/api.py](src/agentrt/api.py) · [src/agentrt/cli.py](src/agentrt/cli.py) · [src/agentrt/runtime.py](src/agentrt/runtime.py) · [src/agentrt/states.py](src/agentrt/states.py) · [src/agentrt/store.py](src/agentrt/store.py) · [src/agentrt/db.py](src/agentrt/db.py) · [src/agentrt/publisher.py](src/agentrt/publisher.py)

## 04 · Which retries can change the result?

Creation uses a key scoped to the tenant. Sending the same request again returns the original job. Approval has two identities. The event identifier detects a replay, while the approval identifier connects the response to the correct draft. For an outgoing notification, the store saves an outbox row with the state change. If the relay crashes after sending, the same message can arrive again. For publication I use a stable key that the receiver remembers. The receiver can return its existing record when a reply disappears. That guarantee stops at this receiver. A model can still perform the same computation twice.

**02:30–03:20** · 101 words · 46.6 s at 130 wpm

Evidence · [src/agentrt/store.py](src/agentrt/store.py) · [src/agentrt/publisher.py](src/agentrt/publisher.py) · [tests/test_events.py](tests/test_events.py) · [tests/test_idempotency.py](tests/test_idempotency.py) · [tests/test_relay.py](tests/test_relay.py)

## 05 · A retry can repeat work without a second publication

I tested four failure families with ten jobs per row. After extraction, the next worker reused the saved result. During a model call, the outcome was unknown. Both replacement workers waited for the lease, even when the new process reused the old name. After publication, I tested a crash before the checkpoint and a lost acknowledgement with the worker still alive. Each group sent twenty requests and produced ten logical publications. Finally, persistent errors exhausted four attempts and ended in failure. The zero duplicate count comes from the receiver. An interrupted provider call could still incur a charge.

**03:20–04:10** · 98 words · 45.2 s at 130 wpm

Evidence · [results/verified/recovery_runs.csv](results/verified/recovery_runs.csv) · [results/verified/recovery_calls.jsonl](results/verified/recovery_calls.jsonl) · [results/verified/recovery_step_runs.jsonl](results/verified/recovery_step_runs.jsonl) · [experiments/exp_recovery.py](experiments/exp_recovery.py)

## 06 · When cancellation and completion race

A deadline is a timestamp, while a timeout is a committed state. This distinction matters when messages arrive together. Approval and completion check the clock inside their write transaction. Cancellation can still win after the nominal deadline if the timeout has yet to commit. Once a terminal change commits, the other writers cannot revive the job. Cancellation prevents new claims, although an external operation can finish later. For the test publisher, a withdrawal marker prevents even a delayed request from recreating an active publication. That compensation depends on the receiver. A delivered email would require a different policy.

**04:10–05:00** · 98 words · 45.2 s at 130 wpm

Evidence · [results/verified/events_e1_approval.csv](results/verified/events_e1_approval.csv) · [results/verified/events_e2_timeout.csv](results/verified/events_e2_timeout.csv) · [results/verified/events_e3_duplicates.csv](results/verified/events_e3_duplicates.csv) · [results/verified/events_e4_late.csv](results/verified/events_e4_late.csv) · [results/verified/events_e5_races.csv](results/verified/events_e5_races.csv) · [results/verified/events_e6_restart_wait.csv](results/verified/events_e6_restart_wait.csv) · [tests/test_races.py](tests/test_races.py) · [tests/test_relay.py](tests/test_relay.py) · [src/agentrt/store.py](src/agentrt/store.py)

## 07 · An approval changes state before work resumes

The first three rows start when the store receives the event. The transition happens inside the transaction. The caller observes a later return after commit. A worker still has to claim the next step. For cancellation, I measure until the last local attempt closes. Sixteen jobs were actually running when cancellation took effect, so I treat that tail as indicative. This clock cannot tell me when a remote model stopped. A job waiting for a person keeps its admission place but consumes no execution slot. That distinction lets other jobs proceed without opening a hole in the queue limit.

**05:00–05:50** · 99 words · 45.7 s at 130 wpm

Evidence · [results/verified/events_e1_approval.csv](results/verified/events_e1_approval.csv) · [results/verified/events_e3_duplicates.csv](results/verified/events_e3_duplicates.csv) · [results/verified/events_e4_late.csv](results/verified/events_e4_late.csv) · [results/verified/events_e7_cancel_stop.csv](results/verified/events_e7_cancel_stop.csv) · [results/verified/events_transitions.jsonl](results/verified/events_transitions.jsonl) · [tests/test_timers_and_slots.py](tests/test_timers_and_slots.py) · [tests/test_admission.py](tests/test_admission.py)

## 08 · What changes between FIFO and DRR?

For the load experiment I generated five arrival traces and replayed each one across the policies. One heavy tenant competes with two lighter tenants for short and long jobs. A steady phase leads into a burst and then recovery. FIFO selects the oldest eligible step. Deficit round robin gives tenants credit and charges the estimated cost of a step. Waiting raises priority within a tenant. The first comparison keeps the resources fixed. The isolation experiment adds both a slot cap and an admission quota per tenant. Every time reported in this experiment uses virtual seconds.

**05:50–06:40** · 95 words · 43.8 s at 130 wpm

Evidence · [experiments/exp_load.py](experiments/exp_load.py) · [results/verified/load_meta.json](results/verified/load_meta.json) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [src/agentrt/scheduler.py](src/agentrt/scheduler.py) · [src/agentrt/api.py](src/agentrt/api.py)

## 09 · DRR cuts tail waits for both light tenants

Look at the short jobs for light one. Among successful jobs, the ninety-fifth percentile fell from almost forty-eight seconds under FIFO to about one second under DRR. When we include admitted jobs that expired, the FIFO tail rises to roughly fifty-nine seconds. Each number in parentheses counts jobs in that particular group. I sum all ready intervals for one job before computing the percentile. Rejected arrivals have no observed wait. Now look at long jobs from the heavy tenant. Their tail became substantially worse. Improving access for light tenants moved waiting time elsewhere.

**06:40–07:30** · 93 words · 42.9 s at 130 wpm

Evidence · [results/tables/current/groups.csv](results/tables/current/groups.csv) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/verified/load_jobs.csv](results/verified/load_jobs.csv) · [results/verified/load_rejections.csv](results/verified/load_rejections.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 10 · Stricter isolation costs throughput

The smallest current group has one hundred and twenty-seven successes. Each policy still has only five independent arrival traces. I use whole seeds for resampling because jobs inside a burst affect each other. The older Windows and Linux runs provide context, and I keep them separate. In the current study DRR completed slightly more jobs than FIFO, while more deadlines expired. The isolated variant protected light arrivals but left slots idle when only the heavy tenant had eligible work. Even the best queue policy here cannot interrupt a long step already in progress. That limits the benefit for short jobs.

**07:30–08:20** · 100 words · 46.2 s at 130 wpm

Evidence · [results/tables/windows/groups.csv](results/tables/windows/groups.csv) · [results/tables/linux/groups.csv](results/tables/linux/groups.csv) · [results/tables/current/groups.csv](results/tables/current/groups.csv) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/tables/current/runs.csv](results/tables/current/runs.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 11 · Which results can we reproduce?

I pinned the Python patch version for the workflow and container. The Linux job at the revision shown here passed ninety-five tests, including concurrent HTTP requests. Windows ran the PowerShell demo. Later branch changes need their own checks. The report generator rebuilds the tables from saved observations, while a fresh experiment can produce different race proportions. For failure and load tests I used a simulator. Separately, each real model archive contains three ordinary jobs. The local model made nine calls, including three decisions. The server archive records six draft calls. Neither sample establishes performance under production load.

**08:20–09:10** · 97 words · 44.8 s at 130 wpm

Evidence · [results/ci-57499ee/linux-checks.txt](results/ci-57499ee/linux-checks.txt) · [results/ci-57499ee/windows-demo.txt](results/ci-57499ee/windows-demo.txt) · [.github/workflows/ci.yml](.github/workflows/ci.yml) · [.python-version](.python-version) · [Dockerfile](Dockerfile) · [results/verified/recovery_meta.json](results/verified/recovery_meta.json) · [results/verified/recovery_runs.csv](results/verified/recovery_runs.csv) · [results/real_llm/summary.json](results/real_llm/summary.json) · [results/real_llm/calls.jsonl](results/real_llm/calls.jsonl) · [results/real_llm_server/summary.json](results/real_llm_server/summary.json) · [results/real_llm_server/calls.jsonl](results/real_llm_server/calls.jsonl) · [README.md](README.md)

## 12 · What the evidence supports

For recovery, the strongest evidence is in the receiving service. I can count actual publication records independently of how many requests the worker sent. For lifecycle correctness, I can inspect the transition history and compare it with the legal states. For scheduling, I can replay the same arrivals and show who waited, who finished and who lost admission. Finally, the repository keeps the raw measurements and the scripts needed to check those claims. The limits are a single host and small model samples. I will now stop a real worker and show the records it leaves behind.

**09:10–10:00** · 97 words · 44.8 s at 130 wpm

Evidence · [REPORT.md](REPORT.md) · [ACCEPTANCE_AUDIT.md](ACCEPTANCE_AUDIT.md) · [demo/run.py](demo/run.py) · [demo_script.md](demo_script.md)

## 10:00–14:00 · Live demonstration

The [demo script](demo_script.md) contains 351 spoken words in eight passages. At 130 words per minute that is 162.0 seconds of speech. The [paced Bash test](demo/rehearsal/README.md) measured the terminal output and pauses. For the estimate, start each passage when the result appears.

| Window | Stage | Words | Speech (s) | Margin (s) |
| --- | --- | --- | --- | --- |
| 10:00–10:20 | Create twice | 28 | 12.9 | 6.8 |
| 10:20–10:55 | Kill and resume | 56 | 25.8 | 8.7 |
| 10:55–11:30 | Replay approval | 47 | 21.7 | 12.7 |
| 11:30–11:50 | Trace the job | 29 | 13.4 | 6.6 |
| 11:50–12:20 | Test terminal jobs | 41 | 18.9 | 5.8 |
| 12:20–12:50 | Lose an ACK | 44 | 20.3 | 9.2 |
| 12:50–13:20 | Compare scheduling | 46 | 21.2 | 1.8 |
| 13:20–14:00 | Reject excess work | 60 | 27.7 | 10.9 |

## 14:00–15:00 · Reserve

Leave this minute for switching windows, slower commands and closing remarks. If a live step fails, identify any recording before showing it.

## Backup slides

## 13 · Where each record lives

The jobs row points to the continuation. A checkpoint stores output for a logical step. An attempt can end without that checkpoint. The outbox and the external publication database answer different recovery questions.

**Backup** · 33 words · 15.2 s at 130 wpm

Evidence · [src/agentrt/db.py](src/agentrt/db.py) · [src/agentrt/store.py](src/agentrt/store.py) · [src/agentrt/publisher.py](src/agentrt/publisher.py)

## 14 · How retries stop

The relay reserves an attempt before sending so a crash cannot reset its retry budget. A dead letter requires explicit replay. Keep the receiver's deduplication key stable even when an operator intervenes.

**Backup** · 32 words · 14.8 s at 130 wpm

Evidence · [src/agentrt/config.py](src/agentrt/config.py) · [src/agentrt/store.py](src/agentrt/store.py) · [tests/test_relay.py](tests/test_relay.py)

## 15 · How long recovery takes

Job duration includes downtime. Ready to resume starts later, after the replacement process announces availability. The interrupted scenarios recorded ten uncertain calls each. A price estimate does not establish a provider bill.

**Backup** · 32 words · 14.8 s at 130 wpm

Evidence · [results/verified/recovery_runs.csv](results/verified/recovery_runs.csv) · [results/verified/recovery_calls.jsonl](results/verified/recovery_calls.jsonl) · [experiments/exp_recovery.py](experiments/exp_recovery.py)

## 16 · What happened in the event trials?

Five restarts per variant establish the observed behavior. When the deadline expired during downtime, the worker could finalize the job just before its readiness marker. That ordering explains a small negative interval in the raw log.

**Backup** · 36 words · 16.6 s at 130 wpm

Evidence · [results/verified/events_e1_approval.csv](results/verified/events_e1_approval.csv) · [results/verified/events_e2_timeout.csv](results/verified/events_e2_timeout.csv) · [results/verified/events_e3_duplicates.csv](results/verified/events_e3_duplicates.csv) · [results/verified/events_e4_late.csv](results/verified/events_e4_late.csv) · [results/verified/events_e5_races.csv](results/verified/events_e5_races.csv) · [results/verified/events_e6_restart_wait.csv](results/verified/events_e6_restart_wait.csv) · [results/verified/events_e7_cancel_stop.csv](results/verified/events_e7_cancel_stop.csv) · [experiments/exp_events.py](experiments/exp_events.py)

## 17 · FIFO waiting times by tenant and class

FIFO exposes how excluding expired jobs changes the tail. Compare light one short across both columns and check the number of deadline losses in the same row.

**Backup** · 27 words · 12.5 s at 130 wpm

Evidence · [results/tables/current/groups.csv](results/tables/current/groups.csv) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/verified/load_jobs.csv](results/verified/load_jobs.csv) · [results/verified/load_rejections.csv](results/verified/load_rejections.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 18 · DRR waiting times by tenant and class

Under DRR both light tenants avoid expiry in these traces, but the queue can still reject their arrivals. The heavy short group carries the deadline losses.

**Backup** · 26 words · 12.0 s at 130 wpm

Evidence · [results/tables/current/groups.csv](results/tables/current/groups.csv) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/verified/load_jobs.csv](results/verified/load_jobs.csv) · [results/verified/load_rejections.csv](results/verified/load_rejections.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 19 · ISO waiting times by tenant and class

ISO trades more rejections for isolation. The two quotas change together, so this study cannot assign the entire effect to either quota alone.

**Backup** · 23 words · 10.6 s at 130 wpm

Evidence · [results/tables/current/groups.csv](results/tables/current/groups.csv) · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/verified/load_jobs.csv](results/verified/load_jobs.csv) · [results/verified/load_rejections.csv](results/verified/load_rejections.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 20 · How the queue drains after the burst

These series come from the same seed. A falling queue can reflect a completion or an expiry. Check the terminal counts before calling it recovery. A sampled series alone cannot prove peak concurrency.

**Backup** · 33 words · 15.2 s at 130 wpm

Evidence · [results/verified/load_arrivals_seed11.csv](results/verified/load_arrivals_seed11.csv) · [results/verified/load_timeseries.csv](results/verified/load_timeseries.csv) · [experiments/exp_load.py](experiments/exp_load.py) · [defence/slides.py](defence/slides.py)

## 21 · Who receives execution time?

The fractions describe successful step time during the burst. Some work belongs to jobs which eventually expired. The shares reflect demand as well as policy, and cannot be interpreted as configured weights.

**Backup** · 32 words · 14.8 s at 130 wpm

Evidence · [results/tables/current/policies.csv](results/tables/current/policies.csv) · [results/verified/load_step_runs.csv](results/verified/load_step_runs.csv) · [experiments/part3_audit.py](experiments/part3_audit.py)

## 22 · What the real models actually did

The two archives cover different configurations. The server recorded no decision calls. In the other sample all three decisions requested approval. The optional tool branch has test coverage without a real-model example.

**Backup** · 32 words · 14.8 s at 130 wpm

Evidence · [results/real_llm/summary.json](results/real_llm/summary.json) · [results/real_llm/calls.jsonl](results/real_llm/calls.jsonl) · [results/real_llm_server/summary.json](results/real_llm_server/summary.json) · [results/real_llm_server/calls.jsonl](results/real_llm_server/calls.jsonl) · [tests/test_decide.py](tests/test_decide.py)

## 23 · Which denominator answers the question?

Matching the same successful arrivals changes the conclusion for heavy short jobs. Selective completion can alter a percentile even without helping the same jobs. Matching still leaves the rejected and expired populations out.

**Backup** · 33 words · 15.2 s at 130 wpm

Evidence · [experiments/part3_audit.py](experiments/part3_audit.py) · [results/tables/current/matched.csv](results/tables/current/matched.csv) · [results/tables/current/runs.csv](results/tables/current/runs.csv) · [tests/test_analysis.py](tests/test_analysis.py)

## 24 · Which changes have regression tests?

Read the test together with the corresponding commit. The first group was present in the published PR. The later changes have local regression evidence. A successful older workflow cannot certify a newer revision.

**Backup** · 33 words · 15.2 s at 130 wpm

Evidence · [tests/test_ownership.py](tests/test_ownership.py) · [tests/test_admission.py](tests/test_admission.py) · [tests/test_relay.py](tests/test_relay.py) · [tests/test_submission.py](tests/test_submission.py) · [tests/test_defense_regressions.py](tests/test_defense_regressions.py) · [results/ci-57499ee/linux-checks.txt](results/ci-57499ee/linux-checks.txt) · [results/ci-57499ee/windows-demo.txt](results/ci-57499ee/windows-demo.txt)

## 25 · Six questions about the design

The common thread is the scope of a transaction. SQLite commits internal changes, the application enforces its transition rules, and the receiving service must recognize an operation that crosses that boundary.

**Backup** · 31 words · 14.3 s at 130 wpm

Evidence · [REPORT.md](REPORT.md) · [docs/answers.md](docs/answers.md) · [tests/test_recovery.py](tests/test_recovery.py) · [tests/test_events.py](tests/test_events.py) · [tests/test_scheduling.py](tests/test_scheduling.py) · [tests/test_relay.py](tests/test_relay.py)
