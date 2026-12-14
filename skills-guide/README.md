# 🧭 부서별 검증 스킬 적용 가이드 (skills-guide)

> **승인**: 수민 대표님 — 2026-12-15 05:10 KST, *"전 부서(제작·기획·리서치·검수) 순차 적용으로 진행하세요."*
> **1차 적용**: 제작부(팅사원·탱사원) · 검수부(뮤팀장·뮤지사원·쟈부장) → **다음 신규 착수 건부터 즉시** (§2~§6)
> **2차 적용**: 기획부(에대리) · 리서치부(큐사원·스타큐) · 쟈부장(블로그 SEO) → **2026-12-15 05:20 실측 완료** (§9~§14)
> **불변**: 기존 1시간 사이클(노션 작업시작/완료) · 1차/2차/3차 게이트 · 고정사양(고정 보이스·BGM·프레임·캐릭터)은 **그대로**다. 이 문서는 그 위에 얹는 실측·검증 도구만 다룬다.
>
> 작성: 쟈부장. 최초 작성 2026-12-15, 2차 보강 2026-12-15 05:20 KST.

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

> 2차 4종(기획·리서치)은 **2026-12-15 05:20~05:23 실제 클론·실행으로 검증**했다(§9~§14). 1차(§2~§6)도 같은 날 실측했다.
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
| **에대리** | §10-6 규격(훅 3안·제목 3안·설명란 150자·정보 이득 1문장)으로 기획 카드를 제출. 첫 3초 훅은 §10-1 3칸(프레임1 자막·첫 발화·루프 문장)이 비면 1차 반려 |
| **큐사원 · 스타큐** | §11-6 체크리스트를 주제 카드에 붙인다. 배율 2.0x 이상 근거·롱테일 3개 출처·기존 글 중복 대조를 함께 제출 |
| **쟈부장** | 3차 실물 검수에서 수동 ffmpeg 대신 `probe`·`look` 사용(1차) + 『아카이브 수』 발행 전 §12 5대 체크, 발행 후 실물 4대 항목 확인, 블로그 삽입 자산은 §12-1대로 `probe`·`look` 실측(2차) |

설치·적용 가능 여부는 노션 작업판 공지 글에 **답글로** 남긴다(가능/불가 + 막힌 지점).

---

## 8. 주의사항 (위반 시 반려)

1. 원본 덮어쓰기 금지 — 출력이 입력과 같으면 도구가 거부하고, 기존 출력은 `--overwrite` 없이는 못 건드린다.
2. `loudness.py` 측정만 할 때 `--measure-only` 빼먹지 말 것(불필요한 `_loudnorm.mp4` 생성).
3. **`check.py` PASS를 "품질 통과"로 보고하지 않는다.** 규격 통과일 뿐이고, 완성도·모션·캐릭터 일관성은 사람 검수 항목이다.
4. 실측 JSON 없이 "확인했습니다" 보고 금지(자동화 업무 5대 원칙 ④).
5. 도구 버전이 바뀌면 이 문서 §2-1 표를 다시 실측해 갱신한다(`ffmpeg-skill 4.40.16` 기준).

---

## 9. 2차 적용 — 저장소 4종 실측 (2026-12-15 05:20~05:23 KST)

### 9-1. 환경 실측 (1차 대비 추가 확인분)

| 항목 | 값 | 2차 판정 |
|---|---|---|
| python3 | 3.12.16 | ✅ 4종 모두 3.10+ (claude-seo는 3.11+) |
| bs4 · lxml · requests | 있음 · 있음 · 있음 | ✅ 일부 수집 스크립트 가능 |
| trafilatura · htmldate | **없음** | ❌ `claude-seo/scripts/crawl_site.py`·`render_page.py` 경로 불가 |
| playwright 모듈 · chromium | 있음 / **실행 불가** | ❌ 크롤 자동화 불가(1차 §2-1과 동일) |
| node · npm | 없음 | ❌ marketingskills의 `.mjs` 검증 스크립트 불가 |
| Google 자동완성(`suggestqueries.google.com`) | 한국어 정상 응답 | ✅ 롱테일 후보 수집 가능 |
| **네이버 자동완성**(`ac.naver.com`·`suggest.search.naver.com`) | **curl 모두 빈 응답** | ❌ 자동 수집 불가 → 브라우저 화면 확인 유지 |
| 한국어 폰트 | 1차와 동일 | ✅ |

