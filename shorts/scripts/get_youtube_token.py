#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
get_youtube_token.py — YouTube 업로드용 OAuth 토큰을 PC/Mac 에서 딱 1번 발급하는 도우미

준비물: Google Cloud 에서 OAuth 클라이언트 ID(데스크톱 앱)를 만들고 내려받은 client_secret.json

실행:
  pip install -r shorts/requirements.txt
  python shorts/scripts/get_youtube_token.py
  (또는) python shorts/scripts/get_youtube_token.py --client-secret ~/Downloads/client_secret_xxx.json

브라우저가 열리면 업로드에 쓸 YouTube 채널(브랜드 채널)로 로그인하고 권한을 허용하세요.
스크립트가 YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN 세 값을 출력합니다.
→ GitHub 저장소 Settings → Secrets and variables → Actions 에 같은 이름으로 3개 등록하면 끝!
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def main() -> int:
    ap = argparse.ArgumentParser(description="YouTube 업로드용 refresh token 발급 도우미")
    ap.add_argument("--client-secret", default="client_secret.json",
                    help="Google Cloud 에서 받은 OAuth 클라이언트 JSON (기본 client_secret.json)")
    ap.add_argument("--port", type=int, default=0,
                    help="로컬 콜백 포트 (기본 0 = 자동 선택)")
    ap.add_argument("--save", default=None,
                    help="(선택) 결과를 저장할 파일 경로. 예: yt_secrets.env  ※ 절대 Git 에 커밋하지 마세요!")
    args = ap.parse_args()

    cs_path = Path(args.client_secret).expanduser()
    if not cs_path.is_file():
        print(f"오류: client_secret.json 을 찾을 수 없습니다: {cs_path}\n"
              "  · Google Cloud Console → API 및 서비스 → 사용자 인증 정보 → OAuth 클라이언트 ID(데스크톱 앱) → JSON 다운로드\n"
              "  · 파일 이름을 client_secret.json 으로 바꿔 이 명령을 실행한 폴더에 두거나 --client-secret <경로> 로 지정하세요.",
              file=sys.stderr)
        return 2

    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        print("오류: google-auth-oauthlib 패키지가 없습니다.\n"
              "  먼저 `pip install -r shorts/requirements.txt` 를 실행하세요.", file=sys.stderr)
        return 2

    try:
        raw = json.loads(cs_path.read_text(encoding="utf-8"))
        info = raw.get("installed") or raw.get("web") or {}
        client_id = info.get("client_id", "")
        client_secret = info.get("client_secret", "")
    except Exception as e:  # noqa: BLE001
        print(f"오류: 클라이언트 JSON 을 읽지 못했습니다: {e}", file=sys.stderr)
        return 2

    print("브라우저가 열리면 업로드에 사용할 YouTube 채널로 로그인해 권한을 허용해 주세요...")
    flow = InstalledAppFlow.from_client_secrets_file(str(cs_path), scopes=SCOPES)
    try:
        creds = flow.run_local_server(port=args.port, prompt="consent", access_type="offline")
    except Exception as e:  # noqa: BLE001
        print(f"오류: OAuth 인증 실패: {e}", file=sys.stderr)
        print("  · OAuth 동의 화면의 '테스트 사용자'에 본인 Google 계정이 등록되어 있는지 확인하세요.", file=sys.stderr)
        return 1

    refresh_token = getattr(creds, "refresh_token", None)
    client_id = getattr(creds, "client_id", None) or client_id
    client_secret = getattr(creds, "client_secret", None) or client_secret
    if not refresh_token:
        print("오류: refresh token 이 발급되지 않았습니다. 같은 계정으로 다시 실행해 주세요 "
              "(이미 허용한 앱이면 Google 계정 → 보안 → 타사 앱 액세스에서 권한을 제거 후 재시도).",
              file=sys.stderr)
        return 1

    block = (
        "# ── GitHub 저장소 Settings → Secrets and variables → Actions → New repository secret ──\n"
        f"YT_CLIENT_ID={client_id}\n"
        f"YT_CLIENT_SECRET={client_secret}\n"
        f"YT_REFRESH_TOKEN={refresh_token}\n"
    )
    print("\n========================= 복사해서 GitHub Secrets 에 등록하세요 =========================")
    print(block)
    print("=======================================================================================")
    print("1) GitHub 저장소 → Settings → Secrets and variables → Actions")
    print("2) New repository secret 로 위 3개를 하나씩 등록 (이름은 왼쪽 대문자 그대로)")
    print("3) (선택) 공개 범위를 바꾸고 싶으면 Variables 탭에 YT_PRIVACY_STATUS = private|unlisted|public")
    print("4) Actions 탭 → '🎬 Daily Short — build & upload' → Run workflow")
    print("\n※ 이 값들은 비밀번호처럼 다뤄 주세요. 파일로 저장했다면 절대 Git 에 커밋하지 마세요.")

    if args.save:
        out = Path(args.save).expanduser()
        out.write_text(block, encoding="utf-8")
        print(f"\n(저장됨: {out} — Git 에 커밋되지 않도록 주의하세요)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
