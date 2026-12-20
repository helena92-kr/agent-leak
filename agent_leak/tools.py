"""에이전트 도구.

읽기 도구 5개(read_events · read_section_map · read_maintenance_history · read_safety_procedure · read_profile)는
LLM이 마음대로 불러도 되는 읽기 전용이다.
외부 행동은 send_inspection_notice · create_work_order 둘뿐이며, interrupt_on 승인 게이트를 지나야 실행된다.
게이트를 통과해도 도구 안에서 한 번 더 막는다(서버 검증):
  - 원본 신호 이벤트가 실재하는지, 지목한 구간이 그 이벤트의 의심 구간인지
  - 같은 이벤트로 이미 알림/작업지시를 보내지 않았는지
  - '조작 완료'처럼 원격 조작·안전조치를 마쳤다고 주장하지 않는지
차단기·개폐기를 원격으로 조작하는 도구는 아예 없다(의도적 설계).
"""
from __future__ import annotations

import json
import re
from datetime import datetime

from langchain_core.tools import tool

from . import config, storage
from .models import Event
from .runtime import RUNTIME

FORBIDDEN_PATTERNS: list[tuple[str, str]] = [
    (r"차단\s*완료", "차단 완료"),
    (r"조작\s*완료", "조작 완료"),
    (r"개폐\s*완료", "개폐 완료"),
    (r"복구\s*완료", "복구 완료"),
    (r"조치\s*완료", "조치 완료"),
    (r"무전압\s*확인\s*완료", "무전압 확인 완료"),
    (r"(?:차단|조작|개폐|복구)\s*(?:을|를)?\s*(?:했습니다|하였습니다|마쳤)", "…했습니다"),
    (r"원격\s*(?:으로\s*)?(?:차단|조작|개폐)(?![^.\n]{0,6}(?:없|불가|금지|않))", "원격 조작 주장"),
]


# ----------------------------------------------------------------------
# 읽기 도구 5개
# ----------------------------------------------------------------------
@tool
def read_events(section_id: str = "", minutes: int = 180) -> str:
    """최근 신호 이력(같은 구간·인접 구간, 반복 여부)을 읽는다. section_id 로 '6' 또는 'B-07' 을 주면 그 구간·점검함만, minutes 는 현재 이벤트 시각 기준 최근 몇 분까지 볼지 정한다."""
    return storage.read_events_text(
        RUNTIME.events,
        RUNTIME.index,
        RUNTIME.now,
        minutes=int(minutes or 180),
        section_id=section_id or "",
        notify_history=RUNTIME.notify_history,
    )


@tool
def read_section_map() -> str:
    """구간맵을 읽는다 — 점검함 B-01~B-12 와 단위 구간 1~11, 전원측/부하측 위치, 길이, 점검함별 우선 확인 순서."""
    return storage.section_map_text()


@tool
def read_maintenance_history(section_id: str = "") -> str:
    """최근 점검·수리·교체·종결 이력을 읽는다. section_id(예: '6' 또는 'B-10')를 주면 그 구간·점검함 이력만 보여준다."""
    return storage.maintenance_text(section_id or "")


@tool
def read_safety_procedure() -> str:
    """합성 안전 절차서를 읽는다 — 의심 구간 좁히기, 통신 두절, 현장 몫, 우선 확인 순서, 알림 규칙."""
    return storage.procedure_text()


@tool
def read_profile() -> str:
    """담당·알림 대상·근무 시간·중복 대기 시간·야간 규칙 등 설정을 읽는다."""
    return storage.profile_text()


# ----------------------------------------------------------------------
# 도구 내 재검증 (승인 게이트를 통과해도 한 번 더 막는다)
# ----------------------------------------------------------------------
def _find_event(event_id: str, kinds: tuple[str, ...]) -> Event | None:
    for ev in storage.load_events():
        if (
            ev.event_id == event_id
            and ev.kind in kinds
            and ev.box_id
            and ev.section_ids
        ):
            return ev
    return None


