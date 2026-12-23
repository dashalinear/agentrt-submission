# GitHub Actions evidence for the first PR revision

[PR #1](https://github.com/dashalinear/agentrt-submission/pull/1) started at [276114c](https://github.com/dashalinear/agentrt-submission/commit/276114cda61ec57f5b95a5a264949732a3441857). The [pull request workflow](https://github.com/dashalinear/agentrt-submission/actions/runs/51223053938) tested that revision against main. GitHub checks a temporary merge commit for a pull request.

- The [Windows PowerShell job](https://github.com/dashalinear/agentrt-submission/actions/runs/51223053938/job/158217556268) ran `.\demo.ps1 -Auto`. The [transcript](windows-demo.txt) contains all eight stages, from the AgentRT banner to the final PASS line. GitHub log timestamps were removed. The runner used Python 3.13.7 and SQLite 3.50.4. The total time was 22.36 seconds without audience pauses.
- The [Linux job](https://github.com/dashalinear/agentrt-submission/actions/runs/51223053938/job/158217555871) installed dependencies, ran the automated tests and exercised HTTP recovery and the event lifecycle. The workflow uses five repetitions per recovery case. The primary local study uses ten repetitions and a separate SQLite receiver through an in-process client.

The intermediate translation at `57499ee` preserved the runtime and demo driver from `276114c`. Subsequent commits changed the runtime, added terminal checks to the demo and extended the tests. The archived jobs below only establish results for the earlier revision. Use the submitted SHA when reading new workflow results.

In a Git clone containing both historical commits, the first command verifies the intermediate comparison. The second lists the changes at the checked-out revision.

```text
git diff --exit-code 276114c 57499ee -- src/agentrt demo.sh demo.ps1 demo/run.py configs requirements.txt
git diff --stat 276114c HEAD -- src/agentrt demo.sh demo.ps1 demo/run.py configs requirements.txt tests
```

## How to read these logs

[Step results](actions.json) come from the GitHub Actions run and jobs APIs. The [Linux excerpt](linux-checks.txt) retains the platform, pytest pass lines, check summaries and demo outcome. The [Bash transcript](linux-demo.txt) contains the eight demo stages. Timestamps and runner setup are omitted from both transcripts. These files are records of CI execution. They do not perform a live demonstration.

- The pytest summary shows 90 passed, 1 warning and 2 subtests passed. The warning comes from Starlette deprecating the httpx adapter in its test client. The concurrent request test passed. The subtests are reported separately.
- Lines 93–99 of the Linux excerpt cover the fresh CI experiments, including 35 HTTP recovery cases, 300 races and a single load seed. The automated Bash demo took 32.19 seconds.
- Lines 100–109 validate the earlier repository measurements during the report build. E5 outcome counts differ between new runs and the saved data. Both runs passed the state and publication checks. The archived 922 comparisons apply only to this older report and README.
- The [push workflow](https://github.com/dashalinear/agentrt-submission/actions/runs/51223043455) also passed. Its timings are independent. The demo logs here come from the pull request workflow.
