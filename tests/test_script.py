import json

import pytest

from aishorts.script import ScriptError, load_script, parse_script

VALID = {"title": "t", "scenes": [{"title": "a", "text": "こんにちは。"}]}


def test_parse_minimal():
    s = parse_script(VALID)
    assert s.title == "t" and len(s.scenes) == 1
    assert s.voice.speaker == 3 and s.voice.credit_text() == "VOICEVOX:ずんだもん"


@pytest.mark.parametrize("bad", [
    [],
    {"scenes": [{"text": "a"}]},
    {"title": "t"},
    {"title": "t", "scenes": []},
    {"title": "t", "scenes": [{"title": "x", "text": "  "}]},
    {"title": "t", "scenes": [{"text": "a"}], "voice": {"speed": 5}},
])
def test_invalid_scripts(bad):
    with pytest.raises(ScriptError):
        parse_script(bad)


def test_unknown_speaker_needs_credit():
    s = parse_script({**VALID, "voice": {"speaker": 99}})
    with pytest.raises(ScriptError):
        s.voice.credit_text()
    s = parse_script({**VALID, "voice": {"speaker": 99, "credit": "VOICEVOX:テスト"}})
    assert s.voice.credit_text() == "VOICEVOX:テスト"


def test_load_yaml_and_json(tmp_path):
    y = tmp_path / "a.yaml"
    y.write_text("title: T\nscenes:\n  - title: s\n    text: 本文です。\n", encoding="utf-8")
    j = tmp_path / "a.json"
    j.write_text(json.dumps(VALID, ensure_ascii=False), encoding="utf-8")
    assert load_script(y).scenes[0].text == "本文です。"
    assert load_script(j).title == "t"


def test_broken_yaml(tmp_path):
    p = tmp_path / "x.yaml"
    p.write_text("title: [", encoding="utf-8")
    with pytest.raises(ScriptError):
        load_script(p)


def test_bundled_examples_load():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "examples"
    for f in root.iterdir():
        assert load_script(f).scenes
