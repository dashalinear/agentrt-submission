# AgentRT · recovery for long-running agent tasks

[Quick reference](README.en.md) · [Report](REPORT.md) · [PDF](REPORT.pdf) · [Architecture and database schema](docs/architecture.md) · [Demo](demo_script.md) · [30 questions](qa_cheatsheet.md) · [Limitations](FIXES_AND_LIMITATIONS.md)

AgentRT is a course project for **Long-Running Agent Tasks and an Event-Driven Harness**. An agent retrieves documents, extracts facts and drafts a report. At `decide`, it chooses whether to fetch more documents, request approval or save the report. A test service records publication. The experiments examine what survives a process crash, how the runtime handles events and which tenants receive execution time during overload.

**Start with the simulator demo.** Compare publication requests with saved records in the log. Then use the [results by tenant and class](results/tables/current/groups.csv) to see how changes in waiting time relate to rejections and missed deadlines. Each live demo starts with a fresh database. The [recorded Bash output](demo_recorded_output.txt) is available as a fallback.

## Installation and verification

Run these commands from the repository root. Check that `python --version` reports [Python 3.13.7](.python-version) before installing the [project dependencies](requirements.txt) and [report packages](requirements-report.txt). The [Dockerfile](Dockerfile) and [CI](.github/workflows/ci.yml) pin the same patch version. The simulator demo runs with the Python standard library and needs no credentials, container or model server.

**Bash on Linux or macOS**

