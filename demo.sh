#!/usr/bin/env bash
# Execute from any directory. No environment file, ports or external provider.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if [[ -x .venv/bin/python ]]; then
  python_exe=.venv/bin/python
elif [[ -x .venv/Scripts/python.exe ]]; then
  python_exe=.venv/Scripts/python.exe
elif command -v python3 >/dev/null 2>&1; then
  python_exe=python3
else
  python_exe=python
fi
exec "$python_exe" -B -u demo/run.py "$@"
