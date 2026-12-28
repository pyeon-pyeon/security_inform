# 🎬 security_inform 30초 보안 Shorts 자동 제작·업로드 파이프라인

**서버비 0원**으로 매일 아침 세로형(1080×1920) YouTube Shorts 1편을 자동으로 만들고
**비공개(private)** 상태로 유튜브에 올려 주는 파이프라인입니다.

- 나레이션: **`edge-tts`** (무료 Microsoft 한국어 음성, API 키 불필요 · 기본 목소리 `ko-KR-InJoonNeural`)
- 화면: **Pillow** 로 그린 다크 테마 슬라이드 6장 (훅 → 비유 → 한 줄 정리 → CVE 카드 → 대응 체크리스트 → 아웃트로)
- 영상 합성: **ffmpeg** (H.264 + AAC · 1080×1920 · `yuv420p` · `+faststart`)
- 업로드: **YouTube Data API v3** (OAuth refresh token 3개만 GitHub Secrets 에 넣으면 끝)
- 실행 장소: **GitHub Actions** (ubuntu-latest · 표준 러너라 추가 서버 없음)

> ⚠️ **중요 원칙**
> - 업로드 기본값은 **`private`(비공개)** 입니다. 유튜브 정책상 앱 심사를 받지 않으면 자동 업로드는 비공개로만 올라갑니다. Studio/YouTube 앱에서 내용을 5초 확인하고 **공개**로 바꾸는 것이 안전합니다.
> - 이 폴더는 **`main` 브랜치에만** 있습니다. GitHub Pages(블로그)는 `gh-pages` 브랜치를 그대로 서빙하므로 블로그에는 아무 영향이 없습니다.

---

## 📁 폴더 구조

```
shorts/
├── README.md                      ← 지금 이 문서 (처음 1회 설정 가이드)
├── requirements.txt               ← Python 패키지
├── .gitignore                     ← out/, client_secret.json 등 제외
├── data/
│   └── 2026-12-28.json            ← 쇼츠 전용 대본 (6장면 + 나레이션 + 유튜브 메타데이터)
├── scripts/
│   ├── render_short.py            ← 대본/브리핑 → 나레이션 + 슬라이드 + mp4 + metadata.json
│   ├── upload_youtube.py          ← mp4 를 YouTube Data API v3 로 비공개 업로드
│   └── get_youtube_token.py       ← PC 에서 딱 1번 실행: refresh token 발급 도우미
└── workflow-template/
    └── build-short.yml            ← GitHub Actions 워크플로우(.github/workflows/build-short.yml)
```

> 워크플로우 파일이 `.github/workflows/build-short.yml` 에 이미 들어가 있다면 `workflow-template/` 은 복사본입니다. 없다면 아래 **0단계**에서 1분 만에 GitHub 웹 UI로 붙여 넣으면 됩니다.

---

## 🚀 처음 1회 설정 — 5단계 (총 15~20분)

### 0단계. (워크플로우 활성화) `shorts/out` 에 아티팩트가 보이지 않을 때

GitHub 저장소 → **Actions** 탭 → `🎬 Daily Short — build & upload` 가 목록에 보이면 이미 활성화된 것입니다.
보이지 않으면:

1. 저장소 → **Add file → Create new file**
2. 파일 이름: `.github/workflows/build-short.yml`
3. `shorts/workflow-template/build-short.yml` 파일 내용을 **그대로 전체 복사·붙여넣기**
4. 오른쪽 위 **Commit changes** → Actions 탭이 자동으로 열립니다.

---

### 1단계. 유튜브 채널 준비 (이미 있으면 건너뛰기)

1. 유튜브 앱/웹 로그인 → 프로필 → **채널 만들기** → 이름 `security_inform` 등 원하는 이름으로 **브랜드 채널** 생성
2. (휴대폰 확인) 같은 계정으로 한 번 로그인되어 있어야 업로드 권한이 이어집니다.

### 2단계. Google Cloud 프로젝트 + YouTube Data API v3 켜기

