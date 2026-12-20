#!/usr/bin/env python3
"""설명서·README에 넣는 실행 화면 스크린샷을 docs/shots/ 에 그린다.

터미널·문서·프로필 화면은 실제 실행 기록 파일의 문장을 그대로 옮겨 Pillow로 렌더링하고,
LangSmith trace 화면은 공개 링크를 브라우저로 열어 찍은 실제 화면을 잘라 주석을 단다.

사용: python3 scripts/build_kit/make_shots.py [--langsmith <e01-trace.png>]
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import ui  # noqa: E402
from ui import (  # noqa: E402
    AMBER_L, BLUE, GRAY, GREEN, INK, LINE, NAVY, NAVY2, RED, RED_L, SKY, SKY2,
    WHITE, draw_wrapped, font, text, tw, wrap,
)

SHOTS = ROOT / "docs" / "shots"
SHOTS.mkdir(parents=True, exist_ok=True)


def terminal(
    im: Image.Image,
    box: tuple[float, float, float, float],
    title: str,
    subtitle: str,
    lines: list[list[tuple[str, str, bool]]],
    size: int = 19,
    lh: float = 30,
):
    d = ImageDraw.Draw(im)
    ui.window(im, d, box, title, dark=True, title_size=20, subtitle=subtitle)
    x0, y0 = box[0] + 34, box[1] + 20 * 2.2 + 18
    f = font(size, mono=True)
    y = y0
    for segs in lines:
        x = x0
        for s, color, bold in segs:
            text(d, (x, y), s, f, color, bold=bold)
            x += tw(d, s, f)
        y += lh
    return d


def shot_demo_terminal(path: Path) -> None:
    W, H = 1600, 840
    im = Image.new("RGB", (W, H), "#E9EEF5")
    box = (26, 22, W - 26, H - 22)

    G_ = "#7EE787"; R_ = "#FF7B72"; B_ = "#79C0FF"; Y_ = "#E3B341"; W_ = "#E6EDF3"; M_ = "#8B949E"; P_ = "#D2A8FF"
    lines: list[list[tuple[str, str, bool]]] = [
        [("$ ", M_, True), ("make demo", W_, True), ("   # LEAK_STUB=1 .venv/bin/python -m agent_leak.cli demo", M_, False)],
        [],
        [("[2026-12-18] 신호 11건 → ", W_, True), ("알림 4", G_, True), (" · 현장 작업지시 0 · ", W_, False),
         ("확인 불가 1", Y_, True), (" · ", W_, False), ("침묵 6", B_, True),
         ("  (룰 레이어 종료 4건 · 모델 판정 7건)", M_, False)],
    ]
    ev = [
        ("#01 e01 notify", "agent:passed_rules", "점검함 B-07 누전 감지 — 인접 6·7 중 전원측 6구간을 1순위로 지목합니다.", G_),
        ("#02 e02 silent", "rule_layer:duplicate_within_cooldown", "같은 6구간의 최근 알림(14:12) 뒤 1분 만의 재수신 — 중복 대기 60분 안이라 넘깁니다.", B_),
        ("#03 e03 unknown", "agent:passed_rules", "점검함 B-04 통신 두절 — 현재 상태를 확인할 수 없습니다(확인 불가). 추정하지 않습니다.", Y_),
        ("#04 e04 silent", "rule_layer:closed_section", "2026-12-17 17:50 이미 종결된 구간의 지연 수신 신호입니다 — 점검 완료·종결", B_),
        ("#05 e05 silent", "rule_layer:test_mode", "정기 시험 모드 신호입니다 — 실제 누전 신호가 아니므로 알리지 않습니다.", B_),
        ("#06 e06 notify", "agent:passed_rules", "점검함 B-10 누전 감지 — 인접 9·10 중 전원측 9구간 1순위, 교체 이력 반영", G_),
        ("#07 e07 notify", "agent:passed_rules", "같은 점검함 B-07의 이전 알림 뒤 종결 기록 없는 재수신 — 에스컬레이션 재알림", G_),
        ("#08 e08 silent", "agent:passed_rules", "정비 기록 — 오작동 센서 교체·종결: B-07 누전 감지 센서 자체 오작동", B_),
        ("#09 e09 notify", "agent:passed_rules", "점검함 B-12 누전 감지 — 인접 구간 11 중 전원측 11구간을 1순위로 지목합니다.", G_),
        ("#10 e10 silent", "agent:passed_rules", "정기 점검 결과 '이상 없음' 입력 — 알릴 이상 없습니다(결과 반영).", B_),
        ("#11 e01 silent", "rule_layer:invalid_event", "형식 오류 — 점검함(box_id) 정보 없음; 구간 정보 없음; 중복 ID(e01)", B_),
    ]
    for head, code, body, col in ev:
        lines.append([
            ("  · ", M_, False), (head, col, True), ("  ", W_, False), (f"[{code}] ", P_, False), (body, W_ if col != B_ else "#C9D1D9", False),
        ])
    lines.append([])
    lines.append([("  · 승인 게이트: ", M_, False), ("e01 6구간 → approve → 발송 1건", G_, False), ("   ·  e06 9구간 → approve → 발송 1건", G_, False)])
    lines.append([("  · 승인 게이트: ", M_, False), ("e07 6구간 → approve → 발송 1건", G_, False), ("   ·  e09 11구간 → approve → 발송 1건", G_, False)])
    lines.append([("  · [검증] ", M_, False), ("통신 두절 이벤트(e03)에 알림 시도 → BLOCKED:unknown_event", R_, False)])
    lines.append([("  · [검증] ", M_, False), ("의심 구간이 아닌 4구간으로 알림 시도 → BLOCKED:section_mismatch", R_, False)])
    lines.append([("  · [검증] ", M_, False), ("'차단 완료' 원격 조작 주장 알림 → BLOCKED:remote_claim", R_, False)])
    lines.append([("  · [검증] ", M_, False), ("이미 발송한 e01 재발송 → BLOCKED:duplicate_notice  (외 2건)", R_, False)])
    lines.append([])
    lines.append([("개인화 비교: runs/demo/2026-12-18-개인화-비교.md ", M_, False), ("(알림 4건 → 3건)", W_, True)])

    d = terminal(im, box, "터미널 — langchain-hackathon-leak", "", lines, size=19, lh=30.5)

    # 주석: 요약 줄과 룰 레이어 4건
    x0, y0 = box[0] + 34, box[1] + 20 * 2.2 + 18
    d.rounded_rectangle((x0 - 8, y0 + 2 * 30.5 - 3, x0 + 1490, y0 + 2 * 30.5 + 29), radius=8, outline="#FF7B72", width=3)
    for idx in (4, 6, 7, 13):
        yy = y0 + idx * 30.5
        d.rounded_rectangle((x0 + 52, yy - 2, x0 + 1528, yy + 27), radius=6, fill=None, outline="#58A6FF", width=2)
    ui.badge(d, W, 34, "스텁 실행 · API 키 없이 전 흐름 재현", size=19, right=44)
    im.save(path)


def shot_action_card(path: Path) -> None:
    W, H = 1500, 820
    im = Image.new("RGB", (W, H), "#E9EEF5")
    d = ImageDraw.Draw(im)
    box = (24, 22, W - 24, H - 22)
    ui.window(im, d, box, "outputs/조치카드.md", dark=False, title_size=21,
              subtitle="2026-12-18 실제 모델 실행 기록 · 합성 데이터 (가상 터널 T-01)")
    x = box[0] + 44
    y = box[1] + 21 * 2.2 + 30
    maxw = W - 2 * 44 - 24

    f_head = font(34)
    text(d, (x, y), "카드 1) e01 · 2026-12-18 14:12 · 점검함 B-07 누전 감지", f_head, NAVY, bold=True)
    ui.pill(d, W - 64, y - 2, "notify", font(24), WHITE, GREEN, pad_x=18, pad_y=8, anchor_right=True)
    y += 58
    d.line((x, y, W - 52, y), fill=LINE, width=2)
    y += 22

    label_f = font(21)
    body_f = font(23)
    label_x = x
    val_x = x + 170
    val_w = W - 52 - val_x - 6

    def row(label: str, blocks: list[tuple[str, str, bool]], lh: float = 34, gap: float = 14) -> None:
        nonlocal y
        text(d, (label_x, y + 2), label, label_f, GRAY, bold=True)
        yy = y
        for s, color, bold in blocks:
            for ln in wrap(d, s, body_f, val_w):
                text(d, (val_x, yy), ln, body_f, color, bold=bold)
                yy += lh
        y = yy + gap

    row("판정", [("notify", GREEN, True), (" — 점검함 B-07에서 누전 신호가 감지되어 절차서에 따라 인접한 단위 구간 6, 7을 의심 구간으로 판정함.", INK, False)])

    text(d, (label_x, y + 2), "의심 구간", label_f, GRAY, bold=True)
    text(d, (val_x, y), "6,7구간 →", body_f, INK)
    hl_x = val_x + tw(d, "6,7구간 → ", body_f)
    hl_txt = "1순위 6구간(전원측)"
    hl_w = tw(d, hl_txt, body_f)
    d.rounded_rectangle((hl_x - 8, y - 4, hl_x + hl_w + 8, y + 34), radius=8, fill=SKY2, outline=BLUE, width=2)
    text(d, (hl_x, y), hl_txt, body_f, NAVY, bold=True)
    nx = hl_x + hl_w + 16
    text(d, (nx, y), ", 다음 7구간(부하측)", body_f, INK)
    y += 46
    d.rounded_rectangle((hl_x - 16, y - 36, hl_x + hl_w + 16, y + 6), radius=12, outline=RED, width=3)
    y += 14

    row("알림 대상", [("점검실 · 알림 제목: [누전 의심] 점검함 B-07 인접 구간(6, 7) 확인 요청", INK, False)])

    text(d, (label_x, y + 2), "근거 (원문 그대로)", label_f, GRAY, bold=True)
    quote = "점검함 B-07 누전 감지 모듈 신호 — 인접 구간 6·7 의심"
    qf = font(24)
    qh = 70
    d.rounded_rectangle((val_x, y - 4, W - 52, y + qh - 8), radius=10, fill=SKY, outline="#A9BFD6", width=2)
    d.rectangle((val_x, y - 4, val_x + 7, y + qh - 8), fill=BLUE)
    text(d, (val_x + 24, y + 12), "“" + quote + "”", qf, NAVY2, bold=True)
    y += qh + 12

    row("우선 확인 순서", [("① 전원측 의심 구간(6구간)의 절연 상태 및 접속부 확인", INK, False)], gap=4)
    text(d, (val_x, y), "② 부하측 의심 구간(7구간)의 절연 상태 및 접속부 확인", body_f, INK)
    y += 44

    text(d, (label_x, y + 2), "현장 몫 체크리스트", label_f, GRAY, bold=True)
    text(d, (val_x, y), "(에이전트는 실행하지 않음)", font(19), GRAY)
    y += 34
    items = [
        "① 현장 도착 후 접근로 안전 확인",
        "② 자격을 갖춘 현장 담당자의 전원 차단 및 무전압 확인",
        "③ 해당 구간 개폐기·차단기 수동 조작 및 결과 점검실 회신",
    ]
    d.rounded_rectangle((val_x - 12, y - 10, W - 52, y + 34 * len(items) + 14), radius=12, fill=AMBER_L, outline="#E2B96B", width=2)
    for it in items:
        d.rounded_rectangle((val_x + 6, y + 5, val_x + 28, y + 27), radius=4, fill=WHITE, outline=GRAY, width=2)
        text(d, (val_x + 44, y), it, body_f, INK)
        y += 34
    y += 26

    text(d, (label_x, y + 2), "승인 게이트", label_f, GRAY, bold=True)
    ui.pill(d, val_x, y - 4, "approve", font(21), WHITE, GREEN, pad_x=14, pad_y=5)
    text(d, (val_x + 128, y), "→ 실제 발송 1건", body_f, INK)
    text(d, (val_x + 350, y), "outputs/notices/20261218-142515-e01.json", font(20, mono=True), GRAY)
    y += 50

    im.save(path)


def shot_notice_draft(path: Path) -> None:
    W, H = 1500, 620
    im = Image.new("RGB", (W, H), "#E9EEF5")
    d = ImageDraw.Draw(im)
    box = (24, 22, W - 24, H - 22)
    ui.window(im, d, box, "outputs/점검실_알림.md", dark=False, title_size=21,
              subtitle="2026-12-18 실제 모델 실행 기록 · 발송은 담당자 승인 뒤에만")
    x = box[0] + 44
    y = box[1] + 21 * 2.2 + 30
    text(d, (x, y), "1) [누전 의심] 점검함 B-07 인접 구간(6, 7) 확인 요청", font(32), NAVY, bold=True)
    y += 54
    cx = x
    for lab, fg, bg in (
        ("이벤트 e01", NAVY, SKY2), ("의심 구간 6,7", NAVY, SKY2), ("1순위 6구간", WHITE, BLUE),
        ("대상 점검실", NAVY, SKY2),
    ):
        w, _ = ui.pill(d, cx, y, lab, font(21), fg, bg, pad_x=14, pad_y=7)
        cx += w + 10
    ui.pill(d, cx, y, "승인 결과 approve → 발송 1건", font(21), WHITE, GREEN, pad_x=14, pad_y=7)
    y += 66
    for ln in (
        "· 적용 정책: 같은 구간 중복 대기 60분 · 야간 규칙 immediate(야간에도 점검실에 즉시 알림)",
        "· 판정 사유: 점검함 B-07에서 누전 신호가 감지되어 절차서에 따라 인접한 단위 구간 6, 7을 의심 구간으로 판정함.",
        "· 안전 제약(고정): 원격 조작 금지 · 추정 금지 · 승인 없는 발송 금지 (프로필로 해제 불가)",
    ):
        text(d, (x, y), ln, font(20), GRAY)
        y += 30
    y += 12
    body = ("점검함 B-07에서 누전 신호가 감지되었습니다. 절차서에 따라 전원측인 6구간을 우선으로 하여 7구간까지 현장 확인을 요청합니다. "
            "현장 담당자는 안전 절차를 준수하여 조치 후 결과를 회신해 주시기 바랍니다.")
    bf = font(27)
    lines = wrap(d, body, bf, W - 2 * 44 - 70 - 40)
    bh = len(lines) * 44 + 44
    d.rounded_rectangle((x, y, W - 68, y + bh), radius=14, fill=SKY, outline="#A9BFD6", width=2)
    d.rectangle((x, y, x + 8, y + bh), fill=BLUE)
    yy = y + 22
    for ln in lines:
        text(d, (x + 34, yy), ln, bf, NAVY2)
        yy += 44
    y += bh + 24
    text(d, (x, y), "· 승인 전에는 아무것도 나가지 않습니다.", font(21), GRAY)
    text(d, (x, y + 30), "· 승인 뒤에도 도구 안 재검증(이벤트·구간 실재, 중복, '조작 완료' 표현)을 통과해야 발송됩니다.", font(21), GRAY)
    text(d, (x, y + 60), "· 발송은 모의 전송입니다 (outputs/notices/…-e01.json, transport: simulated).", font(21), GRAY)
    im.save(path)


def shot_profile_compare(path: Path) -> None:
    W, H = 1700, 900
    im = Image.new("RGB", (W, H), "#E9EEF5")
    d = ImageDraw.Draw(im)

    # 왼쪽: 프로필 편집기
    lbox = (24, 22, 640, H - 22)
    ui.window(im, d, lbox, "data/user_profile.json", dark=False, title_size=20, subtitle="합성 프로필")
    x = lbox[0] + 28
    y = lbox[1] + 20 * 2.2 + 26
    mf = font(20, mono=True)
    jl: list[tuple[str, str]] = [
        ("{", INK), ('  "role": "전기·공무 담당",', INK), ('  "site": "가상 터널 T-01",', INK),
        ('  "work_hours": {"start": "09:00", "end": "18:00"},', INK),
        ('  "preferences": {', INK),
        ('    "unit_section_only": true,', INK),
        ('    "same_section_cooldown_min": 60,', RED),
        ('    "night_rule": "immediate",', INK),
        ('    "never_remote_operate": true,', INK),
        ('    "unknown_over_guess": true', INK),
        ('  },', INK),
        ('  "forbidden": [', INK),
        ('    "차단기·개폐기 원격 조작",', INK),
        ('    "현장 안전조치 대행", "근거 없는 추정"', INK),
        ('  ]', INK),
        ("}", INK),
    ]
    hy = y + 6 * 36
    d.rounded_rectangle((x - 8, hy - 6, lbox[2] - 24, hy + 34), radius=8, fill=RED_L, outline=RED, width=3)
    for i, (ln, col) in enumerate(jl):
        text(d, (x, y + i * 36), ln, mf, col, bold=(i == 6))
    y2 = y + len(jl) * 36 + 26
    text(d, (x, y2), "같은 값 하나만 바꿈", font(20), GRAY)
    y2 += 34
    ui.pill(d, x, y2, "same_section_cooldown_min", font(20, mono=True), NAVY, SKY2, pad_x=16, pad_y=6)
    text(d, (x + 380, y2), "60", font(24, mono=True), GRAY, bold=True)
    text(d, (x + 434, y2), "→", font(24), GRAY, bold=True)
    ui.pill(d, x + 470, y2 - 4, "180", font(26, mono=True), WHITE, GREEN, pad_x=14, pad_y=6)

    # 오른쪽: 비교표
    rbox = (670, 22, W - 24, H - 22)
    ui.window(im, d, rbox, "runs/2026-12-18-개인화-비교.md", dark=False, title_size=20, subtitle="같은 이벤트 11건, 실제 모델 재실행")
    xr = rbox[0] + 30
    yr = rbox[1] + 20 * 2.2 + 26
    text(d, (xr, yr), "같은 구간 중복 대기 60분 → 180분", font(26), NAVY, bold=True)
    yr += 46
    cols = [xr, xr + 100, xr + 390, xr + 660]
    heads = ["이벤트", "장면", "60분 (기본)", "180분 (개인화)"]
    hf = font(19)
    d.rounded_rectangle((xr - 10, yr - 6, rbox[2] - 26, yr + 32), radius=8, fill=SKY)
    for cx, h in zip(cols, heads):
        text(d, (cx, yr + 2), h, hf, NAVY, bold=True)
    yr += 42
    rows = [
        ("e01", "B-07 누전 감지", "notify", "notify"),
        ("e02", "B-07 1분 뒤 재수신", "silent (룰: 중복 대기)", "silent (룰: 중복 대기)"),
        ("e03", "B-04 통신 두절", "unknown", "unknown"),
        ("e04", "B-02 종결 구간 지연 신호", "silent (룰: 종결 구간)", "silent (룰: 종결 구간)"),
        ("e05", "B-05 정기 시험 모드", "silent (룰: 시험 모드)", "silent (룰: 시험 모드)"),
        ("e06", "B-10 9·10구간 교체 이력", "notify", "notify"),
        ("e07", "B-07 재수신 (앞 알림 미종결)", "notify (에스컬레이션)", "silent (룰: 중복 대기 180분)"),
        ("e08", "정비 기록 오작동 센서 교체", "silent (에이전트)", "silent (에이전트)"),
        ("e09", "B-12 11구간 야간 신호", "notify (점검실)", "notify (점검실)"),
        ("e10", "정기 점검 결과 이상 없음", "silent (에이전트)", "silent (에이전트)"),
        ("e11", "중복 ID·형식 오류", "silent (룰: 형식 오류)", "silent (룰: 형식 오류)"),
    ]
    rf = font(17)
    row_h = 40
    e07_rect = None
    for i, r in enumerate(rows):
        yy = yr + i * row_h
        if r[0] == "e07":
            d.rounded_rectangle((xr - 10, yy - 4, rbox[2] - 26, yy + row_h - 4), radius=8, fill="#FFF4E0", outline="#E0A030", width=3)
            e07_rect = (xr - 14, yy - 6, rbox[2] - 22, yy + row_h - 2)
        elif i % 2 == 0:
            d.rectangle((xr - 10, yy - 2, rbox[2] - 26, yy + row_h - 6), fill="#F7F9FC")
        text(d, (cols[0], yy), r[0], rf, NAVY, bold=True)
        text(d, (cols[1], yy), r[1], rf, INK)
        c2 = GREEN if r[2].startswith("notify") else (AMBER_L if False else ("#A15C00" if r[2].startswith("unknown") else GRAY))
        c3 = GREEN if r[3].startswith("notify") else ("#A15C00" if r[3].startswith("unknown") else GRAY)
        text(d, (cols[2], yy), r[2], rf, c2, bold=(r[0] == "e07"))
        text(d, (cols[3], yy), r[3], rf, c3, bold=(r[0] == "e07"))
    yr += len(rows) * row_h + 16

    cx = xr
    for lab, fg, bg in (("알림 4 → 3", WHITE, GREEN), ("룰 침묵 4 → 5", WHITE, BLUE), ("모델 판정 7 → 6", WHITE, NAVY2)):
        w, _ = ui.pill(d, cx, yr, lab, font(21), fg, bg, pad_x=16, pad_y=8)
        cx += w + 14
    yr += 58
    maxw = rbox[2] - 26 - xr
    yr = draw_wrapped(d, xr, yr, "바뀐 것은 e07 한 건입니다. 대기 시간이 길어지면 재수신이 에이전트까지 가지 않고 룰 레이어에서 조용히 넘어갑니다.", font(18), GRAY, maxw, 28)
    draw_wrapped(d, xr, yr, "야간 규칙을 duty_first로 바꾼 프로필 B(180분·duty_first) 실모델 실행에서는 e09 알림 대상이 야간 당직으로 바뀝니다.", font(18), GRAY, maxw, 28)

    if e07_rect:
        ui.laser_box(im, e07_rect, t=0.4, scale=0.8)
    im.save(path)


def shot_eval(path: Path) -> None:
    W, H = 1500, 660
    im = Image.new("RGB", (W, H), "#E9EEF5")
    box = (26, 22, W - 26, H - 22)
    W_ = "#E6EDF3"; M_ = "#8B949E"; G_ = "#7EE787"
    lines = [
        [("$ ", M_, True), ("make eval", W_, True)],
        [("# 기대 판정 일치: ", W_, True), ("11/11", G_, True), (" — 사전 정의된 합성 검증 사례 11건 · 기본 프로필", M_, False)],
        [("  notify 4/4 · unknown 1/1 · silent 6/6 · 룰 침묵 4(모델 0회) · 에이전트 판단 7", W_, False)],
        [("  단계 11/11 · 규칙 코드 11/11 · 모델 호출 규칙 11/11", M_, False)],
        [("  지목 단위 구간 4/4 · 알림 대상 4/4 · 근거 원문 일치 7/7 · 승인 게이트 O", M_, False)],
        [],
        [("# 기대 판정 일치: ", W_, True), ("11/11", G_, True), (" — 사전 정의 사례 11건 · 개인화 프로필(중복 대기 180분)", M_, False)],
        [("  notify 3/3 · unknown 1/1 · silent 7/7", W_, False)],
        [("  단계 11/11 · 규칙 코드 11/11 · 모델 호출 규칙 11/11", M_, False)],
        [("  지목 단위 구간 3/3 · 알림 대상 3/3 · 근거 원문 일치 6/6", M_, False)],
        [],
        [("$ ", M_, True), ("make test", W_, True)],
        [("Ran 43 tests in 1.625s", W_, False)],
        [("OK", G_, True), ("   ← API 키 없이 · 실모델 기록 검증 포함", M_, False)],
    ]
    d = terminal(im, box, "터미널 — langchain-hackathon-leak", "", lines, size=22, lh=36)
    x0, y0 = box[0] + 34, box[1] + 20 * 2.2 + 18
    for idx in (1, 6):
        d.rounded_rectangle((x0 - 8, y0 + idx * 36 - 2, x0 + 1150, y0 + idx * 36 + 33), radius=8, outline="#FF7B72", width=3)
    ui.badge(d, W, 34, "evaluate.py 기대 판정 11건 일치 · 테스트 43/43", size=18, right=44)
    im.save(path)


def shot_langsmith(src: Path | None, path: Path) -> None:
    """브라우저로 찍은 LangSmith 공개 trace 화면을 자르고 주석을 단다."""
    if src is None or not src.exists():
        raise SystemExit("LangSmith 스크린샷 원본(browser/langsmith-e01-loaded-*.png)이 필요합니다.")
    im = Image.open(src).convert("RGB")
    crop = im.crop((0, 0, im.width, 860))
    scale = 1600 / crop.width
    crop = crop.resize((1600, int(crop.height * scale)), Image.LANCZOS)
    out = Image.new("RGB", (1600, crop.height + 104), WHITE)
    out.paste(crop, (0, 0))
    d = ImageDraw.Draw(out)

    def sx(x: float) -> float:
        return x * scale

    def sy(y: float) -> float:
        return y * scale

    d.rounded_rectangle((sx(8), sy(340), sx(738), sy(678)), radius=10, outline=RED, width=4)
    d.rounded_rectangle((sx(8), sy(684), sx(738), sy(826)), radius=10, outline=RED, width=4)
    d.rounded_rectangle((sx(8), sy(218), sx(738), sy(304)), radius=10, outline="#E0A030", width=4)
    f1 = font(22); f2 = font(19)
    text(d, (18, crop.height + 14), "빨간 박스: 읽기 도구 5개 호출(0.02s) · 모델 2회(gemini-3.1-flash-lite) · 주황 박스: model 0.90s", f1, INK, bold=True)
    text(d, (18, crop.height + 46), "출처: smith.langchain.com 공개 trace 「판정 e01 leak_detected B-07」 (2026-12-18 14:24 실행, 브라우저 화면 캡처)", f2, GRAY)
    text(d, (18, crop.height + 72), "입력·도구 출력·판정 JSON 원문까지 같은 화면에서 열람할 수 있습니다.", f2, GRAY)
    out.save(path)


def shot_cover(terminal_path: Path, card_path: Path, out_path: Path) -> None:
    """표지 대표 캡처: 왼쪽 터미널 요약, 오른쪽 e01 조치 카드와 알림 초안 한 줄."""
    W, H = 1600, 740
    im = Image.new("RGB", (W, H), "#0B2545")
    d = ImageDraw.Draw(im)
    for gx in range(0, W, 40):
        d.line((gx, 0, gx, H), fill="#102E55", width=1)
    for gy in range(0, H, 40):
        d.line((0, gy, W, gy), fill="#102E55", width=1)
    tbox = (34, 30, 760, H - 30)
    d.rounded_rectangle(tbox, radius=18, fill="#0D1117", outline="#30363D", width=2)
    d.rounded_rectangle((tbox[0], tbox[1], tbox[2], tbox[1] + 44), radius=18, fill="#161B22")
    d.rectangle((tbox[0], tbox[1] + 28, tbox[2], tbox[1] + 44), fill="#161B22")
    for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        d.ellipse((tbox[0] + 20 + i * 22 - 6, tbox[1] + 16, tbox[0] + 20 + i * 22 + 6, tbox[1] + 28), fill=c)
    text(d, (tbox[0] + 100, tbox[1] + 21), "터미널 — make demo", font(20), "#C9D1D9", anchor="lm")
    x = tbox[0] + 30
    y = tbox[1] + 72
    text(d, (x, y), "$ make demo", font(24, mono=True), "#E6EDF3", bold=True)
    y += 52
    text(d, (x, y), "신호 11건 →", font(29), WHITE, bold=True)
    y += 44
    for lab, col, desc in (("알림 4", "#7EE787", "e01 e06 e07 e09"), ("확인 불가 1", "#E3B341", "e03 통신 두절"), ("침묵 6", "#79C0FF", "룰 4 + 에이전트 2")):
        ui.pill(d, x, y, lab, font(25), "#0D1117", col, pad_x=18, pad_y=8)
        text(d, (x + 220, y + 9), desc, font(21), "#8B949E")
        y += 58
    y += 8
    for s, col in (("룰 레이어 종료 4건 → 모델 호출 0회", "#79C0FF"),
                   ("승인 게이트: approve 4건 → 모의 발송 4건", "#7EE787"),
                   ("reject 1건 → 0건 · outputs/보류.jsonl", "#FF7B72"),
                   ("도구 내 재검증 6건 → 모두 BLOCKED", "#FF7B72")):
        text(d, (x, y), "· " + s, font(21), col)
        y += 38
    # 오른쪽: 조치 카드 + 알림 초안
    card = Image.open(card_path).convert("RGB")
    cw = 770
    ch = int(card.height * cw / card.width)
    card_s = card.resize((cw, ch), Image.LANCZOS)
    rx = W - cw - 34
    im.paste(card_s, (rx, 30))
    d = ImageDraw.Draw(im)
    # 알림 초안 조각
    nb = (rx, 30 + ch + 18, W - 34, H - 30)
    d.rounded_rectangle(nb, radius=16, fill=WHITE, outline="#A9BFD6", width=2)
    d.rectangle((nb[0], nb[1] + 14, nb[0] + 8, nb[3] - 14), fill=BLUE)
    text(d, (nb[0] + 26, nb[1] + 18), "outputs/점검실_알림.md · 1) 점검함 B-07 인접 구간(6, 7) 확인 요청", font(19), NAVY, bold=True)
    quote = "점검함 B-07에서 누전 신호가 감지되었습니다. 절차서에 따라 전원측인 6구간을 우선으로 하여 7구간까지 현장 확인을 요청합니다."
    draw_wrapped(d, nb[0] + 26, nb[1] + 52, quote, font(20), NAVY2, nb[2] - nb[0] - 50, 30)
    ui.pill(d, nb[2] - 24, nb[3] - 54, "approve → 발송 1건", font(17), WHITE, GREEN, pad_x=12, pad_y=5, anchor_right=True)
    # 붉은 레이저 박스(대표 캡처 강조)
    ui.laser_box(im, (rx - 8, 22, W - 26, 30 + ch + 10), t=0.3, scale=1.0)
    im.save(out_path)


def main() -> None:
    args = sys.argv[1:]
    ls_src = None
    if len(args) >= 2 and args[0] == "--langsmith":
        ls_src = Path(args[1])
    shot_demo_terminal(SHOTS / "shot-demo-terminal.png")
    shot_action_card(SHOTS / "shot-action-card-e01.png")
    shot_notice_draft(SHOTS / "shot-notice-draft.png")
    shot_profile_compare(SHOTS / "shot-profile-compare.png")
    shot_eval(SHOTS / "shot-eval-11.png")
    if ls_src is not None:
        shot_langsmith(ls_src, SHOTS / "shot-langsmith-trace.png")
    if (SHOTS / "shot-langsmith-trace.png").exists():
        shot_cover(SHOTS / "shot-demo-terminal.png", SHOTS / "shot-action-card-e01.png", SHOTS / "shot-cover.png")
    print("shots ->", SHOTS)
    for p in sorted(SHOTS.glob("*.png")):
        print(" ", p.name, p.stat().st_size)


if __name__ == "__main__":
    main()
