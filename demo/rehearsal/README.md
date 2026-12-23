# Rehearsal evidence

The [eight spoken passages](../../demo_script.md) contain 351 whitespace-separated English words. At 130 words per minute the estimated speaking time is 162 seconds. This four-minute plan leaves 78 seconds for startup, processing and pauses. A human presenter has not been timed.

The [paced Bash run](demo_paced_output.txt) used the driver in `ab3fd47` on macOS, with a timed input pipe. The test read stdout, sent Enter after each observed prompt at the [seven planned times](demo_paced_timing.csv), then checked for `PASS | stage=all` and zero exit status. Only trailing spaces at input prompts were removed. The driver measured 201.35 seconds. The external monotonic clock measured 201.430 seconds from starting Bash to receiving the PASS line. These clocks start at different points.

[Timing by stage](word_timing.csv) assumes that speech begins only when each result is visible. The final statement ends at an estimated 229.122 seconds, or 13:49.12 on the defence clock. At stage 7 the estimated margin is only 1.815 seconds. If the machine is slow, skip the final sentence about the full experiment and move to admission. The paced run was conducted during development. Use it for timing only.

A [separate unattended run](bash_auto.txt) and the [regression tests](tests.txt) passed after the runtime changes at `269a2c9`. [Version identifiers](version.txt) give the commit on the first line and the Git tree for `src/` on the second. The [fallback transcript](../../demo_recorded_output.txt) and its three images come from another Bash run at `7a246e6`. Keep the recordings distinct.

The preceding Bash checks do not verify Windows or HTTP. The [Windows CI job](../../.github/workflows/ci.yml) must run on the relevant revision for that claim.
