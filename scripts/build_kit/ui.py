"""공용 그리기 도구 — 설명서 스크린샷과 데모 영상 화면을 Pillow로 그린다.

글꼴은 이 환경에 있는 Noto Sans CJK KR(본문)과 Noto Sans Mono CJK KR(코드)을 쓴다.
굵은 글씨는 같은 색 외곽선(stroke)을 겹쳐 그려 표현한다(별도 Bold 글꼴이 없음).
"""
from __future__ import annotations

from functools import lru_cache
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont

FONT_PATH = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
MONO_PATH = "/usr/share/fonts/pickle-hwp/NotoSansMonoCJKkr-Regular.ttf"

# 색
NAVY = "#0B2545"
NAVY2 = "#123A63"
BLUE = "#1A56A0"
SKY = "#E8F1FA"
SKY2 = "#D6E6F7"
TEAL = "#0E7C86"
TEAL_L = "#E0F2F3"
AMBER = "#A15C00"
AMBER_L = "#FFF1D6"
GOLD = "#FFD54F"
RED = "#D32F2F"
RED_L = "#FDECEC"
GREEN = "#1B7F4B"
GREEN_L = "#E3F3EA"
PURPLE = "#5B3BB5"
PURPLE_L = "#EDE8F9"
GRAY = "#5B6672"
LIGHT = "#F4F6F9"
LINE = "#CBD5E1"
WHITE = "#FFFFFF"
INK = "#15202B"
TERM_BG = "#0D1117"
TERM_BAR = "#161B22"
TERM_LINE = "#21262D"


@lru_cache(maxsize=256)
def font(size: int, mono: bool = False, weight: int = 0) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(MONO_PATH if mono else FONT_PATH, int(size))


def tw(draw: ImageDraw.ImageDraw, s: str, f: ImageFont.FreeTypeFont) -> float:
    return draw.textlength(s, font=f)


def text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    s: str,
    f: ImageFont.FreeTypeFont,
    fill: str,
    bold: bool = False,
    anchor: str = "la",
    stroke: int | None = None,
) -> None:
    if not s:
        return
    if bold:
        w = stroke if stroke is not None else max(1, round(f.size / 24))
        draw.text(xy, s, font=f, fill=fill, anchor=anchor, stroke_width=w, stroke_fill=fill)
    else:
        draw.text(xy, s, font=f, fill=fill, anchor=anchor)


def wrap(draw: ImageDraw.ImageDraw, s: str, f: ImageFont.FreeTypeFont, maxw: float) -> list[str]:
    """공백 기준으로 줄바꿈하고, 한 토큰이 너무 길면 글자 단위로 나눈다."""
    if not s:
        return [""]
    lines: list[str] = []
    for para in s.split("\n"):
        if para == "":
            lines.append("")
            continue
        words = para.split(" ")
        cur = ""
        for w in words:
            trial = (cur + " " + w).strip() if cur else w
            if tw(draw, trial, f) <= maxw:
                cur = trial
                continue
            if cur:
                lines.append(cur)
                cur = ""
            if tw(draw, w, f) <= maxw:
                cur = w
            else:
                piece = ""
                for ch in w:
                    if tw(draw, piece + ch, f) <= maxw:
                        piece += ch
                    else:
                        if piece:
                            lines.append(piece)
                        piece = ch
                cur = piece
        lines.append(cur)
    return lines


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    s: str,
    f: ImageFont.FreeTypeFont,
    fill: str,
    maxw: float,
    line_h: float,
    bold: bool = False,
    anchor: str = "la",
) -> float:
    """줄바꿈해 그리고 다음 y를 돌려준다."""
    for ln in wrap(draw, s, f, maxw):
        text(draw, (x, y), ln, f, fill, bold=bold, anchor=anchor)
        y += line_h
    return y


def pill(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    label: str,
    f: ImageFont.FreeTypeFont,
    fg: str,
    bg: str,
    pad_x: float = 12,
    pad_y: float = 6,
    outline: str | None = None,
    bold: bool = True,
    anchor_right: bool = False,
) -> tuple[float, float]:
    w = tw(draw, label, f) + pad_x * 2
    h = f.size + pad_y * 2 + 2
    if anchor_right:
        x = x - w
    draw.rounded_rectangle((x, y, x + w, y + h), radius=h / 2, fill=bg, outline=outline, width=2 if outline else 1)
    text(draw, (x + w / 2, y + h / 2 - 1), label, f, fg, bold=bold, anchor="mm")
    return w, h


def chip_row(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    labels: Iterable[str],
    f: ImageFont.FreeTypeFont,
    fg: str,
    bg: str,
    gap: float = 8,
    pad_x: float = 10,
    pad_y: float = 5,
) -> float:
    cx = x
    for lab in labels:
        w, _ = pill(draw, cx, y, lab, f, fg, bg, pad_x=pad_x, pad_y=pad_y, bold=False)
        cx += w + gap
    return cx


