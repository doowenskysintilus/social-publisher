from __future__ import annotations

from uuid import uuid4

import pytest
from PIL import Image
from werkzeug.security import generate_password_hash

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import AccountStatus, MediaFile, MediaStatus, MediaType, Platform, SocialAccount, User


@pytest.fixture()
def app(tmp_path):
    class Config(TestingConfig):
        STORAGE_ROOT = str(tmp_path / "storage")
        RATELIMIT_ENABLED = False
        SERVER_NAME = "127.0.0.1"

    application = create_app(Config)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def user(app):
    record = User(
        email="owner@example.com",
        display_name="Test Owner",
        password_hash=generate_password_hash("CorrectHorse123"),
    )
    db.session.add(record)
    db.session.commit()
    return record


@pytest.fixture()
def auth_client(client, user):
    response = client.post("/api/v1/auth/login", json={"email": user.email, "password": "CorrectHorse123"})
    assert response.status_code == 200
    return client


@pytest.fixture()
def account(user):
    record = SocialAccount(
        user_id=user.id,
        platform=Platform.FACEBOOK.value,
        platform_account_id="page-123",
        display_name="Test Page",
        status=AccountStatus.CONNECTED.value,
        scopes=[
            "pages_show_list",
            "pages_read_engagement",
            "pages_manage_posts",
            "pages_manage_engagement",
            "pages_read_user_engagement",
            "publish_video",
        ],
        account_data={},
    )
    db.session.add(record)
    db.session.commit()
    return record


@pytest.fixture()
def image_media(user, app):
    media_id = str(uuid4())
    root = app.config["STORAGE_ROOT"]
    from pathlib import Path

    path = Path(root, "media", f"{media_id}.jpg")
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (640, 640), "navy").save(path, "JPEG")
    record = MediaFile(
        id=media_id,
        user_id=user.id,
        original_filename="test.jpg",
        storage_key=f"media/{media_id}.jpg",
        media_type=MediaType.IMAGE.value,
        status=MediaStatus.READY.value,
        mime_type="image/jpeg",
        extension=".jpg",
        byte_size=path.stat().st_size,
        width=640,
        height=640,
        checksum_sha256="a" * 64,
        media_metadata={"width": 640, "height": 640},
    )
    db.session.add(record)
    db.session.commit()
    return record


@pytest.fixture()
def publication_data(account):
    return {
        "media_id": None,
        "global_caption": "A safe local test post",
        "hashtags": ["test"],
        "targets": [{"social_account_id": account.id, "caption": None, "hashtags": None, "platform_metadata": {}}],
    }