### 9-2. 저장소 4종 — 경로와 실행 가능 파일

| 저장소 | 라이선스 | 핵심 경로 | 이 환경 실행 |
|---|---|---|---|
| `sergebulaev/youtube-skills` | MIT (Sergey Bulaev, 2026) | `skills/yt-hook-scripter`·`yt-title-optimizer`·`yt-description-writer`, `references/hook-formulas.md`(Y1~Y11), `references/algorithm-heuristics.md`, `scripts/memory.py`·`judge.py`·`voice_stats.py` | ✅ 프롬프트 규칙 전부 채택. `memory.py`·`judge.py` 실행 확인(표준 라이브러리만) |
| `Jakeschincariol/youtube-agent-skill` | MIT (Jake Schincariol, 2026) | `skills/yt-script/{hooks.json, hookscore.py}`, `yt-package/title.py`, `yt-viral/swipe.py`, `yt-comment/SKILL.md` | ✅ 4종 python3 단독 실행 확인(의존성 0) |
| `AgriciDaniel/claude-seo` | MIT (agricidaniel, 2026) | `skills/*/SKILL.md`(30종), `scripts/keyword_discover.py`·`content_quality.py`·`content_humanize.py` | ⚠️ **프롬프트 규칙 + 위 3개 스크립트만**. 크롤·감사 자동화는 미적용 |
| `coreyhaines31/marketingskills` | MIT (Corey Haines, 2025) | `skills/{content-strategy, copywriting, seo-audit, ai-seo}/SKILL.md` + `references/*.md` | ✅ 프롬프트 규칙 채택. `.mjs` 스크립트 미적용(node 없음) |

> `youtube-skills/lib/publish.py`·`pixfaro_client.py`·`publora_client.py`는 **외부 자동 퍼블리싱 경로**다. 대표 지시(외부 자동 퍼블리싱 제외)에 따라 **쓰지 않는다**. 발행은 기존대로 쟈부장/대표.

### 9-3. 실행 확인한 명령과 실제 출력

자세한 로그는 §14. 아래는 이 환경에서 **실제로 돈** 명령 형태다.

```bash
# youtube-agent-skill (의존성 0)
python3 skills/yt-script/hookscore.py --hook "상사가 회식에서 나만 빼고 얘기했다"
python3 skills/yt-package/title.py --title "회식에서 나만 빠진 이유 3가지" --thumb "나만 빼고"
python3 skills/yt-viral/swipe.py collected.json --min 2.0

# youtube-skills
python3 scripts/memory.py where        # memory 폴더 조회
python3 scripts/memory.py init         # memory.example/ 복사
python3 scripts/judge.py prompt --draft draft.md > brief.txt

# claude-seo (표준 라이브러리만 쓰는 3개)
python3 scripts/keyword_discover.py --crawl crawl-summary.json --json
python3 scripts/keyword_discover.py --seeds "연말정산" --autocomplete --json
python3 scripts/content_quality.py 글.txt --json
python3 scripts/content_humanize.py 글.txt --json

# ffmpeg-skill(1차와 동일 경로) — 이미지도 실측된다
python3 scripts/probe.py img.png
```

### 9-4. 공통 판정 — 영어 기준 도구에 한국어를 그대로 넣지 않는다

