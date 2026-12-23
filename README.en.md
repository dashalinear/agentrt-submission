# AgentRT · quick reference

[Full guide](README.md) · [Report](REPORT.md) · [PDF](REPORT.pdf) · [Architecture and state diagram](docs/architecture.md) · [Demo guide](demo_script.md) · [Limitations](FIXES_AND_LIMITATIONS.md)

An agent retrieves documents, extracts facts, drafts a report and decides whether to fetch more documents, ask for approval or finish. It saves the report and registers a publication with a test service. The harness manages recovery, event delivery and overload. The experiments measure runtime behaviour with a simulator. Real model runs have their own dataset.

## Getting started

Run from the repository root. Check that the interpreter is [Python 3.13.7](.python-version), the version used by the [Dockerfile](Dockerfile) and the [workflow](.github/workflows/ci.yml). Install the [runtime and test dependencies](requirements.txt) and [report dependencies](requirements-report.txt) in a virtual environment. The local demo needs only the Python standard library.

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

Omit `--auto` or `-Auto` to pause between demonstrations. The [driver](demo/run.py) starts CLI processes with isolated databases, kills its own worker, checks recovery, delivers duplicate and late events, simulates a lost ACK, and compares FIFO, DRR and admission quotas. It uses dedicated [configuration files](configs). The [saved transcript](demo_recorded_output.txt) is a fallback recording of a Bash run.

For a separate container deployment, start [Compose](docker-compose.yml) with the simulator profile and inspect health checks.

```text
docker compose -p agentrt-exam --env-file demo/simulator.env up -d --build --wait
docker compose -p agentrt-exam --env-file demo/simulator.env ps
```

Open `http://127.0.0.1:8000/docs`. Stop with `docker compose -p agentrt-exam --env-file demo/simulator.env down` to preserve volumes. The [Kubernetes example](k8s/agentrt.yaml) assumes a single node with a shared local volume for API and worker. The local CLI demo runs independently of these containers.

## Design and guarantees

The custom Python runtime makes each failure boundary directly observable. SQLite WAL supplies transactions, triggers and unique constraints on one machine. A single writer simplifies atomic admission and slot accounting but limits throughput. The default `synchronous=NORMAL` setting can lose recent changes after power loss. Docker supplies process and volume isolation.

- [Store](src/agentrt/store.py) persists job_id, tenant_id, creation time, priority, deadline, limits, next step and results. A creation key is unique within its tenant. Reusing the key returns the existing job even if the body changes.
- A [worker](src/agentrt/worker.py) claims a QUEUED job, executes one RUNNING step and yields. A successful intermediate step checkpoints its result and schedules the next step. WAITING_EVENT retains admission capacity while freeing the execution slot. Approval or an allowed revision returns the job to QUEUED. [Terminal states](src/agentrt/states.py) are SUCCEEDED, FAILED, CANCELLED and TIMED_OUT.
- A lost attempt becomes recoverable after lease expiry. A reused worker name confers no ownership. The lease token, process incarnation, current attempt and expiry guard writes. The [defaults](src/agentrt/config.py) include a 3 s lease, 0.25 s heartbeat, 30 s step timeout, up to 4 attempts, jittered exponential backoff capped at 8 s, 30 steps and a 600 s deadline.
- The next step is in the same database transaction as its checkpoint. The runtime also writes any required outbox entry in the transaction. A relay sends it after commit. After 8 delivery attempts by default, a failed message goes to the DLQ. Inspect with `python -m agentrt.cli dlq --db results/work/manual/state.db`. Add `--retry MESSAGE_ID` after resolving the cause.
- LLM and tool calls can repeat when their outcome is unknown. The [publisher](src/agentrt/publisher.py) deduplicates the same body under `<job_id>:publish` while its database is retained. The demo observes two requests and one logical publication after ACK loss. Compensation for a failed job that started publication may itself require retries.

