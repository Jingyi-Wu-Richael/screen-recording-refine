#!/usr/bin/env bash
# Render a segment in two parallel halves, concat, and (optionally) mux the mix.
# 两段并行渲染 → 拼接 →（可选）合成混音。
#
#   bash render_all.sh render_mysegment.py out.mp4 [mix.wav]
set -euo pipefail
SCRIPT="$1"; OUT="$2"; MIX="${3:-}"
TMP="$(mktemp -d)"
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT
N=$(python3 -c "import importlib.util,sys;s=importlib.util.spec_from_file_location('r',sys.argv[1]);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);print(m.NFRAMES)" "$SCRIPT")
HALF=$(( N / 2 ))
python3 "$SCRIPT" 0 "$HALF" "$TMP/a.mp4" &
PID_A=$!
python3 "$SCRIPT" "$HALF" "$N" "$TMP/b.mp4" &
PID_B=$!
RENDER_STATUS=0
wait "$PID_A" || RENDER_STATUS=1
wait "$PID_B" || RENDER_STATUS=1
if [ "$RENDER_STATUS" -ne 0 ]; then
  echo "render failed" >&2
  exit "$RENDER_STATUS"
fi
printf "file '%s'\nfile '%s'\n" "$TMP/a.mp4" "$TMP/b.mp4" > "$TMP/list.txt"
if [ -n "$MIX" ]; then
  ffmpeg -v error -y -f concat -safe 0 -i "$TMP/list.txt" -c copy "$TMP/video.mp4"
  VIDEO_DUR=$(ffprobe -v error -show_entries format=duration -of default=nk=1:nw=1 "$TMP/video.mp4")
  MIX_DUR=$(ffprobe -v error -show_entries format=duration -of default=nk=1:nw=1 "$MIX")
  python3 - "$VIDEO_DUR" "$MIX_DUR" <<'PY'
import sys

video, audio = map(float, sys.argv[1:3])
if abs(video - audio) > 0.08:
    raise SystemExit(f'audio/video duration mismatch: video={video:.3f}s audio={audio:.3f}s')
PY
  ffmpeg -v error -y -i "$TMP/video.mp4" -i "$MIX" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k \
         -shortest -movflags +faststart "$OUT"
else
  ffmpeg -v error -y -f concat -safe 0 -i "$TMP/list.txt" -c copy -movflags +faststart "$OUT"
fi
echo "wrote $OUT ($N frames)"