```bash
python3.13 -m venv .venv
source .venv/bin/activate
export PYTHONPATH=src
export PYTHONUTF8=1
python --version
python -m pip install -r requirements.txt -r requirements-report.txt
python -m pytest -v -p no:cacheprovider
bash demo.sh --auto
```

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
$env:PYTHONUTF8 = "1"
python --version
python -m pip install -r requirements.txt -r requirements-report.txt
python -m pytest -v -p no:cacheprovider
.\demo.ps1 -Auto
```

For a live presentation, run `bash demo.sh` or `.\demo.ps1` and press Enter between stages. The [demo guide](demo_script.md) lists individual commands, expected results and backup screenshots. The [driver](demo/run.py) starts CLI processes, kills its own worker, checks which steps survived and tests duplicate events, late events, a lost acknowledgement (ACK) and overload. It uses dedicated [demo configurations](configs) and working directories under `results/work`.

Run `python scripts/test_offline.py` without third-party packages. The [offline subset](results/verified/offline_tests.txt) passed 51 checks on Python 3.12.16. The earlier Linux pytest step and Windows demo passed in [CI for `57499ee`](results/ci-57499ee/README.md). Check the updated test suite separately after publication. The [workflow](.github/workflows/ci.yml) defines Linux checks for pytest, HTTP recovery, E1–E7, a seed 11 load smoke test, Bash and the report build. A separate Windows job runs PowerShell. Check the commit SHA in GitHub Actions and look for the Linux artifact `ci-results`.

Five additional [regressions](tests/test_submission.py) exercise admission with a single reservation, eight concurrent connections, the Makefile exit status and negative checks on the metric tables. Run `python -m unittest discover -s tests -p test_submission.py -v`. The [separate log](results/verified/submission_checks.txt) records these checks. The parallel connection test exercises SQLite directly. The concurrent HTTP test in [test_idempotency.py](tests/test_idempotency.py) runs under pytest.

After installing `defence/requirements.txt`, run `python scripts/check_english.py` to detect Cyrillic in the source files, rendered PDFs, PowerPoint notes and embedded spreadsheet XML. The check lists the number of images that need visual inspection.

## Why build a runtime?

Python and asyncio let us stop a worker at a specific point in a step and inspect the resulting state with SQL. SQLite in write-ahead logging (WAL) mode supplies local transactions, unique keys and triggers. The single writer simplifies atomic quota checks and lease allocation but limits throughput. A power outage may lose recent writes under `synchronous=NORMAL`.

The [API](src/agentrt/api.py) and [CLI](src/agentrt/cli.py) share a [Store](src/agentrt/store.py) implementation. The [worker](src/agentrt/worker.py) runs steps, processes timers, reclaims expired leases and delivers outbox messages. The [agent](src/agentrt/agent.py) uses rules or a model for `decide` and enforces budgets and required approval. The [publisher](src/agentrt/publisher.py) owns a separate database. See the [architecture guide](docs/architecture.md) for all transitions, transaction boundaries and delivery settings.

| Event | State change and checks |
|---|---|
| Admission | The store generates `job_id` and `created_at`, records the tenant, class, priority, deadline and limits, and creates the `QUEUED` job and timer in one transaction. Reusing the creation key within the same tenant returns the existing job. |
| Claim | `QUEUED` → `RUNNING` under a lease. An intermediate step saves its checkpoint and next action before returning the job to the scheduler. |
| Approval request | `RUNNING` → `WAITING_EVENT`. Closing the attempt frees an execution slot. The job still counts toward the admission limit. Approval or an allowed revision returns it to `QUEUED`. |
| Completion | `SUCCEEDED` follows publication, `FAILED` follows a permanent error or budget exhaustion, `CANCELLED` follows cancellation and `TIMED_OUT` follows deadline processing. A trigger protects the terminal row. |

**Delivery.** The store saves `next_step`, the state change and any required outbox notification in one transaction. The relay sends after commit and can resend after a lost ACK. The default budget is eight attempts before [dead-letter handling and manual replay](docs/architecture.md#delivery-failures-and-compensation). Model and tool calls can repeat. The receiver checks the key `<job_id>:publish` and a hash of the body. As long as its database survives, an identical retry returns the original record. Withdrawing a publication can also require retries.

**Recovery.** A replacement worker resumes from the saved step. For an open attempt it waits until the lease expires. A worker name is a label. Writes require the current process instance, token, open attempt and valid lease. An old remote request can still be running. [Defaults](src/agentrt/config.py) include a 3 s lease, a 0.25 s heartbeat, a 30 s timeout per attempt, up to 4 attempts per step and exponential backoff with jitter capped at 8 s.

### Job limits

A new job defaults to priority 0 and a 600 s deadline. Its budgets allow 30 steps, 20,000 tokens, 3 additional tool calls and 1 revision after rejection. Use `limits` in the `POST /jobs` body to override budgets. A lost model response can leave the actual token charge unknown.

The runtime checks system and user text plus the requested output before a decision call. If the returned usage pushes the job over budget, it records the overrun and fails the job before the next checkpoint. An ambiguous model reply falls back to the rule policy. See [decision logic](src/agentrt/agent.py) and [step completion](src/agentrt/store.py).

## Test the CLI and HTTP API manually

Start the worker in one terminal. Activate the same environment and set `PYTHONPATH` in each terminal.

```text
python -c "from pathlib import Path; Path('results/work/manual').mkdir(parents=True, exist_ok=True)"
python -m agentrt.cli worker --db results/work/manual/state.db --name w1 --llm sim --publisher-db results/work/manual/publisher.db --log-file results/work/manual/worker.jsonl
```

Use another terminal to issue each command. Substitute JOB_ID from create and APPROVAL_ID from status once the job reaches WAITING_EVENT. Repeat the create and event commands to inspect deduplication. Use a new key and event ID for a fresh run.

```text
python -m agentrt.cli create --db results/work/manual/state.db --tenant student --key exam-01
python -m agentrt.cli status --db results/work/manual/state.db JOB_ID
python -m agentrt.cli event --db results/work/manual/state.db JOB_ID --event-id event-1 --approval-id APPROVAL_ID --decision approve
python -m agentrt.cli status --db results/work/manual/state.db JOB_ID
```

Cancel a job before it finishes with `python -m agentrt.cli cancel --db results/work/manual/state.db JOB_ID`. Join `worker.jsonl` with event records using `job_id`, `step`, `attempt` and `event_id` where available. The [sample log](demo_recorded_output.txt) shows related entries for a single job.

Start the API with `python -m agentrt.cli serve --db results/work/manual/state.db --port 8000`. To use a separate HTTP receiver, start `python -m agentrt.cli publisher --db results/work/manual/publisher.db --port 8765`. Restart the worker with `--publisher-url http://127.0.0.1:8765` in place of `--publisher-db` and its argument. When overriding limits, pass the same `--config` to `worker`, `serve` and `create`.

| Method and path | Request and response |
|---|---|
| `POST /jobs` | Send `{"tenant_id":"student","job_class":"short","priority":0,"params":{"require_approval":true}}` with `Idempotency-Key: exam-01`. A new job returns 201, an existing key returns 200 without comparing bodies, and an admission refusal returns 429. |
| `GET /jobs/{job_id}` | Get status, completed keys in `steps_done` and transition history in one read snapshot. |
| `POST /jobs/{job_id}/events` | Deliver an event and check `outcome` in the 202 response. |
| `POST /jobs/{job_id}/cancel` | Request cancellation. |
| `GET /health`, `GET /metrics` | Check database availability through the API and read current counters. |

For an approval event, put the job ID in the URL and replace `APPROVAL_ID` in this body with the current value from the status response.

```json
{
  "event_id": "event-1",
  "type": "approval",
  "payload": {"approval_id": "APPROVAL_ID", "decision": "approve", "comment": "Reviewed"}
}
```

Use `decision=reject` to reject a draft or `type=cancel` with an empty payload to cancel. A repeated global `event_id` produces `duplicate`, an event in the wrong state produces `ignored_state`, a mismatched `approval_id` produces `ignored_stale_approval`, and a new event after termination produces `ignored_terminal`. Ignored deliveries never apply to a later approval.

