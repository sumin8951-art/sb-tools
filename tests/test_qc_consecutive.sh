#!/bin/bash
# qc-consecutive 합성 회귀 테스트 (2026-12-21)
#   · qc_frames: 480폭 PNG 추출 · --band y:h 크롭 · 윈도우 분할(30fps 5초=150f, 겹침 4f)
#   · sb_consecutive_qc gate: 1프레임 패치(합성 글리치) → 신규 pops FAIL / 동일본 → PASS
# 실행: bash tests/test_qc_consecutive.sh   (저장소 루트에서, ffmpeg·cv2 필요)
set -u
cd "$(dirname "$0")/.."
ROOT=$(pwd)
FF=${FF:-ffmpeg}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); echo "  [PASS] $1"; }
bad() { FAIL=$((FAIL+1)); echo "  [FAIL] $1"; }

Q=$ROOT/qc-consecutive
# 3초 480x854 30fps testsrc2 기준본 + 45프레임에만 1프레임 흰 박스 패치를 넣은 후보
"$FF" -y -hide_banner -loglevel error -f lavfi -i "testsrc2=size=480x854:rate=30:duration=3" \
  -c:v libx264 -pix_fmt yuv420p -crf 18 "$TMP/ref.mp4" 2>/dev/null
"$FF" -y -hide_banner -loglevel error -f lavfi -i "testsrc2=size=480x854:rate=30:duration=3" \
  -vf "drawbox=x=150:y=300:w=180:h=80:color=white:t=fill:enable='eq(n,45)'" \
  -c:v libx264 -pix_fmt yuv420p -crf 18 "$TMP/cand.mp4" 2>/dev/null
[ -s "$TMP/ref.mp4" ] && ok "합성 클립 생성" || { bad "합성 클립 생성 실패"; exit 1; }

# 1) qc_frames — 480폭 PNG · band 크롭
python3 "$Q/qc_frames.py" "$TMP/ref.mp4" --out "$TMP/frames" --band 10:200 >/dev/null 2>&1
n=$(ls "$TMP/frames"/*.png 2>/dev/null | wc -l)
[ "$n" -eq 90 ] && ok "qc_frames: 90프레임 PNG" || bad "qc_frames: 프레임 수 ($n)"
python3 - "$TMP/frames/000000.png" <<'PY' && ok "qc_frames: --band 10:200 → 480x200 PNG" || bad "qc_frames: band 크기"
import sys, cv2
im = cv2.imread(sys.argv[1]); assert im is not None and im.shape[1] == 480 and im.shape[0] == 200, im.shape
PY

# 2) 윈도우 분할 — 30fps 5초(150f)/겹침 4f → 10초(300f)면 2창 (0, 146) · 마지막 창이 꼬리까지 덮음(300)
"$FF" -y -hide_banner -loglevel error -f lavfi -i "testsrc2=size=480x854:rate=30:duration=10" \
  -c:v libx264 -pix_fmt yuv420p -crf 20 "$TMP/long.mp4" 2>/dev/null
python3 - <<PY && ok "qc_frames: 30fps 10초 → 5초/150f 윈도우, 겹침 4f" || bad "qc_frames: 윈도우 분할"
import sys; sys.path.insert(0, "$Q")
import qc_frames
l = qc_frames.window_layout(300, 30.0, None, 4)
assert l["window_frames"] == 150 and l["starts"][:2] == [0, 146] and l["ends"][-1] == 300, l
l6 = qc_frames.window_layout(600, 60.0, None, 4)
assert l6["window_frames"] == 150 and abs(l6["window_s"] - 2.5) < 1e-9, l6   # 60fps → 2~3초
PY

# 3) synth scan + gate — 1프레임 패치 후보 vs 기준본 → 신규 pops FAIL
python3 "$Q/sb_consecutive_qc.py" scan "$TMP/ref.mp4" --out "$TMP/scan_ref" >/dev/null 2>&1
python3 "$Q/sb_consecutive_qc.py" scan "$TMP/cand.mp4" --out "$TMP/scan_cand" >/dev/null 2>&1
python3 "$Q/sb_consecutive_qc.py" gate "$TMP/cand.mp4" --reference "$TMP/ref.mp4" --profile cheose \
  --candidate-scan "$TMP/scan_cand/scan.json" --reference-scan "$TMP/scan_ref/scan.json" \
  --out "$TMP/gate_fail" >/dev/null 2>&1
grc=$?
[ "$grc" -eq 1 ] && ok "gate(합성 패치): 종료코드 1 FAIL" || bad "gate(합성 패치): 종료코드 $grc"
python3 - "$TMP/gate_fail/gate.json" <<'PY' && ok "gate(합성 패치): f45 부근 신규 pops 검출" || bad "gate(합성 패치): f45 신규 pops 없음"
import json, sys
g = json.load(open(sys.argv[1]))
assert g["verdict"] == "FAIL"
hit = [e for e in g["new_pops_events"] if abs(e["frame"] - 45) <= 1 and (e["area_fraction"] or 0) > 0.002]
assert hit, g["new_pops_events"]
PY

# 4) 동일본 차등 → PASS (신규 0건)
python3 "$Q/sb_consecutive_qc.py" gate "$TMP/ref.mp4" --reference "$TMP/ref.mp4" --profile cheose \
  --candidate-scan "$TMP/scan_ref/scan.json" --reference-scan "$TMP/scan_ref/scan.json" \
  --out "$TMP/gate_pass" >/dev/null 2>&1
prc=$?
[ "$prc" -eq 0 ] && ok "gate(동일본): 종료코드 0 PASS" || bad "gate(동일본): 종료코드 $prc"

# 5) 수봉TV 프로필 dup 규칙 단위 검증 (스캔 없이 규칙 함수만)
python3 - <<PY && ok "subong 규칙: dup_ratio≤10% · 패닝구간 계단식만 FAIL" || bad "subong 규칙 단위 검증"
import sys; sys.path.insert(0, "$Q")
import sb_consecutive_qc as S
# 계단식(2프레임 간격) 6연속 = cadence run
runs = S.dup_cadence_runs([10, 12, 14, 16, 18, 20, 40, 42], min_run=6)
assert len(runs) == 1 and runs[0]["start"] == 10 and runs[0]["count"] == 6, runs
scan = {"cuts": [500], "frame_diffs": [],
        "duplicate_frames": [{"frame": f} for f in [10, 12, 14, 16, 18, 20, 40, 42]],
        "camera_jumps": [{"frame": 14, "median_flow_px": 5.0}, {"frame": 501, "median_flow_px": 9.0}]}
pc = S.panning_cadence(scan, 2, 6, 30)
assert len(pc["panning_cadence_runs"]) == 1 and pc["noncut_camera_jumps"] == 1   # 501 은 컷±2 제외
scan2 = dict(scan, camera_jumps=[{"frame": 501, "median_flow_px": 9.0}])       # 하드컷만 → 패닝 아님
assert len(S.panning_cadence(scan2, 2, 6, 30)["panning_cadence_runs"]) == 0
PY

echo "== test_qc_consecutive: PASS $PASS / FAIL $FAIL"
[ "$FAIL" -eq 0 ]
