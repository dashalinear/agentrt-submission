# AgentRT · 30 questions for the oral defence

Rehearse each answer aloud for 30–60 seconds. Start with the bold statement, give an example and explain where the guarantee ends. Use the links to open the relevant code or measurements if asked. The simulator results below use the primary [macOS study](results/verified) published at `276114c`. Keep its samples separate from the archived real-model runs and later regression checks.

## Recovery and idempotency

### 1. Why don’t you promise exactly-once execution for the whole workflow?

**The test receiver records one logical publication when deliveries repeat under the same key.** The worker saves a local step result and the receiver writes to a separate database. A crash between those writes can force the worker to send the request again. Job creation uses the tenant and the client’s key to identify a repeat. Publication uses a separate key derived from the job ID. A model provider might already have finished a lost generation request, so repeating it can cost us a second charge.

[Job creation](src/agentrt/store.py) · [Receiver](src/agentrt/publisher.py) · [Idempotency tests](tests/test_idempotency.py)

### 2. What happens if a worker crashes after an external side effect but before the ACK?

**The next attempt asks the receiver to confirm the result under the original key.** Suppose the receiver has saved the report but the worker dies before saving its checkpoint. On recovery, the worker reads the stored report body and resends it with the original publication key. The receiver returns the existing publication ID. In the lost-reply demo, two physical requests produced one logical publication. A different body under that key causes a conflict. Safe retries depend on the receiver honoring that contract.

[Publication step](src/agentrt/agent.py) · [Crash scenarios](tests/test_recovery.py) · [Recorded ACK stage](demo_recorded_output.txt)

### 3. What if the worker crashes between updating the database and sending the next event?

**A successful commit leaves enough information to resume.** For internal work, the transaction saves the next step on the job row along with the current result. For an external notification, it also writes an outbox record. A crash before commit rolls these changes back together. After commit, another worker can find the ready step or the pending message. Sending happens separately, so a recipient may see a duplicate. A prolonged outage can also exhaust the automatic retry budget.

[Store transitions](src/agentrt/store.py) · [Transaction boundaries](src/agentrt/db.py) · [Relay crash test](tests/test_relay.py)

### 4. How do the transactional outbox and inbox work?

**The outbox records what we owe a recipient, and the inbox remembers incoming events.** An outgoing message ID includes the job, topic and transition version. The relay reserves a delivery, sends the message and acknowledges that specific attempt. If the reply disappears, the retry keeps the original message ID. For incoming events, the transaction records a unique `event_id` and any resulting state change together. Each delivery gets its own receipt. These mechanisms protect local changes without guaranteeing the order in which different messages cross a network.

[Database schema](src/agentrt/db.py) · [Event tests](tests/test_events.py) · [Acknowledgements and retries](tests/test_relay.py)

### 5. Why did you choose SQLite?

**SQLite makes each transaction easy to inspect in a single-host demonstration.** Under one write lock I can save the step result, check the job version, record a transition and add a notification. Unique indexes protect the keys. Triggers reject invalid changes. Write-ahead logging lets readers continue during a write. The recovery tests cover a process stopping. Concurrent writers still take turns, and a power failure with `synchronous=NORMAL` can erase recent commits even after the caller received confirmation.

[Connection settings and triggers](src/agentrt/db.py) · [State transition tests](tests/test_states.py) · [Technology choices](README.md)

### 6. Why didn’t you use PostgreSQL, Kafka or Temporal?

**Building the runtime made each mechanism visible for this assignment.** I would consider PostgreSQL for greater write concurrency or several hosts. Kafka could transport events, but we would still need a protocol to reconcile job state with external effects. Temporal could manage workflow history and some retries. External operations would still need an idempotency contract. My design is simple to run locally, and I take responsibility for timers, leases, recovery and queues. I did no comparative performance benchmark of these platforms.

[Architecture rationale](README.md) · [Worker setup](src/agentrt/runtime.py) · [Queue implementation](src/agentrt/store.py)

### 7. How does fencing work?

**Each attempt must prove it still owns the step.** The worker gets a unique lease token and a run ID when it claims work. The same transaction returns the job snapshot. A separate read after a pause could accidentally give the old worker a newer token. Heartbeats, completions and error handling check ownership, token, expiry and the open run. This prevents a stale worker from overwriting a checkpoint. The checks apply locally. They cannot recall a request that has already reached an external service.

[`claim_next`, `heartbeat` and `_active_claim`](src/agentrt/store.py) · [Ownership transfer tests](tests/test_ownership.py)

### 8. What if two workers have the same name?

**The name is a human-readable label. Each worker instance has a distinct identity.** A process that reuses a name can claim ready work immediately but has to wait for an existing lease to expire before taking over that step. Tests cover names containing characters with special meaning in SQL `LIKE` patterns. Another test starts two processes with the same label against a shared database. The cost of this protection shows up after an actual crash, when the lease adds to recovery time.