**The first committed terminal transition wins.** A valid approval and step completion both check the deadline. Cancellation can win after the wall-clock deadline if the timer has yet to commit. Approval only queues further work, so cancellation is still possible. Once cancelled, the job cannot start another step or accept a late result. Stopping a local coroutine leaves the state of remote generation unknown. See the [race](tests/test_races.py) and [cancellation tests](tests/test_cancel.py).

## Containers

[Compose](docker-compose.yml) runs the API, worker and test HTTP publisher. The simulator profile selects an explicit configuration and enables readiness checks. Open `http://127.0.0.1:8000/docs` to explore the API. The local demo scripts use independent processes and databases.

```text
docker compose -p agentrt-exam --env-file demo/simulator.env up -d --build --wait
docker compose -p agentrt-exam --env-file demo/simulator.env ps
```

Stop without deleting volumes with `docker compose -p agentrt-exam --env-file demo/simulator.env down`. The [Kubernetes example](k8s/agentrt.yaml) uses a shared volume for the API and worker on one node. Build `docker build -t agentrt:local .` and make the image available to the local cluster. Run `kubectl apply -f k8s/agentrt.yaml` and `kubectl -n agentrt port-forward svc/api 8000:8000`. The older Docker demo scripts and the Kubernetes `-Fresh` option can delete data. Use them only in a dedicated environment.

## Experiments and results

The full run includes pytest and an HTTP publisher. Use `bash scripts/run_all_experiments.sh` or `.\scripts\run_all_experiments.ps1`. It prints the new directory under `results/work/full-*`. To run only the load study, use `bash scripts/exp_load.sh` or `.\scripts\exp_load.ps1`.

To repeat the study with the local receiver, run the following commands. Use a fresh output directory for each complete set. Load and event generation use fixed inputs. Timings and the order of competing transactions vary by machine.

```text
python -m experiments.exp_recovery --publisher local --reps 10 --out results/work/recheck
python -m experiments.exp_events --race-reps 300 --seed 7 --out results/work/recheck
python -m experiments.exp_load --seeds 11,12,13,14,15 --policies fifo,drr,drr_iso --scale 0.1 --out results/work/recheck
python -m experiments.exp_load --seeds 11,12,13,14,15 --policies drr --scale 0.1 --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --out results/work/recheck
python -m experiments.ci_check results/work/recheck --with-load --approval --reps 10 --race-reps 300
```

| Part | Evidence from the [macOS run](results/verified) on Python 3.12.16 |
|---|---|
| [1 · Recovery](experiments/exp_recovery.py) | [Environment and configuration](results/verified/recovery_meta.json), [measurements](results/verified/recovery_runs.csv), [calls](results/verified/recovery_calls.jsonl). The baseline and six variants cover crashes between steps and during a call, ACK loss and exhausted retries. Each uses 10 repetitions with seeds 1000–1009. |
| [2 · Lifecycle](experiments/exp_events.py) | [E1–E7 summary](results/verified/events_summary.json), [transition history](results/verified/events_transitions.jsonl). Approval, timeout, duplicate and late events, races, restart and stop latency. E5 schedules cancellation within ±50 ms of the deadline. Check the invariants across runs. Outcome proportions can vary. |
| [3 · Scheduling](experiments/exp_load.py) | [Parameters](results/verified/load_meta.json), [jobs](results/verified/load_jobs.csv), [steps](results/verified/load_step_runs.csv), [rejections](results/verified/load_rejections.csv), [queue and activity](results/verified/load_timeseries.csv). Seeds 11–15 use `time_scale=0.1`. A separate DRR series includes approvals. |

**Reading Part 3.** Each seed defines one arrival trace shared by FIFO, DRR and `drr_iso`. Three tenants (`heavy`, `light1`, `light2`) submit short and long jobs during steady load, a burst and recovery. Time is in virtual seconds. FIFO and DRR each allow 6 slots and 150 unfinished jobs. `drr_iso` also caps each tenant at 3 slots and 100 jobs. The [demo](configs/demo_overload.json) deliberately uses smaller limits. Runtime defaults are 4 slots globally, 2 per tenant and 1,000 unfinished admissions.

The [scheduler](src/agentrt/scheduler.py) implements first-in, first-out (FIFO) by selecting the earliest ready eligible step. Deficit round robin (DRR) grants tenants credits and charges estimated step time. Waiting raises priority within a tenant. A long step runs without preemption. A finite experiment cannot rule out starvation. Even a light tenant may face rejection at admission. The API returns HTTP 429 or the CLI exits with code 2 and a reason.

