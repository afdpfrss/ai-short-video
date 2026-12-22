"""VOICEVOX ENGINE の HTTP API で音声を作る(標準ライブラリのみ)。"""
from __future__ import annotations

import io
import json
import urllib.error
import urllib.parse
import urllib.request
import wave

DEFAULT_URL = "http://127.0.0.1:50021"


class VoicevoxError(RuntimeError):
    pass


def _request(url: str, data: bytes | None = None, timeout: float = 60) -> bytes:
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise VoicevoxError(f"VOICEVOX ENGINE({url.split('?')[0]})に接続できません: {e}") from e


def is_available(base_url: str = DEFAULT_URL) -> bool:
    try:
        urllib.request.urlopen(base_url + "/version", timeout=3).read()
        return True
    except Exception:
        return False


def synthesize(text: str, speaker: int, speed: float = 1.0, base_url: str = DEFAULT_URL) -> bytes:
    """テキストから WAV のバイト列を返す。"""
    q = urllib.parse.urlencode({"text": text, "speaker": speaker})
    query = json.loads(_request(f"{base_url}/audio_query?{q}", data=b""))
    query["speedScale"] = speed
    query["prePhonemeLength"] = 0.05
    query["postPhonemeLength"] = 0.05
    return _request(f"{base_url}/synthesis?speaker={speaker}", data=json.dumps(query).encode())


def wav_info(wav_bytes: bytes) -> tuple[int, int, int, float]:
    """(チャンネル数, サンプル幅, サンプルレート, 秒数)"""
    with wave.open(io.BytesIO(wav_bytes)) as w:
        return w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes() / w.getframerate()


def concat_wavs(wavs: list[bytes], pause: float) -> bytes:
    """同じ形式の WAV をつなぎ、各クリップの後ろに pause 秒の無音を入れる。"""
    if not wavs:
        raise ValueError("音声がありません")
    out = io.BytesIO()
    params = None
    with wave.open(out, "wb") as dst:
        for b in wavs:
            with wave.open(io.BytesIO(b)) as src:
                p = (src.getnchannels(), src.getsampwidth(), src.getframerate())
                if params is None:
                    params = p
                    dst.setnchannels(p[0]); dst.setsampwidth(p[1]); dst.setframerate(p[2])
                elif p != params:
                    raise ValueError("WAV の形式がそろっていません")
                dst.writeframes(src.readframes(src.getnframes()))
                dst.writeframes(b"\x00" * (int(p[2] * pause) * p[0] * p[1]))
    return out.getvalue()
