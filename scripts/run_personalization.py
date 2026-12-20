#!/usr/bin/env python3
"""개인화 A/B 담당자 실험 — 프로필 두 값(중복 대기·야간 규칙)을 함께 바꿔 다시 돌린다.

- A 담당자: data/user_profile.json (중복 대기 60분 · night_rule immediate) — 2026-12-18 실모델 실행 기록
- B 담당자: 중복 대기 180분 · night_rule duty_first — 이 스크립트가 실행

사용(리포지토리 루트에서):
    LEAK_STUB=1 .venv/bin/python scripts/run_personalization.py --tag stub
    LEAK_STUB=0 GOOGLE_API_KEY=... .venv/bin/python scripts/run_personalization.py --tag real
    # 이미 저장된 실행 기록으로 비교표만 다시 만들기:
    .venv/bin/python scripts/run_personalization.py --tag real --reuse-run runs/personalization/2026-12-18-profileB-real-run.json
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_leak import agent, config, storage  # noqa: E402

DAY = "2026-12-18"
BASE_RUN = ROOT / "runs" / f"{DAY}-approve-run.json"
PERS_DIR = ROOT / "runs" / "personalization"

KIND_KO = {
    "leak_detected": "누전 감지",
    "comm_lost": "통신 두절",
    "maintenance_record": "정비 기록",
    "inspection_result": "점검 결과",
}


def _table(payload: dict) -> dict[str, dict]:
    return {f"e{i:02d}": r for i, r in enumerate(payload.get("records", []), 1)}


def _extract_section(md_text: str, heading_contains: str) -> str:
    lines = md_text.splitlines()
    out: list[str] = []
    on = False
    for ln in lines:
        if ln.startswith("## "):
            on = heading_contains in ln
        if on:
            out.append(ln)
    return "\n".join(out).strip()


def build_comparison(a: dict, b: dict, tag: str) -> str:
    ra, rb = _table(a), _table(b)
    a_model = a.get("model", "")
    b_model = b.get("model", "")
    real = "google_genai" in str(b_model) or "gemini" in str(b_model)

    def label(model: str) -> str:
        return "실모델(" + str(model) + ")" if ("google" in str(model) or "gemini" in str(model)) else "스텁(" + str(model) + ")"

    L = [
        "# 개인화 A/B 담당자 비교 — 같은 신호 11건, 서로 다른 개인 업무 정책",
        "",
        f"- A 담당자: `data/user_profile.json` — 같은 구간 중복 대기 **60분** · `night_rule` **immediate** (야간에도 점검실에 즉시)",
        f"- B 담당자: `runs/personalization/user_profile.B_180_dutyfirst.json` — 같은 구간 중복 대기 **180분** · `night_rule` **duty_first** (야간에는 야간 당직에 먼저)",
        f"- A 실행 기록: `runs/{DAY}-approve-run.json` ({label(a_model)})",
        f"- B 실행 기록: `runs/personalization/{DAY}-profileB-{tag}-run.json` ({label(b_model)}) — {'실모델 실행' if real else '스텁 실행(실모델 아님, 구분 표시)'}",
        "- 같은 합성 이벤트 11건(가상 터널 T-01)을 프로필 파일만 바꿔 두 번 실행했습니다. 안전 제약(원격 조작 금지·추정 금지·승인 없는 발송 금지)은 두 프로필 모두에서 고정이며 프로필로 해제할 수 없습니다.",
        "",
        "## 요약",
        "",
        "| 항목 | A 담당자 (60분·immediate) | B 담당자 (180분·duty_first) | 차이 |",
        "| --- | --- | --- | --- |",
    ]
    sa, sb = a.get("summary", {}), b.get("summary", {})
    keys = [
        ("알림(notify)", "notify"),
        ("현장 작업지시(field_task)", "field_task"),
        ("확인 불가(unknown)", "unknown"),
        ("침묵(silent)", "silent"),
        ("룰 레이어 침묵(모델 0회)", "rule_layer_silent"),
        ("Deep Agents 판정(모델 호출)", "llm_judged"),
    ]
    for title, k in keys:
        va, vb = sa.get(k), sb.get(k)
        diff = "" if va == vb else f"{va} → {vb}"
        L.append(f"| {title} | {va}건 | {vb}건 | {diff or '동일'} |")
    L += [
        "",
        "## 이벤트별 판정",
        "",
        "| 이벤트 | 점검함·종류 | A 판정 (구간/대상) | B 판정 (구간/대상) | 바뀐 이유 |",
        "| --- | --- | --- | --- | --- |",
    ]
    changed = []
    for key in (f"e{i:02d}" for i in range(1, 12)):
        x, y = ra.get(key, {}), rb.get(key, {})
        da, db = x.get("decision"), y.get("decision")
        desc = f"{x.get('box_id') or '-'} {KIND_KO.get(x.get('kind', ''), x.get('kind', ''))}"
        fa = f"{da} ({x.get('primary_section') or '-'}/{x.get('notify_target') or '-'})"
        fb = f"{db} ({y.get('primary_section') or '-'}/{y.get('notify_target') or '-'})"
        note = "동일"
        if da != db:
            changed.append(key)
            if db == "silent" and y.get("stage") == "rule_layer":
                note = f"판정 변경: {da} → {db} · 룰 레이어 `{y.get('rule')}` ({y.get('reason', '')})"
            else:
                note = f"판정 변경: {da} → {db}"
        elif da == "notify" and x.get("notify_target") != y.get("notify_target"):
            changed.append(key)
            note = f"알림 대상 변경: {x.get('notify_target')} → {y.get('notify_target')} · night_rule=duty_first 적용 (야간·비근무 시간대)"
        elif da == "notify" and x.get("primary_section") != y.get("primary_section"):
            changed.append(key)
            note = f"1순위 구간 변경: {x.get('primary_section')} → {y.get('primary_section')}"
        L.append(f"| {key} | {desc} | {fa} | {fb} | {note} |")
    L += [
        "",
        f"- 판정이나 알림 대상이 바뀐 이벤트: {', '.join(changed) if changed else '(없음)'}",
        "",
        "## 알림 초안에 표시되는 적용 정책·판정 사유 (B 실행 e09 발췌)",
        "",
        "```markdown",
    ]
    b_md_path = PERS_DIR / f"out-B-{tag}" / "점검실_알림.md"
    if b_md_path.exists():
        sec = _extract_section(b_md_path.read_text(encoding="utf-8"), "B-12")
        L.append(sec or "(e09 초안 발췌 없음)")
    else:
        L.append("(B 실행의 점검실_알림.md 파일이 없습니다)")
    L += [
        "```",
        "",
        "## 읽는 법",
        "- A 담당자는 16:02 B-07 재수신(e07)을 에스컬레이션 알림으로 처리하지만, B 담당자는 중복 대기 180분을 선택해 같은 재수신을 룰 레이어에서 조용히 넘깁니다(모델 호출 0회).",
        "- 21:30 B-12 야간 신호(e09)는 A 담당자에게는 점검실 즉시 알림, B 담당자에게는 야간 당직 우선 알림으로 같은 판정(notify)이라도 알림 대상이 달라집니다.",
        "- 두 결과 모두 같은 코드·같은 프롬프트·같은 모델에서 프로필 파일의 값만 바꾼 결과입니다. 개인화는 문장이 아니라 프로필 값으로 결정됩니다.",
        "",
    ]
    return "\n".join(L)


def run(tag: str, reuse_run: Path | None = None) -> Path:
    PERS_DIR.mkdir(parents=True, exist_ok=True)
    profile = json.loads(config.PROFILE_PATH.read_text(encoding="utf-8"))
    b = copy.deepcopy(profile)
    b["preferences"]["same_section_cooldown_min"] = 180
    b["preferences"]["night_rule"] = "duty_first"
    b["note"] = (
        "합성 프로필 B 담당자 — 중복 대기 180분 · 야간 규칙 duty_first "
        "(개인화 A/B 실험용, 특정 개인의 실제 정보 아님)"
    )
    profile_path = PERS_DIR / "user_profile.B_180_dutyfirst.json"
    storage.write_json(profile_path, b)

    run_json = PERS_DIR / f"{DAY}-profileB-{tag}-run.json"
    out_dir = PERS_DIR / f"out-B-{tag}"
    if reuse_run is None:
        os.environ["LEAK_PROFILE"] = str(profile_path)
        try:
            payload = agent.run_day(
                DAY,
                date.fromisoformat(DAY),
                submit="approve",
                out_dir=out_dir,
                run_dir=PERS_DIR,
                tag=f"profileB-{tag}",
            )
        finally:
            os.environ.pop("LEAK_PROFILE", None)
        run_json = PERS_DIR / f"{DAY}-profileB-{tag}-run.json"
    else:
        payload = json.loads(Path(reuse_run).read_text(encoding="utf-8"))
        run_json = Path(reuse_run)

    a = json.loads(BASE_RUN.read_text(encoding="utf-8"))
    text = build_comparison(a, payload, tag)
    out_md = PERS_DIR / f"{DAY}-AB비교.md"
    out_md.write_text(text, encoding="utf-8")
    print(f"B 실행: {run_json}")
    print(f"A/B 비교표: {out_md}")
    print(f"모델: {payload.get('model')} · 요약 {payload.get('summary')}")
    return out_md


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="개인화 A/B 담당자 실행·비교표")
    ap.add_argument("--tag", default="real", help="출력 파일 이름에 붙일 구분(stub·real)")
    ap.add_argument("--reuse-run", default=None, help="이미 저장된 B 실행 기록으로 비교표만 다시 생성")
    args = ap.parse_args(argv)
    run(args.tag, Path(args.reuse_run) if args.reuse_run else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