- `hookscore.py`·`title.py`·`content_quality.py`는 **영어 토큰·라틴 문자 길이 기준**이다. 한국어 원고를 넣으면 점수가 아니라 오독이 나온다(§10-5·§11-4 실측).
- 그래서 2차의 본체는 **규칙(프롬프트·체크리스트) 이식**이고, 스크립트는 ①규격 계산 ②숫자·중복 같은 언어 중립 항목 ③n-gram·중복 후보 추출에만 쓴다.
- 4종 모두 MIT → 내부 사용·수정 자유. 다만 배포물에 원문·템플릿을 그대로 넣을 때는 출처를 표기한다.

---

## 10. 기획부 — 에대리 (youtube-skills + youtube-agent-skill)

### 10-1. 숏폼 첫 3초 훅 (youtube-skills `Y10`) — 고정 규칙으로 채택

기존 "첫 2초 훅" 규격(11-13 숏폼 9대 규율)은 **그대로 두고** 그 위에 세 가지를 얹는다.

1. **프레임 1(0~1초)에 페이오프 또는 긴장을 말과 자막으로 동시에.** 소리를 꺼도 성립해야 한다(온스크린 텍스트 필수).
2. **인트로 금지**: 로고 스팅 · 슬로우 줌 · "안녕하세요" 금지. 한 초를 인트로에 쓰면 그 초는 회수되지 않는다.
3. **엔딩 루프 문장**: 마지막 컷이 첫 컷으로 되돌아 읽히게 하는 한 문장을 대본에 명시한다.

- 대본 첫 줄은 **제목의 약속을 다시 말한다**(`Y7` Restate-and-Raise). 제목과 무관한 첫 문장은 8초 이탈 1순위다.
- 승인 전 확인: 기획 카드에 "프레임 1 자막 / 첫 발화 / 루프 문장" 3칸이 비면 1차 반려.
- 근거: `references/hook-formulas.md` Y10, `references/algorithm-heuristics.md`(첫 3초·패키징·60자 컷).

### 10-2. 21개 훅 공식 — 한국어 대응표

`skills/yt-script/hooks.json` 21식의 **형태**를 우리 말로 옮긴 것이다. 도구의 영어 정규식 분류는 한국어를 못 읽으므로(§10-5), 공식 판정은 이 표로 사람이 한다.

| # | 공식(id) | 한국어 형태 |
|---|---|---|
| 1 | The Statistic | 모르는 숫자를 툭 던지고 그 결과를 붙인다 |
| 2 | Someone Else's Result | 이름 있는 누군가의 결과 → 그 방법 |
| 3 | The Mistake | 지금 하고 있는 실수를 지목한다 |
| 4 | Contrarian Flip | 통념을 말하고 뒤집는다 |
| 5 | The Reveal | 특정한 것을 보여주겠다 하고 바로 보여준다 |
| 6 | The Superlative | 그 카테고리 최고·최악·최속 하나 |
| 7 | The Clock | 시간으로 보상을 한정한다 |
| 8 | I Tried It | 비용을 밝힌 1인칭 실험 |
| 9 | The Question | 검색창에 친 그 질문 그대로 |
| 10 | Before and After | 두 상태를 한 번에 자른다 |
| 11 | The Teardown | 실물을 공개적으로 뜯는다 |
| 12 | The Stack | 도구 둘을 붙인 하나의 결과 |
| 13 | The Warning | 곧 치를 비용을 경고한다 |
| 14 | The List | 개수를 첫 줄에 밝힌 목록 |
| 15 | The Receipt | 결과물 먼저, 설명 나중 |
| 16 | The Insider | 시스템 안쪽에서 본 정보 |
| 17 | The Impossible Claim | 안 믿길 주장을 먼저 하고 증명한다 |
| 18 | The Comparison | 이름 둘, 승자 하나 |
| 19 | The Origin | 결과가 어디서 왔는지 |
| 20 | The Deadline | 날짜에 바뀐다 |
| 21 | The Direct Address | 첫 6단어 안에 시청자를 지목한다 |