[Duplicate worker names](tests/test_ownership.py) · [Two processes](tests/test_admission.py) · [Recovery logic](src/agentrt/store.py)

### 9. Why can a lease allow a second LLM call?

**The lease determines who may save a result locally.** A worker might send a request to the model, pause and miss its lease renewals. Another worker can then repeat the unfinished step after the lease expires. If the first worker recovers, fencing protects the checkpoint, but the provider could have processed both requests. I limit attempts, reuse completed results and track calls with missing replies separately. Preventing a second charge requires cooperation from the provider.

[Lease renewals](src/agentrt/worker.py) · [Call ledger](src/agentrt/ledger.py) · [S2 model interruption](experiments/exp_recovery.py)

## Events and cancellation

### 10. How do you handle late events?

**A late approval leaves a receipt and keeps a finished job closed.** A repeated `event_id` gets `duplicate`. For a new event the runtime checks whether the job is terminal. An approval also needs the waiting state and the current `approval_id`. This protects a revised draft from an old response. The demo sends approvals after cancellation and after timeout, then compares the row versions. The runtime also records an approval that arrives too early. It never saves that event for automatic application later.

[`submit_event` and `_apply_event`](src/agentrt/store.py) · [Duplicates and late arrivals](tests/test_events.py) · [Recorded LATE stage](demo_recorded_output.txt)

### 11. How do you resolve races between cancellation, the deadline, approval and step completion?

**The first valid transaction to commit a terminal transition wins.** SQLite serializes writers. Approval and step completion check the time inside the transaction. An expired attempt cannot save a successful result. Direct cancellation can still record `CANCELLED` after the deadline if the timer has yet to act. Approval before the deadline merely returns the job to the queue, where cancellation is still possible. I check the validity of each outcome. The order of concurrent requests and the proportions of outcomes can vary between runs.

[`cancel`, `complete_step` and `fire_due_timers`](src/agentrt/store.py) · [Race tests](tests/test_races.py) · [Errors at the deadline](tests/test_ownership.py)

### 12. Can you cancel an HTTP request or an LLM generation that has already started?

**I can stop local work, but the remote operation may continue.** Once cancellation commits, the scheduler stops issuing steps for that job. The worker rechecks ownership and deadline before publishing. Cancellation can still race with the send. Closing the connection still leaves the provider free to finish the generation. For publication, a withdrawal tells the receiver to remember the blocked key, so a late POST after DELETE cannot create an active publication. That compensation depends on delivery and cannot refund model work already performed.

[Worker cancellation](src/agentrt/worker.py) · [Before and after the send](tests/test_defense_regressions.py) · [Cancellation tests](tests/test_cancel.py) · [Both POST and DELETE orderings](tests/test_relay.py)

### 13. How does automatic recovery work?

**Recovery starts from the progress that actually committed.** A queued job already identifies its next step. For a crash during a step, a background check closes the lost attempt after its lease expires and checks the deadline and remaining attempts. A job awaiting approval keeps its request ID and timer across a restart. No operator needs to edit the job by hand. Recovery time depends on the lease, polling frequency and queue. I measure process startup separately from the delay after the new worker becomes ready.

[S1 and S2](experiments/exp_recovery.py) · [Timers after restart](tests/test_timers_and_slots.py) · [E6 restart experiment](experiments/exp_events.py)

### 14. How do you handle an LLM call with an unknown outcome?

**Without a reply, both the outcome and the exact usage remain uncertain.** The experiment records a call before sending it to the provider. If the process dies before it logs completion, I flag that attempt separately. A step without a checkpoint may run again within its retry budget. The report separates recorded tokens from estimates for interrupted calls. I check reported usage before advancing and require explicit input and output prices for cost estimates. A rough prompt estimate cannot establish a strict upper bound on the bill.

[Call ledger](src/agentrt/ledger.py) · [Token estimate](src/agentrt/llm.py) · [Pricing checks](tests/test_experiment_boundaries.py) · [Recovery calculations](experiments/exp_recovery.py)

### 15. How does the dead-letter queue work?

**The outbox marks a dead letter and stops offering it for automatic delivery.** Its record keeps the message ID, topic, attempt count and last error. I can inspect these with the `dlq` command even after restart. Once I fix the underlying problem, I can reopen that specific message with its original deduplication key. Repeating the command on an already reopened message fails. Other messages can still move through the relay. The dead-letter queue needs monitoring because marking a failure does nothing to correct its cause.

[`dead_letters` and `retry_dead_letter`](src/agentrt/store.py) · [CLI](src/agentrt/cli.py) · [Targeted replay test](tests/test_relay.py)

