"""Pillow で縦型フレーム(背景・タイトル・字幕・クレジット)を描く。"""
from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FONT_PATH = Path(__file__).resolve().parents[2] / "fonts" / "NotoSansJP.ttf"

# 場面ごとに順番に使うグラデーション(上色, 下色)
PALETTES = [
    ((30, 64, 175), (124, 58, 237)),
    ((190, 24, 93), (249, 115, 22)),
    ((4, 120, 87), (14, 165, 233)),
    ((88, 28, 135), (219, 39, 119)),
    ((15, 23, 42), (51, 65, 85)),
]


class FontMissing(RuntimeError):
    pass


def load_font(size: int, weight: int = 700, path: Path | None = None) -> ImageFont.FreeTypeFont:
    p = path or FONT_PATH
    if not p.exists():
        raise FontMissing(f"フォントがありません: {p}\nscripts/download_font.sh で Noto Sans JP を取得してください")
    f = ImageFont.truetype(str(p), size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:  # 可変フォントでない場合はそのまま使う
        pass
    return f


def gradient(top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    col = Image.new("RGB", (1, H))
    px = col.load()
    for y in range(H):
        t = y / (H - 1)
        px[0, y] = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    return col.resize((W, H))


def background(scene: int) -> Image.Image:
    top, bottom = PALETTES[scene % len(PALETTES)]
    img = gradient(top, bottom).convert("RGBA")
    rnd = random.Random(scene * 7919 + 13)  # 場面ごとに同じ模様になる
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(9):
        r = rnd.randint(120, 380)
        x, y = rnd.randint(-100, W + 100), rnd.randint(-100, H + 100)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rnd.randint(14, 36)))
    for _ in range(4):
        x, y = rnd.randint(0, W - 300), rnd.randint(0, H - 300)
        s = rnd.randint(160, 300)
        d.rounded_rectangle([x, y, x + s, y + s], radius=40, fill=(255, 255, 255, rnd.randint(10, 24)))
    return Image.alpha_composite(img, layer)


def wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int, balance: bool = True) -> list[str]:
    """折り返し、行数が同じまま各行の長さをそろえる(最後の行に1〜2文字だけ残るのを防ぐ)。"""
    lines = _wrap(text, font, max_width)
    if not balance or len(lines) < 2:
        return lines
    lo, hi = 1, max_width
    while lo < hi:
        mid = (lo + hi) // 2
        if len(_wrap(text, font, mid)) <= len(lines):
            hi = mid
        else:
            lo = mid + 1
    return _wrap(text, font, hi)


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """文字幅で折り返す(日本語は文字単位)。行頭に来てはいけない記号は前の行に残す。"""
    no_head = set("、。,.!?!?)」』)]ー")
    lines: list[str] = []
    cur = ""
    for ch in text:
        if cur and font.getlength(cur + ch) > max_width and ch not in no_head:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def _centered(d: ImageDraw.ImageDraw, y: int, line: str, font, fill, stroke=0, stroke_fill=None) -> int:
    w = d.textlength(line, font=font)
    d.text(((W - w) / 2, y), line, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return font.size


def render_frame(
    *,
    scene: int,
    scene_count: int,
    scene_title: str,
    caption: str,
    video_title: str,
    progress: float,
    credit: str | None,
    font_path: Path | None = None,
    bg_cache: dict[int, Image.Image] | None = None,
) -> Image.Image:
    bg = (bg_cache or {}).get(scene) or background(scene)
    if bg_cache is not None:
        bg_cache[scene] = bg
    # 半透明の図形は別レイヤーに描いて重ねる(RGBA に直接描くと透過にならないため)
    f_cap = load_font(84, 900, font_path)
    lines = wrap(caption, f_cap, W - 180)
    line_h = 124
    cy = 960 - len(lines) * line_h // 2
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.rounded_rectangle([60, 70, W - 60, 82], radius=6, fill=(255, 255, 255, 80))
    od.rounded_rectangle([40, cy - 50, W - 40, cy + len(lines) * line_h + 30], radius=48, fill=(0, 0, 0, 110))
    img = Image.alpha_composite(bg, ov)
    d = ImageDraw.Draw(img)

    # 上: 進行バー
    d.rounded_rectangle([60, 70, 60 + max(12, int((W - 120) * progress)), 82], radius=6, fill=(255, 255, 255, 255))

    # 動画タイトル(小)
    f_small = load_font(40, 500, font_path)
    t_lines = wrap(video_title, f_small, W - 160)[:2]
    y = 120
    for ln in t_lines:
        _centered(d, y, ln, f_small, (255, 255, 255, 220))
        y += 56

    # 場面タイトル(ピル)
    if scene_title:
        f_pill = load_font(56, 800, font_path)
        tw = d.textlength(scene_title, font=f_pill)
        x0 = (W - tw) / 2 - 44
        d.rounded_rectangle([x0, 330, x0 + tw + 88, 330 + 110], radius=55, fill=(255, 255, 255, 235))
        d.text((x0 + 44, 330 + 20), scene_title, font=f_pill, fill=PALETTES[scene % len(PALETTES)][0])
        _centered(d, H - 130, f"{scene + 1} / {scene_count}", f_small, (255, 255, 255, 200))

    # 字幕(中央、縁取り付き)
    y = cy
    for ln in lines:
        _centered(d, y, ln, f_cap, (255, 255, 255, 255), stroke=6, stroke_fill=(20, 20, 40, 255))
        y += line_h

    # 下: クレジット
    if credit:
        f_credit = load_font(38, 500, font_path)
        _centered(d, H - 200, credit, f_credit, (255, 255, 255, 230))
    return img.convert("RGB")
