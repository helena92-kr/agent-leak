#!/usr/bin/env python3
"""설명서 4쪽(시스템 구성)과 2쪽(도입 전후)에 넣는 SVG 벡터 도해를 만든다.

결과: docs/figures/architecture.svg · docs/figures/before-after.svg
MuPDF(PyMuPDF)가 SVG를 그대로 벡터 PDF로 변환하므로 PDF 안에서도 글자가 선명하다.

사용: python3 scripts/build_kit/make_diagrams.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from ui import FONT_PATH, MONO_PATH  # noqa: E402

OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

_cache: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}


def measure(s: str, size: int, mono: bool = False) -> float:
    key = (size, mono)
    if key not in _cache:
        _cache[key] = ImageFont.truetype(MONO_PATH if mono else FONT_PATH, size)
    return _cache[key].getlength(s)


def t(x: float, y: float, s: str, size: int, fill: str, bold: bool = False, anchor: str = "start", mono: bool = False) -> str:
    fam = "Noto Sans Mono CJK KR" if mono else "Noto Sans CJK KR"
    stroke = ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}"{stroke}>{escape(s)}</text>')


def rect(x: float, y: float, w: float, h: float, fill: str, stroke: str = "none", sw: float = 0, rx: float = 0) -> str:
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'


def chip(x: float, y: float, label: str, size: int, fg: str, bg: str, stroke: str = "none", pad: float = 14, h: float = 30, mono: bool = False, bold: bool = False) -> tuple[str, float]:
    w = measure(label, size, mono) + pad * 2
    out = rect(x, y, w, h, bg, stroke, 1.5, h / 2)
    out += t(x + w / 2, y + h / 2 + size * 0.36, label, size, fg, bold=bold, anchor="middle", mono=mono)
    return out, w


def arrow_down(cx: float, y0: float, y1: float, color: str) -> str:
    return (f'<line x1="{cx}" y1="{y0}" x2="{cx}" y2="{y1 - 12}" stroke="{color}" stroke-width="4"/>'
            f'<polygon points="{cx - 10},{y1 - 14} {cx + 10},{y1 - 14} {cx},{y1}" fill="{color}"/>')


NAVY = "#0B2545"
BLUE = "#1A56A0"
SKY = "#E8F1FA"
SKY2 = "#D6E6F7"
TEAL = "#0E7C86"
TEAL_L = "#E0F2F3"
AMBER = "#A15C00"
AMBER_L = "#FFF1D6"
PURPLE = "#5B3BB5"
PURPLE_L = "#EDE8F9"
GREEN = "#1B7F4B"
GREEN_L = "#E3F3EA"
RED = "#C62828"
RED_L = "#FDECEC"
GRAY = "#5B6672"
GRAY_L = "#ECEFF3"
LINE = "#C9D4E0"
INK = "#15202B"


def architecture() -> str:
    W, H = 1280, 880
    s: list[str] = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Noto Sans CJK KR">']
    s.append(rect(0, 0, W, H, "#F8FAFD", rx=18))
    main_x, main_w = 34, 872
    cx = main_x + main_w / 2
    right_x, right_w = 928, 320

    def gate(y: float, h: float, color: str, fill: str, num: str, title: str, sub: str = "") -> None:
        s.append(rect(main_x, y, main_w, h, fill, color, 2.6, 16))
        s.append(f'<circle cx="{main_x + 34}" cy="{y + 36}" r="20" fill="{color}"/>')
        s.append(t(main_x + 34, y + 44, num, 22, "#FFFFFF", bold=True, anchor="middle"))
        s.append(t(main_x + 68, y + 44, title, 23, color, bold=True))
        if sub:
            s.append(t(main_x + 68, y + 70, sub, 16, GRAY))

    # ① 룰 레이어
    y1, h1 = 18, 148
    gate(y1, h1, BLUE, "#EAF3FE", "1", "룰 레이어 · agent_leak/rules.py", "확정 사실 4종은 여기서 끝 — 모델 호출 0회, 외부 행동 0건")
    chips = [("형식 오류·중복 이벤트 ID → e11", 0, 0), ("정기 시험 모드 → e05", 1, 0),
             ("종결 구간 지연 수신 → e04", 0, 1), ("같은 구간 중복 대기 → e02", 1, 1)]
    for lab, ci, ri in chips:
        cw = (main_w - 68 - 14) / 2 - 10
        cxp = main_x + 68 + ci * (cw + 14)
        cyp = y1 + 86 + ri * 30
        s.append(rect(cxp, cyp, cw, 26, "#FFFFFF", "#9BBCE0", 1.4, 13))
        s.append(t(cxp + 14, cyp + 18.5, lab, 16, INK))

    # ② Deep Agents
    y2, h2 = 186, 176
    gate(y2, h2, BLUE, "#E3EEFA", "2", "Deep Agents · agent_leak/agent.py", "생성: deepagents.create_deep_agent  ·  모델: google_genai:gemini-3.1-flash-lite")
    s.append(t(main_x + 68, y2 + 94, "읽기 도구 5개 (첫 턴에 한꺼번에 호출)", 15, GRAY, bold=True))
    tools = ["read_events", "read_section_map", "read_maintenance_history", "read_safety_procedure", "read_profile"]
    tx = main_x + 68
    ty = y2 + 102
    for tool in tools:
        w = measure(tool, 14, mono=True) + 22
        if tx + w > main_x + 600:
            tx = main_x + 68
            ty += 30
        s.append(rect(tx, ty, w, 24, "#FFFFFF", "#7DA3CC", 1.2, 7))
        s.append(t(tx + w / 2, ty + 16.5, tool, 14, NAVY, anchor="middle", mono=True))
        tx += w + 7
    # 판정 JSON box
    jx, jy, jw, jh = main_x + 624, y2 + 84, main_w - 624 - 14, 78
    s.append(rect(jx, jy, jw, jh, "#FFFFFF", BLUE, 1.8, 10))
    s.append(t(jx + 14, jy + 24, "판정 JSON 1개", 17, BLUE, bold=True))
    s.append(t(jx + 14, jy + 46, "notify | field_task", 15, INK, mono=True))
    s.append(t(jx + 14, jy + 66, "unknown | silent", 15, INK, mono=True))

    # ③ 결과물
    y3, h3 = 380, 88
    gate(y3, h3, TEAL, TEAL_L, "3", "결과물 · agent_leak/render.py", "outputs/조치카드.md (1순위 구간·근거 원문·우선 확인 순서·현장 몫)  ·  outputs/점검실_알림.md")

    # ④ 승인 게이트
    y4, h4 = 486, 112
    gate(y4, h4, AMBER, AMBER_L, "4", "승인 게이트 · interrupt_on + MemorySaver", "도구 호출에서 멈춤 → 담당자 결정 뒤에만 이어감 (Command(resume=…))")
    svg1, w1 = chip(main_x + 68, y4 + 80, "approve → 1건 실행", 15.5, "#FFFFFF", GREEN, pad=13, h=26, bold=True)
    s.append(svg1)
    svg2, _ = chip(main_x + 68 + w1 + 12, y4 + 80, "reject → 0건 + outputs/보류.jsonl", 15.5, "#FFFFFF", "#8A3B3B", pad=13, h=26, bold=True)
    s.append(svg2)

    # ⑤ 도구 내 재검증
    y5, h5 = 616, 86
    gate(y5, h5, PURPLE, PURPLE_L, "5", "도구 내 재검증 · agent_leak/tools.py", "이벤트·구간 실재, 중복 발송, '조작 완료' 주장 차단 → BLOCKED (실모델 실행 6건 모두 차단)")

    # ⑥ 기록
    y6, h6 = 720, 86
    gate(y6, h6, GREEN, GREEN_L, "6", "기록 · runs/*.json + LangSmith trace (공개 링크 15개)", "입력 · 도구 호출 · 판정 · 승인 결과 · 토큰 사용량")

    # 세로 화살표
    for ya, yb in ((y1 + h1, y2), (y2 + h2, y3), (y3 + h3, y4), (y4 + h4, y5), (y5 + h5, y6)):
        s.append(arrow_down(cx, ya + 2, yb - 2, "#7C93AE"))

    # 오른쪽: 입력·침묵·분기
    s.append(rect(right_x, 18, right_w, 58, NAVY, rx=14))
    s.append(t(right_x + 18, 43, "입력 · 점검함 신호 11건 (합성)", 17, "#FFFFFF", bold=True))
    s.append(t(right_x + 18, 65, "data/incoming_events.jsonl", 14, "#C9D8EA", mono=True))
    s.append(f'<path d="M {right_x - 22} 47 L {right_x} 47" stroke="{NAVY}" stroke-width="4" fill="none"/>')
    s.append(f'<polygon points="{right_x - 6},41 {right_x + 4},47 {right_x - 6},53" fill="{NAVY}"/>')

    # 침묵 박스
    s.append(rect(right_x, 86, right_w, 80, GRAY_L, "#9AA6B5", 1.8, 12))
    s.append(t(right_x + 16, 114, "침묵 silent · 모델 호출 0회", 18, NAVY, bold=True))
    s.append(t(right_x + 16, 140, "e02 · e04 · e05 · e11 (4건)", 15, GRAY))
    s.append(f'<path d="M {main_x + main_w} 108 L {right_x - 4} 108" stroke="#9AA6B5" stroke-width="3" stroke-dasharray="7 5" fill="none"/>')
    s.append(f'<polygon points="{right_x - 12},102 {right_x - 1},108 {right_x - 12},114" fill="#9AA6B5"/>')

    # 판정 분기 박스
    s.append(rect(right_x, 196, right_w, 150, "#FFFFFF", "#9BBCE0", 1.8, 12))
    s.append(t(right_x + 16, 224, "판정 4종", 18, BLUE, bold=True))
    for i, (lab, desc, col) in enumerate((
        ("notify", "결과물 2종 → 승인 게이트", GREEN),
        ("field_task", "create_work_order 게이트", TEAL),
        ("unknown", "통신 두절 → \"확인 불가\"", AMBER),
        ("silent", "사유만 기록 (e08, e10)", GRAY),
    )):
        yy = 248 + i * 24
        s.append(f'<circle cx="{right_x + 22}" cy="{yy - 5}" r="4.5" fill="{col}"/>')
        s.append(t(right_x + 34, yy, lab, 15, col, bold=True, mono=True))
        s.append(t(right_x + 118, yy, desc, 14.5, INK))
    s.append(f'<path d="M {main_x + main_w} 218 L {right_x - 4} 218" stroke="#7DA3CC" stroke-width="3" fill="none"/>')
    s.append(f'<polygon points="{right_x - 12},212 {right_x - 1},218 {right_x - 12},224" fill="#7DA3CC"/>')

    # 사람 몫 박스
    s.append(rect(right_x, 486, right_w, 112, RED_L, RED, 2.0, 12))
    s.append(t(right_x + 16, 518, "원격 조작 도구 없음", 18, RED, bold=True))
    s.append(t(right_x + 16, 544, "현장 몫: 전원 차단 · 무전압 확인 ·", 14.5, INK))
    s.append(t(right_x + 16, 566, "개폐기 수동 조작 (자격을 갖춘 담당자)", 14.5, INK))

    # 기록 강조 박스
    s.append(rect(right_x, 720, right_w, 86, "#E3F3EA", GREEN, 1.8, 12))
    s.append(t(right_x + 16, 750, "모든 판단을 추적 가능", 17, GREEN, bold=True))
    s.append(t(right_x + 16, 774, "smith.langchain.com 공개 링크 15개", 13.5, INK))

    # 아래 안내
    s.append(t(W / 2, 850, "모든 데이터는 합성(가상 터널 T-01 · 점검함 B-01~B-12 · 단위 구간 1~11)이며 실제 현장 자료가 아닙니다.", 13.5, GRAY, anchor="middle"))
    s.append("</svg>")
    return "\n".join(s)


def before_after() -> str:
    W, H = 1280, 420
    s: list[str] = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Noto Sans CJK KR">']
    s.append(rect(0, 0, W, H, "#F8FAFD", rx=18))
    lx, rx_ = 30, 660
    colw = 590
    # 머리
    s.append(rect(lx, 22, colw, 46, "#8A94A3", rx=12))
    s.append(t(lx + 22, 53, "사용 전 — 신호를 받은 담당자가 직접 정리", 21, "#FFFFFF", bold=True))
    s.append(rect(rx_, 22, colw, 46, BLUE, rx=12))
    s.append(t(rx_ + 22, 53, "사용 후 — 신호 한 건이 결과물 두 개로", 21, "#FFFFFF", bold=True))

    pairs = [
        ("구간맵·정비 이력·절차서를 눈으로 확인",
         "1순위 의심 구간(6구간)과 근거 원문이 적힌 조치 카드를 받음"),
        ("같은 점검함의 반복 신호도 매번 확인",
         "중복 대기 시간 안의 재수신은 모델 호출 없이 침묵 처리"),
        ("통신 두절을 짐작으로 넘기거나 방치",
         "추정하지 않고 unknown(\"확인 불가\")으로 기록"),
        ("점검실에 보낼 문장을 직접 작성",
         "알림 초안을 만들어 두고 발송은 담당자 승인 뒤에만"),
    ]
    for i, (a, b) in enumerate(pairs):
        y = 84 + i * 78
        s.append(rect(lx, y, colw, 66, "#FFFFFF", LINE, 1.6, 12))
        s.append(f'<circle cx="{lx + 30}" cy="{y + 33}" r="14" fill="#B7C1CE"/>')
        s.append(t(lx + 30, y + 39, str(i + 1), 16, "#FFFFFF", bold=True, anchor="middle"))
        s.append(t(lx + 56, y + 41, a, 19, "#3E4A59"))
        s.append(rect(rx_, y, colw, 66, "#FFFFFF", "#9BBCE0", 1.8, 12))
        s.append(f'<circle cx="{rx_ + 30}" cy="{y + 33}" r="14" fill="{GREEN}"/>')
        s.append(t(rx_ + 30, y + 39, str(i + 1), 16, "#FFFFFF", bold=True, anchor="middle"))
        s.append(t(rx_ + 56, y + 41, b, 19, NAVY, bold=True))
    # 가운데 화살표
    for i in range(4):
        y = 84 + i * 78 + 33
        s.append(f'<polygon points="{lx + colw + 8},{y - 10} {lx + colw + 30},{y} {lx + colw + 8},{y + 10}" fill="{BLUE}"/>')
    s.append("</svg>")
    return "\n".join(s)


def main() -> None:
    (OUT / "architecture.svg").write_text(architecture(), encoding="utf-8")
    (OUT / "before-after.svg").write_text(before_after(), encoding="utf-8")
    print("figures ->", OUT)
    for p in sorted(OUT.glob("*.svg")):
        print(" ", p.name, p.stat().st_size)


if __name__ == "__main__":
    main()
