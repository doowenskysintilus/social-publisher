from __future__ import annotations

from flask import Blueprint, request, send_file
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.extensions import limiter
from app.models import MediaType
from app.repositories.media import MediaRepository
from app.services.media_service import MediaService
from app.utils.errors import ValidationError
from app.utils.http import success

media_bp = Blueprint("media", __name__, url_prefix="/media")


def _pagination():
    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", 24))
    except ValueError as exc:
        raise ValidationError("Pagination values must be integers.") from exc
    if page < 1 or not 1 <= per_page <= 100:
        raise ValidationError("Invalid pagination values.")
    return page, per_page


@media_bp.get("")
@jwt_required()
def list_media():
    page, per_page = _pagination()
    media_type = request.args.get("type")
    if media_type and media_type not in {item.value for item in MediaType}:
        raise ValidationError("Media type must be IMAGE or VIDEO.")
    search = request.args.get("search", "").strip()[:200]
    items, total = MediaRepository().list(get_jwt_identity(), search=search, media_type=media_type, page=page, per_page=per_page)
    return success([item.to_dict() for item in items], pagination={"page": page, "per_page": per_page, "total": total, "pages": (total + per_page - 1) // per_page})


@media_bp.post("")
@jwt_required()
@limiter.limit("30/hour")
def upload_media():
    if "file" not in request.files:
        raise ValidationError("A multipart file field is required.", code="FILE_REQUIRED")
    media, created = MediaService().upload(get_jwt_identity(), request.files["file"])
    return success(media.to_dict(), 201 if created else 200)


@media_bp.get("/<media_id>")
@jwt_required()
def get_media(media_id: str):
    return success(MediaService().owned(get_jwt_identity(), media_id).to_dict())


@media_bp.get("/<media_id>/content")
@jwt_required()
def media_content(media_id: str):
    media = MediaService().owned(get_jwt_identity(), media_id)
    path = MediaService().path(media)
    return send_file(path, mimetype=media.mime_type, conditional=True, download_name=media.original_filename, as_attachment=False)


@media_bp.get("/<media_id>/thumbnail")
@jwt_required()
def media_thumbnail(media_id: str):
    media = MediaService().owned(get_jwt_identity(), media_id)
    path = MediaService().path(media, thumbnail=True)
    return send_file(path, mimetype="image/jpeg", conditional=True, download_name=f"{media.id}.jpg", as_attachment=False)


@media_bp.delete("/<media_id>")
@jwt_required()
def delete_media(media_id: str):
    return success(MediaService().delete(get_jwt_identity(), media_id))
