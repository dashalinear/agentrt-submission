# AgentRT · six required report questions

Each question has a short slide answer, a longer answer for the oral defence and links to the implementation, tests and measurements. The Part 1 and Part 2 figures come from the simulator and local receiver study published at `276114c`. The [runtime regressions](../tests/test_defense_regressions.py) check later changes in isolation. [Part 1 setup](../results/verified/recovery_meta.json) · [Part 2 setup](../results/verified/events_summary.json)

## Q1. Where is job state stored?

**Slide.** SQLite stores the job, checkpoints, attempts and deadlines. A single transaction commits the checkpoint and the next state. The publication service owns a separate database.

**Oral answer.** I store state in a SQLite file using write-ahead logging. Even if I stop every worker, `jobs` retains the current state, version, next step, deadline and lease details. Creating a job also creates a timer in the same transaction. To inspect the history, I read `transitions`, where a trigger records each state change. The [HTTP status endpoint](../src/agentrt/api.py) reads the job, its completed steps and its history in one snapshot so a concurrent cancellation cannot mix versions in a response.

Two tables explain how recovery works. `step_runs` lists every attempt, including interrupted ones. `step_results` holds a single result per (`job_id`, `step_key`) pair. A worker claims a step in a short transaction, runs it outside the write lock and starts a second transaction to verify ownership, save the result, change state and close the attempt. For example, the report text goes into `reports` in the same transaction that schedules publication. If the process crashes between steps, the next worker can see the saved work. A crash before commit can require another attempt after the lease expires.

[Schema and triggers](../src/agentrt/db.py) · [Job and timer creation](../src/agentrt/store.py) · [Step claim](../src/agentrt/store.py) · [Result commit](../src/agentrt/store.py) · [Report body](../src/agentrt/agent.py) · [Crash between steps](../tests/test_recovery.py) · [Waiting across restart](../tests/test_timers_and_slots.py)

## Q2. What happens if a failure occurs between a state update and publication of the next event?

**Slide.** Internal work resumes from the stored next step. External notifications use a transactional outbox with bounded redelivery. An inbox deduplicates incoming events.

**Oral answer.** For internal work, I save `next_step` and return the job to `QUEUED`. A worker finds it by polling the database. When I request approval, the state `WAITING_EVENT` and the message `approval.requested` belong to one transaction. A crash before commit rolls back both changes. After commit the message survives in `outbox` even if the worker exits immediately. The same mechanism handles terminal notifications and any required withdrawal.

The relay reserves an attempt before contacting the receiver. If an acknowledgement is lost, the retry uses the same `message_id` so the receiver can detect the duplicate. Each attempt gets a new `delivery_id`, which prevents an old ACK from closing the new attempt. By default, eight unacknowledged attempts leave a `dead_at` timestamp and put the row in the dead-letter queue (DLQ). After fixing the cause, an operator can run `python -m agentrt.cli dlq --db state.db --retry MESSAGE_ID` with the actual database path and message ID. A persistent receiver outage can prevent delivery.

For incoming events, `events` serves as an inbox. The unique `event_id`, processing outcome and any legal transition commit together. `event_receipts` records each delivery, including duplicates. An old `approval_id` cannot approve a new draft.

[Outbox writes](../src/agentrt/store.py) · [Approval request](../src/agentrt/store.py) · [Inbox](../src/agentrt/store.py) · [Relay](../src/agentrt/worker.py) · [Notification deduplication](../src/agentrt/publisher.py) · [Attempts and DLQ](../src/agentrt/store.py) · [Limit](../src/agentrt/config.py) · [Operator command](../src/agentrt/cli.py) · [Relay crash, stale ACK and replay](../tests/test_relay.py) · [Repeated approval](../tests/test_events.py)

## Q3. Which operations may be repeated, and how do you limit the consequences of retries?

**Slide.** An unfinished computation or external call may run again. A tenant-scoped key deduplicates job creation. The receiver deduplicates publication by a stable key and checks the body.

**Oral answer.** I track repeated work separately from duplicate external effects. Repeating creation with the same key for the same tenant returns the existing job. The worker reuses saved step results. If a process stops during a model or tool call, the provider may have completed the request even if the log has no response. A retry can repeat that work. The runtime checks expected token usage before a call and rejects an over-budget result before a job can advance. Only provider data could establish the exact token charge.

Temporary errors trigger increasing delays with jitter and a cap. A step gets four attempts by default, including the first. Losing a lease counts as an attempt. After expiry, the worker can requeue the step immediately if the deadline and remaining budget allow. Reusing the worker name confers no right to an active lease. The owner, token, open attempt ID and lease expiry guard each local result write.

To retry publication I send the saved body under `{job_id}:publish`. The test service returns the original ID, or a conflict if the body changed. In each lost-ACK variant, S3a and S3b, ten jobs produced twenty requests, ten logical publications and zero duplicates. S3b simulated response loss inside the local receiver.

[Creation](../src/agentrt/store.py) · [Default attempts](../src/agentrt/config.py) · [Ownership check](../src/agentrt/store.py) · [Errors and recovery](../src/agentrt/store.py) · [Fencing tests](../tests/test_ownership.py) · [Receiver contract](../src/agentrt/publisher.py) · [Unknown outcomes](../experiments/exp_recovery.py) · [S2 and S3 observations](../results/verified/recovery_runs.csv)

