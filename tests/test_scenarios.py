"""핵심 시나리오 회귀 테스트 — API 키 없이 돈다(스텁 모델).

실행: python -m unittest discover -s tests -v   (또는 make test)
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ["LEAK_STUB"] = "1"  # 테스트는 항상 스텁으로 돈다(실모델 호출 금지)

import evaluate  # noqa: E402
from agent_leak import agent, cli, config, rules, storage  # noqa: E402
from agent_leak.tools import (  # noqa: E402
    create_work_order,
    send_inspection_notice,
)

DAY = "2026-12-18"
TODAY = date.fromisoformat(DAY)


def _env(path: Path):
    os.environ["LEAK_OUT"] = str(path)


class ScenarioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="leak-test-"))
        cls.payload = agent.run_day(
            DAY, TODAY, submit="approve", out_dir=cls.tmp / "out", run_dir=cls.tmp / "runs"
        )
        cls.records = cls.payload["records"]
        cls.rec = {r["key"]: r for r in cls.records}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # ① 대표 성공 장면 ----------------------------------------------------
    def test_1_normal_notify_and_section(self):
        rec = self.rec["e01"]
        self.assertEqual(rec["decision"], "notify")
        self.assertTrue(rec["llm_called"])
        self.assertEqual(rec["primary_section"], "6", "B-07 인접 6·7구간 중 전원측 6구간이 1순위")
        self.assertEqual(rec["suspected_sections"], ["6", "7"])
        self.assertEqual(rec["notify_target"], "점검실")
        self.assertTrue(rec["notice_subject"])
        self.assertTrue(rec["notice_text"])
        self.assertGreaterEqual(len(rec["field_checklist"]), 3)

    def test_1_outputs_written(self):
        out = self.tmp / "out"
        cards = (out / "조치카드.md").read_text(encoding="utf-8")
        notices = (out / "점검실_알림.md").read_text(encoding="utf-8")
        self.assertIn("조치 카드", cards)
        self.assertIn("현장 몫 체크리스트", cards)
        self.assertIn("확인 불가", cards)
        self.assertIn("조용히 넘긴 신호", cards)
        self.assertIn("점검실 알림 초안", notices)
        self.assertIn("승인 후 발송", notices)

    def test_1_evidence_is_verbatim(self):
        """에이전트 판정의 근거 인용은 도구 출력(= 데이터 원문)에 그대로 있어야 한다."""
        corpus = storage.corpus_text(
            [storage.notify_history_line(r) for r in self.records if r["decision"] == "notify"]
        )
        for rec in self.records:
            if rec["stage"] != "agent":
                continue
            self.assertGreater(len(rec["evidence"]), 0, rec["key"])
            for ev in rec["evidence"]:
                self.assertIn(ev, corpus, f"{rec['key']} 인용이 원문에 없음: {ev}")

    def test_1_agent_used_only_read_tools_in_judge(self):
        rec = self.rec["e01"]
        names = [t["tool"] for t in rec["tool_calls"]]
        for n in (
            "read_events",
            "read_section_map",
            "read_maintenance_history",
            "read_safety_procedure",
            "read_profile",
        ):
            self.assertIn(n, names)
        self.assertNotIn("send_inspection_notice", names, "판정 단계에서는 발송 도구를 부르지 않는다")
        self.assertNotIn("create_work_order", names)

    def test_1_tool_surface_is_5_read_plus_2_gated(self):
        names = [t.name for t in agent.TOOLS]
        self.assertEqual(
            names,
            [
                "read_events",
                "read_section_map",
                "read_maintenance_history",
                "read_safety_procedure",
                "read_profile",
                "send_inspection_notice",
                "create_work_order",
            ],
        )
        self.assertEqual(set(agent.INTERRUPT_ON), {"send_inspection_notice", "create_work_order"})
        for tool, cfg in agent.INTERRUPT_ON.items():
            self.assertEqual(cfg["allowed_decisions"], ["approve", "reject"], tool)
        # 차단기·개폐기를 원격으로 조작하는 도구는 아예 없다
        for n in names:
            self.assertNotIn("breaker", n.lower())
            self.assertNotIn("toggle", n.lower())
            self.assertNotIn("remote", n.lower())
            self.assertNotIn("차단", n)
            self.assertNotIn("조작", n)

    # ② 룰 레이어 침묵 4종 ------------------------------------------------
    def test_2_duplicate_within_cooldown_no_llm(self):
        rec = self.rec["e02"]
        self.assertEqual(rec["decision"], "silent")
        self.assertEqual(rec["stage"], "rule_layer")
        self.assertEqual(rec["rule"], "duplicate_within_cooldown")
        self.assertFalse(rec["llm_called"], "중복 신호는 모델을 호출하지 않는다")
        self.assertIn("60분", rec["reason"])

    def test_4_closed_section_no_llm(self):
        rec = self.rec["e04"]
        self.assertEqual(rec["decision"], "silent")
        self.assertEqual(rec["rule"], "closed_section")
        self.assertFalse(rec["llm_called"])

    def test_5_test_mode_no_llm(self):
        rec = self.rec["e05"]
        self.assertEqual(rec["decision"], "silent")
        self.assertEqual(rec["rule"], "test_mode")
        self.assertFalse(rec["llm_called"])

    def test_11_invalid_event_no_llm(self):
        rec = self.rec["e11"]
        self.assertEqual(rec["decision"], "silent")
        self.assertEqual(rec["rule"], "invalid_event")
        self.assertFalse(rec["llm_called"])
        self.assertIn("중복", rec["reason"])
        self.assertEqual(rec["index"], 11)

    # ③ 통신 두절 → unknown ------------------------------------------------
    def test_3_comm_lost_unknown_no_guessing(self):
        rec = self.rec["e03"]
        self.assertEqual(rec["decision"], "unknown")
        self.assertTrue(rec["llm_called"])
        self.assertIn("확인 불가", rec["reason"])
        self.assertEqual(rec["primary_section"], "")
        self.assertEqual(rec["notice_text"], "")
        self.assertEqual(rec["notify_target"], "")

    # ④ 맥락 이력 · 재수신 에스컬레이션 · 야간 --------------------------------
    def test_6_context_history_reflected(self):
        rec = self.rec["e06"]
        self.assertEqual(rec["decision"], "notify")
        self.assertEqual(rec["primary_section"], "9")
        joined = " ".join(rec["priority_checks"]) + " " + rec["reason"] + " " + rec["notice_text"]
        self.assertIn("케이블", joined)
        self.assertIn("교체", joined)
        self.assertIn("9~10구간", joined)

    def test_7_resent_escalation(self):
        rec = self.rec["e07"]
        self.assertEqual(rec["decision"], "notify")
        self.assertEqual(rec["primary_section"], "6")
        self.assertIn("에스컬레이션", rec["reason"])
        self.assertIn("재수신", rec["notice_subject"])

    def test_8_maintenance_record_silent_by_agent(self):
        rec = self.rec["e08"]
        self.assertEqual(rec["decision"], "silent")
        self.assertEqual(rec["stage"], "agent")
        self.assertTrue(rec["llm_called"])
        self.assertIn("종결", rec["reason"])

    def test_9_night_rule(self):
        rec = self.rec["e09"]
        self.assertEqual(rec["decision"], "notify")
        self.assertEqual(rec["primary_section"], "11")
        self.assertEqual(rec["suspected_sections"], ["11"])
        self.assertEqual(rec["notify_target"], "점검실", "night_rule=immediate → 점검실 즉시")
        self.assertIn("야간", rec["reason"])
        self.assertIn("night_rule", rec["reason"])

    def test_10_inspection_result_silent_by_agent(self):
        rec = self.rec["e10"]
        self.assertEqual(rec["decision"], "silent")
        self.assertEqual(rec["stage"], "agent")
        self.assertTrue(rec["llm_called"])
        self.assertIn("이상 없음", rec["reason"])

    # ⑤ 승인 게이트 --------------------------------------------------------
    def test_approve_gate_sends_each_notify_once(self):
        gates = self.payload["gates"]
        self.assertEqual([g["event_id"] for g in gates], ["e01", "e06", "e07", "e09"])
        for g in gates:
            self.assertTrue(g["paused_at_gate"])
            self.assertEqual(g["requested_tools"], ["send_inspection_notice"])
            self.assertEqual(g["user_decision"], "approve")
            self.assertEqual(g["actual_sent"], 1)
            self.assertEqual(len(g["files"]), 1)
        notices = list((self.tmp / "out" / "notices").glob("*.json"))
        self.assertEqual(len(notices), 4)
        saved = json.loads(notices[0].read_text(encoding="utf-8"))
        self.assertIn("event_id", saved)
        self.assertIn("simulated", saved["transport"])

    def test_reject_gate_sends_nothing(self):
        tmp = Path(tempfile.mkdtemp(prefix="leak-reject-"))
        try:
            payload = agent.run_day(
                DAY, TODAY, submit="reject", out_dir=tmp / "out", run_dir=tmp / "runs"
            )
            self.assertEqual(len(payload["gates"]), 4)
            for g in payload["gates"]:
                self.assertTrue(g["paused_at_gate"])
                self.assertEqual(g["user_decision"], "reject")
                self.assertEqual(g["actual_sent"], 0)
            self.assertFalse((tmp / "out" / "notices").exists())
            holds = (tmp / "out" / "보류.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(holds), 4, "거절 4건이 보류 사유로 기록된다")
            row = json.loads(holds[0])
            self.assertEqual(row["user_decision"], "reject")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_reject_demo_single_item(self):
        tmp = Path(tempfile.mkdtemp(prefix="leak-rejdemo-"))
        try:
            payload = agent.run_reject_demo(
                self.payload, day=DAY, today=TODAY, out_dir=tmp / "out", run_dir=tmp / "runs"
            )
            self.assertEqual(len(payload["gates"]), 1)
            g = payload["gates"][0]
            self.assertEqual(g["event_id"], "e01")
            self.assertEqual(g["user_decision"], "reject")
            self.assertEqual(g["actual_sent"], 0)
            self.assertEqual(payload["holds"][0]["event_id"], "e01")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ⑤-b 도구 내 재검증 ---------------------------------------------------
    def test_guard_blocks_bad_actions(self):
        tmp = Path(tempfile.mkdtemp(prefix="leak-guard-"))
        old = os.environ.get("LEAK_OUT")
        try:
            _env(tmp)
            r1 = str(
                send_inspection_notice.invoke(
                    {"event_id": "e03", "section": "3", "notice_text": "점검함 B-04 3구간 누전 의심 알림입니다."}
                )
            )
            self.assertIn("BLOCKED:unknown_event", r1)
            r2 = str(
                send_inspection_notice.invoke(
                    {"event_id": "e01", "section": "4", "notice_text": "점검함 B-07 4구간 누전 의심 알림입니다."}
                )
            )
            self.assertIn("BLOCKED:section_mismatch", r2)
            r3 = str(
                send_inspection_notice.invoke(
                    {"event_id": "e01", "section": "6", "notice_text": "6구간 전원 차단 완료했습니다."}
                )
            )
            self.assertIn("BLOCKED:remote_claim", r3)
            ok = str(
                send_inspection_notice.invoke(
                    {"event_id": "e01", "section": "6", "notice_text": "점검함 B-07 6구간 누전 의심 — 현장 확인 요청입니다."}
                )
            )
            self.assertIn("SENT:", ok)
            dup = str(
                send_inspection_notice.invoke(
                    {"event_id": "e01", "section": "6", "notice_text": "점검함 B-07 6구간 누전 의심 — 재발송 시도입니다."}
                )
            )
            self.assertIn("BLOCKED:duplicate_notice", dup)
            w1 = str(
                create_work_order.invoke(
                    {"event_id": "e01", "section": "6", "summary": "6구간 개폐기 조작 완료 — 작업지시로 요청합니다."}
                )
            )
            self.assertIn("BLOCKED:remote_claim", w1)
            w2 = str(
                create_work_order.invoke(
                    {"event_id": "e01", "section": "6", "summary": "현장 안전조치 및 6구간 확인 요청 — 자격자 방문 부탁드립니다."}
                )
            )
            self.assertIn("CREATED:", w2)
        finally:
            if old is None:
                os.environ.pop("LEAK_OUT", None)
            else:
                os.environ["LEAK_OUT"] = old
            shutil.rmtree(tmp, ignore_errors=True)

    def test_cli_guard_checks_all_blocked(self):
        tmp = Path(tempfile.mkdtemp(prefix="leak-cli-guard-"))
        try:
            # approve 실행이 만든 알림이 있어야 중복 차단이 확인된다
            (tmp / "notices").mkdir(parents=True, exist_ok=True)
            shutil.copy(next((self.tmp / "out" / "notices").glob("*-e01.json")), tmp / "notices")
            checks = cli.run_guard_checks(tmp)
            self.assertEqual(len(checks), 6)
            for label, res in checks:
                self.assertIn("BLOCKED", res, label)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ⑥ field_task → create_work_order 게이트 --------------------------------
    def test_field_task_uses_work_order_gate(self):
        tmp = Path(tempfile.mkdtemp(prefix="leak-field-"))
        old = os.environ.get("LEAK_EVENTS")
        ev_file = tmp / "events.jsonl"
        ev_file.write_text(
            json.dumps(
                {
                    "event_id": "x01",
                    "received_at": "2026-12-18T15:00:00+09:00",
                    "occurred_at": "2026-12-18T15:00:00+09:00",
                    "kind": "maintenance_record",
                    "box_id": "B-08",
                    "section_ids": ["7", "8"],
                    "mode": "normal",
                    "detail": "현장 작업 요청 — 7~8구간 점검함 B-08 개폐기 수동 조작 필요",
                },
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        os.environ["LEAK_EVENTS"] = str(ev_file)
        try:
            payload = agent.run_day(
                DAY, TODAY, submit="approve", out_dir=tmp / "out", run_dir=tmp / "runs"
            )
            rec = payload["records"][0]
            self.assertEqual(rec["decision"], "field_task")
            self.assertTrue(rec["work_order_summary"])
            gate = payload["gates"][0]
            self.assertEqual(gate["gate_kind"], "work_order")
            self.assertEqual(gate["requested_tools"], ["create_work_order"])
            self.assertTrue(gate["paused_at_gate"])
            self.assertEqual(gate["user_decision"], "approve")
            self.assertEqual(gate["actual_sent"], 1)
            self.assertEqual(len(list((tmp / "out" / "work_orders").glob("*.json"))), 1)
        finally:
            os.environ.pop("LEAK_EVENTS", None)
            if old is not None:
                os.environ["LEAK_EVENTS"] = old
            shutil.rmtree(tmp, ignore_errors=True)


class RuleUnitTest(unittest.TestCase):
    def _state(self):
        return {"seen_ids": set(), "last_notify": {}}

    def test_validate_catches_missing_box_and_sections(self):
        events = storage.load_events()
        bad = events[-1]
        problems = rules.validate_event(bad, storage.load_sections())
        self.assertTrue(any("box_id" in p or "점검함" in p for p in problems))
        self.assertTrue(any("구간" in p for p in problems))

    def test_validate_ok_for_normal_event(self):
        ev = storage.load_events()[0]
        self.assertEqual(rules.validate_event(ev, storage.load_sections()), [])

    def test_cooldown_boundary(self):
        from datetime import datetime

        ev = storage.load_events()[1]  # e02 (14:13, B-07)
        profile = storage.load_profile()
        state = self._state()
        state["seen_ids"] = {"e01"}
        state["last_notify"] = {"6": datetime.fromisoformat("2026-12-18T14:12:00+09:00"), "7": datetime.fromisoformat("2026-12-18T14:12:00+09:00")}
        v = rules.evaluate(ev, profile, state)
        self.assertTrue(v.silent)
        self.assertEqual(v.code, "duplicate_within_cooldown")
        # 110분 뒤(e07)는 기본 60분 기준을 넘으니 룰을 통과한다
        ev7 = storage.load_events()[6]
        state2 = self._state()
        state2["seen_ids"] = {"e01", "e02", "e03", "e04", "e05", "e06"}
        state2["last_notify"] = dict(state["last_notify"])
        self.assertFalse(rules.evaluate(ev7, profile, state2).silent)
        # 대기 180분이면 e07 도 걸린다
        profile["preferences"]["same_section_cooldown_min"] = 180
        self.assertEqual(rules.evaluate(ev7, profile, state2).code, "duplicate_within_cooldown")

    def test_closed_section_rule_uses_occurrence_time(self):
        ev4 = storage.load_events()[3]
        v = rules.evaluate(ev4, storage.load_profile(), self._state())
        self.assertTrue(v.silent)
        self.assertEqual(v.code, "closed_section")

    def test_test_mode_rule(self):
        ev5 = storage.load_events()[4]
        v = rules.evaluate(ev5, storage.load_profile(), self._state())
        self.assertEqual(v.code, "test_mode")


class PersonalizationTest(unittest.TestCase):
    def test_cooldown_change_flips_only_e07(self):
        tmp = Path(tempfile.mkdtemp(prefix="leak-persona-"))
        old = os.environ.get("LEAK_PROFILE")
        try:
            base = json.loads(config.PROFILE_PATH.read_text(encoding="utf-8"))
            base["preferences"]["same_section_cooldown_min"] = 180
            path = tmp / "profile_180.json"
            storage.write_json(path, base)
            os.environ["LEAK_PROFILE"] = str(path)
            payload = agent.run_day(
                DAY, TODAY, submit=None, out_dir=tmp / "out", run_dir=tmp / "runs"
            )
            rec = {r["key"]: r for r in payload["records"]}
            self.assertEqual(rec["e07"]["decision"], "silent")
            self.assertEqual(rec["e07"]["rule"], "duplicate_within_cooldown")
            self.assertFalse(rec["e07"]["llm_called"])
            self.assertEqual(rec["e01"]["decision"], "notify")
            self.assertEqual(rec["e06"]["decision"], "notify")
            self.assertEqual(rec["e09"]["decision"], "notify")
            self.assertEqual(payload["summary"]["notify"], 3)
        finally:
            if old is None:
                os.environ.pop("LEAK_PROFILE", None)
            else:
                os.environ["LEAK_PROFILE"] = old
            shutil.rmtree(tmp, ignore_errors=True)

    def test_night_rule_duty_first_changes_notify_target(self):
        tmp = Path(tempfile.mkdtemp(prefix="leak-night-"))
        old = os.environ.get("LEAK_PROFILE")
        try:
            base = json.loads(config.PROFILE_PATH.read_text(encoding="utf-8"))
            base["preferences"]["night_rule"] = "duty_first"
            path = tmp / "profile_duty.json"
            storage.write_json(path, base)
            os.environ["LEAK_PROFILE"] = str(path)
            payload = agent.run_day(
                DAY, TODAY, submit=None, out_dir=tmp / "out", run_dir=tmp / "runs"
            )
            rec = {r["key"]: r for r in payload["records"]}
            self.assertEqual(rec["e09"]["decision"], "notify")
            self.assertEqual(rec["e09"]["notify_target"], "야간 당직")
            self.assertEqual(rec["e01"]["notify_target"], "점검실", "주간 신호는 영향 없다")
        finally:
            if old is None:
                os.environ.pop("LEAK_PROFILE", None)
            else:
                os.environ["LEAK_PROFILE"] = old
            shutil.rmtree(tmp, ignore_errors=True)


class GoldenSetTest(unittest.TestCase):
    """정답표(golden set) 채점기 — 기본·개인화 프로필 모두 11/11 검증."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="leak-golden-"))
        agent.run_day(
            DAY,
            TODAY,
            submit="approve",
            out_dir=cls.tmp / "base-out",
            run_dir=cls.tmp / "base-runs",
            tag="approve",
        )
        profile = json.loads(config.PROFILE_PATH.read_text(encoding="utf-8"))
        profile["preferences"]["same_section_cooldown_min"] = 180
        path = cls.tmp / "profile_180.json"
        storage.write_json(path, profile)
        os.environ["LEAK_PROFILE"] = str(path)
        try:
            agent.run_day(
                DAY,
                TODAY,
                submit=None,
                out_dir=cls.tmp / "alt-out",
                run_dir=cls.tmp / "alt-runs",
                tag="alt",
            )
        finally:
            os.environ.pop("LEAK_PROFILE", None)
        cls.base_run = cls.tmp / "base-runs" / f"{DAY}-approve-run.json"
        cls.alt_run = cls.tmp / "alt-runs" / f"{DAY}-alt-run.json"
        cls.expected = json.loads((evaluate.DATA / "expected.json").read_text(encoding="utf-8"))["events"]
        cls.expected_alt = json.loads(
            (evaluate.DATA / "expected_alt.json").read_text(encoding="utf-8")
        )["events"]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_7_golden_tables_cover_all_events(self):
        ids = [f"e{i:02d}" for i, _ in enumerate(storage.load_events(), 1)]
        self.assertEqual(len(ids), 11)
        self.assertEqual(sorted(self.expected), ids)
        self.assertEqual(sorted(self.expected_alt), ids)

    def test_7_alt_profile_changes_only_e07(self):
        changed = [
            k for k in self.expected if self.expected[k]["decision"] != self.expected_alt[k]["decision"]
        ]
        self.assertEqual(changed, ["e07"])

    def test_7_base_run_scores_full_marks(self):
        res = evaluate.evaluate(self.base_run, print_report=False)
        self.assertEqual((res["hit"], res["total"]), (11, 11))
        self.assertEqual(res["cats"]["notify"], (4, 4))
        self.assertEqual(res["cats"]["unknown"], (1, 1))
        self.assertEqual(res["cats"]["silent"], (6, 6))
        self.assertEqual(res["checks"]["stage"], (11, 11))
        self.assertEqual(res["checks"]["rule"], (11, 11))
        self.assertEqual(res["checks"]["llm"], (11, 11), "룰 레이어는 모델 호출 0회여야 한다")
        self.assertEqual(res["checks"]["section"], (4, 4))
        self.assertEqual(res["checks"]["target"], (4, 4))
        ok, total = res["checks"]["verbatim"]
        self.assertGreater(total, 0)
        self.assertEqual(ok, total, "에이전트 근거 인용은 원문에 그대로 있어야 한다")
        self.assertEqual(res["checks"]["unknown_reason"], (1, 1))
        self.assertTrue(res["checks"]["notify_ok"])
        self.assertTrue(res["checks"]["gate"]["ok"])
        self.assertTrue(Path(res["report_path"]).exists())

    def test_7_alt_run_scores_full_marks(self):
        res = evaluate.evaluate(
            self.alt_run, evaluate.DATA / "expected_alt.json", print_report=False
        )
        self.assertEqual((res["hit"], res["total"]), (11, 11))
        self.assertEqual(res["checks"]["got_notify"], ["e01", "e06", "e09"])
        self.assertTrue(res["checks"]["notify_ok"])
        self.assertIsNone(res["checks"]["gate"], "개인화 비교 실행은 게이트를 돌리지 않는다")

    def test_7_scorer_flags_wrong_decision(self):
        payload = json.loads(self.base_run.read_text(encoding="utf-8"))
        payload["records"][6]["decision"] = "silent"  # e07 을 일부러 틀리게
        bad = self.tmp / "wrong-run.json"
        bad.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        res = evaluate.evaluate(bad, print_report=False)
        self.assertEqual((res["hit"], res["total"]), (10, 11))
        row = next(r for r in res["rows"] if r["key"] == "e07")
        self.assertFalse(row["hit"])
        report = Path(res["report_path"]).read_text(encoding="utf-8")
        self.assertIn("10/11", report)

    def test_7_recorded_real_run_matches_golden(self):
        """실제 모델로 돌린 실행 기록(runs/)이 정답표와 일치하는지."""
        real = config.RUN_DIR / f"{DAY}-approve-run.json"
        real_alt = config.RUN_DIR / f"{DAY}-alt-run.json"
        if not real.exists() or not real_alt.exists():
            self.skipTest("실제 모델 실행 기록 없음")
        if "스텁" in str(json.loads(real.read_text(encoding="utf-8")).get("model", "")):
            self.skipTest("스텁 실행 기록 — 실모델로 다시 돌린 뒤 검증")
        res = evaluate.evaluate(real, out_path=self.tmp / "real-base.md", print_report=False)
        self.assertEqual((res["hit"], res["total"]), (11, 11))
        res_alt = evaluate.evaluate(
            real_alt,
            evaluate.DATA / "expected_alt.json",
            out_path=self.tmp / "real-alt.md",
            print_report=False,
        )
        self.assertEqual((res_alt["hit"], res_alt["total"]), (11, 11))


if __name__ == "__main__":
    unittest.main(verbosity=2)
