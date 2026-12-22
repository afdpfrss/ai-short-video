import shutil
import subprocess

import pytest

from aishorts import ffmpeg
from aishorts.build import scene_motion, scene_spans, scene_transition
from aishorts.ffmpeg import CaptionClip, SceneClip
from aishorts.render import FONT_PATH, H, W
from aishorts.script import parse_script
from aishorts.timing import Caption, build_captions, schedule

HAS_FFMPEG = bool(shutil.which("ffmpeg") or shutil.os.path.exists("/opt/homebrew/bin/ffmpeg"))


def _clips():
    scenes = [
        SceneClip("bg0.jpg", 0.0, 4.0, "zoom-in", "fade", "c0.png"),
        SceneClip("bg1.jpg", 4.0, 3.0, "pan-left", "slideleft", "c1.png"),
        SceneClip("bg2.jpg", 7.0, 2.0, "zoom-out", "slideup", "c2.png"),
    ]
    caps = [CaptionClip("t0.png", 0.0, 2.0), CaptionClip("t1.png", 2.0, 4.0), CaptionClip("t2.png", 4.0, 9.0)]
    return scenes, caps


def test_motion_filter_zoom_pan():
    assert "z='1+0.18*on/90'" in ffmpeg.motion_filter("zoom-in", 90)
    assert "z='1.18-0.18*on/90'" in ffmpeg.motion_filter("zoom-out", 90)
    pan = ffmpeg.motion_filter("pan-right", 90)
    assert "z='1.15'" in pan and "x='(iw-iw/zoom)*on/90'" in pan and "d=90" in pan and "s=1080x1920" in pan
    with pytest.raises(ValueError):
        ffmpeg.motion_filter("spin", 10)


def test_clip_frames_adds_overlap_except_last():
    assert ffmpeg.clip_frames(4.0, False) == int((4.0 + ffmpeg.TRANSITION_SEC) * 30)
    assert ffmpeg.clip_frames(4.0, True) == 120


def test_filter_graph_has_xfade_at_scene_starts_and_all_overlays():
    scenes, caps = _clips()
    graph, next_input = ffmpeg.build_motion_filter(scenes, caps, total=9.0, base_input=3)
    assert graph.count("xfade=") == 2
    assert "xfade=transition=slideleft:duration=0.5:offset=4.000" in graph
    assert "xfade=transition=slideup:duration=0.5:offset=7.000" in graph
    # 土台 1 + 場面の見出し 3 + 字幕 3 + 進行バー 1 の重ね合わせ
    assert graph.count("overlay=") == 1 + 3 + 3 + 1 + 1  # 最後の +1 は進行バーの帯どうし
    assert "fade=t=in:st=2.000" in graph and "[vout]" in graph
    assert next_input == 3 + 1 + 3 + 3 + 2  # 背景3 + 土台 + 見出し3 + 字幕3 + 進行バー2 の次


def test_single_scene_has_no_xfade():
    graph, _ = ffmpeg.build_motion_filter(
        [SceneClip("a.jpg", 0, 3, "zoom-in", "fade", "c.png")], [CaptionClip("t.png", 0, 3)], total=3.0, base_input=1)
    assert "xfade" not in graph


def test_command_inputs_and_audio_map():
    scenes, caps = _clips()
    cmd = ffmpeg.build_motion_command(scenes=scenes, captions=caps, base_image="base.png", out_path="o.mp4",
                                      total=9.0, audio_path="a.wav", ffmpeg="ffmpeg", darken=0.3)
    assert cmd.count("-i") == 3 + 1 + 3 + 3 + 2 + 1
    assert "drawbox" in cmd[cmd.index("-filter_complex") + 1]
    assert cmd[cmd.index("-map", cmd.index("-map") + 1) + 1] == "12:a"
    silent = ffmpeg.build_motion_command(scenes=scenes, captions=caps, base_image="base.png", out_path="o.mp4", total=9.0)
    assert "-an" in silent and "aac" not in silent and "drawbox" not in silent[silent.index("-filter_complex") + 1]


def test_scene_spans_cover_whole_video():
    s = parse_script({"title": "t", "scenes": [{"text": "あ。い。"}, {"text": "う。"}, {"text": "え。"}]})
    caps = build_captions(s)
    total = schedule(caps, [1.0] * len(caps))
    spans = scene_spans(s, caps, total)
    assert spans[0][0] == 0.0
    assert sum(d for _, d in spans) == pytest.approx(total)
    assert spans[1][0] == pytest.approx(spans[0][0] + spans[0][1])


