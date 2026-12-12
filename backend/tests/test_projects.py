from __future__ import annotations

from datetime import timedelta

from app.extensions import db
from app.models import PublicationTarget
from app.models.mixins import utc_now
from app.platforms.base import AccountInfo, ConnectedAccount, TokenBundle
from app.platforms.facebook.connector import FacebookConnector
from app.services.publication_orchestrator import PublicationOrchestrator


def _project(client, name):
    response = client.post("/api/v1/projects", json={"name": name})
    assert response.status_code == 201, response.get_json()
    return response.get_json()["data"]["id"]


def _link(client, project_id, account_ids):
    return client.put(f"/api/v1/projects/{project_id}/accounts", json={"account_ids": account_ids})


def test_page_can_be_shared_between_projects(auth_client, account):
    first, second = _project(auth_client, "Boutique"), _project(auth_client, "Formation")
    for project_id in (first, second):
        assert _link(auth_client, project_id, [account.id]).status_code == 200
    listed = auth_client.get("/api/v1/projects").get_json()["data"]
    assert [[page["id"] for page in item["accounts"]] for item in listed] == [[account.id], [account.id]]


def test_publication_is_limited_to_project_pages(auth_client, account, publication_data):
    mine, empty = _project(auth_client, "Boutique"), _project(auth_client, "Vide")
    _link(auth_client, mine, [account.id])
    headers = {"Idempotency-Key": "project-publication-1"}

    refused = auth_client.post("/api/v1/publications", json={**publication_data, "project_id": empty}, headers=headers)
    assert refused.status_code == 422
    assert refused.get_json()["error"]["details"]["targets"][0]["code"] == "ACCOUNT_NOT_IN_PROJECT"

    created = auth_client.post("/api/v1/publications", json={**publication_data, "project_id": mine}, headers=headers)
    assert created.status_code == 202, created.get_json()

    def total(path):
        return auth_client.get(path).get_json()["data"]["total_publications"]

    assert total(f"/api/v1/dashboard?project_id={mine}") == 1
    assert total(f"/api/v1/dashboard?project_id={empty}") == 0
    assert len(auth_client.get(f"/api/v1/publications?project_id={empty}").get_json()["data"]) == 0

    assert auth_client.delete(f"/api/v1/projects/{mine}").status_code == 200
    kept = auth_client.get("/api/v1/publications").get_json()["data"]
    assert len(kept) == 1 and kept[0]["project_id"] is None


def test_project_rules(auth_client, account):
    project = _project(auth_client, "Boutique")
    assert auth_client.post("/api/v1/projects", json={"name": "Boutique"}).status_code == 409
    assert _link(auth_client, project, ["0" * 36]).status_code == 404
    assert auth_client.put("/api/v1/projects/unknown", json={"name": "x"}).status_code == 404
    renamed = auth_client.put(f"/api/v1/projects/{project}", json={"name": "Autre"})
    assert renamed.get_json()["data"]["name"] == "Autre"


def test_scheduled_publication_waits_for_its_time(auth_client, publication_data):
    def create(when, key):
        return auth_client.post("/api/v1/publications", json={**publication_data, "scheduled_at": when}, headers={"Idempotency-Key": key})

    assert create((utc_now() - timedelta(hours=1)).isoformat(), "schedule-past-1").status_code == 422
    assert create("2099-01-01T10:00:00", "schedule-naive-1").status_code == 422  # no timezone

    created = create((utc_now() + timedelta(hours=2)).isoformat(), "schedule-future-1")
    assert created.status_code == 202, created.get_json()
    assert created.get_json()["data"]["scheduled_at"].endswith("+00:00")
    orchestrator = PublicationOrchestrator()
    assert orchestrator.process_next() is False

    target = db.session.query(PublicationTarget).one()
    target.next_retry_at = utc_now() - timedelta(seconds=1)  # the scheduled time has come
    db.session.commit()
    assert orchestrator.repository.claim_next() is not None


def test_media_of_a_queued_publication_cannot_be_deleted(auth_client, account, image_media, publication_data):
    body = {**publication_data, "media_id": image_media.id}
    assert auth_client.post("/api/v1/publications", json=body, headers={"Idempotency-Key": "media-in-use-1"}).status_code == 202
    refused = auth_client.delete(f"/api/v1/media/{image_media.id}")
    assert (refused.status_code, refused.get_json()["error"]["code"]) == (409, "MEDIA_IN_USE")


def test_saved_platform_settings_apply_to_new_publications(auth_client, account, publication_data):
    assert auth_client.put("/api/v1/settings/platforms/youtube", json={"settings": {"privacyStatus": "unlisted"}}).status_code == 200
    from app.models import User
    from app.services.settings_service import SettingsService

    assert SettingsService().defaults_for(db.session.query(User).one().id, "youtube")["privacyStatus"] == "unlisted"


def test_account_connected_from_a_project_joins_it(app, auth_client, account, monkeypatch):
    app.config.update(FACEBOOK_APP_ID="id", META_APP_ID="id", META_APP_SECRET="secret", FACEBOOK_APP_SECRET="secret", FRONTEND_URL="http://front")
    project_id = _project(auth_client, "Nouvelle marque")
    _link(auth_client, project_id, [account.id])
    new_page = ConnectedAccount(info=AccountInfo(platform_account_id="page-456", display_name="Own Page"), tokens=TokenBundle(access_token="token", scopes=[]))
    monkeypatch.setattr(FacebookConnector, "build_authorization_url", lambda self, user, uri, state, code_challenge=None: f"https://example.com/?state={state}")
    monkeypatch.setattr(FacebookConnector, "connect_account", lambda *args, **kwargs: [new_page])

    assert auth_client.post("/api/v1/oauth/facebook/authorize", json={"project_id": "unknown"}).status_code == 404
    url = auth_client.post("/api/v1/oauth/facebook/authorize", json={"project_id": project_id}).get_json()["data"]["authorization_url"]
    callback = auth_client.get(f"/api/v1/oauth/facebook/callback?code=abc&state={url.split('state=')[1]}")

    assert callback.headers["Location"].startswith("http://front/projects?oauth=connected"), callback.headers["Location"]
    pages = auth_client.get("/api/v1/projects").get_json()["data"][0]["accounts"]
    assert sorted(page["display_name"] for page in pages) == ["Own Page", "Test Page"]
