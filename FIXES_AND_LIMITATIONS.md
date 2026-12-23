# AgentRT · fixes and remaining limitations

Items 1–9 cover the original revision requests. Items 10–16 group additional findings from the audit of `43fdfc0`. The numbering reflects this review, as the original material did not supply a verbatim list of 16 findings.

## Reading the evidence

- `results/raw/` and `results/raw_linux/` hold earlier Windows and Linux measurements. Use them to check formulas and earlier conclusions. They predate the runtime changes.
- `results/verified/` contains the primary simulator study published at `276114c` on macOS, Python 3.12.16 and SQLite 3.55.0. Part 1 killed real processes. With `--publisher local`, the test receiver opened its own SQLite database inside the worker process. An exception after persistence simulated a lost ACK. Earlier HTTP experiments exercised a network 503 response.
- The [offline subset](results/verified/offline_tests.txt) passed 51 checks using the standard library. The local run excluded the full pytest suite. The historical pytest output and successful GitHub Actions run belong to another revision. Check the workflow for the new commit separately. The sections below identify tests that require additional dependencies.

### Follow-up checks

The 16 sections below cover the initial issues. This table records subsequent findings. The [results guide](results/README.md) distinguishes the original study from the later `results/postfix/` checks. A successful test of one interleaving does not cover every network failure.

| Commit | Implementation and regression | Remaining boundary |
|---|---|---|
| `b0ce695` | [Evidence checker](experiments/ci_check.py) and [negative tests](tests/test_submission.py) reject altered event quantiles, the wrong population, a missing age column and a truncated series. | A complete file can still be interpreted incorrectly. |
| `df8adc4` | [Publication](src/agentrt/agent.py) checks ownership and deadline after local preparation. [Tests](tests/test_defense_regressions.py) cancel before send, cancel after receiver commit, expire before send and exhaust a timed-out step. | Cancellation cannot undo an in-flight call. Compensation can require retries. |
| `5e405d5`, `269a2c9` | [Decision](src/agentrt/agent.py) accepts one action label and includes the system message in token estimates. [Model client](src/agentrt/llm.py) distinguishes missing usage from zero. [Store](src/agentrt/store.py) records overruns and fails before applying the result. [Boundary tests](tests/test_defense_regressions.py) cover exact limits, overshoot and malformed replies. | An external provider may already have incurred costs. Missing usage is an estimate. |
| `b45db3f` | [HTTP status](src/agentrt/api.py) reads one transaction snapshot. [DRR](src/agentrt/scheduler.py) refreshes weights for future credits. [Tests](tests/test_defense_regressions.py) interleave cancellation and change profiles on restart. | Reads can become stale after return. Workers must share settings. |
| `50f170f`, `9de3ab3` | [Configuration](src/agentrt/config.py) validates limits before registration. [Worker](src/agentrt/worker.py) stops on a failed heartbeat task. [Tests](tests/test_defense_regressions.py) check validation and subsequent recovery. | Recovery may wait for lease expiry. Validation provides no authentication. |
| `7a246e6` | [Real-model runner](experiments/real_llm_run.py) verifies the requested recovery cases. [Tests](tests/test_experiment_boundaries.py) omit a fault or a price. | Both explicit per-thousand-token rates are required for new cost estimates. Historical rates and provider bills remain unverified. |
| `db28733` | [Report generator](experiments/make_report.py) derives E7 state counts and separates the arrival cohort from the expiry window. [Regression](tests/test_report_scope.py) checks both. | The original observations stay fixed. Actual outcomes vary on rerun. |
| `ab3fd47`, `b57d05c`, `58556c3` | [Demo driver](demo/run.py) exposes the worker and tests late cancellation after three terminal outcomes. [Tests](tests/test_defense_demo.py), [fallback](demo_recorded_output.txt) and [pacing evidence](demo/rehearsal/README.md) document separate checks. | Automated Enter presses do not measure a human speaker. The earlier Windows run predates these checks. |

## 1. E5 cancellation window

**Change.** The description in `experiments/make_report.py` now matches `experiments/exp_events.py`. The planned cancellation time is the deadline plus a uniform offset from −50 to +50 ms. The previous report said ±60 ms.

