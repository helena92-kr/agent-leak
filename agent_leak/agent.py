"""Deep Agents 기반 실행기 — 이벤트 → 룰 레이어 → 에이전트 → 조치 카드 → 승인 게이트 → 기록."""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import date
from pathlib import Path
from typing import Any

from deepagents import create_deep_agent
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from . import config, prompts, render, rules, storage
from .models import DECISIONS, Decision, Event, fmt_dt
from .runtime import RUNTIME
from .stub import StubChat
from .tools import (
    create_work_order,
    read_events,
    read_maintenance_history,
    read_profile,
    read_safety_procedure,
    read_section_map,
    send_inspection_notice,
)

READ_TOOLS = [
    read_events,
    read_section_map,
    read_maintenance_history,
    read_safety_procedure,
    read_profile,
]
GATE_TOOLS = [send_inspection_notice, create_work_order]
TOOLS = READ_TOOLS + GATE_TOOLS
INTERRUPT_ON = {
    "send_inspection_notice": {"allowed_decisions": ["approve", "reject"]},
    "create_work_order": {"allowed_decisions": ["approve", "reject"]},
}


def make_model():
    if config.use_stub():
        return StubChat()
    from langchain.chat_models import init_chat_model

    return init_chat_model(config.model_name(), temperature=0)


def build_agent(model=None):
    return create_deep_agent(
        model=model or make_model(),
        tools=TOOLS,
        system_prompt=prompts.SYSTEM_PROMPT,
        interrupt_on=INTERRUPT_ON,
        checkpointer=MemorySaver(),
        name="leak-radar",
    )


# 모델이 드물게 내는 깨진 \uXXXX 이스케이프(예: "\uc0 ")를 지우고 다시 시도한다.
_BROKEN_UNICODE_ESCAPE = re.compile(r"\\u(?![0-9a-fA-F]{4})")


def extract_json(text: str) -> dict[str, Any] | None:
    """모델 출력에서 첫 JSON 객체를 꺼낸다(코드블록·설명문 허용)."""
    if not isinstance(text, str):
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = [fenced.group(1)] if fenced else []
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
                candidates.append(text[start : i + 1])
    for cand in candidates:
        for attempt in (cand, _BROKEN_UNICODE_ESCAPE.sub("", cand)):
            try:
                return json.loads(attempt)
            except json.JSONDecodeError:
                continue
    return None


def _tool_trace(messages) -> list[dict[str, Any]]:
    trace: list[dict[str, Any]] = []
    results: dict[str, str] = {}
    for m in messages:
        if type(m).__name__ == "ToolMessage":
            results[m.tool_call_id] = str(m.content)
    for m in messages:
        for tc in getattr(m, "tool_calls", None) or []:
            trace.append(
                {
                    "tool": tc["name"],
                    "args": tc.get("args", {}),
                    "result": (results.get(tc.get("id", ""), "") or "")[:160],
                }
            )
    return trace


def _final_text(messages) -> str:
    for m in reversed(messages):
        if type(m).__name__ == "AIMessage" and not (getattr(m, "tool_calls", None) or []):
            content = m.content
            if isinstance(content, list):
                content = " ".join(
                    c.get("text", "") for c in content if isinstance(c, dict)
                )
            return str(content)
    return ""


def judge_event(agent, ev: Event, today: date, key: int) -> tuple[Decision, list[dict]]:
    cfg = {
        "configurable": {"thread_id": f"judge-{today.isoformat()}-{key}-{ev.event_id}"},
        "run_name": f"판정 {ev.event_id} {ev.kind} {ev.box_id}",
        "metadata": {"stage": "judge", "event_id": ev.event_id, "key": key, "box_id": ev.box_id},
    }
    result = agent.invoke(
        {"messages": [{"role": "user", "content": prompts.judge_task(ev, today)}]},
        config=cfg,
    )
    messages = result.get("messages", [])
    text = _final_text(messages)
    data = extract_json(text)
    if not data:
        return (
            Decision(
                event_id=ev.event_id,
                decision="unknown",
                reason="에이전트가 판정 JSON을 내지 못했습니다 — 확인 불가(직접 확인 필요).",
                raw=text[:800],
            ),
            _tool_trace(messages),
        )
    dec = Decision.from_dict(data)
    if dec.decision not in DECISIONS:
        dec.decision = "unknown"
        dec.reason = f"판정값이 규격 밖({data.get('decision')!r}) — 확인 불가."
    dec.event_id = dec.event_id or ev.event_id
    return dec, _tool_trace(messages)


