"""FFmpeg のコマンド組み立てと実行。"""
from __future__ import annotations

import math
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

FPS = 30
TRANSITION_SEC = 0.5  # 場面の切り替えにかける時間
CAPTION_IN = 0.22  # 字幕が出るまでの時間(フェード+下からスライド)
CAPTION_SLIDE = 36  # 字幕が下から上がってくる距離(px)


def find_ffmpeg() -> str:
    path = shutil.which("ffmpeg") or ("/opt/homebrew/bin/ffmpeg" if Path("/opt/homebrew/bin/ffmpeg").exists() else None)
    if not path:
        raise RuntimeError("ffmpeg が見つかりません(brew install ffmpeg など)")
    return path


def concat_list(items: list[tuple[str, float]]) -> str:
    """concat demuxer 用のリスト。最後のファイルは仕様上もう一度書く必要がある。"""
    lines = []
    for path, dur in items:
        lines.append(f"file '{path}'")
        lines.append(f"duration {dur:.3f}")
    lines.append(f"file '{items[-1][0]}'")
    return "\n".join(lines) + "\n"


def build_command(
    *,
    frames_list: str | Path,
    out_path: str | Path,
    audio_path: str | Path | None = None,
    ffmpeg: str = "ffmpeg",
    fps: int = FPS,
) -> list[str]:
    """縦型 1080x1920 / H.264 / yuv420p(YouTube ショート・TikTok・Instagram で扱える形式)。"""
    cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(frames_list)]
    if audio_path:
        cmd += ["-i", str(audio_path)]
    cmd += [
        "-vf", f"scale=1080:1920,fps={fps},format=yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "23",
        "-movflags", "+faststart",
    ]
    if audio_path:
        cmd += ["-c:a", "aac", "-b:a", "128k", "-shortest"]
    else:
        cmd += ["-an"]
    cmd.append(str(out_path))
    return cmd


def run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg が失敗しました:\n{r.stderr[-1500:]}")


# ---------------------------------------------------------------------------
# 動きのある動画(背景の Ken Burns + 場面の切り替え + 字幕のアニメーション)
# ---------------------------------------------------------------------------

@dataclass
class SceneClip:
    image: str  # 背景の画像(拡大済み)
    start: float  # 動画の中で、この場面が始まる時刻
    duration: float  # この場面の長さ(次の場面が始まるまで)
    motion: str  # zoom-in / zoom-out / pan-left / pan-right
    transition: str  # この場面に入るときの切り替え(最初の場面では使わない)
    card: str  # 場面の見出しの透明 PNG


@dataclass
class CaptionClip:
    image: str  # 字幕の透明 PNG
    start: float
    end: float


def motion_filter(motion: str, frames: int, fps: int = FPS) -> str:
    """zoompan フィルタ。on は出力フレームの番号。ズームは 1.0↔1.18 倍、パンは 1.15 倍のまま左右に動かす。"""
    n = max(frames, 2)
    centre_x, centre_y = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
    if motion == "zoom-in":
        z, x, y = f"1+0.18*on/{n}", centre_x, centre_y
    elif motion == "zoom-out":
        z, x, y = f"1.18-0.18*on/{n}", centre_x, centre_y
    elif motion == "pan-left":
        z, x, y = "1.15", f"(iw-iw/zoom)*(1-on/{n})", centre_y
    elif motion == "pan-right":
        z, x, y = "1.15", f"(iw-iw/zoom)*on/{n}", centre_y
    else:
        raise ValueError(f"未対応の motion: {motion}")
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s=1080x1920:fps={fps}"


def clip_frames(duration: float, is_last: bool, fps: int = FPS) -> int:
    """背景クリップのフレーム数。最後以外は、次の場面に重なる切り替えの分だけ長くする。"""
    return math.ceil((duration + (0 if is_last else TRANSITION_SEC)) * fps)


