from pathlib import Path

from aishorts.cli import main

EX = Path(__file__).resolve().parents[1] / "examples"


def test_check_ok(capsys):
    assert main(["check", str(EX / "sample.yaml")]) == 0
    out = capsys.readouterr().out
    assert "字幕" in out and "場面1" in out


def test_missing_file_returns_error(capsys):
    assert main(["check", "nope.yaml"]) == 1
    assert "エラー" in capsys.readouterr().err


def test_build_voice_without_engine_gives_clear_error(capsys, tmp_path):
    rc = main(["build", str(EX / "sample.yaml"), "-o", str(tmp_path / "x.mp4"), "--engine-url", "http://127.0.0.1:9"])
    assert rc == 1
    assert "VOICEVOX" in capsys.readouterr().err
