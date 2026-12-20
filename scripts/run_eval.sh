#!/usr/bin/env bash
# make 가 없는 환경용 정답표 채점 스크립트 (동작은 make eval 과 같다)
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-.venv/bin/python}"
[ -x "$PY" ] || PY=python3
"$PY" evaluate.py runs/2026-12-18-approve-run.json
"$PY" evaluate.py runs/2026-12-18-alt-run.json data/expected_alt.json
