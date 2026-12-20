#!/usr/bin/env bash
# make 가 없는 환경용 실행 스크립트 (동작은 make demo 와 같다. 스텁으로 돈다)
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-.venv/bin/python}"
[ -x "$PY" ] || PY=python3
LEAK_STUB=1 "$PY" -m agent_leak.cli demo
