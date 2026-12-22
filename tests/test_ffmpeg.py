import shutil
import subprocess
import wave

import pytest

from aishorts import ffmpeg, voicevox


def test_concat_list_repeats_last_file():
    txt = ffmpeg.concat_list([("a.png", 1.5), ("b.png", 2.0)])
    assert txt.splitlines() == ["file 'a.png'", "duration 1.500", "file 'b.png'", "duration 2.000", "file 'b.png'"]


def test_command_with_audio():
    cmd = ffmpeg.build_command(frames_list="f.txt", out_path="o.mp4", audio_path="a.wav", ffmpeg="ffmpeg")
    assert cmd[0] == "ffmpeg" and cmd[-1] == "o.mp4"
    assert cmd.count("-i") == 2 and "aac" in cmd and "-an" not in cmd
    vf = cmd[cmd.index("-vf") + 1]
    assert "scale=1080:1920" in vf and "format=yuv420p" in vf


def test_command_without_audio():
    cmd = ffmpeg.build_command(frames_list="f.txt", out_path="o.mp4")
    assert cmd.count("-i") == 1 and "-an" in cmd and "aac" not in cmd


def _wav(frames: int, rate=24000) -> bytes:
    import io
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"\x01\x00" * frames)
    return b.getvalue()


def test_concat_wavs_adds_pause():
    out = voicevox.concat_wavs([_wav(24000), _wav(12000)], pause=0.5)
    assert voicevox.wav_info(out)[3] == pytest.approx(1.0 + 0.5 + 0.5 + 0.5)


def test_concat_wavs_rejects_mixed_format():
    with pytest.raises(ValueError):
        voicevox.concat_wavs([_wav(100, 24000), _wav(100, 16000)], pause=0)


@pytest.mark.skipif(not (shutil.which("ffmpeg") or shutil.os.path.exists("/opt/homebrew/bin/ffmpeg")), reason="ffmpeg なし")
def test_end_to_end_silent(tmp_path):
    from aishorts.build import build_video
    from aishorts.render import FONT_PATH
    from aishorts.script import parse_script
    if not FONT_PATH.exists():
        pytest.skip("フォント未取得")
    s = parse_script({"title": "テスト", "scenes": [{"title": "一", "text": "こんにちは。"}, {"title": "二", "text": "さようなら。"}]})
    out = tmp_path / "o.mp4"
    res = build_video(s, out, voice=False, log=lambda *_: None)
    assert out.exists() and out.stat().st_size > 1000
    probe = subprocess.run([ffmpeg.find_ffmpeg().replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout
    assert "1080,1920" in probe
    assert res["duration"] == pytest.approx(2 * (1.2 + 0.25) + 0, abs=0.9)  # 1.2 秒の最短表示 + 間
