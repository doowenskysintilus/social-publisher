from __future__ import annotations

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import select

from app.extensions import db
from app.models import Platform, PublicationLog, PublicationStatus
from app.repositories.publication import PublicationRepository
from app.schemas.publication import PublicationCreateSchema
from app.services.auth_service import AuthService
from app.services.publication_service import PublicationService
from app.utils.errors import NotFoundError, ValidationError
from app.utils.http import success
from app.utils.validation import validate_schema

publications_bp = Blueprint("publications", __name__, url_prefix="/publications")


def _page_args() -> tuple[int, int]:
    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", 20))
    except ValueError as exc:
        raise ValidationError("Pagination values must be integers.") from exc
    if page < 1 or not 1 <= per_page <= 100:
        raise ValidationError("page must be positive and per_page must be between 1 and 100.")
    return page, per_page


@publications_bp.get("")
@jwt_required()
def list_publications():
    page, per_page = _page_args()
    status = request.args.get("status")
    platform = request.args.get("platform")
    if status and status not in {item.value for item in PublicationStatus}:
        raise ValidationError("Invalid publication status filter.")
    if platform and platform not in {item.value for item in Platform}:
        raise ValidationError("Invalid platform filter.")
    items, total = PublicationRepository().list(get_jwt_identity(), status=status, platform=platform, project_id=request.args.get("project_id"), page=page, per_page=per_page)
    return success(
        [item.to_dict() for item in items],
        pagination={"page": page, "per_page": per_page, "total": total, "pages": (total + per_page - 1) // per_page},
    )


@publications_bp.post("/validate")
@jwt_required()
def validate_publication():
    data = validate_schema(PublicationCreateSchema, request.get_json(silent=True))
    return success(PublicationService().validate(AuthService().current_user(), data))


@publications_bp.post("")
@jwt_required()
def create_publication():
    data = validate_schema(PublicationCreateSchema, request.get_json(silent=True))
    publication, created = PublicationService().create(
        AuthService().current_user(),
        data,
        request.headers.get("Idempotency-Key"),
    )
    return success(publication.to_dict(), 202 if created else 200)


@publications_bp.get("/<publication_id>")
@jwt_required()
def get_publication(publication_id: str):
    publication = PublicationRepository().owned(get_jwt_identity(), publication_id)
    if not publication:
        raise NotFoundError("Publication not found.")
    return success(publication.to_dict())


@publications_bp.get("/<publication_id>/logs")
@jwt_required()
def publication_logs(publication_id: str):
    publication = PublicationRepository().owned(get_jwt_identity(), publication_id)
    if not publication:
        raise NotFoundError("Publication not found.")
    logs = db.session.scalars(
        select(PublicationLog).where(PublicationLog.publication_id == publication.id).order_by(PublicationLog.created_at.asc())
    ).all()
    return success([log.to_dict() for log in logs])


@publications_bp.post("/<publication_id>/cancel")
@jwt_required()
def cancel_publication(publication_id: str):
    return success(PublicationService().cancel(get_jwt_identity(), publication_id).to_dict())


@publications_bp.post("/<publication_id>/targets/<target_id>/retry")
@jwt_required()
def retry_target(publication_id: str, target_id: str):
    target = PublicationService().retry_target(get_jwt_identity(), publication_id, target_id)
    return success(target.to_dict(), 202)
