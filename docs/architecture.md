# AgentRT · architecture and guarantees

[Setup and experiments](../README.md) · [Results](../REPORT.md) · [Demo guide](../demo_script.md)

## Components

AgentRT takes the **Your choice** option in the course brief. A Python application using asyncio manages each long-running job. The scheduler allocates one attempt at one step at a time. Between attempts, the database holds everything a worker needs to resume. HTTP and CLI clients use the same [Store](../src/agentrt/store.py).

```mermaid
flowchart TD
    Client["Client or reviewer"] --> API["HTTP API or CLI"]
    API --> S["Store transactions"]
    S <--> DB[("SQLite WAL · state.db")]
    W["Worker · asyncio"] <--> S
    W --> A["Agent · one step"]
    W --> R["Relay · outbox delivery"]
    A --> L["LLM and tool"]
    A --> P["Test publisher"]
    R --> P
    P --> PB[("SQLite · publisher.db")]
    L -.-> J[("Optional call log")]
```

- The [API](../src/agentrt/api.py) opens a separate connection to the database file for each request. The `:memory:` test database uses one connection guarded by a lock. The [CLI](../src/agentrt/cli.py) opens the file directly.
- At startup a [worker](../src/agentrt/worker.py) checks for abandoned attempts and due timers. It then runs scheduling, timer checks, lease recovery and outbox delivery concurrently. Each active step has a heartbeat. If a background loop fails, the worker exits with an error. Recovery requires a running worker.
- The [agent](../src/agentrt/agent.py) uses a tool to retrieve documents, extracts facts, requests draft sections and runs `decide`. In `rules` mode, document count, remaining budget and the approval requirement determine the next action. In `llm` mode, the model proposes an action. Code limits extra tool calls and enforces mandatory approval. Invalid or disallowed responses fall back to rules. See the [decision tests](../tests/test_decide.py).
- `call_tool` schedules another document fetch. `request_approval` saves the approval ID and releases the slot. `finish` schedules `save_report`. The final `publish` step sends the saved body to the receiver.
- The [publisher](../src/agentrt/publisher.py) stores keys and publications in its own database. The HTTP variant runs in a separate process. Local mode runs the same test service inside the worker. An optional [call ledger](../src/agentrt/ledger.py) records requests. The external request and local checkpoint have separate transaction boundaries.

## Job states

The diagram follows [ALLOWED_TRANSITIONS](../src/agentrt/states.py). The initial arrow represents an insert. The other 13 arrows show legal changes to an existing row. `run_after` records retry delays while the job remains queued.

```mermaid
stateDiagram-v2
    [*] --> QUEUED
    QUEUED --> RUNNING : claim
    QUEUED --> CANCELLED : cancel
    QUEUED --> TIMED_OUT : deadline
    RUNNING --> QUEUED : next step / retry / recovery
    RUNNING --> WAITING_EVENT : request approval
    RUNNING --> SUCCEEDED : publish committed
    RUNNING --> FAILED : permanent error / budget
    RUNNING --> CANCELLED : cancel
    RUNNING --> TIMED_OUT : deadline
    WAITING_EVENT --> QUEUED : approve / revise
    WAITING_EVENT --> FAILED : no revisions left
    WAITING_EVENT --> CANCELLED : cancel
    WAITING_EVENT --> TIMED_OUT : deadline
```

| From | To | Condition |
|---|---|---|
| QUEUED | RUNNING | The step is ready, global and tenant slots are available, and the deadline is still ahead. |
| RUNNING | QUEUED | An intermediate step finished, a retry was scheduled or an unfinished attempt was recovered. |
| RUNNING | WAITING_EVENT | The decision, new `approval_id` and notification are saved together. |
| WAITING_EVENT | QUEUED | A valid approval schedules `save_report`. A rejection with a revision available schedules another `draft`. |
| RUNNING | SUCCEEDED | The current lease holder commits the final `publish` result. |
| RUNNING | FAILED | The step encounters a permanent error or runs out of attempts or resources. |
| WAITING_EVENT | FAILED | The reviewer rejects the draft and no revision remains. |
| Any of the three nonterminal states | CANCELLED or TIMED_OUT | The runtime processes cancellation or deadline expiry. |
| SUCCEEDED, FAILED, CANCELLED, TIMED_OUT | No transitions | A trigger rejects any `UPDATE` to a terminal row. |

