#!/bin/sh
# VOICEVOX ENGINE(CPU 版)を Docker で起動する。停止は scripts/voicevox_down.sh
set -e
docker run -d --rm --name aishorts-voicevox -p 127.0.0.1:50021:50021 voicevox/voicevox_engine:cpu-latest
echo "起動待ち..."
for i in $(seq 1 60); do
  if curl -s http://127.0.0.1:50021/version >/dev/null; then echo "OK: http://127.0.0.1:50021"; exit 0; fi
  sleep 2
done
echo "起動しませんでした" >&2; exit 1
