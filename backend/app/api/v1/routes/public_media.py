from pathlib import Path

from flask import Blueprint, current_app, send_file

from app.extensions import limiter
from app.platforms.base.utils import local_media_path
from app.services.media_delivery_service import MediaDeliveryService

public_media_bp = Blueprint("public_media", __name__, url_prefix="/public/media")


@public_media_bp.get("/<token>")
@limiter.limit("120/minute")
def temporary_media(token: str):
    media = MediaDeliveryService().resolve(token)
    path = local_media_path(media, current_app.config["STORAGE_ROOT"])
    response = send_file(path, mimetype=media.mime_type, conditional=True, download_name=media.original_filename)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Content-Disposition"] = f'inline; filename="download{media.extension}"'
    return response