Additional limits include up to 3 extra document fetches, 1 draft revision and a budget of 20,000 tokens. The runtime accounts for an overrun and fails the job before the next checkpoint. A lost response can leave the actual provider charge unknown.

## Manual lifecycle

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

Cancel an unfinished job with `python -m agentrt.cli cancel --db results/work/manual/state.db JOB_ID`. The [logs and receipts](demo_recorded_output.txt) link steps, attempts and events by job ID.

Run `python -m agentrt.cli serve --db results/work/manual/state.db --port 8000` to expose the [HTTP API](src/agentrt/api.py). Routes include `POST /jobs` with `Idempotency-Key` and body `{"tenant_id":"student"}`, `GET /jobs/{job_id}`, `POST /jobs/{job_id}/cancel`, `GET /health` and `GET /metrics`. For `POST /jobs/{job_id}/events` the job ID comes from the path. Send this body with the current approval ID.

```json
{
  "event_id": "event-1",
  "type": "approval",
  "payload": {"approval_id": "APPROVAL_ID", "decision": "approve", "comment": "Reviewed"}
}
```

To reject, set `decision` to `reject`. A cancel event uses `type=cancel` and an empty payload. The 202 response includes `outcome`. A repeated `event_id` is a global duplicate. The inbox records stale approvals, inappropriate states and late events without replaying them later.

The first committed terminal transition wins. Valid approval and step completion check the deadline. Cancellation can still win after wall-clock expiry before the timer commits. Approval only queues further work. Cancellation prevents new claims, and late results cannot change the terminal state. An external provider may continue processing after local cancellation. See [race tests](tests/test_races.py) and [ownership tests](tests/test_ownership.py).

## Reproducibility

Use `bash scripts/run_all_experiments.sh` or `.\scripts\run_all_experiments.ps1` to run pytest, recovery with an HTTP receiver, event tests and load experiments in a fresh directory. To reproduce the [versioned macOS measurements](results/verified) with a local receiver, use the commands below with a new output directory. Their [environment](results/verified/recovery_meta.json) used Python 3.12.16. Wall-clock timings and race proportions vary.

```text
python -m experiments.exp_recovery --publisher local --reps 10 --out results/work/recheck
python -m experiments.exp_events --race-reps 300 --seed 7 --out results/work/recheck
python -m experiments.exp_load --seeds 11,12,13,14,15 --policies fifo,drr,drr_iso --scale 0.1 --out results/work/recheck
python -m experiments.exp_load --seeds 11,12,13,14,15 --policies drr --scale 0.1 --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --out results/work/recheck
python -m experiments.ci_check results/work/recheck --with-load --approval --reps 10 --race-reps 300
```

- [Recovery](results/verified/recovery_runs.csv) includes a baseline, crashes between steps and during a call, ACK loss and exhausted retries. [Call records](results/verified/recovery_calls.jsonl) distinguish recomputation from publication.
- [E1–E7](results/verified/events_summary.json) cover approval, timeout, duplicate and late events, races, restart during waiting and local stop time.
- [Load](results/verified/load_meta.json) uses heavy, light1 and light2, short and long jobs, steady load, a burst and recovery. Seeds 11–15 use the same arrivals across policies. Durations use virtual seconds at scale 0.1. Approval load is a separate experiment.

[The scheduler](src/agentrt/scheduler.py) compares earliest-ready FIFO with DRR, which grants tenant credits, charges estimated step time and ages priorities within tenants. Running steps cannot be preempted. Aging mitigates starvation under bounded priorities. A finite trace gives no general starvation guarantee. Runtime defaults are 4 global slots, 2 per tenant and 1000 unfinished admissions. Saturation returns HTTP 429 or CLI exit 2. Load experiments use 6 slots and a shared budget of 150. The isolated variant also caps each tenant at 3 slots and 100 admissions.

