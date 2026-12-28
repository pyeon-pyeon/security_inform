# 🛡️ Security Inform

매일 아침 새로 공개되거나 주목받은 **보안 취약점 브리핑**을 정리해 쌓아가는 정적 아카이브 블로그입니다.

- **사이트**: https://pyeon-pyeon.github.io/security_inform/
- **출처**: KISA 보호나라 · CISA KEV · NVD
- **방식**: 순수 정적 HTML/CSS/JS (빌드 과정 없음) → GitHub Pages가 `main` 브랜치 루트에서 그대로 서빙

## 주요 기능

- 다크 모드 기본 + 라이트/다크 테마 토글 (브라우저에 설정 저장)
- 제목 · CVE 번호 · 제품명 · 요약 통합 검색 (`/` 키로 포커스)
- 심각도 필터 (`전체` / `긴급` / `높음` / `보통`), 출처 필터 (`전체` / `KISA` / `CISA KEV` / `NVD`)
- 날짜별 그룹(최신순) 카드 목록 — `2026-12-28` → `2026-12-19`
- 카드 클릭 시 상세 모달: **요약 · 발생 원리 · 이유 · 악용 예시 · 해결 방법 · 권고 조치 · 원문 출처**
- 항목 딥링크: `#v=<id>` (예: `…/security_inform/#v=2026-12-28-nemesiis-cve-2026-142748-update`)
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
│   └── 2026-12-28.json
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

## 새 브리핑 추가하기 (매일 아침 자동 업데이트용)

1. 해당 날짜 브리핑을 `data/YYYY-MM-DD.json` 파일로 저장합니다. (하루치 항목들의 JSON 배열, 위 스키마)
2. `data/index.json` 맨 앞에 새 날짜를 추가합니다. (이미 있으면 중복 추가하지 않음)
3. `main` 브랜치에 커밋·푸시하면 1~2분 안에 GitHub Pages에 자동 반영됩니다.

```bash
git add data/YYYY-MM-DD.json data/index.json
git commit -m "data: add YYYY-MM-DD briefing"
git push origin main
```

> `index.json`은 날짜만 관리하고, 카드 정렬은 페이지가 `index.json`의 순서를 그대로 따릅니다.

## 라이선스 / 출처

각 취약점 정보의 저작권은 원문 출처(KISA 보호나라, CISA, NVD, 각 벤더·보안 뉴스)에 있으며, 이 저장소는 공개된 정보를 요약·정리해 아카이브합니다. 정확한 내용은 항목의 **원문 출처** 링크에서 확인하세요.