A rejected submission has no row in `jobs`. The outbox retains delivery errors after termination. See [state tests](../tests/test_states.py) and [cancellation tests](../tests/test_cancel.py).

## Data and transactions

Opening the database for the first time creates the [schema](../src/agentrt/db.py). `init_db` adds `dead_at` and `delivery_id` to an existing outbox as needed, preserving its rows. [Migration tests](../tests/test_relay.py) run the migration again to verify that it is safe to repeat.

| Tables | Contents and purpose |
|---|---|
| `jobs` | Job ID, tenant ID, class, priority, creation time, deadline, limits, state, version, next step, lease, counters, approval ID and final outcome. |
| `step_results`, `reports` | A checkpoint for each (`job_id`, `step_key`) pair and the latest saved report body for each job. |
| `step_runs`, `workers` | Attempts with timestamps, outcomes, worker process IDs and lease tokens. Each open attempt occupies a slot. |
| `events`, `event_receipts` | One decision per `event_id` and a separate receipt for each delivery, including duplicates. |
| `outbox`, `compensations` | Notifications, withdrawal requests, delivery state and a record of completed actions. |
| `timers` | Job deadline and timer processing outcome. |
| `allowed_transitions`, `transitions` | Legal state pairs and the history that triggers record on creation and state changes. |
| `scheduler`, `scheduler_meta` | Weights, deficits, tenant traversal order and the DRR cursor. |
| `rejections`, `counters` | Admission refusal reasons and diagnostic counters. |

SQLite serializes writers. `BEGIN IMMEDIATE` keeps reads, checks and writes inside one transaction. An exception triggers rollback. The application defines legal transitions, indexes and triggers, which SQLite enforces. A compare-and-swap check on `version` also protects against a stale snapshot.

1. **Create.** The store looks up the tenant’s creation key before checking quotas. A successful admission saves the job and its deadline timer. Calls without a key may each create a job. Reusing a key with a different body returns the original job without comparing bodies.
2. **Claim.** The store counts open attempts. The scheduler selects an eligible step, and the store opens a `step_runs` row and assigns a lease. It reads the job snapshot and `run_id` under the same lock before commit. External work starts after the lock is released.
3. **Complete.** The owner checks state, lease token, process instance, open attempt, lease expiry and deadline. It commits the result, associated records, next step or state, attempt closure and any notifications together. A stale attempt cannot close another attempt’s row. See the [ownership tests](../tests/test_ownership.py).
4. **Recover.** A queued job resumes without repeating completed steps. After a crash in `RUNNING`, the reaper waits for lease expiry even if a replacement worker uses the same name. The lost attempt counts against the budget. An expired deadline leads to `TIMED_OUT`. Exhausted attempts lead to `FAILED`. Otherwise, the same unfinished step can run again. Queueing also affects the time to resume.

### Consistent reads and control limits

[HTTP status](../src/agentrt/api.py) calls `Store.status`. It reads the job, completed step keys and history inside one SQLite read transaction. A concurrent cancellation becomes visible together with its new history on a later read. The CLI status command has a smaller response and does not provide that history. See [the snapshot regression](../tests/test_defense_regressions.py).

[Configuration](../src/agentrt/config.py) checks field names and numerical limits. Each decision accepts one full allowed label with optional final punctuation. Negated or ambiguous replies fall back to rules. The preflight estimate includes system text and the requested output allowance. The model client preserves explicit zero usage and estimates missing values. If the returned usage exceeds the remaining budget, the store records consumption, closes the attempt and fails the job without checkpointing the excess result. An interrupted remote call can still consume tokens outside the recorded total.

The worker supervises attempt heartbeats. An unexpected heartbeat task failure stops the worker and leaves an abandoned attempt recoverable after lease expiry. No heartbeat can prevent a remote service from continuing work. [Focused regressions](../tests/test_defense_regressions.py) cover these boundaries.

## Event format and races

`POST /jobs/{job_id}/events` takes the job ID in the path and the event fields in a JSON body.

