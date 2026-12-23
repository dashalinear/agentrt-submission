# CI for the English PR snapshot

GitHub Actions completed the [PR run](https://github.com/dashalinear/agentrt-submission/actions/runs/51229315128) and [push run](https://github.com/dashalinear/agentrt-submission/actions/runs/51229310108) for [57499ee](https://github.com/dashalinear/agentrt-submission/commit/57499ee895125b742147e95dcd8544b0f804bf00). The pull request job checks the test merge with main. The PR head and step outcomes are in [actions.json](actions.json). Subsequent runtime and demo changes require their own Actions run.

- [Linux](https://github.com/dashalinear/agentrt-submission/actions/runs/51229315128/job/158238422658) used Python 3.13.7. The [filtered log](linux-checks.txt) counts 95 pytest passes and eight passing subtests separately. The one warning concerns the Starlette test client adapter. The run covered the concurrent HTTP test, 35 recovery jobs with an HTTP receiver, E1–E7 and a seed 11 smoke test across three policies. The [Bash recording](linux-demo.txt) took 31.98 seconds.
- [Windows](https://github.com/dashalinear/agentrt-submission/actions/runs/51229315128/job/158238423149) ran the [PowerShell demo](windows-demo.txt) on Python 3.13.7 in 22.50 seconds. This job only runs the demo.
- The second part of the Linux excerpt checks the published study. It includes a distinct E5 outcome mix and 929 comparisons for that report. Later builds can check a different number of values and links.

All included excerpts come from the PR job logs. They exclude timestamps and unrelated runner setup. Timings are unattended. They exclude speech and audience pauses.
