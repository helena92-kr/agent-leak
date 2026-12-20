"""API 키 없이 전체 흐름을 재현하는 결정론적 스텁 모델.

주의: 이 스텁은 LLM 판단의 '대체물'이 아니라, 키가 없는 환경에서
파이프라인(도구 호출·룰 레이어·승인 게이트·기록)을 그대로 돌려보기 위한 대역이다.
판단 자체는 도구 출력 문장에서 읽어낸 값으로 하며, 실제 모델을 붙이면 이 파일은 쓰이지 않는다.
"""
from __future__ import annotations

import json
import re
from typing import Any, List

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

READ_TOOL_NAMES = (
    "read_events",
    "read_section_map",
    "read_maintenance_history",
    "read_safety_procedure",
    "read_profile",
)


def _json_from_task(text: str) -> dict[str, Any]:
    depth = 0
    start = -1
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                try:
                    return json.loads(text[start : i + 1])
                except json.JSONDecodeError:
                    start = -1
    return {}


def _lines(text: str) -> list[str]:
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip()]


def _first_line(text: str, *needles: str) -> str:
    for ln in _lines(text):
        if all(n in ln for n in needles):
            return ln
    return ""


def _parse_hm(s: str, default: tuple[int, int]) -> tuple[int, int]:
    m = re.match(r"^(\d{1,2}):(\d{2})", str(s or "").strip())
    return (int(m.group(1)), int(m.group(2))) if m else default


def _primary_section(section_map: str, box: str) -> str:
    line = _first_line(section_map, f"- {box}:")
    m = re.search(r"1순위\s*(\d+)구간", line or "")
    return m.group(1) if m else ""


def _section_line(section_map: str, section: str) -> str:
    return _first_line(section_map, f"- 구간 {section} |")


def _maint_sections(line: str) -> list[str]:
    m = re.search(r"구간\s*([0-9,]+)\s*\|", line)
    return m.group(1).split(",") if m else []


def _related_maintenance(maint_text: str, sections: list[str]) -> list[str]:
    out = []
    for ln in _lines(maint_text):
        if not ln.startswith("- m"):
            continue
        if set(_maint_sections(ln)) & set(sections):
            out.append(ln)
    return out


def _prior_same_box(events_text: str, box: str) -> list[str]:
    out = []
    in_hist = False
    for ln in _lines(events_text):
        if ln.startswith("최근 알림 판정 이력"):
            in_hist = True
            continue
        if in_hist and ln.startswith("- 알림 판정") and f"| {box} · " in ln:
            out.append(ln)
    return out


def _event_line(events_text: str, event_id: str, box: str) -> str:
    for ln in _lines(events_text):
        if ln.startswith(f"- {event_id} |") and f"점검함 {box} " in ln + " ":
            return ln
    return ""


def _hhmm(received_at: str) -> str:
    m = re.search(r"T(\d{2}:\d{2})", str(received_at or ""))
    return m.group(1) if m else ""


