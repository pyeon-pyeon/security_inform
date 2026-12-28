#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_short.py — security_inform 세로형(1080x1920) YouTube Shorts 자동 렌더러

- shorts/data/YYYY-MM-DD.json (쇼츠 전용 대본)을 읽거나,
  없으면 data/YYYY-MM-DD.json (일일 브리핑)에서 가장 눈에 띄는 항목 1건을 골라 대본으로 변환합니다.
- edge-tts 로 장면별 한국어 나레이션을 무료 생성합니다. (API 키 불필요)
  · edge-tts 를 못 쓰는 환경에서는 --audio <mp3|wav> 로 기존 나레이션 음성을 넣어 테스트할 수 있습니다.
- 장면에 "image" 가 있으면 1080x1920 풀블리드 이미지 + 부드러운 켄번즈 줌(ffmpeg zoompan) 위에
  Pillow 로 그린 투명 오버레이(상·하단 다크 스크림 + 배지 + 큰 자막)를 합성합니다.
  "image" 가 없는 장면은 기존의 또렷한 다크 카드 슬라이드로 폴백합니다.
- Pillow 로 슬라이드/오버레이(1080x1920)를 그리고, ffmpeg 로 H.264 + AAC mp4 (yuv420p, faststart) 로 합칩니다.
- metadata.json (제목·설명·태그·privacyStatus) 도 함께 출력합니다.

사용 예:
  python shorts/scripts/render_short.py --date 2026-12-28
  python shorts/scripts/render_short.py --script shorts/data/2026-12-28.json --out-dir shorts/out
  python shorts/scripts/render_short.py --date 2026-12-28 --audio my_voice.mp3 --out-dir shorts/out
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ----------------------------------------------------------------------------
# 경로 / 기본 상수
# ----------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
SHORTS_DIR = SCRIPT_DIR.parent
REPO_ROOT = SHORTS_DIR.parent

W, H = 1080, 1920
FPS = 30
KST = timezone(timedelta(hours=9))

# security_inform 브랜드 다크 테마
BG_TOP = (11, 16, 32)        # #0b1020
BG_BOT = (13, 22, 46)        # #0d162e
CARD = (17, 26, 50)
CARD_DARK = (11, 18, 36)
BORDER = (36, 52, 92)
GRID = (20, 31, 60)
CYAN = (34, 211, 238)
CYAN_DARK = (10, 44, 58)
RED = (248, 113, 113)
RED_DARK = (58, 20, 28)
AMBER = (251, 146, 60)
AMBER_DARK = (56, 32, 14)
YELLOW = (251, 191, 36)
GREEN = (74, 222, 128)
GREEN_DARK = (10, 46, 32)
SLATE = (148, 163, 184)
MUTED = (100, 116, 139)
WHITE = (241, 245, 249)

SEVERITY_STYLE = {
    "urgent": ("긴급", RED, RED_DARK),
    "high": ("높음", AMBER, AMBER_DARK),
    "medium": ("보통", YELLOW, (52, 42, 12)),
    "low": ("낮음", GREEN, GREEN_DARK),
}

AUDIO_LEAD = 0.25   # 장면 시작 후 나레이션 전 여백(초)
AUDIO_TAIL = 0.35   # 나레이션 끝 후 여백(초)
BAR_Y = 1832
BAR_H = 20
DEFAULT_RATE = "+14%"   # Shorts 용 경쾌한 말 속도 기본값
IMAGE_ZOOM = 0.08       # 켄번즈 줌 폭 (1.0 ↔ 1.08)


def log(msg: str) -> None:
    print(f"[render_short] {msg}", flush=True)


def run(cmd: list[str], quiet: bool = True) -> None:
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        sys.stderr.write("CMD FAILED: " + " ".join(cmd) + "\n" + res.stderr[-3000:] + "\n")
        raise RuntimeError(f"command failed ({res.returncode}): {cmd[0]}")
    if not quiet and res.stderr:
        print(res.stderr)


