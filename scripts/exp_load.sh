#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/_py.sh"
# With arguments run just the requested custom experiment.
if (($#)); then
  exec "$PY" -m experiments.exp_load "$@"
fi
mkdir -p results/work
out=$(mktemp -d "$PWD/results/work/load-XXXXXXXX")
"$PY" -m experiments.exp_load --out "$out"
"$PY" -m experiments.exp_load --policies drr --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --out "$out"
"$PY" -m experiments.ci_check "$out" --load-only --approval
