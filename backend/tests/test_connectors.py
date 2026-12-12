"""Each connector end to end through the worker, with the platform APIs simulated."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from app.extensions import db
from app.models import AccountStatus, MediaFile, MediaStatus, MediaType, Publication, PublicationTarget, SocialAccount
from app.models.mixins import utc_now
from app.platforms.base import TokenBundle
from app.platforms.base.http_client import OfficialHTTPClient
from app.platforms.linkedin.connector import escape_commentary
from app.services.credential_service import CredentialService
from app.services.publication_orchestrator import PublicationOrchestrator
from app.utils.errors import ExternalAPIError


def reply(status=200, body=None, headers=None):
    return httpx.Response(status, json=body if body is not None else {}, headers=headers)


@pytest.fixture()
def platform_api(app, monkeypatch):
    """Route outgoing calls to canned answers; anything unexpected fails the test."""
    app.config.update(
        META_GRAPH_API_VERSION="v23.0",
        MEDIA_PUBLIC_BASE_URL="https://media.example.com",
        MEDIA_URL_SIGNING_KEY="test-signing-key",
    )
    calls, routes = [], []

    def fake(self, method, url, **kwargs):
        calls.append((method, url))
        for expected_method, fragment, response in routes:
            if method == expected_method and fragment in url:
                return response
        raise AssertionError(f"Unexpected platform call: {method} {url}")

    monkeypatch.setattr(OfficialHTTPClient, "request", fake)
    return routes, calls


def make_media(app, user, kind):
    media_id = str(uuid4())
    extension, mime = (".mp4", "video/mp4") if kind == "VIDEO" else (".jpg", "image/jpeg")
    path = Path(app.config["STORAGE_ROOT"], "media", media_id + extension)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"0" * 1024)
    media = MediaFile(
        id=media_id, user_id=user.id, original_filename="clip" + extension, storage_key=f"media/{media_id}{extension}",
        media_type=MediaType(kind).value, status=MediaStatus.READY.value, mime_type=mime, extension=extension,
        byte_size=1024, width=720, height=1280, checksum_sha256=uuid4().hex * 2, media_metadata={},
    )
    db.session.add(media)
    db.session.commit()
    return media


def publish(app, user, platform, media, runs=1):
    account = SocialAccount(
        user_id=user.id, platform=platform, platform_account_id=f"{platform}-1", display_name=platform,
        status=AccountStatus.CONNECTED.value, account_data={},
        scopes=["pages_show_list", "pages_read_engagement", "pages_manage_posts"],
    )
    db.session.add(account)
    db.session.commit()
    CredentialService().save_tokens(account, TokenBundle(access_token="fake-token", expires_at=utc_now() + timedelta(hours=1), scopes=account.scopes))
    target = PublicationTarget(
        social_account=account, platform=platform, media_file=media, status="PENDING", caption="Bonjour",
        title="Titre" if platform == "youtube" else None, hashtags=["test"], platform_metadata={},
    )
    publication = Publication(user_id=user.id, idempotency_key=str(uuid4()), request_fingerprint="c" * 64, global_caption="Bonjour", hashtags=[], targets=[target])
    db.session.add(publication)
    db.session.commit()
    orchestrator = PublicationOrchestrator()
    for _ in range(runs):
        target.next_retry_at = None
        db.session.commit()
        assert orchestrator.process_next()
        db.session.refresh(target)
    return target


@pytest.mark.parametrize("kind", [None, "IMAGE"])
def test_facebook_text_and_photo(app, user, platform_api, kind):
    routes, _ = platform_api
    routes += [("POST", "/feed", reply(body={"id": "fb-post"})), ("POST", "/photos", reply(body={"id": "photo", "post_id": "fb-post"}))]
    target = publish(app, user, "facebook", make_media(app, user, kind) if kind else None)
    assert (target.status, target.remote_post_id) == ("PUBLISHED", "fb-post"), target.last_error_message


def test_facebook_video_is_polled_until_ready(app, user, platform_api):
    routes, _ = platform_api
    routes += [
        ("POST", "/videos", reply(body={"id": "fb-video"})),
        ("GET", "/fb-video", reply(body={"status": {"video_status": "ready"}})),
    ]
    target = publish(app, user, "facebook", make_media(app, user, "VIDEO"), runs=2)
    assert target.status == "PUBLISHED", target.last_error_message


@pytest.mark.parametrize("kind", ["IMAGE", "VIDEO"])
def test_instagram_container_then_publish(app, user, platform_api, kind):
    routes, calls = platform_api
    routes += [
        ("POST", "/media_publish", reply(body={"id": "ig-post"})),
        ("POST", "/ig-api-upload/", reply(body={"success": True})),
        ("POST", "/instagram-1/media", reply(body={"id": "container"})),
        ("GET", "/container", reply(body={"status_code": "FINISHED"})),
    ]
    target = publish(app, user, "instagram", make_media(app, user, kind))
    assert (target.status, target.remote_post_id) == ("PUBLISHED", "ig-post"), target.last_error_message
    assert sum("/media_publish" in url for _, url in calls) == 1


def test_youtube_resumable_upload_then_processing(app, user, platform_api):
    routes, _ = platform_api
    session = "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=abc"
    routes += [
        ("PUT", "upload_id=abc", reply(body={"id": "yt-video"})),
        ("POST", "/upload/youtube/v3/videos", reply(headers={"Location": session})),
        ("GET", "/youtube/v3/videos", reply(body={"items": [{"status": {"uploadStatus": "processed"}}]})),
    ]
    target = publish(app, user, "youtube", make_media(app, user, "VIDEO"), runs=2)
    assert (target.status, target.remote_post_id) == ("PUBLISHED", "yt-video"), target.last_error_message


@pytest.mark.parametrize("kind", ["IMAGE", "VIDEO"])
def test_tiktok_init_upload_then_status(app, user, platform_api, kind):
    routes, _ = platform_api
    routes += [
        ("POST", "creator_info", reply(body={"data": {"privacy_level_options": ["SELF_ONLY"]}, "error": {"code": "ok"}})),
        ("POST", "/video/init/", reply(body={"data": {"publish_id": "pid", "upload_url": "https://open-upload.tiktokapis.com/v/1"}})),
        ("POST", "/content/init/", reply(body={"data": {"publish_id": "pid"}})),
        ("PUT", "open-upload.tiktokapis.com", reply(201)),
        ("POST", "/status/fetch/", reply(body={"data": {"status": "PUBLISH_COMPLETE"}})),
    ]
    target = publish(app, user, "tiktok", make_media(app, user, kind), runs=2)
    assert target.status == "PUBLISHED", target.last_error_message


@pytest.mark.parametrize("platform,kind", [("facebook", None), ("youtube", "VIDEO")])
def test_expired_or_rejected_authorization_is_not_retried(app, user, platform_api, platform, kind):
    routes, calls = platform_api
    routes += [("POST", "", reply(401, {"error": {"code": 190, "message": "expired"}}))]
    target = publish(app, user, platform, make_media(app, user, kind) if kind else None)
    assert target.status == "FAILED" and target.next_retry_at is None
    assert len(calls) == 1


def test_server_error_is_scheduled_for_retry(app, user, platform_api):
    routes, _ = platform_api
    routes += [("POST", "/feed", reply(503, {"error": {"message": "down"}}, {"Retry-After": "120"}))]
    target = publish(app, user, "facebook", None)
    assert target.status == "RETRY_PENDING" and target.next_retry_at is not None


def test_timeout_on_a_single_call_post_is_not_repeated(app, user, platform_api, monkeypatch):
    def timeout(self, method, url, **kwargs):
        raise ExternalAPIError("timed out", code="PLATFORM_TIMEOUT", retryable=True)

    monkeypatch.setattr(OfficialHTTPClient, "request", timeout)
    target = publish(app, user, "facebook", None)
    assert (target.status, target.last_error_code) == ("FAILED", "PUBLICATION_OUTCOME_UNKNOWN")


def test_interrupted_single_call_post_is_not_repeated(app, user, platform_api):
    _, calls = platform_api
    target = publish(app, user, "facebook", None, runs=0)
    target.status = "UPLOADING"
    db.session.commit()
    assert PublicationOrchestrator().process_next()
    db.session.refresh(target)
    assert (target.status, target.last_error_code, calls) == ("FAILED", "PUBLICATION_OUTCOME_UNKNOWN", [])


def test_background_worker_jobs_run(app):
    from app.workers.scheduler import recover_worker_locks, run_publication_worker

    run_publication_worker(app)
    recover_worker_locks(app)


LINKEDIN_UPLOAD = "https://www.linkedin.com/dms-uploads/part"


def linkedin_routes(routes):
    routes += [
        ("POST", "/rest/posts", reply(201, headers={"x-restli-id": "urn:li:share:1"})),
        ("POST", "/rest/images", reply(body={"value": {"image": "urn:li:image:1", "uploadUrl": LINKEDIN_UPLOAD}})),
        ("POST", "action=initializeUpload", reply(body={"value": {"video": "urn:li:video:1", "uploadToken": "", "uploadInstructions": [{"uploadUrl": LINKEDIN_UPLOAD, "firstByte": 0, "lastByte": 1023}]}})),
        ("POST", "action=finalizeUpload", reply()),
        ("PUT", LINKEDIN_UPLOAD, reply(201, headers={"ETag": '"abc"'})),
        ("GET", "/rest/videos/", reply(body={"status": "AVAILABLE"})),
    ]


@pytest.mark.parametrize("kind,runs", [(None, 1), ("IMAGE", 1), ("VIDEO", 2)])
def test_linkedin_text_image_and_video(app, user, platform_api, kind, runs):
    routes, calls = platform_api
    linkedin_routes(routes)
    target = publish(app, user, "linkedin", make_media(app, user, kind) if kind else None, runs=runs)
    assert (target.status, target.remote_post_id) == ("PUBLISHED", "urn:li:share:1"), target.last_error_message
    assert sum("/rest/posts" in url for _, url in calls) == 1


def test_linkedin_unconfirmed_post_is_not_repeated(app, user, platform_api):
    routes, _ = platform_api
    routes += [("POST", "/rest/posts", reply(503))]
    target = publish(app, user, "linkedin", None)
    assert (target.status, target.last_error_code) == ("FAILED", "PUBLICATION_OUTCOME_UNKNOWN")


def test_linkedin_commentary_is_escaped():
    assert escape_commentary("C# (v2) #lancement") == "C\\# \\(v2\\) #lancement"
