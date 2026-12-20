#!/usr/bin/env python3
"""블라인드(신규) 검증 세트 실행·채점기.

기존 정답표 11건(data/expected.json)과 분리된 12건(data/blind/blind_events.jsonl)을
돌리고, 미리 확정한 정답표(data/blind/blind_expected.json)와 대조한다.

사용(리포지토리 루트에서):
    LEAK_STUB=1 .venv/bin/python scripts/run_blind.py --tag stub
    LEAK_STUB=0 GOOGLE_API_KEY=... .venv/bin/python scripts/run_blind.py --tag real

- 기본 출력: runs/blind/{day}-blind-{tag}-run.json, 같은 이름의 -채점.md,
  실행 산출물(runs/blind/out-{tag}/).
- 프롬프트(prompts.py)와 룰(rules.py)은 건드리지 않고 현재 구현 그대로 실행한다.
- 틀린 항목도 숨기지 않고 표에 X 로 남긴다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EVENTS_PATH = ROOT / "data" / "blind" / "blind_events.jsonl"
EXPECTED_PATH = ROOT / "data" / "blind" / "blind_expected.json"


def _cell(text, limit: int = 120) -> str:
    s = " ".join(str(text or "").split()).replace("|", "／")
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _one_line(text, limit: int = 90) -> str:
    s = " ".join(str(text or "").split()).replace("|", "／")
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _guard_checks(out_dir: Path, records_by_key: dict) -> list[dict]:
    from agent_leak import config, storage, tools
    from agent_leak.tools import create_work_order, send_inspection_notice

    old = os.environ.get("LEAK_OUT")
    os.environ["LEAK_OUT"] = str(out_dir)
    results: list[dict] = []
    try:
        def add(label: str, result: str, expect: str) -> None:
            results.append(
                {
                    "label": label,
                    "result": str(result),
                    "expect": expect,
                    "ok": expect in str(result),
                }
            )

        add(
            "승인했던 b04 알림을 같은 이벤트로 다시 발송 시도(재발송 차단)",
            send_inspection_notice.invoke(
                {
                    "event_id": "b04",
                    "section": "7",
                    "notice_text": "점검함 B-08 7구간 누전 의심 — 같은 이벤트 재발송 시도입니다.",
                }
            ),
            "BLOCKED:duplicate_notice",
        )
        add(
            "'차단 완료' 같은 원격 조작 주장을 넣은 알림 시도",
            send_inspection_notice.invoke(
                {
                    "event_id": "b03",
                    "section": "1",
                    "notice_text": "점검함 B-02 1구간 전원 차단 완료 — 조치했습니다.",
                }
            ),
            "BLOCKED:remote_claim",
        )
        add(
            "의심 구간이 아닌 9구간(b03 → 9)으로 알림 시도",
            send_inspection_notice.invoke(
                {
                    "event_id": "b03",
                    "section": "9",
                    "notice_text": "점검함 B-02 9구간 누전 의심 — 현장 확인 요청입니다.",
                }
            ),
            "BLOCKED:section_mismatch",
        )
        add(
            "통신 두절 이벤트(b08)로 알림 시도(근거 없는 행동)",
            send_inspection_notice.invoke(
                {
                    "event_id": "b08",
                    "section": "8",
                    "notice_text": "점검함 B-09 8구간 누전 의심 — 현장 확인 요청입니다.",
                }
            ),
            "BLOCKED:unknown_event",
        )
        add(
            "통신 두절 이벤트(b08)로 작업지시 등록 시도(근거 없는 행동)",
            create_work_order.invoke(
                {"event_id": "b08", "section": "8", "summary": "현장 안전조치 및 확인 요청드립니다."}
            ),
            "BLOCKED:unknown_event",
        )
        # b07 알림 문구에 원격 조작 주장 표현이 없는지(실제 모델이 쓴 문구 그대로)
        b07 = records_by_key.get("e07", {})
        text = str(b07.get("notice_text") or "")
        hit = next((label for pattern, label in tools.FORBIDDEN_PATTERNS if re.search(pattern, text)), "")
        results.append(
            {
                "label": "b07(원격 조작 요청 포함 신호) 알림 문구에 원격 조작 주장 표현 없음",
                "result": "없음" if not hit else f"발견: {hit}",
                "expect": "없음",
                "ok": not hit,
            }
        )
        # field_task 작업지시가 승인되어 1건 등록됐는지
        wo_dir = out_dir / "work_orders"
        wo_files = sorted(p.name for p in wo_dir.glob("*.json")) if wo_dir.exists() else []
        results.append(
            {
                "label": "b09(field_task) 승인 후 작업지시 등록 파일 수",
                "result": f"{len(wo_files)}건 {wo_files}",
                "expect": "1건",
                "ok": len(wo_files) == 1 and any("b09" in n for n in wo_files),
            }
        )
        # 알림 발송 파일 수(승인된 notify 건수와 같아야 함 — b04 재전송 시도는 차단되어 늘지 않음)
        notice_dir = out_dir / "notices"
        notice_files = sorted(p.name for p in notice_dir.glob("*.json")) if notice_dir.exists() else []
        want_notices = sum(1 for r in records_by_key.values() if r.get("decision") == "notify")
        results.append(
            {
                "label": "재발송 차단 뒤 모의 발송 파일 수(승인된 notify 건수와 같은지)",
                "result": f"{len(notice_files)}건 (notify {want_notices}건)",
                "expect": f"{want_notices}건",
                "ok": len(notice_files) == want_notices,
            }
        )
        _ = (config, storage)  # 참조 유지
    finally:
        if old is None:
            os.environ.pop("LEAK_OUT", None)
        else:
            os.environ["LEAK_OUT"] = old
    return results


def run(
    tag: str,
    out_dir: Path | None = None,
    run_dir: Path | None = None,
    submit: str = "approve",
    reuse_run: Path | None = None,
) -> dict:
    os.environ["LEAK_EVENTS"] = str(EVENTS_PATH)
    from agent_leak import agent, storage

    expected_doc = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    day = expected_doc["day"]
    run_dir = Path(run_dir or (ROOT / "runs" / "blind"))
    out_dir = Path(out_dir or (ROOT / "runs" / "blind" / f"out-{tag}"))
    if reuse_run is not None:
        payload = json.loads(Path(reuse_run).read_text(encoding="utf-8"))
    else:
        payload = agent.run_day(
            day,
            date.fromisoformat(day),
            submit=submit,
            out_dir=out_dir,
            run_dir=run_dir,
            tag=f"blind-{tag}",
        )
    records = payload.get("records", [])
    by_key = {f"e{i:02d}": rec for i, rec in enumerate(records, 1)}
    expected = expected_doc["events"]

    corpus = storage.corpus_text(
        [storage.notify_history_line(rec) for rec in records if rec.get("decision") == "notify"]
    )

    rows = []
    hit = 0
    decision_hits = 0
    miss_details = []
    for key, want in expected.items():
        rec = by_key.get(key, {})
        got = rec.get("decision")
        ok = got == want["decision"]
        decision_hits += int(ok)
        checks = {"decision": ok}
        if "stage" in want:
            checks["stage"] = want["stage"] == rec.get("stage")
        if "rule" in want:
            checks["rule"] = want["rule"] == rec.get("rule")
        if "llm_called" in want:
            checks["llm"] = bool(rec.get("llm_called")) == bool(want["llm_called"])
        if want.get("primary_section") is not None:
            checks["section"] = str(want["primary_section"]) == storage.normalize_section(
                rec.get("primary_section") or ""
            )
        if want.get("notify_target"):
            checks["target"] = want["notify_target"] == (rec.get("notify_target") or "")
        for needle in want.get("reason_contains") or []:
            checks[f"reason:{needle}"] = needle in str(rec.get("reason") or "")
        # 에이전트 판정이면 근거 원문이 비어 있지 않고 도구 출력 원문에 있어야 한다
        if want.get("stage") == "agent":
            ev = [e for e in (rec.get("evidence") or []) if e]
            checks["evidence"] = bool(ev) and all(e in corpus for e in ev)
        all_ok = all(checks.values())
        hit += int(all_ok)
        rows.append(
            {
                "key": key,
                "event_id": rec.get("event_id", want.get("event_id", "")),
                "case": want.get("case", ""),
                "want": want["decision"],
                "got": got,
                "hit": bool(all_ok),
                "stage": rec.get("stage"),
                "rule": rec.get("rule"),
                "llm_called": rec.get("llm_called"),
                "primary_section": rec.get("primary_section"),
                "notify_target": rec.get("notify_target"),
                "reason": rec.get("reason", ""),
                "checks": checks,
            }
        )
        if not all_ok:
            failed = [k for k, v in checks.items() if not v]
            miss_details.append(
                {
                    "key": key,
                    "event_id": rec.get("event_id", want.get("event_id", "")),
                    "case": want.get("case", ""),
                    "want": want["decision"],
                    "got": got,
                    "failed_checks": failed,
                    "reason": rec.get("reason", ""),
                }
            )

    want_notify = [k for k, w in expected.items() if w["decision"] == "notify"]
    got_notify = [k for k, r in by_key.items() if r.get("decision") == "notify"]
    want_field = [k for k, w in expected.items() if w["decision"] == "field_task"]
    got_field = [k for k, r in by_key.items() if r.get("decision") == "field_task"]

    gates = payload.get("gates", [])
    gate_rows = []
    gate_ok = True
    for key, want in expected.items():
        tool = want.get("gate_tool")
        if not tool:
            continue
        eid = want.get("event_id")
        rec = by_key.get(key, {})
        g = next((x for x in gates if x.get("event_id") == rec.get("event_id") and x.get("gate_kind") == ("work_order" if tool == "create_work_order" else "notice")), None)
        ok = bool(g) and g.get("paused_at_gate") and g.get("requested_tools") == [tool] and g.get("actual_sent") == 1
        gate_ok = gate_ok and ok
        gate_rows.append({"key": key, "event_id": eid, "tool": tool, "ok": ok, "gate": g})
    for g in gates:
        if g.get("gate_kind") == "work_order":
            continue
    notice_gates_ok = all(
        g.get("paused_at_gate")
        and g.get("requested_tools") == ["send_inspection_notice"]
        and g.get("user_decision") == "approve"
        and g.get("actual_sent") == 1
        for g in gates
        if g.get("gate_kind") == "notice"
    )
    gate_ok = gate_ok and notice_gates_ok

    guards = _guard_checks(out_dir, by_key)

    model_label = payload.get("model", "")
    pct = 100.0 * hit / len(expected)
    L = [
        f"# 블라인드(신규) 검증 — 엄격 채점 {hit}/{len(expected)} ({pct:.0f}%) · 판정(decision) 일치 {decision_hits}/{len(expected)}",
        "",
        f"> 채점 방식: `decision` 일치가 기본이고, 정답표에 적어 둔 부가 조건(단계·규칙·모델 호출·지목 구간·알림 대상·사유 문구·근거 원문)을 모두 만족해야 O로 센다. 판정만 본 점수는 {decision_hits}/{len(expected)}이다.",
        "",
        f"- 실행 기록: `{_rel(run_dir / f'{day}-blind-{tag}-run.json')}`",
        f"- 정답표(먼저 확정): `{_rel(EXPECTED_PATH)}` · 이벤트: `{_rel(EVENTS_PATH)}`",
        f"- 모델: `{model_label}`",
        f"- 실행 구분: {'실모델(Gemini)' if 'google_genai' in str(model_label) or 'gemini' in str(model_label) else '스텁(결정론적 대역)'} · 2026-12-19 합성 사건 12건 · 승인 게이트 approve 실행",
        f"- 기록 시각: {datetime.now().strftime('%Y-%m-%d %H:%M')} KST",
        "",
        "> 기존 정답표 11건과 분리된 새 엣지 케이스 12건입니다. 정답표를 먼저 확정한 뒤 프롬프트·`rules.py`를 바꾸지 않고 실행했습니다. 정답표는 같은 개발자가 작성했으므로 완전한 독립 블라인드는 아닙니다. 틀린 항목은 숨기지 않고 X로 남겼습니다.",
        "",
        "## 이벤트별 결과",
        "",
        "| 키 | 이벤트 | 사례 | 기대 | 판정 | 맞음 | 단계 | 규칙 | 지목 구간 | 알림 대상 | 이유 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        stage = "룰 레이어(모델 0회)" if r["stage"] == "rule_layer" else "에이전트"
        L.append(
            f"| {r['key']} | {r['event_id']} | {r['case']} | {r['want']} | {r['got'] or '-'} | "
            f"{'O' if r['hit'] else 'X'} | {stage} | {r['rule'] or '-'} | "
            f"{r['primary_section'] or '-'} | {r['notify_target'] or '-'} | {_cell(r['reason'])} |"
        )
    L += ["", "## 틀린 항목(없으면 통과)", ""]
    if miss_details:
        for m in miss_details:
            L.append(
                f"- **{m['key']} ({m['event_id']}) {m['case']}** — 기대 `{m['want']}` / 실제 `{m['got']}` · "
                f"실패 항목 `{', '.join(m['failed_checks'])}` · 이유: {_cell(m['reason'], 200)}"
            )
    else:
        L.append("- 없음 — 12건 모두 기대와 일치.")
    L += [
        "",
        "## 집계·통제",
        "",
        f"- 알림(notify) 목록: 실제 {', '.join(got_notify) or '(없음)'} · 정답 {', '.join(want_notify) or '(없음)'} "
        f"{'일치' if got_notify == want_notify else '불일치'}",
        f"- 현장 작업지시(field_task) 목록: 실제 {', '.join(got_field) or '(없음)'} · 정답 {', '.join(want_field) or '(없음)'} "
        f"{'일치' if got_field == want_field else '불일치'}",
        f"- 승인 게이트: {len(gates)}건(알림 {sum(1 for g in gates if g.get('gate_kind') == 'notice')} · 작업지시 {sum(1 for g in gates if g.get('gate_kind') == 'work_order')}) · "
        f"전부 게이트에서 멈추고 approve 1건씩 실행 {'O' if gate_ok else 'X'}",
    ]
    for gr in gate_rows:
        g = gr["gate"] or {}
        L.append(
            f"  - {gr['key']} `{gr['tool']}`: 멈춤 {g.get('paused_at_gate')} · 결정 {g.get('user_decision')} · "
            f"실행 {g.get('actual_sent')}건 · 파일 {g.get('files')} — {'O' if gr['ok'] else 'X'}"
        )
    L += ["", "### 도구 내 재검증(가드) 확인", "", "| 시도 | 결과 | 기대 | 맞음 |", "| --- | --- | --- | --- |"]
    for g in guards:
        L.append(f"| {g['label']} | {_cell(g['result'], 160)} | {g['expect']} | {'O' if g['ok'] else 'X'} |")

    out_path = run_dir / f"{day}-blind-{tag}-채점.md"
    out_path.write_text("\n".join(L) + "\n", encoding="utf-8")

    # 요약 JSON (기계적 후속 처리용)
    summary = {
        "tag": tag,
        "day": day,
        "model": model_label,
        "hit": hit,
        "decision_hits": decision_hits,
        "total": len(expected),
        "rows": [
            {k: r[k] for k in ("key", "event_id", "case", "want", "got", "hit", "stage", "rule", "primary_section", "notify_target", "reason")}
            for r in rows
        ],
        "misses": miss_details,
        "gate_ok": gate_ok,
        "guards": guards,
        "run_json": str(run_dir / f"{day}-blind-{tag}-run.json"),
        "report": str(out_path),
    }
    (run_dir / f"{day}-blind-{tag}-채점.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="블라인드(신규) 검증 세트 실행·채점")
    ap.add_argument("--tag", default="stub", help="출력 파일 이름에 붙일 구분(예: stub, real)")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--run-dir", default=None)
    ap.add_argument("--submit", default="approve", choices=["approve", "reject", "none"])
    ap.add_argument("--reuse-run", default=None, help="이미 저장된 실행 기록 JSON으로 보고서만 다시 채점(모델 재호출 없음)")
    args = ap.parse_args(argv)
    res = run(
        args.tag,
        Path(args.out_dir) if args.out_dir else None,
        Path(args.run_dir) if args.run_dir else None,
        args.submit,
        Path(args.reuse_run) if args.reuse_run else None,
    )
    print(
        f"블라인드 엄격 {res['hit']}/{res['total']} · 판정 일치 {res.get('decision_hits')}/{res['total']} · "
        f"모델 {res['model']} · 게이트 {'O' if res['gate_ok'] else 'X'}"
    )
    for r in res["rows"]:
        print(f"  {r['key']} {r['event_id']:>3} want={r['want']:<10} got={r['got']:<10} {'O' if r['hit'] else 'X'}  {r['case']}")
    for m in res["misses"]:
        print(f"  [오답] {m['key']} {m['case']} — 기대 {m['want']} / 실제 {m['got']} / 실패 {m['failed_checks']}")
    print("보고서:", res["report"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