def probe_duration(path: Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {res.stderr}")
    return float(res.stdout.strip())


# ----------------------------------------------------------------------------
# 한글 폰트 탐색 (Noto Sans CJK KR / 나눔고딕 / Apple SD Gothic Neo / 맑은 고딕)
# ----------------------------------------------------------------------------
def _has_glyph(font: ImageFont.FreeTypeFont, ch: str) -> bool:
    try:
        a = font.getmask(ch, mode="L")
        b = font.getmask("\U0010FFFD", mode="L")  # 미할당 문자 → .notdef 박스
        return a.size != b.size or bytes(a) != bytes(b)
    except Exception:
        return False


def _pick_ttc_index(path: str) -> int:
    """'.ttc' 컬렉션에서 한국어(KR) 얼굴을 고릅니다."""
    if not path.lower().endswith(".ttc"):
        return 0
    best = 0
    for idx in range(0, 16):
        try:
            f = ImageFont.truetype(path, 40, index=idx)
        except Exception:
            break
        try:
            family, _style = f.getname()
        except Exception:
            family = ""
        fam = (family or "").lower()
        if "kr" in fam or "korean" in fam or "고딕" in fam:
            return idx
        if idx == 0:
            best = 0
    return best


def find_font(explicit: str | None = None) -> tuple[str, int]:
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    if os.environ.get("SHORTS_FONT"):
        candidates.append(os.environ["SHORTS_FONT"])
    # 저장소에 폰트를 직접 넣어 둔 경우 (선택)
    for pat in ("NotoSansKR-*.ttf", "NotoSansKR-*.otf", "NanumGothic*.ttf"):
        candidates.extend(str(p) for p in sorted((SHORTS_DIR / "assets" / "fonts").glob(pat)))
    candidates += [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJKkr-Regular.ttf",
        "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
        "/Library/Fonts/AppleGothic.ttf",
        "C:/Windows/Fonts/malgunbd.ttf",
        "C:/Windows/Fonts/malgun.ttf",
    ]
    for path in candidates:
        if not path or not Path(path).is_file():
            continue
        try:
            idx = _pick_ttc_index(path)
            f = ImageFont.truetype(path, 48, index=idx)
            if _has_glyph(f, "한") and _has_glyph(f, "글"):
                return path, idx
        except Exception:
            continue
    raise RuntimeError(
        "한글을 지원하는 폰트를 찾지 못했습니다. --font <폰트경로> 로 지정하거나 "
        "Linux: sudo apt-get install -y fonts-noto-cjk / macOS·Windows 기본 한글 폰트를 확인하세요."
    )


class FontBank:
    def __init__(self, path: str, index: int):
        self.path = path
        self.index = index
        self._cache: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}

    def get(self, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
        size = max(10, int(size))
        key = (size, bold)
        if key not in self._cache:
            self._cache[key] = ImageFont.truetype(self.path, size, index=self.index)
        return self._cache[key]


def stroke_for(size: int, bold: bool) -> int:
    if not bold:
        return 0
    return max(1, round(size * 0.030))


# ----------------------------------------------------------------------------
# 리치 텍스트( **강조** 지원) 줄바꿈 · 그리기
# ----------------------------------------------------------------------------
def _split_colors(text: str, base, hl):
    out = []
    for i, part in enumerate(text.split("**")):
        col = hl if (i % 2 == 1) else base
        for ch in part:
            out.append((ch, col))
    return out


def _runs(chars):
    runs = []
    for ch, col in chars:
        if runs and runs[-1][1] == col:
            runs[-1][0].append(ch)
        else:
            runs.append([[ch], col])
    return [("".join(t), c) for t, c in runs]


def _run_w(draw: ImageDraw.ImageDraw, text: str, font, sw: int) -> float:
    w = draw.textlength(text, font=font)
    if text.strip():
        w += sw * 2
    return float(w)


def _chars_w(draw, chars, font, sw) -> float:
    return sum(_run_w(draw, t, font, sw) for t, _ in _runs(chars))


def wrap_rich(draw, text: str, font, max_width: float, base, hl, sw: int):
    lines = []
    for raw in text.split("\n"):
        chars = _split_colors(raw, base, hl)
        tokens = []  # (chars, trailing_space_char_or_None, space_color)
        cur = []
        for ch, col in chars:
            if ch == " ":
                if cur:
                    tokens.append((cur, col))
                    cur = []
                elif tokens:
                    pass
                else:
                    cur = [(ch, col)]  # 줄 앞 공백 무시용
            else:
                cur.append((ch, col))
        if cur:
            tokens.append((cur, None))

        line: list = []
        cur_w = 0.0
        space_w_cache: dict[int, float] = {}

        def space_w(col):
            return _run_w(draw, " ", font, 0)

        for tok, sp_col in tokens:
            w = _chars_w(draw, tok, font, sw)
            sp = space_w(sp_col) if sp_col is not None else 0.0
            if line and cur_w + w > max_width:
                lines.append(line)
                line = []
                cur_w = 0.0
            if w > max_width and len(tok) > 1:
                # 단어 하나가 너무 길면 글자 단위로 자름
                for ch_pair in tok:
                    cw = _chars_w(draw, [ch_pair], font, sw if ch_pair[0] != " " else 0)
                    if line and cur_w + cw > max_width:
                        lines.append(line)
                        line = []
                        cur_w = 0.0
                    line.append(ch_pair)
                    cur_w += cw
            else:
                line.extend(tok)
                cur_w += w
            if sp_col is not None:
                line.append((" ", sp_col))
                cur_w += sp
        lines.append(line)
    return lines


def draw_lines(draw, lines, box_x0, box_x1, y, font, sw, align, line_h):
    for line in lines:
        while line and line[-1][0] == " ":
            line = line[:-1]
        if not line:
            y += line_h
            continue
        runs = _runs(line)
        total = sum(_run_w(draw, t, font, sw) for t, _ in runs)
        if align == "center":
            x = (box_x0 + box_x1) / 2 - total / 2
        elif align == "right":
            x = box_x1 - total
        else:
            x = box_x0
        for t, col in runs:
            draw.text((x, y), t, font=font, fill=col, stroke_width=sw, stroke_fill=col, anchor="la")
            x += _run_w(draw, t, font, sw)
        y += line_h
    return y


def draw_block(draw, bank: FontBank, box, text, start, minimum, bold, align="left",
               valign="center", base=WHITE, hl=CYAN, line_spacing=1.20, max_lines=None):
    """box 안에 맞도록 폰트 크기를 자동 축소하며 리치 텍스트를 그립니다."""
    x0, y0, x1, y1 = box
    max_w = x1 - x0
    max_h = y1 - y0
    size = start
    while True:
        font = bank.get(size, bold)
        sw = stroke_for(size, bold)
        lines = wrap_rich(draw, text, font, max_w, base, hl, sw)
        line_h = int(size * line_spacing)
        total_h = line_h * len(lines)
        too_many = (max_lines is not None and len(lines) > max_lines)
        if (total_h <= max_h and not too_many) or size <= minimum:
            break
        size -= 2
    if valign == "center":
        y = y0 + max(0, (max_h - total_h) // 2)
    elif valign == "bottom":
        y = y1 - total_h
    else:
        y = y0
    draw_lines(draw, lines, x0, x1, y, font, sw, align, line_h)
    return y + total_h, size


def measure_lines(draw, bank, text, size, bold, max_w, hl=CYAN, base=WHITE, line_spacing=1.20):
    font = bank.get(size, bold)
    sw = stroke_for(size, bold)
    lines = wrap_rich(draw, text, font, max_w, base, hl, sw)
    return lines, int(size * line_spacing)


def text_w(draw, bank, text: str, size: int, bold: bool = False) -> float:
    font = bank.get(size, bold)
    sw = stroke_for(size, bold)
    w = draw.textlength(text, font=font)
    return float(w) + sw * 2


def draw_pill(draw, bank, x, y, h, text, color, bg, size=34, pad_x=28, border_w=2, dot=False):
    tw = text_w(draw, bank, text, size, True)
    dot_w = int(size * 0.72) if dot else 0
    w = int(tw + pad_x * 2 + dot_w)
    draw.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=bg, outline=color, width=border_w)
    tx = x + pad_x
    if dot:
        r = max(5, size // 6)
        cy = y + h // 2
        draw.ellipse([tx, cy - r, tx + 2 * r, cy + r], fill=color)
        tx += 2 * r + int(size * 0.30)
    font = bank.get(size, True)
    sw = stroke_for(size, True)
    draw.text((tx, y + h / 2), text, font=font, fill=color, stroke_width=sw, stroke_fill=color, anchor="lm")
    return w


# ----------------------------------------------------------------------------
# 배경 / 공통 프레임
# ----------------------------------------------------------------------------
def make_background(glow1=CYAN, glow2=(56, 132, 255), g1_pos=(0.82, 0.16), g2_pos=(0.12, 0.86)):
    # 세로 그라데이션
    grad = Image.new("RGB", (1, 256))
    gp = grad.load()
    for i in range(256):
        t = i / 255.0
        gp[0, i] = (
            int(BG_TOP[0] + (BG_BOT[0] - BG_TOP[0]) * t),
            int(BG_TOP[1] + (BG_BOT[1] - BG_TOP[1]) * t),
            int(BG_TOP[2] + (BG_BOT[2] - BG_TOP[2]) * t),
        )
    img = grad.resize((W, H), Image.Resampling.BICUBIC).convert("RGBA")

    # 은은한 그리드
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, W, 90):
        gd.line([(x, 0), (x, H)], fill=(*GRID, 90), width=1)
    for y in range(0, H, 90):
        gd.line([(0, y), (W, y)], fill=(*GRID, 90), width=1)
    img = Image.alpha_composite(img, grid)

    # 부드러운 글로우
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gdr = ImageDraw.Draw(glow)
    r1 = 330
    cx1, cy1 = int(W * g1_pos[0]), int(H * g1_pos[1])
    gdr.ellipse([cx1 - r1, cy1 - r1, cx1 + r1, cy1 + r1], fill=(*glow1, 78))
    r2 = 300
    cx2, cy2 = int(W * g2_pos[0]), int(H * g2_pos[1])
    gdr.ellipse([cx2 - r2, cy2 - r2, cx2 + r2, cy2 + r2], fill=(*glow2, 58))
    glow = glow.filter(ImageFilter.GaussianBlur(130))
    img = Image.alpha_composite(img, glow)

    # 모서리 장식 (얇은 사이언 꺾쇠)
    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    dd.rounded_rectangle([36, 36, W - 36, H - 36], radius=44, outline=(30, 48, 86, 110), width=2)
    img = Image.alpha_composite(img, deco)
    return img


def draw_header(img: Image.Image, draw: ImageDraw.ImageDraw, bank: FontBank, badge: str, sev_key: str, sev_label: str | None):
    label, color, dark = SEVERITY_STYLE.get(sev_key or "medium", SEVERITY_STYLE["medium"])
    if sev_label:
        label = sev_label
    x = 72
    w1 = draw_pill(draw, bank, x, 66, 62, badge, CYAN, CYAN_DARK, size=32, pad_x=26, dot=True)
    draw_pill(draw, bank, x + w1 + 14, 66, 62, label, color, dark, size=32, pad_x=24, dot=True)
    font = bank.get(28, True)
    draw.text((1008, 97), "security_inform", font=font, fill=MUTED, anchor="rm")
    draw.line([(72, 170), (1008, 170)], fill=(26, 40, 74), width=2)


def draw_footer(draw, bank: FontBank, caption: str, idx: int, total: int):
    # 자막 캡션 박스
    if caption:
        size = 40
        lines, lh = None, 0
        while size >= 30:
            lines, lh = measure_lines(draw, bank, caption, size, True, 860, hl=CYAN, base=WHITE, line_spacing=1.18)
            if len(lines) <= 2:
                break
            size -= 2
        font = bank.get(size, True)
        sw = stroke_for(size, True)
        n = len(lines)
        box_h = n * lh + 44
        cy = 1642
        y0 = cy - box_h // 2
        box_w = 0
        for line in lines:
            w = sum(_run_w(draw, t, font, sw) for t, _ in _runs(line))
            box_w = max(box_w, w)
        half = int(min(940, max(260, box_w + 70)) // 2)
        draw.rounded_rectangle([540 - half, y0, 540 + half, y0 + box_h], radius=30,
                               fill=(13, 21, 42), outline=(46, 68, 118), width=2)
        draw_lines(draw, lines, 540 - half + 30, 540 + half - 30, y0 + 22, font, sw, "center", lh)

    # 좌우 푸터
    draw.text((72, 1752), "매일 아침 30초 보안", font=bank.get(28, True), fill=MUTED, anchor="lm")
    draw.text((1008, 1752), f"{idx} / {total}", font=bank.get(30, True), fill=CYAN, anchor="rm")

    # 진행바 트랙
    draw.rounded_rectangle([0, BAR_Y, W, BAR_Y + BAR_H], radius=BAR_H // 2, fill=(22, 34, 64))


def make_progress_bar() -> Image.Image:
    bar = Image.new("RGBA", (W, BAR_H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bar)
    bd.rounded_rectangle([0, 0, W - 1, BAR_H - 1], radius=BAR_H // 2, fill=(*CYAN, 255))
    return bar


# ----------------------------------------------------------------------------
# 장면별 슬라이드
# ----------------------------------------------------------------------------
def scene_hook(img, draw, bank, sc, ctx):
    draw_block(draw, bank, (72, 360, 1008, 470),
               f"**{sc.get('eyebrow', '오늘의 보안 비유')}**", 40, 30, True,
               align="center", valign="center", base=CYAN, hl=CYAN, line_spacing=1.2)
    # 작은 장식 선
    draw.line([(500, 486), (580, 486)], fill=CYAN, width=6)
    draw_block(draw, bank, (64, 520, 1016, 1210), sc.get("headline", ""), 108, 56, True,
               align="center", valign="center", base=WHITE, hl=CYAN, line_spacing=1.16, max_lines=3)
    # 강조 바
    draw.rounded_rectangle([470, 1246, 610, 1258], radius=6, fill=CYAN)
    if sc.get("sub"):
        draw_block(draw, bank, (80, 1296, 1000, 1420), sc["sub"], 50, 32, True,
                   align="center", valign="top", base=SLATE, hl=CYAN, line_spacing=1.28, max_lines=1)



def scene_analogy(img, draw, bank, sc, ctx):
    draw_pill(draw, bank, 72, 232, 62, sc.get("label", "비유로 이해하기"), CYAN, CYAN_DARK, size=32, pad_x=26, dot=True)
    if sc.get("headline"):
        draw_block(draw, bank, (72, 336, 1008, 588), sc["headline"], 82, 48, True,
                   align="left", valign="top", base=WHITE, hl=CYAN, line_spacing=1.18, max_lines=2)

    # 인용 카드
    qy0, qy1 = 606, 886
    draw.rounded_rectangle([60, qy0, 1020, qy1], radius=34, fill=(12, 42, 56), outline=CYAN, width=3)
    qfont = bank.get(150, True)
    draw.text((92, qy0 - 6), "“", font=qfont, fill=CYAN, anchor="la")
    draw_block(draw, bank, (150, qy0 + 32, 965, qy1 - 26), sc.get("quote", ""), 62, 36, True,
               align="center", valign="center", base=WHITE, hl=YELLOW, line_spacing=1.20, max_lines=2)

    # 정상 / 실제 비교 행
    y = 928
    for row in sc.get("rows", [])[:3]:
        tone = row.get("tone", "ok")
        chip_color, chip_bg = (GREEN, GREEN_DARK) if tone == "ok" else (RED, RED_DARK)
        chip = row.get("chip", "")
        chip_w = int(text_w(draw, bank, chip, 38, True) + 52)
        text_box_w = 1008 - 72 - 30 - chip_w - 28 - 34
        size = 48
        while True:
            lines, lh = measure_lines(draw, bank, row.get("text", ""), size, True, text_box_w,
                                      hl=chip_color, base=WHITE, line_spacing=1.22)
            if len(lines) <= 3 or size <= 34:
                break
            size -= 2
        row_h = max(172, len(lines) * lh + 72)
        draw.rounded_rectangle([72, y, 1008, y + row_h], radius=28, fill=CARD, outline=BORDER, width=2)
        chip_y = y + (row_h - 66) // 2
        draw_pill(draw, bank, 102, chip_y, 66, chip, chip_color, chip_bg, size=38, pad_x=26)
        font = bank.get(size, True)
        sw = stroke_for(size, True)
        ty = y + (row_h - len(lines) * lh) // 2
        draw_lines(draw, lines, 102 + chip_w + 28, 980, ty, font, sw, "left", lh)
        y += row_h + 30


def scene_punchline(img, draw, bank, sc, ctx):
    draw_pill(draw, bank, 72, 216, 62, sc.get("label", "무슨 일이 일어난 걸까"), RED, RED_DARK, size=32, pad_x=26, dot=True)
    draw_block(draw, bank, (72, 312, 1008, 566), sc.get("headline", ""), 84, 52, True,
               align="left", valign="top", base=WHITE, hl=RED, line_spacing=1.16, max_lines=3)

    # 입력 → 명령 흐름 박스
    lb = sc.get("left_box") or {"tag": "사용자 입력", "code": "username"}
    rb = sc.get("right_box") or {"tag": "서버 명령", "code": "os.system()"}
    fy0, fy1 = 612, 776
    draw.rounded_rectangle([72, fy0, 472, fy1], radius=26, fill=CARD, outline=(70, 92, 138), width=3)
    draw.rounded_rectangle([608, fy0, 1008, fy1], radius=26, fill=(38, 16, 24), outline=RED, width=3)
    draw_block(draw, bank, (100, fy0 + 20, 446, fy0 + 70), lb.get("tag", ""), 30, 22, True,
               align="left", valign="center", base=MUTED, hl=MUTED)
    draw_block(draw, bank, (92, fy0 + 66, 454, fy1 - 16), lb.get("code", ""), 54, 28, True,
               align="center", valign="center", base=WHITE, hl=CYAN, line_spacing=1.1)
    draw_block(draw, bank, (636, fy0 + 20, 982, fy0 + 70), rb.get("tag", ""), 30, 22, True,
               align="left", valign="center", base=RED, hl=RED)
    draw_block(draw, bank, (628, fy0 + 66, 990, fy1 - 16), rb.get("code", ""), 54, 28, True,
               align="center", valign="center", base=RED, hl=RED, line_spacing=1.1)
    af = bank.get(86, True)
    draw.text((540, (fy0 + fy1) // 2), "→", font=af, fill=CYAN, anchor="mm")

    # 포인트 카드
    y = 842
    for pt in sc.get("points", [])[:3]:
        size = 46
        while True:
            lines, lh = measure_lines(draw, bank, pt, size, True, 1008 - 72 - 78 - 44,
                                      hl=CYAN, base=WHITE, line_spacing=1.22)
            if len(lines) <= 3 or size <= 34:
                break
            size -= 2
        card_h = max(136, len(lines) * lh + 56)
        draw.rounded_rectangle([72, y, 1008, y + card_h], radius=26, fill=CARD, outline=BORDER, width=2)
        cy = y + card_h // 2
        draw.ellipse([104, cy - 13, 130, cy + 13], fill=CYAN)
        font = bank.get(size, True)
        sw = stroke_for(size, True)
        ty = y + (card_h - len(lines) * lh) // 2
        draw_lines(draw, lines, 152, 980, ty, font, sw, "left", lh)
        y += card_h + 24


def scene_cve(img, draw, bank, sc, ctx):
    draw_pill(draw, bank, 72, 216, 62, sc.get("label", "실제 취약점"), RED, RED_DARK, size=32, pad_x=26, dot=True)

    cx0, cy0, cx1, cy1 = 52, 304, 1028, 1312
    draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=40, fill=(15, 23, 46), outline=RED, width=3)

    draw.text((104, 340), "CVE ID", font=bank.get(32, True), fill=MUTED, anchor="la")
    draw_block(draw, bank, (100, 380, 984, 472), sc.get("cve", ""), 80, 44, True,
               align="left", valign="center", base=WHITE, hl=CYAN, line_spacing=1.1)
    draw_block(draw, bank, (100, 476, 984, 590), sc.get("product", ""), 44, 30, True,
               align="left", valign="center", base=SLATE, hl=CYAN, line_spacing=1.18, max_lines=2)
    draw.line([(100, 602), (984, 602)], fill=(40, 58, 100), width=2)

    # CVSS 점수
    score_str = str(sc.get("score", "") or "")
    sfont = bank.get(196, True)
    ssw = stroke_for(196, True)
    draw.text((96, 626), score_str, font=sfont, fill=RED, stroke_width=ssw, stroke_fill=RED, anchor="la")
    sw_num = float(draw.textlength(score_str, font=sfont)) + ssw * 2
    rx = 96 + sw_num + 28
    draw_block(draw, bank, (rx, 680, 980, 746), "CVSS 3.1", 46, 30, True,
               align="left", valign="center", base=WHITE, hl=WHITE)
    draw_block(draw, bank, (rx, 746, 980, 820), "CRITICAL", 56, 32, True,
               align="left", valign="center", base=RED, hl=RED)
    draw.text((rx + 4, 838), "/ 10", font=bank.get(40, True), fill=MUTED, anchor="la")

    # 10칸 게이지
    try:
        score_val = max(0.0, min(10.0, float(score_str)))
    except Exception:
        score_val = 0.0
    gx0, gx1, gy0, gy1 = 100, 980, 902, 924
    gap = 8
    seg_w = (gx1 - gx0 - gap * 9) / 10.0
    for i in range(10):
        sx = gx0 + i * (seg_w + gap)
        draw.rounded_rectangle([sx, gy0, sx + seg_w, gy1], radius=8, fill=(26, 40, 74))
        frac = max(0.0, min(1.0, score_val - i))
        if frac > 0:
            fw = max(12, seg_w * frac)
            col = RED if frac >= 0.6 else (AMBER if frac >= 0.2 else YELLOW)
            draw.rounded_rectangle([sx, gy0, sx + fw, gy1], radius=8, fill=col)

    # 쉬운 설명 박스
    draw.rounded_rectangle([86, 972, 994, 1264], radius=28, fill=CARD_DARK, outline=(46, 64, 108), width=2)
    draw_block(draw, bank, (120, 1004, 960, 1232), sc.get("plain", ""), 46, 30, True,
               align="left", valign="center", base=WHITE, hl=CYAN, line_spacing=1.26, max_lines=4)


def scene_action(img, draw, bank, sc, ctx):
    draw_pill(draw, bank, 72, 216, 62, sc.get("label", "지금 이렇게 하세요"), GREEN, GREEN_DARK, size=32, pad_x=26, dot=True)
    draw_block(draw, bank, (72, 312, 1008, 544), sc.get("headline", ""), 84, 52, True,
               align="left", valign="top", base=WHITE, hl=RED, line_spacing=1.16, max_lines=3)

    y = 620
    items = sc.get("items", [])[:4]
    for it in items:
        size = 48
        while True:
            lines, lh = measure_lines(draw, bank, it, size, True, 1008 - 72 - 130 - 40,
                                      hl=CYAN, base=WHITE, line_spacing=1.22)
            if len(lines) <= 3 or size <= 34:
                break
            size -= 2
        card_h = max(164, len(lines) * lh + 68)
        draw.rounded_rectangle([72, y, 1008, y + card_h], radius=28, fill=CARD, outline=BORDER, width=2)
        bx, by, bs = 104, y + (card_h - 66) // 2, 66
        draw.rounded_rectangle([bx, by, bx + bs, by + bs], radius=16, fill=(8, 34, 44), outline=CYAN, width=4)
        draw.line([(bx + 14, by + 35), (bx + 29, by + 50), (bx + 52, by + 21)],
                  fill=CYAN, width=8, joint="curve")
        font = bank.get(size, True)
        sw = stroke_for(size, True)
        ty = y + (card_h - len(lines) * lh) // 2
        draw_lines(draw, lines, 104 + 66 + 34, 974, ty, font, sw, "left", lh)
        y += card_h + 28


def scene_outro(img, draw, bank, sc, ctx):
    # 자물쇠 아이콘
    cx, cy = 540, 462
    draw.ellipse([cx - 150, cy - 150, cx + 150, cy + 150], fill=(12, 36, 54), outline=CYAN, width=5)
    # 고리
    draw.arc([cx - 52, cy - 76, cx + 52, cy + 28], start=180, end=360, fill=CYAN, width=20)
    draw.line([(cx - 52, cy - 24), (cx - 52, cy - 10)], fill=CYAN, width=20)
    draw.line([(cx + 52, cy - 24), (cx + 52, cy - 10)], fill=CYAN, width=20)
    # 몸통
    draw.rounded_rectangle([cx - 70, cy - 18, cx + 70, cy + 78], radius=22, fill=CYAN)
    draw.ellipse([cx - 16, cy + 8, cx + 16, cy + 40], fill=(8, 30, 44))
    draw.rounded_rectangle([cx - 7, cy + 26, cx + 7, cy + 58], radius=6, fill=(8, 30, 44))

    draw_block(draw, bank, (60, 668, 1020, 910), sc.get("headline", "매일 아침 **30초 보안**"), 102, 60, True,
               align="center", valign="center", base=WHITE, hl=CYAN, line_spacing=1.16, max_lines=2)
    brand = sc.get("brand", "security_inform")
    draw.text((540, 956), brand, font=bank.get(66, True), fill=CYAN, anchor="mm")
    draw.line([(480, 1018), (600, 1018)], fill=(52, 78, 124), width=4)
    if sc.get("line"):
        draw_block(draw, bank, (100, 1056, 980, 1296), sc["line"], 50, 32, True,
                   align="center", valign="center", base=SLATE, hl=CYAN, line_spacing=1.26, max_lines=3)
    if sc.get("cta"):
        cta = sc["cta"]
        size = 44
        while size > 30 and text_w(draw, bank, cta, size, True) + 96 > 920:
            size -= 2
        tw = text_w(draw, bank, cta, size, True)
        pw = max(560, int(tw + 96))
        x0 = 540 - pw // 2
        draw.rounded_rectangle([x0, 1352, x0 + pw, 1462], radius=55, fill=CYAN)
        draw.text((540, 1407), cta, font=bank.get(size, True), fill=(6, 20, 30), anchor="mm")


SCENE_DRAWERS = {
    "hook": scene_hook,
    "analogy": scene_analogy,
    "punchline": scene_punchline,
    "cve": scene_cve,
    "action": scene_action,
    "outro": scene_outro,
}

SCENE_BG = {
    "hook": (CYAN, (56, 132, 255), (0.84, 0.14), (0.12, 0.88)),
    "analogy": (CYAN, (34, 90, 190), (0.18, 0.16), (0.88, 0.84)),
    "punchline": (RED, CYAN, (0.84, 0.16), (0.12, 0.86)),
    "cve": (RED, (90, 60, 220), (0.86, 0.14), (0.10, 0.84)),
    "action": (GREEN, CYAN, (0.16, 0.16), (0.86, 0.86)),
    "outro": (CYAN, (56, 132, 255), (0.50, 0.10), (0.50, 0.90)),
}


def render_slide(scene: dict, idx: int, total: int, bank: FontBank, script: dict, out_png: Path) -> None:
    stype = scene.get("type", "hook")
    if stype not in SCENE_DRAWERS:
        stype = "hook"
    g1, g2, p1, p2 = SCENE_BG[stype]
    img = make_background(g1, g2, p1, p2)
    draw = ImageDraw.Draw(img)
    draw_header(img, draw, bank, script.get("badge", "오늘의 30초 보안"), script.get("severity", "high"),
                script.get("severity_label"))
    SCENE_DRAWERS[stype](img, draw, bank, scene, {"idx": idx, "total": total, "script": script})
    draw_footer(draw, bank, scene.get("caption", ""), idx, total)
    img.convert("RGB").save(out_png, "PNG", optimize=False)


# ----------------------------------------------------------------------------
# 이미지 장면 (풀블리드 로봇 일러스트 + 켄번즈 줌 + 투명 오버레이)
# ----------------------------------------------------------------------------
IMAGE_SUBTITLE_BOX = (56, 1534, 1024, 1716)


def _draw_lines_outlined(draw, lines, box_x0, box_x1, y, font, sw, align, line_h,
                         outline=7, shadow=True):
    """어두운 외곽선을 두른 고대비 텍스트 줄을 그립니다."""
    for line in lines:
        while line and line[-1][0] == " ":
            line = line[:-1]
        if not line:
            y += line_h
            continue
        runs = _runs(line)
        total = sum(_run_w(draw, t, font, sw) for t, _ in runs)
        if align == "center":
            x = (box_x0 + box_x1) / 2 - total / 2
        elif align == "right":
            x = box_x1 - total
        else:
            x = box_x0
        for t, col in runs:
            fill = col if len(col) == 4 else (*col, 255)
            if outline > 0:
                if shadow:
                    draw.text((x, y + max(4, outline // 2 + 2)), t, font=font,
                              fill=(2, 5, 12, 200), stroke_width=outline,
                              stroke_fill=(2, 5, 12, 200), anchor="la")
                draw.text((x, y), t, font=font, fill=fill,
                          stroke_width=outline, stroke_fill=(4, 8, 18, 240), anchor="la")
            else:
                draw.text((x, y), t, font=font, fill=fill, anchor="la")
            x += _run_w(draw, t, font, sw)
        y += line_h
    return y


def draw_block_outlined(draw, bank: FontBank, box, text, start, minimum, bold, align="center",
                        valign="center", base=WHITE, hl=CYAN, line_spacing=1.14, max_lines=None,
                        outline=7, shadow=True):
    """이미지 위에 얹는 외곽선 텍스트 블록 (박스에 맞게 자동 축소)."""
    x0, y0, x1, y1 = box
    max_w = x1 - x0
    max_h = y1 - y0
    text = str(text or "")
    size = start
    sw = outline
    while True:
        font = bank.get(size, bold)
        lines = wrap_rich(draw, text, font, max_w, base, hl, sw)
        line_h = int(size * line_spacing)
        total_h = line_h * len(lines)
        too_many = (max_lines is not None and len(lines) > max_lines)
        if (total_h <= max_h and not too_many) or size <= minimum:
            break
        size -= 2
    if valign == "center":
        y = y0 + max(0, (max_h - total_h) // 2)
    elif valign == "bottom":
        y = y1 - total_h
    else:
        y = y0
    _draw_lines_outlined(draw, lines, x0, x1, y, font, sw, align, line_h, outline=outline, shadow=shadow)
    return y + total_h, size


def _frosted_card(canvas: Image.Image, box, radius=28, fill=(8, 15, 32, 180),
                  outline=(70, 92, 138, 210), width=2) -> Image.Image:
    """반투명 프로스티드(개인 유리) 카드를 캔버스에 합성해 돌려줍니다."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
    return Image.alpha_composite(canvas, layer)


def _image_subtitle(canvas: Image.Image, bank: FontBank, caption: str,
                    box=IMAGE_SUBTITLE_BOX, start=56, minimum=36, max_lines=2, outline=8) -> Image.Image:
    if not caption:
        return canvas
    draw = ImageDraw.Draw(canvas)
    draw_block_outlined(draw, bank, box, caption, start, minimum, True, align="center", valign="center",
                        base=WHITE, hl=CYAN, line_spacing=1.14, max_lines=max_lines, outline=outline)
    return canvas


def _image_scrims(canvas: Image.Image) -> Image.Image:
    """상단 ~28%, 하단 ~42% 부드러운 다크 그라데이션 스크림."""
    top_h = int(round(H * 0.28))
    bot_y = int(round(H * (1.0 - 0.42)))
    col = Image.new("L", (1, H), 0)
    cp = col.load()
    for y in range(top_h):
        t = y / max(1, top_h - 1)
        cp[0, y] = int(238 * ((1.0 - t) ** 1.25))
    bot_h = max(1, H - bot_y)
    for y in range(bot_y, H):
        t = (y - bot_y) / max(1, bot_h - 1)
        s = t * t * (3.0 - 2.0 * t)
        a = 244 * (0.35 * t + 0.65 * s)
        if a > cp[0, y]:
            cp[0, y] = int(a)
    alpha = col.resize((W, H), Image.Resampling.BICUBIC)
    scrim = Image.new("RGBA", (W, H), (4, 8, 20, 255))
    scrim.putalpha(alpha)
    return Image.alpha_composite(canvas, scrim)


def _draw_footer_image(draw, bank: FontBank, idx: int, total: int):
    draw.text((72, 1754), "매일 아침 30초 보안", font=bank.get(28, True), fill=(150, 165, 190),
              anchor="lm", stroke_width=2, stroke_fill=(4, 8, 18))
    draw.text((1008, 1754), f"{idx} / {total}", font=bank.get(30, True), fill=CYAN,
              anchor="rm", stroke_width=2, stroke_fill=(4, 8, 18))
    draw.rounded_rectangle([0, BAR_Y, W, BAR_Y + BAR_H], radius=BAR_H // 2, fill=(22, 34, 64, 220))


def overlay_hook(canvas, draw, bank, sc, ctx):
    eyebrow = sc.get("eyebrow", "오늘의 보안 비유")
    draw_block_outlined(draw, bank, (120, 192, 960, 242), f"**{eyebrow}**", 34, 24, True,
                        align="center", valign="center", base=CYAN, hl=CYAN, line_spacing=1.1,
                        max_lines=1, outline=4, shadow=False)
    draw_block_outlined(draw, bank, (56, 252, 1024, 470), sc.get("headline", ""), 94, 48, True,
                        align="center", valign="center", base=WHITE, hl=CYAN, line_spacing=1.10,
                        max_lines=2, outline=9)
    if sc.get("sub"):
        sub = sc["sub"]
        size = 30
        tw = text_w(draw, bank, sub, size, True)
        pw = int(min(980, tw + 60))
        x0 = 540 - pw // 2
        canvas = _frosted_card(canvas, [x0, 1444, x0 + pw, 1504], radius=30,
                               fill=(10, 22, 42, 195), outline=(34, 211, 238, 215), width=2)
        draw = ImageDraw.Draw(canvas)
        sub_size = size
        while sub_size > 22 and text_w(draw, bank, sub, sub_size, True) > pw - 40:
            sub_size -= 2
        draw.text((540, 1474), sub, font=bank.get(sub_size, True), fill=CYAN, anchor="mm")
    canvas = _image_subtitle(canvas, bank, sc.get("caption", ""), box=(56, 1530, 1024, 1716))
    return canvas


def overlay_analogy(canvas, draw, bank, sc, ctx):
    draw_pill(draw, bank, 72, 200, 60, sc.get("label", "비유로 이해하기"), CYAN, CYAN_DARK,
              size=30, pad_x=24, dot=True)
    draw_block_outlined(draw, bank, (60, 282, 1020, 468), sc.get("headline", ""), 68, 44, True,
                        align="left", valign="top", base=WHITE, hl=CYAN, line_spacing=1.14,
                        max_lines=2, outline=8)

    # 인용 카드 (로봇 아래 카운터 위에 살짝 떠 있는 프로스티드 카드)
    y = 1118
    qh = 188
    canvas = _frosted_card(canvas, [62, y, 1018, y + qh], radius=32,
                           fill=(8, 22, 38, 190), outline=(34, 211, 238, 230), width=3)
    draw = ImageDraw.Draw(canvas)
    draw.text((88, y - 10), "“", font=bank.get(110, True), fill=CYAN, anchor="la")
    draw_block_outlined(draw, bank, (150, y + 22, 972, y + qh - 20), sc.get("quote", ""),
                        46, 30, True, align="center", valign="center", base=WHITE, hl=YELLOW,
                        line_spacing=1.16, max_lines=2, outline=4, shadow=False)
    y += qh + 14

    # 정상 / 실제 비교 행 (컴팩트)
    for row in sc.get("rows", [])[:2]:
        tone = row.get("tone", "ok")
        chip_color = GREEN if tone == "ok" else RED
        chip_bg = (10, 46, 32, 230) if tone == "ok" else (58, 20, 28, 230)
        chip = row.get("chip", "")
        chip_w = int(text_w(draw, bank, chip, 30, True) + 44)
        text_x = 96 + chip_w + 24
        avail = 988 - text_x
        size = 32
        while size > 24:
            lines, lh = measure_lines(draw, bank, row.get("text", ""), size, True, avail,
                                      hl=chip_color, base=WHITE, line_spacing=1.14)
            if len(lines) <= 2:
                break
            size -= 2
        lines, lh = measure_lines(draw, bank, row.get("text", ""), size, True, avail,
                                  hl=chip_color, base=WHITE, line_spacing=1.14)
        row_h = max(74, len(lines) * lh + 28)
        canvas = _frosted_card(canvas, [72, y, 1008, y + row_h], radius=24,
                               fill=(8, 15, 32, 180), outline=(70, 92, 138, 210), width=2)
        draw = ImageDraw.Draw(canvas)
        cy = y + row_h // 2
        draw_pill(draw, bank, 96, cy - 26, 52, chip, chip_color, chip_bg, size=30, pad_x=22)
        font = bank.get(size, True)
        sw = stroke_for(size, True)
        ty = y + (row_h - len(lines) * lh) // 2
        draw_lines(draw, lines, text_x, 988, ty, font, sw, "left", lh)
        y += row_h + 10

    canvas = _image_subtitle(canvas, bank, sc.get("caption", ""), box=(56, 1546, 1024, 1716))
    return canvas


def overlay_punchline(canvas, draw, bank, sc, ctx):
    draw_pill(draw, bank, 72, 200, 60, sc.get("label", "무슨 일이 일어난 걸까"), RED, RED_DARK,
              size=30, pad_x=24, dot=True)
    draw_block_outlined(draw, bank, (60, 282, 1020, 462), sc.get("headline", ""), 70, 44, True,
                        align="left", valign="top", base=WHITE, hl=RED, line_spacing=1.14,
                        max_lines=2, outline=8)

    # 입력 → 명령 흐름 (컴팩트 스트립)
    lb = sc.get("left_box") or {"tag": "사용자 입력", "code": "username"}
    rb = sc.get("right_box") or {"tag": "서버 명령", "code": "os.system()"}
    fy0, fy1 = 470, 558
    canvas = _frosted_card(canvas, [72, fy0, 462, fy1], radius=20,
                           fill=(10, 18, 38, 195), outline=(100, 130, 180, 225), width=2)
    canvas = _frosted_card(canvas, [618, fy0, 1008, fy1], radius=20,
                           fill=(38, 16, 24, 210), outline=(248, 113, 113, 240), width=2)
    draw = ImageDraw.Draw(canvas)
    draw.text((96, fy0 + 20), lb.get("tag", ""), font=bank.get(20, True), fill=SLATE, anchor="lm")
    draw.text((96, fy0 + 56), lb.get("code", ""), font=bank.get(32, True), fill=WHITE, anchor="lm",
              stroke_width=1, stroke_fill=WHITE)
    draw.text((642, fy0 + 20), rb.get("tag", ""), font=bank.get(20, True), fill=RED, anchor="lm")
    draw.text((642, fy0 + 56), rb.get("code", ""), font=bank.get(32, True), fill=RED, anchor="lm",
              stroke_width=1, stroke_fill=RED)
    draw.text((540, (fy0 + fy1) // 2 + 2), "→", font=bank.get(56, True), fill=CYAN, anchor="mm",
              stroke_width=4, stroke_fill=(4, 8, 18))

    # 핵심 포인트 (로봇 아래 컴팩트 프로스티드 카드)
    pts = sc.get("points", [])[:2]
    if pts:
        size = 28
        blocks = []
        for pt in pts:
            lines, lh = measure_lines(draw, bank, pt, size, True, 1014 - 108 - 26,
                                      hl=CYAN, base=WHITE, line_spacing=1.14)
            blocks.append((lines, lh))
        inner_h = sum(len(b[0]) * b[1] for b in blocks) + 8 * (len(blocks) - 1)
        card_top = 1428
        card_h = inner_h + 30
        canvas = _frosted_card(canvas, [66, card_top, 1014, card_top + card_h], radius=24,
                               fill=(8, 15, 32, 190), outline=(70, 92, 138, 210), width=2)
        draw = ImageDraw.Draw(canvas)
        ty = card_top + 15
        for lines, lh in blocks:
            draw.ellipse([86, ty + lh // 2 - 5, 96, ty + lh // 2 + 5], fill=CYAN)
            draw_lines(draw, lines, 108, 990, ty, bank.get(size, True),
                       stroke_for(size, True), "left", lh)
            ty += len(lines) * lh + 8

    canvas = _image_subtitle(canvas, bank, sc.get("caption", ""), box=(56, 1570, 1024, 1714), start=48)
    return canvas


def overlay_cve(canvas, draw, bank, sc, ctx):
    draw_pill(draw, bank, 72, 190, 58, sc.get("label", "실제 취약점"), RED, RED_DARK,
              size=29, pad_x=22, dot=True)
    draw_block_outlined(draw, bank, (66, 256, 1014, 332), sc.get("cve", ""), 62, 38, True,
                        align="left", valign="center", base=WHITE, hl=CYAN, line_spacing=1.05,
                        max_lines=1, outline=7)
    if sc.get("product"):
        draw_block_outlined(draw, bank, (66, 336, 1014, 380), sc.get("product", ""), 29, 22, True,
                            align="left", valign="center", base=SLATE, hl=CYAN, line_spacing=1.1,
                            max_lines=1, outline=4, shadow=False)

    # CVSS 점수 (좌측 크게 + 등급 우측)
    score_str = str(sc.get("score", "") or "")
    sfont = bank.get(102, True)
    draw.text((64, 388), score_str, font=sfont, fill=RED, stroke_width=5, stroke_fill=RED, anchor="la")
    sw_num = float(draw.textlength(score_str, font=sfont)) + 12
    rx = 64 + sw_num + 28
    draw.text((rx, 396), "CVSS 3.1", font=bank.get(30, True), fill=WHITE, anchor="la",
              stroke_width=3, stroke_fill=(4, 8, 18))
    draw.text((rx, 438), "CRITICAL", font=bank.get(42, True), fill=RED, anchor="la",
              stroke_width=3, stroke_fill=(4, 8, 18))

    # 10칸 게이지
    try:
        score_val = max(0.0, min(10.0, float(score_str)))
    except Exception:
        score_val = 0.0
    gx0, gx1, gy0, gy1 = 68, 1012, 512, 530
    gap = 8
    seg_w = (gx1 - gx0 - gap * 9) / 10.0
    for i in range(10):
        sx = gx0 + i * (seg_w + gap)
        draw.rounded_rectangle([sx, gy0, sx + seg_w, gy1], radius=8, fill=(26, 40, 70, 220))
        frac = max(0.0, min(1.0, score_val - i))
        if frac > 0:
            fw = max(12, seg_w * frac)
            col = RED if frac >= 0.6 else (AMBER if frac >= 0.2 else YELLOW)
            draw.rounded_rectangle([sx, gy0, sx + fw, gy1], radius=8, fill=col)

    # 하단 컴팩트 프로스티드 CVE 카드 (로봇은 위에서 그대로 보임)
    cy0, cy1 = 1470, 1712
    canvas = _frosted_card(canvas, [60, cy0, 1020, cy1], radius=30,
                           fill=(7, 15, 32, 210), outline=(248, 113, 113, 225), width=3)
    draw = ImageDraw.Draw(canvas)
    cap = sc.get("caption", "")
    if cap:
        draw.text((96, cy0 + 24), cap, font=bank.get(28, True), fill=CYAN, anchor="la")
    draw_block(draw, bank, (96, cy0 + 64, 984, cy1 - 18), sc.get("plain", ""), 38, 24, True,
               align="left", valign="center", base=WHITE, hl=CYAN, line_spacing=1.18, max_lines=3)
    return canvas


def overlay_action(canvas, draw, bank, sc, ctx):
    draw_pill(draw, bank, 72, 200, 60, sc.get("label", "지금 이렇게 하세요"), GREEN, GREEN_DARK,
              size=30, pad_x=24, dot=True)
    draw_block_outlined(draw, bank, (60, 282, 1020, 440), sc.get("headline", ""), 66, 42, True,
                        align="left", valign="top", base=WHITE, hl=RED, line_spacing=1.14,
                        max_lines=2, outline=8)

    y = 1464
    for it in sc.get("items", [])[:3]:
        size = 28
        while size > 22:
            lines, lh = measure_lines(draw, bank, it, size, True, 1008 - 146 - 24,
                                      hl=CYAN, base=WHITE, line_spacing=1.12)
            if len(lines) <= 1:
                break
            size -= 2
        lines, lh = measure_lines(draw, bank, it, size, True, 1008 - 146 - 24,
                                  hl=CYAN, base=WHITE, line_spacing=1.12)
        row_h = max(46, len(lines) * lh + 14)
        canvas = _frosted_card(canvas, [72, y, 1008, y + row_h], radius=20,
                               fill=(8, 15, 32, 185), outline=(70, 92, 138, 205), width=2)
        draw = ImageDraw.Draw(canvas)
        bx, by, bs = 96, y + (row_h - 26) // 2, 26
        draw.rounded_rectangle([bx, by, bx + bs, by + bs], radius=7, fill=(8, 34, 44, 240),
                               outline=CYAN, width=3)
        draw.line([(bx + 6, by + 13), (bx + 11, by + 19), (bx + 20, by + 8)], fill=CYAN, width=4,
                  joint="curve")
        font = bank.get(size, True)
        sw = stroke_for(size, True)
        ty = y + (row_h - len(lines) * lh) // 2
        draw_lines(draw, lines, 146, 990, ty, font, sw, "left", lh)
        y += row_h + 8

    canvas = _image_subtitle(canvas, bank, sc.get("caption", ""), box=(56, 1626, 1024, 1718), start=46, minimum=32)
    return canvas


def overlay_outro(canvas, draw, bank, sc, ctx):
    draw_block_outlined(draw, bank, (60, 232, 1020, 396), sc.get("headline", "매일 아침 **30초 보안**"),
                        82, 52, True, align="center", valign="center", base=WHITE, hl=CYAN,
                        line_spacing=1.12, max_lines=2, outline=8)
    brand = sc.get("brand", "security_inform")
    draw_block_outlined(draw, bank, (180, 404, 900, 470), f"**{brand}**", 46, 30, True,
                        align="center", valign="center", base=CYAN, hl=CYAN, line_spacing=1.1,
                        max_lines=1, outline=5, shadow=False)
    if sc.get("line"):
        draw_block_outlined(draw, bank, (80, 1464, 1000, 1542), sc["line"], 36, 26, True,
                            align="center", valign="center", base=(205, 218, 238), hl=CYAN,
                            line_spacing=1.14, max_lines=2, outline=5)
    if sc.get("cta"):
        cta = sc["cta"]
        size = 42
        while size > 30 and text_w(draw, bank, cta, size, True) + 96 > 920:
            size -= 2
        tw = text_w(draw, bank, cta, size, True)
        pw = max(600, int(tw + 96))
        x0 = 540 - pw // 2
        draw.rounded_rectangle([x0, 1572, x0 + pw, 1668], radius=48, fill=CYAN)
        draw.text((540, 1620), cta, font=bank.get(size, True), fill=(6, 20, 30), anchor="mm")
    return canvas


IMAGE_OVERLAYS = {
    "hook": overlay_hook,
    "analogy": overlay_analogy,
    "punchline": overlay_punchline,
    "cve": overlay_cve,
    "action": overlay_action,
    "outro": overlay_outro,
}


def make_image_overlay(scene: dict, idx: int, total: int, bank: FontBank, script: dict, out_png: Path) -> None:
    """이미지 장면 위에 얹을 투명 PNG 오버레이(스크림+배지+자막)를 만듭니다."""
    stype = scene.get("type", "hook")
    if stype not in IMAGE_OVERLAYS:
        stype = "hook"
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas = _image_scrims(canvas)
    draw = ImageDraw.Draw(canvas)
    draw_header(canvas, draw, bank, script.get("badge", "오늘의 30초 보안"), script.get("severity", "high"),
                script.get("severity_label"))
    draw = ImageDraw.Draw(canvas)
    canvas = IMAGE_OVERLAYS[stype](canvas, draw, bank, scene, {"idx": idx, "total": total, "script": script})
    draw = ImageDraw.Draw(canvas)
    _draw_footer_image(draw, bank, idx, total)
    canvas.save(out_png, "PNG")


def resolve_scene_image(scene: dict, script_path: Path | None) -> Path | None:
    """장면의 "image" 경로를 shorts/ · 대본 JSON 폴더 · 저장소 루트 기준으로 찾습니다."""
    rel = str(scene.get("image") or "").strip()
    if not rel:
        return None
    p = Path(rel)
    cands: list[Path] = []
    if p.is_absolute():
        cands.append(p)
    else:
        cands.append(SHORTS_DIR / rel)
        if script_path is not None:
            cands.append(script_path.parent / rel)
        cands.append(REPO_ROOT / rel)
    for c in cands:
        if c.is_file():
            return c
    raise SystemExit("장면 이미지 파일을 찾을 수 없습니다: " + rel + " (확인한 위치: " + ", ".join(str(c) for c in cands) + ")")


def compose_image_preview(bg_path: Path, overlay_path: Path, out_png: Path, zoom: float = 1.04) -> None:
    """검토용 정지 프레임: 배경 이미지를 꽉 차게 크롭(+약간 확대)하고 오버레이를 합성합니다."""
    bg = Image.open(bg_path).convert("RGB")
    src_w, src_h = bg.size
    scale = max(W / src_w, H / src_h) * zoom
    nw, nh = int(round(src_w * scale)), int(round(src_h * scale))
    bg = bg.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - W) // 2
    top = (nh - H) // 2
    bg = bg.crop((left, top, left + W, top + H)).convert("RGBA")
    ov = Image.open(overlay_path).convert("RGBA")
    Image.alpha_composite(bg, ov).convert("RGB").save(out_png, "PNG")


# ----------------------------------------------------------------------------
# 대본 불러오기 + 브리핑 → 쇼츠 대본 자동 변환
# ----------------------------------------------------------------------------
def _shorten(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= n:
        return text
    cut = text[: n - 1]
    for sep in (". ", "다. ", ", ", " "):
        pos = cut.rfind(sep)
        if pos >= n * 0.55:
            return cut[: pos + len(sep)].strip() + "…"
    return cut + "…"


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+|(?<=다\.)\s*", text)
    return [p.strip() for p in parts if p.strip()]


def _best_sentence(sentences: list[str], min_len: int = 16) -> str:
    """날짜·한 단어 같은 군더더기 문장을 건너뛰고 내용이 있는 문장을 고릅니다."""
    if not sentences:
        return ""
    good = [s for s in sentences if len(s) >= min_len and not re.fullmatch(r"[\d/\-.\s]*(공개|발표|업데이트|보고)?[\.]?", s)]
    pool = good or sentences
    return max(pool, key=len)


def _pick_score(item: dict) -> float:
    sev = {"urgent": 3.0, "high": 2.0, "medium": 1.0, "low": 0.3}.get(str(item.get("severity", "")).lower(), 0.5)
    cve = str(item.get("cve", ""))
    score = sev * 10.0
    m = re.search(r"CVE-\d{4}-\d{4,}", cve + " " + str(item.get("id", "")) + " " + str(item.get("title", "")))
    if m:
        score += 3.0
    cv = re.search(r"CVSS[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)", cve)
    if cv:
        try:
            score += min(10.0, float(cv.group(1))) * 0.6
        except Exception:
            pass
    if len(str(item.get("example", ""))) > 40:
        score += 1.5
    if "업데이트" in str(item.get("title", "")) or "[업데이트]" in str(item.get("title", "")):
        score -= 2.0
    return score


def build_script_from_briefing(date: str, item: dict) -> dict:
    """data/YYYY-MM-DD.json 의 항목 1건을 6장면 쇼츠 대본으로 변환합니다."""
    sev = str(item.get("severity", "medium")).lower()
    title = re.sub(r"^\[[^\]]+\]\s*", "", str(item.get("title", ""))).strip()
    product = str(item.get("product", "")).strip()
    cve_field = str(item.get("cve", ""))
    m_cve = re.search(r"CVE-\d{4}-\d{4,}", " ".join([cve_field, str(item.get("id", "")), str(item.get("url", ""))]))
    cve_id = m_cve.group(0).upper() if m_cve else "CVE 정보 없음"
    cv = re.search(r"CVSS[^0-9]{0,14}([0-9]+(?:\.[0-9]+)?)", cve_field + " " + str(item.get("summary", "")))
    score = cv.group(1) if cv else "-"
    summary = str(item.get("summary", "")).strip()
    cause = str(item.get("cause", "")).strip()
    example = str(item.get("example", "")).strip()
    fix = str(item.get("fix", "")).strip()
    action = str(item.get("action", "")).strip()
    url = str(item.get("url", "")).strip()

    sum_s = _sentences(summary) or [summary]
    cause_s = _sentences(cause) or [cause]
    ex_s = _sentences(example) or [example]
    fix_s = _sentences(fix) or [fix]
    sum_best = _best_sentence(sum_s)
    cause_best = _best_sentence(cause_s)
    ex_best = _best_sentence(ex_s)
    fix_best = _best_sentence(fix_s)

    headline = _shorten(title, 32)
    hook_head = headline.replace(" ", "\n", 1) if len(headline) > 16 else headline

    rows = []
    if sum_best:
        rows.append({"chip": "요약", "tone": "ok", "text": _shorten(sum_best, 58)})
    if ex_best:
        rows.append({"chip": "주의", "tone": "bad", "text": "**" + _shorten(ex_best, 48) + "**"})

    points = []
    for s in ex_s:
        if len(s) < 16:
            continue
        points.append(_shorten(s, 74))
        if len(points) >= 2:
            break
    if not points:
        points = [_shorten(ex_best or cause_best, 74)]

    items = []
    for s in fix_s:
        if len(s) < 12:
            continue
        if len(items) >= 3:
            break
        items.append(_shorten(s, 56))
    if action:
        if len(items) < 3:
            items.insert(0, "**" + _shorten(action, 48) + "**")
        else:
            items[-1] = "**" + _shorten(action, 48) + "**"

    # 자동 변환 대본은 숏츠(60초 이하)에 맞도록 나레이션을 짧게 유지합니다.
    narration_hook = f"오늘의 보안 이슈, {_shorten(title, 34)}."
    narration_analogy = _shorten(sum_best, 52)
    narration_punch = _shorten(cause_best, 52)
    narration_cve = f"실제 취약점은 {cve_id}, 씨브이에스에스 {score}입니다."
    narration_action = _shorten(fix_best or action, 52)

    scenes = [
        {
            "type": "hook", "eyebrow": "오늘의 보안 이슈",
            "headline": hook_head, "sub": _shorten(product, 44),
            "caption": headline, "narration": narration_hook,
        },
        {
            "type": "analogy", "label": "한눈에 정리",
            "headline": "무슨 일이 났는지\n한 문장으로",
            "quote": _shorten(sum_best, 58),
            "rows": rows,
            "caption": _shorten(sum_best, 34),
            "narration": narration_analogy,
        },
        {
            "type": "punchline", "label": "무슨 일이 일어난 걸까",
            "headline": _shorten(cause_best, 32) if cause_best else "원인을 쉽게 짚으면",
            "left_box": {"tag": "사용자 입력", "code": "input"},
            "right_box": {"tag": "서버 처리", "code": "server"},
            "points": points,
            "caption": _shorten(ex_best, 34),
            "narration": narration_punch,
        },
        {
            "type": "cve", "label": "실제 취약점",
            "cve": cve_id, "product": product or "-",
            "score": score, "score_label": "CVSS · " + sev.upper(),
            "plain": _shorten(cause_best, 120),
            "caption": f"{cve_id} · CVSS {score}",
            "narration": narration_cve,
        },
        {
            "type": "action", "label": "지금 이렇게 하세요",
            "headline": "권고 조치 **한눈에**",
            "items": items or ["최신 보안 업데이트 적용"],
            "caption": _shorten(action or fix_best, 34),
            "narration": narration_action,
        },
        {
            "type": "outro", "headline": "매일 아침 **30초 보안**",
            "brand": "security_inform", "line": "매일 아침, 쉬운 비유로 1분 보안!",
            "cta": "팔로우하고 매일 받아보세요",
            "caption": "매일 아침 30초 보안 · security_inform",
            "narration": "매일 아침, 쉬운 비유로 1분 보안. 다음 영상에서 또 만나요.",
        },
    ]

    title_yt = f"{title} #Shorts"
    if len(title_yt) > 100:
        title_yt = title[: 100 - len(" #Shorts")].rstrip() + " #Shorts"
    desc_lines = [summary]
    if action:
        desc_lines.append("✅ 대응: " + action)
    if fix:
        desc_lines.append("🛠 조치: " + fix)
    if url:
        desc_lines.append("📌 출처: " + url)
    desc_lines.append("🛡️ 매일 아침 30초 보안 · security_inform")
    desc_lines.append("#Shorts #보안 #취약점 #CVE #보안뉴스")
    tags = ["보안", "취약점", "CVE", "보안뉴스", "IT상식", "Shorts"]
    if cve_id and cve_id != "CVE 정보 없음":
        tags.insert(2, cve_id)

    return {
        "date": date,
        "source_id": item.get("id", ""),
        "source_url": url,
        "severity": sev,
        "badge": "오늘의 30초 보안",
        "scenes": scenes,
        "metadata": {
            "title": title_yt,
            "description": "\n".join(desc_lines),
            "tags": tags,
            "categoryId": "28",
            "privacyStatus": "private",
        },
    }


def available_dates(script_dir: Path, briefing_dir: Path) -> list[str]:
    dates = set()
    for d in (script_dir, briefing_dir):
        if d.is_dir():
            for p in d.glob("????-??-??.json"):
                dates.add(p.stem)
    return sorted(dates)


def load_script(args) -> tuple[dict, str, Path | None]:
    """returns (script, source_kind, script_path)"""
    script_dir = Path(args.script_dir) if args.script_dir else SHORTS_DIR / "data"
    briefing_dir = Path(args.briefing_dir) if args.briefing_dir else REPO_ROOT / "data"

    if args.script:
        p = Path(args.script)
        if not p.is_file():
            raise SystemExit(f"대본 파일을 찾을 수 없습니다: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, list):  # 브리핑 형식 JSON을 직접 지정한 경우
            item = max(data, key=_pick_score)
            data = build_script_from_briefing(p.stem, item)
        data.setdefault("date", p.stem)
        return data, f"script:{p}", p

    date = args.date
    if not date:
        date = datetime.now(KST).strftime("%Y-%m-%d")
    # 1) 쇼츠 전용 대본
    cand = script_dir / f"{date}.json"
    if cand.is_file():
        return json.loads(cand.read_text(encoding="utf-8")), f"shorts-script:{cand}", cand
    # 2) 일일 브리핑 폴백
    brief = briefing_dir / f"{date}.json"
    if brief.is_file():
        items = json.loads(brief.read_text(encoding="utf-8"))
        if isinstance(items, list) and items:
            item = max(items, key=_pick_score)
            log(f"쇼츠 대본 없음 → 브리핑에서 자동 선택: {item.get('title')} (id={item.get('id')})")
            return build_script_from_briefing(date, item), f"briefing-auto:{brief}", brief
    # 3) 요청 날짜에 아무것도 없으면: 가장 최근 사용 가능한 날짜
    if args.date:
        raise SystemExit(f"{date} 에 해당하는 대본/브리핑 파일이 없습니다: {script_dir}, {briefing_dir}")
    dates = available_dates(script_dir, briefing_dir)
    if not dates:
        raise SystemExit("shorts/data 또는 data/ 에 날짜별 JSON 이 하나도 없습니다.")
    latest = dates[-1]
    log(f"{date} 파일이 없어 가장 최근 날짜 사용: {latest}")
    cand = script_dir / f"{latest}.json"
    if cand.is_file():
        return json.loads(cand.read_text(encoding="utf-8")), f"shorts-script:{cand}", cand
    brief = briefing_dir / f"{latest}.json"
    items = json.loads(brief.read_text(encoding="utf-8"))
    item = max(items, key=_pick_score)
    return build_script_from_briefing(latest, item), f"briefing-auto:{brief}", brief


def normalize_script(script: dict) -> dict:
    script.setdefault("date", datetime.now(KST).strftime("%Y-%m-%d"))
    script.setdefault("severity", "high")
    script.setdefault("badge", "오늘의 30초 보안")
    scenes = script.get("scenes") or []
    if not scenes:
        raise SystemExit("대본에 'scenes' 가 비어 있습니다.")
    meta = script.setdefault("metadata", {})
    meta.setdefault("privacyStatus", "private")
    meta.setdefault("categoryId", "28")
    if not meta.get("title"):
        meta["title"] = f"{script.get('date')} 오늘의 30초 보안 #Shorts"
    if "#Shorts" not in meta["title"]:
        t = meta["title"].strip()
        meta["title"] = (t if len(t) + 8 <= 100 else t[: 100 - 8].rstrip()) + " #Shorts"
    if "#Shorts" not in str(meta.get("description", "")):
        meta["description"] = (str(meta.get("description", "")).rstrip() + "\n\n#Shorts").strip()
    if not meta.get("tags"):
        meta["tags"] = ["보안", "취약점", "CVE", "Shorts"]
    return script


# ----------------------------------------------------------------------------
# 오디오: edge-tts 장면별 합성 + 장면 길이 계산
# ----------------------------------------------------------------------------
async def _tts_generate(scenes_text: list[str], voice: str, rate: str, pitch: str, out_dir: Path) -> list[Path]:
    import edge_tts

    paths = []
    for i, text in enumerate(scenes_text):
        out = out_dir / f"narration_{i + 1:02d}.mp3"
        last_err = None
        for attempt in range(1, 4):
            try:
                comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume="+0%")
                await comm.save(str(out))
                if out.is_file() and out.stat().st_size > 2000:
                    break
            except Exception as e:  # noqa: BLE001
                last_err = e
                await asyncio.sleep(1.5 * attempt)
        else:
            raise RuntimeError(f"edge-tts 합성 실패 (장면 {i + 1}): {last_err}")
        paths.append(out)
    return paths


def build_timeline(scenes: list[dict], audio_path: Path | None, voice: str, rate: str, pitch: str,
                   work_dir: Path) -> tuple[list[float], Path]:
    """장면별 길이(초) 목록과 전체 나레이션 wav 경로를 반환합니다."""
    narrations = [str(sc.get("narration", "")).strip() for sc in scenes]

    if audio_path is not None:
        # ── 폴백: 외부에서 만든 나레이션 파일을 전체 길이에 비례 배분
        full = work_dir / "narration_full.wav"
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio_path),
             "-af", "aformat=channel_layouts=stereo,aresample=44100", "-ar", "44100", "-ac", "2",
             "-c:a", "pcm_s16le", str(full)])
        total = probe_duration(full)
        weights = [max(len(t), 22) for t in narrations]
        wsum = sum(weights)
        durs = []
        acc = 0.0
        for i, w in enumerate(weights):
            if i == len(weights) - 1:
                d = round(total - acc, 3)
            else:
                d = round(total * w / wsum, 2)
                acc += d
            durs.append(max(1.2, d))
        # 마지막 보정
        diff = round(total - sum(durs), 3)
        durs[-1] = round(durs[-1] + diff, 3)
        log(f"외부 오디오 사용: {audio_path} ({total:.2f}s) → 장면 길이 {durs}")
        return durs, full

    # ── edge-tts 로 장면별 음성 합성
    try:
        import edge_tts  # noqa: F401
    except ImportError as e:
        raise SystemExit(
            "edge-tts 가 설치되어 있지 않습니다.\n"
            "  · 설치: pip install -r shorts/requirements.txt\n"
            "  · 또는 이미 만든 나레이션 음성으로 테스트: --audio <mp3|wav>"
        ) from e

    log(f"edge-tts 나레이션 합성 시작 (voice={voice}, rate={rate}, pitch={pitch})")
    narr_files = asyncio.run(_tts_generate(narrations, voice, rate, pitch, work_dir))

    durs: list[float] = []
    scene_wavs: list[Path] = []
    for i, (sc, nf) in enumerate(zip(scenes, narr_files)):
        if narrations[i]:
            narr_d = probe_duration(nf)
            dur = round(AUDIO_LEAD + narr_d + AUDIO_TAIL, 2)
        else:
            dur = 2.2
        durs.append(dur)
        wav = work_dir / f"scene_{i + 1:02d}.wav"
        if narrations[i]:
            af = (f"aformat=channel_layouts=stereo,aresample=44100,"
                  f"adelay={int(round(AUDIO_LEAD * 1000))}:all=1,"
                  f"apad=whole_dur={dur:.3f},atrim=0:{dur:.3f},asetpts=N/SR/TB")
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(nf), "-af", af,
                 "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(wav)])
        else:
            run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                 "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{dur:.3f}",
                 "-c:a", "pcm_s16le", str(wav)])
        scene_wavs.append(wav)

    concat_list = work_dir / "audio_list.txt"
    concat_list.write_text("".join(f"file '{w.resolve()}'\n" for w in scene_wavs), encoding="utf-8")
    full = work_dir / "narration_full.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(concat_list), "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2", str(full)])
    log(f"장면별 길이: {[round(d, 2) for d in durs]} (총 {sum(durs):.2f}s)")
    return durs, full


# ----------------------------------------------------------------------------
# ffmpeg 영상 합성
# ----------------------------------------------------------------------------
def _render_image_clip(spec: dict, out_clip: Path) -> None:
    """이미지 장면 1개를 켄번즈 줌 + 오버레이 합성으로 중간 mp4 로 렌더링합니다.
    (장면을 하나씩 순차 렌더링해 메모리 사용을 낮추고, concat 부담을 줄입니다.)"""
    dur = spec["duration"]
    frames = max(2, int(round(dur * FPS)))
    if spec.get("zoom_in", True):
        z0, z1 = 1.0, 1.0 + IMAGE_ZOOM
    else:
        z0, z1 = 1.0 + IMAGE_ZOOM, 1.0
    denom = max(1, frames - 1)
    zexpr = f"{z0:.4f}{z1 - z0:+.4f}*on/{denom}"
    filt = (
        f"[0:v]scale={W * 2}:{H * 2}:flags=lanczos,setsar=1,"
        f"zoompan=z='{zexpr}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':"
        f"d={frames}:s={W}x{H}:fps={FPS},format=rgba[bg];"
        f"[1:v]fps={FPS},format=rgba,setsar=1[ov];"
        f"[bg][ov]overlay=0:0:format=rgb,fade=t=in:st=0:d=0.12,format=yuv420p[v]"
    )
    run([
        "ffmpeg", "-y", "-loglevel", "error", "-threads", "2",
        "-i", str(spec["image"]),
        "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(spec["overlay"]),
        "-filter_complex", filt, "-map", "[v]",
        "-t", f"{frames / FPS:.3f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "14",
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        str(out_clip),
    ])


def assemble_video(scene_specs: list[dict], bar_png: Path, audio_wav: Path, durations: list[float],
                   out_mp4: Path, work_dir: Path) -> None:
    total = sum(durations)
    # 1) 이미지 장면은 먼저 하나씩 클립으로 렌더 (메모리 절약)
    scene_inputs: list[tuple[str, Path]] = []
    for k, spec in enumerate(scene_specs):
        if spec["kind"] == "image":
            clip = work_dir / f"clip_{k:02d}.mp4"
            _render_image_clip(spec, clip)
            log(f"이미지 장면 클립 {k + 1}/{len(scene_specs)} 렌더 완료 ({clip.name})")
            scene_inputs.append(("clip", clip))
        else:
            scene_inputs.append(("slide", spec["slide"]))

    # 2) 장면 클립/슬라이드 + 진행바 + 음성 합성
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for k, (kind, p) in enumerate(scene_inputs):
        if kind == "clip":
            cmd += ["-i", str(p)]
        else:
            cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{scene_specs[k]['duration']:.3f}", "-i", str(p)]
    n = len(scene_inputs)
    bar_i = n
    cmd += ["-loop", "1", "-framerate", str(FPS), "-i", str(bar_png)]
    audio_i = n + 1
    cmd += ["-i", str(audio_wav)]

    parts = []
    for i in range(n):
        parts.append(f"[{i}:v]fps={FPS},scale={W}:{H}:flags=lanczos,setsar=1,format=rgb24[v{i}]")
    parts.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[base]")
    parts.append(f"[{bar_i}:v]format=rgba,scale={W}:{BAR_H}:flags=lanczos[bar]")
    parts.append(
        f"[base][bar]overlay=x='-W+W*min(1,t/{total:.3f})':y={BAR_Y}:eval=frame,"
        f"fade=t=in:st=0:d=0.18,format=yuv420p[vout]"
    )
    filt = ";".join(parts)

    cmd += [
        "-filter_complex", filt,
        "-map", "[vout]", "-map", f"{audio_i}:a",
        "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    log("ffmpeg 합성 시작 (H.264 + AAC, 1080x1920, faststart)")
    run(cmd)
    log(f"mp4 완성: {out_mp4}")


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="security_inform 30초 보안 Shorts 렌더러 (1080x1920)")
    ap.add_argument("--date", help="YYYY-MM-DD (기본: 오늘 KST, 없으면 최근 파일)")
    ap.add_argument("--script", help="쇼츠 대본 JSON 경로 직접 지정")
    ap.add_argument("--script-dir", default=None, help="쇼츠 대본 폴더 (기본 shorts/data)")
    ap.add_argument("--briefing-dir", default=None, help="브리핑 폴더 (기본 data)")
    ap.add_argument("--out-dir", default=str(SHORTS_DIR / "out"), help="출력 폴더 (기본 shorts/out)")
    ap.add_argument("--out", default=None, help="최종 mp4 경로 직접 지정 (out-dir 보다 우선)")
    ap.add_argument("--voice", default="ko-KR-InJoonNeural", help="edge-tts 목소리 (기본 ko-KR-InJoonNeural)")
    ap.add_argument("--rate", default=DEFAULT_RATE, help="말하기 속도 (기본 +14%%, 예: +8%%)")
    ap.add_argument("--pitch", default="+0Hz", help="음높이 (예: +0Hz)")
    ap.add_argument("--audio", default=None, help="edge-tts 대신 사용할 나레이션 음성 파일 (mp3/wav)")
    ap.add_argument("--font", default=None, help="한글 폰트 파일 경로")
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--keep-temp", action="store_true", help="작업용 중간 파일 유지")
    args = ap.parse_args()

    # 필수 도구 확인
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            print(f"오류: {tool} 이(가) 설치되어 있지 않습니다.", file=sys.stderr)
            return 2

    font_path, font_index = find_font(args.font)
    log(f"한글 폰트: {font_path} (index={font_index})")
    bank = FontBank(font_path, font_index)

    script, source_kind, script_path = load_script(args)
    script = normalize_script(script)
    scenes = script["scenes"]
    date = script.get("date") or args.date or datetime.now(KST).strftime("%Y-%m-%d")
    log(f"대본 소스: {source_kind} · 날짜: {date} · 장면 {len(scenes)}개")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = out_dir / "_work"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    # 1) 오디오 + 장면 길이
    audio_arg = Path(args.audio) if args.audio else None
    if audio_arg and not audio_arg.is_file():
        print(f"오류: --audio 파일이 없습니다: {audio_arg}", file=sys.stderr)
        return 2
    durations, full_wav = build_timeline(scenes, audio_arg, args.voice, args.rate, args.pitch, work_dir)

    # 2) 슬라이드 / 이미지 오버레이 렌더링
    scene_specs: list[dict] = []
    zoom_flip = 0
    for i, sc in enumerate(scenes, start=1):
        img_path = resolve_scene_image(sc, script_path)
        dur = durations[i - 1]
        if img_path is not None:
            ov_png = work_dir / f"overlay_{i:02d}.png"
            make_image_overlay(sc, i, len(scenes), bank, script, ov_png)
            zoom_in = (zoom_flip % 2 == 0)
            zoom_flip += 1
            scene_specs.append({"kind": "image", "image": img_path, "overlay": ov_png,
                                "duration": dur, "zoom_in": zoom_in})
            preview_png = frames_dir / f"slide_{i:02d}.png"
            compose_image_preview(img_path, ov_png, preview_png, zoom=1.04)
            log(f"장면 {i}/{len(scenes)} ({sc.get('type')}) 이미지+오버레이 완료 "
                f"({img_path.name}, zoom {'in' if zoom_in else 'out'})")
        else:
            png = work_dir / f"slide_{i:02d}.png"
            render_slide(sc, i, len(scenes), bank, script, png)
            scene_specs.append({"kind": "slide", "slide": png, "duration": dur})
            shutil.copyfile(png, frames_dir / f"slide_{i:02d}.png")
            log(f"슬라이드 {i}/{len(scenes)} ({sc.get('type')}) 완료")

    bar_png = work_dir / "progress_bar.png"
    make_progress_bar().save(bar_png)

    # 3) mp4 합성
    out_mp4 = Path(args.out) if args.out else out_dir / "short.mp4"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    assemble_video(scene_specs, bar_png, full_wav, durations, out_mp4, work_dir)

    # 4) 검증 + metadata.json
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,sample_rate,channels:format=duration,size",
         "-of", "json", str(out_mp4)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    info = json.loads(res.stdout or "{}")
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), {})
    duration_sec = round(float(info.get("format", {}).get("duration", sum(durations))), 2)
    size_bytes = int(info.get("format", {}).get("size", 0))

    meta_src = dict(script.get("metadata", {}))
    metadata = {
        "date": date,
        "sourceId": script.get("source_id", ""),
        "sourceUrl": script.get("source_url", ""),
        "title": meta_src.get("title"),
        "description": meta_src.get("description"),
        "tags": meta_src.get("tags", []),
        "categoryId": str(meta_src.get("categoryId", "28")),
        "privacyStatus": meta_src.get("privacyStatus", "private"),
        "videoFile": str(out_mp4.name),
        "durationSec": duration_sec,
        "width": v.get("width"),
        "height": v.get("height"),
        "videoCodec": v.get("codec_name"),
        "audioCodec": a.get("codec_name"),
        "pixFmt": v.get("pix_fmt"),
        "sizeBytes": size_bytes,
        "voice": args.voice if not audio_arg else "external-audio",
        "sceneDurations": [round(d, 2) for d in durations],
        "generatedAt": datetime.now(KST).isoformat(timespec="seconds"),
    }
    meta_path = out_dir / "metadata.json"
    meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if not args.keep_temp:
        shutil.rmtree(work_dir, ignore_errors=True)

    log(f"완료! {out_mp4} ({v.get('width')}x{v.get('height')}, {duration_sec}s, "
        f"{v.get('codec_name')}+{a.get('codec_name')}, {size_bytes / 1024 / 1024:.1f}MB)")
    log(f"메타데이터: {meta_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