def _decide(event: dict[str, Any], outs: dict[str, str]) -> dict[str, Any]:
    kind = str(event.get("kind", ""))
    eid = str(event.get("event_id", ""))
    box = str(event.get("box_id", ""))
    sections = [str(s) for s in (event.get("section_ids") or [])]
    ev_line = _event_line(outs.get("read_events", ""), eid, box)
    proc = outs.get("read_safety_procedure", "")
    base = {
        "event_id": eid,
        "evidence": [ev_line] if ev_line else [],
        "box_id": box,
        "primary_section": "",
        "suspected_sections": sections,
        "notify_target": "",
        "priority_checks": [],
        "field_checklist": [],
        "notice_subject": "",
        "notice_text": "",
        "work_order_summary": "",
    }

    # 통신 두절 → 추정하지 않고 unknown
    if kind == "comm_lost":
        comm_line = _first_line(proc, "통신 두절 점검함")
        return {
            **base,
            "decision": "unknown",
            "reason": f"점검함 {box} 통신 두절 — 현재 상태를 확인할 수 없습니다(확인 불가). 추정하지 않습니다.",
            "evidence": [x for x in (ev_line, comm_line) if x],
        }

    # 정비·점검 기록 → 현장 작업 요청이 아니면 silent
    if kind == "maintenance_record":
        detail = str(event.get("detail", ""))
        if any(k in detail for k in ("요청", "조작 필요", "작업지시")):
            return {
                **base,
                "decision": "field_task",
                "reason": "현장 작업 요청 기록 — 사람이 직접 처리할 작업지시로 넘깁니다.",
                "primary_section": sections[0] if sections else "",
                "work_order_summary": f"현장 작업 요청: {detail}",
            }
        return {
            **base,
            "decision": "silent",
            "reason": f"{detail} · 알림 대상이 아닌 정비·조치 기록이므로 침묵합니다(종결 반영).",
        }

    if kind == "inspection_result":
        res = str(event.get("result", "") or "이상 없음")
        return {
            **base,
            "decision": "silent",
            "reason": f"정기 점검 결과 '{res}' 입력 — 알릴 이상 없습니다(결과 반영).",
        }

    # 누전 감지 신호 → notify
    smap = outs.get("read_section_map", "")
    primary = _primary_section(smap, box) or (sections[0] if sections else "")
    others = [s for s in sections if s != primary]
    sec_line = _section_line(smap, primary)
    proc_power = _first_line(proc, "전원측(급전 방향)에 가까운 구간부터")
    related = _related_maintenance(outs.get("read_maintenance_history", ""), sections)
    prior = _prior_same_box(outs.get("read_events", ""), box)
    closed_related = [ln for ln in related if "status=closed" in ln]
    escalation = bool(prior) and not closed_related

    profile: dict[str, Any] = {}
    try:
        profile = json.loads(outs.get("read_profile", "{}") or "{}")
    except json.JSONDecodeError:
        profile = {}
    wh = profile.get("work_hours", {}) or {}
    sh, sm = _parse_hm(wh.get("start", "09:00"), (9, 0))
    eh, em = _parse_hm(wh.get("end", "18:00"), (18, 0))
    time_part = _hhmm(event.get("received_at", ""))
    th, tm = _parse_hm(time_part, (12, 0))
    within = (sh * 60 + sm) <= (th * 60 + tm) < (eh * 60 + em)
    night_rule = str((profile.get("preferences", {}) or {}).get("night_rule", "immediate"))
    night = not within
    if night:
        target = {"immediate": "점검실", "duty_first": "야간 당직", "next_morning": "점검실(익일 아침)"}.get(
            night_rule, "점검실"
        )
    else:
        target = "점검실"

    ev_disp = ""
    m = re.match(r"- \S+ \| ([0-9:\- ]+) \|", ev_line or "")
    if m:
        ev_disp = m.group(1).strip()
    ev_disp = ev_disp or str(event.get("received_at", ""))

    reason_parts: list[str] = []
    if escalation:
        reason_parts.append(
            f"같은 점검함 {box}의 이전 알림 판정 뒤 종결 기록 없이 재수신 — 에스컬레이션으로 {primary}구간 재알림을 요청합니다."
        )
    else:
        reason_parts.append(
            f"점검함 {box} 누전 감지 신호 — 인접 구간 {'·'.join(sections)} 중 전원측 {primary}구간을 1순위 의심 구간으로 지목합니다."
        )
    if related and not escalation:
        summary = related[0].split(" | ")[4] if len(related[0].split(" | ")) > 4 else related[0]
        reason_parts.append(f"최근 이력({summary})을 반영해 {primary}구간 접속부를 먼저 확인합니다.")
    if night:
        reason_parts.append(f"야간·비근무 시간 신호 — night_rule={night_rule} 에 따라 {target}로 알림합니다.")

    checks: list[str] = ["① 현장 도착·안전조치(전원 차단·무전압 확인) — 현장 자격자 몫"]
    if related and not escalation:
        summary = related[0].split(" | ")[4] if len(related[0].split(" | ")) > 4 else related[0]
        checks.append(f"② 최근 이력 반영({summary}) — {primary}구간 교체·점검 부위부터 확인")
        if others:
            checks.append(f"③ 부하측 {others[0]}구간 확인")
    else:
        checks.append(f"② 전원측 {primary}구간 절연 상태·접속부 확인")
        if others:
            checks.append(f"③ 부하측 {others[0]}구간 확인")
        else:
            checks.append(f"③ 말단 점검함 인접 구간이 하나뿐 — {primary}구간 집중 확인")

    field = [
        "① 현장 도착·접근로 안전 확인 후 안전조치(전원 차단·무전압 확인) — 현장 자격자 몫",
        f"② {primary}구간 개폐기·차단기 조작은 자격자 승인 절차에 따라 현장에서 직접",
        "③ 확인 결과(조치·미조치)를 점검실에 회신",
    ]

    hm = _hhmm(event.get("received_at", ""))
    subj_prefix = "[야간] " if night else ""
    if escalation:
        subject = f"{subj_prefix}[재수신·에스컬레이션][누전 의심] {box} {primary}구간 우선 — 단위 구간 {','.join(sections)} ({hm} 재수신)"
    else:
        subject = f"{subj_prefix}[누전 의심] {box} {primary}구간 우선 확인 — 단위 구간 {','.join(sections)} ({hm} 신호)"

    sec_disp = f"{','.join(sections)} → 1순위 {primary}구간(전원측)"
    if others:
        sec_disp += f", 다음 {others[0]}구간(부하측)"
    notice_lines = [
        "점검실 알림 초안 — 승인 후 발송",
        f"• 신호: {ev_disp} 점검함 {box} 누전 감지 ({eid})" + (" · 재수신(앞선 알림 미종결)" if escalation else ""),
        f"• 의심 구간: {sec_disp}",
        f"• 우선 확인: 현장 도착·안전조치(전원 차단·무전압 확인)는 현장 자격자 몫 → {primary}구간 절연 상태·접속부 확인",
        "• 현장 몫: 해당 구간 개폐기·차단기 조작은 자격자 승인 절차로 현장에서 직접 (원격 조작 불가)",
    ]
    if related and not escalation:
        summary = related[0].split(" | ")[4] if len(related[0].split(" | ")) > 4 else related[0]
        notice_lines.append(f"• 참고 이력: {summary}")
    if night:
        notice_lines.append(f"• 야간 규칙: night_rule={night_rule} → {target} 알림")
    notice_lines.append("• 회신: 확인 결과(조치·미조치)를 점검실에 회신해 주세요.")

    evidence = [x for x in (ev_line, sec_line, proc_power) if x]
    if related and not escalation:
        evidence.append(related[0])

    return {
        **base,
        "decision": "notify",
        "reason": " ".join(reason_parts),
        "evidence": evidence,
        "primary_section": primary,
        "notify_target": target,
        "priority_checks": checks,
        "field_checklist": field,
        "notice_subject": subject,
        "notice_text": "\n".join(notice_lines),
    }


