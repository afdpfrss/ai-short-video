"""台本 → 音声 → フレーム → 動画 の組み立て。"""
from __future__ import annotations

import tempfile
from pathlib import Path

from . import ffmpeg, timing, voicevox
from .render import render_frame
from .script import Script
from .timing import Caption


def plan(script: Script, durations: list[float] | None = None) -> tuple[list[Caption], float]:
    """字幕と時間割りを作る。durations がなければ音声なし用の見積もり。"""
    caps = timing.build_captions(script)
    if durations is None:
        durations = [timing.estimate_silent_duration(c.text) - timing.PAUSE for c in caps]
    total = timing.schedule(caps, durations)
    return caps, total


def build_video(
    script: Script,
    out_path: str | Path,
    *,
    voice: bool = True,
    engine_url: str = voicevox.DEFAULT_URL,
    keep_dir: str | Path | None = None,
    log=print,
) -> dict:
    """動画を作り、結果(長さなど)を返す。"""
    caps = timing.build_captions(script)
    wavs: list[bytes] = []
    if voice:
        if not voicevox.is_available(engine_url):
            raise voicevox.VoicevoxError(
                f"VOICEVOX ENGINE({engine_url})に接続できません。scripts/voicevox_up.sh で起動するか、--no-voice で字幕のみにしてください"
            )
        log(f"音声を作成中({len(caps)} 件)...")
        for c in caps:
            wavs.append(voicevox.synthesize(c.text, script.voice.speaker, script.voice.speed, engine_url))
        durations = [voicevox.wav_info(w)[3] for w in wavs]
        credit = script.voice.credit_text()
    else:
        durations = [timing.estimate_silent_duration(c.text) - timing.PAUSE for c in caps]
        credit = None
    total = timing.schedule(caps, durations)
    warn = timing.length_warning(total)
    if warn:
        log("注意: " + warn)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    work = Path(keep_dir) if keep_dir else Path(tempfile.mkdtemp(prefix="aishorts-"))
    work.mkdir(parents=True, exist_ok=True)
    try:
        cache: dict = {}
        items: list[tuple[str, float]] = []
        n_scenes = len(script.scenes)
        log(f"フレームを描画中({len(caps)} 枚)...")
        for i, c in enumerate(caps):
            img = render_frame(
                scene=c.scene, scene_count=n_scenes, scene_title=script.scenes[c.scene].title,
                caption=c.text, video_title=script.title, progress=(c.start + c.duration) / total,
                credit=credit, bg_cache=cache,
            )
            p = work / f"frame_{i:03d}.png"
            img.save(p)
            items.append((p.name, c.duration))
        (work / "frames.txt").write_text(ffmpeg.concat_list(items), encoding="utf-8")
        audio = None
        if voice:
            audio = work / "audio.wav"
            audio.write_bytes(voicevox.concat_wavs(wavs, timing.PAUSE))
        cmd = ffmpeg.build_command(
            frames_list=work / "frames.txt", out_path=out_path.resolve(),
            audio_path=audio.name if audio else None, ffmpeg=ffmpeg.find_ffmpeg(),
        )
        log("FFmpeg で動画を組み立て中...")
        import subprocess  # cwd を作業フォルダにして相対パスを解決する
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=work)
        if r.returncode != 0:
            raise RuntimeError(f"ffmpeg が失敗しました:\n{r.stderr[-1500:]}")
        result = {"duration": total, "captions": len(caps), "voice": voice, "path": str(out_path), "warning": warn}
        return result
    finally:
        if keep_dir is None:
            import shutil
            shutil.rmtree(work, ignore_errors=True)