## Q4. How do you resolve races between cancellation, deadline expiry, and completion?

**Slide.** The first valid terminal transition wins. Valid approvals and step results check the deadline inside the transaction. Cancellation can still win before the timer commits.

**Oral answer.** I look for the first transaction to commit a valid terminal state. SQLite serializes writes, the application checks the version and a trigger prevents further updates to a terminal job. If a valid approval arrives after the deadline, the handler commits `TIMED_OUT`. Step completion also checks the deadline inside the transaction. An earlier approval only returns the job to the queue, so cancellation is still possible. `CANCELLED` can win even after the wall-clock deadline while the timer is pending and no other terminal state has committed.

Cancellation blocks new claims. A worker checks ownership and deadline again immediately before publication, and a heartbeat can interrupt local work after the lease is lost. No local check is atomic with a remote send. A remote call may continue, but its late result cannot replace the terminal state. If publication has started, an unsuccessful terminal transition also records a withdrawal request. The receiver remembers the withdrawn key even when DELETE arrives before POST. An existing publication can remain visible until withdrawal reaches the receiver.

The 300 E5 races in the primary simulator study required 20 withdrawals. After processing, no unsuccessful job retained an active publication and no job had two terminal transitions. I check these invariants on each repeat because the proportions of outcomes can change.

[Cancellation and approval](../src/agentrt/store.py) · [Step completion](../src/agentrt/store.py) · [Timer](../src/agentrt/store.py) · [Heartbeat](../src/agentrt/worker.py) · [Withdrawal](../src/agentrt/store.py) · [Blocking late publication](../src/agentrt/publisher.py) · [Both POST and DELETE orders](../tests/test_relay.py) · [Targeted race tests](../tests/test_races.py) · [E5 results](../results/verified/events_summary.json)

## Q5. What ensures fairness, and what happens during sustained overload?

**Slide.** DRR allocates estimated step work across tenants. Aging helps older steps within each tenant’s queue. Admission limits reject excess demand, with optional per-tenant quotas.

**Oral answer.** I separate the admission decision from the choice of which step runs next. To claim a step, a worker counts open attempts, checks global and tenant limits and reserves a slot in one transaction. Waiting for approval frees a slot while preserving the job’s place in the admission budget. Otherwise, a burst of simultaneous replies could overflow the queue.

FIFO selects the eligible step that has been ready longest. Deficit round robin (DRR) grants each tenant a weighted quantum and deducts the estimated duration of each scheduled step. Within a tenant, effective priority rises with waiting time. That helps older requests compete, but I cannot promise a strict waiting bound. A long step holds a slot until it finishes and can take longer than estimated.

Under sustained overload, the shared limit can exclude even an infrequent tenant. The API returns HTTP 429 with a reason. The `drr_iso` variant also limits each tenant’s admitted jobs and simultaneous steps. That can leave slots idle. I compare FIFO and DRR under equal limits and evaluate the extra quotas separately. Alongside successful jobs’ waiting times, I check rejections, expirations, shares of busy time and throughput.

[DRR and aging](../src/agentrt/scheduler.py) · [Admission](../src/agentrt/store.py) · [Slot reservation](../src/agentrt/store.py) · [API response](../src/agentrt/api.py) · [Two workers and waiting without a slot](../tests/test_admission.py) · [FIFO comparison and aging](../tests/test_scheduling.py) · [Study conditions](../experiments/exp_load.py) · [Metric calculations](../experiments/part3_audit.py)

## Q6. Which guarantees come from your chosen infrastructure, and which do you implement in application code?

**Slide.** SQLite provides local transactions and enforces the declared constraints. AgentRT implements recovery, event handling and scheduling. The receiver must support idempotency.

**Oral answer.** I chose a custom runtime on one host. SQLite commits local changes atomically, allows one writer at a time and enforces the constraints and triggers I define. I use `BEGIN IMMEDIATE` so a condition check and the write that follows share a lock. WAL with `synchronous=NORMAL` suits a process-crash demonstration. Power loss may discard recent acknowledged changes.

The worker polls the database directly. At startup it checks for expired leases and due timers before resuming scheduling and message delivery. Application code defines state transitions, heartbeats, fencing, retries, compensation, event deduplication and quotas. HTTP carries requests and responses. A network exception alone cannot tell me whether the receiver saved a publication before the response was lost. Uniqueness of that external effect depends on the receiver’s own database and key contract.

In Docker Compose, a shared volume preserves files when containers are recreated as long as the volume survives. Readiness checks help start components in order. Host failure, backups and replication require separate designs and tests.

[SQLite settings and transactions](../src/agentrt/db.py) · [State constraints](../src/agentrt/db.py) · [Worker startup and background loops](../src/agentrt/worker.py) · [Receiver database](../src/agentrt/publisher.py) · [Services and volume](../docker-compose.yml) · [Invalid transition tests](../tests/test_states.py) · [Recovery after a process crash](../tests/test_recovery.py)
