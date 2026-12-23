# AgentRT · Four-minute live demo

**Start at 10:00 and finish by 14:00.** Use one interactive run from the repository root. Press Enter at the end of each of the first seven intervals. The last minute of the 15-minute defence remains free for transitions.

## Before the talk

- Use the reviewed branch and verify `git rev-parse --short HEAD`. Confirm that the Python interpreter can write to `results/work/`. The project pins [Python 3.13.7](.python-version).
- Use a terminal at least 100 characters wide. Keep the [recorded output](demo_recorded_output.txt) and three [offline images](demo/screenshots) open. Rehearse once in automatic mode. A successful run ends in `PASS | stage=all`. Every run creates fresh databases. Keep the worker diagnostics under the printed `Evidence` path if any step fails.
- The [driver](demo/run.py) calls [agentrt.cli](src/agentrt/cli.py) for create, status, worker, event and cancel. It follows the [manual workflow](scripts/demo_manual.ps1) with a deterministic checkpoint barrier. The worker is a separate process. The model is simulated. The [test publisher](src/agentrt/publisher.py) runs in the worker with its own SQLite file. The demo needs only the Python standard library. No HTTP, Docker or model credentials are required.
- [DRR](configs/demo_overload.json) and [FIFO](configs/demo_fifo.json) use a six-job admission cap, two slots overall, one per tenant and time scale 0.1. [DRR ISO](configs/demo_overload_iso.json) adds three admissions per tenant. These are demo profiles. [Runtime defaults](src/agentrt/config.py) and [research settings](experiments/exp_load.py) differ.

### Bash on Linux or macOS

Use the first command for preflight and the second on stage.

```bash
bash demo.sh --auto
bash demo.sh
```

### Windows PowerShell

```powershell
.\demo.ps1 -Auto
.\demo.ps1
```

If the host blocks script execution, run the common driver using `py -3 -B -u .\demo\run.py` or use the recording. Keep the host policy intact.

## What was verified

The current [Bash recording](demo_recorded_output.txt) took 15.10 s without audience pauses on macOS, Python 3.12.16 and SQLite 3.55.0 at `7a246e6`. The eight individual Bash commands below and an interactive run with scripted Enter presses also passed. [Two regression tests](tests/test_defense_demo.py) verify the displayed worker and late requests against the JSON and SQLite records. The [older Windows PowerShell run](results/ci-57499ee/windows-demo.txt) took 22.50 s on `57499ee`. It predates the new terminal checks. Windows PowerShell and Docker were unavailable for this local run. Check the Windows job for the exact revision before claiming current Windows coverage.

The [paced Bash rehearsal](demo/rehearsal/README.md) sent seven timed Enter presses. The final PASS line appeared 201.43 seconds after launch. At 130 words per minute the eight quoted passages fit their windows, with an estimated finish at 13:49.12. This is a calculation based on measured output times and 351 words. No human delivery was timed.

## Run of show

Each command below starts an isolated **rehearsal** of the selected stage. Steps 2–4 run the earlier lifecycle steps automatically. On stage, stay in the single interactive run. The job, process and worker identifiers change each time.

### 1. 10:00–10:20 · Create twice

> I submit one report twice for the same tenant and key. Both responses point to the same job. The unique constraint protects the pair of tenant and key.

**Expected output**  `created=true, created=false, jobs=1`

Compare both job IDs. If Python cannot start, check the selected interpreter. Use [recording 1](demo/screenshots/01-checkpoints.png) if needed.

- Bash · `bash demo.sh --auto --stage create`
- PowerShell · `.\demo.ps1 -Auto -Stage create`

### 2. 10:20–10:55 · Kill and resume

> The first worker committed fetch and extraction results. A temporary barrier holds it between steps while the driver kills that process. The replacement reads the checkpoints and starts the draft. Notice that fetch and extraction ran once each. The job still counts toward admission while it waits for approval, but no attempt holds an execution slot.

**Expected output**  `QUEUED, WAITING_EVENT, fetch starts=1, extract starts=1, open runs=0`

Point to both PIDs, the step counts and the approval ID. If the checkpoint barrier fails, keep the error and use the recorded run. Use [recording 1](demo/screenshots/01-checkpoints.png) if needed.

- Bash · `bash demo.sh --auto --stage restart`
- PowerShell · `.\demo.ps1 -Auto -Stage restart`

### 3. 10:55–11:30 · Replay approval

> This approval belongs to a specific review request. I send the same event ID twice. The inbox accepts one transition and the publisher stores one report. Next I send a new approval and cancel the completed job. The version stays fixed and the original publication remains active.

