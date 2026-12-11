#!/bin/bash
# 2026-12-12 패치 3건 재검증 — 다른 PC 에서도 같은 방식으로 확인할 수 있게 남겨 둔다.
#   실행: bash tests/test_cli_fixes.sh            (ffmpeg 필요, python3 + Pillow, 컨택트시트 항목은 numpy 도)
#   결과: PASS/FAIL 표, 하나라도 실패하면 exit 1
#
#   ① motion_fx.py  measure --window START END 가 실제로 먹는지(예전엔 exit 2)
#   ② make_contact_sheet.py  --font 없이/틀린 경로로도 죽지 않는지(예전엔 AttributeError)
#   ③ 문서의 프레임 추출이 -vsync 0 이 아니라 -fps_mode passthrough 인지 (ffmpeg 7+ 에서 -vsync 는 없음)
set -uo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
FF="${FF:-ffmpeg}"
PY="${PY:-python3}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
PASS=0; FAIL=0

ok()   { echo "  [PASS] $1"; PASS=$((PASS+1)); }
bad()  { echo "  [FAIL] $1"; FAIL=$((FAIL+1)); }
note() { echo "  [skip] $1"; }

echo "■ 준비: 3초 1080x1920 테스트 소재"
"$FF" -hide_banner -loglevel error -y -f lavfi -i "testsrc2=size=1080x1920:rate=30:duration=3" \
      -c:v libx264 -pix_fmt yuv420p "$TMP/clip.mp4" || { echo "ffmpeg 실패"; exit 2; }

echo "■ ① motion_fx.py measure --window"
$PY "$HERE/motion-fx/motion_fx.py" measure "$TMP/clip.mp4" --window 0.5 1.5 > "$TMP/m.log" 2>&1
RC=$?
if [ "$RC" -eq 0 ]; then ok "measure --window 0.5 1.5 → exit 0"; else bad "measure --window exit $RC"; sed 's/^/        /' "$TMP/m.log" | tail -5; fi
if grep -q "구간 0.5~1.5s" "$TMP/m.log"; then ok "출력에 구간 표기"; else bad "구간 표기 없음"; fi
# 구간을 주면 프레임 수가 줄어야 한다(전체 90프레임 → 1초 구간이면 약 30)
if grep -qE "떨림.*PASS|떨림.*FAIL" "$TMP/m.log"; then ok "떨림 판정 줄 출력"; else bad "판정 줄 없음"; fi
$PY "$HERE/motion-fx/motion_fx.py" measure "$TMP/clip.mp4" --window 0.5 1.5 --json > "$TMP/m.json" 2>&1
if $PY -c "import json,sys; d=json.load(open('$TMP/m.json')); sys.exit(0 if d['window'] and len(d['steps_x'])==30 else 1)"; then
  ok "--json 도 구간 반영(30프레임)"
else bad "--json 구간 반영 실패"; fi
# 잘못된 구간은 조용히 넘어가지 않고 멈춰야 한다
$PY "$HERE/motion-fx/motion_fx.py" measure "$TMP/clip.mp4" --window 2.0 1.0 > "$TMP/m2.log" 2>&1
if [ $? -ne 0 ] && grep -q "시작 < 끝" "$TMP/m2.log"; then ok "잘못된 구간 → 명확한 안내 후 중단"; else bad "구간 검증 없음"; fi
$PY "$HERE/motion-fx/motion_fx.py" measure "$TMP/clip.mp4" --window 99 100 > "$TMP/m3.log" 2>&1
if [ $? -ne 0 ] && grep -q "영상 길이" "$TMP/m3.log"; then ok "영상보다 뒤 구간 → 안내 후 중단"; else bad "범위 밖 구간 처리 없음"; fi
# --window 없이도 종전대로 동작(회귀 없음)
$PY "$HERE/motion-fx/motion_fx.py" measure "$TMP/clip.mp4" > "$TMP/m4.log" 2>&1
if [ $? -eq 0 ] && grep -q "1080x1920" "$TMP/m4.log"; then ok "--window 없이 종전 동작 유지"; else bad "기존 measure 회귀"; fi

echo "■ ② make_contact_sheet.py --font 안전 처리"
if $PY -c "import numpy" 2>/dev/null; then
  # 큐·오디오·프레임 최소 소재
  $PY - "$TMP" <<'PYEOF'
