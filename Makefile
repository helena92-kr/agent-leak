PY ?= .venv/bin/python
PDF_PY ?= python3

.PHONY: help install demo test eval blind pdf video shots diagrams clean

help:
	@echo "make install : 가상환경 + 의존성 설치"
	@echo "make demo    : 핵심 장면 전부 실행 — 판정 11건·승인/거절·도구 검증·개인화 (API 키 불필요, 스텁)"
	@echo "make test    : 회귀 테스트 43개 (실모델 기록 검증 포함)"
	@echo "make eval    : 사전 정의된 합성 검증 사례 11건 채점 (기본·개인화 프로필)"
	@echo "make blind   : 블라인드(신규) 12건 스텁 실행·채점 (runs/blind)"
	@echo "make pdf     : docs/설명서.pdf(10쪽) + docs/설명서.md 다시 만들기 (Pillow·PyMuPDF 필요)"
	@echo "make video   : docs/demo.mp4 다시 합성 (speech CLI로 만든 문장별 음성이 있어야 함)"
	@echo "make shots   : docs/shots 스크린샷 다시 그리기"
	@echo "make diagrams: docs/figures SVG 도해 다시 그리기"

install:
	uv venv --python 3.12 || python -m venv .venv
	uv pip install -r requirements.txt || .venv/bin/pip install -r requirements.txt

demo:
	LEAK_STUB=1 $(PY) -m agent_leak.cli demo

test:
	LEAK_STUB=1 $(PY) -m unittest discover -s tests -v

eval:
	$(PY) evaluate.py runs/2026-12-18-approve-run.json
	$(PY) evaluate.py runs/2026-12-18-alt-run.json data/expected_alt.json

blind:
	LEAK_STUB=1 $(PY) scripts/run_blind.py --tag stub

pdf:
	$(PDF_PY) scripts/build_docs_pdf.py

shots:
	$(PDF_PY) scripts/build_kit/make_shots.py

diagrams:
	$(PDF_PY) scripts/build_kit/make_diagrams.py

video:
	$(PDF_PY) scripts/build_video.py --build

clean:
	rm -rf outputs/notices outputs/work_orders outputs/reject-demo outputs/personalize-cooldown180 outputs/보류.jsonl
	rm -rf __pycache__ agent_leak/__pycache__ tests/__pycache__
