#!/usr/bin/env python3
"""데모 영상(docs/demo.mp4) 화면을 1280×720 으로 그린다.

모든 화면은 실제 실행 기록 파일의 문장(outputs/조치카드.md, outputs/점검실_알림.md,
data/user_profile.json, runs/2026-12-18-개인화-비교.md, LangSmith 공개 trace 화면)을
그대로 옮겨 그린다. 각 장면의 레이저 표적 좌표도 여기서 함께 정의한다.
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
    AMBER, AMBER_L, BLUE, GOLD, GRAY, GREEN, GREEN_L, INK, LINE, LIGHT, NAVY, NAVY2,
    PURPLE, PURPLE_L, RED, RED_L, SKY, SKY2, TEAL, TEAL_L, WHITE, draw_wrapped,
    font, pill, text, tw, wrap,
)

W, H = 1280, 720
SHOTS = ROOT / "docs" / "shots"
FIGS = ROOT / "docs" / "figures"

LIGHT_BG = "#F2F6FB"


def _light_canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGB", (W, H), LIGHT_BG)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 6), fill=NAVY)
    return im, d


def _head(d: ImageDraw.ImageDraw, title: str, sub: str = "", size: int = 27) -> None:
    text(d, (34, 22), title, font(size), NAVY, bold=True)
    if sub:
        text(d, (34, 22 + size + 8), sub, font(16), GRAY)


def base_n1() -> Image.Image:
    im = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(im)
    # 그라데이션
    for y in range(H):
        k = y / H
        r = int(11 + (18 - 11) * k)
        g = int(37 + (58 - 37) * k)
        b = int(69 + (99 - 69) * k)
        d.line((0, y, W, y), fill=(r, g, b))
    for gx in range(0, W, 48):
        d.line((gx, 0, gx, H), fill="#14325A", width=1)
    for gy in range(0, H, 48):
        d.line((0, gy, W, gy), fill="#14325A", width=1)
    text(d, (W / 2, 118), "2026 LANGCHAIN PERSONAL AGENT HACKATHON 제출작", font(20), "#9CC4EE", anchor="mm")
    text(d, (W / 2, 232), "터널전용 누전 레이더", font(74), WHITE, bold=True, anchor="mm")
    d.rounded_rectangle((W / 2 - 170, 286, W / 2 + 170, 292), radius=3, fill=GOLD)
    text(d, (W / 2, 356), "점검함 누전 신호를 단위 구간으로 지목해", font(28), "#D9E8F8", anchor="mm")
    text(d, (W / 2, 400), "조치 카드와 알림 초안을 만드는 개인 에이전트", font(28), "#D9E8F8", anchor="mm")
    text(d, (W / 2, 505), "오다연 (DAYEON OH, 개인 참가)", font(21), "#9BB9D6", anchor="mm")
    text(d, (W / 2, 540), "모든 데이터는 합성입니다 (가상 터널 T-01)", font(18), "#7E9DBD", anchor="mm")
    return im


def base_n2() -> Image.Image:
    im, d = _light_canvas()
    _head(d, "점검함 신호가 오면", "합성 데이터 · 가상 터널 T-01 · 점검함 B-01~B-12 · 단위 구간 1~11")
    # 구간맵
    y_box = 146
    for i in range(12):
        bx = 44 + i * 100
        is_b07 = (i == 6)
        is_b04 = (i == 3)
        fill = BLUE if is_b07 else ("#D5DBE3" if is_b04 else WHITE)
        outline = BLUE if is_b07 else ("#8A94A3" if is_b04 else "#9BB4D0")
        d.rounded_rectangle((bx, y_box, bx + 62, y_box + 58), radius=10, fill=fill, outline=outline, width=2)
        text(d, (bx + 31, y_box + 29), f"B-{i + 1:02d}", font(15), WHITE if is_b07 else INK, bold=is_b07, anchor="mm")
        if is_b04:
            text(d, (bx + 31, y_box + 80), "통신 두절", font(14), GRAY, anchor="mm")
        if i < 11:
            seg = i + 1
            cx = bx + 62 + 19
            if seg in (6, 7):
                d.rounded_rectangle((cx - 20, y_box + 66, cx + 20, y_box + 94), radius=12, fill=AMBER_L, outline="#D9A441", width=2)
                text(d, (cx, y_box + 80), str(seg), font(17), "#8A4B00", bold=True, anchor="mm")
            else:
                text(d, (cx, y_box + 80), str(seg), font(15), GRAY, anchor="mm")
    text(d, (44, 108), "점검함 사이가 하나의 단위 구간입니다. B-07 신호 → 의심 구간 6·7, 1순위는 전원측 6구간", font(16), GRAY)
    # 질문 카드 3개
    cards = [("어느 구간?", "점검함 번호를 단위 구간 1~11로 좁히기"), ("무엇부터?", "전원측 우선, 최근 교체 이력 반영"), ("누구에게?", "점검실 알림 초안과 현장 몫 구분")]
    for i, (t1, t2) in enumerate(cards):
        x0 = 34 + i * 410
        d.rounded_rectangle((x0, 318, x0 + 392, 470), radius=16, fill=WHITE, outline="#B9CBE0", width=2)
        d.rounded_rectangle((x0, 318, x0 + 8, 470), radius=4, fill=BLUE if i != 1 else TEAL)
        text(d, (x0 + 30, 340), t1, font(30), NAVY, bold=True)
        text(d, (x0 + 30, 404), t2, font(17), GRAY)
    # 지금 하는 일
    d.rounded_rectangle((34, 486, W - 34, 550), radius=14, fill="#E7EEF7", outline="#B9CBE0", width=2)
    text(d, (56, 518), "지금 하는 일:   ① 구간맵 확인    →    ② 정비 이력 검색    →    ③ 점검실에 보낼 문장 작성", font(20), NAVY, anchor="lm")
    text(d, (56, 562), "통신 두절 점검함(B-04)은 짐작으로 넘기거나 방치하게 됩니다.", font(16), GRAY)
    return im


def base_n3() -> Image.Image:
    im, d = _light_canvas()
    _head(d, "판정은 네 가지", "가상 터널 T-01 · 합성 데이터")
    cards = [
        ("notify", "알림", "누전 의심 구간을 지목해 조치 카드와 점검실 알림 초안을 만듭니다.", "이번 실행 4건", BLUE, "#E3EEFA"),
        ("field_task", "현장 작업지시", "현장 작업 요청이 들어오면 create_work_order 승인 게이트로 넘깁니다.", "이번 실행 0건", TEAL, TEAL_L),
        ("unknown", "확인 불가", "통신 두절이나 데이터 부족. 추정하지 않고 확인 불가로 남깁니다.", "이번 실행 1건 (e03)", "#A15C00", AMBER_L),
        ("silent", "침묵", "중복, 종결, 시험 모드, 형식 오류는 모델을 부르지 않고 조용히 넘깁니다.", "이번 실행 6건", "#5B6672", "#ECEFF3"),
    ]
    pos = [(34, 86), (650, 86), (34, 306), (650, 306)]
    for (code, ko, desc, cnt, col, bg), (x0, y0) in zip(cards, pos):
        d.rounded_rectangle((x0, y0, x0 + 596, y0 + 204), radius=18, fill=bg, outline=col, width=3)
        text(d, (x0 + 28, y0 + 22), code, font(28, mono=True), col, bold=True)
        text(d, (x0 + 28 + tw(d, code, font(28, mono=True)) + 16, y0 + 26), ko, font(22), col, bold=True)
        draw_wrapped(d, x0 + 28, y0 + 76, desc, font(19), INK, 540, 27)
        pill(d, x0 + 28, y0 + 154, cnt, font(18), WHITE, col, pad_x=14, pad_y=6)
    # 원칙 배너
    d.rounded_rectangle((34, 520, W - 34, 576), radius=14, fill=RED_L, outline=RED, width=3)
    text(d, (W / 2, 548), "원격 조작 도구 없음 — 현장 조작(전원 차단, 무전압 확인, 개폐기 조작)은 사람 몫", font(19), RED, bold=True, anchor="mm")
    return im


def base_n4() -> Image.Image:
    """architecture.svg 를 1280 폭으로 렌더해 위 46px 띠(배지 자리)와 합친다. 1280×926."""
    import pymupdf

    svg = FIGS / "architecture.svg"
    doc = pymupdf.open(str(svg))
    pdf = pymupdf.open("pdf", doc.convert_to_pdf())
    pix = pdf[0].get_pixmap(matrix=pymupdf.Matrix(1.0, 1.0), alpha=False)
    arch = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    out = Image.new("RGB", (1280, 926), "#F8FAFD")
    out.paste(arch, (0, 46))
    return out


def base_n5() -> Image.Image:
    im = Image.new("RGB", (W, H), "#0B1117")
    d = ImageDraw.Draw(im)
    box = (12, 10, W - 12, H - 10)
    d.rounded_rectangle(box, radius=14, fill="#0D1117", outline="#30363D", width=2)
    d.rounded_rectangle((12, 10, W - 12, 48), radius=14, fill="#161B22")
    d.rectangle((12, 32, W - 12, 48), fill="#161B22")
    for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        d.ellipse((28 + i * 22 - 6, 29 - 6, 28 + i * 22 + 6, 29 + 6), fill=c)
    text(d, (110, 28), "터미널 — langchain-hackathon-leak · make demo", font(16), "#C9D1D9", anchor="lm")
    G_, R_, B_, Y_, W_, M_, P_ = "#7EE787", "#FF7B72", "#79C0FF", "#E3B341", "#E6EDF3", "#8B949E", "#D2A8FF"
    x0, y0 = 38, 62
    f = font(17, mono=True)
    lh = 25.6
    rows: list[list[tuple[str, str, bool]]] = [
        [("$ ", M_, True), ("make demo", W_, True), ("   # API 키 없음 · 스텁 모델", M_, False)],
        [("[2026-12-18] 신호 11건 → ", W_, True), ("알림 4", G_, True), (" · 현장 작업지시 0 · ", W_, False), ("확인 불가 1", Y_, True), (" · ", W_, False), ("침묵 6", B_, True), ("  (룰 4 · 모델 판정 7)", M_, False)],
        [],
        [("  · ", M_, False), ("#01 e01 notify ", G_, True), ("[agent:passed_rules] ", P_, False), ("B-07 누전 감지 — 인접 6·7 중 전원측 6구간 1순위", W_, False)],
        [("  · ", M_, False), ("#02 e02 silent ", B_, True), ("[rule_layer:duplicate_within_cooldown] ", P_, False), ("같은 6구간 1분 만의 재수신 — 중복 대기 60분", "#C9D1D9", False)],
        [("  · ", M_, False), ("#03 e03 unknown", Y_, True), (" [agent:passed_rules] ", P_, False), ("B-04 통신 두절 — 확인 불가, 추정하지 않습니다", W_, False)],
        [("  · ", M_, False), ("#04 e04 silent ", B_, True), ("[rule_layer:closed_section] ", P_, False), ("어제 종결된 구간의 지연 수신 신호", "#C9D1D9", False)],
        [("  · ", M_, False), ("#05 e05 silent ", B_, True), ("[rule_layer:test_mode] ", P_, False), ("정기 시험 모드 신호 — 실제 누전 신호가 아님", "#C9D1D9", False)],
        [("  · ", M_, False), ("#06 e06 notify ", G_, True), ("[agent:passed_rules] ", P_, False), ("B-10 누전 감지 — 전원측 9구간 1순위, 교체 이력 반영", W_, False)],
        [("  · ", M_, False), ("#07 e07 notify ", G_, True), ("[agent:passed_rules] ", P_, False), ("B-07 재수신 — 종결 기록 없어 에스컬레이션", W_, False)],
        [("  · ", M_, False), ("#08 e08 silent ", B_, True), ("[agent:passed_rules] ", P_, False), ("정비 기록 — 오작동 센서 교체·종결", "#C9D1D9", False)],
        [("  · ", M_, False), ("#09 e09 notify ", G_, True), ("[agent:passed_rules] ", P_, False), ("B-12 누전 감지 — 11구간 1순위, 야간 즉시 알림", W_, False)],
        [("  · ", M_, False), ("#10 e10 silent ", B_, True), ("[agent:passed_rules] ", P_, False), ("정기 점검 결과 '이상 없음'", "#C9D1D9", False)],
        [("  · ", M_, False), ("#11 e01 silent ", B_, True), ("[rule_layer:invalid_event] ", P_, False), ("형식 오류 — box_id 없음, 중복 ID(e01)", "#C9D1D9", False)],
        [],
        [("  · 승인 게이트: ", M_, False), ("e01 e06 e07 e09 → approve → 모의 발송 4건", G_, False)],
        [("  · 승인 게이트: ", M_, False), ("e01 reject → 0건 · outputs/보류.jsonl", R_, False)],
        [("  · 도구 내 재검증: ", M_, False), ("6건 모두 BLOCKED", R_, True), (" (unknown_event · section_mismatch · remote_claim · duplicate_notice)", M_, False)],
    ]
    for i, segs in enumerate(rows):
        x = x0
        y = y0 + i * lh
        for s, col, bold in segs:
            text(d, (x, y), s, f, col, bold=bold)
            x += tw(d, s, f)
    # 정적 강조: 요약 줄, 룰 레이어 4건(e02·e04·e05·e11) — 줄별 실제 글자 폭에 맞춘 상자
    row_w = [sum(tw(d, s, f) for s, _, _ in segs) for segs in rows]
    d.rounded_rectangle((x0 - 8, y0 + 1 * lh - 3, x0 + row_w[1] + 12, y0 + 1 * lh + 24), radius=7, outline=R_, width=2)
    for grp in ((4,), (6, 7), (13,)):  # (e02), (e04·e05), (e11)
        y_top = y0 + grp[0] * lh + 1
        y_bot = y0 + grp[-1] * lh + 24
        right = max(x0 + row_w[i] + 12 for i in grp)
        d.rounded_rectangle((x0 + 12, y_top, right, y_bot), radius=5, outline="#58A6FF", width=2)
    return im


def base_n6() -> Image.Image:
    im, d = _light_canvas()
    # 왼쪽: 실제 LangSmith 공개 trace 화면 캡처(브라우저)에서 왼쪽 trace 트리만 자른다
    shot = Image.open(SHOTS / "shot-langsmith-trace.png").convert("RGB")
    crop = shot.crop((0, 60, 640, 726))  # 640 x 666
    ch = 532
    cw = int(crop.width * ch / crop.height)
    crop = crop.resize((cw, ch), Image.LANCZOS)
    im.paste(crop, (12, 40))
    d.rectangle((12, 40, 12 + cw, 40 + ch), outline=LINE, width=2)
    # 왼쪽 자른 그림 안의 강조(원본 좌표 → 합성 좌표 변환)
    sx = cw / 640
    sy = ch / 666

    def L(x, y):
        return (12 + x * sx, 40 + y * sy)

    # 오른쪽 요약
    x0 = 12 + cw + 18
    rw = W - 14 - x0
    text(d, (x0, 24), "판정 e01 · LangSmith trace", font(22), NAVY, bold=True)
    # 도구 호출 박스
    d.rounded_rectangle((x0, 64, W - 14, 240), radius=14, fill=WHITE, outline="#9BBCE0", width=2)
    text(d, (x0 + 16, 76), "모델 2회 · 읽기 도구 5개 (첫 턴에 한꺼번에 호출)", font(17), BLUE, bold=True)
    tools = ["read_events", "read_section_map", "read_maintenance_history", "read_safety_procedure", "read_profile"]
    tx, ty = x0 + 16, 112
    for tool in tools:
        w = tw(d, tool, font(15, mono=True)) + 20
        if tx + w > W - 24:
            tx = x0 + 16
            ty += 34
        d.rounded_rectangle((tx, ty, tx + w, ty + 26), radius=8, fill=SKY, outline="#7DA3CC", width=1)
        text(d, (tx + 10, ty + 13), tool, font(15, mono=True), NAVY, anchor="lm")
        tx += w + 8
    text(d, (x0 + 16, 210), "도구 호출 시간 0.02s · 모델 호출 0.88s + 1.40s", font(14), GRAY)
    # 판정 JSON 박스
    d.rounded_rectangle((x0, 252, W - 14, 470), radius=14, fill="#0F1B2D", outline=NAVY2, width=2)
    text(d, (x0 + 16, 264), "판정 JSON (모델 출력 그대로)", font(16), "#8FB8E8", bold=True)
    jl = [
        ('"decision": "notify",', "#7EE787"),
        ('"primary_section": "6",', "#FFD54F"),
        ('"suspected_sections": ["6", "7"],', "#E6EDF3"),
        ('"notify_target": "점검실",', "#E6EDF3"),
        ('"evidence": [', "#E6EDF3"),
        ('  "점검함 B-07 누전 감지 모듈 신호 — 인접 구간 6·7 의심"', "#FFD54F"),
        ("],", "#E6EDF3"),
    ]
    for i, (ln, col) in enumerate(jl):
        text(d, (x0 + 16, 294 + i * 23.5), ln, font(14.5, mono=True), col)
    # 링크 박스
    d.rounded_rectangle((x0, 482, W - 14, 566), radius=14, fill=GREEN_L, outline=GREEN, width=2)
    text(d, (x0 + 16, 494), "모든 호출은 LangSmith 공개 링크로 남음", font(17), GREEN, bold=True)
    text(d, (x0 + 16, 522), "smith.langchain.com/public/… · 공개 링크 15개", font(14.5), INK)
    text(d, (x0 + 16, 544), "입력, 도구 출력, 판정 JSON 원문까지 열람 가능", font(14), GRAY)
    return im


def base_n7() -> Image.Image:
    im = Image.new("RGB", (W, H), "#E9EEF5")
    d = ImageDraw.Draw(im)
    box = (12, 10, W - 12, H - 10)
    ui.window(im, d, box, "outputs/조치카드.md", dark=False, title_size=18, subtitle="")
    d = ImageDraw.Draw(im)
    x = 40
    y = 62
    text(d, (x, y), "카드 1) e01 · 2026-12-18 14:12 · 점검함 B-07 누전 감지", font(24), NAVY, bold=True)
    pill(d, W - 28, y - 2, "notify", font(18), WHITE, GREEN, pad_x=14, pad_y=5, anchor_right=True)
    y += 42
    d.line((x, y, W - 30, y), fill=LINE, width=2)
    y += 14
    lf = font(16)
    bf = font(19)
    # 판정
    text(d, (x, y + 1), "판정", lf, GRAY, bold=True)
    yy = draw_wrapped(d, x + 110, y, "notify — 점검함 B-07에서 누전 신호가 감지되어 절차서에 따라 인접한 단위 구간 6, 7을 의심 구간으로 판정함.", bf, INK, W - 30 - (x + 110), 27)
    y = yy + 6
    # 의심 구간
    text(d, (x, y + 1), "의심 구간", lf, GRAY, bold=True)
    text(d, (x + 110, y), "6,7구간 →", bf, INK)
    hx = x + 110 + tw(d, "6,7구간 → ", bf)
    hl = "1순위 6구간(전원측)"
    hw = tw(d, hl, bf)
    d.rounded_rectangle((hx - 8, y - 4, hx + hw + 8, y + 28), radius=8, fill=SKY2, outline=BLUE, width=2)
    text(d, (hx, y), hl, bf, NAVY, bold=True)
    text(d, (hx + hw + 12, y), ", 다음 7구간(부하측)", bf, INK)
    y += 40
    # 근거
    text(d, (x, y + 1), "근거 (원문 그대로)", lf, GRAY, bold=True)
    qh = 52
    d.rounded_rectangle((x + 110, y - 6, W - 30, y + qh - 6), radius=10, fill=SKY, outline="#A9BFD6", width=2)
    d.rectangle((x + 110, y - 6, x + 117, y + qh - 6), fill=BLUE)
    text(d, (x + 132, y + 8), "“점검함 B-07 누전 감지 모듈 신호 — 인접 구간 6·7 의심”", font(20), NAVY2, bold=True)
    y += qh + 10
    # 우선 확인 순서
    text(d, (x, y + 1), "우선 확인 순서", lf, GRAY, bold=True)
    text(d, (x + 110, y), "① 전원측 의심 구간(6구간)의 절연 상태 및 접속부 확인", bf, INK)
    y += 27
    text(d, (x + 110, y), "② 부하측 의심 구간(7구간)의 절연 상태 및 접속부 확인", bf, INK)
    y += 34
    # 현장 몫
    text(d, (x, y + 1), "현장 몫", lf, GRAY, bold=True)
    text(d, (x + 110, y + 1), "체크리스트 (에이전트는 실행하지 않음)", lf, GRAY)
    y += 26
    items = [
        "① 현장 도착 후 접근로 안전 확인",
        "② 자격을 갖춘 현장 담당자의 전원 차단 및 무전압 확인",
        "③ 해당 구간 개폐기·차단기 수동 조작 및 결과 점검실 회신",
    ]
    bh = len(items) * 28 + 16
    d.rounded_rectangle((x + 100, y - 6, W - 30, y + bh - 6), radius=10, fill=AMBER_L, outline="#E2B96B", width=2)
    for it in items:
        d.rounded_rectangle((x + 114, y + 2, x + 132, y + 20), radius=3, fill=WHITE, outline=GRAY, width=2)
        text(d, (x + 144, y), it, font(18), INK)
        y += 28
    y += 16
    # 승인 게이트
    text(d, (x, y + 1), "승인 게이트", lf, GRAY, bold=True)
    pill(d, x + 110, y - 4, "approve", font(17), WHITE, GREEN, pad_x=12, pad_y=4)
    text(d, (x + 220, y), "→ 모의 발송 1건", font(18), INK)
    text(d, (x + 400, y), "outputs/notices/20261218-142515-e01.json", font(15, mono=True), GRAY)
    return im


def base_n8() -> Image.Image:
    im = Image.new("RGB", (W, H), "#E9EEF5")
    d = ImageDraw.Draw(im)
    # 왼쪽: 점검실 알림 초안
    lbox = (12, 10, 628, H - 10)
    ui.window(im, d, lbox, "outputs/점검실_알림.md", dark=False, title_size=17)
    d = ImageDraw.Draw(im)
    x = 34
    y = 62
    text(d, (x, y), "1) [누전 의심] 점검함 B-07", font(20), NAVY, bold=True)
    text(d, (x, y + 28), "인접 구간(6, 7) 확인 요청", font(20), NAVY, bold=True)
    y += 66
    cx = x
    for lab in ("e01", "의심 6,7", "1순위 6", "점검실"):
        w, _ = pill(d, cx, y, lab, font(14), NAVY, SKY2, pad_x=9, pad_y=4)
        cx += w + 6
    y += 38
    body = ("점검함 B-07에서 누전 신호가 감지되었습니다. 절차서에 따라 전원측인 6구간을 우선으로 하여 7구간까지 현장 확인을 요청합니다. "
            "현장 담당자는 안전 절차를 준수하여 조치 후 결과를 회신해 주시기 바랍니다.")
    bf = font(19)
    lines = wrap(d, body, bf, lbox[2] - x - 30)
    bh = len(lines) * 30 + 28
    d.rounded_rectangle((x, y, lbox[2] - 14, y + bh), radius=10, fill=SKY, outline="#A9BFD6", width=2)
    d.rectangle((x, y, x + 6, y + bh), fill=BLUE)
    for i, ln in enumerate(lines):
        text(d, (x + 18, y + 14 + i * 30), ln, bf, NAVY2)
    y += bh + 16
    pill(d, x, y, "승인 결과 approve → 발송 1건", font(15), WHITE, GREEN, pad_x=10, pad_y=5)
    y += 42
    for ln in ("· 승인 전에는 아무것도 나가지 않습니다.", "· 승인 뒤 도구 재검증을 통과해야 발송됩니다.", "· 발송은 모의 전송 (transport: simulated)."):
        text(d, (x, y), ln, font(14), GRAY)
        y += 23
    # 오른쪽: 승인 게이트와 재검증
    rbox = (648, 10, W - 12, H - 10)
    ui.window(im, d, rbox, "승인 게이트", dark=False, title_size=17)
    d = ImageDraw.Draw(im)
    rx = 668
    y = 62
    text(d, (rx, y), "interrupt_on + MemorySaver — 도구 호출에서 멈춤", font(15), AMBER, bold=True)
    y += 28
    # approve
    d.rounded_rectangle((rx, y, rbox[2] - 16, y + 78), radius=12, fill=GREEN_L, outline=GREEN, width=2)
    d.rectangle((rx, y + 8, rx + 6, y + 70), fill=GREEN)
    text(d, (rx + 18, y + 10), "approve → 모의 발송 1건", font(21), GREEN, bold=True)
    text(d, (rx + 18, y + 44), "outputs/notices/20261218-142515-e01.json", font(13.5, mono=True), INK)
    y += 90
    # reject
    d.rounded_rectangle((rx, y, rbox[2] - 16, y + 78), radius=12, fill=RED_L, outline="#8A3B3B", width=2)
    d.rectangle((rx, y + 8, rx + 6, y + 70), fill="#8A3B3B")
    text(d, (rx + 18, y + 10), "reject → 0건 + 보류 기록", font(21), "#8A3B3B", bold=True)
    text(d, (rx + 18, y + 44), 'outputs/보류.jsonl · "사용자가 승인을 거절 — 보내지 않고 보류로 기록"', font(13), INK)
    y += 94
    # BLOCKED
    d.rounded_rectangle((rx, y, rbox[2] - 16, y + 210), radius=12, fill=PURPLE_L, outline=PURPLE, width=2)
    text(d, (rx + 16, y + 10), "도구 내 재검증 — 승인을 통과해도 다시 막음", font(17), PURPLE, bold=True)
    bl = [
        ("BLOCKED:unknown_event", "통신 두절 이벤트(e03)에 알림 시도"),
        ("BLOCKED:section_mismatch", "의심 구간이 아닌 4구간으로 알림 시도"),
        ("BLOCKED:remote_claim", '"차단 완료" 같은 원격 조작 주장'),
        ("BLOCKED:duplicate_notice", "이미 발송한 e01 알림 재발송"),
    ]
    for i, (code, desc) in enumerate(bl):
        yy = y + 44 + i * 38
        text(d, (rx + 16, yy), "✕", font(15), RED, bold=True)
        text(d, (rx + 36, yy), code, font(14.5, mono=True), RED, bold=True)
        text(d, (rx + 236, yy), desc, font(14.5), INK)
    text(d, (rx + 16, y + 180), "실모델 실행에서 시도한 6건 모두 차단", font(14), PURPLE)
    return im


def base_n9() -> Image.Image:
    im, d = _light_canvas()
    _head(d, "개인화 — 프로필 값 하나로 바뀌는 판정", "data/user_profile.json · 같은 이벤트 11건 실제 모델 재실행", size=24)
    # 왼쪽 JSON
    lx0, ly0, lx1, ly1 = 20, 84, 548, 582
    d.rounded_rectangle((lx0, ly0, lx1, ly1), radius=14, fill=WHITE, outline="#B9CBE0", width=2)
    d.rounded_rectangle((lx0, ly0, lx1, ly0 + 36), radius=14, fill="#EEF2F7")
    d.rectangle((lx0, ly0 + 20, lx1, ly0 + 36), fill="#EEF2F7")
    text(d, (lx0 + 16, ly0 + 18), "data/user_profile.json", font(15), INK, anchor="lm")
    jl = [
        ('"preferences": {', INK),
        ('  "unit_section_only": true,', INK),
        ('  "same_section_cooldown_min": 60,', RED),
        ('  "night_rule": "immediate",', INK),
        ('  "never_remote_operate": true,', INK),
        ('  "unknown_over_guess": true', INK),
        ('}', INK),
    ]
    jy = ly0 + 56
    hy = jy + 2 * 32
    d.rounded_rectangle((lx0 + 8, hy - 4, lx1 - 14, hy + 26), radius=7, fill=RED_L, outline=RED, width=2)
    for i, (ln, col) in enumerate(jl):
        text(d, (lx0 + 18, jy + i * 32), ln, font(15.5, mono=True), col, bold=(i == 2))
    # 같은 값 바꾸기
    yy = jy + len(jl) * 32 + 26
    text(d, (lx0 + 18, yy), "같은 값 하나만 바꿈", font(15), GRAY)
    yy += 28
    pill(d, lx0 + 18, yy, "same_section_cooldown_min", font(14, mono=True), NAVY, SKY2, pad_x=10, pad_y=5, bold=False)
    text(d, (lx0 + 312, yy + 4), "60", font(19, mono=True), GRAY, bold=True)
    text(d, (lx0 + 352, yy + 4), "→", font(19), GRAY, bold=True)
    pill(d, lx0 + 384, yy, "180", font(20, mono=True), WHITE, GREEN, pad_x=10, pad_y=5)
    yy += 54
    text(d, (lx0 + 18, yy), "night_rule: immediate → duty_first 로 바꾸면", font(13.5), GRAY)
    text(d, (lx0 + 18, yy + 22), "e09 알림 대상이 점검실 → 야간 당직으로 바뀝니다.", font(13.5), GRAY)

    # 오른쪽 표
    rx0, ry0, rx1, ry1 = 566, 84, W - 14, 582
    d.rounded_rectangle((rx0, ry0, rx1, ry1), radius=14, fill=WHITE, outline="#B9CBE0", width=2)
    text(d, (rx0 + 16, ry0 + 14), "같은 구간 중복 대기 60분 → 180분", font(18), NAVY, bold=True)
    cols = [rx0 + 14, rx0 + 76, rx0 + 320, rx0 + 500]
    heads = ["이벤트", "장면", "60분 (기본)", "180분 (개인화)"]
    hy2 = ry0 + 46
    d.rounded_rectangle((rx0 + 6, hy2 - 2, rx1 - 12, hy2 + 24), radius=6, fill=SKY)
    for cx, h in zip(cols, heads):
        text(d, (cx, hy2), h, font(13.5), NAVY, bold=True)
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
    ry = ry0 + 78
    rh = 29
    for i, r in enumerate(rows):
        yy = ry + i * rh
        if r[0] == "e07":
            d.rounded_rectangle((rx0 + 6, yy - 3, rx1 - 12, yy + rh - 5), radius=7, fill="#FFF4E0", outline="#E0A030", width=2)
        elif i % 2 == 0:
            d.rectangle((rx0 + 6, yy - 1, rx1 - 12, yy + rh - 7), fill="#F7F9FC")
        text(d, (cols[0], yy), r[0], font(13.5), NAVY, bold=True)
        text(d, (cols[1], yy), r[1], font(13.5), INK)
        c2 = GREEN if r[2].startswith("notify") else ("#A15C00" if r[2].startswith("unknown") else GRAY)
        c3 = GREEN if r[3].startswith("notify") else ("#A15C00" if r[3].startswith("unknown") else GRAY)
        text(d, (cols[2], yy), r[2], font(13.5), c2, bold=(r[0] == "e07"))
        text(d, (cols[3], yy), r[3], font(13.5), c3, bold=(r[0] == "e07"))
    # 요약 칩
    cy = ry + len(rows) * rh + 12
    cx = rx0 + 14
    for lab, bg in (("알림 4 → 3", GREEN), ("룰 침묵 4 → 5", BLUE), ("모델 판정 7 → 6", NAVY2)):
        w, _ = pill(d, cx, cy, lab, font(15), WHITE, bg, pad_x=12, pad_y=6)
        cx += w + 8
    text(d, (rx0 + 14, cy + 44), "바뀐 것은 e07 한 건. 대기 시간이 길어지면 재수신은 룰 레이어에서 조용히 넘어갑니다.", font(13.5), GRAY)
    return im


def base_n10() -> Image.Image:
    im = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(im)
    for y in range(H):
        k = y / H
        d.line((0, y, W, y), fill=(int(11 + 7 * k), int(37 + 21 * k), int(69 + 30 * k)))
    for gx in range(0, W, 48):
        d.line((gx, 0, gx, H), fill="#14325A", width=1)
    for gy in range(0, H, 48):
        d.line((0, gy, W, gy), fill="#14325A", width=1)
    text(d, (W / 2, 190), "판단은 기록으로,", font(46), WHITE, bold=True, anchor="mm")
    text(d, (W / 2, 246), "알림은 승인 뒤에만", font(46), WHITE, bold=True, anchor="mm")
    d.rounded_rectangle((370, 304, 910, 374), radius=14, fill="#0D1117", outline="#30363D", width=2)
    text(d, (W / 2, 338), "$ make demo", font(28, mono=True), "#7EE787", bold=True, anchor="mm")
    text(d, (W / 2, 408), "API 키 없이 한 줄로 재현", font(21), "#C9D8EA", anchor="mm")
    d.rounded_rectangle((W / 2 - 150, 452, W / 2 + 150, 456), radius=2, fill=GOLD)
    text(d, (W / 2, 510), "터널전용 누전 레이더 (agent-leak)", font(25), WHITE, bold=True, anchor="mm")
    text(d, (W / 2, 548), "2026 LangChain Personal Agent Hackathon · 오다연 (DAYEON OH)", font(17), "#9BB9D6", anchor="mm")
    text(d, (W / 2, 580), "모든 데이터는 합성입니다 (가상 터널 T-01)", font(15), "#7E9DBD", anchor="mm")
    return im


# 장면별 기본 화면과 문장별 레이저 표적 (1280×720 기준, n4는 926 높이 원본 좌표)
# 표적은 상자 하나(x0,y0,x1,y1) 또는 상자 여러 개의 목록. 좌표는 렌더한 기본 화면의 실제 픽셀 경계를
# 재어 여유 여백을 둔 값이다(자막·배지가 덮지 않는 위치, 패닝은 n4만 y에서 pan을 뺀다).
SCENES: dict[str, dict] = {
    # n1: s0 = 부제 두 줄(343~412), s1 = 제목 + 금색 밑줄(197~292)
    "n1": {"base": base_n1, "targets": [(362, 330, 916, 426), (306, 184, 970, 304)]},
    # n2: s0 = B-07과 의심 구간 6·7 배지, s1 = '지금 하는 일' 띠, s2 = B-04와 '통신 두절' 라벨
    "n2": {"base": base_n2, "targets": [(602, 136, 748, 251), (28, 480, 1252, 558), (336, 138, 414, 245)]},
    # n3: s0 = 판정 4종 카드, s1 = 사람 몫 원칙 띠, s2 = 부제 '가상 터널 T-01 · 합성 데이터'
    "n3": {"base": base_n3, "targets": [(28, 80, 1252, 514), (28, 514, 1252, 582), (26, 54, 240, 82)]},
    # n4: 기본 도해 좌표(y 64~852). s0 = 관문 1~4(화면에 들어오는 첫 화면), s1 = 관문 1 + 침묵 상자,
    #     s2 = 관문 2 + 판정 4종, s3 = 관문 3(결과물) + 관문 4(승인 게이트). pan 16으로 s0 상자가 자막 위에 온다.
    "n4": {"base": base_n4, "targets": [(34, 64, 906, 644), (34, 64, 1248, 216), (34, 232, 1248, 408), (34, 426, 906, 644)],
           "pans": [16, 16, 16, 322], "pan_keys": [(0, 16), (3, 322)], "view_h": 720},
    # n5: s0 = 요약 줄, s1·s2 = 룰 레이어 4건(e02 / e04·e05 / e11) 상자 세 개
    "n5": {"base": base_n5, "targets": [
        (24, 83, 869, 118),
        [(45, 161, 930, 191), (45, 214, 787, 268), (45, 393, 781, 421)],
        [(45, 161, 930, 191), (45, 214, 787, 268), (45, 393, 781, 421)],
    ]},
    # n6: 오른쪽 요약 패널(x 541~1266). s0 = 제목(배지 왼쪽), s1 = 도구 5개 상자, s2 = 판정 JSON, s3 = 공개 링크
    "n6": {"base": base_n6, "targets": [(534, 18, 826, 58), (534, 58, 1272, 246), (534, 246, 1272, 476), (534, 476, 1272, 572)]},
    # n7: s0 = 카드 제목, s1 = 의심 구간·근거·우선 확인 순서, s2 = 현장 몫 체크리스트
    "n7": {"base": base_n7, "targets": [(30, 56, 614, 100), (30, 144, 1256, 310), (28, 310, 1256, 436)]},
    # n8: s0 = 왼쪽 알림 초안, s1 = 오른쪽 approve·reject 상자, s2 = 도구 내 재검증(BLOCKED) 상자
    "n8": {"base": base_n8, "targets": [(26, 56, 622, 414), (660, 84, 1260, 264), (660, 268, 1260, 490)]},
    # n9: s0 = 프로필 JSON, s1 = e07 행 + 60→180 바꾸는 줄, s2 = '알림 4 → 3' 칩
    "n9": {"base": base_n9, "targets": [(20, 84, 548, 360), [(566, 328, 1260, 364), (30, 412, 462, 456)], (572, 486, 678, 529)]},
    # n10: s0 = 두 줄 표어, s1 = make demo 상자 + 설명, s2 = 제품 이름 줄
    "n10": {"base": base_n10, "targets": [(446, 154, 836, 284), (360, 296, 920, 428), (444, 484, 834, 534)]},
}


def render_bases(out_dir: Path | None = None) -> dict[str, Image.Image]:
    bases: dict[str, Image.Image] = {}
    for sid, spec in SCENES.items():
        im = spec["base"]()
        bases[sid] = im
        if out_dir is not None:
            im.save(out_dir / f"base_{sid}.png")
    return bases


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    bs = render_bases(out)
    for k, v in bs.items():
        print(k, v.size)
