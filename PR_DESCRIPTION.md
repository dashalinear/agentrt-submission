## Summary

This change fixes recovery and delivery races in the single-host AgentRT harness. It also supplies new experiments, a reproducible report and the materials for an oral defence. The original measurements remain available as historical evidence.

- Claim a step inside its write transaction. Fence stale attempts even if a worker name is reused. Keep approval waits within admission limits while releasing execution slots.
- Reserve a bounded outbox attempt before sending. Ignore stale acknowledgements, preserve message IDs on manual replay and retain withdrawal markers for a delayed publication.
- Isolate concurrent API requests. Add a health endpoint, a Compose demo profile, small overload configurations, Windows and Bash entry points and recorded fallback logs.
- Report one wait per successful job. Separate accepted populations and paired successful arrivals. Include all group sizes, seed-level metrics, queue and slot samples, empirical distributions and exploratory seed-block intervals.
- Pin Python 3.13.7 in CI and the image. Add a Linux load smoke and a Windows PowerShell demo job.

## Follow-up changes

- Guard the final publication send and retain compensation. Reject ambiguous model actions and fail over-budget results before they advance a job. Validate controls, read status in one snapshot, refresh scheduling weights and surface heartbeat failures. See [runtime tests](tests/test_defense_regressions.py).
- Distinguish E5 planned offsets from actual dispatch. Derive E7 samples from the observed states. Separate 580 eventual DRR heavy short expirations from burst arrivals into 154 during the burst and 426 after it. See [report tests](tests/test_report_scope.py).
- Validate real recovery cases and require both explicit model rates for new cost estimates. See [experiment tests](tests/test_experiment_boundaries.py). The archived real-model data remain separate.
- Check late cancellation, recorded worker identity and publication counts in [the demo tests](tests/test_defense_demo.py). Provide an English slide deck and an offline HTML edition with the same 10-minute talk, a four-minute demo and one minute for transitions.

## Local verification

Primary experiment numbers below come from `results/verified/` at `276114c`. The later `results/postfix/` checks have their own population. See [results](results/README.md) for the distinction.

The [clean-archive check](results/local_checks/README.md) ran 51 offline and 24 further tests. The Bash demo passed in 14.95 seconds. Full pytest and Windows checks require a new CI run.

The simulator experiments used macOS, Python 3.12.16 and SQLite 3.55.0. The failure study used the local receiver with its own database. These are separate from the archived real-model runs.

| Check | Result |
|---|---|
| `python scripts/test_offline.py` | The standard-library subset passed all 51 checks on repeated runs. See `results/verified/offline_tests.txt`. |
| `python -m experiments.ci_check results/verified --reps 10 --race-reps 300 --with-load --approval` | 70 recovery trials, E1–E7 including 300 races, 15 main runs and 5 runs with approval passed the evidence checks. |
| Focused regressions using unittest | 15 runtime and demo checks, two experiment boundary checks, two report scope checks and five submission checks passed. Run the discovery commands in [the audit](ACCEPTANCE_AUDIT.md). These subsets overlap the full pytest suite. |
| Lost acknowledgements | Each S3 variant recorded 20 requests, 10 logical publications and zero duplicates. |
| Events | 7,313 state log entries including creation. No invalid transitions or changes after termination. |
| Scheduling | 2,994 arrivals per policy across seeds 11–15. FIFO completed 2,108 jobs, DRR 2,135 and DRR ISO 1,902. DRR reduced light-tenant tail waits but increased the maximum wait. |
| `python -m experiments.ci_check results/smoke --load-only --smoke` | Additional seed 11 matched across three policies. |
| `bash demo.sh --auto` | All eight stages passed in 15.10 s at `7a246e6` and in 15.20 s at `269a2c9`. Timed Enter presses produced PASS after 201.43 s in the separate paced run. |
| `python -m experiments.make_report` and `python scripts/check_report.py` | Regenerated data and report. The independent cross-check found no mismatches. |
| Defence materials | [PPTX](presentation.pptx), [PDF](presentation.pdf), [HTML](AgentRT_Defense.html), [English notes](speaker_notes.md), [demo pacing](demo/rehearsal/README.md) and [evidence map](slide_source_map.md). |

## Limitations and review

The pinned Linux pytest step and Windows PowerShell demo passed in [CI for `57499ee`](results/ci-57499ee/README.md). Linux pytest reported 95 passed, eight subtests passed and one Starlette test client deprecation warning. The Bash and Windows PowerShell demos took 31.98 s and 22.50 s respectively. Docker and the expanded suite still need verification on the final revision. The local environment could not resolve the package index. The new GitHub workflow must be checked on the branch SHA. Past runs on main apply to the previous code only.