- `hooks.json`의 `fails_when`도 함께 읽는다. 대표적으로: 1번은 숫자 출처를 말할 수 없으면 쓰지 않는다, 2번은 이름을 못 대면 다른 공식을 쓴다(수치 창작 금지).
- 상위 규칙 5개(`rules`): 제목 약속을 첫 문장에서 확인 / 아이디어 하나 / 구체성이 크기보다 낫다 / 약속한 결과물은 20초 안에 보여준다 / 자기소개로 시작하지 않는다.

### 10-3. 고CTR 제목 — 3안 의무화

- 제목은 **3안 이상**(권장 5안). 각 안에 ①공식(21식 또는 `Y1~Y11`) ②**썸네일이 대신 말할 것** ③이 회차에 맞는 이유 1줄을 붙인다. 1안만 내는 기획은 반려.
- `title.py`로 기계 점검: 제목 60자(데스크톱)·40자(모바일) 컷, 썸네일-제목 단어 중복, 썸네일 4단어 초과, 모호어, 숫자 유무, 대문자 남용.
- **한국어 주의**: 60/40은 라틴 문자 실측값이다. 한국어 제목 길이는 그 숫자로 판정하지 않고 **스튜디오 모바일 미리보기 실물**로 본다. `title.py`는 중복·숫자·모호어 항목만 근거로 쓴다.
- 우리 규격으로 채택하는 것: **썸네일 3단어 상한**, **제목과 썸네일은 같은 말을 두 번 하지 않는다**, **숫자·이름·날짜가 형용사보다 강하다**.
- A/B는 대표 승인 후 업로드 단계의 Test & Compare로만 한다. 기획 단계에서 임의 업로드·예약 금지(기존 원칙).

### 10-4. 설명란 첫 150자 훅 (youtube-skills `yt-description-writer`)

- 3층 구조: **훅(첫 150자)** / 본문(150~1,000자) / 말단(링크·해시태그).
- 첫 150자에 ①검색어 ②이 영상이 주는 것 ③"더 보기"를 눌러야 하는 이유. 인사말·채널 소개로 시작 금지.
- 숏폼은 챕터 없음. 해시태그 3~5개(앞 3개가 제목 위에 노출).
- 쿠팡 파트너스 링크 **영상당 1개 고정**은 유지하되, 링크는 본문 층에 둔다 — 첫 150자에 링크를 넣으면 검색 스니펫이 오염된다.

### 10-5. `hookscore.py` — 쓸 수 있는 것과 못 쓰는 것 (실측)

```
$ python3 skills/yt-script/hookscore.py --hook "상사가 회식에서 나만 빼고 얘기했다"
  SPECIFICITY 0 / ADDRESS 26 / STAKES 22 / CURIOSITY 24 / BREVITY 0
  VERDICT 9 WEAK / formula Unclassified
```

- 5개 축은 **영어 단어 사전**(FILLER·VAGUE·CONCRETE·YOU·STAKE·CURIOSITY 정규식) 기반이다. 한국어 훅은 SPECIFICITY·BREVITY가 0으로 떨어지고 공식 분류도 Unclassified가 된다 — 훅이 나빠서가 아니라 **도구가 한국어를 못 읽어서**다.
- 결론: 한국어 훅 점수는 **보고서에 인용 금지**. 대신 ①영어 가제목을 쓸 때 ②5축을 체크리스트로 **손으로** 채점할 때(숫자/호명/손실/궁금증/길이)만 쓴다.
- 도구 자신의 경고도 있다: 낮은 점수는 "다시 보라"는 신호일 뿐, 높은 점수가 성공 보장이 아니다.

### 10-6. 에대리 제출 규격 (기획 카드에 그대로 붙인다)

```
- 훅 3안 (각각: 공식 번호 · 프레임1 자막 · 첫 발화 · 루프 문장)
- 제목 3안 (각각: 공식 · 썸네일이 맡을 말 · 1줄 근거)
- 설명란 첫 150자 초안
- 이 회차가 상위 영상 대비 더하는 것 1문장 (없으면 기획 반려)
```

