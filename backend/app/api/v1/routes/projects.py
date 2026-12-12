from __future__ import annotations

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Project, Publication, SocialAccount
from app.schemas.project import ProjectAccountsSchema, ProjectSchema
from app.security.audit import audit
from app.utils.errors import ConflictError, NotFoundError
from app.utils.http import success
from app.utils.validation import validate_schema

projects_bp = Blueprint("projects", __name__, url_prefix="/projects")


def owned_project(user_id: str, project_id: str) -> Project:
    project = db.session.scalar(select(Project).where(Project.id == project_id, Project.user_id == user_id))
    if not project:
        raise NotFoundError("Project not found.")
    return project


def _commit() -> None:
    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise ConflictError("A project with this name already exists.", code="PROJECT_NAME_TAKEN") from exc


@projects_bp.get("")
@jwt_required()
def list_projects():
    projects = db.session.scalars(select(Project).where(Project.user_id == get_jwt_identity()).order_by(Project.name)).all()
    return success([project.to_dict() for project in projects])


@projects_bp.post("")
@jwt_required()
def create_project():
    data = validate_schema(ProjectSchema, request.get_json(silent=True))
    project = Project(user_id=get_jwt_identity(), name=data.name, description=data.description)
    db.session.add(project)
    _commit()
    return success(project.to_dict(), 201)


@projects_bp.put("/<project_id>")
@jwt_required()
def update_project(project_id: str):
    data = validate_schema(ProjectSchema, request.get_json(silent=True))
    project = owned_project(get_jwt_identity(), project_id)
    project.name = data.name
    project.description = data.description
    _commit()
    return success(project.to_dict())


@projects_bp.put("/<project_id>/accounts")
@jwt_required()
def set_project_accounts(project_id: str):
    data = validate_schema(ProjectAccountsSchema, request.get_json(silent=True))
    user_id = get_jwt_identity()
    project = owned_project(user_id, project_id)
    wanted = set(data.account_ids)
    accounts = db.session.scalars(
        select(SocialAccount).where(SocialAccount.id.in_(wanted), SocialAccount.user_id == user_id, SocialAccount.deleted_at.is_(None))
    ).all()
    if len(accounts) != len(wanted):
        raise NotFoundError("Connected social account not found.")
    project.accounts = list(accounts)
    audit("project.accounts", "project", user_id=user_id, resource_id=project.id, details={"account_count": len(accounts)})
    db.session.commit()
    return success(project.to_dict())


@projects_bp.delete("/<project_id>")
@jwt_required()
def delete_project(project_id: str):
    user_id = get_jwt_identity()
    project = owned_project(user_id, project_id)
    # Publication history and connected pages are kept.
    db.session.execute(update(Publication).where(Publication.project_id == project.id).values(project_id=None))
    db.session.delete(project)
    audit("project.delete", "project", user_id=user_id, resource_id=project_id)
    db.session.commit()
    return success({"id": project_id, "deleted": True})
