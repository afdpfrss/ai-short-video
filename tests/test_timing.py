import pytest

from aishorts import timing
from aishorts.script import parse_script


def test_split_by_sentence():
    assert timing.split_caption("あいう。えおか!") == ["あいう。", "えおか!"]


def test_split_long_sentence_at_comma():
    out = timing.split_caption("あいうえおかきくけこ、さしすせそたちつてと、なにぬねの。", max_chars=12)
    assert out == ["あいうえおかきくけこ、", "さしすせそたちつてと、", "なにぬねの。"]
    assert all(len(c) <= 12 for c in out)


def test_split_without_punctuation_is_balanced():
    out = timing.split_caption("あ" * 25, max_chars=10)
    assert "".join(out) == "あ" * 25
    assert all(len(c) <= 9 for c in out) and len(out) == 3


def test_text_is_never_lost():
    text = "今日は、育て方の3つのコツを紹介するのだ。まずは水やり。土の表面が乾いてから、鉢の底から水が出るまでたっぷりあげるのだ。"
    assert "".join(timing.split_caption(text)) == text


def test_schedule_is_contiguous():
    caps = [timing.Caption(0, "a"), timing.Caption(0, "b"), timing.Caption(1, "c")]
    total = timing.schedule(caps, [1.0, 2.0, 1.5], pause=0.25)
    assert [c.start for c in caps] == [0.0, 1.25, 3.5]
    assert caps[-1].end == pytest.approx(total) == pytest.approx(5.25)


def test_schedule_length_mismatch():
    with pytest.raises(ValueError):
        timing.schedule([timing.Caption(0, "a")], [1.0, 2.0])


def test_silent_duration_has_minimum():
    assert timing.estimate_silent_duration("あ") == timing.MIN_CAPTION_SEC
    assert timing.estimate_silent_duration("あ" * 12) == pytest.approx(2.0)


def test_length_warning():
    assert timing.length_warning(20) and "短め" in timing.length_warning(20)
    assert timing.length_warning(60) and "長め" in timing.length_warning(60)
    assert timing.length_warning(38) is None


def test_estimate_scales_with_speed():
    s = parse_script({"title": "t", "scenes": [{"text": "あ" * 100}]})
    assert timing.estimate_total(s, speed=2.0) < timing.estimate_total(s, speed=1.0)