1. <https://console.cloud.google.com/> 접속 → 위쪽 **프로젝트 선택** → **새 프로젝트** → 이름 `security-inform-shorts` → 만들기
2. 왼쪽 메뉴 **API 및 서비스 → 라이브러리** → `YouTube Data API v3` 검색 → **사용** 클릭
3. **API 및 서비스 → OAuth 동의 화면**
   - User Type: **외부(External)** → 만들기
   - 앱 이름: `security_inform Shorts` · 지원 이메일: 본인 메일
   - 범위(Scopes): **범위 추가 또는 삭제** → `https://www.googleapis.com/auth/youtube.upload` 검색해 추가 → 저장
   - **테스트 사용자(Test users)**: **+ ADD USERS** → 업로드할 본인 Google 계정 이메일 추가 ⭐ (이걸 빼먹으면 로그인 거부됩니다)
   - (권장) **게시 상태(Publishing status)** → **프로덕션으로 게시**.
     테스트 상태로 두면 refresh token 이 **7일마다 만료**됩니다. 개인용이니 '확인되지 않은 앱' 경고가 나오면 `고급 → 안전하지 않은 앱으로 이동`을 누르면 됩니다.
4. **API 및 서비스 → 사용자 인증 정보 → + 사용자 인증 정보 만들기 → OAuth 클라이언트 ID**
   - 애플리케이션 유형: **데스크톱 앱(Desktop app)** → 이름 `shorts-uploader` → 만들기
   - **JSON 다운로드** → 컴퓨터에 `client_secret.json` 이름으로 저장

### 3단계. PC(또는 Mac)에서 토큰 발급 — 딱 1번!

터미널을 열고 저장소 폴더에서:

```bash
python -m pip install -r shorts/requirements.txt
python shorts/scripts/get_youtube_token.py --client-secret ~/Downloads/client_secret_xxxx.json
```

1. 브라우저가 자동으로 열리면 **업로드할 유튜브 채널 계정**으로 로그인 → 권한 허용
2. 터미널에 아래 3줄이 출력됩니다. 복사해 두세요.

```
YT_CLIENT_ID=1234567890-xxxxxxxx.apps.googleusercontent.com
YT_CLIENT_SECRET=GOCSPX-xxxxxxxxxxxxxxxx
YT_REFRESH_TOKEN=1//0gxxxxxxxxxxxxxxxxxxxxxxxx
```

> 💡 비밀값이므로 캡처·공유·Git 커밋 금지! (저장하려면 `--save yt_secrets.env` 옵션 — `.gitignore` 에 이미 제외됨)

### 4단계. GitHub Secrets 에 3개 등록

GitHub 저장소 → **Settings → Secrets and variables → Actions → New repository secret** 로 3개를 하나씩:

| 이름 (Secret) | 값 |
|---|---|
| `YT_CLIENT_ID` | 3단계의 첫 번째 값 |
| `YT_CLIENT_SECRET` | 3단계의 두 번째 값 |
| `YT_REFRESH_TOKEN` | 3단계의 세 번째 값 |

(선택) **Variables** 탭에 `YT_PRIVACY_STATUS` 를 만들어 `private` / `unlisted` / `public` 중 하나를 넣으면 기본 공개 범위를 바꿀 수 있습니다. **비워 두면 `private`.**

### 5단계. 첫 실행 → 비공개 영상 확인 → 공개 전환

1. 저장소 → **Actions** → `🎬 Daily Short — build & upload` → **Run workflow** → (날짜 비워 두고) **Run workflow**
2. 2~3분 뒤 성공하면:
   - **Artifacts** → `short-<번호>` → `short.mp4` · `metadata.json` · `frames/*.png` 다운로드 가능 (Secrets 가 없어도 여기까지는 항상 성공!)
   - 업로드까지 됐다면 로그에 `업로드 완료! videoId=...` 와 `https://youtu.be/...` 링크가 찍힙니다.
3. YouTube Studio → **콘텐츠** → **비공개** 영상 확인 → 문제없으면 **공개**로 전환 🎉

---

## 🤖 매일 자동으로 돌리기

1. **아침 8시(KST) 매일 자동 실행**: `.github/workflows/build-short.yml` 에서 아래 주석을 해제해 커밋

   ```yaml
   schedule:
     - cron: "0 23 * * *"   # 23:00 UTC = 다음 날 08:00 KST
   ```

2. **그날 대본이 있으면** `shorts/data/YYYY-MM-DD.json` 을 사용하고,
   **없으면** `data/YYYY-MM-DD.json` (일일 브리핑)에서 가장 눈에 띄는 1건(긴급도·CVSS·악용 예시 유무로 채점)을 골라 자동으로 쇼츠 대본을 만들어요.
   날짜 파일이 아예 없으면 가장 최근 대본/브리핑으로 대신 렌더링합니다.
3. **대본을 직접 쓰고 싶은 날**: `shorts/data/YYYY-MM-DD.json` 를 추가하고 `main` 에 push → `paths: shorts/data/**.json` 트리거로 자동 실행됩니다.