def window(
    im: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: tuple[float, float, float, float],
    title: str,
    dark: bool = False,
    radius: float = 16,
    title_size: int = 20,
    subtitle: str = "",
) -> tuple[float, float]:
    """앱 창 테두리와 제목 줄을 그리고 내용 영역의 왼쪽 위 좌표를 돌려준다."""
    x0, y0, x1, y1 = box
    bar_h = title_size * 2.2
    bar = TERM_BAR if dark else "#EEF2F7"
    body = TERM_BG if dark else WHITE
    border = "#30363D" if dark else LINE
    draw.rounded_rectangle(box, radius=radius, fill=body, outline=border, width=2)
    draw.rounded_rectangle((x0, y0, x1, y0 + bar_h), radius=radius, fill=bar)
    draw.rectangle((x0, y0 + bar_h - radius, x1, y0 + bar_h), fill=bar)
    draw.line((x0, y0 + bar_h, x1, y0 + bar_h), fill=border, width=2)
    for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        cx = x0 + 24 + i * 24
        draw.ellipse((cx - 7, y0 + bar_h / 2 - 7, cx + 7, y0 + bar_h / 2 + 7), fill=c)
    ft = font(title_size)
    text(draw, (x0 + 24 + 3 * 24 + 12, y0 + bar_h / 2 - 1), title, ft, "#C9D1D9" if dark else INK, anchor="lm")
    if subtitle:
        text(draw, (x1 - 22, y0 + bar_h / 2 - 1), subtitle, font(int(title_size * 0.86)), "#8B949E" if dark else GRAY, anchor="rm")
    return x0 + 30, y0 + bar_h + 24


def laser_box(
    im: Image.Image,
    box: tuple[float, float, float, float],
    t: float = 0.0,
    label: str = "",
    scale: float = 1.0,
    alpha: float = 1.0,
) -> None:
    """빨간 레이저 박스(외곽선 + 흐르는 점). t는 초 단위 애니메이션 시각."""
    import math

    x0, y0, x1, y1 = box
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    pulse = 0.86 + 0.14 * math.sin(t * 5.2)
    a = int(255 * alpha * pulse)
    # 바깥 번짐
    for w, aa in ((10, 40), (6, 80)):
        od.rounded_rectangle((x0, y0, x1, y1), radius=10 * scale, outline=(255, 45, 45, int(aa * alpha)), width=w)
    od.rounded_rectangle((x0, y0, x1, y1), radius=10 * scale, outline=(235, 40, 40, a), width=max(3, int(3 * scale)))
    # 점이 테두리를 따라 돈다
    per = 2 * ((x1 - x0) + (y1 - y0))
    if per > 0:
        p = (t * 220 * scale) % per
        w, h = x1 - x0, y1 - y0
        if p < w:
            px, py = x0 + p, y0
        elif p < w + h:
            px, py = x1, y0 + (p - w)
        elif p < 2 * w + h:
            px, py = x1 - (p - w - h), y1
        else:
            px, py = x0, y1 - (p - 2 * w - h)
        r = 7 * scale
        od.ellipse((px - r - 3, py - r - 3, px + r + 3, py + r + 3), fill=(255, 255, 255, int(230 * alpha)))
        od.ellipse((px - r, py - r, px + r, py + r), fill=(235, 40, 40, int(255 * alpha)))
    if im.mode == "RGBA":
        im.alpha_composite(overlay)
    else:
        im.paste(overlay, (0, 0), overlay)
    if label:
        d = ImageDraw.Draw(im)
        f = font(max(14, int(20 * scale)))
        lw = tw(d, label, f) + 16
        lx, ly = x0 + 4, y0 - f.size - 14
        if ly < 4:
            ly = y1 + 6
        d.rounded_rectangle((lx, ly, lx + lw, ly + f.size + 10), radius=8, fill=RED)
        text(d, (lx + lw / 2, ly + (f.size + 10) / 2 - 1), label, f, WHITE, bold=True, anchor="mm")
    return None


def badge(
    draw: ImageDraw.ImageDraw,
    im_w: float,
    y: float,
    label: str,
    fg: str = "#1F2937",
    bg: str = GOLD,
    size: int = 20,
    right: float = 24,
) -> None:
    f = font(size)
    w = tw(draw, label, f) + 28
    x0 = im_w - right - w
    draw.rounded_rectangle((x0, y, x0 + w, y + size + 18), radius=(size + 18) / 2, fill=bg, outline="#C79A1E", width=2)
    text(draw, (x0 + w / 2, y + (size + 18) / 2 - 1), label, f, fg, bold=True, anchor="mm")


def shadow_panel(
    im: Image.Image,
    box: tuple[float, float, float, float],
    radius: float = 18,
    fill: str = WHITE,
    outline: str = LINE,
) -> None:
    x0, y0, x1, y1 = box
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle((x0 + 4, y0 + 6, x1 + 4, y1 + 6), radius=radius, fill=(15, 35, 60, 28))
    sd.rounded_rectangle((x0 + 2, y0 + 3, x1 + 2, y1 + 3), radius=radius, fill=(15, 35, 60, 18))
    if im.mode == "RGBA":
        im.alpha_composite(sh)
    else:
        im.paste(sh, (0, 0), sh)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=2)
