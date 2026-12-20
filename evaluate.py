"""실행 기록을 정답표와 비교해 판단 정확도를 낸다.

사용:
    python evaluate.py runs/2026-12-18-approve-run.json
    python evaluate.py runs/2026-12-18-alt-run.json data/expected_alt.json

- 정답표: data/expected.json (기본 프로필), data/expected_alt.json (중복 대기 180분 프로필)
- 결과: 실행 기록과 같은 폴더에 `<실행파일>-채점.md` 로 저장하고 콘솔에도 출력합니다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_leak import storage  # noqa: E402  (근거 인용이 원문에 있는지 대조)
from agent_leak.models import normalize_notify_target  # noqa: E402

DATA = ROOT / "data"
DEFAULT_EXPECTED = DATA / "expected.json"

DECISION_LABEL = {
    "notify": "notify (알림)",
    "field_task": "field_task (현장 작업지시)",
    "unknown": "unknown (확인 불가)",
    "silent": "silent (침묵)",
}
STAGE_LABEL = {"rule_layer": "룰 레이어", "agent": "에이전트"}


def _cell(text, limit: int = 140) -> str:
    s = " ".join(str(text or "").split()).replace("|", "／")
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _load_expected(path: Path) -> dict:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc.get("events", doc)


def _norm_section(v) -> str:
    return storage.normalize_section(v) if v not in (None, "") else ""


def evaluate(run_path, expected_path=None, out_path=None, print_report: bool = True) -> dict:
    run_path = Path(run_path)
    expected_path = Path(expected_path) if expected_path else DEFAULT_EXPECTED
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    expected = _load_expected(expected_path)
    records = payload.get("records", [])

    # 11번째 이벤트(e11)는 event_id 가 e01 과 겹치므로 파일 순서(위치)로 정답표와 맞춘다.
    rec_by_key = {f"e{i:02d}": rec for i, rec in enumerate(records, 1)}
    first_id_mismatch = [
        k for k, rec in rec_by_key.items() if rec.get("index") not in (None, int(k[1:]))
    ]

    corpus_extra = [
        storage.notify_history_line(rec)
        for rec in records
        if rec.get("decision") == "notify"
    ]
    corpus = storage.corpus_text(corpus_extra)

    hit = 0
    rows = []
    cats: dict[str, list[int]] = {}
    stage_ok = stage_total = 0
    rule_ok = rule_total = 0
    llm_ok = llm_total = 0
    section_ok = section_total = 0
    target_ok = target_total = 0
    verbatim_ok = verbatim_total = 0
    unknown_ok = unknown_total = 0

    for key, want in expected.items():
        rec = rec_by_key.get(key) or {}
        got = rec.get("decision")
        ok = got == want["decision"]
        hit += int(ok)

        cat = cats.setdefault(want["decision"], [0, 0])
        cat[0] += int(ok)
        cat[1] += 1

        w_stage = want.get("stage")
        g_stage = rec.get("stage")
        s_ok = None
        if w_stage:
            stage_total += 1
            s_ok = w_stage == g_stage
            stage_ok += int(s_ok)
            llm_total += 1
            llm_ok += int(bool(rec.get("llm_called")) == (w_stage == "agent"))

        w_rule = want.get("rule")
        r_ok = None
        if w_rule:
            rule_total += 1
            r_ok = w_rule == rec.get("rule")
            rule_ok += int(r_ok)

        p_ok = None
        if want.get("primary_section"):
            section_total += 1
            p_ok = str(want["primary_section"]) == _norm_section(rec.get("primary_section"))
            section_ok += int(p_ok)

        t_ok = None
        if want.get("notify_target"):
            target_total += 1
            t_ok = normalize_notify_target(want["notify_target"]) == normalize_notify_target(
                rec.get("notify_target")
            )
            target_ok += int(t_ok)

        if want["decision"] == "unknown":
            unknown_total += 1
            unknown_ok += int("확인 불가" in str(rec.get("reason", "")))

        if w_stage == "agent":
            evidence = [e for e in (rec.get("evidence") or []) if e]
            verbatim_total += len(evidence)
            verbatim_ok += sum(1 for e in evidence if e in corpus)

        rows.append(
            {
                "key": key,
                "want": want["decision"],
                "got": got,
                "hit": bool(ok),
                "stage": g_stage,
                "rule": rec.get("rule"),
                "stage_ok": s_ok,
                "rule_ok": r_ok,
                "llm_called": rec.get("llm_called"),
                "primary_section": rec.get("primary_section"),
                "section_ok": p_ok,
                "notify_target": rec.get("notify_target"),
                "target_ok": t_ok,
                "reason": rec.get("reason", ""),
            }
        )

    want_notify = [k for k, w in expected.items() if w["decision"] == "notify"]
    got_notify = [
        f"e{i:02d}" for i, rec in enumerate(records, 1) if rec.get("decision") == "notify"
    ]
    notify_ok = got_notify == want_notify

    gate = None
    gates = payload.get("gates") or []
    if gates:
        paused_ok = all(
            bool(g.get("paused_at_gate")) and g.get("requested_tools") == [g.get("expected_tool")]
            for g in gates
        )
        expected_sent = sum(1 for g in gates if g.get("user_decision") == "approve")
        actual_sent = sum(int(g.get("actual_sent") or 0) for g in gates)
        gate = {
            "count": len(gates),
            "paused_ok": paused_ok,
            "decisions": [g.get("user_decision") for g in gates],
            "expected_sent": expected_sent,
            "actual_sent": actual_sent,
            "ok": paused_ok and actual_sent == expected_sent,
        }

    checks = {
        "stage": (stage_ok, stage_total),
        "rule": (rule_ok, rule_total),
        "llm": (llm_ok, llm_total),
        "section": (section_ok, section_total),
        "target": (target_ok, target_total),
        "verbatim": (verbatim_ok, verbatim_total),
        "unknown_reason": (unknown_ok, unknown_total),
        "notify_ok": notify_ok,
        "want_notify": want_notify,
        "got_notify": got_notify,
        "gate": gate,
        "index_mismatch": first_id_mismatch,
    }

    pct = (100 * hit / len(expected)) if expected else 0.0
    L = [
        f"# 기대 판정 일치: {hit}/{len(expected)} — 사전 정의된 합성 검증 사례 {len(expected)}건",
        "",
        f"- 실행 기록: `{_rel(run_path)}`",
        f"- 정답표: `{_rel(expected_path)}`",
        f"- 모델: `{payload.get('model', '')}`",
        "",
        "## 카테고리별",
        "",
        "| 기대 판정 | 맞은 수 |",
        "| --- | --- |",
    ]
    for k in ("notify", "field_task", "unknown", "silent"):
        if k in cats:
            good, tot = cats[k]
            L.append(f"| {DECISION_LABEL[k]} | {good}/{tot} |")
    L += [
        "",
        "## 이벤트별",
        "",
        "| 이벤트 | 정답 | 판정 | 맞음 | 단계 | 규칙 | 지목 구간 | 알림 대상 | 이유 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        stage = STAGE_LABEL.get(row["stage"], row["stage"] or "-")
        if row["stage"] == "rule_layer":
            stage = f"{stage} (모델 0회)" if not row["llm_called"] else f"{stage} (모델 호출!)"
        sec = _norm_section(row["primary_section"]) or "-"
        tgt = row["notify_target"] or "-"
        L.append(
            f"| {row['key']} | {row['want']} | {row['got'] or '-'} | {'O' if row['hit'] else 'X'} | "
            f"{stage} | {row['rule'] or '-'} | {sec} | {tgt} | {_cell(row['reason'])} |"
        )
    g = gate
    L += [
        "",
        "## 통제·근거 확인",
        "",
        f"- 단계 일치(룰 레이어/에이전트): {stage_ok}/{stage_total}",
        f"- 규칙 코드 일치: {rule_ok}/{rule_total}",
        f"- 모델 호출 규칙(룰=0회·에이전트=호출): {llm_ok}/{llm_total}",
        f"- 지목 단위 구간 일치: {section_ok}/{section_total}",
        f"- 알림 대상(개인화 규칙) 일치: {target_ok}/{target_total}",
        f"- 에이전트 판정 근거 원문 일치: {verbatim_ok}/{verbatim_total}",
        f"- '확인 불가' 사유 포함(unknown): {unknown_ok}/{unknown_total}",
        f"- 알림 목록: {', '.join(got_notify) if got_notify else '(없음)'} — "
        f"정답표 {', '.join(want_notify) if want_notify else '(없음)'} "
        f"{'일치' if notify_ok else '불일치'}",
    ]
    if g:
        L.append(
            f"- 승인 게이트: {g['count']}건 · 멈춤 {g['paused_ok']} · 결정 {g['decisions']} → "
            f"실제 발송 {g['actual_sent']}건 (기대 {g['expected_sent']}건) {'O' if g['ok'] else 'X'}"
        )
    else:
        L.append("- 승인 게이트: 이 실행에는 게이트 실행 없음(참고)")
    L.append("")

    text = "\n".join(L)
    out_path = Path(out_path) if out_path else run_path.with_name(run_path.stem + "-채점.md")
    out_path.write_text(text, encoding="utf-8")

    summary = {
        "hit": hit,
        "total": len(expected),
        "rows": rows,
        "cats": {k: tuple(v) for k, v in cats.items()},
        "checks": checks,
        "run": str(run_path),
        "expected": str(expected_path),
        "model": payload.get("model", ""),
        "report_path": str(out_path),
    }
    if print_report:
        print(text)
        print(f"채점표 저장: {out_path}")
    return summary


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="터널전용 누전 레이더 정답표 채점기")
    ap.add_argument("run", help="실행 기록 JSON (예: runs/2026-12-18-approve-run.json)")
    ap.add_argument("expected", nargs="?", default=None, help="정답표 JSON (기본: data/expected.json)")
    ap.add_argument("--out", default=None, help="채점표 저장 경로")
    args = ap.parse_args(argv)
    evaluate(args.run, args.expected, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
