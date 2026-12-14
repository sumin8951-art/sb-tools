# 🧭 부서별 검증 스킬 적용 가이드 (skills-guide)

> **승인**: 수민 대표님 — 2026-12-15 05:10 KST, *"전 부서(제작·기획·리서치·검수) 순차 적용으로 진행하세요."*
> **1차 적용(이 문서)**: 제작부(팅사원·탱사원) · 검수부(뮤팀장·뮤지사원·쟈부장) → **다음 신규 착수 건부터 즉시**
> **2차**: 기획부(에대리) · 리서치부(큐사원·스타큐) → 오늘 중 순차
> **불변**: 기존 1시간 사이클(노션 작업시작/완료) · 1차/2차/3차 게이트 · 고정사양(고정 보이스·BGM·프레임·캐릭터)은 **그대로**다. 이 문서는 그 위에 얹는 실측·검증 도구만 다룬다.
>
> 작성: 쟈부장. 최초 작성 2026-12-15.

---

## 1. 확정 스킬 목록

| 순서 | 부서 | 담당 | 스킬 | 저장소 | 라이선스 | 우리 팀에서의 역할 |
|---|---|---|---|---|---|---|
| 1차 | 제작 | 팅사원 · 탱사원 | **ffmpeg-skill** | https://github.com/kajisho5/ffmpeg-skill | MIT | 영상 실측(`probe`) → 편집(`cut`·`silence`·`fit`·`caption`) → 자동 검증(`check`·`look`) 루프 |
| 1차 | 제작 | 팅사원 · 탱사원 | **card-news-harness** | https://github.com/greeun/card-news-harness | ⚠️ LICENSE 파일 없음(공개 저장소) | 한국어 4:5 카드뉴스 — **8종 아키타입 템플릿 · 타이포 규격 · 평가 루브릭** 채택 (PNG 렌더는 §5) |
| 1차 | 검수 | 뮤팀장 · 뮤지사원 · 쟈부장 | **ffmpeg-skill** (`probe`/`check`/`look`) | 〃 | MIT | "말로만 통과" 금지 — 실측 JSON + 컨택트 시트 제출 없으면 통과 불가 |
| 1차(보류) | 제작 | 팅사원 · 탱사원 | remotion-ffmpeg-skill | https://github.com/kajisho5/remotion-ffmpeg-skill | MIT | 2D 모션 훅. **Node·Remotion 필요 → 현재 환경 미적용**(§6) |
| 2차 | 기획 | 에대리 | youtube-skills | https://github.com/sergebulaev/youtube-skills | MIT | 첫 3초 훅·루프, 고CTR 제목 A/B, 설명란 150자 훅 |
| 2차 | 기획 | 에대리 | youtube-agent-skill (`/yt-script`, `/yt-package`) | https://github.com/Jakeschincariol/youtube-agent-skill | MIT | 21개 훅 공식 스크립트, 제목·썸네일 페어링 린트 |
| 2차 | 리서치 | 큐사원 · 스타큐 | youtube-agent-skill (`/yt-viral`, `/yt-comment`) | 〃 | MIT | 채널 평균 대비 터진 영상 배율, 댓글 니즈 추출 |
| 2차 | 리서치 | 큐사원 · 스타큐 | claude-seo | https://github.com/AgriciDaniel/claude-seo | MIT | 『아카이브 수』 롱테일 키워드·검색 의도·GEO |
| 2차 | 리서치 | 큐사원 · 스타큐 | marketingskills | https://github.com/coreyhaines31/marketingskills | MIT | 전환 카피·CRO·SEO |

> 2차 4종(기획·리서치)의 설치는 해당 부서 착수 시점에 이 문서에 이어 붙인다. 이번 문서의 실행 검증은 **1차만** 실측했다.
> **라이선스 주의**: `card-news-harness`는 LICENSE 파일이 없는 공개 저장소다(MIT 표기 없음). 템플릿·루브릭을 **내부 제작 기준으로 참조**하는 것은 문제 없으나, 파일을 그대로 배포물에 넣거나 재배포할 때는 원작자 허락을 먼저 받는다. 나머지 6종은 MIT.

---

## 2. 설치·호출 — 우리 환경 기준 (2026-12-15 실측)

### 2-1. 환경 실측 결과

