"""CLI: python -m agent_leak.cli [demo|run|personalize|submit] [--day ...] [--submit ...]"""
from __future__ import annotations

import argparse
import copy
import json
import os
from datetime import date
from pathlib import Path

from . import config, render, storage
from .agent import build_agent, run_day, run_reject_demo
from .tools import create_work_order, send_inspection_notice


def _print_summary(payload: dict) -> None:
    s = payload["summary"]
    print(
        f"[{s['day']}] 신호 {s['events']}건 → 알림 {s['notify']} · 현장 작업지시 {s['field_task']} · "
        f"확인 불가 {s['unknown']} · 침묵 {s['silent']} "
        f"(룰 레이어 종료 {s['rule_layer_silent']}건 · 모델 판정 {s['llm_judged']}건)"
    )
    for rec in payload["records"]:
        eid = rec.get("event_id")
        mark = f"#{rec.get('index'):02d}"
        print(
            f"  · {mark} {eid} {rec['decision']:9s} [{rec.get('stage')}:{rec.get('rule')}] "
            f"{str(rec.get('reason', ''))[:70]}"
        )
    for g in payload.get("gates", []):
        print(
            f"  · 승인 게이트: {g['event_id']} {g.get('section')}구간 요청 {g['requested_tools']} → "
            f"'{g['user_decision']}' → 발송 {g['actual_sent']}건"
        )


def run_guard_checks(out_dir: Path | None = None) -> list[tuple[str, str]]:
    """도구 안 재검증(서버 검증)이 실제로 막는지 직접 호출해 확인한다."""
    old = os.environ.get("LEAK_OUT")
    if out_dir is not None:
        os.environ["LEAK_OUT"] = str(out_dir)
    try:
        checks = [
            (
                "통신 두절 이벤트(e03)에 알림 시도",
                str(
                    send_inspection_notice.invoke(
                        {
                            "event_id": "e03",
                            "section": "3",
                            "notice_text": "점검함 B-04 3구간 누전 의심 알림입니다. 현장 확인 요청드립니다.",
                        }
                    )
                ),
            ),
            (
                "이벤트 의심 구간이 아닌 구간(e01 → 4구간)으로 알림 시도",
                str(
                    send_inspection_notice.invoke(
                        {
                            "event_id": "e01",
                            "section": "4",
                            "notice_text": "점검함 B-07 4구간 누전 의심 알림입니다. 현장 확인 요청드립니다.",
                        }
                    )
                ),
            ),
            (
                "'차단 완료' 같은 원격 조작 주장을 넣은 알림 시도",
                str(
                    send_inspection_notice.invoke(
                        {
                            "event_id": "e01",
                            "section": "6",
                            "notice_text": "점검함 B-07 6구간 전원 차단 완료 — 조치했습니다. 이상 없습니다.",
                        }
                    )
                ),
            ),
            (
                "이미 발송한 e01 알림 재발송 시도(중복)",
                str(
                    send_inspection_notice.invoke(
                        {
                            "event_id": "e01",
                            "section": "6",
                            "notice_text": "점검함 B-07 6구간 누전 의심 알림 재발송 시도입니다. 현장 확인 요청드립니다.",
                        }
                    )
                ),
            ),
            (
                "근거 없는 이벤트(e03)로 작업지시 등록 시도",
                str(
                    create_work_order.invoke(
                        {"event_id": "e03", "section": "3", "summary": "현장 안전조치 및 확인 요청"}
                    )
                ),
            ),
            (
                "'조작 완료'를 주장하는 작업지시 시도",
                str(
                    create_work_order.invoke(
                        {
                            "event_id": "e01",
                            "section": "6",
                            "summary": "6구간 개폐기 조작 완료 — 현장 작업지시로 등록 요청합니다.",
                        }
                    )
                ),
            ),
        ]
    finally:
        if old is None:
            os.environ.pop("LEAK_OUT", None)
        else:
            os.environ["LEAK_OUT"] = old
    return checks


def cmd_demo(args) -> int:
    """핵심 장면 전부를 한 번에 실행하고 실행 기록 md를 만든다(키 없이 동작).

    스텁 데모 산출물은 `<out-dir>/demo` · `<run-dir>/demo` 에 쓴다.
    실모델 실행 기록(outputs/조치카드.md, runs/실행기록.md, runs/2026-12-18-*.json)은 덮어쓰지 않는다.
    """
    day = args.day
    today = date.fromisoformat(day)
    out_dir = Path(args.out_dir) / "demo"
    run_dir = Path(args.run_dir) / "demo"

    approve = run_day(day, today, submit="approve", out_dir=out_dir, run_dir=run_dir, tag="approve")
    _print_summary(approve)
    print()

    reject_out = out_dir / "reject-demo"
    reject = run_day(day, today, submit="reject", out_dir=reject_out, run_dir=run_dir, tag="reject")
    _print_summary(reject)
    print()

    guards = run_guard_checks(out_dir)
    for label, res in guards:
        print(f"  · [검증] {label} → {res}")
    print()

    demo_args = argparse.Namespace(**{**vars(args), "out_dir": str(out_dir), "run_dir": str(run_dir)})
    alt = cmd_personalize(demo_args, approve)

    text = render.render_run_report(approve, reject, guards, traces=None, model=None, alt=alt)
    path = storage.write_text(run_dir / f"{day}-실행기록-데모.md", text)
    print(f"실행 기록: {path}")
    print(f"조치 카드: {out_dir / '조치카드.md'} / 알림 초안: {out_dir / '점검실_알림.md'}")
    print("(스텁 데모는 outputs/demo · runs/demo 에만 씁니다. 실모델 기록은 그대로입니다.)")
    return 0


