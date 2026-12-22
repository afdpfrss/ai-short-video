#!/bin/sh
# Noto Sans JP (SIL Open Font License 1.1) をダウンロードする。フォントはリポジトリに含めていません。
set -e
cd "$(dirname "$0")/.."
mkdir -p fonts
curl -L -o fonts/NotoSansJP.ttf "https://github.com/google/fonts/raw/main/ofl/notosansjp/NotoSansJP%5Bwght%5D.ttf"
echo "OK: fonts/NotoSansJP.ttf"