- [Group results](results/tables/current/groups.csv) show p50, p95, `N_wait` and the maximum for each policy × tenant × class. Each successful job contributes one total wait across its steps. `N_admitted` counts all accepted jobs.
- [Per-seed results](results/tables/current/by_seed.csv), [empirical distributions](results/tables/current/ecdf.csv), [matched successes](results/tables/current/matched.csv) and [time series](results/tables/current/timeseries.csv) help assess selection effects. Small groups have unstable tails. Bootstrap intervals over five seeds are exploratory.
- The [policy totals](results/tables/current/policies.csv) show that DRR completed 2135 jobs compared with 2108 under FIFO. Of the admitted jobs, 631 expired under DRR and 532 under FIFO. Neither light tenant saw a rejection under `drr_iso`. Throughput fell to 0.785 jobs per virtual second under ISO from 0.882 under DRR. Burst work shares measure time spent on successful steps. A job that later expires can still contribute.

A job can arrive during the burst and expire later. Among DRR heavy short jobs admitted from burst arrivals, 580 eventually expired. Only 154 expired during the burst. The other 426 expired later. The [report](REPORT.md) and [regression test](tests/test_report_scope.py) distinguish the two clocks.

**Rebuild the repository tables.** These commands use the saved measurements. Scratch runs in `results/work` leave the inputs unchanged.

```text
python -m experiments.ci_check results/verified --with-load --approval --reps 10 --race-reps 300
python -m experiments.part3_audit
python -m experiments.make_report
```

The [Windows data](results/raw), [Linux data](results/raw_linux), [historical figures](results/figures), [previous pytest output](results/pytest_output.txt) and [run log](results/final_run_log.txt) document earlier versions. They provide no test coverage for the new code.

For an isolated Linux container run, use `bash scripts/run_linux.sh` or `.\scripts\run_linux.ps1`. In a Git checkout, `python scripts/make_submission.py` exports the committed HEAD to `submission.zip`. Uncommitted changes are excluded.

### Evidence by revision

The report and presentation use the primary simulator observations in [results/verified](results/verified), first published in `276114c`. The [results guide](results/README.md) keeps the later regression checks in `results/postfix/` separate. Repeat runs can establish that a job resumes and a publication stays unique even when the observed timings and race proportions change.

See [runtime regressions](tests/test_defense_regressions.py) for the token budget, action parsing, status snapshots, changed DRR weights, heartbeat failure and cancellation before and after sending. The [demo tests](tests/test_defense_demo.py) also correlate worker identity and check late cancellation against the receiver. Run `python -m unittest discover -s tests -p "test_defense*.py" -v` for this subset.

## Real model runs

The [local qwen3.5:4b archive](results/real_llm/summary.json) records 9 model calls across three ordinary jobs, including 3 `request_approval` decisions. The separate [qwen3.8-27b server archive](results/real_llm_server/summary.json) records 6 draft calls across three jobs. [Decision tests](tests/test_decide.py) exercise `call_tool`. Three observed decisions cannot establish how often a model chooses that branch.

Fresh real-model runs require both `PRICE_PER_1K_PROMPT` and `PRICE_PER_1K_COMPLETION` for a monetary estimate. Missing rates leave cost unknown. Zero is an explicit rate. A provider can still charge for a lost response. The [experiment checks](tests/test_experiment_boundaries.py) require a complete recovery series and evidence that each requested fault occurred.

To make a new potentially billable request, configure a private `.env` using [.env.example](.env.example). Keep the file, server address and credentials private. Run `python -m experiments.real_llm_run --jobs 1 --decide-mode llm --skip-recovery` for a trial without forced crashes. See the [real-model experiment](experiments/real_llm_run.py) for recovery scenarios.

## Oral defence

The two presentations follow the same 12 main slides and 13 reserve slides. Use the main slides for 10 minutes, run the [four-minute demo](demo_script.md) and leave one minute for transitions. The repository editions use English slides and speaker notes. Open [the offline HTML presentation](AgentRT_Defense.html) in a browser after downloading the file. Use **N** for notes, **F** for full screen and **B** for the appendix. A [dark PDF](AgentRT_Defense_HTML.pdf) and [build instructions](defence/README.md) are included. The interactive load charts are a separate analysis tool.

[Slides](presentation.pptx) · [Slide PDF](presentation.pdf) · [Speaker notes](speaker_notes.md) · [Evidence map](slide_source_map.md) · [Build guide](defence/README.md)

[A4 summary](one_page_cheatsheet.pdf) · [Source](one_page_cheatsheet.md) · [Six answers](docs/answers.md) · [Interactive charts](charts/part3.html) · [Acceptance audit](ACCEPTANCE_AUDIT.md) · [Cross-checks](docs/audit/current_crosscheck.csv)

Open the HTML charts locally from the unpacked archive. Run `python scripts/check_report.py` to verify the numerical tables. The [results index](results/README.md) identifies current and archived datasets.
