"""Integration test script for POST /intake/transcribe using real Whisper.

Uploads the synthetic WAV fixture (backend/tests/fixtures/test-speech.wav)
to the actual FastAPI /intake/transcribe endpoint without mocking Whisper.

Default mode uses FastAPI's TestClient with a synthetic Receptionist user so it
works even when the database or uvicorn server is not running. You can also
target a live running server by passing --base-url and --token (or --email and
--password).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app import models  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.routers.auth import get_current_user  # noqa: E402

DEFAULT_AUDIO_PATH = (
    Path(__file__).resolve().parent / "fixtures" / "test-speech.wav"
)


def _synthetic_receptionist() -> models.User:
    return models.User(
        id=999999,
        name="Synthetic Test Receptionist",
        email="synthetic-test-receptionist@example.com",
        password_hash="synthetic-test-only",
        role="Receptionist",
        is_active=True,
    )


def run_via_testclient(audio_path: Path, language: str) -> tuple[int, dict]:
    previous_override = app.dependency_overrides.get(get_current_user)
    app.dependency_overrides[get_current_user] = _synthetic_receptionist

    try:
        client = TestClient(app)
        with audio_path.open("rb") as audio_file:
            response = client.post(
                "/intake/transcribe",
                files={"audio": (audio_path.name, audio_file, "audio/wav")},
                data={"language": language},
            )
        return response.status_code, response.json()
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_current_user, None)
        else:
            app.dependency_overrides[get_current_user] = previous_override


def run_via_http(
    base_url: str,
    audio_path: Path,
    language: str,
    token: str | None,
    email: str | None,
    password: str | None,
) -> tuple[int, dict]:
    import httpx

    base = base_url.rstrip("/")
    bearer_token = token

    if not bearer_token:
        if not (email and password):
            raise ValueError(
                "Provide --token or both --email and --password when using --base-url."
            )
        login_resp = httpx.post(
            f"{base}/auth/login",
            json={"email": email, "password": password},
            timeout=30.0,
        )
        login_resp.raise_for_status()
        bearer_token = login_resp.json()["access_token"]

    with audio_path.open("rb") as audio_file:
        response = httpx.post(
            f"{base}/intake/transcribe",
            headers={"Authorization": f"Bearer {bearer_token}"},
            files={"audio": (audio_path.name, audio_file, "audio/wav")},
            data={"language": language},
            timeout=120.0,
        )

    try:
        body = response.json()
    except Exception:
        body = {"raw_text": response.text}
    return response.status_code, body


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Test POST /intake/transcribe with real Whisper transcription."
    )
    parser.add_argument(
        "--audio",
        type=Path,
        default=DEFAULT_AUDIO_PATH,
        help="Path to the synthetic WAV audio file.",
    )
    parser.add_argument(
        "--language",
        default="en",
        choices=["en", "hi", "pa"],
        help="Language form parameter for /intake/transcribe (default: en).",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Optional live server URL (e.g. http://127.0.0.1:8000).",
    )
    parser.add_argument("--token", default=None, help="Optional JWT bearer token.")
    parser.add_argument("--email", default=None, help="Optional login email.")
    parser.add_argument("--password", default=None, help="Optional login password.")
    args = parser.parse_args()

    audio_path = args.audio.resolve()
    if not audio_path.is_file():
        print(f"ERROR: Audio file not found: {audio_path}", file=sys.stderr)
        return 1

    print(f"Uploading synthetic test audio: {audio_path}")
    print(f"Language parameter: {args.language}")

    if args.base_url:
        print(f"Target: {args.base_url.rstrip('/')}/intake/transcribe")
        status_code, payload = run_via_http(
            args.base_url,
            audio_path,
            args.language,
            args.token,
            args.email,
            args.password,
        )
    else:
        print("Target: FastAPI TestClient -> POST /intake/transcribe (real Whisper)")
        status_code, payload = run_via_testclient(audio_path, args.language)

    print(f"HTTP Status: {status_code}")
    print("Complete Response:")
    print(json.dumps(payload, indent=2, ensure_ascii=False))

    if status_code != 200:
        print("FAIL: Expected HTTP 200.", file=sys.stderr)
        return 1

    transcript = str(payload.get("transcript", "")).lower()
    expected_keywords = ["fever", "headache", "sore throat"]
    missing = [word for word in expected_keywords if word not in transcript]
    if missing:
        print(
            f"WARN: Transcript did not contain expected keywords: {missing}",
            file=sys.stderr,
        )
        return 1

    print("PASS: Real Whisper transcribed the synthetic audio accurately.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
