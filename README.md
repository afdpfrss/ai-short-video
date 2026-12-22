# AI ショート動画の自動生成(aishorts)

台本(YAML/JSON)から、音声・字幕・背景つきの縦型ショート動画(1080x1920、30〜45 秒)を自動で組み立てる Python の CLI です。YouTube ショート・TikTok・Instagram リールの量産を想定した見本で、**有料 API は使いません(費用ゼロ)**。

![プレビュー](docs/preview.gif)

| 音声あり(場面2) | 音声あり(場面4) | 字幕のみモード |
|---|---|---|
| ![](docs/images/frame-1.png) | ![](docs/images/frame-2.png) | ![](docs/images/frame-silent.png) |

- サンプル動画(音声あり・38 秒・約 1.2MB): [docs/sample.mp4](docs/sample.mp4)
- サンプル動画(字幕のみ・32 秒): [docs/sample_silent.mp4](docs/sample_silent.mp4)

## こんな業務・ご依頼に

- 「毎日の豆知識・商品紹介・ニュース解説のショート動画を、台本さえ書けば自動で作れるようにしたい」
- 「ChatGPT / Claude で書いた台本から、動画までを一気通貫で自動化したい(編集ソフトを触りたくない)」
- 「ナレーション・字幕つきの縦型動画を、無料の音声合成とオープンソースだけで量産する仕組みが欲しい」

## アピールする技術

| 技術 | この作品での使いどころ |
|---|---|
| Python 3(CLI / argparse) | `aishorts check / build / still` の3コマンド。エラーは日本語で、終了コードで返す |
| FFmpeg | 画像列(concat demuxer)と音声を、H.264 + AAC・縦型 1080x1920 のファイルに組み立て |
| VOICEVOX ENGINE(Docker・HTTP API) | 字幕1枚ごとに音声を合成。実際の音声の長さを字幕の表示時間に使う |
| Pillow(画像の自動生成) | グラデーション背景・図形・縁取り字幕・進行バーをプログラムで描画。日本語の折り返し(禁則・行の長さをそろえる)も実装 |
| 台本のデータ設計(YAML/JSON) | AI に書かせやすい形式と、入力の検証(足りない項目は日本語で指摘) |
| AI との連携 | 台本を AI に書かせるプロンプト例を同梱([prompts/script_prompt.md](prompts/script_prompt.md)) |
| pytest | 台本の読み込み・字幕の時間割り・ffmpeg コマンド・描画・動画の書き出しまでテスト |

## 機能一覧

- 台本の読み込みと検証(YAML / JSON)。話者・速度・クレジットの指定
- 字幕の自動分割(文末 → 読点 → 均等割り)。1枚 22 文字以内
- 字幕ごとに音声を作り、**音声の長さに合わせて字幕を表示**(ずれない)
- 音声なし(字幕のみ)モード: VOICEVOX が使えない環境向け。文字数から表示時間を計算
- 場面ごとに色の違う背景、場面の見出し、進行バー、場面番号
- VOICEVOX の利用規約に沿ったクレジット表記を動画内に自動で入れる(例「VOICEVOX:ずんだもん」)
- 長さが 30〜45 秒から外れると警告(作る前の目安も `check` で表示)

## 使い方

必要なもの: Python 3.10 以上、FFmpeg、(音声ありの場合)Docker。

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
sh scripts/download_font.sh        # Noto Sans JP(SIL OFL)を fonts/ に取得

aishorts check examples/sample.yaml                          # 字幕の割り振りと長さの目安
aishorts build examples/sample_silent.json --no-voice        # 字幕のみ(Docker 不要)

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
    text: まずは水やり。土の表面が乾いてから、鉢の底から水が出るまでたっぷりあげるのだ。
```

台本は [prompts/script_prompt.md](prompts/script_prompt.md) のプロンプトで AI に書かせられます。サンプルの題材とアプリは架空のもので、内容の正確さは保証しません。

## 構成

```
src/aishorts/
  script.py    台本の読み込みと検証(dataclass)
  timing.py    字幕の分割・時間割り・長さの警告
  voicevox.py  VOICEVOX の HTTP API と WAV の連結(標準ライブラリのみ)
  render.py    Pillow でフレーム描画
  ffmpeg.py    ffmpeg コマンドの組み立て
  build.py     台本 → 音声 → フレーム → 動画
  cli.py       コマンドライン
tests/  examples/  prompts/  scripts/  docs/
```

設計の要点: 字幕1枚=音声1クリップにして、音声の実測の長さをそのまま時間割りに使う(音声と字幕が必ずそろう)。動画は「字幕ごとの静止画 + 長さ」のリストを ffmpeg に渡して作るので、動画編集ソフトも重いライブラリも不要です。

## テスト

```bash
pytest -q     # 32 件
```

台本の検証、字幕分割(文字が欠けないこと)、時間割り、WAV の連結、ffmpeg コマンド、フレーム描画(サイズ・折り返し)、CLI のエラー表示、字幕のみ動画の書き出し(1080x1920 を ffprobe で確認)を確かめています。VOICEVOX を使った音声あり動画は、実際に Docker で起動して `docs/sample.mp4` を生成しました(テストは Docker 不要で動きます)。

## ライセンス・クレジット

- コード: MIT(`LICENSE`、著作者 Suno12)
- 音声: [VOICEVOX](https://voicevox.hiroshiba.jp/)(VOICEVOX ENGINE は LGPL v3 / 別ライセンスあり)。動画内に **「VOICEVOX:ずんだもん」** のクレジットを表示しています。音声を使った動画を公開するときは、各キャラクターの利用規約を確認し、クレジット表記をしてください。
- フォント: [Noto Sans JP](https://fonts.google.com/noto/specimen/Noto+Sans+JP)(SIL Open Font License 1.1。`fonts/OFL.txt`)。フォント本体はリポジトリに含めず、`scripts/download_font.sh` で取得します。
- 画像・BGM は使っていません(画像はすべてプログラムで生成)。

## 制作について

個人制作(Suno12)です。設計・実装に Claude Code(AI)を活用しています。サンプルの台本・題材は架空です。ご依頼はクラウドワークス / ランサーズ / ココナラの Suno12 までお願いします。