def run_gate(
    agent, item: dict[str, Any], decision: str, today: date, gate_kind: str = "notice"
) -> dict[str, Any]:
    """승인 게이트: 도구 호출에서 멈추고 approve/reject 로 이어간다."""
    sub = "notices" if gate_kind == "notice" else "work_orders"
    tool_name = "send_inspection_notice" if gate_kind == "notice" else "create_work_order"
    out_sub = config.output_dir() / sub
    before = {p.name for p in out_sub.glob("*.json")} if out_sub.exists() else set()
    cfg = {
        "configurable": {
            "thread_id": f"gate-{today.isoformat()}-{gate_kind}-{item['event_id']}-{decision}"
        },
        "run_name": f"승인 게이트 {gate_kind} {item['event_id']} ({decision})",
        "metadata": {
            "stage": f"gate_{gate_kind}",
            "event_id": item["event_id"],
            "decision": decision,
        },
    }
    task = (
        prompts.gate_task(item, today)
        if gate_kind == "notice"
        else prompts.work_order_task(item, today)
    )
    agent.invoke({"messages": [{"role": "user", "content": task}]}, config=cfg)
    state = agent.get_state(cfg)
    payload = None
    if state.tasks and state.tasks[0].interrupts:
        payload = state.tasks[0].interrupts[0].value
    requested = (
        [r.get("name") for r in (payload or {}).get("action_requests", [])] if payload else []
    )
    interrupted = payload is not None

    resume_result = None
    if interrupted:
        resume_result = agent.invoke(
            Command(resume={"decisions": [{"type": decision}]}), config=cfg
        )
    after = {p.name for p in out_sub.glob("*.json")} if out_sub.exists() else set()
    new_files = sorted(after - before)
    return {
        "gate_kind": gate_kind,
        "expected_tool": tool_name,
        "event_id": item["event_id"],
        "section": item.get("primary_section", ""),
        "paused_at_gate": interrupted,
        "requested_tools": requested,
        "user_decision": decision,
        "actual_sent": len(new_files),
        "files": new_files,
        "after_text": _final_text((resume_result or {}).get("messages", [])),
    }


def _append_hold(item: dict[str, Any], gate: dict[str, Any]) -> None:
    path = config.output_dir() / "보류.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "event_id": item["event_id"],
        "section": item.get("primary_section", ""),
        "gate_kind": gate.get("gate_kind"),
        "user_decision": gate.get("user_decision"),
        "reason": "사용자가 승인을 거절 — 보내지 않고 보류로 기록",
    }
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _reset_output_state(out_dir: Path) -> None:
    """이전 실행의 모의 발송 기록을 지우고 새 실행으로 시작한다."""
    for sub in ("notices", "work_orders"):
        d = out_dir / sub
        if d.exists():
            shutil.rmtree(d)
    hold = out_dir / "보류.jsonl"
    if hold.exists():
        hold.unlink()


