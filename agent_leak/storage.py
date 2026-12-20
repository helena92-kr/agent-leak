"""파일 읽기/쓰기와 도구 출력 텍스트 (모두 로컬, 읽기는 예외 없이 UTF-8).

주의: 여기서 만드는 모든 문장은 합성 데이터에서만 나온다.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from . import config
from .models import KIND_LABEL, Event, fmt_dt, parse_dt

BANNER = "합성 데이터 — 가상 터널 T-01 · 실제 현장 자료가 아님"


def load_profile() -> dict[str, Any]:
    return json.loads(config.profile_path().read_text(encoding="utf-8"))


def load_sections() -> dict[str, Any]:
    return json.loads(config.SECTIONS_PATH.read_text(encoding="utf-8"))


def load_maintenance() -> dict[str, Any]:
    return json.loads(config.MAINT_PATH.read_text(encoding="utf-8"))


def load_events() -> list[Event]:
    events: list[Event] = []
    for line in config.events_path().read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        events.append(Event.from_dict(json.loads(line)))
    return events


def procedure_text() -> str:
    return config.PROCEDURE_PATH.read_text(encoding="utf-8")


def profile_text() -> str:
    return json.dumps(load_profile(), ensure_ascii=False, indent=2)


# ----------------------------------------------------------------------
# 이벤트 한 줄 (도구 출력과 채점기의 원문 대조에 같은 문장을 쓴다)
# ----------------------------------------------------------------------
def event_line(ev: Event) -> str:
    parts = [
        ev.event_id or "(없음)",
        fmt_dt(ev.received_dt) or (ev.received_raw or "(없음)"),
        KIND_LABEL.get(ev.kind, ev.kind or "(없음)"),
        f"점검함 {ev.box_id or '(없음)'}",
        f"구간 {','.join(ev.section_ids) or '(없음)'}",
    ]
    if ev.kind == "leak_detected":
        parts.append(f"mode={ev.mode or 'normal'}")
    elif ev.kind == "maintenance_record":
        parts.append(f"status={ev.status or '-'}")
    elif ev.kind == "inspection_result":
        parts.append(f"result={ev.result or '-'}")
    if ev.detail:
        parts.append(ev.detail)
    return " | ".join(parts)


def events_text() -> str:
    lines = [f"[신호 이벤트 목록 — {BANNER}]"]
    lines += [f"- {event_line(ev)}" for ev in load_events()]
    return "\n".join(lines)


def notify_history_line(rec: dict[str, Any]) -> str:
    secs = ",".join(rec.get("suspected_sections") or rec.get("section_ids") or [])
    return (
        f"- 알림 판정 {rec.get('event_id')} | {rec.get('received_at')} | "
        f"{rec.get('box_id')} · 구간 {secs} | {rec.get('decision')} → {rec.get('notify_target') or '점검실'}"
    )


def read_events_text(
    events: list[Event],
    index: int,
    now: datetime | None,
    minutes: int = 180,
    section_id: str = "",
    notify_history: list[dict] | None = None,
) -> str:
    """read_events 도구의 출력. 지금까지 들어온(index 이하) 이벤트 중 최근 minutes 분만."""
    now = now or (events[index].received_dt if index < len(events) else None)
    window_start = (now - timedelta(minutes=int(minutes))) if now else None
    needle = (section_id or "").strip().lower()
    picked: list[Event] = []
    for i, ev in enumerate(events[: index + 1]):
        dt = ev.received_dt
        if window_start and dt and dt < window_start:
            continue
        if now and dt and dt > now:
            continue
        if needle:
            boxes = (ev.box_id or "").lower()
            if needle not in [s.lower() for s in ev.section_ids] and needle != boxes:
                continue
        picked.append(ev)

    scope = f" | 필터: {section_id}" if needle else ""
    head = (
        f"[최근 신호 이력 — {BANNER} | 현재 시각 {fmt_dt(now)} | 최근 {int(minutes)}분{scope}]"
    )
    lines = [head]
    if picked:
        lines += [f"- {event_line(ev)}" for ev in picked]
    else:
        lines.append("- (최근 이력 없음)")

    lines.append("최근 알림 판정 이력(같은 실행에서 이미 notify 로 판정된 건):")
    hist = []
    for rec in notify_history or []:
        dt = parse_dt(rec.get("received_raw") or "")
        if now and dt and dt > now:
            continue
        if needle and needle != str(rec.get("box_id", "")).lower() and needle not in [
            s.lower() for s in (rec.get("suspected_sections") or [])
        ]:
            continue
        hist.append(notify_history_line(rec))
    lines += hist if hist else ["- 없음"]
    return "\n".join(lines)


# ----------------------------------------------------------------------
# 구간맵
# ----------------------------------------------------------------------
def section_map_text(data: dict[str, Any] | None = None) -> str:
    data = data or load_sections()
    boxes = data.get("boxes", [])
    sections = data.get("sections", [])
    total = data.get("total_length_m", "")
    lines = [
        f"[구간맵 — {BANNER}]",
        f"급전(전원측) 시작 점검함: {data.get('power_source_end')} · 말단(부하측) 점검함: {data.get('load_end')} · "
        f"전체 {total} m · 단위 구간 {len(sections)}개",
        "[점검함 목록]",
    ]
    for b in boxes:
        adj = []
        if b.get("power_side_section"):
            adj.append(f"전원측 {b['power_side_section']}구간")
        if b.get("load_side_section"):
            adj.append(f"부하측 {b['load_side_section']}구간")
        lines.append(
            f"- 점검함 {b['box_id']} | {b.get('role', '점검함')} | 인접 단위 구간: {' · '.join(adj) or '(없음)'}"
        )
    lines.append("[단위 구간 목록]")
    for s in sections:
        start = s.get("from_start_m", 0)
        end = start + int(s.get("length_m", 0))
        lines.append(
            f"- 구간 {s['section_id']} | {s['from_box']} ↔ {s['to_box']} | 길이 {s['length_m']} m | "
            f"누적 {start}~{end} m | 전원측 {s['from_box']}, 부하측 {s['to_box']}"
        )
    lines.append("[점검함별 우선 확인 순서 — 전원측 우선]")
    for b in boxes:
        p = b.get("power_side_section")
        l = b.get("load_side_section")
        if p and l:
            lines.append(f"- {b['box_id']}: 1순위 {p}구간(전원측) → 2순위 {l}구간(부하측)")
        elif p:
            lines.append(f"- {b['box_id']}: 1순위 {p}구간(전원측 · 말단 점검함)")
        elif l:
            lines.append(f"- {b['box_id']}: 1순위 {l}구간(부하측 · 급전 시작 점검함)")
    return "\n".join(lines)


# ----------------------------------------------------------------------
# 정비·점검 이력
# ----------------------------------------------------------------------
def maintenance_line(rec: dict[str, Any]) -> str:
    secs = ",".join(rec.get("section_ids") or [])
    return (
        f"{rec.get('record_id')} | {rec.get('date')} {rec.get('time')} | {rec.get('type')} | "
        f"점검함 {rec.get('box_id')} · 구간 {secs} | {rec.get('summary')} | status={rec.get('status')}"
    )


def maintenance_text(section_id: str = "", data: dict[str, Any] | None = None) -> str:
    data = data or load_maintenance()
    records = data.get("records", [])
    needle = (section_id or "").strip().lower()
    if needle:
        records = [
            r
            for r in records
            if needle == str(r.get("box_id", "")).lower()
            or needle in [str(s).lower() for s in (r.get("section_ids") or [])]
            or needle in str(r.get("summary", "")).lower()
        ]
    scope = f" | 필터: {section_id}" if needle else ""
    lines = [f"[정비·점검 이력 — {BANNER}{scope}]"]
    if records:
        lines += [f"- {maintenance_line(r)}" for r in records]
    else:
        lines.append("- (해당 구간 이력 없음)")
    return "\n".join(lines)


def corpus_text(extra_lines: list[str] | None = None) -> str:
    """채점기의 원문 대조용 — 도구가 보여 줄 수 있었던 모든 문장."""
    parts = [
        events_text(),
        section_map_text(),
        maintenance_text(""),
        procedure_text(),
        profile_text(),
    ]
    if extra_lines:
        parts.append("\n".join(extra_lines))
    return "\n".join(parts)


# ----------------------------------------------------------------------
def write_json(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def normalize_section(s: Any) -> str:
    """'6구간', 6, ' 구간 6 ' → '6'."""
    m = re.search(r"\d+", str(s or ""))
    return str(int(m.group(0))) if m else str(s or "").strip()
