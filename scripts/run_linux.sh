#!/usr/bin/env bash
# Tests + Part 1/2/3 experiments inside a Linux container (real POSIX SIGKILL) -> results/work/linux-*/
# Usage: scripts/run_linux.sh [tests,recovery,events,load,diag]
set -euo pipefail
cd "$(dirname "$0")/.."
PARTS="${1:-tests,recovery,events,load,diag}"
docker build -q -t agentrt:local . >/dev/null
mkdir -p results/work
out=$(mktemp -d "$PWD/results/work/linux-XXXXXXXX")
echo "Linux results in $out"
run() {
  docker run --rm -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/w/src:/w \
    -v "$PWD:/w:ro" -v "$out:/out" --tmpfs /w/results/work -w /w \
    agentrt:local sh -c "$1"
}
for p in ${PARTS//,/ }; do
  echo "== linux: $p"
  case "$p" in
    tests)    run "python -m pytest -v -p no:cacheprovider > /out/pytest_output.txt 2>&1 && tail -1 /out/pytest_output.txt" ;;
    recovery) run "python -m experiments.exp_recovery --reps 10 --out /out" ;;
    events)   run "python -m experiments.exp_events --race-reps 300 --out /out" ;;
    load)     run "python -m experiments.exp_load --seeds 11,12,13,14,15 --policies fifo,drr,drr_iso --scale 0.1 --out /out" ;;
    diag)     run "python -m experiments.diag_e5_polling --out /out" ;;
    *) echo "Unknown stage $p" >&2; exit 2 ;;
  esac
done
if [[ ",$PARTS," == *,recovery,* && ",$PARTS," == *,events,* ]]; then
  run "python -m experiments.ci_check /out --reps 10 --race-reps 300"
fi
if [[ ",$PARTS," == *,load,* ]]; then
  run "python -m experiments.ci_check /out --load-only"
fi