**Expected output**  `applied -> duplicate, transitions=1, logical=1, cancel=already_terminal`

Compare the counts before and after the late requests. If the ID is stale, use the complete stage because it obtains its own approval ID. Use [recording 1](demo/screenshots/01-checkpoints.png) if needed.

- Bash · `bash demo.sh --auto --stage approval`
- PowerShell · `.\demo.ps1 -Auto -Stage approval`

### 4. 11:30–11:50 · Trace the job

> The step record identifies the replacement worker and its attempt. Look for the same job ID on both event receipts. This connects the worker and the CLI across processes.

**Expected output**  `step=draft#0.0, attempt=1, worker=after:…, event_id=approval-1`

If the line wraps, open lifecycle/after.jsonl and lifecycle/cli.jsonl under the Evidence path. Use [recording 2](demo/screenshots/02-events.png) if needed.

- Bash · `bash demo.sh --auto --stage logs`
- PowerShell · `.\demo.ps1 -Auto -Stage logs`

### 5. 11:50–12:20 · Test terminal jobs

> I cancel one waiting job and let another reach its deadline. Each then receives a new approval and a cancellation. Both versions stay unchanged. Neither job publishes anything. These are fresh event IDs, so the terminal state itself prevents the transition.

**Expected output**  `CANCELLED, TIMED_OUT, ignored_terminal, already_terminal, active publications=0`

Watch the version before and after each request pair. If timeout takes too long, check the configured time scale after the talk. Use [recording 2](demo/screenshots/02-events.png) if needed.

- Bash · `bash demo.sh --auto --stage late`
- PowerShell · `.\demo.ps1 -Auto -Stage late`

### 6. 12:20–12:50 · Lose an ACK

> The receiver stores the first request but loses the reply. The worker retries with the same publication key. We see two physical requests and one logical record. This guarantee depends on the receiver retaining that key. An interrupted model call may still run twice.

**Expected output**  `created+ack_lost -> replay, publish requests=2, logical=1`

Point to the replay and both counts. If the first response was delivered, verify fault injection on a fresh isolated database. Use [recording 2](demo/screenshots/02-events.png) if needed.

- Bash · `bash demo.sh --auto --stage ack`
- PowerShell · `.\demo.ps1 -Auto -Stage ack`

### 7. 12:50–13:20 · Compare scheduling

> Three long jobs arrive first. Two short jobs follow from other tenants. FIFO selects the earliest eligible steps. DRR gives both light tenants a turn first here. Both stay within the same two global slots and one slot per tenant. The full experiment measures tail latency.

**Expected output**  `fifo first two claims=heavy,light1 / drr first two claims=light1,light2 / peak global=2 tenant=1`

Point to the first claims and both peaks. If the order differs, keep the logs. Five jobs only illustrate this backlog. Use [recording 3](demo/screenshots/03-load.png) if needed.

- Bash · `bash demo.sh --auto --stage fairness`
- PowerShell · `.\demo.ps1 -Auto -Stage fairness`

### 8. 13:20–14:00 · Reject excess work

> Now I submit eight new jobs without a worker draining the queue. Six from the heavy tenant fill the shared queue, so both light requests fail. With the isolation policy, heavy gets three places and both light requests enter. Admission controls who gets in. Scheduling controls who runs next. The final PASS line confirms this run checked all eight stages.

**Expected output**  `queue_full, CLI exit=2, tenant_queue_full, light1=accepted, light2=accepted`

Show both rejection reasons and the final PASS line. If no rejection appears, check that the demo used queue size six and no worker drained it. Use [recording 3](demo/screenshots/03-load.png) if needed.

- Bash · `bash demo.sh --auto --stage admission`
- PowerShell · `.\demo.ps1 -Auto -Stage admission`

## Fallback plan

After ten seconds of trouble, stop troubleshooting on stage. Say “I’m switching to a recording of an earlier Bash run. The remaining output is a replay.” Show the corresponding [archived transcript](demo_recorded_output.txt) using `cat demo_recorded_output.txt` in Bash or `Get-Content .\demo_recorded_output.txt` in PowerShell. For a live failure, leave the original output and `*.stderr` files intact. Skip the scheduling order example if you are behind and move to the admission recording. Do not describe the recording's PASS line as a live result.

The images show a log viewer populated from the recorded stdout. Rebuild them on macOS with `swift demo/capture.swift`. The [JSON records](demo/recorded) come from that same run. [Earlier logs](demo/history/57499ee) predate the terminal checks and remain historical.

1. [Job creation, restart and approval](demo/screenshots/01-checkpoints.png)
2. [Worker logs, late requests and a lost ACK](demo/screenshots/02-events.png)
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
