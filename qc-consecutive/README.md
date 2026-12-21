# qc-consecutive — pixeldif 연속 프레임 차등 게이트

정지 스틸 검수로 놓치는 **1~4프레임 오배치**(처세 16화 A6 C09 f587)와 **30fps 계단식 패닝 점프**
(수봉19 v10)를 자동 차단하는 연속 프레임 QC 다. 근거·실측: 벤치마크 `qc_tools_benchmark_20261221.md`
(docs/노션 2026-12-21 16:01 `[대표 승인 · 기술 적용 지시]`).

> **원칙: 단독 절대 스캔 금지.** `scan` 은 원시 이벤트만 뽑고 판정하지 않는다.
> `gate` 는 **직전 정본과의 차등**으로만 PASS/FAIL 을 낸다.

## 구성

| 파일 | 역할 |
|---|---|
| `qc_frames.py` | cv2 프레임 추출 래퍼 — 480폭 PNG, `--band y:h` 세로 밴드 크롭, `--fps`, 윈도우 분할(하드링크). **ffmpeg·ffprobe 불필요** |
| `sb_consecutive_qc.py` | 차등 게이트 본체 — `scan`(원시 스캔) / `gate`(후보 vs 직전 정본 PASS·FAIL) |
| `vendor/pixeldif/` | `RyanPersson/pixeldif` MIT — `src/pixeldif/` 원본 그대로 + `LICENSE`·`VENDORED.txt`, `__main__.py` 1개 추가(`python -m pixeldif` 용) |

### 요구 사항

- Python **3.12+** (pixeldif 선언 기준; 팔팀 Python 이 낮으면 이 모듈은 본사에서 실행)
- `numpy`·`opencv`(cv2)·`pillow`·`matplotlib` — pixeldif 가 `pops` 시트/timeline 에 사용
- **ffmpeg / ffprobe 불필요**: 폴더 모드(`pixeldif pops <frames 폴더>`)만 호출한다.

## 사용

```bash
# 1) 원시 스캔 (판정 없음) — 기본: 전체 프레임, 30fps→5초 / 60fps→2.5초 윈도우(겹침 4f)
python3 sb_consecutive_qc.py scan candidate.mp4 --out out/scan_cand

# 2) 차등 게이트 — 처세의 정석 (전체 프레임, 신규 pops 이벤트 0건 = PASS)
python3 sb_consecutive_qc.py gate candidate.mp4 --reference prev_canon.mp4 --profile cheose --out out/gate

# 3) 차등 게이트 — 수봉TV (--band 20:860 게임 밴드, capture_checks 만 판정)
python3 sb_consecutive_qc.py gate candidate.mp4 --reference prev_canon.mp4 --profile subong --out out/gate

# 4) 프레임 추출 래퍼 단독 (pixeldif 폴더 모드를 직접 부를 때)
python3 qc_frames.py video.mp4 --out frames_dir --band 20:860 --windows
python3 -m pixeldif pops frames_dir/windows/w00 --fps 60 --width 480 --preset fast --out out/w00   # PYTHONPATH=vendor
```

종료코드: **0 PASS / 1 FAIL / 2 오류**. 결과 JSON 은 `--out` 폴더의 `gate.json` (또는 `--json-out`).
빠른 재실행용 `--cache-dir`(md5 키), `--candidate-scan/--reference-scan`(기존 scan.json 재사용) 지원.

### 파라미터

| 옵션 | 기본 | 설명 |
|---|---|---|
| `--profile` | `cheose` | `cheose` · `subong` · `generic` |
| `--band y:h` | 프로필값 | 원본 픽셀 기준 세로 밴드 크롭. `subong` 기본 `20:860`(게임 밴드), 그 외 전체 |
| `--fps N` | 원본 fps | 원본보다 낮으면 그 간격으로 샘플링 |
| `--width` | 480 | 추출 PNG 폭 |
| `--window-s` | 30fps→5.0 / 50fps+→2.5 | 윈도우 길이(초) (150프레임) |
| `--overlap` | 4 | 윈도우 겹침 프레임 |
| `--preset` | `fast` | pixedif optical flow preset |
| `--cut-threshold` | 15 | 컷(장면전환) 검출: 48폭 그레이 썸네일 인접 MAD ≥ 15 인 프레임 |
| `--cut-margin` | 2 | 컷 ±2프레임 제외 (pops·camera_jumps) |
| `--match-frames` | 2 | 정본 이벤트와 '같은 이벤트'로 볼 프레임 허용폭 |
| `--dup-ratio-max` | 0.10 | 수봉TV 전체 클립 duplicate_frames 허용 비율 |
| `--cadence-min` | 6 | '계단식'으로 볼 2프레임 간격 중복 연속 최소 개수 |
| `--pan-radius` | 30 | 패닝 구간 반경 (비컷 camera_jump ±프레임) |
| `--jobs` | 2 | 윈도우 병렬 수. **4GB RAM 에서 4는 OOM** → 2 이하 권장(1~2) |

## 게이트 규칙