```json
{
  "event_id": "approval-delivery-17",
  "type": "approval",
  "payload": {
    "approval_id": "apr-replace-with-value-from-status",
    "decision": "approve",
    "comment": "Reviewed"
  }
}
```

For a new revision, supply a fresh `event_id` and the current `approval_id`. Preserve both IDs when repeating the same delivery. To reject, send `decision=reject`. Omitting the decision on an otherwise valid approval defaults to `approve`, so clients should send it explicitly. A cancellation event uses `type=cancel` and an empty payload.

- The `event_id` primary key is global to the database. A repeat yields `duplicate` even if the body or `job_id` changes. A new event after termination yields `ignored_terminal`. For an unknown job, the API returns HTTP 404 before writing to the inbox. A direct Store call can record `unknown_job`.
- Event handling checks for `cancel` before testing the waiting state. An approval requires `WAITING_EVENT` and a matching `approval_id`. Otherwise, the outcome can be `ignored_state` or `ignored_stale_approval`. Ignored deliveries never apply to a later state. For HTTP 202, inspect `outcome` to see what happened.
- **The first committed terminal transition wins.** Direct cancellation can commit `CANCELLED` after the wall-clock deadline while the timer is pending. A valid approval, a step result or error, and recovery all check the deadline. Approval before the deadline returns the job to the queue, where cancellation is still possible. See [race tests](../tests/test_races.py) and [event handling tests](../tests/test_events.py).
- Cancellation blocks new claims. Work already in progress may continue until an ownership check or cancellation of the local coroutine. Closing the local step leaves remote model activity unknown. The receipt field `committed_at` retains its historical name, but the timestamp is taken before commit. The response field `returned_at` marks the return from the transaction.

## Delivery, failures and compensation

Workers poll the database directly. Acknowledging a step means its result and transition have been stored. `next_step` identifies internal follow-up work. Approval requests and terminal transitions create outbox messages such as `approval.requested` and `job.<terminal>`. The relay selects pending messages after commit. A crash before sending leaves the message available. A crash after sending can cause redelivery.

**Outbox.** Before sending, the relay increments the attempt count and reserves a `delivery_id` for the lease period. Only the current delivery can record an ACK or failure. The receiver deduplicates by stable `message_id`. Temporary errors trigger backoff. A process crash also uses an attempt. After budget exhaustion, the outbox retains the row with a `dead_at` timestamp and excludes it from automatic delivery. These rows form the dead-letter queue (DLQ). A message can reach the receiver even if it ends up in the DLQ.

After resolving the fault, inspect the queue and replay **one** message by replacing `MESSAGE_ID` with its actual ID. Replay preserves `message_id` and resets the attempt count. Delivery requires a worker connected to this database.

```text
python -m agentrt.cli dlq --db results/work/manual/state.db
python -m agentrt.cli dlq --db results/work/manual/state.db --retry MESSAGE_ID
```

**Publication.** The test service compares `<job_id>:publish` and a hash of the saved body. The first publication returns 201. An identical request returns the original record and 200. A different body returns 409. In the [lost ACK demo](../demo_recorded_output.txt), two requests produced one logical record. Deduplication depends on retaining the receiver’s database. LLM and tool calls can repeat.

**Send boundary.** After local preparation the [publication step](../src/agentrt/agent.py) checks the active lease, token and deadline immediately before sending. Cancellation during preparation prevents that send. The check and the external request cannot share one SQLite transaction. If the receiver has already accepted the request, recovery relies on deduplication and withdrawal. The [before and after tests](../tests/test_defense_regressions.py) exercise both orders.

**Compensation.** If the job terminates unsuccessfully after `publish` starts, the store adds a withdrawal request to the outbox. The relay waits for the job’s open attempts to close. The receiver remembers the withdrawn key even if DELETE arrives before POST. A late POST returns 410. Check the DLQ if withdrawal exhausts its budget. See [relay tests](../tests/test_relay.py).

## Defaults

[Config and JobLimits](../src/agentrt/config.py) define these settings. `time_scale` defaults to 1.0. Multiply virtual seconds by `time_scale` to obtain wall-clock seconds for timers and simulated steps. `poll_interval_s` is already in wall-clock seconds.