**Evidence.** `results/verified/events_e5_races.csv` records the offsets and actual dispatch times for 300 request pairs with seed 7. `experiments/ci_check.py` checks the scheduling rule for every job.

**Limit.** Threads and transactions may start late. The inputs and invariant checks are reproducible. Outcome proportions depend on execution timing.

## 2. Reconciling real-model call counts

**Change.** The report separates the two sources. The ordinary Ollama qwen3.5:4b series recorded 3 jobs and 9 model calls, including 3 decisions. The qwen3.8-27b server series recorded 3 jobs and 6 draft calls. Crash experiments are counted separately.

**Evidence.** The summaries in `summary.json` agree with `calls.jsonl` in [real_llm](results/real_llm/) and [real_llm_server](results/real_llm_server/). `experiments/real_llm_run.py` starts in an empty directory, hides the endpoint and excludes free-form model responses from new exports.

**Limit.** The runs used different conditions. The server logs contain no `decide` entries, so the local decisions describe only the local model.

## 3. Small model samples and uncertain costs

**Change.** `experiments/exp_recovery.py` adds `extra_tokens_estimate` and `cost_extra_estimate_usd`. Metadata explains that the old `upper` fields are estimates. A request without a response counts as an unknown outcome.

**Evidence.** All three Ollama decisions selected `request_approval`. `tests/test_decide.py` and `tests/test_smoke.py` exercise `call_tool`. In `results/verified/recovery_runs.csv`, S2a and S2b each have 10 calls with unknown outcomes and 10 retries.

**Limit.** A new real-model series requires access to a provider. Three jobs cannot establish branch frequencies or actual charges. Estimated request length gives no guaranteed upper bound. The runtime budget can miss charges for a response that was lost.

## 4. Live demo and Compose configuration

**Change.** `demo.sh` and `demo.ps1` start `demo/run.py` with dedicated files from `configs/`. The overload demo allows 6 unfinished admissions, 2 global slots and 1 slot per tenant. The isolation variant also caps admissions at 3 per tenant. In `docker-compose.yml`, the API and worker read the same configuration. Both the API and publisher have readiness checks.

**Evidence.** The [Bash recording](demo_recorded_output.txt) shows job creation, a worker crash, duplicate and late events, ACK loss and overload. The [demo guide](demo_script.md) distinguishes the live run from the [backup screenshots](demo/screenshots/).

**Limit.** The local demo ran in Bash on macOS. The workflow includes a Windows PowerShell job. The [Windows run](results/ci-57499ee/windows-demo.txt) on `57499ee` passed with Python 3.13.7. Docker Compose and Kubernetes still need separate runs. Automated timings exclude narration.

## 5. Python versions and reproducible installation

**Change.** `.python-version`, `Dockerfile` and both jobs in `.github/workflows/ci.yml` pin Python 3.13.7. `requirements-report.txt` holds report dependencies. `requirements.txt` holds the main set.

**Evidence.** The version declarations agree. The workflow specifies dependency installation, pytest, experiments and the report build. Run `python scripts/test_offline.py` to exercise the dependency-free subset on an available interpreter.

**Limit.** Python 3.13.7 was unavailable locally. Network access prevented installing dependencies with pip. The earlier log showing `65 passed` applies only to its original revision. The pinned pytest step in [CI for `57499ee`](results/ci-57499ee/README.md) also passed.

## 6. Small groups and tail estimates

**Change.** `experiments/report_data.py` and `experiments/part3_audit.py` retain the successful job count for each group. Part 3 also provides empirical distributions, variation across seeds and bootstrap intervals.

**Evidence.** `tests/test_analysis.py` independently recomputes quantiles and checks paired resampling. In [E7](results/verified/events_e7_cancel_stop.csv), the observed groups were QUEUED 14, RUNNING 16 and WAITING_EVENT 15. For RUNNING, the median was 47.545 ms and the exploratory p95 was 94.945 ms (N=16). One job scheduled for cancellation in the queue had already started running.