### 처세의 정석 — `--profile cheose`
- 판정항목: **pops 이벤트**.
- 후보 이벤트 중 **컷 ±2프레임은 제외**하고, 정본 이벤트와 같은 프레임(±2f)이 아닌 **신규 pops 이벤트 0건이면 PASS**. 있으면 FAIL.
- 실측 재현 (2026-12-21, Drive 원본):
  - `ch16_a6`(반려본, md5 `89630c44…`) vs `ch16_a7`(수정본, md5 `e9139103…`) → **FAIL** — 신규 1건 **f587 (19.57s, box [244,271,30,22], area 0.06%, peak 0.80)**.
  - `ch16_a7` vs `ch16_a6` → **PASS** (신규 0건).
  - 컷±2f 제외: 두 편 동일 14 pops(컷 13개 부근). f587 은 컷 f591 에서 4프레임 떨어져 제외되지 않는다.

### 수봉TV — `--profile subong`
- `--band 20:860` 게임 밴드 고정, pops 이벤트는 **게이트에서 제외**(픽셀아트 스프라이트 노이즈). `capture_checks` 만 판정.
1. **camera_jumps**: 후보의 컷 ±2f 를 제외한 뒤, 정본의 컷-제외 camera_jumps 와 프레임 ±2f 로 안 맞는 **신규 0건이면 통과**.
2. **duplicate_frames** (2026-12-21 최종 확정 기준 — 절대 0건 고정 아님):
   - 전체 클립 **`dup_ratio ≤ 10%`** (duplicate_frames 수 / (프레임 수−1))
   - **패닝 구간 내 주기적 짝/홀수 계단식 중복은 FAIL**: dup 프레임이 정확히 2프레임 간격으로
     `--cadence-min`(6) 개 이상 연속(패리티가 한쪽으로 몰림)하고, 그 구간이 **비컷 camera_jump(패닝) ±30f**
     안에 있으면 FAIL. (30fps 원본을 60fps 로 올린 구간의 중복은 패닝 jump 가 없으므로 통과)
- 실측 재현 (band 20:860, 60fps 2.5초 윈도우):

| 게이트 | 결과 | 근거 |
|---|---|---|
| v10 vs v11 (또는 v12) | **FAIL** | 신규 camera_jumps **102건**(컷±2f 제외 후) · dup_ratio **26.97%** (>10%) · 패닝구간 계단식 **12구간** |
| v11 vs v10 | **PASS** | 비컷 camera_jumps 0건(원래 7건 전부 하드컷) · dup_ratio 0.92% · 패닝구간 계단식 0 |
| v12 vs v11 (또는 v10) | **PASS** | 비컷 camera_jumps 0건(5건 전부 하드컷 [499,963,1029,1122,1318]) · dup_ratio **5.35%** · 계단식 런 3개(16·16·17개)지만 **패닝 jump 0 → 제외** |

- 참고 실측: v10 dup 353건(1310f) / v11 12건 / v12 80건(1497f).
  v12 의 dup 80건은 30fps→60fps 구간(2프레임 간격 반복)에서 나오며 비컷 camera_jump 는 0건이다.
- `pops` 신규 건수는 subong `gate.json` 에 `new_pops_events` 로 남되 판정에는 쓰지 않는다.

### generic — `--profile generic`
- 신규 pops 0 + 신규(컷 제외) camera_jumps 0 + dup_ratio ≤ 10% & 패닝구간 계단식 없음.

## 주의 · 한계

- **컷 검출은 cv2 차분**(48폭 그레이 썸네일 MAD ≥ `--cut-threshold`)이다. 빠른 모션·화면 플래시가
  컷으로 과검출될 수 있다(v10 은 44개, v11/v12 는 7개). 과검출은 그 주변 ±2f 이벤트를 제외하므로
  FAIL 을 놓칠 쪽으로만 작용한다 — 컷 목록이 의심되면 `--cut-threshold` 를 올려 확인.
- `camera_jumps`(pixeldif)는 **하드컷에서도 반드시 1건씩** 잡힌다 → 컷±2f 제외가 필수다.
- `duplicate_frames` 의 pixeldif 판정은 480폭 프레임 기준(인접 프레임 MAD < 0.3 이고 양옆이 > 1.0).
  30fps 원본을 60fps 로 뽑은 구간은 정상적으로도 중복이 잡힌다 → 그래서 절대 0이 아니라 비율+패닝 규칙이다.
- 타임라인이 다른 재제작본(v12)과의 차등은 프레임 매칭이 아니라 위 규칙(비율·구분)으로 판단한다.
  같은 타임라인의 수정본(a6→a7)은 프레임 ±2f 매칭 차등이 정확하다.
- 윈도우 경계(첫 1·마지막 2프레임)은 이웃 프레임이 없어 1면 판정이 된다 → 겹침 4프레임으로 완화했고
  병합 시 가장자리 아닌 윈도우의 이벤트를 우선한다.
- 메모리: 윈도우 150프레임 기준 pixeldif 1창 ≈ 0.5~1GB. **`--jobs 2` 이하**(4GB RAM 환경).

## 검증 로그 (2026-12-21, 본사 ffmpeg 9.0.2 · cv2 5.0.0 · numpy 2.5.4)

- `qc_check.py` ffmpeg 4.2.2 호환: `tests/test_qc_check_ffmpeg422.sh` 참고
  (mock: scdet 필터 없는 ffmpeg·ffprobe 없음 → select-scene 13컷 PASS, 구버전은 컷 0개 거짓 FAIL 재현).
- qc-consecutive 재현: 위 표(처세 FAIL f587 / PASS, 수봉 v10 FAIL / v11·v12 PASS).
