import pytest

from aishorts.render import FONT_PATH, H, W, render_frame, wrap

pytestmark = pytest.mark.skipif(not FONT_PATH.exists(), reason="フォント未取得(scripts/download_font.sh)")


def test_frame_size_and_credit():
    img = render_frame(scene=0, scene_count=3, scene_title="見出し", caption="こんにちは。", video_title="題",
                       progress=0.5, credit="VOICEVOX:ずんだもん")
    assert img.size == (W, H) and img.mode == "RGB"


def test_wrap_balances_and_keeps_text():
    from aishorts.render import load_font
    f = load_font(84)
    t = "空気がよどむと、虫やカビが出やすくなるのだ。"
    lines = wrap(t, f, W - 180)
    assert "".join(lines) == t and len(lines) >= 2
    assert min(len(l) for l in lines) >= 3
    assert all(f.getlength(l) <= W - 180 for l in lines)
    assert not any(l[0] in "、。" for l in lines)


def test_different_scenes_have_different_backgrounds():
    a = render_frame(scene=0, scene_count=2, scene_title="", caption="あ", video_title="t", progress=0, credit=None)
    b = render_frame(scene=1, scene_count=2, scene_title="", caption="あ", video_title="t", progress=0, credit=None)
    assert a.tobytes() != b.tobytes()
