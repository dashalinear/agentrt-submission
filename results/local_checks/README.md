# Local checks on the revised runtime

**23 December 2026.** The checks used a fresh Git archive of `7ca95246dd553b81ba8f7fc23f6156d4d39ab2f0`. The archive contained no local virtual environment, build output or untracked working files. The [environment](environment.txt) was macOS arm64, Python 3.12.16 and SQLite 3.55.0. A new virtual environment created with `--without-pip` had no installed project packages. The tested demo and selected suites worked with the standard library, Bash, Make and local SQLite files.

| Check | Observed result | Evidence |
| --- | --- | --- |
| Named offline suite | 51 passed in 23.875 s | [Console](offline.txt) and [suite definition](../../scripts/test_offline.py) |
| Separate regression modules | 15 runtime and demo checks, two real-experiment validation checks, two report-scope checks and five submission checks passed | [Four command transcripts](regressions.txt) |
| Intentional failure | `make test PY=/usr/bin/false` returned 2. Make reported the child process failure. | [Console](make.txt) and [target](../../Makefile) |
| Bash preflight | All eight stages passed in 14.95 s without audience pauses, including duplicate creation, process restart, terminal cancellation, worker correlation, ACK loss and admission isolation. | [Recorded output](bash.txt) and [driver](../../demo/run.py) |

The two unittest groups cover different modules. Their results overlap the checks collected by a full pytest invocation. Do not add them to the historical [90-test Linux CI run](../ci-276114c/README.md). The deliberate Make failure substitutes a failing interpreter to check exit propagation. No live model, HTTP service, Windows process, Docker container, pinned Python 3.13.7 or full pytest run was involved here. The archived [fallback](../../demo_recorded_output.txt) and [timed rehearsal](../../demo/rehearsal/README.md) are separate recordings with different clocks and run IDs.

## Reproduction on a Unix host with Bash

From a clone containing the reviewed commit, use a fresh directory. The first command sequence creates and activates the isolated interpreter.

```bash
work=$(mktemp -d)
mkdir "$work/review"
git archive --format=tar 7ca95246dd553b81ba8f7fc23f6156d4d39ab2f0 | tar -xf - -C "$work/review"
python3.12 -m venv --without-pip "$work/stdlib"
cd "$work/review"
export PATH="$work/stdlib/bin:/usr/bin:/bin"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src
python --version
python scripts/test_offline.py
python -m unittest discover -s tests -p "test_defense*.py" -v
python -m unittest discover -s tests -p "test_experiment_boundaries.py" -v
python -m unittest discover -s tests -p "test_report_scope.py" -v
python -m unittest discover -s tests -p "test_submission.py" -v
if make test PY=/usr/bin/false; then echo "Unexpected success"; exit 1; else echo "make exit=$?"; fi
unset PYTHONPATH
bash -n demo.sh
bash demo.sh --auto
```

The local interpreter was a Python 3.12.16 installation invoked as `python` before activation. Substitute its executable path if `python3.12` is unavailable. Runtime timing and generated identifiers vary across executions. The pinned project installation instructions remain in the [main guide](../../README.md).

## Version boundaries

The tested Git identifiers below allow comparison with a subsequent submission without relying on the branch name.

| Object | Git ID |
| --- | --- |
| `src/` | `146777a828e0684a9015392eb04d65ed85dfa2f9` |
| `tests/` | `4d009a5e637260b4c8c62fca503198b54a28b31c` |
| `demo/run.py` | `cda29726021c6425310e45abefc465b637938234` |

Run `git diff --stat 7ca9524 HEAD -- src tests experiments demo/run.py demo.sh scripts/test_offline.py Makefile` to check for later changes to the execution paths.
