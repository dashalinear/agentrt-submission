# AgentRT · Six-minute defence demo

**Start a fresh run.** Keep the [archived output](demo_recorded_output.txt) and three screenshots ready in case the live demo fails. Tell the audience when you switch to the recording.

## Before the talk

- Open the repository root. Check that Python starts and that you can write to `results/work/`. Use the course version in [.python-version](.python-version).
- The demo uses the [CLI](src/agentrt/cli.py), separate Python processes, local SQLite files, a simulated language model and a [test publisher](src/agentrt/publisher.py). The publisher runs inside the worker process and keeps its own database. You can run the demo offline without credentials, HTTP or Docker.
- Rehearse once without pauses. Look for `PASS | stage=all` on the last line. Each run creates fresh databases and repeats all checks. A failed check exits with a nonzero status. The path after `Evidence` contains the run data, logs and worker `*.stderr` files.
- Make the terminal at least 100 characters wide and open the three PNG files locally. During the interactive run, press Enter at each of the seven prompts after explaining the result. Allow another 30 seconds for questions.
- [demo_overload.json](configs/demo_overload.json) allows six unfinished jobs, two execution slots overall and one slot per tenant. One virtual second lasts 0.1 real seconds. [demo_overload_iso.json](configs/demo_overload_iso.json) adds an admission quota of three jobs per tenant. [demo_fifo.json](configs/demo_fifo.json) changes only the scheduling policy. See [config.py](src/agentrt/config.py) for the runtime defaults.

### Bash

Rehearse with the first command. Use the second for the interactive demo.

```bash
bash demo.sh --auto
bash demo.sh
```

### Windows PowerShell

```powershell
.\demo.ps1 -Auto
.\demo.ps1
```

If local script execution is disabled, launch the shared [Python driver](demo/run.py) directly. Omit `--auto` to restore the pauses.

```powershell
py -3 -B -u .\demo\run.py --auto
```

The macOS checks covered Bash in automatic mode, a run with seven Enter presses supplied on standard input and each of the eight `--stage` commands. The [saved Bash run](demo_recorded_output.txt) took 20.23 seconds without human pauses on Python 3.9.6 and SQLite 3.51.0. That Python version differs from the course version. Neither Windows PowerShell nor Docker was available on the recording machine. That recording covers Bash only. A separate [Windows run](results/ci-276114c/windows-demo.txt) on GitHub Actions used Python 3.13.7 and SQLite 3.50.4. The eight stages ran in 22.36 s on commit `276114c`. See the [CI scope](results/ci-276114c/README.md) before citing this result.

## Run of show

The times include narration and execution. For the live demo, use one interactive run. The commands below **replay individual stages** with new data. Stages 2–4 run their prerequisites automatically. Job IDs and process IDs will change.

| Time and action | Bash | Windows PowerShell | What to point out |
|---|---|---|---|
| 0:00–0:35 · Create twice | `bash demo.sh --auto --stage create` | `.\demo.ps1 -Auto -Stage create` | Both responses have the same `job_id`. The first says `created=true`, the second `false`. Only one job exists. |
| 0:35–1:25 · Kill and restart | `bash demo.sh --auto --stage restart` | `.\demo.ps1 -Auto -Stage restart` | Two PIDs and two checkpoints. After restart the job reaches `WAITING_EVENT`. Fetch and extract each started once. No attempts remain open. |
| 1:25–2:05 · Repeat an approval | `bash demo.sh --auto --stage approval` | `.\demo.ps1 -Auto -Stage approval` | `applied -> duplicate`, one transition, one request and one publication. |
| 2:05–2:35 · Connect the logs | `bash demo.sh --auto --stage logs` | `.\demo.ps1 -Auto -Stage logs` | The same `job_id` appears in `step start`, `event applied` and `event duplicate`. |
| 2:35–3:20 · Send late approvals | `bash demo.sh --auto --stage late` | `.\demo.ps1 -Auto -Stage late` | Two `ignored_terminal` receipts, unchanged states and versions, zero publications. |
| 3:20–4:05 · Lose an ACK | `bash demo.sh --auto --stage ack` | `.\demo.ps1 -Auto -Stage ack` | `created+ack_lost -> replay`, two physical requests and one logical publication. |
| 4:05–5:00 · Compare FIFO and DRR | `bash demo.sh --auto --stage fairness` | `.\demo.ps1 -Auto -Stage fairness` | FIFO claims `heavy` and `light1` first. DRR claims `light1` and `light2`. Concurrency peaks at two overall and one per tenant. |
| 5:00–5:45 · Show rejections | `bash demo.sh --auto --stage admission` | `.\demo.ps1 -Auto -Stage admission` | DRR rejects both smaller tenants’ requests. `drr_iso` rejects three requests from `heavy`. The child CLI exits with code 2 on rejection. |
| 5:45–6:00 · Summarize | `cat demo_recorded_output.txt` for replay only | `Get-Content .\demo_recorded_output.txt` for replay only | During a live demo, show the `PASS` line from the run you just completed. |

### What to say and how to recover

**1. One logical request.** “I’m submitting the same key twice for one tenant. Compare the job IDs in the two responses. A unique SQLite index protects the combination of tenant and key. Job creation does not compare the two request bodies.” If the shell cannot find Python, check the environment. Use [screen 1](demo/screenshots/01-checkpoints.png) for replay.