| 항목 | 값 | 판정 |
|---|---|---|
| ffmpeg / ffprobe | `n9.0.2-17-g2a571b6068` (GPL 빌드) | ✅ (ffmpeg-skill 공식 지원 6.1 / 7.1 / 8 / **9**) |
| 필수 필터 | `ass` `xbr` `hqx` `cropdetect` `scdet` `loudnorm` `ebur128` | ✅ 전부 있음 |
| python3 | 3.12.16 | ✅ (3.10+ 요구) |
| Pillow / numpy | 13.0.0 / 2.5.4 | ✅ (컨택트 시트·기존 카드뉴스 렌더용) |
| **node / npm / npx** | **없음** | ❌ → `npx ffmpeg-skill …` 경로 사용 불가, **클론 + python3 직접 실행**으로 간다 |
| 한국어 폰트 | `Noto Sans CJK KR`(Regular/Bold), `WenQuanYi`, 작업폴더 `.fonts`(Black Han Sans·Gowun Batang·나눔) | ✅ |
| python playwright / chromium | playwright 1.65.2 있음 / chromium 실행 불가(`libnspr4.so` 없음) | ❌ → `card-news-harness`의 Node 렌더러와 동일 계열 경로 사용 불가 |

### 2-2. ffmpeg-skill 설치 (Node 불필요)

```bash
git clone --depth 1 https://github.com/kajisho5/ffmpeg-skill.git
cd ffmpeg-skill
python3 scripts/_contract.py doctor        # 기계 점검 (아래는 이번 실측 출력)
```

```
ffmpeg-skill 4.40.16
python 3.12.16; ffmpeg n9.0.2; ffprobe n9.0.2
ok: 94 capabilities available, 0 required missing, 2 optional missing
missing required: none
missing optional: external:parakeet, external:whisper
```

- **필수 기능 0개 누락.** `external:parakeet`·`external:whisper`는 **자동 받아쓰기(ASR)** 전용 선택 기능이다. 없으면 `--transcribe` 대신 **자막 텍스트(cues/words 파일)를 직접 넘긴다** — 우리 파이프라인은 이미 대본·타임코드가 있으므로 영향 없음.
- doctor 마지막 줄 `fonts: 'DejaVu Sans' missing` 경고는 기본 폰트 얘기다. 한국어 자막은 `--fonts-dir ./fonts` 로 작업폴더 폰트(Black Han Sans 등)를 지정해 렌더한다.
- `npm i`·`pip install`·API 키 **없음**. ffmpeg + python3 표준 라이브러리만 쓴다. 네트워크 업로드도 없다(로컬 처리).

### 2-3. 부서별 호출 예시 (실측 통과한 명령)

| 용도 | 명령 |
|---|---|
| 실측 | `python3 scripts/probe.py out.mp4` → duration·fps·해상도·VFR·코덱·픽셀포맷·오디오 JSON |
| 납품 규격 검사 | `python3 scripts/check.py out.mp4 --platform shorts` (FAIL 있으면 **exit 1**) |
| 무음 컷 후보 | `python3 scripts/silence.py out.mp4 --threshold -35 --list` |
| 9:16 크롭·패딩 | `python3 scripts/fit.py raw.mp4 --aspect 9:16 --fit crop -o out.mp4` |
| 자막 번인(단어 하이라이트) | `python3 scripts/caption.py out.mp4 --text cues.txt --lang ko --font "Black Han Sans" --fonts-dir ./fonts --animate pop --karaoke --karaoke-style word` |
| 음량 정규화(-14 LUFS) | `python3 scripts/loudness.py out.mp4 -I -14 --tp -1` |
| 음량 **측정만** | `python3 scripts/loudness.py out.mp4 --measure-only` |
| 컨택트 시트(검수용) | `python3 scripts/look.py out.mp4 -o sheet.jpg --safe shorts` |
| 장면 전환·오디오 피크 | `python3 scripts/scenes.py out.mp4` |

> ⚠️ **`loudness.py`는 기본 동작이 정규화 파일 생성**이다(`--measure-only` 없이 돌리면 `*_loudnorm.mp4`가 생긴다). 검수 중 음량만 볼 때는 반드시 `--measure-only`.
> ⚠️ **원본 보호**: 출력 경로가 입력과 같으면 도구가 거부한다. 기존 출력을 갈아엎을 때만 `--overwrite`.
> ⚠️ **자막 폰트**: `--font "Black Han Sans" --fonts-dir <폰트폴더>` 로 넘기면 한국어가 정상 번인된다(4초 테스트 프레임 확인). 다만 도구가 "does not cover Korean" 경고를 띄우는 경우가 있다 — 실제 렌더는 폰트커버리지 폴백으로 정상이고, 폰트 이름이 확실치 않으면 `fc-scan --format "%{family}" 폰트파일.ttf` 로 패밀리명을 확인한 뒤 넘긴다. 시스템 폰트는 `Noto Sans CJK KR` 도 바로 된다.