> 하루 업로드 쿼터: YouTube Data API 무료 한도 10,000 units/일, 업로드 1회 ≈ 1,600 units → **하루 6편까지 무료**. 매일 1편이면 충분합니다.

---

## 🧪 로컬에서 직접 실행해 보기

준비물: Python 3.10+, **ffmpeg/ffprobe**, 한글 폰트(Noto Sans CJK KR / 나눔고딕 / Apple SD Gothic Neo / 맑은 고딕 중 하나), `pip install -r shorts/requirements.txt`

```bash
# 오늘(또는 최신) 대본으로 렌더링 → shorts/out/short.mp4 + metadata.json + frames/
python shorts/scripts/render_short.py

# 특정 날짜 · 특정 대본
python shorts/scripts/render_short.py --date 2026-12-28 --out-dir shorts/out
python shorts/scripts/render_short.py --script shorts/data/2026-12-28.json --out-dir shorts/out

# edge-tts 없이 이미 가진 나레이션 mp3/wav 로 렌더링 테스트 (폴백)
python shorts/scripts/render_short.py --date 2026-12-28 --audio 내_나레이션.mp3 --out-dir shorts/out

# 다른 목소리 · 속도
python shorts/scripts/render_short.py --voice ko-KR-HyunsuMultilingualNeural --rate +6%

# 업로드 없이 요청 내용만 미리보기 (dry-run)
python shorts/scripts/upload_youtube.py --video shorts/out/short.mp4 --dry-run

# 실제 업로드 (Secrets 대신 환경변수로 직접)
YT_CLIENT_ID=... YT_CLIENT_SECRET=... YT_REFRESH_TOKEN=... \
  python shorts/scripts/upload_youtube.py --video shorts/out/short.mp4 --metadata shorts/out/metadata.json
```

### `render_short.py` 주요 옵션

| 옵션 | 설명 |
|---|---|
| `--date YYYY-MM-DD` | 날짜 지정 (기본: 오늘 KST → 없으면 최신 파일) |
| `--script PATH` | 쇼츠 대본 JSON 직접 지정 (브리핑 형식 JSON도 가능) |
| `--out-dir DIR` | 출력 폴더 (기본 `shorts/out`, mp4·metadata.json·frames/ 생성) |
| `--out PATH` | 최종 mp4 경로 직접 지정 |
| `--voice NAME` | edge-tts 목소리 (기본 `ko-KR-InJoonNeural`, 예: `ko-KR-HyunsuMultilingualNeural`, `ko-KR-SunHiNeural`) |
| `--rate +14%` / `--pitch +0Hz` | 말하기 속도 · 음높이 (기본 `+14%`) |
| `--audio FILE` | edge-tts 대신 사용할 나레이션 음성(mp3/wav) — 장면 길이는 음성 길이에 비례 배분 |
| `--font PATH` | 한글 폰트 직접 지정 (기본: 시스템에서 자동 탐색) |
| `--keep-temp` | 작업용 중간 파일(`out/_work`) 유지 |

---

## 📝 쇼츠 대본 JSON 형식 (`shorts/data/YYYY-MM-DD.json`)

```jsonc
{
  "date": "2026-12-28",
  "source_id": "2026-12-28-brook-web-cmd-injection",   // 브리핑 항목 id (참고용)
  "source_url": "https://…",                          // 출처 링크
  "severity": "high",                                 // urgent=긴급 / high=높음 / medium=보통
  "severity_label": "높음",                           // (선택) 배지 문구 직접 지정
  "badge": "오늘의 30초 보안",
  "scenes": [
    { "type": "hook",      "image": "assets/2026-12-28/scene1.png", "eyebrow": "…", "headline": "…\n…", "sub": "…", "caption": "…", "narration": "…" },
    { "type": "analogy",   "label": "…", "headline": "…", "quote": "…", "rows": [ { "chip": "정상", "tone": "ok", "text": "…" }, { "chip": "실제", "tone": "bad", "text": "…" } ], "caption": "…", "narration": "…" },
    { "type": "punchline", "label": "…", "headline": "…", "left_box": { "tag": "사용자 입력", "code": "username" }, "right_box": { "tag": "서버 명령", "code": "os.system()" }, "points": ["…", "…"], "caption": "…", "narration": "…" },
    { "type": "cve",       "label": "…", "cve": "CVE-2026-160555", "product": "…", "score": "9.8", "score_label": "…", "plain": "…", "caption": "…", "narration": "…" },
    { "type": "action",    "label": "…", "headline": "…", "items": ["…", "…", "…"], "caption": "…", "narration": "…" },
    { "type": "outro",     "headline": "매일 아침 **30초 보안**", "brand": "security_inform", "line": "…", "cta": "…", "caption": "", "narration": "…" }
  ],
  "metadata": {
    "title": "… #Shorts",
    "description": "…\n\n#Shorts #보안 …",
    "tags": ["보안", "취약점", "CVE", "Shorts"],
    "categoryId": "28",
    "privacyStatus": "private"
  }
}
```

