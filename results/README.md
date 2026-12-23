# Guide to the results

| Dataset | Scope and limitations |
|---|---|
| [verified](verified/) | Current local measurements on macOS, Python 3.12.16 and SQLite 3.55.0. The simulator used real process crashes and a local client with a separate publication database. Earlier HTTP studies used a different transport. |
| [smoke](smoke/) | Independent short run with seed 11, excluded from the distribution estimates. |
| [tables/current](tables/current/) | 15 runs across five arrival traces shared by three policies. Each `SUCCEEDED` job contributes one wait. |
| [tables/current_approval](tables/current_approval/) | Separate DRR experiment with five traces and a 0.5 probability of requiring approval. |
| [real_llm](real_llm/) and [real_llm_server](real_llm_server/) | Two archived model runs. Use `summary.json` and `calls.jsonl` for ordinary jobs. Count `recovery_*_real` scenarios separately. |
| [raw](raw/), [raw_linux](raw_linux/), [figures](figures/), [final_run_log.txt](final_run_log.txt), [pytest_output.txt](pytest_output.txt) | Historical evidence for earlier code, including recovery by worker name. Earlier figures used a different job population. Machine-specific paths and localized diagnostics in historical transcripts were normalized to English. The recorded numbers were retained. |
| [tables/windows](tables/windows/), [tables/linux](tables/linux/), [tables/approval](tables/approval/) | Recalculation from archived raw files using successful jobs for waits. Class time series were reconstructed for these archives. Current runs record them directly. |
| [PR #1 CI evidence](ci-276114c/README.md) | The pinned CI run for the commit before translation. The runtime and both demo entry points are unchanged. The additional regression tests and English checks need a fresh run. |
| [historical_actions.json](historical_actions.json) | Historical GitHub Actions results for commit `43fdfc0`. |
| `work/` | Git-ignored directory for new runs and local databases. |

## Units and filters

In `groups.csv` and `by_seed.csv`, `_v` means virtual seconds. `N_wait` counts successful jobs, each contributing one `wait_total_v` value. `N_admitted` also includes jobs that expired. `ecdf.csv` lists every rank. `runs.csv` checks arrivals and peak concurrent attempts. `matched.csv` pairs identical arrivals that succeeded under both policies. A blank value at N=0 in `by_priority.csv` means there is no estimate.

`timeseries.csv` records queue length, age and occupancy for each group. `threshold_cases.csv` flags snapshots with a substantial queue and free slots, or counts near a limit. Check slot usage separately against open attempts. A call can still be closing after its job terminates, so queue lengths and open attempts can sum to a different count from the unfinished admissions.

See the [report](../REPORT.md) for commands and metric definitions. Open the [interactive charts](../charts/part3.html) in a local browser to select a dataset and seed. GitHub displays the HTML source.