class StubChat(BaseChatModel):
    """판정: ①읽기 도구 5개 호출 → ②판정 JSON.  승인 단계: 게이트 도구 1개 호출 → 마무리."""

    model_name: str = "leak-stub"
    call_count: int = 0

    @property
    def _llm_type(self) -> str:
        return "leak-stub"

    def bind_tools(self, tools, **kwargs):  # Deep Agents 가 요구
        return self

    def _generate(
        self,
        messages: List[BaseMessage],
        stop=None,
        run_manager=None,
        **kwargs,
    ) -> ChatResult:
        self.call_count += 1
        return ChatResult(generations=[ChatGeneration(message=self._respond(messages))])

    # ------------------------------------------------------------------
    def _respond(self, messages: List[BaseMessage]) -> AIMessage:
        human = next(
            (m for m in reversed(messages) if type(m).__name__ == "HumanMessage"), None
        )
        task = human.content if human is not None else ""
        task = task if isinstance(task, str) else json.dumps(task, ensure_ascii=False)
        payload = _json_from_task(task)
        tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
        called = [tc for m in messages if isinstance(m, AIMessage) for tc in (m.tool_calls or [])]

        if "MODE=GATE" in task or "MODE=WORK_ORDER" in task:
            gate = "MODE=GATE" in task
            tool_name = "send_inspection_notice" if gate else "create_work_order"
            item = payload.get("item", {})
            if not any(tc["name"] == tool_name for tc in called):
                if gate:
                    args = {
                        "event_id": item.get("event_id", ""),
                        "section": str(item.get("section", "")),
                        "notice_text": item.get("notice_text", ""),
                    }
                else:
                    args = {
                        "event_id": item.get("event_id", ""),
                        "section": str(item.get("section", "")),
                        "summary": item.get("summary", ""),
                    }
                return AIMessage(
                    content="",
                    tool_calls=[{"name": tool_name, "args": args, "id": "gate-1"}],
                )
            last = next(
                (str(m.content) for m in reversed(tool_msgs) if (m.name or "") == tool_name),
                "",
            )
            if "rejected" in last:
                return AIMessage(
                    content="승인이 거절되어 보내지 않았습니다. 보류로 기록합니다."
                    if gate
                    else "승인이 거절되어 작업지시를 등록하지 않았습니다. 보류로 기록합니다."
                )
            prefix = "승인되어 처리했습니다." if "rejected" not in last else ""
            return AIMessage(content=f"{prefix} {last}".strip())

        # 판정 모드
        if not all(any(tc["name"] == n for tc in called) for n in READ_TOOL_NAMES):
            return AIMessage(
                content="",
                tool_calls=[
                    {"name": "read_events", "args": {}, "id": "t1"},
                    {"name": "read_section_map", "args": {}, "id": "t2"},
                    {"name": "read_maintenance_history", "args": {}, "id": "t3"},
                    {"name": "read_safety_procedure", "args": {}, "id": "t4"},
                    {"name": "read_profile", "args": {}, "id": "t5"},
                ],
            )

        outs: dict[str, str] = {}
        for n in READ_TOOL_NAMES:
            outs[n] = next(
                (str(m.content) for m in reversed(tool_msgs) if (m.name or "") == n), ""
            )
        decision = _decide(payload.get("event", {}), outs)
        return AIMessage(content=json.dumps(decision, ensure_ascii=False))