**Limit.** Part 1 has 10 jobs per variant and E6 has 5 per case. Part 3 uses five independent arrival traces. Enumerating all 3,125 whole-seed bootstrap samples leaves the number of independent traces at five. Use medians and ranges for small groups. Stable tail estimates need more runs.

## 7. CI scope and accelerated load

**Change.** The workflow defines a Part 3 smoke test for seed 11 across FIFO, DRR and DRR ISO. `experiments/exp_load.py` supplies a stable arrival key for jitter. In the new experiment, `src/agentrt/agent.py` and `src/agentrt/llm.py` use this key independently of the random `job_id`.

**Evidence.** `python -m experiments.ci_check PATH --load-only --smoke` checks actual inputs, including rejections, and peak overlapping attempts. The separate [smoke run](results/smoke/) used 607 arrivals per policy. The main experiment uses seeds 11–15.

**Limit.** One seed tests execution and invariants only. At scale 0.1 a virtual second takes 100 ms, while operating system and SQLite delays remain unscaled. Production latency requires fresh measurements.

## 8. Checkpoints, repeated calls and publication

**Change.** `REPORT.md` and `README.md` distinguish a local checkpoint, an external request and a logical publication. The test receiver checks `<job_id>:publish` on retries. LLM and tool calls can repeat.

**Evidence.** See `tests/test_recovery.py` and `results/verified/recovery_runs.csv`. In each of S3a and S3b, 20 requests produced 10 logical publications and zero duplicates. S1 showed no repeat of completed steps.

**Limit.** `src/agentrt/db.py` uses SQLite WAL with `synchronous=NORMAL` by default. A single host and serialized writes limit scalability. Process failures leave disk failure and power loss untested. Another receiver would need its own deduplication contract.

## 9. Light-tenant admission and return from approval

**Change.** `Store.create_job` in `src/agentrt/store.py` reserves admission capacity for every nonterminal job, including `WAITING_EVENT`. Only open attempts occupy execution slots. `drr_iso` also enforces a tenant quota.

**Evidence.** `tests/test_admission.py` covers return from approval and two processes sharing a worker label. In the earlier Windows study, standard DRR rejected 15 `light1` and 24 `light2` submissions. See `results/tables/windows/policies.csv`. Under the previous admission rule, one sample showed 146 queued and 6 running with a limit of 150. See [the archived sample](results/raw/loadappr_timeseries.csv).

**Limit.** Reserving capacity leaves less room for new arrivals. With a shared limit, DRR can still reject light tenants. Zero rejections in one study with quotas gives no general guarantee of admission.

## 10. Expired leases and reused worker names

**Change.** `src/agentrt/store.py` reads the claim snapshot in the same transaction that grants the lease. It checks token, active attempt, owner and expiry. `src/agentrt/worker.py` distinguishes worker instances by a unique startup ID. Reusing a name or including SQL `LIKE` wildcards cannot authorize an early takeover.

**Evidence.** `tests/test_ownership.py` simulates an owner change before claim returns, mismatched IDs and renewal of an expired lease. With an experimental lease of 2 s, median time from worker readiness to resumption was 2.007 s in S2a and 2.006 s in S2b.

**Limit.** A quick restart under the same name must wait for the old lease to expire. A write check in the local database cannot recall a request already sent to a provider.

## 11. Concurrent HTTP requests

**Change.** In `src/agentrt/api.py`, each request to a file-backed database uses its own connection. The `:memory:` variant locks one shared connection. Job creation uses the tenant and idempotency key together to identify duplicates.

**Evidence.** `tests/test_idempotency.py` adds `test_http_concurrent_create_cancel_and_approval_use_separate_connections`, which runs concurrent operations through FastAPI.

**Limit.** The HTTP test requires FastAPI and httpx. The local Store checks exclude routing, the thread pool and network failures. [CI for `57499ee`](results/ci-57499ee/README.md) exercised the unchanged HTTP test. The changed runtime and additional tests require a new pinned run.

## 12. Prolonged outbox failure and the DLQ

**Change.** `src/agentrt/db.py` adds delivery attempt fields and a `dead_at` marker. `store.py` and `worker.py` reserve an attempt before I/O. A stale ACK cannot change a newer attempt. Backoff and automatic attempts are bounded, with eight attempts per message by default. `src/agentrt/cli.py` supports inspecting the DLQ and replaying a single message by ID.