[Group results](results/tables/current/groups.csv) pair each p95 with its own N_wait using one total wait per successful job, broken down by policy, tenant and class. Admitted jobs have a separate count. See [seed variation](results/tables/current/by_seed.csv), [distributions](results/tables/current/ecdf.csv), [matched jobs](results/tables/current/matched.csv) and [queue and slot samples](results/tables/current/timeseries.csv). Small groups have unstable tails. Bootstrap intervals over five seeds are exploratory. [Policy totals](results/tables/current/policies.csv) show more completions and more expirations under DRR than FIFO. Isolation removed light-user rejections in this run while reducing throughput.

Rebuild the report and tables from versioned measurements. Scratch runs do not replace them.

```text
python -m experiments.ci_check results/verified --with-load --approval --reps 10 --race-reps 300
python -m experiments.part3_audit
python -m experiments.make_report
```

The [offline subset](results/verified/offline_tests.txt) passed 51 checks on Python 3.12.16 using `python scripts/test_offline.py`. [Windows data](results/raw), [Linux data](results/raw_linux) and [previous test output](results/pytest_output.txt) predate the fixes. Check the full pinned pytest suite, Bash demo, Windows PowerShell demo and one-seed load smoke against the relevant SHA in GitHub Actions.

For an isolated Linux container run, use `bash scripts/run_linux.sh` or `.\scripts\run_linux.ps1`. In a Git checkout, `python scripts/make_submission.py` exports the committed HEAD to `submission.zip`. Uncommitted changes are excluded.

### Evidence by revision

The report and presentation use the primary simulator observations in [results/verified](results/verified), first published in `276114c`. The [results guide](results/README.md) keeps the later regression checks in `results/postfix/` separate. Repeat runs can establish that a job resumes and a publication stays unique even when the observed timings and race proportions change.

See [runtime regressions](tests/test_defense_regressions.py) for the token budget, action parsing, status snapshots, changed DRR weights, heartbeat failure and cancellation before and after sending. The [demo tests](tests/test_defense_demo.py) also correlate worker identity and check late cancellation against the receiver. Run `python -m unittest discover -s tests -p "test_defense*.py" -v` for this subset.

## Real model evidence

The [local qwen3.5:4b archive](results/real_llm/summary.json) records 9 model calls across three ordinary jobs, including three decisions to request approval. The separate [qwen3.8-27b archive](results/real_llm_server/summary.json) records 6 draft calls across three jobs. [Decision tests](tests/test_decide.py) exercise the tool branch. These samples do not establish its frequency.

Fresh real-model runs require both `PRICE_PER_1K_PROMPT` and `PRICE_PER_1K_COMPLETION` for a monetary estimate. Missing rates leave cost unknown. Zero is an explicit rate. A provider can still charge for a lost response. The [experiment checks](tests/test_experiment_boundaries.py) require a complete recovery series and evidence that each requested fault occurred.

To make a new potentially billable request, configure a private `.env` from [.env.example](.env.example) and run `python -m experiments.real_llm_run --jobs 1 --decide-mode llm --skip-recovery`. Keep credentials and private endpoints out of version control.

## Oral defence

The two presentations follow the same 12 main slides and 13 reserve slides. Use the main slides for 10 minutes, run the [four-minute demo](demo_script.md) and leave one minute for transitions. The repository editions use English slides and speaker notes. Open [the offline HTML presentation](AgentRT_Defense.html) in a browser after downloading the file. Use **N** for notes, **F** for full screen and **B** for the appendix. A [dark PDF](AgentRT_Defense_HTML.pdf) and [build instructions](defence/README.md) are included. The interactive load charts are a separate analysis tool.

[Slides](presentation.pptx) · [Slide PDF](presentation.pdf) · [Notes](speaker_notes.md) · [Evidence map](slide_source_map.md) · [Build guide](defence/README.md) · [A4 summary](one_page_cheatsheet.pdf) · [Six answers](docs/answers.md) · [Acceptance audit](ACCEPTANCE_AUDIT.md)

Open the [interactive distributions](charts/part3.html) locally. Run `python scripts/check_report.py` to verify the numerical tables. The [results index](results/README.md) identifies current and archived cohorts.
