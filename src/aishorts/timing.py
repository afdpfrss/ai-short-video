"""字幕の分割と時間割り。"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .script import Script

MAX_CHARS = 22  # 字幕1枚あたりの最大文字数
PAUSE = 0.25  # 字幕と字幕の間の無音(秒)
SILENT_CPS = 6.0  # 音声なしモード: 1秒あたりに読める文字数
MIN_CAPTION_SEC = 1.2
SPEECH_CPS = 5.6  # 長さの目安: 速さ 1.0 で 1 秒あたりに読める文字数(実測にもとづく)
TARGET_MIN, TARGET_MAX = 30.0, 45.0

_SENTENCE_END = re.compile(r"(?<=[。!?!?])")
_SOFT_BREAK = re.compile(r"(?<=[、,])")


@dataclass
class Caption:
    scene: int  # 0 始まりの場面番号
    text: str
    start: float = 0.0
    duration: float = 0.0

    @property
    def end(self) -> float:
        return self.start + self.duration


def _balanced(part: str, max_chars: int) -> list[str]:
    """長すぎる塊を、なるべく同じ長さで分ける。"""
    n = -(-len(part) // max_chars)
    size = -(-len(part) // n)
    return [part[i:i + size] for i in range(0, len(part), size)]


def split_caption(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    """文末(。!?)で区切り、1文が長ければ読点でまとめ直し、それでも長ければ均等に分ける。"""
    out: list[str] = []
    for sentence in filter(None, _SENTENCE_END.split(text.replace("\n", ""))):
        sentence = sentence.strip()
        if len(sentence) <= max_chars:
            out.append(sentence)
            continue
        buf = ""
        for clause in filter(None, _SOFT_BREAK.split(sentence)):
            if len(clause) > max_chars:
                if buf:
                    out.append(buf)
                    buf = ""
                out.extend(_balanced(clause, max_chars))
            elif len(buf) + len(clause) <= max_chars:
                buf += clause
            else:
                out.append(buf)
                buf = clause
        if buf:
            out.append(buf)
    return out


def build_captions(script: Script, max_chars: int = MAX_CHARS) -> list[Caption]:
    caps: list[Caption] = []
    for i, scene in enumerate(script.scenes):
        for t in split_caption(scene.text, max_chars):
            caps.append(Caption(scene=i, text=t))
    return caps


def estimate_silent_duration(text: str) -> float:
    return max(MIN_CAPTION_SEC, len(text) / SILENT_CPS)


def schedule(captions: list[Caption], durations: list[float], pause: float = PAUSE) -> float:
    """各字幕に開始時刻と表示時間(音声の長さ+間)を入れ、全体の長さを返す。"""
    if len(captions) != len(durations):
        raise ValueError("字幕と長さの数が合いません")
    t = 0.0
    for cap, d in zip(captions, durations):
        cap.start = t
        cap.duration = d + pause
        t += cap.duration
    return t


def estimate_total(script: Script, speed: float | None = None) -> float:
    """音声を作る前の長さの目安(秒)。"""
    caps = build_captions(script)
    sp = speed if speed is not None else script.voice.speed
    return sum(len(c.text) / (SPEECH_CPS * sp) + PAUSE for c in caps)


def length_warning(total: float) -> str | None:
    if total < TARGET_MIN:
        return f"動画が {total:.1f} 秒で短めです(目安 {TARGET_MIN:.0f}〜{TARGET_MAX:.0f} 秒)。台本を増やしてください"
    if total > TARGET_MAX:
        return f"動画が {total:.1f} 秒で長めです(目安 {TARGET_MIN:.0f}〜{TARGET_MAX:.0f} 秒)。台本を減らしてください"
    return None
