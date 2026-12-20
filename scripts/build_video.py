#!/usr/bin/env python3
"""데모 영상(docs/demo.mp4)을 만든다.

1) scripts/demo_video/narration.json 의 문장마다 speech(한국어 TTS)로 음성을 만든다(--tts).
2) 문장별 음성 길이로 타임라인을 짜고, 1280×720 화면(video_scenes.py)에
   자막(내레이션 문장 그대로), 빨간 레이저 박스, 오른쪽 위 배지, 패닝을 얹어 5fps로 합성한다.
3) 2-pass H.264로 1152×648(2MB 이내)로 인코딩하고 음성을 얹는다.
4) 길이·용량·무음 구간을 검사하고, 프레임 시트와 docs/영상_대본.md를 쓴다.

사용:
  python3 scripts/build_video.py --tts [--only n1,n2]
  python3 scripts/build_video.py --build
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "build_kit"))

import ui  # noqa: E402
import video_scenes as VS  # noqa: E402
from ui import RED, WHITE, font, tw, wrap  # noqa: E402

NARR = ROOT / "scripts" / "demo_video" / "narration.json"
OUT_MP4 = ROOT / "docs" / "demo.mp4"
SHEET = ROOT / "docs" / "shots" / "demo-frames.jpg"
SCRIPT_MD = ROOT / "docs" / "영상_대본.md"
BUILD = Path(os.environ.get("LEAK_VIDEO_BUILD", "/workspace/.tmp/leak-video"))
TTS = BUILD / "tts"
BUILD.mkdir(parents=True, exist_ok=True)
TTS.mkdir(parents=True, exist_ok=True)

SR = 24000
FPS = 5
W, H = 1280, 720
OUT_W, OUT_H = 1152, 648
LIMIT = 1_940_000  # 바이트 (2MB 이내)
MAX_DUR = 164.0
MIN_DUR = 150.0


def load_narration() -> dict:
    return json.loads(NARR.read_text(encoding="utf-8"))


def flat_sentences(n: dict) -> list[dict]:
    out = []
    for sc in n["scenes"]:
        for si, s in enumerate(sc["sentences"]):
            if isinstance(s, str):
                out.append({"sid": sc["id"], "si": si, "text": s, "optional": False})
            else:
                out.append({"sid": sc["id"], "si": si, "text": s["text"], "optional": bool(s.get("optional"))})
    return out


def tts_path(sid: str, si: int) -> Path:
    return TTS / f"{sid}_{si}.mp3"


def cmd_tts(only: set[str] | None = None) -> None:
    n = load_narration()
    voice = n.get("voice", "ko-kr-storyteller-9")
    todo = [s for s in flat_sentences(n) if not only or s["sid"] in only]
    done = 0
    for s in todo:
        p = tts_path(s["sid"], s["si"])
        if p.exists() and p.stat().st_size > 2000:
            continue
        tmp = p.with_suffix(".part.mp3")
        r = subprocess.run(["speech", s["text"], "--voice", voice, "--out", str(tmp)],
                           capture_output=True, text=True, timeout=170)
        if r.returncode != 0 or not tmp.exists():
            print("TTS 실패:", s["sid"], s["si"], r.stderr[-300:])
            continue
        tmp.replace(p)
        done += 1
        print(f"  {s['sid']}_{s['si']} {p.stat().st_size}B  {s['text'][:34]}…")
    print(f"TTS 완료: 새로 {done}건, 전체 {len(list(TTS.glob('*.mp3')))}개")


def decode_trim(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if a.size == 0:
        return np.zeros(0, dtype=np.int16)
    env = np.abs(a)
    idx = np.where(env > 260)[0]
    if idx.size == 0:
        return a.astype(np.int16)
    pad = int(0.04 * SR)
    i0 = max(0, int(idx[0]) - pad)
    i1 = min(a.size, int(idx[-1]) + pad)
    return a[i0:i1].astype(np.int16)


def build_timeline(n: dict, clips: dict[tuple[str, int], np.ndarray], drop_optional: bool) -> tuple[list[dict], float]:
    gap_s = float(n.get("gap_sentence", 0.28))
    gap_sc = float(n.get("gap_scene", 0.42))
    tail = float(n.get("tail", 0.70))
    recs: list[dict] = []
    cursor = 0.30  # 시작 여유
    prev_sid = None
    for sc in n["scenes"]:
        sid = sc["id"]
        for si, s in enumerate(sc["sentences"]):
            text = s if isinstance(s, str) else s["text"]
            optional = isinstance(s, dict) and s.get("optional")
            if optional and drop_optional:
                continue
            clip = clips.get((sid, si))
            if clip is None:
                raise RuntimeError(f"음성 없음: {sid}_{si}")
            dur = len(clip) / SR
            if prev_sid is not None and prev_sid != sid:
                cursor += gap_sc - gap_s
            start = cursor
            end = start + dur
            recs.append({"sid": sid, "si": si, "text": text, "start": start, "end": end, "dur": dur})
            cursor = end + gap_s
            prev_sid = sid
    total = recs[-1]["end"] + tail
    return recs, total


def smoothstep(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pan_for_scene(spec: dict, sid: str, active_rec: dict | None, t: float, scene_recs: list[dict]) -> float:
    keys = spec.get("pan_keys")
    if not keys:
        return 0.0
    # 키: (문장 인덱스, 목표 pan). 그 문장 시작 시각부터 0.9초 동안 부드럽게 이동.
    # 장면 첫 문장에 대한 키는 장면이 시작되는 순간부터 바로 적용한다.
    cur = 0.0
    for si, target in keys:
        rec = next((r for r in scene_recs if r["si"] == si), None)
        if rec is None:
            continue
        if scene_recs and rec is scene_recs[0]:
            cur = target
            continue
        k = smoothstep((t - rec["start"] + 0.10) / 0.9)
        cur = cur + (target - cur) * k if k > 0 else cur
        if k >= 1.0:
            cur = target
    return cur


def draw_subtitle(frame: Image.Image, text: str, size: int = 30) -> None:
    d = ImageDraw.Draw(frame)
    f = font(size)
    lines = wrap(d, text, f, 1040)
    lh = 42
    bw = max(tw(d, ln, f) for ln in lines) + 56
    bh = lh * len(lines) + 24
    bx = (W - bw) / 2
    by = H - 24 - bh
    ov = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.rounded_rectangle((bx, by, bx + bw, by + bh), radius=14, fill=(16, 24, 40, 226))
    for n, ln in enumerate(lines):
        od.text((W / 2, by + 12 + lh * n + lh / 2 - 1), ln, font=f, fill=(255, 255, 255, 255), anchor="mm")
    frame.paste(ov, (0, 0), ov)


def find_active(recs: list[dict], t: float) -> tuple[int, dict]:
    cur = 0
    for i, r in enumerate(recs):
        if t >= r["start"] - 0.06:
            cur = i
        else:
            break
    return cur, recs[cur]


def render_frame(t: float, bases: dict[str, Image.Image], recs: list[dict], n: dict, scene_recs_by_id: dict[str, list[dict]]) -> Image.Image:
    idx, rec = find_active(recs, t)
    sid = rec["sid"]
    spec = VS.SCENES[sid]
    base = bases[sid]
    if spec.get("view_h"):
        pan = pan_for_scene(spec, sid, rec, t, scene_recs_by_id.get(sid, []))
        pan = max(0, min(base.height - spec["view_h"], pan))
        # 소수점 패닝은 1px 양자화 흔들림을 막기 위해 리샘플 대신 정수 크롭(부드러운 이동은 0.2초 간격)
        frame = base.crop((0, int(round(pan)), W, int(round(pan)) + spec["view_h"]))
    else:
        frame = base.copy()
        pan = 0.0
    # 레이저 박스 (그 문장에 표적이 있을 때만). 표적은 상자 하나(x0,y0,x1,y1) 또는 상자 여러 개의 목록
    targets = spec.get("targets", [])
    if rec["si"] < len(targets) and targets[rec["si"]] is not None:
        tgt = targets[rec["si"]]
        boxes = tgt if isinstance(tgt, list) else [tgt]
        # 장면 전환 직후 0.15초는 페이드 인
        a = min(1.0, max(0.0, (t - (rec["start"] - 0.06)) / 0.18))
        for x0, y0, x1, y1 in boxes:
            box = (x0, y0 - pan, x1, y1 - pan)
            ui.laser_box(frame, box, t=t, scale=1.0, alpha=a)
    # 배지
    badge_txt = ""
    for sc in n["scenes"]:
        if sc["id"] == sid:
            badge_txt = sc.get("badge", "")
    if badge_txt:
        d = ImageDraw.Draw(frame)
        ui.badge(d, W, 8, badge_txt, size=17, right=18)
    draw_subtitle(frame, rec["text"])
    return frame


def cmd_build(keep_intermediate: bool = True) -> None:
    n = load_narration()
    clips: dict[tuple[str, int], np.ndarray] = {}
    for s in flat_sentences(n):
        p = tts_path(s["sid"], s["si"])
        if not p.exists():
            raise SystemExit(f"음성 파일 없음: {p}. 먼저 --tts 로 생성하세요.")
        clips[(s["sid"], s["si"])] = decode_trim(p)
    recs, total = build_timeline(n, clips, drop_optional=False)
    if total > MAX_DUR:
        recs, total = build_timeline(n, clips, drop_optional=True)
        print(f"선택 문장을 빼고 {total:.1f}초로 맞췄습니다.")
    if total > MAX_DUR or total < MIN_DUR:
        print(f"경고: 총 길이 {total:.1f}초 (목표 150~164초)")

    # 장면별 레코드
    scene_recs: dict[str, list[dict]] = {}
    for r in recs:
        scene_recs.setdefault(r["sid"], []).append(r)

    # 오디오 트랙
    total_samples = int(math.ceil(total * SR))
    audio = np.zeros(total_samples, dtype=np.int16)
    for r in recs:
        clip = clips[(r["sid"], r["si"])]
        i0 = int(round(r["start"] * SR))
        i1 = min(total_samples, i0 + len(clip))
        audio[i0:i1] = clip[: i1 - i0]
    wav_path = BUILD / "narration.wav"
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(audio.tobytes())

    # 타임라인 저장
    (BUILD / "timeline.json").write_text(json.dumps({"total": total, "recs": recs}, ensure_ascii=False, indent=2), encoding="utf-8")

    # 기본 화면
    print("기본 화면 준비…")
    bases = VS.render_bases()

    # 프레임 합성 → mid.mp4
    mid = BUILD / "mid.mp4"
    nframes = int(math.ceil(total * FPS))
    print(f"프레임 합성: {nframes}프레임 ({total:.1f}초, {FPS}fps)")
    p = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-pix_fmt", "yuv420p", str(mid)],
        stdin=subprocess.PIPE,
    )
    assert p.stdin is not None
    for i in range(nframes):
        t = i / FPS
        frame = render_frame(t, bases, recs, n, scene_recs)
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    p.wait()
    if p.returncode != 0:
        raise SystemExit("mid.mp4 생성 실패")

    # 2-pass 인코딩 (1152×648, 용량 제한에 맞춤)
    AB = 24  # kbps audio
    vb = int((LIMIT * 8 / total - AB * 1000 - 3000) / 1000)
    vb = max(30, vb)
    passlog = BUILD / "x264pass"
    vid = BUILD / "vid.mp4"
    common = ["-i", str(mid), "-r", "5", "-vf", f"scale={OUT_W}:{OUT_H}:flags=lanczos", "-c:v", "libx264",
              "-preset", "veryslow", "-x264-params", "keyint=900:rc-lookahead=250:aq-mode=3", "-b:v", f"{vb}k",
              "-pix_fmt", "yuv420p"]
    for ps in (1, 2):
        args = ["ffmpeg", "-y", "-loglevel", "error", *common, "-pass", str(ps), "-passlogfile", str(passlog), "-an"]
        args += ["-f", "null", "/dev/null"] if ps == 1 else ["-movflags", "+faststart", str(vid)]
        subprocess.run(args, check=True)
    print(f"비디오 비트레이트 {vb}kbps")
    # 음성 합치기
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vid), "-i", str(wav_path),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", f"{AB}k", "-ac", "1", "-ar", str(SR),
                    "-t", f"{total:.3f}", "-movflags", "+faststart", str(OUT_MP4)], check=True)

    # 검사
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(OUT_MP4)]).decode().strip())
    size = OUT_MP4.stat().st_size
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(OUT_MP4), "-af", "silencedetect=noise=-38dB:d=1.0", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r)]
    du = [float(x) for x in re.findall(r"silence_duration: ([\d.]+)", r)]
    quiet = list(zip(st, du))
    vol = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(OUT_MP4), "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    mean_v = re.search(r"mean_volume: ([-\d.]+) dB", vol)
    max_v = re.search(r"max_volume: ([-\d.]+) dB", vol)
    print(f"demo.mp4: {dur:.1f}s, {size:,} bytes ({size / 1e6:.2f}MB), video {vb}k, audio {AB}k")
    print(f"  1초 이상 무음: {len(quiet)}곳 {quiet}")
    if mean_v:
        print(f"  평균 음량 {mean_v.group(1)}dB, 최대 {max_v.group(1)}dB")

    # 프레임 시트 (25컷)
    ts = [total * (i + 0.5) / 25 for i in range(25)]
    cw, chh = 512, 288
    sheet = Image.new("RGB", (cw * 5, chh * 5), "white")
    for i, t in enumerate(ts):
        fr = render_frame(t, bases, recs, n, scene_recs).resize((cw, chh), Image.LANCZOS)
        dd = ImageDraw.Draw(fr)
        dd.rectangle((0, chh - 22, 70, chh), fill=(0, 0, 0))
        dd.text((4, chh - 21), f"{int(t // 60)}:{t % 60:04.1f}", font=font(14), fill=WHITE)
        sheet.paste(fr, ((i % 5) * cw, (i // 5) * chh))
    sheet.save(SHEET, quality=88)

    write_script_md(n, recs, total, dur, size, vb, quiet)

    # 검증 실패 조건
    problems = []
    if dur > 165.0:
        problems.append(f"길이 {dur:.1f}s > 165s")
    if size > 2_000_000:
        problems.append(f"용량 {size} > 2,000,000")
    if any(d > 1.0 for _, d in quiet):
        problems.append("1초 넘는 무음 있음")
    if problems:
        print("CHECK FAIL:", "; ".join(problems))
    else:
        print("CHECK OK")


def fmt_t(t: float) -> str:
    m = int(t // 60)
    s = t - m * 60
    return f"{m}:{s:04.1f}"


SCENE_TITLES = {
    "n1": "제목 카드",
    "n2": "문제: 점검함 신호와 구간맵",
    "n3": "판정 4종과 원칙",
    "n4": "시스템 구성도 (관문 6개)",
    "n5": "규칙 선별층: make demo 터미널",
    "n6": "Deep Agents: LangSmith trace",
    "n7": "대표 사례 e01: 조치 카드",
    "n8": "점검실 알림 초안과 승인 게이트",
    "n9": "개인화: 프로필 값 60분→180분",
    "n10": "요약과 엔드 카드",
}
SCENE_SOURCE = {
    "n1": "타이틀 카드 (합성 데이터 고지)",
    "n2": "구간맵 도해 (data/sections.json 기반)",
    "n3": "판정 4종 카드 (agent_leak/models.py 스키마)",
    "n4": "docs/figures/architecture.svg 를 1280 폭으로 렌더한 구성도",
    "n5": "터미널: `make demo` 실제 출력 (스텁 모델, API 키 없음)",
    "n6": "LangSmith 공개 trace 화면 캡처(docs/shots/shot-langsmith-trace.png)와 판정 JSON",
    "n7": "outputs/조치카드.md 카드 1(e01) · 2026-12-18 실모델 실행 기록",
    "n8": "outputs/점검실_알림.md 1번 초안 · outputs/notices·outputs/보류.jsonl · BLOCKED 재검증 기록",
    "n9": "data/user_profile.json · runs/2026-12-18-개인화-비교.md",
    "n10": "엔드 카드 (`make demo` 한 줄 재현)",
}


def write_script_md(n: dict, recs: list[dict], total: float, dur: float, size: int, vb: int, quiet: list) -> None:
    n_by_scene: dict[str, list[dict]] = {}
    for r in recs:
        n_by_scene.setdefault(r["sid"], []).append(r)
    lines: list[str] = []
    lines.append("# 터널전용 누전 레이더 — 데모 영상 대본 (docs/demo.mp4)")
    lines.append("")
    lines.append(f"- 길이 **{fmt_t(dur)}** ({dur:.1f}초) · 용량 **{size:,}바이트** ({size/1e6:.2f}MB) · 1152×648 · 5fps · H.264 + AAC 모노 24kHz")
    lines.append("- 구성: 서비스 소개 → 시스템 구성 → 핵심 기능(규칙 선별, Deep Agents 분석, 승인 게이트, 개인화) → 요약")
    lines.append("- **자막은 아래 내레이션 문장 그대로**입니다. 화면 아래 반투명 상자에 표시됩니다.")
    lines.append("- 평가·채점 결과는 영상에 넣지 않았습니다(제출 규칙). 채점 결과는 설명서 8쪽에 있습니다.")
    lines.append("- 음성: `speech` CLI 한국어 음성 `ko-kr-storyteller-9`, 문장별 합성 후 자막과 같은 시각에 배치")
    lines.append("- 오른쪽 위 배지로 화면의 출처를 표시합니다: `스텁 실행 · API 키 없이 재현` / `LangSmith 공개 trace 재생` / `실모델 실행 기록 재생 · 2026-12-18` / `실모델 재실행 기록 재생`")
    lines.append("- 모든 데이터는 합성입니다(가상 터널 T-01). 실제 현장 자료·회사 정보는 넣지 않았습니다.")
    lines.append("")
    lines.append("## 구간별 대본")
    lines.append("")
    lines.append("| 구간 | 시작 | 길이 | 화면 | 내레이션 = 자막 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for sid, items in n_by_scene.items():
        sc = next(s for s in n["scenes"] if s["id"] == sid)
        start = items[0]["start"]
        end = items[-1]["end"]
        badge = f" / 배지: {sc['badge']}" if sc.get("badge") else ""
        for k, r in enumerate(items):
            if k == 0:
                lines.append(f"| {sid} {SCENE_TITLES[sid]}{badge} | {fmt_t(r['start'])} | {end - start:.1f}초 | {SCENE_SOURCE[sid]} | {r['text']} |")
            else:
                lines.append(f"|  | {fmt_t(r['start'])} | {r['dur']:.1f}초 |  | {r['text']} |")
    lines.append("")
    lines.append("## 장면별 화면 구성")
    lines.append("")
    for sid, items in n_by_scene.items():
        lines.append(f"### {sid} {SCENE_TITLES[sid]} ({fmt_t(items[0]['start'])}~{fmt_t(items[-1]['end'])})")
        lines.append("")
        lines.append(f"- 화면: {SCENE_SOURCE[sid]}")
        if next(s for s in n['scenes'] if s['id'] == sid).get("badge"):
            lines.append(f"- 배지: `{next(s for s in n['scenes'] if s['id'] == sid)['badge']}`")
        for r in items:
            lines.append(f"- {fmt_t(r['start'])} — {r['text']}")
        lines.append("")
    lines.append("## 검사 결과")
    lines.append("")
    lines.append(f"- 길이 {dur:.1f}초 (목표 150~165초), 용량 {size:,}바이트 (2MB 이내), 비디오 {vb} kbps · 오디오 24 kbps")
    lines.append(f"- `silencedetect -38dB, 1.0초` 기준 1초 넘는 무음: {len(quiet)}곳" + (f" ({quiet})" if quiet else ""))
    lines.append(f"- 프레임 시트: `docs/shots/demo-frames.jpg` (25컷)")
    lines.append("")
    lines.append("## 다시 만들기")
    lines.append("")
    lines.append("```bash")
    lines.append("python3 scripts/build_video.py --tts     # 문장별 음성 생성 (speech CLI)")
    lines.append("python3 scripts/build_video.py --build   # 화면 합성, 2-pass 인코딩, 검사, 대본 갱신")
    lines.append("```")
    lines.append("")
    SCRIPT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tts", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    if a.tts:
        cmd_tts(set(a.only.split(",")) if a.only else None)
    if a.build:
        cmd_build()
    if not a.tts and not a.build:
        ap.print_help()


if __name__ == "__main__":
    main()