External calls can repeat. The receiver's key contract is necessary for publication deduplication. The simulator uses accelerated virtual time for load. Five seeds cannot establish a starvation bound. See `ACCEPTANCE_AUDIT.md` and `FIXES_AND_LIMITATIONS.md` for the test matrix, evidence and residual limitations.

## Review checklist

The numbers match the approved remediation list. Each row points to an implementation or a reproducible check. A configured job still needs a successful run on the published revision.

| # | Change | Evidence or open check |
|---|---|---|
| 1 | Isolate SQLite writes by HTTP request and close each file connection. | `src/agentrt/api.py` and `tests/test_idempotency.py`. Eight parallel database connections passed locally. The concurrent HTTP client test ran on Linux at `57499ee`. |
| 2 | Reserve admission throughout approval, independently of open step slots. | `tests/test_admission.py` and the single-reservation case in `tests/test_submission.py`. The sample peak with approvals was 150. |
| 3 | Fail on absent data, corrupt summaries and incomplete load phases. | `experiments/ci_check.py`, `tests/test_ci_evidence.py` and `tests/test_submission.py`. |
| 4 | Propagate the pytest exit status through make. | `Makefile` and the positive and failing stub in `tests/test_submission.py`. |
| 5 | Bound outbox retries, cap backoff before overflow and allow explicit DLQ replay. | `tests/test_relay.py` exercises stale ACKs, exhaustion and replay. |
| 6 | Fence worker incarnations and attempts even when labels collide. | `tests/test_ownership.py` and the two-process test in `tests/test_admission.py`. Worker names remain labels. |
| 7 | Align E5 with the planned ±50 ms cancellation window. | `experiments/exp_events.py` and `results/verified/events_e5_races.csv`. |
| 8 | Distinguish application transition time, commit return and local stop time. | `REPORT.md` section 2. A remote call may continue. |
| 9 | Extend regression coverage for failures and concurrency. | The named 51-check subset and [five separate regressions](results/verified/submission_checks.txt) passed. |
| 10 | Pin Python 3.13.7 in CI, Docker and .python-version. | Python 3.12.16 was available locally. |
| 11 | Exercise all three scheduling policies on seed 11 in CI. | `results/smoke/` contains the local smoke run, separate from the five-seed study. |
| 12 | Record receiver-side publication counts for E3. | `results/verified/events_e3_duplicates.csv` has 50 successes and one logical publication per job after 250 event deliveries. |
| 13 | Check the approval ID and original deadline on E6 restart. | `results/verified/events_e6_restart_wait.csv` covers five jobs in each of three variants. |
| 14 | Rerun the workload with approval reservations enabled. | `results/verified/loadappr_meta.json` and `results/tables/current_approval/` contain five DRR runs and 2,073 successes. |
| 15 | Separate successful waits, all admissions and matched successes. | `results/tables/current/` includes 18 groups, empirical distributions, per-seed variation and exploratory intervals. |
| 16 | Translate the current tree to English and mark historical records. | `results/README.md`, historical cross-checks and `scripts/check_english.py`. Raster images need separate visual inspection. |
| 17 | Align the guides, report and PDF with the new measurements. | `scripts/check_report.py` writes `docs/audit/current_crosscheck.csv`. |
| 18 | Supply a 16:9 presentation and a rendered PDF. | `presentation.pptx` and `presentation.pdf` include 12 main slides and 13 reserve slides. The matching offline edition is [HTML](AgentRT_Defense.html). |
| 19 | Include English presenter notes on every slide. | `speaker_notes.md` and the embedded notes cover all 25 slides. |
| 20 | Add interactive Bash and Windows PowerShell demos with separate settings. | `demo.sh`, `demo.ps1` and `configs/`. Bash passed locally. Windows passed at `57499ee`. |
| 21 | Provide a clearly labelled replay. | `demo_recorded_output.txt` and `demo/screenshots/` show a recorded run. |
| 22 | Prepare 30 defence questions and individual answers to the six report questions. | `qa_cheatsheet.md` and `docs/answers.md`. |
| 23 | Supply an A4 reference. | `one_page_cheatsheet.pdf` has one page. |
| 24 | Link slide claims and numbers to evidence. | `slide_source_map.md` and `python -m defence.check`. |
| 25 | Export the committed tree and prepare the pull request. | `python scripts/make_submission.py` builds the source archive. This document supplies the PR body. Confirm the head of PR #1 and check both jobs after pushing. |
