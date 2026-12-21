#!/bin/bash
# qc_check.py ffmpeg 4.2.2 호환 회귀 테스트 (2026-12-21)
#   · 정상 ffmpeg: scdet 경로
#   · scdet 없는 ffmpeg(mock): select='gt(scene,T)'+showinfo 폴백 → 컷 검출 PASS
#   · ffprobe 없는 환경(mock): ffmpeg -i 폴백
#   · select·showinfo 도 없는 최후: cv2 차분 폴백
# 실행: bash tests/test_qc_check_ffmpeg422.sh   (저장소 루트에서)
set -u
cd "$(dirname "$0")/.."
ROOT=$(pwd)
FF=${FF:-ffmpeg}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); echo "  [PASS] $1"; }
bad() { FAIL=$((FAIL+1)); echo "  [FAIL] $1"; }

# --- 합성 클립: 720x1280 30fps 10초, 2초마다 색 교체(컷 4개), 사인 오디오 ---------------
python3 - "$TMP/mock_ffmpeg_422.sh" <<'PY'
import sys
open(sys.argv[1], "w").write(r'''#!/bin/sh
# ffmpeg 4.2.2 시뮬레이터: scdet 가 없다고 가정. (REAL_FFMPEG 로 실제 바이너리 지정)
REAL="${REAL_FFMPEG:-ffmpeg}"
for a in "$@"; do case "$a" in *scdet*) echo "No such filter: 'scdet'" >&2; exit 1;; esac; done
if [ "$1" = "-hide_banner" ] && [ "$2" = "-filters" ]; then
  "$REAL" -hide_banner -filters 2>/dev/null | grep -v -E ' (scdet|select|showinfo) '
  exit 0
fi
exec "$REAL" "$@"
''')
PY
chmod +x "$TMP/mock_ffmpeg_422.sh"
# select/showinfo 는 살리고 scdet 만 없는 4.2.2 mock
sed "s/(scdet|select|showinfo)/(scdet)/" "$TMP/mock_ffmpeg_422.sh" > "$TMP/mock_422_select.sh"; chmod +x "$TMP/mock_422_select.sh"

"$FF" -y -hide_banner -loglevel error \
  -f lavfi -i "color=c=0x102030:s=720x1280:r=30:d=2" \
  -f lavfi -i "color=c=0xE0E0E0:s=720x1280:r=30:d=2" \
  -f lavfi -i "color=c=0x203040:s=720x1280:r=30:d=2" \
  -f lavfi -i "color=c=0x00FF00:s=720x1280:r=30:d=2" \
  -f lavfi -i "color=c=0x400040:s=720x1280:r=30:d=2" \
  -f lavfi -i "sine=frequency=440:duration=10" \
  -filter_complex "[0:v][1:v][2:v][3:v][4:v]concat=n=5:v=1:a=0[v];[5:a]volume=-11dB[a]" \
  -map "[v]" -map "[a]" -c:v libx264 -pix_fmt yuv420p -r 30 -c:a aac -b:a 128k -shortest "$TMP/clip.mp4" 2>/dev/null
[ -s "$TMP/clip.mp4" ] && ok "합성 클립 생성" || { bad "합성 클립 생성 실패"; exit 1; }

json_run() {  # $1=label, remaining = qc_check args
  local label="$1"; shift
  local out
  out=$(python3 "$ROOT/subong-video/qc_check.py" "$TMP/clip.mp4" --json "$@" 2>&1) || true
  echo "$out" | tail -n +2 > "$TMP/out.json"
  echo "$out" | tail -n 1 > /dev/null
}

# 1) 정상 ffmpeg → scdet
out=$(python3 "$ROOT/subong-video/qc_check.py" "$TMP/clip.mp4" --json 2>&1)
echo "$out" | grep -q '"cuts_method": "scdet"' && ok "정상 ffmpeg: cuts_method=scdet" || bad "정상 ffmpeg: scdet 경로 아님"
cutn=$(echo "$out" | python3 -c "import sys,json; d=json.load(sys.stdin); print(len(d['cuts']))")
[ "$cutn" -ge 4 ] && ok "정상 ffmpeg: 컷 $cutn개 검출" || bad "정상 ffmpeg: 컷 부족 ($cutn)"

# 2) scdet 없는 ffmpeg 4.2.2 mock → select-scene 폴백
out=$(REAL_FFMPEG="$FF" python3 "$ROOT/subong-video/qc_check.py" "$TMP/clip.mp4" --ffmpeg "$TMP/mock_422_select.sh" --json 2>&1)
echo "$out" | grep -q '"cuts_method": "select-scene"' && ok "4.2.2 mock: cuts_method=select-scene" || bad "4.2.2 mock: select-scene 폴백 아님"
cutn=$(echo "$out" | python3 -c "import sys,json; d=json.load(sys.stdin); print(len(d['cuts']))")
[ "$cutn" -ge 4 ] && ok "4.2.2 mock: 컷 $cutn개 검출 (거짓 FAIL 없음)" || bad "4.2.2 mock: 컷 부족 ($cutn)"
chk=$(echo "$out" | python3 -c "import sys,json; d=json.load(sys.stdin); print([c[1] for c in d['checks'] if c[0].startswith('5초')][0])")
[ "$chk" = "True" ] && ok "4.2.2 mock: '5초당 1회 장면전환' PASS" || bad "4.2.2 mock: 장면전환 체크 FAIL"

# 3) 4.2.2 mock + ffprobe 없음 → ffmpeg -i 폴백
out=$(REAL_FFMPEG="$FF" python3 "$ROOT/subong-video/qc_check.py" "$TMP/clip.mp4" --ffmpeg "$TMP/mock_422_select.sh" --ffprobe /nonexistent/ffprobe --json 2>&1)
echo "$out" | grep -q '"probe_method": "ffmpeg-i"' && ok "ffprobe 없음: probe_method=ffmpeg-i 폴백" || bad "ffprobe 없음: ffmpeg-i 폴백 아님"
sz=$(echo "$out" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['info']['width'], d['info']['height'], d['info']['fps'])")
[ "$sz" = "720 1280 30.0" ] && ok "ffprobe 없음: 규격 판독 720x1280 30.0" || bad "ffprobe 없음: 규격 판독 ($sz)"

# 4) select/showinfo 도 없는 mock → cv2 차분 폴백
out=$(REAL_FFMPEG="$FF" python3 "$ROOT/subong-video/qc_check.py" "$TMP/clip.mp4" --ffmpeg "$TMP/mock_ffmpeg_422.sh" --json 2>&1)
echo "$out" | grep -q '"cuts_method": "cv2-diff"' && ok "최후 폴백: cuts_method=cv2-diff" || bad "최후 폴백: cv2-diff 아님"
cutn=$(echo "$out" | python3 -c "import sys,json; d=json.load(sys.stdin); print(len(d['cuts']))")
[ "$cutn" -ge 4 ] && ok "cv2-diff: 컷 $cutn개 검출" || bad "cv2-diff: 컷 부족 ($cutn)"

echo "== test_qc_check_ffmpeg422: PASS $PASS / FAIL $FAIL"
[ "$FAIL" -eq 0 ]
