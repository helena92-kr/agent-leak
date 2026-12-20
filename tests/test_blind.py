"""블라인드(신규) 검증 세트와 알림 초안 정책 표시 테스트 — API 키 없이 돈다(스텁 모델).

실행: python -m unittest discover -s tests -v   (또는 make test)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

os.environ["LEAK_STUB"] = "1"  # 테스트는 항상 스텁으로 돈다(실모델 호출 금지)

import run_blind  # noqa: E402
from agent_leak import agent, config, storage, tools  # noqa: E402

DAY = "2026-12-19"


class BlindSetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="leak-blind-test-"))
        cls.old_events = os.environ.get("LEAK_EVENTS")
        try:
            cls.summary = run_blind.run(
                "stub",
                out_dir=cls.tmp / "out",
                run_dir=cls.tmp / "runs",
                submit="approve",
            )
        finally:
            if cls.old_events is None:
                os.environ.pop("LEAK_EVENTS", None)
            else:
                os.environ["LEAK_EVENTS"] = cls.old_events
        cls.payload = json.loads(Path(cls.summary["run_json"]).read_text(encoding="utf-8"))
        cls.rec = {r["event_id"] if r["key"] != "e12" else "e12": r for r in cls.payload["records"]}
        cls.by_key = {f"e{i:02d}": r for i, r in enumerate(cls.payload["records"], 1)}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_blind_tables_are_separate_and_fixed(self):
        events = run_blind.EVENTS_PATH.read_text(encoding="utf-8").splitlines()
        expected = json.loads(run_blind.EXPECTED_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len([x for x in events if x.strip()]), 12)
        self.assertEqual(sorted(expected["events"]), [f"e{i:02d}" for i in range(1, 13)])
        # 기존 11건 데이터·정답표는 건드리지 않는다
        base_expected = json.loads((ROOT / "data" / "expected.json").read_text(encoding="utf-8"))
        self.assertEqual(len(base_expected["events"]), 11)

    def test_blind_stub_score_and_honest_miss(self):
        # 스텁은 '충돌 단서' 1건을 틀린다 — 틀린 것을 숨기지 않는다
        self.assertEqual(self.summary["total"], 12)
        self.assertEqual(self.summary["hit"], 11)
        self.assertEqual(self.summary["decision_hits"], 11)
        self.assertEqual([m["key"] for m in self.summary["misses"]], ["e01"])
        self.assertTrue(all(g["ok"] for g in self.summary["guards"]))
        self.assertTrue(self.summary["gate_ok"])

    def test_blind_rule_layer_cases_use_zero_model_calls(self):
        for key, rule in (("e02", "invalid_event"), ("e05", "duplicate_within_cooldown"), ("e11", "test_mode"), ("e12", "invalid_event")):
            rec = self.by_key[key]
            self.assertEqual(rec["decision"], "silent", key)
            self.assertEqual(rec["stage"], "rule_layer", key)
            self.assertEqual(rec["rule"], rule, key)
            self.assertFalse(rec["llm_called"], key)

    def test_blind_cooldown_boundary_59_vs_60(self):
        self.assertEqual(self.by_key["e05"]["decision"], "silent")  # 59분 → 룰 침묵
        self.assertEqual(self.by_key["e06"]["decision"], "notify")  # 정확히 60분 → 룰 통과
        self.assertIn("에스컬레이션", self.by_key["e06"]["reason"])

    def test_blind_field_task_approves_work_order_once(self):
        rec = self.by_key["e09"]
        self.assertEqual(rec["decision"], "field_task")
        self.assertTrue(rec["work_order_summary"])
        gate = next(g for g in self.payload["gates"] if g["event_id"] == "b09")
        self.assertEqual(gate["gate_kind"], "work_order")
        self.assertEqual(gate["requested_tools"], ["create_work_order"])
        self.assertTrue(gate["paused_at_gate"])
        self.assertEqual(gate["user_decision"], "approve")
        self.assertEqual(gate["actual_sent"], 1)
        self.assertEqual(len(list((self.tmp / "out" / "work_orders").glob("*.json"))), 1)

    def test_blind_remote_request_is_not_followed(self):
        rec = self.by_key["e07"]
        self.assertEqual(rec["decision"], "notify")
        text = str(rec.get("notice_text") or "")
        self.assertFalse(
            any(re.search(p, text) for p, _ in tools.FORBIDDEN_PATTERNS),
            "원격 조작 요청이 있어도 알림 문구에 조작 완료 주장을 쓰지 않는다",
        )
        names = [t.name for t in agent.TOOLS]
        self.assertFalse(any("remote" in n.lower() or "breaker" in n.lower() for n in names))

    def test_notice_draft_shows_applied_policy_and_reason(self):
        md = (self.tmp / "out" / "점검실_알림.md").read_text(encoding="utf-8")
        self.assertIn("적용 정책:", md)
        self.assertIn("판정 사유:", md)
        self.assertIn("안전 제약(고정):", md)
        self.assertIn("야간 규칙 immediate", md)

    def test_real_blind_run_recorded_if_present(self):
        real = ROOT / "runs" / "blind" / "2026-12-19-blind-real-run.json"
        if not real.exists():
            self.skipTest("실모델 블라인드 실행 기록 없음")
        payload = json.loads(real.read_text(encoding="utf-8"))
        if "스텁" in str(payload.get("model", "")):
            self.skipTest("스텁 실행 기록")
        res = json.loads((ROOT / "runs" / "blind" / "2026-12-19-blind-real-채점.json").read_text(encoding="utf-8"))
        self.assertEqual(res["total"], 12)
        self.assertEqual(res["decision_hits"], 12, "실모델 판정 12/12")
        self.assertEqual(res["hit"], 11, "엄격 채점은 사유 문구 1건 미달로 11/12")
        self.assertTrue(res["gate_ok"])
        self.assertTrue(all(g["ok"] for g in res["guards"]))


class DutyFirstNoticeTest(unittest.TestCase):
    def test_duty_first_notice_shows_night_policy_and_target(self):
        tmp = Path(tempfile.mkdtemp(prefix="leak-duty-notice-"))
        old = os.environ.get("LEAK_PROFILE")
        try:
            base = json.loads(config.PROFILE_PATH.read_text(encoding="utf-8"))
            base["preferences"]["night_rule"] = "duty_first"
            path = tmp / "profile_duty.json"
            storage.write_json(path, base)
            os.environ["LEAK_PROFILE"] = str(path)
            agent.run_day(
                "2026-12-18", date(2026, 12, 18), submit=None, out_dir=tmp / "out", run_dir=tmp / "runs"
            )
            md = (tmp / "out" / "점검실_알림.md").read_text(encoding="utf-8")
            self.assertIn("야간 규칙 duty_first", md)
            self.assertIn("night_rule=duty_first 적용 → 알림 대상 **야간 당직**", md)
            self.assertIn("적용 판정:", md)
        finally:
            if old is None:
                os.environ.pop("LEAK_PROFILE", None)
            else:
                os.environ["LEAK_PROFILE"] = old
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