**2. Recovery.** “The first worker has finished extraction. A temporary setting pauses it after it commits the step. The driver detects that checkpoint and kills the process. A new worker reads the queue, skips the completed steps and waits for approval. The waiting job holds no execution slot.” The driver uses `Popen.kill()`, which sends SIGKILL on Unix and calls TerminateProcess on Windows. It never edits the job directly. This crash occurs between steps. The [ownership tests](tests/test_ownership.py) cover loss of an active lease. If you see `missed barrier`, report the failure and rerun `restart`. Use [screen 1](demo/screenshots/01-checkpoints.png) for replay.

**3. Duplicate approval.** “The job gives me an `approval_id` for this review request. I use that ID and send the same `event_id` twice. The first delivery changes the state. The second gets a duplicate receipt. I check the transition count and the receiver’s records independently.” If you see `ignored_stale_approval`, check that the approval ID came from this run. Use [screen 1](demo/screenshots/01-checkpoints.png) for replay.

**4. Observability.** “Find the step and attempt first. Then use the same `job_id` to find both deliveries of the approval. Each log record includes the fields relevant to that operation.” If lines wrap, open `lifecycle/after.jsonl` and `lifecycle/cli.jsonl` under the current `Evidence` path. For replay, use [screen 2](demo/screenshots/02-events.png) and the [archived event log](demo/recorded/lifecycle/cli.jsonl).

**5. Late events.** “I cancel one new job and let another reach its deadline. After each terminal transition, I send the approval for that job’s earlier request. I compare the row versions as well as the final states. A remote request sent earlier could still be running.” The second deadline is 40 virtual seconds, about four real seconds. Expect a pause. If the worker misses `WAITING_EVENT`, rerun `late` on an idle machine. Use [screen 2](demo/screenshots/02-events.png) for replay.

**6. Lost reply.** “The test receiver saves the first publication and drops the reply. The worker retries with the same publication key. We see two physical requests and one stored record. An arbitrary model provider may offer no such guarantee.” The demo injects a lost acknowledgement locally with `set_faults`. On failure check `ack/retry.jsonl`. For replay, use [screen 2](demo/screenshots/02-events.png) and the [archived retry log](demo/recorded/ack/retry.jsonl).

**7. Scheduling.** “Both queues start with three long jobs from heavy, then one short job from each smaller tenant. Each tenant can run one step at a time. DRR starts with a quantum of one. The first long step costs an estimated 1.5 units and the short step costs 0.2. With this backlog, the two short jobs start first under DRR. I check concurrency by counting overlaps across all execution intervals.” See [scheduler.py](src/agentrt/scheduler.py) and [config.py](src/agentrt/config.py). If the order changes, inspect the configurations and `schedule.jsonl`. The [report](REPORT.md) covers five seeds. This stage illustrates one backlog. Use [screen 3](demo/screenshots/03-load.png) for replay.

**8. Admission control.** “I submit eight requests with no worker draining the queue. Six requests from heavy can fill the shared queue. The tenant quota accepts only three of them, leaving room for both smaller tenants. The CLI gives a rejection reason and exits with code 2. The HTTP API returns 429.” The [HTTP tests](tests/test_idempotency.py) check that response separately. If no requests get rejected, check that you ran `admission` with the demo configurations. Use [screen 3](demo/screenshots/03-load.png) for replay.

**Closing.** “We saw the worker reuse saved results, retry without publishing twice and leave terminal jobs unchanged. We also saw how getting into the queue differs from getting an execution slot. The separate load experiment measures throughput, long waits and the cost of tenant quotas.”

## Fallback plan

After 20 seconds of troubleshooting, say “I’m switching to a recording of a verified run. The rest of the results you’ll see are archived.” These static screenshots show a log viewer populated from recorded standard output. The original terminal window was not captured. On macOS, run `swift demo/capture.swift` to rebuild them using the [capture script](demo/capture.swift). The [archived logs](demo/recorded) exclude SQLite files and environment variables.

1. [Job creation, restart and approval](demo/screenshots/01-checkpoints.png)
2. [Correlated logs, late approvals and a lost ACK](demo/screenshots/02-events.png)
3. [Scheduling order and admission rejections](demo/screenshots/03-load.png)

## Optional HTTP rehearsal with Docker Compose

Build the image before the defence. You need a Compose version that supports `--wait` and optional `env_file` entries. Make sure localhost ports 8000 and 8765 are free. Use the same unused project name throughout the rehearsal. If `agentrt-exam` is already in use, replace it in every command, including shutdown. The [simulator settings](demo/simulator.env) select the simulator and give the API and worker the same JSON configuration. The explicit assignments below override any existing shell settings for this session.

Run these commands in a new Bash shell.

```bash
export LLM=sim AGENTRT_CONFIG=demo_overload.json AGENTRT_WORKER_ENV=demo/simulator.env
docker compose -p agentrt-exam --env-file demo/simulator.env up -d --build --wait
docker compose -p agentrt-exam --env-file demo/simulator.env ps
curl --fail http://127.0.0.1:8000/health
curl --fail http://127.0.0.1:8765/health
curl --fail http://127.0.0.1:8000/metrics
```

For Windows PowerShell, open a new shell and run these commands.

```powershell
$env:LLM = "sim"
$env:AGENTRT_CONFIG = "demo_overload.json"
$env:AGENTRT_WORKER_ENV = "demo/simulator.env"
docker compose -p agentrt-exam --env-file demo/simulator.env up -d --build --wait
docker compose -p agentrt-exam --env-file demo/simulator.env ps
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8765/health
Invoke-RestMethod http://127.0.0.1:8000/metrics
```

Expect two healthy services, a running worker and JSON from both health endpoints. If a port is busy or the image fails to build, use the local CLI demo. To stop the services and keep the volume, run the same command in Bash or PowerShell.

```text
docker compose -p agentrt-exam --env-file demo/simulator.env down
```
