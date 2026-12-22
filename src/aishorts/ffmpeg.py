"""FFmpeg のコマンド組み立てと実行。"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

FPS = 30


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
