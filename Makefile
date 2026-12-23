# Local convenience targets. All new measurements go under results/work/.
PY ?= $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || ([ -x .venv/Scripts/python.exe ] && echo .venv/Scripts/python.exe || echo python))
export PYTHONPATH := src

.PHONY: setup test exp-recovery exp-events exp-load report all real-llm linux zip clean

setup:
	python -m venv .venv
	$(PY) -m pip install -r requirements.txt -r requirements-report.txt

test:
	$(PY) -m pytest -v

exp-recovery:
	$(PY) -m experiments.exp_recovery --reps 10

exp-events:
	$(PY) -m experiments.exp_events --race-reps 300

exp-load:
	bash scripts/exp_load.sh

report:
	$(PY) -m experiments.make_report

all:
	bash scripts/run_all_experiments.sh

real-llm:
	bash scripts/run_real_llm.sh

linux:
	bash scripts/run_linux.sh tests,recovery,events,load,diag

zip:
	$(PY) scripts/make_submission.py

# Do not remove measurements, persistent state or versioned reports.
clean:
	rm -rf .pytest_cache experiments/__pycache__ src/agentrt/__pycache__ tests/__pycache__
