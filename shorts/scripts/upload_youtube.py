#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
upload_youtube.py — 렌더링된 세로 Shorts MP4 를 YouTube Data API v3 로 업로드

- 환경변수 YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN 을 읽습니다.
- 세 값이 없으면 안내만 출력하고 종료코드 0 으로 끝납니다. (GitHub Actions 가 실패하지 않고
  MP4 아티팩트는 그대로 남습니다.)
- 기본 공개 범위는 "private" (비공개) 입니다. YT_PRIVACY_STATUS=unlisted|public 또는
  --privacy 로 바꿀 수 있습니다.
- metadata.json 의 title / description / tags 를 읽어 #Shorts 를 보장하고, 카테고리는
  Science & Technology(28) 로 설정합니다.

사용 예:
  python shorts/scripts/upload_youtube.py --video shorts/out/short.mp4 --metadata shorts/out/metadata.json
  python shorts/scripts/upload_youtube.py --video shorts/out/short.mp4 --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SHORTS_DIR = SCRIPT_DIR.parent
REPO_ROOT = SHORTS_DIR.parent

CATEGORY_SCIENCE_TECH = "28"
VALID_PRIVACY = ("private", "unlisted", "public")
MAX_TITLE = 100
MAX_DESC = 5000
MAX_TAGS_CHARS = 480  # YouTube 태그 합계 500자 제한 여유분


def log(msg: str) -> None:
    print(f"[upload_youtube] {msg}", flush=True)


def ensure_shorts_in_title(title: str) -> str:
    title = (title or "오늘의 30초 보안").replace("\n", " ").strip()
    if "#Shorts" not in title and "#shorts" not in title.lower():
        room = MAX_TITLE - len(" #Shorts")
        title = (title if len(title) <= room else title[:room].rstrip()) + " #Shorts"
    return title[:MAX_TITLE].rstrip()


def ensure_shorts_in_description(desc: str, tags: list[str]) -> str:
    desc = (desc or "").strip()
    lines = [desc] if desc else []
    if "#Shorts" not in desc and "#shorts" not in desc.lower():
        lines.append("#Shorts")
    # 태그 중 해시태그로 아직 없는 것 3개까지 추가
    extra = []
    for t in tags or []:
        tag = str(t).strip().lstrip("#")
        if not tag or any(ch.isspace() for ch in tag):
            continue
        if f"#{tag}" not in "\n".join(lines) and len(extra) < 3:
            extra.append(f"#{tag}")
    if extra:
        lines.append(" ".join(extra))
    out = "\n".join(lines).strip()
    return out[:MAX_DESC]


def clean_tags(tags: list[str]) -> list[str]:
    out: list[str] = []
    total = 0
    for t in tags or []:
        tag = str(t).strip().lstrip("#")
        if not tag:
            continue
        cost = len(tag) + (1 if len(tag) >= 4 and " " in tag else 0) + 1
        if total + cost > MAX_TAGS_CHARS:
            break
        out.append(tag)
        total += cost
    return out[:30]


def load_metadata(meta_path: Path | None, video: Path) -> dict:
    if meta_path and meta_path.is_file():
        return json.loads(meta_path.read_text(encoding="utf-8"))
    sibling = video.with_name("metadata.json")
    if sibling.is_file():
        return json.loads(sibling.read_text(encoding="utf-8"))
    return {}


