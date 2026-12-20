"""공통 설정과 경로."""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "outputs"
RUN_DIR = ROOT / "runs"

EVENTS_PATH = DATA_DIR / "incoming_events.jsonl"
SECTIONS_PATH = DATA_DIR / "sections.json"
MAINT_PATH = DATA_DIR / "maintenance_history.json"
PROCEDURE_PATH = DATA_DIR / "safety_procedure.md"
PROFILE_PATH = DATA_DIR / "user_profile.json"


def profile_path() -> Path:
    """LEAK_PROFILE 로 다른 프로필 파일을 쓸 수 있다(개인화 비교용)."""
    p = os.getenv("LEAK_PROFILE", "").strip()
    return Path(p) if p else PROFILE_PATH


def events_path() -> Path:
    p = os.getenv("LEAK_EVENTS", "").strip()
    return Path(p) if p else EVENTS_PATH


def output_dir() -> Path:
    p = os.getenv("LEAK_OUT", "").strip()
    return Path(p) if p else OUTPUT_DIR


def run_dir() -> Path:
    p = os.getenv("LEAK_RUNS", "").strip()
    return Path(p) if p else RUN_DIR


DEFAULT_DAY = "2026-12-18"

# 실제 모델을 쓰려면 LEAK_MODEL 에 LangChain 모델 문자열을 넣는다.
# 비워 두면(=기본값) API 키 없이 도는 스텁 모델을 쓴다.
DEFAULT_MODEL = "google_genai:gemini-3.1-flash-lite"


def model_name() -> str:
    return os.getenv("LEAK_MODEL", "").strip() or DEFAULT_MODEL


def use_stub() -> bool:
    """스텁 모델 사용 여부. LEAK_STUB=1 이면 강제로 스텁."""
    forced = os.getenv("LEAK_STUB", "").strip()
    if forced == "1":
        return True
    if forced == "0":
        return False
    # 명시 설정이 없으면: Gemini 키가 없으면 스텁으로 떨어진다.
    return not any(
        os.getenv(k, "").strip()
        for k in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "GOOGLE_GENAI_API_KEY")
    )


def day_to_date(day: str) -> date:
    return date.fromisoformat(day)
