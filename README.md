# 🛡️ Security Inform

매일 아침 새로 공개되거나 주목받은 **보안 취약점 브리핑**을 정리해 쌓아가는 정적 아카이브 블로그입니다.

- **사이트**: https://pyeon-pyeon.github.io/security_inform/
- **저장소**: https://github.com/pyeon-pyeon/security_inform
- **출처**: KISA 보호나라 · CISA KEV · NVD
- **방식**: 순수 정적 HTML/CSS/JS (빌드 과정 없음) → GitHub Pages(레거시 빌드)가 `gh-pages` 브랜치 루트를 그대로 서빙
  - `main`과 `gh-pages`는 항상 같은 내용으로 유지합니다. (`gh-pages`는 `main`의 미러)

## 주요 기능

- **상단 탭 3개**: `🛡️ 취약점 브리핑`(매일 아침 신규 취약점 피드) · `📘 오펜스 유형`(SOC 관제 오펜스 유형 정리) · `🔍 실무 분석 사례`(관제 실무 분석 사례)
- 다크 모드 기본 + 라이트/다크 테마 토글 (브라우저에 설정 저장)
- 제목 · CVE 번호 · 제품명 · 요약 통합 검색 (`/` 키로 포커스)
- 심각도 필터 (`전체` / `긴급` / `높음` / `보통`), 출처 필터 (`전체` / `KISA` / `CISA KEV` / `NVD`)
- **날짜 목차 사이드바** (데스크톱 ≥ 960px, 왼쪽 고정): 월별 접기/펼치기(최신 월 기본 펼침), 날짜별 항목 수·긴급 항목 빨간 점, `전체 보기` / 날짜 선택 / `이 달만` 보기
- **모바일(≤ 959px)**: 사이드바가 헤더의 **`목차` 버튼 → 슬라이드 드로어**로 접히고, 날짜를 누르면 드로어가 닫히며 해당 날짜를 표시
- **페이지네이션**: 날짜 그룹 3일씩 묶어 페이지로 나눔 (10일 = 4페이지: 3·3·3·1). `← 이전` / 페이지 번호 / `다음 →` + `1–3일차 / 전체 10일 · 51건` 요약, 페이지 이동 시 피드 상단으로 스크롤. 검색·필터·날짜 선택 시 1페이지로 초기화
- 날짜별 그룹(최신순) 카드 목록 — `2026-12-28` → `2026-12-19`
- 카드 클릭 시 상세 모달: **요약 · 발생 원리 · 이유 · 악용 예시 · 해결 방법 · 권고 조치 · 원문 출처**
- 항목 딥링크: `#v=<id>` (예: `…/security_inform/#v=2026-12-28-nemesiis-cve-2026-142748-update`) — 다른 페이지에 있어도 해당 항목 모달이 바로 열림
- **오펜스 유형 탭**: 제목·대응 우선순위·본문 검색, 카테고리 필터(`전체`/`FW`/`WEB`/`VPN`/`MALWARE`/`DLP`), 카드에서 상세 모달(마크다운 렌더링: 제목·표·목록·인용·코드·링크) → 연결된 **실무 분석 사례** 칩을 누르면 해당 사례 모달로 바로 이동
- **실무 분석 사례 탭**: 검색, 카테고리 필터, **대응 결과** 필터(데이터에 있는 값에서 자동 생성), 카드에서 상세 모달 → 관련 **오펜스 유형** 칩으로 이동
- 탭 · 항목 딥링크: `#tab=briefing|types|cases`, `#type=<type-id>`, `#case=<case-id>` (조합 예: `#tab=types&type=web-sql-injection`)
- 모바일·데스크톱 반응형

## 디렉터리 구조

```
.
├── index.html          # 페이지 마크업
├── style.css           # 테마·레이아웃 스타일
├── app.js              # 데이터 로딩·검색·필터·상세 모달
├── .nojekyll           # Jekyll 빌드 없이 정적 파일 그대로 서빙
├── data/
│   ├── index.json      # 날짜 목록(최신순) 예: ["2026-12-28", "2026-12-27", ...]
│   ├── 2026-12-19.json # 하루치 취약점 항목 배열
│   ├── …
│   ├── 2026-12-28.json
│   ├── offense-types.json  # 오펜스 유형 9건 (SOC 학습/관제 기록)
│   └── soc-cases.json      # 실무 분석 사례 11건 (SOC 학습/관제 기록)
└── README.md
```

## 데이터 형식

### `data/index.json`

최신 날짜가 먼저 오도록 정렬된 날짜 문자열 배열입니다. 페이지는 이 목록을 읽어 각 날짜 파일을 순서대로 불러옵니다.

```json
["2026-12-28", "2026-12-27", "…", "2026-12-19"]
```

### `data/YYYY-MM-DD.json`

해당 날짜의 취약점 항목 배열입니다. 각 항목의 스키마는 아래와 같습니다.