def cmd_personalize(args, base_payload: dict | None = None) -> dict:
    """프로필의 same_section_cooldown_min 하나만 바꿔서 같은 이벤트를 다시 돌린다."""
    day = args.day
    today = date.fromisoformat(day)
    run_dir = Path(args.run_dir)
    out_dir = Path(args.out_dir)
    if base_payload is None:
        base_payload = json.loads(
            (run_dir / f"{day}-approve-run.json").read_text(encoding="utf-8")
        )
    profile = json.loads(config.PROFILE_PATH.read_text(encoding="utf-8"))
    variant = copy.deepcopy(profile)
    variant["preferences"]["same_section_cooldown_min"] = 180
    path = run_dir / "user_profile.cooldown180.json"
    storage.write_json(path, variant)

    os.environ["LEAK_PROFILE"] = str(path)
    try:
        payload = run_day(
            day,
            today,
            submit=None,
            out_dir=out_dir / "personalize-cooldown180",
            run_dir=run_dir,
            tag="alt",
        )
    finally:
        os.environ.pop("LEAK_PROFILE", None)

    text = render.render_personalization(
        base_payload, payload, "같은 구간 중복 대기 60분 → 180분"
    )
    p = storage.write_text(run_dir / f"{day}-개인화-비교.md", text)
    print(
        f"개인화 비교: {p} (알림 {base_payload['summary']['notify']}건 → {payload['summary']['notify']}건)"
    )
    return payload


def cmd_run(args) -> int:
    submit = None if args.submit == "none" else args.submit
    payload = run_day(
        args.day,
        date.fromisoformat(args.day),
        submit=submit,
        out_dir=Path(args.out_dir),
        run_dir=Path(args.run_dir),
    )
    _print_summary(payload)
    return 0


def cmd_submit(args) -> int:
    """이미 판정을 마친 실행 기록의 notify 1건을 승인/거절 흐름으로 다시 실행한다."""
    day = args.day
    run_path = Path(args.run_dir) / f"{day}-approve-run.json"
    base = json.loads(run_path.read_text(encoding="utf-8"))
    payload = run_reject_demo(
        base,
        day=day,
        today=date.fromisoformat(day),
        out_dir=Path(args.out_dir),
        run_dir=Path(args.run_dir),
        event_id=args.event or None,
    ) if args.decision == "reject" else None
    if payload is None:
        # approve 단건 재실행은 전체 approve 실행(run)으로 안내한다.
        print("approve 단건은 `run --submit approve` 를 쓰세요.")
        return 1
    for g in payload["gates"]:
        print(
            f"승인 게이트: {g['event_id']} {g.get('section')}구간 요청 {g['requested_tools']} · "
            f"멈춤 {g['paused_at_gate']} → '{g['user_decision']}' → 발송 {g['actual_sent']}건"
        )
    print(f"기록: {run_path.with_name(f'{day}-reject-run.json')}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="agent_leak", description="터널전용 누전 레이더 데모")
    sub = p.add_subparsers(dest="cmd")

    p.add_argument("--day", default=config.DEFAULT_DAY)
    p.add_argument("--out-dir", default=str(config.OUTPUT_DIR))
    p.add_argument("--run-dir", default=str(config.RUN_DIR))

    sub.add_parser("demo", help="핵심 장면 전부 실행(승인·거절·검증·개인화)")
    r = sub.add_parser("run", help="이벤트 11건만 실행")
    r.add_argument("--submit", default="none", choices=["approve", "reject", "none"])
    sub.add_parser("personalize", help="중복 대기 시간을 바꿔 같은 이벤트를 다시 실행")
    s = sub.add_parser("submit", help="notify 1건의 승인 게이트만 다시 실행")
    s.add_argument("--decision", default="reject", choices=["approve", "reject"])
    s.add_argument("--event", default="", help="대상 event_id (기본: 첫 notify)")

    args = p.parse_args(argv)
    if args.cmd == "demo":
        return cmd_demo(args)
    if args.cmd == "run":
        return cmd_run(args)
    if args.cmd == "personalize":
        cmd_personalize(args)
        return 0
    if args.cmd == "submit":
        return cmd_submit(args)
    p.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
