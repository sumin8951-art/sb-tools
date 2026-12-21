#!/bin/sh
# ffmpeg 4.2.2 시뮬레이터: scdet 필터가 없는 것처럼 굴게 하는 테스트용 래퍼.
# (실제 바이너리는 $REAL_FFMPEG, 기본 ffmpeg)
REAL="${REAL_FFMPEG:-ffmpeg}"
for a in "$@"; do
  case "$a" in
    *scdet*) echo "No such filter: 'scdet'" >&2; exit 1 ;;
  esac
done
if [ "$1" = "-hide_banner" ] && [ "$2" = "-filters" ]; then
  "$REAL" -hide_banner -filters 2>/dev/null | grep -v ' scdet '
  exit 0
fi
exec "$REAL" "$@"