### 16. What happens when the outbox exhausts its retries?

**Each message has a delivery budget separate from the step budget.** The default is eight attempts. The relay reserves each send before doing any I/O, so a relay crash consumes an attempt. A fresh delivery ID prevents an old acknowledgement from closing a newer attempt. Once retries run out, the message goes to the DLQ and the job keeps its committed state. A lost final acknowledgement can hide a successful delivery. If a withdrawal never arrives, the publication can remain active until an operator intervenes.

[Limits](src/agentrt/config.py) · [Claims and acknowledgements](src/agentrt/store.py) · [Stale ACK and retry exhaustion tests](tests/test_relay.py)

## Scheduling and interpreting the results

### 17. How do you prevent starvation?

**I handle fairness across tenants separately from ordering within a tenant’s queue.** With deficit round robin, each eligible tenant earns credit according to its weight. An expensive step can accumulate enough credit over several rounds. Within a queue, waiting raises a ready step’s effective priority. With bounded priorities, older requests gain an advantage over new arrivals. Each new step starts aging again. A long experiment may reveal starvation, but a finite trace with deadlines cannot prove that every possible arrival pattern gives every job a turn.

[`DrrPolicy`](src/agentrt/scheduler.py) · [Older low-priority step test](tests/test_scheduling.py) · [Group maxima](results/tables/current/groups.csv)

### 18. How does DRR differ from FIFO?

**FIFO chooses the eligible step that has been ready longest. DRR shares estimated work across tenants.** Each tenant earns a weighted quantum of credit. When the balance covers a step, the scheduler deducts its cost and stores the remaining credit and rotation position in SQLite. Equal job counts can represent different amounts of work, so I also compare shares of busy time. The demo shows different first claims for the same backlog. DRR relies on estimates, and a real model call can take longer or shorter than expected.

[Both policies](src/agentrt/scheduler.py) · [Scheduling order tests](tests/test_scheduling.py) · [Recorded FAIRNESS stage](demo_recorded_output.txt)

### 19. Why can p95 be unreliable with a small sample?

**A few observations can determine the tail of a small sample.** With 17 successful jobs, linear interpolation places p95 between the two largest waits. One unusually long delay can move it substantially. I sum all ready-to-start intervals for each successful job, grouping by policy, tenant and class. Extra attempts do not increase the number of observations. I show the median, maximum, sample size and variation across seeds alongside p95. This small sample gives a poor basis for predicting future extreme waits.

[`percentile` and `waiting`](experiments/part3_audit.py) · [Group sizes and percentiles](results/tables/current/by_seed.csv)

### 20. What does the bootstrap interval tell you?

**It shows how sensitive the estimate is to the mix of observed arrival traces.** Jobs in one run share a queue, so I resample entire traces with replacement. With five seeds, I can enumerate all 3,125 ordered samples. For each sample I recompute the quantile, then take percentiles of those estimates. When comparing policies I use the same sampled indices for both, preserving the shared input. The original evidence still consists of only five traces. The interval is approximate and depends on the workload model.

[`boot` and `interval`](experiments/part3_audit.py) · [Primary group intervals](results/tables/current/groups.csv) · [Paired comparisons](results/tables/current/matched.csv)

### 21. Why might fairness reduce throughput?

**A hard tenant limit can leave slots idle when other tenants have no work.** In the five-seed simulator study, FIFO completed 0.870 jobs per virtual second and DRR completed 0.882. Adding hard quotas in `drr_iso` reduced the rate to 0.785. A busy tenant that hits its cap cannot use spare slots while its neighbors are quiet. The mix of long and short jobs also affects the completion count. I check utilization, expirations and work shares separately. One set of traces cannot establish a universal cost of fairness.

[Primary policy summary](results/tables/current/policies.csv) · [Policy settings](experiments/exp_load.py)

### 22. Why can a long step delay a short job?

**The scheduler can assign another step only when an eligible slot becomes available.** If long calls occupy all the slots, a short job’s priority cannot interrupt them. Even when it gets a slot, it completes one step and has to compete again. That explains how a job with little actual computation can wait a long time. I add the ready intervals across the job and measure execution separately. Splitting long work into smaller steps shortens each uninterrupted stretch but adds claims and checkpoint transactions.

[Dispatch loop](src/agentrt/worker.py) · [`wait_total_v` calculation](experiments/exp_load.py) · [Primary step durations](results/verified/load_step_runs.csv)

### 23. Why should waiting for approval release an execution slot?

**Another job can use the slot while a reviewer reads the draft.** Entering `WAITING_EVENT` saves the approval ID and job state, then closes the current attempt. Only open attempts count toward execution limits. A valid approval puts the job back in the queue. The waiting job keeps its place in the admission budget so that returning approvals cannot push the queue over its limit. This reservation caps the number of outstanding reviews. A long wait can also cause the system to reject new requests.