def build_video_body(meta: dict, privacy: str) -> dict:
    tags = clean_tags(meta.get("tags") or [])
    title = ensure_shorts_in_title(meta.get("title") or "")
    description = ensure_shorts_in_description(meta.get("description") or "", tags)
    return {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": str(meta.get("categoryId") or CATEGORY_SCIENCE_TECH),
            "defaultLanguage": "ko",
            "defaultAudioLanguage": "ko",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="YouTube Shorts 업로더 (YouTube Data API v3)")
    ap.add_argument("--video", default=str(SHORTS_DIR / "out" / "short.mp4"), help="업로드할 mp4 경로")
    ap.add_argument("--metadata", default=None, help="metadata.json 경로 (기본: 영상 옆 metadata.json)")
    ap.add_argument("--privacy", default=None, help="private | unlisted | public (기본 private)")
    ap.add_argument("--dry-run", action="store_true", help="실제 업로드 없이 요청 내용만 출력")
    args = ap.parse_args()

    video = Path(args.video)
    if not video.is_file():
        print(f"[upload_youtube] 오류: 영상 파일이 없습니다: {video}", file=sys.stderr)
        return 1

    meta = load_metadata(Path(args.metadata) if args.metadata else None, video)
    privacy = (args.privacy or os.environ.get("YT_PRIVACY_STATUS") or meta.get("privacyStatus")
               or "private").strip().lower()
    if privacy not in VALID_PRIVACY:
        log(f"알 수 없는 공개 범위 '{privacy}' → 'private' 로 조정합니다.")
        privacy = "private"

    body = build_video_body(meta, privacy)

    if args.dry_run:
        print("──────────── YouTube 업로드 요청 (dry-run) ────────────")
        print(f"파일: {video} ({video.stat().st_size / 1024 / 1024:.2f} MB)")
        print(json.dumps(body, ensure_ascii=False, indent=2))
        print("──────────────────────────────────────────────────────")
        return 0

    client_id = os.environ.get("YT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YT_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YT_REFRESH_TOKEN", "").strip()
    missing = [n for n, v in (("YT_CLIENT_ID", client_id), ("YT_CLIENT_SECRET", client_secret),
                              ("YT_REFRESH_TOKEN", refresh_token)) if not v]
    if missing:
        log("YouTube 업로드 건너뜀 — GitHub Secrets 가 아직 없습니다: " + ", ".join(missing))
        log("영상(MP4)과 metadata.json 은 Actions 아티팩트에 저장되어 있습니다.")
        log("처음 1회 설정은 shorts/README.md 의 5단계를 따라 해 주세요.")
        log("(이 메시지는 정상 동작이며 종료코드는 0 입니다.)")
        return 0

    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.errors import HttpError
        from googleapiclient.http import MediaFileUpload
    except ImportError as e:
        print("[upload_youtube] 오류: Google API 패키지가 없습니다. "
              "`pip install -r shorts/requirements.txt` 를 먼저 실행하세요.", file=sys.stderr)
        print(f"  ({e})", file=sys.stderr)
        return 1

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    try:
        youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
        media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=-1, resumable=True)
        log(f"YouTube 업로드 시작: '{body['snippet']['title']}' (privacy={privacy})")
        request = youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                log(f"  진행률 {int(status.progress() * 100)}%")
        vid = response.get("id", "")
        log(f"업로드 완료! videoId={vid}")
        log(f"  · 짧은 링크: https://youtu.be/{vid}")
        log(f"  · YouTube Studio: https://studio.youtube.com/video/{vid}/edit")
        if privacy == "private":
            log("  · 비공개 상태입니다. 내용 확인 후 Studio 에서 '공개'로 바꾸면 됩니다.")
        return 0
    except HttpError as e:
        print("[upload_youtube] YouTube API 오류:", file=sys.stderr)
        try:
            detail = json.loads(e.content.decode("utf-8"))
            print(json.dumps(detail, ensure_ascii=False, indent=2), file=sys.stderr)
        except Exception:
            print(str(e), file=sys.stderr)
        print("\n힌트:\n"
              "  · 403 quotaExceeded: 하루 업로드 쿼터(10,000 units, 업로드 1회=1,600 units)를 초과했습니다. 내일 다시 시도하세요.\n"
              "  · 400 invalid_grant / unauthorized: refresh token 이 만료됐을 수 있습니다. OAuth 앱이 '테스트' 상태면 7일마다 만료되니\n"
              "    Google Cloud 에서 게시 상태를 '프로덕션'으로 바꾸거나 get_youtube_token.py 를 다시 실행하세요.\n"
              "  · 403 accessNotConfigured: Google Cloud 에서 YouTube Data API v3 가 '사용'인지 확인하세요.",
              file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"[upload_youtube] 업로드 실패: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