---

## 11. 리서치부 — 큐사원 · 스타큐 (youtube-agent-skill + claude-seo + marketingskills)

### 11-1. `/yt-viral` — 절대 조회수가 아니라 **채널 자기 중앙값 대비 배율**

- 원칙: 400k 조회가 200만 채널에서는 평범한 날이고, 중앙값 3만 채널의 400k가 공부할 대상이다. 그래서 배율로만 줄 세운다.
- **채널당 최소 4편**. 모자라면 도구가 그 채널을 건너뛰고 `skipped` 줄에 남긴다 — 3편으로 만든 배율은 근거가 아니다.
- 입력: `[{"channel":"…","title":"…","views":412000,"url":"…","duration":613}, …]`
- 실행: `python3 skills/yt-viral/swipe.py collected.json --min 2.0`
- 읽는 법: **배율이 신호**이고 `formula` 줄은 제목에 대한 판정일 뿐, 왜 터졌다는 주장이 아니다(도구 docstring 명시).
- 제출물: 배율 2.0x 이상 5편 + 각 공식 + 이들이 공유하는 구조 1가지 + **이번 주 우리가 실제로 만들 수 있는 것**.
- 수집은 공개 목록만. 로그인 세션·계정 자격증명 사용 금지(도구 원문 규칙). `yt-dlp`는 이 환경에 없다(실측) → 공개 페이지/수동 목록으로 채운다.

### 11-2. `/yt-comment` — 4분류 후 답글

1. **질문** — 답한다. 반복되는 질문은 다음 영상 주제로 올린다.
2. **정정** — 맞으면 바로 인정하고 고맙다고 한다. 확인 못 할 사실로 논쟁하지 않는다.
3. **칭찬** — 몇 개만, 그 댓글에 있던 구체적인 것을 집어서. 똑같은 "감사합니다"벽은 자동처럼 읽힌다.
4. **미끼** — 답하지 않는다. 대꾸를 쓰지 않는다.

- 답글 30단어 이내, 첫 문장에 답, 이모지는 우리 답글이 쓰는 경우만, 하지 않기로 한 영상 약속 금지.
- 고정 댓글 1개 지정: 가장 좋은 댓글이 아니라 **가장 많은 사람이 가진 질문**.

### 11-3. `keyword_discover.py` — 롱테일 후보·중복 검사 (실사용)

**모드 1 — 오프라인 n-gram (순수 표준 라이브러리)**

```bash
python3 scripts/keyword_discover.py --crawl crawl-summary.json --json
```

- 입력은 `crawl_site.py` 산출물이지만 **직접 만들어도 된다**: `{"pages":[{"url","status":200,"title","meta_description","h1":[…],"body":"…"}]}`. 경쟁 상위 글·우리 기존 글의 제목/첫 문단/소제목만 모아 넣으면 된다.
- 실측(한국어 4페이지): `keywords 50 · questions 16 · cannibalization 3`. 상위 후보 `연말 선물`(빈도 5·문서 2), `월세 세액공제 조건` 등이 뽑히고, 중복 후보로 `연말 선물 추천`(2페이지, h1·title)이 잡혔다.
- 토크나이저가 유니코드라 **한국어 어절도 정상**이다. 다만 조사·어미가 붙은 채로 2·3-gram이 되므로 결과는 "후보"로만 쓴다.

**모드 2 — 자동완성 (구글)**

```bash
python3 scripts/keyword_discover.py --seeds "연말정산" --autocomplete --json
```

- 실측: 한국어 10건 수집(`연말정산 미리보기`·`연말정산 기간`·`연말정산 환급금 조회`·`연말정산 간소화 서비스`…), `autocomplete_status: ok`.

**한계 2가지 — 반드시 알고 쓴다**