import json, math, os, struct, sys, wave
from PIL import Image
tmp = sys.argv[1]
os.makedirs(os.path.join(tmp, "frames"), exist_ok=True)
Image.new("RGB", (1080, 1920), "white").save(os.path.join(tmp, "base.png"))
cues, t, vals = [], 0.0, ["B", "C", "F", "A", "E", "X"]
i = 0
while t < 10.8:
    e = min(10.8, t + 0.19)
    cues.append({"start": round(t, 3), "end": round(e, 3), "value": vals[i % len(vals)]})
    t, i = e, i + 1
json.dump({"mouthCues": cues}, open(os.path.join(tmp, "cues.json"), "w"))
w = wave.open(os.path.join(tmp, "audio.wav"), "w")
w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
w.writeframes(b"".join(struct.pack("<h", int(12000 * math.sin(1.4 * k))) for k in range(int(48000 * 10.8))))
w.close()
PYEOF
  "$FF" -hide_banner -loglevel error -y -loop 1 -i "$TMP/base.png" -t 10.4 -r 30 "$TMP/frames/%04d.png"
  CS="$HERE/cheose-lipsync/make_contact_sheet.py"
  env -u FONT $PY "$CS" --cues "$TMP/cues.json" --frames "$TMP/frames" --audio "$TMP/audio.wav" \
      --out "$TMP/sheet_nofont.png" > "$TMP/cs1.log" 2>&1
  if [ $? -eq 0 ] && [ -s "$TMP/sheet_nofont.png" ]; then ok "--font 미지정 → 크래시 없이 시트 생성"; else bad "--font 미지정 크래시"; sed 's/^/        /' "$TMP/cs1.log" | tail -6; fi
  if grep -q "자동 선택\|한글 폰트를 찾지 못했습니다" "$TMP/cs1.log"; then ok "폰트 상태를 로그로 안내"; else bad "폰트 안내 문구 없음"; fi
  env -u FONT $PY "$CS" --cues "$TMP/cues.json" --frames "$TMP/frames" --audio "$TMP/audio.wav" \
      --out "$TMP/sheet_bad.png" --font "$TMP/nope/Missing.ttf" > "$TMP/cs2.log" 2>&1
  if [ $? -eq 0 ] && [ -s "$TMP/sheet_bad.png" ]; then ok "없는 --font 경로 → 크래시 없이 생성"; else bad "없는 폰트 경로 크래시"; sed 's/^/        /' "$TMP/cs2.log" | tail -6; fi
  # 폰트가 실제로 먹는지(폰트 아닌 파일을 주면 기본 폰트로 대체)
  printf 'not a font\n' > "$TMP/notafont.ttf"
  env -u FONT $PY "$CS" --cues "$TMP/cues.json" --frames "$TMP/frames" --audio "$TMP/audio.wav" \
      --out "$TMP/sheet_nf.png" --font "$TMP/notafont.ttf" > "$TMP/cs3.log" 2>&1
  if [ $? -eq 0 ]; then ok "폰트 아닌 파일 → 기본 폰트 대체"; else bad "폰트 아닌 파일 크래시"; fi
else
  note "numpy 없음 → 컨택트시트 생성 시험 건너뜀"
fi

echo "■ ③ 문서: -vsync 0 → -fps_mode passthrough"
HITS=$(grep -rn --include=*.md --include=*.sh -- "-vsync" "$HERE" | grep -v '/tests/' | grep -v 'fps_mode passthrough' || true)
if [ -n "$HITS" ]; then
  bad "문서에 -vsync 표기가 남아 있음"; echo "$HITS" | sed 's/^/        /'
else ok "-vsync 표기 없음(설명 문구 제외)"; fi
for f in "$HERE/README.md" "$HERE/cheose-lipsync/README.md"; do
  if grep -q "fps_mode passthrough" "$f"; then ok "$(basename "$(dirname "$f")")/$(basename "$f") 에 -fps_mode passthrough"; else bad "$f 에 -fps_mode 없음"; fi
done
# 문서에 적힌 명령이 이 ffmpeg 에서 실제로 도는지
mkdir -p "$TMP/fr"
if "$FF" -hide_banner -loglevel error -y -i "$TMP/clip.mp4" -fps_mode passthrough "$TMP/fr/%04d.png" 2>"$TMP/ff.log"; then
  N=$(ls "$TMP/fr" | wc -l | tr -d ' ')
  if [ "$N" = "90" ]; then ok "fps_mode passthrough 실행 → 90프레임(3초·30fps 그대로)"; else bad "프레임 수 $N (90 기대)"; fi
else bad "fps_mode passthrough 실행 실패"; sed 's/^/        /' "$TMP/ff.log" | tail -3; fi

echo
echo "■ 결과: PASS $PASS · FAIL $FAIL"
[ "$FAIL" -eq 0 ] || exit 1