- **`**강조**`** 로 감싼 부분은 강조 색으로 표시됩니다. `\n` 으로 줄바꿈을 직접 지정할 수 있습니다.
- 장면에 **`"image"`** (예: `assets/2026-12-28/scene1.png`, `shorts/` 또는 대본 JSON 폴더 기준)를 넣으면 그 장면은 1080×1920 풀블리드 이미지 + 은은한 켄번즈 줌(1.0↔1.08, 장면마다 번갈아) + 상·하단 다크 스크림 위 고대비 배지·자막으로 렌더링됩니다. `"image"` 가 없는 장면은 기존 다크 카드 슬라이드로 폴백합니다.
- 장면마다 `narration` 이 있으면 **장면별로 따로 음성을 합성**해 길이가 자동 동기화됩니다.
- `caption` 은 화면 아래 자막 박스(비우면 숨김), `metadata` 는 `upload_youtube.py` 가 그대로 사용합니다.
- 6장면 외 타입은 자동으로 `hook` 으로 대체됩니다.

---

## 🩺 문제 해결 (FAQ)

| 증상 | 원인 · 해결 |
|---|---|
| Actions 로그에 `GitHub Actions is not permitted to create or approve pull requests` / workflow 파일이 안 보임 | 0단계처럼 GitHub 웹 UI 에서 `.github/workflows/build-short.yml` 을 직접 생성하세요. |
| 로그에 `YouTube 업로드 건너뜀 — GitHub Secrets 가 아직 없습니다` | 정상입니다(종료코드 0). 4단계 Secrets 3개를 등록하세요. MP4 는 Artifacts 에 있습니다. |
| `invalid_grant` / `unauthorized` | OAuth 앱이 '테스트' 상태면 refresh token 이 **7일 후 만료**됩니다. Google Cloud → OAuth 동의 화면에서 **프로덕션으로 게시**하거나 3단계를 다시 실행하세요. |
| `403 quotaExceeded` | 하루 업로드 쿼터 초과(≈6편/일). 내일 다시 시도하거나 `YT_PRIVACY_STATUS` 로 공개 범위를 조정하세요. |
| `403 accessNotConfigured` | Google Cloud 에서 **YouTube Data API v3** 가 '사용' 상태인지 확인하세요. |
| 한글이 □(두부) 박스로 보임 | 한글 폰트를 못 찾은 경우입니다. `--font /경로/NotoSansCJKkr-Regular.ttf` 로 지정하거나 `sudo apt-get install -y fonts-noto-cjk` (워크플로우에는 이미 포함). |
| `edge-tts` 합성 실패 (네트워크 차단 환경) | `--audio 내_나레이션.mp3` 로 기존 음성을 넣어 렌더링하세요. |
| ffmpeg 없음 | `sudo apt-get install -y ffmpeg` (macOS: `brew install ffmpeg`, Windows: `winget install Gyan.FFmpeg`). |
| 영상이 60초를 넘김 | `--rate +10%` 로 속도를 올리거나 각 장면 `narration` 을 짧게 줄이세요. (Short는 60초 이하 권장) |

---

## 🔐 보안 · 비용 메모

- **비용 0원**: GitHub Actions 무료 시간(퍼블릭 저장소는 무제한) + edge-tts 무료 + YouTube Data API 무료 쿼터. 유료 API 키·서버·GPU 없음.
- **비밀값**: `YT_CLIENT_SECRET` / `YT_REFRESH_TOKEN` 은 GitHub Secrets 에만 두세요. `client_secret.json`, `yt_secrets.env` 는 `.gitignore` 에 제외되어 있습니다. 실수로 노출되면 Google Cloud → 사용자 인증 정보에서 클라이언트 삭제(재발급) 후 Secrets 도 갱신하세요.
- **업로드 권한 범위**: `youtube.upload` 스코프만 요청합니다 (채널 읽기/삭제 불가).
- **공개 전 확인**: 자동 업로드는 `private` 기본값이므로, 공개 전환은 사람이 직접 확인 후 진행합니다.
- **출처 표기**: `metadata.description` 에 원문 링크와 `security_inform` 브랜드를 남기고, 대본은 브리핑 데이터(`data/YYYY-MM-DD.json`)를 근거로 작성합니다.
