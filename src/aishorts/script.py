"""台本(YAML/JSON)の読み込みと検証。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml


class ScriptError(ValueError):
    """台本の書き方が正しくないときのエラー。"""


# VOICEVOX の話者 ID とクレジット表記(ノーマル)。他の話者は台本の voice.credit で明示する。
SPEAKER_CREDITS = {2: "四国めたん", 3: "ずんだもん", 8: "春日部つむぎ"}
DEFAULT_SPEAKER = 3


MOTIONS = ("zoom-in", "zoom-out", "pan-left", "pan-right")
TRANSITIONS = ("fade", "slideleft", "slideright", "slideup", "slidedown", "wipeleft", "dissolve")


@dataclass
class Scene:
    title: str
    text: str
    image: Path | None = None  # 背景の写真(任意)。なければグラデーション
    motion: str | None = None  # 写真のゆっくりした動き。省略すると場面ごとに順番に変える
    transition: str | None = None  # この場面に入るときの切り替え。省略すると順番に変える


@dataclass
class Voice:
    speaker: int = DEFAULT_SPEAKER
    speed: float = 1.0
    credit: str | None = None  # 例: "VOICEVOX:ずんだもん"

    def credit_text(self) -> str:
        if self.credit:
            return self.credit
        name = SPEAKER_CREDITS.get(self.speaker)
        if name is None:
            raise ScriptError(
                f"話者 ID {self.speaker} のクレジット名が不明です。台本の voice.credit に「VOICEVOX:話者名」を書いてください"
            )
        return f"VOICEVOX:{name}"


@dataclass
class Script:
    title: str
    scenes: list[Scene]
    voice: Voice = field(default_factory=Voice)
    hook: str = ""  # 最初に大きく出す一言(任意)

    @property
    def total_chars(self) -> int:
        return sum(len(s.text) for s in self.scenes)


def parse_script(data: object, base_dir: str | Path | None = None) -> Script:
    if not isinstance(data, dict):
        raise ScriptError("台本のトップは「キー: 値」の形式にしてください")
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ScriptError("title(動画のタイトル)が必要です")
    raw_scenes = data.get("scenes")
    if not isinstance(raw_scenes, list) or not raw_scenes:
        raise ScriptError("scenes(場面のリスト)が1つ以上必要です")
    scenes: list[Scene] = []
    for i, s in enumerate(raw_scenes, 1):
        if not isinstance(s, dict):
            raise ScriptError(f"scenes[{i}] は「title / text」を持つ形式にしてください")
        text = s.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ScriptError(f"scenes[{i}] に text(読み上げる文章)が必要です")
        image = _parse_image(s.get("image"), base_dir, i)
        motion = s.get("motion")
        if motion is not None and motion not in MOTIONS:
            raise ScriptError(f"scenes[{i}] の motion は {' / '.join(MOTIONS)} のどれかにしてください")
        transition = s.get("transition")
        if transition is not None and transition not in TRANSITIONS:
            raise ScriptError(f"scenes[{i}] の transition は {' / '.join(TRANSITIONS)} のどれかにしてください")
        scenes.append(Scene(title=str(s.get("title", "")).strip(), text=text.strip(),
                            image=image, motion=motion, transition=transition))
    v = data.get("voice") or {}
    if not isinstance(v, dict):
        raise ScriptError("voice は「speaker / speed / credit」を持つ形式にしてください")
    speed = float(v.get("speed", 1.0))
    if not 0.5 <= speed <= 2.0:
        raise ScriptError("voice.speed は 0.5〜2.0 の範囲にしてください")
    voice = Voice(speaker=int(v.get("speaker", DEFAULT_SPEAKER)), speed=speed, credit=v.get("credit"))
    return Script(title=title.strip(), scenes=scenes, voice=voice, hook=str(data.get("hook", "")).strip())


def _parse_image(value: object, base_dir: str | Path | None, index: int) -> Path | None:
    """image は台本からの相対パス。ファイルがなければ日本語で指摘する(黙ってグラデーションにはしない)。"""
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ScriptError(f"scenes[{index}] の image は写真のファイル名(文字列)にしてください")
    path = Path(value)
    if not path.is_absolute() and base_dir is not None:
        path = Path(base_dir) / path
    if base_dir is not None and not path.is_file():
        raise ScriptError(f"scenes[{index}] の写真が見つかりません: {value}(台本のあるフォルダからの相対パスで書きます)")
    return path


def load_script(path: str | Path) -> Script:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    try:
        data = json.loads(text) if p.suffix.lower() == ".json" else yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as e:
        raise ScriptError(f"台本を読み込めません: {e}") from e
    return parse_script(data, base_dir=p.resolve().parent)