**Evidence.** `tests/test_relay.py` covers migration of an old database, a crash after sending, exhaustion of attempts, continued delivery of other messages and manual replay with the same key.

**Limit.** The DLQ shares the runtime database. A persistent receiver outage requires service restoration and replay. An operational deployment also needs alerts, a retention policy and access controls for manual retries.

## 13. Withdrawal before a delayed publication

**Change.** `src/agentrt/publisher.py` remembers a withdrawn key even if DELETE arrives before publication. A late POST returns 410.

**Evidence.** `tests/test_relay.py` exercises both POST and DELETE orderings across a restart. `tests/test_idempotency.py` adds an HTTP response check. The recorded E5 run left no active publication for an unsuccessful job.

**Limit.** An existing publication can remain visible between cancellation and successful compensation. If the receiver is unavailable, the withdrawal can reach the DLQ. A third-party service must support the same contract.

## 14. Commit timing, races and cancellation

**Change.** `src/agentrt/store.py` and `experiments/exp_events.py` distinguish the internal transition timestamp from the time the transaction returns. E5 waits for open attempts to close before recording a stop. E3 records the publication count at the receiver. E6 checks the original `approval_id` and deadline across restart. `events_transitions.jsonl` stores the transition history.

**Evidence.** `experiments/ci_check.py` checked 7,313 E1–E7 log entries, including creation. E3 had 50 applications, 200 duplicates and 50 publications. E1 p95 was 1.312 ms to the decision (N=100) and 2.602 ms to return after commit (N=100). `tests/test_ownership.py` checks late `fail_step` calls and budget exhaustion during recovery.

**Limit.** The first terminal transition to commit wins. Cancellation can win after the wall-clock deadline while the timer is pending. Approval and step completion check the deadline inside the transaction. Local stop time leaves the duration of remote work unknown.

## 15. Part 3 sample selection, age and fairness

**Change.** `experiments/report_data.py` and `experiments/part3_audit.py` use one total wait per successful job within each policy × tenant × class group. They count admissions, rejections and expirations separately. When a job expires in the queue, age runs to the actual queue exit. `experiments/exp_load.py` records queue length, active steps and age by class directly.

**Evidence.** `tests/test_analysis.py` checks sample selection against raw data and verifies quantiles with standard-library interpolation. In the historical Windows FIFO heavy/short group, 502 of 1,172 admitted jobs expired. Among 670 successes, p95 was 52.29 s (N=670). For matching successes under both policies, FIFO and DRR had p95 values of 25.93 s (N=540) and 44.72 s (N=540) respectively. See `results/tables/windows/groups.csv` and `matched.csv`. New results are in `results/tables/current/` and `results/tables/current_approval/`.

**Limit.** The policy affects which jobs succeed. Matching successful arrivals also excludes failures. A finite experiment cannot rule out starvation at arbitrary loads. Long nonpreemptive steps and requeueing after each step can increase waits for short jobs.

## 16. Incomplete evidence and preservation of results

**Change.** `experiments/ci_check.py` rejects empty directories, incomplete series and contradictory totals. Historical checks require explicit `--archived`. `Makefile` and `scripts/run_all_experiments.*` preserve new series separately. Displaying the final line in `scripts/run_linux.*` no longer masks a pytest error. `scripts/make_submission.py` exports Git HEAD without history or untracked files.

**Evidence.** `tests/test_ci_evidence.py` includes negative cases and both original series. The archive was checked in a temporary clone with a local `.env`. Run these checks from the repository root.

```text
python -m experiments.ci_check results/verified --reps 10 --race-reps 300
python -m experiments.ci_check results/verified --load-only --approval
python -m experiments.ci_check results/raw --archived --with-load --approval
python -m experiments.ci_check results/raw_linux --archived --with-load
```

**Limit.** The old CSVs lack E3 publication counts, original E6 IDs and row-level transition history. The historical check explicitly skips missing fields. A HEAD export omits uncommitted changes. Inspecting the archive leaves earlier Git history untouched.