---

## 3. 우리 팀 고정 규격 ↔ 스킬 옵션 매핑

| 우리 고정 규격 | 실측/검증 명령 | 확인되는 값 |
|---|---|---|
| **9:16 세로** | `check.py --platform shorts` / `fit.py --aspect 9:16` | `aspect 9:16` PASS |
| **720p+ (실제 1080×1920)** | `check.py` resolution 행 | `short side >= 1080` |
| **60fps 이하 · VFR 금지** | `check.py` fps / vfr 행 | `60`, `constant` |
| **-14 LUFS** | `check.py` loudness 행 / `loudness.py --measure-only` | `-14 ± 2 LUFS` |
| **true peak ≤ -1 dBTP** | `check.py` true peak 행 | `<= -1 dBTP` |
| **D1(BGM) 덕킹** | `check.py`는 자동 판정하지 않는다 → `scenes.py` 오디오 피크 + `look` 시트로 사람이 확인 | 피크 구간 대비 BGM 레벨 |
| **하단 자막 세이프존**(숏츠 상단 15%·하단 22%·좌 5%·우 15% 침범 금지) | `look.py --safe shorts` → 빨간 음영 영역에 자막이 걸치는지 육안 1패스 | 12프레임 시트 |
| **5초당 1회 전환** | `scenes.py`(배경 컷) + 컷 시트 육안 | 배경 컷만 자동, 자막·모션 전환은 사람 판정 |
| **한국어 4:5 카드뉴스 1080×1350** | 기존 PIL 렌더 + card-news-harness 루브릭(§5) | 1080×1350 / 텍스트 잘림 없음 |

---

## 4. 검수부 통과 기준 (뮤지사원 사전 컷 · 뮤팀장 1차/2차 · 쟈부장 3차)

**검수 요청 첨부물 3종이 없으면 검수 시작하지 않는다.**

1. `probe.json` — `python3 scripts/probe.py <file> > probe.json`
2. `check.txt` — `python3 scripts/check.py <file> --platform shorts` 원문 출력
3. `sheet.jpg` — `python3 scripts/look.py <file> -o sheet.jpg --safe shorts`

**판정 규칙**

- `check.py` **exit 0** 이고 **FAIL 0건** → 규격 통과.
- `WARN`은 항목별로 판단한다. 예: `WARN subtitles none`(자막 트랙 없음)은 **번인(burn-in) 자막**을 쓰는 우리 방식에선 정상이므로 통과 사유에 "번인 자막" 한 줄을 적는다. `WARN`을 근거 없이 넘기면 반려.
- `probe` 값이 **직전 정본 회차와 다르면 반드시 사유를 적는다**(해상도·fps·음량·비트레이트). 조용한 사양 변경이 반려 1순위다.
- `look` 시트에서 **세이프존 침범·검은 바·자막 잘림·1프레임 결함**을 본 사람의 이름을 기록한다(누가 봤는지 없는 "확인"은 무효).
- **자동 PASS ≠ 3차 통과.** 이 도구는 "손"이다. 컷 결정·완성도 판정은 사람 몫이고, 대표 3차 실물 검수는 그대로 남는다.

---

## 5. card-news-harness — 채택 범위 (중요)

**채택(지금 바로 적용)**

- `assets/templates/` 8종 아키타입: `cover · list · step · compare · story · stat · quote · cta`
- `assets/base.css` 사양: 카드 박스 **정확히 1080×1350(4:5)**, Pretendard 로컬 번들, 여백·타입 스케일
- `references/rubric.md` + `evaluator-calibration.md`: **Evaluator 루브릭** → 우리 카드뉴스 검수 체크리스트로 이식
- `references/korean-typography.md`: 한국어 줄바꿈·행간·금칙 처리 기준
- `Planner → Generator → Evaluator` **역할 분리**(서로의 추론을 보지 않고 파일로만 인계) — 우리는 기획 에대리 → 제작 팅사원 → 검수 뮤지사원으로 이미 분리돼 있으니 **순서·산출물 규격**만 이식