- 추론 질문이 **영어 템플릿**이다(`What is X?`·`How does X work?`). 한국어 원고에 그대로 쓸 수 없다 → 질문형 소제목 후보를 뽑는 참고용.
- `search_volume`·`difficulty_score`는 `null`(`unmeasured_discovery`)이다. **순위·검색량 근거로 보고하지 않는다.**
- 네이버 자동완성은 curl로 못 받는다(실측 빈 응답). 네이버 후보는 브라우저 화면에서 보고, **출처(구글/네이버 화면)를 적는다**.

### 11-4. `content_quality.py` · `content_humanize.py` — 되는 것만

| 도구 | 실측 결과 | 판정 |
|---|---|---|
| `content_quality.py` | 한국어 본문 overall 66/100, flags `low-density`·`thin-content`, note **"CJK 감지 — entity·phrase 신호는 영어 전용, 점수 비교 불가"** | 점수 인용 금지. flags가 뜨는지만 "얇은 글" 신호로 참고 |
| `content_humanize.py` | 제로폭 문자 실측: `zero-width-space 1`·`space(NBSP) 1` 제거, ZWJ는 보존 | 문구 치환은 영어 목록이라 한국어 무변화. **붙여넣기 잔여물 제거용**으로 쓴다 |

### 11-5. marketingskills에서 가져온 규칙 (프롬프트 이식)

- **검색 의도 4분류**: 정보형 / 상업형(구매 전 비교) / 거래형 / 내비게이션. 주제 카드 맨 위에 의도 1개를 먼저 적는다.
- **키워드 배치(네이버 대응)**: 제목 앞쪽 · 첫 문단 · 소제목 · 본문 첫 100자 · 태그. **밀도 목표치는 만들지 않는다**(강제 반복 금지).
- **롱테일 우선**: 넓은 머리 키워드 1개보다 자동완성에 실제로 뜨는 2~3단어 조합 3개.
- **정보 이득 게이트(핵심)**: "지금 상위 결과에 없는 무엇을 이 글이 더하는가"를 1문장으로 못 쓰면 그 글은 쓰지 않는다. 애드포스트 독창성 심사와 직결된다.
- **AI 티 금지**: 대조 공개("X가 아니라 Y"), 부정 나열, 자기 질문 후 자답, 상투구("바쁜 현대인이라면"), 짧은 카피의 엠대시. 우리 1인칭 구어체와 충돌하지 않는 선에서만 적용.
- **seo-audit 우선순위**(크롤/색인 → 기술 → 온페이지 → 품질 → 권위): 네이버 블로그는 크롤·기술 레이어를 우리가 못 만진다 → **온페이지·품질 2단만** 사용.

### 11-6. 리서치부 체크리스트 (주제 카드에 붙인다)

- [ ] 검색 의도 1개 명시
- [ ] 롱테일 3개 + 출처(구글 자동완성 / 네이버 화면)
- [ ] 상위 5편 대비 **정보 이득 1문장**
- [ ] 기존 26편·예약분과 제목/소제목 중복 없음(`keyword_discover` cannibalization 또는 수동 대조표)
- [ ] 우리 블로그가 실제로 쓸 수 있는 주제인가(사이트 적합성)
- [ ] 태그 8종 초안 = 롱테일 3 + 변형·동의어 5
- [ ] 시즌성(날씨·정책 일정) 날짜 확인

---

## 12. 쟈부장 — 『아카이브 수』 발행 전 SEO 5대 체크

**원칙: 5개 중 하나라도 비면 발행하지 않는다.** 통과는 자동 점수가 아니라 아래 항목의 실물 확인으로 판정한다.

**먼저 읽을 것 — Google 기준을 네이버에 그대로 쓰지 않는다**

