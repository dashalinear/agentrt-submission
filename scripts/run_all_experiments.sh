#!/usr/bin/env bash
# Preserve the checked-in evidence. The report generator reads the versioned data separately.
set -euo pipefail
source "$(dirname "$0")/_py.sh"
mkdir -p results/work
out=$(mktemp -d "$PWD/results/work/full-XXXXXXXX")
echo "New measurements in $out"
"$PY" -m pytest -v | tee "$out/pytest_output.txt"
"$PY" -m experiments.exp_recovery --reps 10 --out "$out"
"$PY" -m experiments.exp_events --race-reps 300 --seed 7 --out "$out"
"$PY" -m experiments.exp_load --seeds 11,12,13,14,15 --policies fifo,drr,drr_iso --scale 0.1 --out "$out"
"$PY" -m experiments.exp_load --seeds 11,12,13,14,15 --policies drr --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --scale 0.1 --out "$out"
"$PY" -m experiments.ci_check "$out" --with-load --approval --reps 10 --race-reps 300
"$PY" -m experiments.diag_e5_polling --out "$out"
"$PY" -m experiments.sample_log --out "$out"