| Scope | Defaults | Interpretation |
|---|---|---|
| Job | `short`, `priority=0`, `deadline_s=600` | Time from creation, including queueing and approval waits. |
| Budget | `max_steps=30`, `max_attempts=4`, `step_timeout_s=30` | Steps that advance the job, attempts per step and time per attempt. |
| Actions | `max_tool_calls=3`, `max_revisions=1` | Additional document fetches and revisions after rejection. |
| Model | `max_tokens=20000`, `decide_mode=rules` | Estimates before calls and accounting for stored results. Actual provider charges can be unknown. |
| Slots | `global_concurrency=4`, `per_tenant_concurrency=2` | Local `worker_concurrency` defaults to the global limit. |
| Admission | `max_queue_size=1000`, `max_queue_per_tenant` unset | Counts `QUEUED`, `RUNNING` and `WAITING_EVENT`. Waiting retains admission capacity while freeing a slot. |
| Scheduling | `drr`, weight 1, `drr_quantum_s=1`, `aging_interval_s=10` | Deficits use estimated step durations. Priority increases with time since `ready_at`. |
| Ownership | `lease_timeout_s=3`, `heartbeat_interval_s=0.25` | Heartbeats renew valid leases. The interval gives no upper bound on stop latency. |
| Polling | `reaper_interval_s=0.5`, `poll_interval_s=0.02` | Checks for abandoned attempts, ready work and due timers. |
| Retries | `backoff_base_s=0.5`, `backoff_cap_s=8` | After attempt k, choose a random delay between half and all of `min(8, 0.5 × 2^(k−1))`. A step with an expired lease can return to the queue immediately. |
| Notifications | `outbox_max_attempts=8` | Separate delivery budget per message. |

The LLM client treats network errors, timeouts, HTTP 429 and 5xx responses as temporary. Other HTTP 4xx responses are permanent errors. The worker retries unclassified errors within the attempt budget. See the [retry tests](../tests/test_retry.py) and [LLM client](../src/agentrt/llm.py).

## Slot allocation and load results

A claim counts open `step_runs` across workers and by tenant, then selects the next step in the same transaction. An external request can continue even after the local attempt closes.

[Global FIFO](../src/agentrt/scheduler.py) selects the eligible step with the earliest `ready_at`. Deficit round robin (DRR) visits tenants, grants credit proportional to weight and charges the estimated cost of a step. Within a tenant, the highest sum of priority and waiting-time bonus wins. With bounded priorities, aging gives older steps an advantage over new arrivals. Requeueing after a step resets the age of readiness. A running call cannot be preempted. A finite experiment cannot rule out starvation under arbitrary loads.

| Profile | Slots globally / per tenant | Admissions globally / per tenant | Source |
|---|---|---|---|
| Main FIFO and DRR | 6 / 6 | 150 / no separate quota | [exp_load.py](../experiments/exp_load.py) |
| Main `drr_iso` | 6 / 3 | 150 / 100 | [exp_load.py](../experiments/exp_load.py) |
| Demo FIFO and DRR | 2 / 1 | 6 / no separate quota | [FIFO](../configs/demo_fifo.json), [DRR](../configs/demo_overload.json) |
| Demo `drr_iso` | 2 / 1 | 6 / 3 | [DRR with a quota](../configs/demo_overload_iso.json) |

The [scheduler](../src/agentrt/scheduler.py) refreshes a persisted tenant weight from the active profile before granting future credit. The existing deficit remains. Deploy matching profiles to all workers sharing a database.

FIFO and DRR use the same arrival traces and limits. In the main study, `drr_iso` changes two quotas at once. Slots can remain idle when a busy tenant hits its cap. Rejection occurs at admission. Expiry affects jobs already accepted. The results list successful jobs, rejections and expirations separately.

## Operational limits

The design uses one host, a shared local file with WAL and one writer at a time. `synchronous=NORMAL` supports process-crash recovery. A power outage may lose recent writes. `AGENTRT_SYNC=FULL` applies to runtime database connections. The experiments exclude disk failure, replication, user authorization, long-term data retention and multi-node coordination. Docker supplies processes and volumes. Application code handles deduplication, slot reservations, timers and recovery.