| 스킬이 말하는 것(Google) | 우리 『아카이브 수』(네이버) 대응 |
|---|---|
| title tag 50~60자 | 글 제목 — 검색어를 앞쪽에, 모바일 피드에서 잘리지 않는 길이(실물 확인) |
| meta description 130~150자 | **첫 문단 2~3문장** = 검색 스니펫 노출 구간 |
| H1·H2 구조 | 소제목 6개(발행 시 15px 굵게·왼쪽 정렬) |
| URL slug | 없음(네이버 자동) → 대신 **태그 8종** |
| 이미지 alt | 에디터 이미지 설명(대체 텍스트) + 파일명 |
| 내부 링크 | 같은 블로그 이전 글 1~2개 링크 |

### ① 검색 의도 — 쿼리 1개와 의도가 정해져 있는가

- 대상 쿼리 1개와 의도(정보형/비교형/구매 전)를 글 상단 메모에 적는다.
- 제목·첫 문단이 그 의도에 **바로 답하는가**. "다들 아시죠?"류 도입부는 스니펫을 낭비한다.
- 비교형이면 표 1개, 정보형이면 단계·체크리스트 1개를 반드시 넣는다(검색·AI가 인용하기 좋은 블록).

### ② 롱테일 — 자동완성에 실제로 뜨는 3개를 잡았는가

- 롱테일 3개를 적고 1개는 제목 앞쪽, 1개는 소제목, 1개는 첫 100자에 둔다.
- 태그 8종 = 롱테일 3 + 변형·동의어 5(기존 8종 규격 유지).
- **금지**: 같은 검색어를 소제목마다 반복. 키워드 스터핑은 AI 인용에서 -8%로 측정된 항목이다.

### ③ 정보 이득 — 이 글만의 1문장이 있는가 (중복 배제)

- "상위 5편에 없는 무엇을 이 글이 더하는가" 1문장. 없으면 발행하지 않는다 — 애드포스트 독창성 심사와 네이버 중복 판정에 그대로 걸린다.
- 기존 글·예약분과 제목/소제목 중복 확인: `keyword_discover`의 `cannibalization_candidates` 또는 26편 목록 대조.
- 같은 주제 재발행은 **갱신**으로 처리한다(제목 유지 + 내용 보강 + 날짜). 새 글로 찍어내지 않는다.

### ④ 가독성·구조 — 모바일에서 읽히는가

- 소제목 6개, 각 소제목 첫 문장에 결론(두괄식), 문단 2~3줄, 모바일 엔터 줄바꿈 유지.
- 이미지 2~3장(상황·비교·예시), 텍스트·워터마크 없는 깨끗한 이미지, 이미지 설명·파일명에 검색어 1회.
- AI 티·붙여넣기 잔여물: `content_humanize.py`로 제로폭·NBSP 확인 + 대조 공개·자답·상투구 육안 확인.
- 1인칭 구어체 유지, 허위 체험담 금지.

### ⑤ 발행 전 실물 4대 + 발행 후 24~48시간

- 발행 화면 실물 확인: ①소제목 굵기 ②태그 8개 등록 ③링크 실클릭(수익형만) ④공정위 문구(수익형만). 하나라도 빠지면 그 자리에서 고친다.
- 발행 후 24~48시간: 네이버 통합검색에서 제목·롱테일로 실제 노출되는지 확인하고 유입 쿼리를 기록(주간 결산 반영).
- 노출 0이면 제목·첫 문단을 **갱신**하고 태그를 조정한다. 재발행 금지.

### 12-1. 3차 실물 검수 ↔ `ffmpeg-skill` 연동 (블로그 삽입 자산)

- 블로그에 들어가는 이미지·GIF·영상은 3차 실물 검수에서 실측한다.
  - 이미지: `python3 scripts/probe.py img.png` → 가로·세로·용량(실측: 1920×945 PNG 436,509B). 카드뉴스는 1080×1350 유지.
  - 삽입 영상/GIF: `probe.py`로 길이·fps·용량, `look.py`로 시트 1장 — 검은 바·자막 잘림·1프레임 결함 확인.
  - 본문 텍스트: `content_humanize.py`(제로폭·NBSP) + 육안.
- 판정문에는 **누가 봤는지**를 적는다(1차 §4 규칙과 동일).