```json
[
  {
    "id": "2026-12-28-nemesiis-cve-2026-142748-update",
    "date": "2026-12-28",
    "source": "KISA",
    "severity": "urgent",
    "title": "[업데이트] NemesIIS(Windows IIS ASP.NET) 3,000+ 서버 대규모 침해 보고",
    "product": "Microsoft Windows IIS · ASP.NET (.NET Framework)",
    "cve": "CVE-2026-142748 (CVSS 9.8 · EPSS 99.8%)",
    "summary": "한 줄 요약",
    "cause": "발생 원리 · 이유",
    "example": "악용 예시",
    "fix": "해결 방법 · 패치/임시 완화책",
    "action": "권고 조치 한 줄 요약",
    "url": "https://…"
  }
]
```

- `severity`: `urgent`(긴급) · `high`(높음) · `medium`(보통)
- `source`: `KISA` · `CISA KEV` · `NVD`
- `id`: 전체에서 고유한 값 (딥링크·모달 식별에 사용)

### `data/offense-types.json`

오펜스 유형 배열입니다. 루트가 배열이며 각 항목은 다음과 같습니다.

```json
[
  {
    "id": "web-sql-injection",
    "title": "[WEB] SQL 인젝션 공격 탐지",
    "category": "WEB",
    "priority": "신속 분석 후차단",
    "related_case_ids": ["web-char-case-cast-sql-injection"],
    "content_md": "## 공격 유형\n…",
    "last_edited": "2026-12-16"
  }
]
```

- `category`: `FW` · `WEB` · `VPN` · `MALWARE` · `DLP`
- `priority`: `선차단 후분석` · `신속 분석 후차단` · `정상 여부 판단` · `정책 기반 대응` · `추가 조치 불필요`
- `content_md`: 상세 모달에 렌더링되는 마크다운(HTML은 이스케이프 후 처리)

### `data/soc-cases.json`

실무 분석 사례 배열입니다. 루트가 배열이며 각 항목은 다음과 같습니다.

```json
[
  {
    "id": "web-char-case-cast-sql-injection",
    "title": "[WEB] CHAR·CASE·CAST 기반 SQL 인젝션 탐지 사례",
    "category": "WEB",
    "verdict": "미확정",
    "result": "차단 우선 검토",
    "related_type_ids": ["web-sql-injection"],
    "content_md": "## 관측 내용\n…",
    "last_edited": "2026-12-16"
  }
]
```

- `verdict`: `정탐` · `오탐` · `미확정` / `result`: `분석 중` · `차단 우선 검토` · `기차단` · `차단 완료` · `정상 처리` (대응 결과 필터는 데이터에 있는 값으로 자동 생성)
- `related_type_ids` ↔ `related_case_ids`는 서로 대응하는 양방향 참조입니다. `index.json`과 날짜별 브리핑 파일(`YYYY-MM-DD.json`)은 그대로 두어 매일 아침 스케줄러가 영향을 받지 않습니다.

## 새 브리핑 추가하기 (매일 아침 자동 업데이트용)

1. 해당 날짜 브리핑을 `data/YYYY-MM-DD.json` 파일로 저장합니다. (하루치 항목들의 JSON 배열, 위 스키마)
2. `data/index.json` 맨 앞에 새 날짜를 추가합니다. (이미 있으면 중복 추가하지 않음, 최신순 유지)
3. `main`에 커밋·푸시한 뒤, `gh-pages` 브랜치도 `main`과 같게 맞춰 푸시하면 1~2분 안에 GitHub Pages에 자동 반영됩니다.

```bash
cd repos/security_inform
git pull origin main
git add data/YYYY-MM-DD.json data/index.json
git commit -m "data: add YYYY-MM-DD briefing"
git push origin main
git push origin main:gh-pages --force   # Pages가 서빙하는 브랜치 미러 동기화
```

> `index.json`은 날짜만 관리하고, 카드 정렬은 페이지가 `index.json`의 순서를 그대로 따릅니다.
> 사이트는 `fetch('./data/index.json')` 후 각 날짜 JSON을 병렬로 읽으므로, 날짜 파일을 추가하고 `index.json`만 갱신하면 별도 빌드 없이 바로 반영됩니다.

### 참고: GitHub Pages 설정

- Pages 소스: `gh-pages` 브랜치 / 루트(`/`) — 레거시 빌드(`build_type: legacy`), HTTPS 적용
- `.nojekyll`이 루트에 있어 Jekyll 변환 없이 정적 파일을 그대로 서빙합니다.
- Pickle GitHub 앱 토큰에는 `pages:write` 권한이 없어 Pages 설정 변경 API는 호출할 수 없습니다. 소스를 `main`으로 바꾸려면 저장소 Settings → Pages에서 직접 변경하면 되고, 그 뒤에는 `gh-pages` 미러 푸시가 필요 없어집니다.

## 라이선스 / 출처

각 취약점 정보의 저작권은 원문 출처(KISA 보호나라, CISA, NVD, 각 벤더·보안 뉴스)에 있으며, 이 저장소는 공개된 정보를 요약·정리해 아카이브합니다. 정확한 내용은 항목의 **원문 출처** 링크에서 확인하세요.
