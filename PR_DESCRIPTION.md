## Summary

This change fixes recovery and delivery races in the single-host AgentRT harness. It also supplies new experiments, a reproducible report and the materials for an oral defence. The original measurements remain available as historical evidence.

- Claim a step inside its write transaction. Fence stale attempts even if a worker name is reused. Keep approval waits within admission limits while releasing execution slots.
- Reserve a bounded outbox attempt before sending. Ignore stale acknowledgements, preserve message IDs on manual replay and retain withdrawal markers for a delayed publication.
- Isolate concurrent API requests. Add a health endpoint, a Compose demo profile, small overload configurations, Windows and Bash entry points and recorded fallback logs.
- Report one wait per successful job. Separate accepted populations and paired successful arrivals. Include all group sizes, seed-level metrics, queue and slot samples, empirical distributions and exploratory seed-block intervals.
- Pin Python 3.13.7 in CI and the image. Add a Linux load smoke and a Windows PowerShell demo job.

## Local verification

The simulator experiments used macOS, Python 3.12.16 and SQLite 3.55.0. The failure study used the local receiver with its own database. These are separate from the archived real-model runs.

| Check | Result |
|---|---|
| `python scripts/test_offline.py` | 51 checks passed on two runs of the standard-library subset. See `results/verified/offline_tests.txt`. |
| `python -m experiments.ci_check results/verified --reps 10 --race-reps 300 --with-load --approval` | 70 recovery trials, E1–E7 including 300 races, 15 main runs and 5 runs with approval passed the evidence checks. |
| Lost acknowledgements | Each S3 variant recorded 20 requests, 10 logical publications and zero duplicates. |
| Events | 7,313 state log entries including creation. No invalid transitions or changes after termination. |
| Scheduling | 2,994 arrivals per policy across seeds 11–15. FIFO completed 2,108 jobs, DRR 2,135 and DRR ISO 1,902. DRR reduced light-tenant tail waits but increased the maximum wait. |
| `python -m experiments.ci_check results/smoke --load-only --smoke` | Additional seed 11 matched across three policies. |
| `bash demo.sh --auto` | All eight stages passed. Interactive pauses also exercised with input. |
| `python -m experiments.make_report` and `python scripts/check_report.py` | Regenerated data and report. The independent cross-check found no mismatches. |
| `python -m defence.slides` and `python -m defence.check` | 25 slides with notes, 14 editable tables and three charts verified. Report PDF has 13 pages and the aide is one A4 page. |

## Limitations and review

The complete pytest suite, HTTP path, Windows PowerShell, Docker and the pinned interpreter require checks outside the local environment. The local environment could not resolve the package index. The presentation was rendered in LibreOffice. The new GitHub workflow must be checked on the branch SHA. Past runs on main apply to the previous code only.

External calls can repeat. The receiver's key contract is necessary for publication deduplication. The simulator uses accelerated virtual time for load. Five seeds cannot establish a starvation bound. See `ACCEPTANCE_AUDIT.md` and `FIXES_AND_LIMITATIONS.md` for the test matrix, evidence and residual limitations.