---

## 13. 2차 주의사항 (위반 시 반려)

1. 한국어 원고·훅·제목에 영어 기준 점수(`hookscore`·`title`·`content_quality`)를 **인용하지 않는다**.
2. `swipe.py`는 채널당 4편 미만이면 판정하지 않는다. 3편으로 만든 배율은 근거가 아니다.
3. `keyword_discover`의 영어 질문 템플릿·검색량 `null`을 실적으로 보고하지 않는다.
4. 네이버 자동완성은 자동 수집하지 않는다(차단). 브라우저 화면 확인 후 출처를 적는다.
5. 외부 자동 퍼블리싱 경로(`lib.publish`·pixfaro·publora·YouTube API 업로드)는 쓰지 않는다.
6. 도구는 손이다. 자동 PASS를 품질 통과로 보고하지 않는다(1차 §8-3 동일).
7. 1시간 사이클·1·2·3차 게이트·고정사양(보이스·BGM·프레임·캐릭터·숏폼 9대 규율)은 **불변**.

---

## 14. 2차 실측 검증 로그 (2026-12-15 05:20~05:23 KST)

```
[claude-seo] keyword_discover --crawl(한국어 4페이지)
  → keywords 50 · questions 16 · cannibalization 3
  → 상위 "연말 선물"(freq 5, doc 2) · "월세 세액공제 조건" …
  → 중복 후보 "연말 선물 추천"(2페이지, h1·title)
[claude-seo] keyword_discover --seeds "연말정산" --autocomplete
  → autocomplete_status ok · 한국어 10건(연말정산 미리보기 / 기간 / 환급금 조회 …)
[claude-seo] content_quality(한국어 본문) → overall 66/100, flags low-density·thin-content,
  note "CJK text detected … score is not directly comparable"
[claude-seo] content_humanize(제로폭 삽입) → zero-width-space 1 · space 1 제거, ZWJ 보존
[youtube-agent-skill] hookscore --hook "상사가 회식에서 나만 빼고 얘기했다"
  → SPECIFICITY 0 / ADDRESS 26 / STAKES 22 / CURIOSITY 24 / BREVITY 0 · VERDICT 9 WEAK · Unclassified
[youtube-agent-skill] title.py --title "회식에서 나만 빠진 이유 3가지" --thumb "나만 빼고"
  → 17자 · 100/100 · 숫자·중복 항목 통과(길이 컷은 라틴 기준이라 한국어 미적용)
[youtube-agent-skill] swipe.py(샘플 5편·1채널, --min 1.5) → 3.99x / 2.69x 검출(중앙값 15,300)
[youtube-skills] memory.py where → youtube-memory 없음 → init → 생성 확인
[youtube-skills] judge.py prompt --draft draft.md → 49줄 judge 브리프 생성(rubric·gold 없음 상태 정상)
[ffmpeg-skill] probe.py(카드뉴스 PNG) → 1920×945 · 436,509B
[환경] 네이버 자동완성 curl → 빈 응답 / Google 자동완성(한국어) → 정상 / trafilatura·node 없음
```

→ **2차 4종 중 스크립트는 6개가 이 환경에서 그대로 돈다**(hookscore·title·swipe·keyword_discover·content_quality·content_humanize). 크롤·감사 자동화(`crawl_site.py`·`audit`)와 node 스크립트는 환경 미비로 **미적용**이다.

---

## 15. 참고

- 저장소: https://github.com/sumin8951-art/sb-tools
- 기존 파이프라인: `subong-video/`(수봉TV) · `cheose-lipsync/`(처세) · `motion-fx/`(2D 모션)
- 이 문서의 역할: 기존 파이프라인을 **대체**하지 않는다. 앞뒤에 `probe`(입구)와 `check`·`look`(출구)을 붙이는 것이 목적이다. 2차는 기획·리서치 단계 앞에 "훅·제목·키워드·중복" 관문을 붙이는 것이다.
