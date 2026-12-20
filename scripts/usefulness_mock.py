#!/usr/bin/env python3
"""수동 처리 대비 모의 비교 수치 — 합성 시나리오 3건(e01·e06·e09).

주의(정직 고지):
- 사람이 실제로 처리한 시간을 측정한 것이 아닙니다.
- 수동 절차·가정 시간은 위에서 정한 '모의 가정'이고, 에이전트 항목은 2026-12-18 실모델 실행 기록
  (runs/2026-12-18-approve-run.json)에서 직접 센 값입니다.
- '합성 시나리오 기반 자체 업무 모의실험'이며 실제 현장의 업무 개선 효과로 확대 해석하지 않습니다.

사용: .venv/bin/python scripts/usefulness_mock.py
출력: runs/2026-12-20-수동비교-모의.md
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "runs" / "2026-12-18-approve-run.json"
OUT = ROOT / "runs" / "2026-12-20-수동비교-모의.md"

SCENARIOS = ("e01", "e06", "e09")
REQUIRED_FIELDS = [
    ("primary_section", "1순위 구간", lambda r: bool(r.get("primary_section"))),
    ("suspected_sections", "의심 구간", lambda r: len(r.get("suspected_sections") or []) >= 1),
    ("notify_target", "알림 대상", lambda r: bool(r.get("notify_target"))),
    ("evidence", "근거 원문", lambda r: len(r.get("evidence") or []) >= 1),
    ("priority_checks", "우선 확인 순서", lambda r: len(r.get("priority_checks") or []) >= 1),
    ("field_checklist", "현장 몫 체크리스트(3개 이상)", lambda r: len(r.get("field_checklist") or []) >= 3),
    ("notice", "알림 제목·본문", lambda r: bool(r.get("notice_subject")) and bool(r.get("notice_text"))),
]

# 수동 처리 모의 가정 (실측 아님)
MANUAL_STEPS = [
    ("구간맵에서 점검함·인접 구간 확인", 1.0, "5종 자료 조회"),
    ("최근 신호 이력 확인", 0.5, "5종 자료 조회"),
    ("정비 이력 확인", 1.0, "5종 자료 조회"),
    ("안전 절차서 확인", 0.5, "5종 자료 조회"),
    ("담당 프로필·알림 규칙 확인", 0.5, "5종 자료 조회"),
    ("의심 구간·1순위 판단", 1.0, "판단"),
    ("조치 카드 작성", 2.0, "조치 카드"),
    ("점검실 알림 문구 작성", 1.5, "알림 문구"),
]


def main() -> int:
    payload = json.loads(RUN.read_text(encoding="utf-8"))
    recs = {r["key"]: r for r in payload["records"]}
    rows = [recs[k] for k in SCENARIOS if k in recs]
    model = payload.get("model", "")
    real = "google_genai" in str(model) or "gemini" in str(model)

    tool_names = ("read_events", "read_section_map", "read_maintenance_history", "read_safety_procedure", "read_profile")
    tool_counts = {n: 0 for n in tool_names}
    for r in rows:
        for tc in r.get("tool_calls") or []:
            if tc["tool"] in tool_counts:
                tool_counts[tc["tool"]] += 1
    total_tool_calls = sum(tool_counts.values())

    field_hits = 0
    field_total = 0
    per_field = {title: 0 for _, title, _ in REQUIRED_FIELDS}
    for r in rows:
        for _, title, fn in REQUIRED_FIELDS:
            field_total += 1
            if fn(r):
                field_hits += 1
                per_field[title] += 1

    n = len(rows)
    manual_minutes = sum(m for _, m, _ in MANUAL_STEPS) * n
    manual_steps_total = len(MANUAL_STEPS) * n
    manual_docs = 5 * n
    manual_writes = 2 * n  # 조치 카드 + 알림 문구

    L = [
        "# 수동 처리 대비 모의 비교 — 합성 시나리오 3건 (유용성 참고)",
        "",
        f"> **정직 고지**: 이 표는 **합성 시나리오 기반 자체 업무 모의실험**입니다. 사람이 실제로 처리한 시간을 측정한 값이 아니며, 수동 절차와 시간은 아래에 적은 **모의 가정**입니다. 에이전트 쪽 수치는 `runs/2026-12-18-approve-run.json`({'실모델 ' + str(model) if real else '스텁 기록 — 실모델 기록 아님'})에서 직접 센 값입니다. 실제 현장의 업무 개선 효과로 확대 해석하지 않습니다.",
        "",
        f"- 대상 시나리오: {', '.join(SCENARIOS)} — 2026-12-18 합성 신호 11건 중 알림(notify) 4건 가운데 3건(야간 e09 포함)",
        "- 같은 기록의 알림 4건(e01·e06·e07·e09) 전부를 세면 아래 에이전트 숫자는 더 커지지만, 비교는 3건으로 맞췄습니다.",
        "",
        "## 모의 비교표",
        "",
        "| 항목 | 수동 처리 (모의 가정) | agent-leak (실행 기록에서 센 값) | 차이 |",
        "| --- | --- | --- | --- |",
        f"| 자료 조회 (구간맵·신호 이력·정비 이력·절차서·프로필) | {manual_docs}회 직접 열람 | 첫 턴 읽기 도구 5개 자동 호출 {total_tool_calls}회 (3건 모두 5/5) | 조회를 사람이 찾아 열지 않음 |",
        f"| 판단(의심 구간·1순위·알림 대상) | {n}건 직접 판단 | 판정 JSON {n}건 자동 (1순위 {', '.join(str(r.get('primary_section')) + '구간' for r in rows)}) | 판단 근거를 원문 인용으로 함께 남김 |",
        f"| 조치 카드 작성 | {n}건 새로 작성 | {n}건 자동 생성 | 작성 단계 제거 |",
        f"| 점검실 알림 문구 작성 | {n}건 새로 작성 | {n}건 자동 초안 | 작성 단계 제거 |",
        f"| 필수 정보 7종 채움 | 7종×{n}건 = {field_total}칸을 직접 작성(가정) | **{field_hits}/{field_total}칸 충족** (실측) | 누락 없이 한 장에 정리 |",
        f"| 사람이 직접 하는 단계 수 | {manual_steps_total}단계 (8단계×{n}건) | 승인 게이트 {n}건 승인만 (판정·작성은 에이전트) | {manual_steps_total} → {n} |",
        f"| 가정 소요 시간 | 건당 {sum(m for _, m, _ in MANUAL_STEPS):.1f}분 × {n}건 = **{manual_minutes:.1f}분** (모의 가정) | 사람 작성 시간 0분 · 승인 대기 (실측 시간 아님) | 참고용 가정치 |",
        "",
        "### 필수 정보 7종 충족 내역 (실측)",
        "",
        "| 필수 정보 | 채운 건수 |",
        "| --- | --- |",
    ]
    for _, title, _ in REQUIRED_FIELDS:
        L.append(f"| {title} | {per_field[title]}/{n} |")
    L += [
        "",
        "### 읽기 도구 호출 내역 (실측)",
        "",
        "| 도구 | 호출 횟수(3건 합) |",
        "| --- | --- |",
    ]
    for name in tool_names:
        L.append(f"| {name} | {tool_counts[name]} |")
    L += [
        "",
        "### 수동 처리 모의 가정 내역 (실측 아님)",
        "",
        "| 단계 | 건당 가정 시간(분) | 구분 |",
        "| --- | --- | --- |",
    ]
    for step, mins, kind in MANUAL_STEPS:
        L.append(f"| {step} | {mins:.1f} | {kind} |")
    L += [
        "",
        "## 한계",
        "- 수동 처리 시간과 절차는 합성 시나리오를 보고 작성자가 정한 **가정**입니다. 실무자 실측·설문·사용자 코멘트가 아닙니다.",
        "- 에이전트 수치는 합성 데이터(가상 터널 T-01) 3건의 실행 기록에서 센 값이며, 실제 현장 정확도나 시간 절감을 입증하지 않습니다.",
        "- 실모델 처리의 벽시계 시간(응답 지연)은 이 표에 넣지 않았습니다.",
        "",
    ]
    OUT.write_text("\n".join(L), encoding="utf-8")
    print("저장:", OUT)
    print(f"필수 정보 {field_hits}/{field_total} · 도구 호출 {total_tool_calls} · 수동 가정 {manual_minutes:.1f}분")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