def build_motion_filter(
    scenes: list[SceneClip], captions: list[CaptionClip], *, total: float, base_input: int,
    fps: int = FPS, darken: float = 0.0,
) -> tuple[str, int]:
    """filter_complex 文字列を作る。入力の並び: 背景 N 個 → 土台 → 場面の見出し N 個 → 字幕 M 個。
    戻り値: (フィルタ文字列, 次に使える入力の番号 = 音声の入力番号)。映像はラベル [vout] に出る。"""
    n = len(scenes)
    parts: list[str] = []
    for i, sc in enumerate(scenes):
        frames = clip_frames(sc.duration, i == n - 1, fps)
        parts.append(f"[{i}:v]scale=2160:3840,{motion_filter(sc.motion, frames, fps)},setsar=1,format=yuv420p[bg{i}]")
    cur = "bg0"
    for i in range(1, n):
        out = f"x{i}"
        parts.append(
            f"[{cur}][bg{i}]xfade=transition={scenes[i].transition}:duration={TRANSITION_SEC}:offset={scenes[i].start:.3f}[{out}]")
        cur = out
    # 最後まで画面を保つ(切り替えのフレーム数の端数ぶん)+ 暗くして字幕を読みやすくする
    chain = f"[{cur}]tpad=stop_mode=clone:stop_duration=1"
    if darken > 0:
        chain += f",drawbox=x=0:y=0:w=iw:h=ih:color=black@{darken}:t=fill"
    parts.append(chain + "[v0]")
    cur = "v0"
    # 土台(タイトル・クレジット・進行バーの枠)
    parts.append(f"[{cur}][{base_input}:v]overlay=0:0:format=auto[v1]")
    cur = "v1"
    # 進行バー(時間に合わせてのびる)。入力の最後(字幕のあと)に透明な帯と白い帯があり、
    # 白い帯を左から右へ滑らせて、透明な帯の中だけ見せる
    bar_input = base_input + 1 + n + len(captions)
    parts.append(
        f"[{bar_input}:v]format=rgba[track];[{bar_input + 1}:v]format=rgba[white];"
        f"[track][white]overlay=x='-960+960*t/{total:.3f}':y=0:format=auto[strip]")
    parts.append(f"[{cur}][strip]overlay=x=60:y=70:format=auto[v2]")
    cur = "v2"
    k = base_input + 1
    stage = 3
    for i, sc in enumerate(scenes):
        end = scenes[i + 1].start if i + 1 < n else total
        label = f"c{i}"
        fade_out = max(sc.start, end - 0.2)
        parts.append(
            f"[{k}:v]format=rgba,setpts=PTS-STARTPTS+{sc.start:.3f}/TB,"
            f"fade=t=in:st={sc.start:.3f}:d=0.3:alpha=1,fade=t=out:st={fade_out:.3f}:d=0.2:alpha=1[{label}]")
        out = f"v{stage}"
        slide = f"-30*pow(max(0,1-(t-{sc.start:.3f})/0.3),2)"
        parts.append(
            f"[{cur}][{label}]overlay=x=0:y='{slide}':enable='between(t,{sc.start:.3f},{end:.3f})':format=auto[{out}]")
        cur, k, stage = out, k + 1, stage + 1
    for j, c in enumerate(captions):
        label = f"t{j}"
        fade_out = max(c.start, c.end - 0.1)
        parts.append(
            f"[{k}:v]format=rgba,setpts=PTS-STARTPTS+{c.start:.3f}/TB,"
            f"fade=t=in:st={c.start:.3f}:d={CAPTION_IN}:alpha=1,fade=t=out:st={fade_out:.3f}:d=0.1:alpha=1[{label}]")
        out = f"v{stage}"
        slide = f"{CAPTION_SLIDE}*pow(max(0,1-(t-{c.start:.3f})/{CAPTION_IN}),2)"
        parts.append(
            f"[{cur}][{label}]overlay=x=0:y='{slide}':enable='between(t,{c.start:.3f},{c.end:.3f})':format=auto[{out}]")
        cur, k, stage = out, k + 1, stage + 1
    parts.append(f"[{cur}]format=yuv420p[vout]")
    return ";".join(parts), k + 2  # k, k+1 は進行バー用の入力


def build_motion_command(
    *, scenes: list[SceneClip], captions: list[CaptionClip], base_image: str, out_path: str | Path,
    total: float, audio_path: str | Path | None = None, ffmpeg: str = "ffmpeg", fps: int = FPS,
    darken: float = 0.0,
) -> list[str]:
    """背景(写真/グラデーション)に動きをつけ、場面を切り替え、字幕を重ねて H.264 の縦型動画にする。"""
    cmd = [ffmpeg, "-y"]
    for sc in scenes:
        cmd += ["-i", sc.image]
    cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{total:.3f}", "-i", base_image]
    # 重ねる画像は、出ている時間だけ読み込む(全体の長さぶん読むと遅い)
    for i, sc in enumerate(scenes):
        end = scenes[i + 1].start if i + 1 < len(scenes) else total
        cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{max(end - sc.start, 0.1) + 0.1:.3f}", "-i", sc.card]
    for c in captions:
        cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{max(c.end - c.start, 0.1) + 0.1:.3f}", "-i", c.image]
    for color in ("black@0.0", "white"):  # 進行バー用(透明な帯・白い帯)
        cmd += ["-f", "lavfi", "-i", f"color=c={color}:s=960x12:r={fps}:d={total:.3f}"]
    graph, next_input = build_motion_filter(
        scenes, captions, total=total, base_input=len(scenes), fps=fps, darken=darken)
    if audio_path:
        cmd += ["-i", str(audio_path)]
    cmd += ["-filter_complex", graph, "-map", "[vout]"]
    if audio_path:
        cmd += ["-map", f"{next_input}:a", "-c:a", "aac", "-b:a", "128k"]
    else:
        cmd += ["-an"]
    cmd += [
        "-r", str(fps), "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-movflags", "+faststart",
        str(out_path),
    ]
    return cmd