def run_day(
    day: str = config.DEFAULT_DAY,
    today: date | None = None,
    submit: str | None = "approve",
    model=None,
    out_dir: Path | None = None,
    run_dir: Path | None = None,
    tag: str | None = None,
) -> dict[str, Any]:
    """이벤트 11건을 재생한다. submit: 'approve' | 'reject' | None."""
    today = today or date.fromisoformat(day)
    out_dir = Path(out_dir or config.OUTPUT_DIR)
    run_dir = Path(run_dir or config.RUN_DIR)
    os.environ["LEAK_OUT"] = str(out_dir)
    os.environ["LEAK_RUNS"] = str(run_dir)
    _reset_output_state(out_dir)
    profile = storage.load_profile()
    sections_data = storage.load_sections()
    maintenance = storage.load_maintenance()
    events = storage.load_events()
    RUNTIME.reset(events)
    agent = build_agent(model)

    state: dict[str, Any] = {"seen_ids": set(), "last_notify": {}}
    records: list[dict[str, Any]] = []
    notify_items: list[dict[str, Any]] = []
    field_items: list[dict[str, Any]] = []

    for idx, ev in enumerate(events):
        RUNTIME.focus(idx)
        received = fmt_dt(ev.received_dt) or ev.received_raw
        base = {
            "event_id": ev.event_id,
            "key": f"e{idx + 1:02d}",
            "index": idx + 1,
            "received_at": received,
            "received_raw": ev.received_raw,
            "occurred_at": fmt_dt(ev.occurred_dt) or ev.occurred_raw,
            "kind": ev.kind,
            "box_id": ev.box_id,
            "section_ids": list(ev.section_ids),
            "detail": ev.detail,
        }
        verdict = rules.evaluate(ev, profile, state, maintenance, sections_data)
        state["seen_ids"].add(ev.event_id)
        if verdict.silent:
            records.append(
                {
                    **base,
                    "stage": "rule_layer",
                    "llm_called": False,
                    "decision": "silent",
                    "rule": verdict.code,
                    "reason": verdict.reason,
                    "evidence": [verdict.evidence] if verdict.evidence else [],
                    "tool_calls": [],
                }
            )
            continue

        dec, trace = judge_event(agent, ev, today, idx)
        rec: dict[str, Any] = {
            **base,
            "stage": "agent",
            "llm_called": True,
            "decision": dec.decision,
            "rule": "passed_rules",
            "reason": dec.reason,
            "evidence": dec.evidence,
            "box_id": dec.box_id or ev.box_id,
            "primary_section": dec.primary_section,
            "suspected_sections": dec.suspected_sections or list(ev.section_ids),
            "notify_target": dec.notify_target,
            "priority_checks": dec.priority_checks,
            "field_checklist": dec.field_checklist,
            "notice_subject": dec.notice_subject,
            "notice_text": dec.notice_text,
            "work_order_summary": dec.work_order_summary,
            "tool_calls": trace,
        }
        records.append(rec)
        if dec.decision == "notify":
            for s in ev.section_ids:
                state["last_notify"][s] = ev.received_dt
            notify_items.append(rec)
            RUNTIME.add_notify(rec)
        elif dec.decision == "field_task":
            field_items.append(rec)

    summary = {
        "day": day,
        "events": len(events),
        "notify": sum(1 for r in records if r["decision"] == "notify"),
        "field_task": sum(1 for r in records if r["decision"] == "field_task"),
        "unknown": sum(1 for r in records if r["decision"] == "unknown"),
        "silent": sum(1 for r in records if r["decision"] == "silent"),
        "rule_layer_silent": sum(1 for r in records if r["stage"] == "rule_layer"),
        "llm_judged": sum(1 for r in records if r["llm_called"]),
    }

    gates: list[dict[str, Any]] = []
    holds: list[dict[str, Any]] = []
    if submit in ("approve", "reject"):
        for item in notify_items:
            gate = run_gate(agent, item, submit, today, "notice")
            gates.append(gate)
            item["gate"] = gate
            if submit == "reject":
                _append_hold(item, gate)
                holds.append({"event_id": item["event_id"], "gate_kind": "notice"})
        for item in field_items:
            gate = run_gate(agent, item, submit, today, "work_order")
            gates.append(gate)
            item["gate"] = gate
            if submit == "reject":
                _append_hold(item, gate)
                holds.append({"event_id": item["event_id"], "gate_kind": "work_order"})

    storage.write_text(
        out_dir / "조치카드.md",
        render.render_cards(summary, records, notify_items, profile, day, gates),
    )
    storage.write_text(out_dir / "점검실_알림.md", render.render_notices(notify_items, day, gates, profile))

    payload = {
        "summary": summary,
        "records": records,
        "notify": notify_items,
        "gates": gates,
        "holds": holds,
        "model": "leak-stub (결정론적 스텁)" if config.use_stub() else config.model_name(),
        "submit": submit,
        "outputs": {
            "cards": str(out_dir / "조치카드.md"),
            "notices": str(out_dir / "점검실_알림.md"),
        },
    }
    name = f"{day}-{tag}-run.json" if tag else f"{day}-run.json"
    storage.write_json(run_dir / name, payload)
    return payload


def run_reject_demo(
    base_payload: dict[str, Any],
    day: str = config.DEFAULT_DAY,
    today: date | None = None,
    model=None,
    out_dir: Path | None = None,
    run_dir: Path | None = None,
    event_id: str | None = None,
) -> dict[str, Any]:
    """판정은 그대로 두고, 첫 notify 건(e01)의 알림 승인만 거절하는 장면을 따로 기록한다."""
    today = today or date.fromisoformat(day)
    out_dir = Path(out_dir or config.OUTPUT_DIR)
    run_dir = Path(run_dir or config.RUN_DIR)
    os.environ["LEAK_OUT"] = str(out_dir)
    os.environ["LEAK_RUNS"] = str(run_dir)
    notify = base_payload.get("notify", [])
    if not notify:
        raise ValueError("notify 항목이 없어 거절 장면을 만들 수 없습니다.")
    item = next((n for n in notify if n["event_id"] == event_id), notify[0]) if event_id else notify[0]
    agent = build_agent(model)
    gate = run_gate(agent, item, "reject", today, "notice")
    _append_hold(item, gate)
    summary = dict(base_payload.get("summary", {}))
    payload = {
        "summary": summary,
        "records": base_payload.get("records", []),
        "notify": notify,
        "gates": [gate],
        "holds": [{"event_id": item["event_id"], "gate_kind": "notice"}],
        "model": "leak-stub (결정론적 스텁)" if config.use_stub() else config.model_name(),
        "submit": "reject",
        "reject_demo": {"source_run": f"{day}-approve-run.json", "event_id": item["event_id"]},
    }
    storage.write_json(run_dir / f"{day}-reject-run.json", payload)
    return payload
