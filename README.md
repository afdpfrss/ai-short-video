# AI ショート動画の自動生成(aishorts)

台本(YAML/JSON)から、音声・字幕・背景つきの縦型ショート動画(1080x1920、30〜45 秒)を自動で組み立てる Python の CLI です。YouTube ショート・TikTok・Instagram リールの量産を想定した見本で、**有料 API は使いません(費用ゼロ)**。

![プレビュー](docs/preview.gif)

| 音声あり(導入) | 音声あり(場面2) | 音声あり(場面4) | 字幕のみモード |
|---|---|---|---|
| ![](docs/images/frame-4.jpg) | ![](docs/images/frame-15.jpg) | ![](docs/images/frame-26.jpg) | ![](docs/images/frame-silent.jpg) |

- サンプル動画(音声あり・38 秒・写真背景+動き。README 用に 720x1280 へ縮小・約 3.4MB): [docs/sample.mp4](docs/sample.mp4)
- サンプル動画(字幕のみ・32 秒): [docs/sample_silent.mp4](docs/sample_silent.mp4)
- 写真は [Pexels](https://www.pexels.com/)(商用無料)。撮影者は [CREDITS.md](CREDITS.md)

## こんな業務・ご依頼に

- 「毎日の豆知識・商品紹介・ニュース解説のショート動画を、台本さえ書けば自動で作れるようにしたい」
- 「ChatGPT / Claude で書いた台本から、動画までを一気通貫で自動化したい(編集ソフトを触りたくない)」
- 「ナレーション・字幕つきの縦型動画を、無料の音声合成とオープンソースだけで量産する仕組みが欲しい」

## アピールする技術

| 技術 | この作品での使いどころ |
|---|---|
| Python 3(CLI / argparse) | `aishorts check / build / still` の3コマンド。エラーは日本語で、終了コードで返す |
| FFmpeg(filter_complex) | 背景の写真にゆっくりしたズーム・パン(zoompan)、場面の切り替え(xfade: フェード・スライド・ワイプ)、字幕のフェードイン+スライド、のびる進行バーを、1本のフィルタグラフで合成。H.264 + AAC・縦型 1080x1920 |
| VOICEVOX ENGINE(Docker・HTTP API) | 字幕1枚ごとに音声を合成。実際の音声の長さを字幕の表示時間に使う |
| Pillow(画像の自動生成) | 写真の縦型への切り出し、グラデーション背景(写真がない場面用)、縁取り字幕・場面の見出しを透明 PNG で描画。日本語の折り返し(禁則・行の長さをそろえる)も実装 |
| 台本のデータ設計(YAML/JSON) | AI に書かせやすい形式と、入力の検証(足りない項目は日本語で指摘) |
| AI との連携 | 台本を AI に書かせるプロンプト例を同梱([prompts/script_prompt.md](prompts/script_prompt.md)) |
| pytest | 台本の読み込み・字幕の時間割り・ffmpeg コマンド・描画・動画の書き出しまでテスト |

## 機能一覧

- 台本の読み込みと検証(YAML / JSON)。話者・速度・クレジットの指定
- 字幕の自動分割(文末 → 読点 → 均等割り)。1枚 22 文字以内
- 字幕ごとに音声を作り、**音声の長さに合わせて字幕を表示**(ずれない)
- 音声なし(字幕のみ)モード: VOICEVOX が使えない環境向け。文字数から表示時間を計算
- **背景の写真**: 台本の場面ごとに `image:` で写真を指定(台本からの相対パス)。指定しない場面は、色の違うグラデーション背景
- **写真のゆっくりしたズーム・パン(Ken Burns)**: `motion:`(zoom-in / zoom-out / pan-left / pan-right)。省略すると場面ごとに順番に変わる
- **場面の切り替え**: `transition:`(fade / slideleft / slideright / slideup / slidedown / wipeleft / dissolve)。省略すると順番に変わる
- **字幕のアニメーション**: 字幕は下からふわっと上がりながらフェードイン。場面の見出しもフェード、進行バーは時間に合わせてのびる
- 写真の上でも読めるよう、写真は少し暗くし、字幕には半透明の帯と縁取りをつける
- `--simple` で、動きなし(字幕ごとの静止画をつなぐだけ)の速いモードにもできる
- 場面の見出し、場面番号
- VOICEVOX の利用規約に沿ったクレジット表記を動画内に自動で入れる(例「VOICEVOX:ずんだもん」)
- 長さが 30〜45 秒から外れると警告(作る前の目安も `check` で表示)

## 使い方

必要なもの: Python 3.10 以上、FFmpeg、(音声ありの場合)Docker。

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
sh scripts/download_font.sh        # Noto Sans JP(SIL OFL)を fonts/ に取得

aishorts check examples/sample.yaml                          # 字幕の割り振りと長さの目安
aishorts build examples/sample_silent.json --no-voice        # 字幕のみ(Docker 不要)。写真+動きつき(約 40 秒かかる)

sh scripts/voicevox_up.sh                                    # VOICEVOX ENGINE(CPU 版)を起動
aishorts build examples/sample.yaml -o out/sample.mp4        # 音声あり
sh scripts/voicevox_down.sh                                  # 終わったら停止
```

台本の形式(`examples/sample.yaml`):

```yaml
title: 観葉植物を枯らさない3つのコツ
voice: {speaker: 3, speed: 1.1}     # 3 = ずんだもん(ノーマル)
scenes:
  - title: コツその1
    image: photos/water.jpg     # 背景の写真(省略するとグラデーション)
    motion: zoom-in             # 省略可: 写真の動き
    transition: slideleft       # 省略可: この場面に入るときの切り替え
    text: まずは水やり。土の表面が乾いてから、鉢の底から水が出るまでたっぷりあげるのだ。
```

台本は [prompts/script_prompt.md](prompts/script_prompt.md) のプロンプトで AI に書かせられます。サンプルの題材とアプリは架空のもので、内容の正確さは保証しません。

## 構成

```
src/aishorts/
  script.py    台本の読み込みと検証(dataclass)
  timing.py    字幕の分割・時間割り・長さの警告
  voicevox.py  VOICEVOX の HTTP API と WAV の連結(標準ライブラリのみ)
  render.py    Pillow で背景(写真の切り出し/グラデーション)と、字幕・見出しの透明 PNG を描画
  ffmpeg.py    ffmpeg コマンドの組み立て(zoompan・xfade・overlay のフィルタグラフ)
  build.py     台本 → 音声 → フレーム → 動画
  cli.py       コマンドライン
tests/  examples/  prompts/  scripts/  docs/
```

設計の要点: 字幕1枚=音声1クリップにして、音声の実測の長さをそのまま時間割りに使う(音声と字幕が必ずそろう)。動画は「場面ごとの背景」「字幕・見出しの透明 PNG」「開始・終了時刻」を ffmpeg の filter_complex に渡して合成します(背景は zoompan で動かし、xfade でつなぎ、字幕は overlay の式でスライド)。動画編集ソフトも重いライブラリも不要です。時間割りは Python で計算するので、フィルタグラフ自体もテストできます。

## テスト

```bash
pytest -q     # 47 件
```

台本の検証、字幕分割(文字が欠けないこと)、時間割り、WAV の連結、ffmpeg コマンド、フレーム描画(サイズ・折り返し)、CLI のエラー表示、字幕のみ動画の書き出し(1080x1920 を ffprobe で確認)に加え、台本の写真・動き・切り替えの検証(ファイルがなければ日本語で指摘)、フィルタグラフ(xfade の時刻・入力の数・音声の番号)、透明オーバーレイ、写真つき動画の書き出し(長さと、同じ場面の中で画面が実際に動くこと)を確かめています。VOICEVOX を使った音声あり動画は、実際に Docker で起動して `docs/sample.mp4` を生成しました(テストは Docker 不要で動きます)。

## ライセンス・クレジット

- コード: 閲覧のみ・無断利用禁止(`LICENSE`、著作者 Suno12)
- 音声: [VOICEVOX](https://voicevox.hiroshiba.jp/)(VOICEVOX ENGINE は LGPL v3 / 別ライセンスあり)。動画内に **「VOICEVOX:ずんだもん」** のクレジットを表示しています。音声を使った動画を公開するときは、各キャラクターの利用規約を確認し、クレジット表記をしてください。
- フォント: [Noto Sans JP](https://fonts.google.com/noto/specimen/Noto+Sans+JP)(SIL Open Font License 1.1。`fonts/OFL.txt`)。フォント本体はリポジトリに含めず、`scripts/download_font.sh` で取得します。
- 写真: [Pexels](https://www.pexels.com/)(Pexels License・商用無料)。撮影者と写真ページは [CREDITS.md](CREDITS.md)。BGM は使っていません。写真なしの場面はプログラムで描いたグラデーションです。

## 制作について

個人制作(Suno12)です。設計・実装に Claude Code(AI)を活用しています。サンプルの台本・題材は架空です。ご依頼はクラウドワークス / ランサーズ / ココナラの Suno12 までお願いします。