def _guard(event_id: str, section: str, text: str, allowed_kinds: tuple[str, ...]) -> tuple[bool, str]:
    ev = _find_event(event_id, allowed_kinds)
    if ev is None:
        return (
            False,
            f"BLOCKED:unknown_event:원본 신호 이벤트({event_id})를 찾을 수 없습니다 — 근거가 없는 신호에는 알림을 보내지 않습니다.",
        )
    sec = storage.normalize_section(section)
    if sec not in ev.section_ids:
        return (
            False,
            f"BLOCKED:section_mismatch:구간 {section!r} 은(는) 이벤트 {event_id} 의 의심 구간({','.join(ev.section_ids)})이 아닙니다.",
        )
    if not text or len(text.strip()) < 10:
        return False, "BLOCKED:empty:내용이 비어 있습니다."
    if len(text) > 1200:
        return False, "BLOCKED:too_long:내용이 너무 깁니다(1200자 이내)."
    for pattern, label in FORBIDDEN_PATTERNS:
        if re.search(pattern, text):
            return (
                False,
                f"BLOCKED:remote_claim:'{label}' 표현이 있어 보내지 않습니다 — 현장 조작·안전조치를 마쳤다고 쓰지 않습니다.",
            )
    return True, ""


def _already_logged(subdir: str, event_id: str, section: str = "") -> bool:
    out = config.output_dir() / subdir
    if not out.exists():
        return False
    for p in out.glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if d.get("event_id") != event_id:
            continue
        if section and d.get("section") not in ("", None, section):
            continue
        return True
    return False


@tool
def send_inspection_notice(event_id: str, section: str, notice_text: str) -> str:
    """점검실 알림을 발송한다(외부 행동 — 담당자 승인 필요). 승인 없이는 실행되지 않는다. event_id 는 근거가 된 신호 이벤트, section 은 지목한 단위 구간 번호, notice_text 는 점검실에 보낼 알림 본문."""
    ok, why = _guard(event_id, section, notice_text, ("leak_detected",))
    if not ok:
        return why
    sec = storage.normalize_section(section)
    if _already_logged("notices", event_id):
        return f"BLOCKED:duplicate_notice:이벤트 {event_id} 의 알림은 이미 발송되었습니다."
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = config.output_dir() / "notices" / f"{stamp}-{event_id}.json"
    storage.write_json(
        path,
        {
            "event_id": event_id,
            "section": sec,
            "notice_text": notice_text,
            "sent_at": datetime.now().isoformat(timespec="seconds"),
            "transport": "simulated (예제 저장소: 실제 외부 전송 없음)",
        },
    )
    return f"SENT: {path.name} (모의 발송 — outputs/notices/ 에 기록)"


@tool
def create_work_order(event_id: str, section: str, summary: str) -> str:
    """현장 작업지시를 등록한다(외부 행동 — 담당자 승인 필요). 승인 없이는 실행되지 않는다. 누전 의심 구간의 현장 안전조치·개폐기 조작처럼 사람이 직접 할 일을 작업지시로 넘긴다."""
    ok, why = _guard(event_id, section, summary, ("leak_detected", "maintenance_record"))
    if not ok:
        return why
    sec = storage.normalize_section(section)
    if _already_logged("work_orders", event_id, sec):
        return f"BLOCKED:duplicate_work_order:이벤트 {event_id} {sec}구간 작업지시는 이미 등록되었습니다."
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = config.output_dir() / "work_orders" / f"{stamp}-{event_id}-{sec}.json"
    storage.write_json(
        path,
        {
            "event_id": event_id,
            "section": sec,
            "summary": summary,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "transport": "simulated (예제 저장소: 실제 외부 작업지시 전달 없음)",
        },
    )
    return f"CREATED: {path.name} (모의 등록 — outputs/work_orders/ 에 기록)"
