"""コマンドライン: aishorts build / check"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import timing
from .build import build_video, plan
from .render import FontMissing, render_frame
from .script import ScriptError, load_script
from .voicevox import DEFAULT_URL, VoicevoxError


def cmd_check(args) -> int:
    script = load_script(args.script)
    caps, total = plan(script)
    print(f"タイトル: {script.title}")
    print(f"場面: {len(script.scenes)} / 字幕: {len(caps)} 枚 / 文字数: {script.total_chars}")
    print(f"長さの目安(音声あり): {timing.estimate_total(script):.1f} 秒 / 音声なし: {total:.1f} 秒")
    for c in caps:
        print(f"  [{c.start:5.1f}s] 場面{c.scene + 1}: {c.text}")
    w = timing.length_warning(timing.estimate_total(script))
    if w:
        print("注意: " + w)
    return 0


def cmd_build(args) -> int:
    script = load_script(args.script)
    out = args.output or Path("out") / (Path(args.script).stem + ".mp4")
    res = build_video(script, out, voice=not args.no_voice, engine_url=args.engine_url, keep_dir=args.keep_dir, simple=args.simple)
    print(f"完成: {res['path']}({res['duration']:.1f} 秒、字幕 {res['captions']} 枚、{'音声あり' if res['voice'] else '字幕のみ'}、{'静止画' if res['mode'] == 'simple' else '動きあり'})")
    return 0


def cmd_still(args) -> int:
    script = load_script(args.script)
    caps, total = plan(script)
    i = min(max(args.index, 0), len(caps) - 1)
    c = caps[i]
    img = render_frame(
        scene=c.scene, scene_count=len(script.scenes), scene_title=script.scenes[c.scene].title,
        caption=c.text, video_title=script.title, progress=(c.end) / total,
        credit=None if args.no_voice else script.voice.credit_text(), photo=script.scenes[c.scene].image,
    )
    img.save(args.output)
    print(f"保存: {args.output}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aishorts", description="台本から縦型ショート動画(1080x1920)を作ります")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("check", help="台本を検証して、字幕の割り振りと長さの目安を表示")
    p.add_argument("script")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("build", help="動画を作る")
    p.add_argument("script")
    p.add_argument("-o", "--output")
    p.add_argument("--no-voice", action="store_true", help="音声なし(字幕のみ)で作る")
    p.add_argument("--engine-url", default=DEFAULT_URL)
    p.add_argument("--simple", action="store_true", help="動きなし(字幕ごとの静止画をつなぐだけ。速い)")
    p.add_argument("--keep-dir", help="中間ファイル(フレーム画像・音声)を残すフォルダ")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("still", help="字幕1枚分の静止画を出力")
    p.add_argument("script")
    p.add_argument("-o", "--output", default="still.png")
    p.add_argument("-i", "--index", type=int, default=0)
    p.add_argument("--no-voice", action="store_true")
    p.set_defaults(func=cmd_still)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except (ScriptError, VoicevoxError, FontMissing, RuntimeError, FileNotFoundError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
