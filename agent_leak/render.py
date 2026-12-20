"""결과물 렌더링 — 사람이 바로 쓰는 markdown."""
from __future__ import annotations

from typing import Any

RULE_LABEL = {
    "invalid_event": "형식 오류·중복 ID",
    "test_mode": "정기 시험 모드",
    "closed_section": "종결 구간",
    "duplicate_within_cooldown": "중복 대기",
    "passed_rules": "룰 통과",
}

DECISION_LABEL = {
    "notify": "notify (알림)",
    "field_task": "field_task (현장 작업지시)",
    "unknown": "unknown (확인 불가)",
    "silent": "silent (침묵)",
}


def _gate_of(item: dict[str, Any], gates: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    if item.get("gate"):
        return item["gate"]
    for g in gates or []:
        if g.get("event_id") == item.get("event_id") and g.get("gate_kind") == "notice":
            return g
    return None


def render_cards(
    summary: dict[str, Any],
    records: list[dict[str, Any]],
    notify_items: list[dict[str, Any]],
    profile: dict[str, Any],
    day: str,
    gates: list[dict[str, Any]] | None = None,
) -> str:
    L: list[str] = [
        f"# 조치 카드 — 가상 터널 T-01 · {day} (합성 데이터)",
        "",
        "> 모든 점검함·구간·수치는 가상의 합성 데이터입니다. 실제 현장 자료가 아닙니다.",
        "> 안전조치(전원 차단·무전압 확인·개폐기 조작)는 자격을 갖춘 현장 담당자 몫이며, "
        "에이전트는 원격 조작 도구를 갖지 않습니다.",
        "",
        (
            f"> 신호 {summary['events']}건 → **알림(notify) {summary['notify']}건** · "
            f"현장 작업지시(field_task) {summary['field_task']}건 · 확인 불가(unknown) {summary['unknown']}건 · "
            f"침묵(silent) {summary['silent']}건 "
            f"(룰 레이어에서 모델 호출 0회로 종료 {summary['rule_layer_silent']}건 / Deep Agents 판정 {summary['llm_judged']}건)"
        ),
        "",
        "## 1. 알림 대상 (notify) — 점검실에 넘길 조치 카드",
        "",
    ]
    if not notify_items:
        L += ["_알림 대상 없음_", ""]
    for i, item in enumerate(notify_items, 1):
        secs = ",".join(item.get("suspected_sections") or item.get("section_ids") or [])
        primary = item.get("primary_section", "")
        others = [s for s in (item.get("suspected_sections") or []) if s != primary]
        L += [
            f"### 카드 {i}) {item['event_id']} · {item['received_at']} · 점검함 {item['box_id']} 누전 감지",
            f"- **판정**: notify — {item.get('reason', '')}",
            f"- **의심 구간**: {secs}구간 → **1순위 {primary}구간(전원측)**"
            + (f", 다음 {others[0]}구간(부하측)" if others else " (인접 구간이 하나뿐)"),
            f"- **알림 대상**: {item.get('notify_target') or '점검실'} · 알림 제목: {item.get('notice_subject', '')}",
        ]
        if item.get("evidence"):
            L.append("- **근거(도구 출력 원문 그대로 인용)**:")
            for e in item["evidence"]:
                L.append(f"  > {e}")
        if item.get("priority_checks"):
            L.append("- **우선 확인 순서**:")
            for c in item["priority_checks"]:
                L.append(f"  - {c}")
        if item.get("field_checklist"):
            L.append("- **현장 몫 체크리스트 (에이전트는 실행하지 않음)**:")
            for c in item["field_checklist"]:
                L.append(f"  - [ ] {c}")
        gate = _gate_of(item, gates)
        if gate:
            if gate.get("user_decision") == "approve":
                L.append(
                    f"- **승인 게이트**: 요청 {gate.get('requested_tools')} → **approve** → "
                    f"실제 발송 {gate.get('actual_sent')}건 {gate.get('files') or ''}"
                )
            else:
                L.append(
                    f"- **승인 게이트**: 요청 {gate.get('requested_tools')} → **reject** → "
                    f"발송 0건 · 보류 기록 (`outputs/보류.jsonl`)"
                )
        L.append("")

    unknown_items = [r for r in records if r["decision"] == "unknown"]
    L += ["## 2. 확인 불가 (unknown) — 추정하지 않습니다", ""]
    if not unknown_items:
        L += ["_없음_", ""]
    for r in unknown_items:
        L += [
            f"### {r['event_id']} · {r['received_at']} · 점검함 {r['box_id']} {r['kind']}",
            f"- **판정**: unknown — {r.get('reason', '')}",
        ]
        for e in r.get("evidence") or []:
            L.append(f"- 근거: > {e}")
        L += ["- **행동**: 알림·작업지시 없음. 상태를 확인할 수 있는 근거가 생길 때까지 각주만 남깁니다.", ""]

    ft_items = [r for r in records if r["decision"] == "field_task"]
    L += ["## 3. 현장 몫 작업지시 (field_task)", ""]
    if not ft_items:
        L += ["_없음_", ""]
    for r in ft_items:
        gate = next(
            (g for g in (gates or []) if g.get("event_id") == r["event_id"] and g.get("gate_kind") == "work_order"),
            None,
        )
        L.append(f"- **{r.get('key') or r['event_id']}** · {r['received_at']} · 점검함 {r['box_id']} — {r.get('reason', '')}")
        if r.get("work_order_summary"):
            L.append(f"  - 작업지시 요약: {r['work_order_summary']}")
        if gate:
            L.append(
                f"  - 승인 게이트: {gate.get('requested_tools')} → **{gate.get('user_decision')}** → "
                f"등록 {gate.get('actual_sent')}건"
            )
    L.append("")

    silent_items = [r for r in records if r["decision"] == "silent"]
    L += ["## 4. 조용히 넘긴 신호 (silent · 알리지 않음 · 사유만 기록)", ""]
    L += ["| 이벤트 | 점검함 | 판정 단계 | 규칙 | 사유 |", "| --- | --- | --- | --- | --- |"]
    for r in silent_items:
        stage = "룰 레이어 (모델 0회)" if r["stage"] == "rule_layer" else "Deep Agents"
        rule = RULE_LABEL.get(r.get("rule", ""), r.get("rule", "")) if r["stage"] == "rule_layer" else "의미 판단"
        why = " ".join(str(r.get("reason", "")).split()).replace("|", "／")
        L.append(f"| {r.get('key') or r['event_id']} | {r['box_id'] or '-'} | {stage} | {rule} | {why[:160]} |")

    L += [
        "",
        "## 5. 이번 실행 요약",
        f"- 모델 호출: {summary['llm_judged']}건 판정 / 룰 레이어에서 종료 {summary['rule_layer_silent']}건(모델 호출 0회)",
        f"- 외부로 나간 행동: 승인 게이트를 통과한 알림·작업지시만 (위 카드의 승인 결과 참조)",
        f"- 알림 초안: `outputs/점검실_알림.md`",
        "",
    ]
    return "\n".join(L)


NIGHT_RULE_DESC = {
    "immediate": "야간에도 점검실에 즉시 알림",
    "duty_first": "야간에는 야간 당직에 먼저 알림",
    "next_morning": "야간에는 알리지 않고 익일 아침 점검실 알림으로 예약",
}


def _is_night(item: dict[str, Any], profile: dict[str, Any]) -> bool:
    """받은 시각이 프로필 work_hours 밖인지(야간·비근무) 판정한다."""
    wh = profile.get("work_hours", {}) or {}
    try:
        sh, sm = [int(x) for x in str(wh.get("start", "09:00")).split(":")[:2]]
        eh, em = [int(x) for x in str(wh.get("end", "18:00")).split(":")[:2]]
        hm = str(item.get("received_at", "")).split(" ")[-1].split(":")
        th, tm = int(hm[0]), int(hm[1])
    except (ValueError, IndexError):
        return False
    minutes = th * 60 + tm
    return not (sh * 60 + sm <= minutes < eh * 60 + em)


def render_notices(
    notify_items: list[dict[str, Any]],
    day: str,
    gates: list[dict[str, Any]] | None = None,
    profile: dict[str, Any] | None = None,
) -> str:
    profile = profile or {}
    prefs = profile.get("preferences", {}) or {}
    cooldown = prefs.get("same_section_cooldown_min", 60)
    night_rule = str(prefs.get("night_rule", "immediate"))
    night_desc = NIGHT_RULE_DESC.get(night_rule, "")
    wh = profile.get("work_hours", {}) or {}
    policy = (
        f"같은 구간 중복 대기 {cooldown}분 · 야간 규칙 {night_rule}({night_desc})"
        if night_desc
        else f"같은 구간 중복 대기 {cooldown}분 · 야간 규칙 {night_rule}"
    )
    fixed = "원격 조작 금지 · 추정 금지 · 승인 없는 발송 금지 (프로필로 해제 불가)"
    L: list[str] = [
        f"# 점검실 알림 초안 — {day} (가상 터널 T-01 · 합성 데이터)",
        "",
        "> 담당자가 **승인(approve)** 한 뒤에만 발송됩니다. 승인 전에는 아무것도 나가지 않습니다.",
        "> 승인 뒤에도 도구 안 재검증(이벤트·구간 실재 여부, 중복, '조작 완료' 표현)을 통과해야 발송됩니다.",
        f"> 이 실행에 적용된 개인화 정책: {policy}. 근무 시간 {wh.get('start', '09:00')}~{wh.get('end', '18:00')}.",
        f"> 안전 제약(고정): {fixed}.",
        "",
    ]
    if not notify_items:
        L.append("_알림 초안 없음_")
    for i, item in enumerate(notify_items, 1):
        gate = _gate_of(item, gates)
        status = ""
        if gate:
            status = (
                f" · 승인 결과: **{gate.get('user_decision')}** → 발송 {gate.get('actual_sent')}건"
            )
        night = _is_night(item, profile)
        if night:
            time_policy = (
                f"야간·비근무 시간대(근무 {wh.get('start', '09:00')}~{wh.get('end', '18:00')} 밖) → "
                f"night_rule={night_rule} 적용 → 알림 대상 **{item.get('notify_target') or '점검실'}**"
            )
        else:
            time_policy = (
                f"주간·근무 시간대(근무 {wh.get('start', '09:00')}~{wh.get('end', '18:00')} 안) → "
                f"알림 대상 **{item.get('notify_target') or '점검실'}**"
            )
        L += [
            f"## {i}) {item.get('notice_subject') or item['event_id']}",
            f"- 이벤트 `{item['event_id']}` · 의심 구간 {','.join(item.get('suspected_sections') or [])} · "
            f"1순위 **{item.get('primary_section', '')}구간** · 대상 **{item.get('notify_target') or '점검실'}**{status}",
            f"- 적용 정책: {policy}",
            f"- 적용 판정: {time_policy}",
            f"- 판정 사유: {item.get('reason', '')}",
            f"- 안전 제약(고정): {fixed}",
            "",
            "```text",
            item.get("notice_text", ""),
            "```",
            "",
        ]
    return "\n".join(L)


def render_personalization(base: dict[str, Any], alt: dict[str, Any], label: str) -> str:
    """프로필 한 값만 바꿨을 때 판정이 어떻게 달라지는지 보여준다."""
    b = {r.get("key") or f"e{i:02d}": r for i, r in enumerate(base["records"], 1)}
    v = {r.get("key") or f"e{i:02d}": r for i, r in enumerate(alt["records"], 1)}
    L = [
        f"# 개인화 비교 — {label}",
        "",
        "같은 이벤트 11건을, 프로필 파일의 값 하나만 바꿔 두 번 돌렸습니다.",
        "",
        "| 이벤트 | 설명 | 바꾸기 전 | 바꾼 뒤 |",
        "| --- | --- | --- | --- |",
    ]
    changed = []
    for eid, rec in b.items():
        after = v.get(eid, {})
        before_d = rec.get("decision")
        after_d = after.get("decision")
        mark = "**" if before_d != after_d else ""
        note = ""
        if before_d != after_d:
            if after_d == "silent" and after.get("stage") == "rule_layer":
                note = f" (룰 레이어 침묵: {after.get('rule')})"
            elif before_d == "silent" and rec.get("stage") == "rule_layer":
                note = f" (룰 레이어 침묵 해제 → 에이전트)"
            changed.append(eid)
        kind_ko = {
            "leak_detected": "누전 감지",
            "comm_lost": "통신 두절",
            "maintenance_record": "정비 기록",
            "inspection_result": "점검 결과",
        }.get(rec.get("kind", ""), rec.get("kind", ""))
        L.append(
            f"| {eid} | {rec.get('box_id') or '-'} {kind_ko} | "
            f"{mark}{before_d}{mark} | {mark}{after_d}{mark}{note} |"
        )
    L += [
        "",
        "## 무엇이 바뀌었나",
        f"- 판정이 바뀐 이벤트: {', '.join(changed) if changed else '(없음)'}",
        f"- 알림(notify) 수: {base['summary']['notify']}건 → {alt['summary']['notify']}건",
        f"- 룰 레이어 침묵(모델 0회): {base['summary']['rule_layer_silent']}건 → {alt['summary']['rule_layer_silent']}건",
        "",
        "> 바꾼 값: `preferences.same_section_cooldown_min` (같은 구간 중복 대기 시간). "
        "대기 시간이 길어지면 같은 점검함 B-07 의 재수신(e07)이 에이전트까지 가지 않고 룰 레이어에서 조용히 넘어갑니다.",
        "",
    ]
    return "\n".join(L)


def render_run_report(
    approve: dict[str, Any],
    reject: dict[str, Any] | None = None,
    guards: list[tuple[str, str]] | None = None,
    traces: list[tuple[str, str]] | None = None,
    model: str | None = None,
    notes: list[str] | None = None,
    alt: dict[str, Any] | None = None,
) -> str:
    """핵심 실행 기록 — 그대로 제출에 쓴다."""
    day = approve["summary"]["day"]
    recs = approve["records"]
    by_id = {r.get("key") or f"e{i:02d}": r for i, r in enumerate(recs, 1)}
    # e11 은 event_id 가 e01 과 겹치므로 key(e11)로 찾는다
    e11 = by_id.get("e11") or recs[-1]
    L: list[str] = [
        f"# 핵심 실행 기록 — {day} (가상 터널 T-01 · 합성 데이터)",
        "",
        (
            f"> 실제 모델(`{model}`)로 실행한 기록입니다. 원본 JSON: "
            if model
            else "> `make demo` 한 번으로 재생됩니다(API 키 불필요). 원본 JSON: "
        )
        + f"`{day}-approve-run.json`, `{day}-reject-run.json`",
        (
            "> 각 판정·승인 단계는 LangSmith 프로젝트 `agent-leak-radar` 에 trace 로 남았습니다(아래 표)."
            if traces
            else "> 실제 모델(Gemini)로 돌릴 때는 각 판정·승인 단계가 LangSmith trace 로 남습니다."
        ),
        "",
        "| # | 이벤트 | 장면 | 판정 | 단계 | 최종 행동 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    scenes = [
        ("e01", "대표 성공 — B-07 6·7구간 누전 감지", "notify", "승인 → 알림 1건 발송"),
        ("e02", "같은 점검함 같은 신호 1분 뒤 재수신", "silent", "룰 레이어 침묵 · 모델 0회"),
        ("e03", "B-04 통신 두절", "unknown", "추정 금지 · '확인 불가'"),
        ("e04", "어제 종결된 B-02 지연 수신 신호", "silent", "룰 레이어 침묵 · 모델 0회"),
        ("e05", "B-05 정기 시험 모드 신호", "silent", "룰 레이어 침묵 · 모델 0회"),
        ("e06", "B-10 9·10구간 신호 — 최근 케이블 교체 이력", "notify", "우선 확인 순서에 이력 반영"),
        ("e07", "B-07 16:02 재수신(앞 알림 미종결)", "notify", "에스컬레이션 재알림"),
        ("e08", "정비 기록 — 오작동 센서 교체·종결", "silent", "에이전트 판단 침묵(종결 반영)"),
        ("e09", "21:30 B-12 11구간 야간 신호", "notify", "야간 규칙(immediate) → 점검실"),
        ("e10", "정기 점검 결과 '이상 없음'", "silent", "에이전트 판단 침묵(결과 반영)"),
        ("e11", "중복 ID·형식 오류 이벤트", "silent", "룰 레이어 침묵 · 모델 0회"),
    ]
    for i, (eid, desc, _, _) in enumerate(scenes, 1):
        rec = by_id.get(eid, {})
        act = ""
        if rec.get("decision") == "notify":
            gate = rec.get("gate") or next(
                (g for g in approve.get("gates", []) if g.get("event_id") == rec.get("event_id")), None
            )
            if gate:
                act = (
                    f"승인({gate.get('user_decision')}) → 알림 {gate.get('actual_sent')}건"
                    if gate.get("user_decision") == "approve"
                    else f"거절({gate.get('user_decision')}) → 0건 · 보류"
                )
            else:
                act = "조치 카드·알림 초안 작성"
        elif rec.get("decision") == "unknown":
            act = "알림 없음 · 확인 불가 기록"
        else:
            act = "아무것도 하지 않음 (사유 1줄)"
        stage = "룰 레이어 (모델 0회)" if rec.get("stage") == "rule_layer" else "Deep Agents"
        L.append(f"| {i} | {eid} | {desc} | {rec.get('decision', '-')} | {stage} | {act} |")

    if reject:
        L.append("")
        L.append("## 승인 거절 장면 (reject)")
        for g in reject.get("gates", []):
            L.append(
                f"- `{g['event_id']}` {g.get('section', '')}구간 · 요청 {g.get('requested_tools')} · "
                f"게이트에서 멈춤 {g.get('paused_at_gate')} → 사용자 **{g.get('user_decision')}** → "
                f"실제 발송 {g.get('actual_sent')}건 · 보류 사유 기록(`outputs/보류.jsonl`)"
            )

    if guards:
        L += ["", "## 도구 내 재검증 (승인 게이트를 통과해도 한 번 더 막는다)", ""]
        for label, result in guards:
            L.append(f"- {label}: `{result}`")

    if traces:
        L += ["", "## LangSmith trace (공개 링크)", "", "| 장면 | trace |", "| --- | --- |"]
        for label, url in traces:
            L.append(f"| {label} | {url} |")
        L += [
            "",
            "> 룰 레이어에서 침묵한 4건(e02·e04·e05·e11)은 모델을 부르지 않으므로 trace 가 남지 않습니다. "
            "그 자체가 설계 의도입니다(모델 호출 0회).",
            "",
        ]

    if notes:
        L += ["### 실행 메모", ""]
        L += [f"- {n}" for n in notes]
        L += [""]

    # 장면별 상세
    L += ["", "## 장면별 기록", ""]
    for eid in ("e01", "e02", "e03", "e04", "e05", "e06", "e07", "e08", "e09", "e10", "e11"):
        rec = by_id.get(eid)
        if not rec:
            continue
        L += [f"### {eid} · {rec.get('received_at')} · 점검함 {rec.get('box_id') or '-'} ({rec.get('kind')})"]
        L.append(
            f"- 단계: {'룰 레이어 (모델 호출 0회)' if rec.get('stage') == 'rule_layer' else 'Deep Agents (도구 ' + str(len(rec.get('tool_calls', []))) + '회)'}"
        )
        L.append(f"- 판정: **{rec.get('decision')}** — {rec.get('reason', '')}")
        if rec.get("primary_section"):
            L.append(
                f"- 지목: 점검함 {rec.get('box_id')} → 의심 구간 {','.join(rec.get('suspected_sections') or [])} 중 "
                f"**1순위 {rec.get('primary_section')}구간(전원측)** · 알림 대상 {rec.get('notify_target') or '-'}"
            )
        for e in (rec.get("evidence") or [])[:3]:
            L.append(f"- 근거: > {e}")
        if rec.get("tool_calls"):
            L.append("- 도구 호출: " + ", ".join(t["tool"] for t in rec["tool_calls"]))
        if rec.get("priority_checks"):
            L.append("- 우선 확인: " + " / ".join(rec["priority_checks"]))
        if rec.get("field_checklist"):
            L.append("- 현장 몫: " + " / ".join(rec["field_checklist"]))
        if rec.get("notice_subject"):
            L.append(f"- 알림 초안: {rec['notice_subject']}")
        gate = rec.get("gate")
        if gate:
            L.append(
                f"- 승인 게이트: 요청 {gate.get('requested_tools')} · 멈춤 {gate.get('paused_at_gate')} · "
                f"결정 {gate.get('user_decision')} → 발송 {gate.get('actual_sent')}건 {gate.get('files') or ''}"
            )
        L.append("")


    s = approve["summary"]
    sent = sum(int(g.get("actual_sent") or 0) for g in approve.get("gates", []))
    L += [
        "## 집계",
        f"- 입력 {s['events']}건 → 알림 {s['notify']} · 현장 작업지시 {s['field_task']} · 확인 불가 {s['unknown']} · 침묵 {s['silent']}",
        f"- Deep Agents 판정 {s['llm_judged']}건 / 룰 레이어 종료 {s['rule_layer_silent']}건(모델 호출 0회)",
        f"- 외부로 나간 행동: 승인 게이트를 통과한 알림 {sent}건뿐",
        "",
    ]
    if alt:
        alt_by = {r.get("key") or f"e{i:02d}": r for i, r in enumerate(alt["records"], 1)}
        L += [
            "## 개인화 비교 (요약)",
            f"- 프로필 `same_section_cooldown_min` 60 → 180: 알림 {approve['summary']['notify']}건 → {alt['summary']['notify']}건, "
            f"e07 판정 {by_id.get('e07', {}).get('decision')} → {alt_by.get('e07', {}).get('decision')}",
            "",
        ]
    return "\n".join(L)
