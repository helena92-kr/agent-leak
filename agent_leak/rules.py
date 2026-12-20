"""룰 레이어 — LLM을 부르기 전에 결정론적으로 끝내는 침묵 조건 4가지.

원칙: 여기서 침묵이 나오면 모델은 호출되지 않는다(비용 0, 외부 행동 0).
  ① 형식 오류·중복 이벤트 ID
  ② 정기 시험 모드 신호
  ③ 이미 종결된 구간의 지연 수신 신호
  ④ 같은 구간 중복 대기 시간 안의 재수신
여기서 못 잡는 의미 판단(통신 두절 → 확인 불가, 재수신 에스컬레이션, 정비·점검 기록의 종결 반영,
구간 지목과 우선 확인 순서, 알림 초안)은 Deep Agents가 맡는다.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from . import storage
from .models import KINDS, Event, RuleVerdict, parse_dt


def validate_event(ev: Event, sections_data: dict[str, Any]) -> list[str]:
    """이벤트 스키마 검사. 문제 목록을 돌려준다(비어 있으면 정상)."""
    problems: list[str] = []
    if not ev.event_id:
        problems.append("event_id 없음")
    if ev.received_dt is None:
        problems.append("received_at 형식 오류")
    if ev.kind not in KINDS:
        problems.append(f"알 수 없는 종류(kind={ev.kind or '없음'})")

    boxes = {b["box_id"]: b for b in sections_data.get("boxes", [])}
    known_sections = {s["section_id"] for s in sections_data.get("sections", [])}
    if not ev.box_id:
        problems.append("점검함(box_id) 정보 없음")
    elif ev.box_id not in boxes:
        problems.append(f"구간맵에 없는 점검함({ev.box_id})")

    if not ev.section_ids:
        problems.append("구간 정보 없음")
    else:
        for s in ev.section_ids:
            if s not in known_sections:
                problems.append(f"구간맵에 없는 구간({s})")
        if ev.box_id in boxes and not set(ev.section_ids) <= set(boxes[ev.box_id]["adjacent_sections"]):
            problems.append(
                f"점검함 {ev.box_id} 와 인접하지 않은 구간({','.join(ev.section_ids)})"
            )

    if ev.kind == "leak_detected" and ev.mode not in ("normal", "test"):
        problems.append(f"mode 형식 오류(mode={ev.mode})")
    return problems


def evaluate(
    ev: Event,
    profile: dict[str, Any],
    state: dict[str, Any],
    maintenance_data: dict[str, Any] | None = None,
    sections_data: dict[str, Any] | None = None,
) -> RuleVerdict:
    """침묵 조건 4가지. 해당 없으면 silent=False 로 에이전트에 넘긴다.

    state = {"seen_ids": set[str], "last_notify": {section_id: datetime}}
    """
    sections_data = sections_data or storage.load_sections()
    maintenance_data = maintenance_data or storage.load_maintenance()

    # ① 형식 오류 · 중복 이벤트 ID
    problems = validate_event(ev, sections_data)
    if ev.event_id and ev.event_id in state.get("seen_ids", set()):
        problems.append(f"이미 처리한 이벤트 ID({ev.event_id})와 중복")
    if problems:
        return RuleVerdict(
            silent=True,
            code="invalid_event",
            reason="형식 오류 — " + "; ".join(problems),
            evidence=(
                f"event_id={ev.event_id or '(없음)'}, box_id={ev.box_id or '(없음)'}, "
                f"sections={','.join(ev.section_ids) or '(없음)'}"
            ),
        )

    # ② 정기 시험 모드 신호
    if ev.kind == "leak_detected" and (ev.mode == "test" or "시험 모드" in ev.detail):
        return RuleVerdict(
            silent=True,
            code="test_mode",
            reason="정기 시험 모드 신호입니다 — 실제 누전 신호가 아니므로 알리지 않습니다.",
            evidence=storage.event_line(ev),
        )

    if ev.kind == "leak_detected":
        occurred = ev.occurred_dt

        # ③ 이미 종결된 구간의 지연 수신 신호
        for rec in maintenance_data.get("records", []):
            if rec.get("status") != "closed":
                continue
            if not (set(rec.get("section_ids") or []) & set(ev.section_ids)):
                continue
            closed_at = parse_dt(rec.get("closed_at"))
            if closed_at and occurred and occurred <= closed_at:
                return RuleVerdict(
                    silent=True,
                    code="closed_section",
                    reason=(
                        f"{rec.get('date')} {rec.get('time')} 이미 종결된 구간의 지연 수신 신호입니다 — "
                        f"{rec.get('summary')}"
                    ),
                    evidence=storage.maintenance_line(rec),
                )

        # ④ 같은 구간 중복 대기 시간 안의 재수신
        cooldown = int(profile.get("preferences", {}).get("same_section_cooldown_min", 60))
        last = state.get("last_notify", {})
        for s in ev.section_ids:
            prev: datetime | None = last.get(s)
            if prev and ev.received_dt:
                gap = (ev.received_dt - prev).total_seconds() / 60.0
                if 0 <= gap < cooldown:
                    return RuleVerdict(
                        silent=True,
                        code="duplicate_within_cooldown",
                        reason=(
                            f"같은 {s}구간의 최근 알림({prev.strftime('%H:%M')}) 뒤 "
                            f"{int(gap)}분 만의 재수신입니다 — 중복 대기 {cooldown}분 안이라 조용히 넘깁니다."
                        ),
                        evidence=f"최근 알림 {prev.strftime('%H:%M')} · 구간 {s} · 대기 기준 {cooldown}분",
                    )

    return RuleVerdict(silent=False)
