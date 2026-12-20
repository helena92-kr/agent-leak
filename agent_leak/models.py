"""자료 구조 — 이벤트·룰 판정·에이전트 판정."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

DECISIONS = ("notify", "field_task", "unknown", "silent")
KINDS = ("leak_detected", "comm_lost", "maintenance_record", "inspection_result")
KIND_LABEL = {
    "leak_detected": "누전 감지",
    "comm_lost": "통신 두절",
    "maintenance_record": "정비 기록",
    "inspection_result": "점검 결과",
}


def parse_dt(s: Any) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).strip())
    except ValueError:
        return None


def fmt_dt(dt: datetime | None) -> str:
    return dt.strftime("%Y-%m-%d %H:%M") if dt else ""


def normalize_notify_target(s: Any) -> str:
    """야간 규칙에 따른 알림 대상을 세 가지 표준값으로 맞춘다."""
    text = str(s or "").strip()
    if not text:
        return ""
    if "당직" in text:
        return "야간 당직"
    if "익일" in text or "아침" in text or "예약" in text:
        return "점검실(익일 아침)"
    if "점검실" in text or "즉시" in text:
        return "점검실"
    return text


def _as_str_list(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v] if v.strip() else []
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return [str(v)]


@dataclass
class Event:
    event_id: str
    received_raw: str
    occurred_raw: str
    kind: str
    box_id: str
    section_ids: list[str]
    mode: str = "normal"
    detail: str = ""
    status: str = ""
    result: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def received_dt(self) -> datetime | None:
        return parse_dt(self.received_raw)

    @property
    def occurred_dt(self) -> datetime | None:
        return parse_dt(self.occurred_raw) or self.received_dt

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Event":
        secs = d.get("section_ids")
        if not isinstance(secs, list):
            secs = _as_str_list(secs)
        return cls(
            event_id=str(d.get("event_id", "") or "").strip(),
            received_raw=str(d.get("received_at", "") or "").strip(),
            occurred_raw=str(d.get("occurred_at", "") or "").strip(),
            kind=str(d.get("kind", "") or "").strip(),
            box_id=str(d.get("box_id", "") or "").strip(),
            section_ids=[str(s).strip() for s in secs],
            mode=str(d.get("mode", "") or "normal").strip(),
            detail=str(d.get("detail", "") or "").strip(),
            status=str(d.get("status", "") or "").strip(),
            result=str(d.get("result", "") or "").strip(),
            raw=dict(d),
        )

    def public_dict(self) -> dict[str, Any]:
        return dict(self.raw)


@dataclass
class RuleVerdict:
    """룰 레이어(LLM 호출 전) 판정."""

    silent: bool
    code: str = ""
    reason: str = ""
    evidence: str = ""


@dataclass
class Decision:
    """에이전트(또는 스텁)의 판정 결과."""

    event_id: str
    decision: str  # notify | field_task | unknown | silent
    reason: str = ""
    evidence: list[str] = field(default_factory=list)
    box_id: str = ""
    primary_section: str = ""
    suspected_sections: list[str] = field(default_factory=list)
    notify_target: str = ""
    priority_checks: list[str] = field(default_factory=list)
    field_checklist: list[str] = field(default_factory=list)
    notice_subject: str = ""
    notice_text: str = ""
    work_order_summary: str = ""
    raw: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Decision":
        return cls(
            event_id=str(d.get("event_id", "") or "").strip(),
            decision=str(d.get("decision", "") or "").strip().lower(),
            reason=str(d.get("reason", "") or "").strip(),
            evidence=_as_str_list(d.get("evidence")),
            box_id=str(d.get("box_id", "") or "").strip(),
            primary_section=str(d.get("primary_section", "") or "").strip(),
            suspected_sections=_as_str_list(d.get("suspected_sections")),
            notify_target=normalize_notify_target(d.get("notify_target")),
            priority_checks=_as_str_list(d.get("priority_checks")),
            field_checklist=_as_str_list(d.get("field_checklist")),
            notice_subject=str(d.get("notice_subject", "") or "").strip(),
            notice_text=str(d.get("notice_text", "") or "").strip(),
            work_order_summary=str(d.get("work_order_summary", "") or "").strip(),
        )
