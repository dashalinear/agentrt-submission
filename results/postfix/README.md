# Follow-up simulator runs

These measurements test invariants after changes to the runtime. They are separate from the [primary sample](../verified/) used in the report and both presentations. All three snapshots ran on macOS ARM64, Python 3.12.16 and SQLite 3.55.0, using the local simulator. Each series has its own metadata. No new model requests or HTTP publisher executions are claimed here.

| Code snapshot | Evidence | What the run established |
|---|---|---|
| `df8adc4` | [Recovery](recovery_runs.csv), [events](events_summary.json), [races](events_e5_races.csv) | 70 jobs across seven recovery variants and 590 lifecycle jobs. E5 ended in 190 successes, 57 cancellations and 53 timeouts. Event order and the terminal invariant matter more than the exact outcome mix. |
| `5e405d5` | [Load](load_meta.json), [jobs](load_jobs.csv), [approval](loadappr_meta.json), [approval observations](loadappr_timeseries.csv) | Matched seeds 11–15. FIFO, DRR and ISO completed 2,109, 2,130 and 1,908 jobs respectively. The separate approval series completed 2,098. It reached 29 waits for approval, 150 admitted jobs and six active steps at their respective sampled maxima. |
| `269a2c9` | [Smoke data](smoke/), [checks](smoke/validation.txt) | Seven recovery jobs, the seven event series with 30 races, and three policy runs for seed 11. The smaller smoke tests later changes. It cannot replace a full five-seed run. |

The full failure and lifecycle experiments used separate processes. The two load experiments overlapped in wall time and shared the host. This can change observations relative to a dedicated run. The same seeds define the arrival trace and do not determine actual execution order. Each load experiment writes its own output prefix. The shared arrival files have identical content for a given seed. All durations in the load tables are in virtual seconds. Validation reads individual rows and checks outcomes, input alignment and slot limits. See [the full validation log](validation.txt).

## Reproduce

From the repository root set `PYTHONPATH` to `src`. To reproduce a historical configuration, use the code snapshot identified in the table for each command group. The examples write fresh measurements outside the retained files. Use the same fresh output directory for the two full groups if running their combined check.

```text
python -m experiments.exp_recovery --publisher local --reps 10 --out results/work/repeat
python -m experiments.exp_events --race-reps 300 --seed 7 --out results/work/repeat

python -m experiments.exp_load --seeds 11,12,13,14,15 --policies fifo,drr,drr_iso --scale 0.1 --out results/work/repeat
python -m experiments.exp_load --seeds 11,12,13,14,15 --policies drr --scale 0.1 --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --out results/work/repeat
python -m experiments.ci_check results/work/repeat --reps 10 --race-reps 300 --with-load --approval

python -m experiments.exp_recovery --publisher local --reps 1 --out results/work/short
python -m experiments.exp_events --n 15 --race-reps 30 --seed 7 --out results/work/short
python -m experiments.exp_load --seeds 11 --policies fifo,drr,drr_iso --scale 0.1 --out results/work/short
python -m experiments.ci_check results/work/short --reps 1 --race-reps 30 --with-load --smoke
```

To validate the included observations without starting new workers, run

```text
python -m experiments.ci_check results/postfix --reps 10 --race-reps 300 --with-load --approval
python -m experiments.ci_check results/postfix/smoke --reps 1 --race-reps 30 --with-load --smoke
```
