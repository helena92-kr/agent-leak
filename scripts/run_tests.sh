#!/usr/bin/env bash
# make 가 없는 환경용 테스트 스크립트
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-.venv/bin/python}"
[ -x "$PY" ] || PY=python3
LEAK_STUB=1 "$PY" -m unittest discover -s tests -v