def test_default_motion_and_transition_vary_and_can_be_overridden():
    s = parse_script({"title": "t", "scenes": [{"text": "あ。"}, {"text": "い。"}, {"text": "う。", "motion": "pan-right", "transition": "wipeleft"}]})
    assert scene_motion(s, 0) != scene_motion(s, 1)
    assert scene_motion(s, 2) == "pan-right" and scene_transition(s, 2) == "wipeleft"


@pytest.mark.skipif(not FONT_PATH.exists(), reason="フォント未取得")
def test_overlays_are_transparent_and_full_size():
    from aishorts.render import render_base_overlay, render_caption_overlay, render_scene_card
    for img in (render_caption_overlay("こんにちは。"), render_base_overlay("題", "VOICEVOX:ずんだもん"), render_scene_card(0, 2, "見出し")):
        assert img.size == (W, H) and img.mode == "RGBA"
        assert img.getpixel((5, H // 2))[3] == 0  # 端は透明(背景が見える)
        assert img.getchannel("A").getbbox() is not None  # 何かは描かれている


def test_photo_background_is_covered_and_scaled(tmp_path):
    from PIL import Image
    from aishorts.render import background_image
    p = tmp_path / "wide.jpg"
    Image.new("RGB", (400, 200), (200, 10, 10)).save(p)
    bg = background_image(0, p, scale=2)
    assert bg.size == (W * 2, H * 2) and bg.getpixel((10, 10))[0] > 150
    assert background_image(0, None).size == (W, H)  # 写真なし → グラデーション


@pytest.mark.skipif(not (HAS_FFMPEG and FONT_PATH.exists()), reason="ffmpeg かフォントなし")
def test_end_to_end_motion_with_photo(tmp_path):
    """写真つきの動画を作り、長さ・サイズ・背景が実際に動いていること(同じ場面の2つの時刻で画面が違う)を確かめる。"""
    from PIL import Image
    from aishorts.build import build_video
    ph = []
    for i, c in enumerate([(200, 60, 60), (60, 60, 200)]):
        im = Image.new("RGB", (1600, 1000), c)
        for x in range(0, 1600, 100):  # 縞模様(動きが画素の違いになる)
            im.paste((255, 255, 255), (x, 0, x + 20, 1000))
        p = tmp_path / f"p{i}.jpg"
        im.save(p)
        ph.append(p)
    s = parse_script({"title": "テスト", "scenes": [
        {"title": "一", "text": "こんにちは、これは長めの一つ目の場面です。", "image": "p0.jpg", "motion": "pan-right"},
        {"title": "二", "text": "つぎの場面です。", "image": "p1.jpg", "transition": "slideleft"}]}, base_dir=tmp_path)
    out = tmp_path / "m.mp4"
    res = build_video(s, out, voice=False, log=lambda *_: None)
    assert res["mode"] == "motion"
    ff = ffmpeg.find_ffmpeg()
    probe = subprocess.run([ff.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "stream=width,height:format=duration",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout
    assert "1080,1920" in probe
    assert float(probe.split()[-1]) == pytest.approx(res["duration"], abs=0.2)
    def frame(t):
        f = tmp_path / f"f{t}.png"
        subprocess.run([ff, "-v", "error", "-y", "-ss", str(t), "-i", str(out), "-frames:v", "1", str(f)], check=True)
        return Image.open(f).convert("L").crop((0, 1500, 1080, 1800)).tobytes()  # 字幕のない下の部分
    assert frame(0.3) != frame(1.6)


@pytest.mark.skipif(not (HAS_FFMPEG and FONT_PATH.exists()), reason="ffmpeg かフォントなし")
def test_simple_mode_still_builds(tmp_path):
    from aishorts.build import build_video
    s = parse_script({"title": "t", "scenes": [{"text": "こんにちは。"}, {"text": "さようなら。"}]})
    res = build_video(s, tmp_path / "s.mp4", voice=False, simple=True, log=lambda *_: None)
    assert res["mode"] == "simple" and (tmp_path / "s.mp4").stat().st_size > 1000
