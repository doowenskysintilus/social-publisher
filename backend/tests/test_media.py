from __future__ import annotations

import io
from pathlib import Path

from PIL import Image


def image_file(name="photo.png", color="red"):
    buffer = io.BytesIO()
    Image.new("RGB", (320, 240), color).save(buffer, "PNG")
    buffer.seek(0)
    return (buffer, name)


def test_image_upload_metadata_thumbnail_and_duplicate(auth_client, app):
    response = auth_client.post("/api/v1/media", data={"file": image_file("../../photo.png")}, content_type="multipart/form-data")
    assert response.status_code == 201, response.get_json()
    media = response.get_json()["data"]
    assert media["original_filename"] == "photo.png"
    assert media["width"] == 320 and media["height"] == 240
    assert media["thumbnail_url"]
    assert Path(app.config["STORAGE_ROOT"], "media", f"{media['id']}.png").is_file()
    assert Path(app.config["STORAGE_ROOT"], "thumbnails", f"{media['id']}.jpg").is_file()

    duplicate = auth_client.post("/api/v1/media", data={"file": image_file("other-name.png")}, content_type="multipart/form-data")
    assert duplicate.status_code == 200
    assert duplicate.get_json()["data"]["id"] == media["id"]


def test_spoofed_image_rejected(auth_client):
    payload = (io.BytesIO(b"not-an-image"), "fake.png")
    response = auth_client.post("/api/v1/media", data={"file": payload}, content_type="multipart/form-data")
    assert response.status_code == 422
    assert response.get_json()["error"]["code"] == "INVALID_IMAGE_CONTENT"


def test_media_requires_ownership(client, user, image_media):
    response = client.get(f"/api/v1/media/{image_media.id}")
    assert response.status_code == 401


def test_media_delete_is_soft_delete(auth_client, image_media):
    response = auth_client.delete(f"/api/v1/media/{image_media.id}")
    assert response.status_code == 200
    assert auth_client.get(f"/api/v1/media/{image_media.id}").status_code == 404