**미채택(지금은 불가)**

- `scripts/render.mjs`(HTML→PNG): **Node 16+ + Playwright chromium** 필요 → 이 환경엔 node가 없고, python playwright의 chromium도 시스템 라이브러리(`libnspr4.so`) 부재로 실행되지 않는다.
- 따라서 **PNG 렌더는 기존 PIL 파이프라인(`card_news.py` 계열, 1080×1350) 유지**. card-news-harness는 **템플릿·루브릭·타이포 규격**으로만 쓴다. 렌더 환경이 갖춰지면 이 항목만 재검토한다.

---

## 6. 이번 1차 실측 검증 로그 (2026-12-15 05:12~05:15 KST)

검증 대상: `subong15_work/ref/subong15_v2.mp4` (수봉 15탄 참조본, 27.3초)

```
probe.py  → 1080×1920, 9:16, 60fps, VFR false, h264 High, yuv420p, aac 2ch 48kHz, 19.9MB
check.py --platform shorts
  PASS duration / aspect / resolution / fps / vfr / video codec / colour / file size / audio
  WARN subtitles  none (번인 자막 방식이라 정상)
  PASS loudness   -14.1 LUFS
  PASS true peak  -2.2 dBTP
  → 12 checks, 0 failed, 1 warning
look.py --safe shorts → contact sheet 12 frames(every 2.27s) + 세이프존 음영 생성 확인
scenes.py → 2 scenes, 5 audio peaks
loudness.py --measure-only → -14.1 LUFS, TP -2.2 dBTP, LRA 2.7 LU
caption.py(4초 테스트 컷) → "말로만 통과 금지 / 실측 JSON으로 판정합니다" 한국어 번인 + pop·karaoke(단어 하이라이트) 프레임 확인
doctor → 94 capabilities, required missing 0
```

→ **1차 스킬은 우리 실제 납품물에서 그대로 돈다.** 검수부는 다음 검수 요청부터 위 3종 첨부를 요구한다.

---

## 7. 담당자별 즉시 조치

| 담당 | 할 일 |
|---|---|
| **팅사원 · 탱사원** | `ffmpeg-skill` 클론 → `doctor` 1회 실행 → **다음 신규 착수 건부터** `probe` → 작업 → `check` 루프로 진행. 납품 시 3종 첨부 |
| **뮤지사원** | 사전 정량 컷에 `check.py`·`look.py` 의무화. 첨부 없는 검수 요청은 되돌려보낸다 |
| **뮤팀장** | 1차/2차 검수 판정문에 `check` 결과 요약 + 시트 확인자 명기 |
| **쟈부장** | 3차 실물 검수에서 수동 ffmpeg 대신 `probe`·`look` 사용 |
| **에대리 · 큐사원 · 스타큐** | 2차 적용 대상 — 오늘 중 해당 스킬 안내가 이어 붙는다. 미리 저장소 구조만 훑어둘 것 |

설치·적용 가능 여부는 노션 작업판 공지 글에 **답글로** 남긴다(가능/불가 + 막힌 지점).

---

## 8. 주의사항 (위반 시 반려)

1. 원본 덮어쓰기 금지 — 출력이 입력과 같으면 도구가 거부하고, 기존 출력은 `--overwrite` 없이는 못 건드린다.
2. `loudness.py` 측정만 할 때 `--measure-only` 빼먹지 말 것(불필요한 `_loudnorm.mp4` 생성).
3. **`check.py` PASS를 "품질 통과"로 보고하지 않는다.** 규격 통과일 뿐이고, 완성도·모션·캐릭터 일관성은 사람 검수 항목이다.
4. 실측 JSON 없이 "확인했습니다" 보고 금지(자동화 업무 5대 원칙 ④).
5. 도구 버전이 바뀌면 이 문서 §2-1 표를 다시 실측해 갱신한다(`ffmpeg-skill 4.40.16` 기준).

---

## 9. 참고

- 저장소: https://github.com/sumin8951-art/sb-tools
- 기존 파이프라인: `subong-video/`(수봉TV) · `cheose-lipsync/`(처세) · `motion-fx/`(2D 모션)
- 이 문서의 역할: 기존 파이프라인을 **대체**하지 않는다. 앞뒤에 `probe`(입구)와 `check`·`look`(출구)을 붙이는 것이 목적이다.
