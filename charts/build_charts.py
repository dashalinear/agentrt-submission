"""Rebuild the three report figures from the recorded data in this checkout."""
from pathlib import Path
import runpy
import sys

root = Path(__file__).resolve().parents[1]
if not (root / "results/verified/load_jobs.csv").is_file():
    sys.exit("Run this copy inside the unpacked AgentRT repository under charts/.")
sys.path[:0] = [str(root), str(root / "src")]
runpy.run_module("charts.build", run_name="__main__")
