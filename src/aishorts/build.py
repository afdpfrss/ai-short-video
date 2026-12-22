"""台本 → 音声 → フレーム → 動画 の組み立て。"""
from __future__ import annotations

import tempfile
from pathlib import Path

from . import ffmpeg, timing, voicevox
from .render import (DARKEN, BG_SCALE, background_image, render_base_overlay, render_caption_overlay,
                     render_frame, render_scene_card)
from .script import Script
from .timing import Caption


def plan(script: Script, durations: list[float] | None = None) -> tuple[list[Caption], float]:
    """字幕と時間割りを作る。durations がなければ音声なし用の見積もり。"""
    caps = timing.build_captions(script)
    if durations is None:
        durations = [timing.estimate_silent_duration(c.text) - timing.PAUSE for c in caps]
    total = timing.schedule(caps, durations)
    return caps, total


DEFAULT_MOTIONS = ("zoom-in", "pan-left", "zoom-out", "pan-right")
DEFAULT_TRANSITIONS = ("fade", "slideleft", "slideup", "fade")


def scene_motion(script: Script, i: int) -> str:
    return script.scenes[i].motion or DEFAULT_MOTIONS[i % len(DEFAULT_MOTIONS)]


def scene_transition(script: Script, i: int) -> str:
    return script.scenes[i].transition or DEFAULT_TRANSITIONS[i % len(DEFAULT_TRANSITIONS)]


def scene_spans(script: Script, caps: list[Caption], total: float) -> list[tuple[float, float]]:
    """各場面の (開始, 長さ)。場面の最初の字幕が始まる時刻から、次の場面の最初の字幕まで。"""
    starts: list[float] = []
    for i in range(len(script.scenes)):
        starts.append(next(c.start for c in caps if c.scene == i))
    ends = starts[1:] + [total]
    return [(s, e - s) for s, e in zip(starts, ends)]


def build_video(
    script: Script,
    out_path: str | Path,
    *,
    voice: bool = True,
    engine_url: str = voicevox.DEFAULT_URL,
    keep_dir: str | Path | None = None,
    simple: bool = False,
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
        audio = None
        if voice:
            audio = work / "audio.wav"
            audio.write_bytes(voicevox.concat_wavs(wavs, timing.PAUSE))
        if simple:
            cmd = _simple_command(script, caps, credit, total, work, out_path, audio, log)
        else:
            cmd = _motion_command(script, caps, credit, total, work, out_path, audio, log)
        log("FFmpeg で動画を組み立て中...")
        import subprocess  # cwd を作業フォルダにして相対パスを解決する
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=work)
        if r.returncode != 0:
            raise RuntimeError(f"ffmpeg が失敗しました:\n{r.stderr[-1500:]}")
        result = {"duration": total, "captions": len(caps), "voice": voice, "mode": "simple" if simple else "motion", "path": str(out_path), "warning": warn}
        return result
    finally:
        if keep_dir is None:
            import shutil
            shutil.rmtree(work, ignore_errors=True)


def _simple_command(script, caps, credit, total, work, out_path, audio, log) -> list[str]:
    """静止画モード: 字幕ごとの静止画を順に見せるだけ(動きなし。速い)。"""
    cache: dict = {}
    items: list[tuple[str, float]] = []
    log(f"フレームを描画中({len(caps)} 枚)...")
    for i, c in enumerate(caps):
        img = render_frame(
            scene=c.scene, scene_count=len(script.scenes), scene_title=script.scenes[c.scene].title,
            caption=c.text, video_title=script.title, progress=(c.start + c.duration) / total,
            credit=credit, bg_cache=cache, photo=script.scenes[c.scene].image,
        )
        p = work / f"frame_{i:03d}.png"
        img.save(p)
        items.append((p.name, c.duration))
    (work / "frames.txt").write_text(ffmpeg.concat_list(items), encoding="utf-8")
    return ffmpeg.build_command(
        frames_list=work / "frames.txt", out_path=Path(out_path).resolve(),
        audio_path=audio.name if audio else None, ffmpeg=ffmpeg.find_ffmpeg(),
    )


def _motion_command(script, caps, credit, total, work, out_path, audio, log) -> list[str]:
    """動きモード: 背景(写真 or グラデーション)を Ken Burns で動かし、場面を切り替え、字幕をアニメーションさせる。"""
    n = len(script.scenes)
    spans = scene_spans(script, caps, total)
    log(f"背景と字幕の画像を作成中(場面 {n}・字幕 {len(caps)})...")
    clips: list[ffmpeg.SceneClip] = []
    for i, sc in enumerate(script.scenes):
        bg = background_image(i, sc.image, BG_SCALE)
        bg_path = work / f"bg_{i}.jpg"
        bg.save(bg_path, quality=92)
        card = work / f"card_{i}.png"
        render_scene_card(i, n, sc.title).save(card)
        clips.append(ffmpeg.SceneClip(
            image=bg_path.name, start=spans[i][0], duration=spans[i][1], motion=scene_motion(script, i),
            transition=scene_transition(script, i), card=card.name))
    base = work / "base.png"
    render_base_overlay(script.title, credit).save(base)
    cap_clips: list[ffmpeg.CaptionClip] = []
    for j, c in enumerate(caps):
        p = work / f"cap_{j:03d}.png"
        render_caption_overlay(c.text).save(p)
        cap_clips.append(ffmpeg.CaptionClip(image=p.name, start=c.start, end=c.end))
    # 写真があるときだけ暗くする(グラデーションは元から暗めの色)
    return ffmpeg.build_motion_command(
        scenes=clips, captions=cap_clips, base_image=base.name, out_path=Path(out_path).resolve(),
        total=total, audio_path=audio.name if audio else None, ffmpeg=ffmpeg.find_ffmpeg(),
        darken=DARKEN if any(sc.image for sc in script.scenes) else 0.0,
    )