[One-slot test](tests/test_timers_and_slots.py) · [Admission during review](tests/test_admission.py) · [Recorded RESTART stage](demo_recorded_output.txt)

### 24. What is admission control?

**Admission control decides whether the system can take responsibility for another job.** Creation first checks for a repeat of an existing key. For a new request, the transaction counts unfinished admitted jobs and checks both the global limit and any tenant quota. If a limit is reached, it records the rejection reason without creating a job. The CLI reports `REJECTED` and exits with code 2. The HTTP API returns 429 with `Retry-After`. The client must still choose when and how often to try again.

[`create_job` checks](src/agentrt/store.py) · [HTTP response](src/agentrt/api.py) · [Rejection tests](tests/test_idempotency.py)

### 25. How do you isolate tenants?

**Separate quotas limit how many jobs a tenant can admit and how many steps it can run concurrently.** DRR chooses among jobs already admitted. With only a shared admission limit, one tenant can fill the queue before others arrive. In the primary study, DRR rejected 20 requests from light1 and 19 from light2. Under `drr_iso` neither tenant saw a rejection in those runs. The quotas cost some throughput. They also leave a separate requirement to authenticate the client supplying `tenant_id`.

[Primary rejection counts](results/tables/current/policies.csv) · [Two processes and quotas](tests/test_admission.py) · [Recorded ADMISSION stage](demo_recorded_output.txt)

### 26. How do you measure the time it takes cancellation to stop work?

**Experiment E7 measures how long it takes to close a local step after cancellation.** I wait until the job has no open attempts. For a job cancelled while `RUNNING`, I subtract the job’s `finished_at` from the last step’s `ended_at` and convert seconds to milliseconds. The method assigns zero to `QUEUED` and `WAITING_EVENT` jobs because no computation was active. I group by the actual state at cancellation. Heartbeat frequency affects detection latency without setting a strict upper bound. The provider’s stopping time remains unknown.

[`e7_cancel_stop`](experiments/exp_events.py) · [Cancellation tests](tests/test_cancel.py) · [Primary measurements](results/verified/events_e7_cancel_stop.csv)

## Reproducibility, model choice and future work

### 27. How do you reproduce the experiments?

**I keep the settings, input traces, environment details and raw observations.** Part 1 injects failures at specific points. Part 2 checks transitions and invariants. Part 3 gives each policy the same arrivals for seeds 11 through 15, with steady demand, a burst and recovery. I reconcile accepted and rejected requests against total arrivals to detect missing jobs. I then recalculate the metrics from CSV files for each environment separately. Operating system timing and the outcome mix in close races can change between runs.

[Setup and commands](README.md) · [Failure scenarios](experiments/exp_recovery.py) · [Races](experiments/exp_events.py) · [Trace checks](experiments/part3_audit.py)

### 28. How does a real LLM differ from the simulator?

**The simulator gives me control over timing and failures. A real run tests the provider integration.** The archived Ollama run has six draft calls and three action decisions across three jobs. All three decisions requested approval. A separate server run recorded six draft calls for three jobs. Pooling these samples would give a misleading speed estimate for either model. Tests cover the branch that requests another tool call. Three recorded decisions tell us too little to judge the model’s decision quality.

[Ollama run](results/real_llm/summary.json) · [Server run](results/real_llm_server/summary.json) · [Action selection tests](tests/test_decide.py)

### 29. What engineering tradeoffs did you make?

**I prioritized recovery that I could verify and explicit limits on resource use.** Saving every step reduces repeated work after a crash but adds transactions. A lease lets another worker recover a step, yet a short lease risks a needless retry if a heartbeat arrives late. Quotas protect neighboring tenants at the cost of possible idle time. Even the choice to measure waits among successes changes the interpretation. I report rejections and expirations too, and compare the same arrivals that succeeded under both policies. That selection still excludes failures.

[State transitions](src/agentrt/store.py) · [Settings](src/agentrt/config.py) · [Shared successes](results/tables/current/matched.csv)

### 30. What would need to change for production deployment?

**I would start by defining the failures to tolerate, recovery requirements and measurable service targets.** We need tested backups and restores, tenant authorization, input limits, secure key storage and provider spending controls. I would monitor queue age, expired leases, stalled approvals and dead letters, and assign responsibility for replaying failed deliveries. For multiple hosts, I would review storage and worker coordination, then test network failures, power loss and sustained load. The Compose and Kubernetes files alone cannot demonstrate readiness for those conditions.

[SQLite schema](src/agentrt/db.py) · [API boundaries](src/agentrt/api.py) · [Compose](docker-compose.yml) · [Kubernetes manifest](k8s/agentrt.yaml)
