from __future__ import annotations

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import select

from app.extensions import db
from app.models import SocialAccount
from app.platforms.registry import load_connectors
from app.services.auth_service import AuthService
from app.services.social_account_service import SocialAccountService
from app.utils.http import success

accounts_bp = Blueprint("accounts", __name__, url_prefix="/accounts")


@accounts_bp.get("")
@jwt_required()
def list_accounts():
    query = select(SocialAccount).where(
        SocialAccount.user_id == get_jwt_identity(),
        SocialAccount.deleted_at.is_(None),
    )
    if request.args.get("platform"):
        query = query.where(SocialAccount.platform == request.args["platform"])
    if request.args.get("status"):
        query = query.where(SocialAccount.status == request.args["status"])
    accounts = db.session.scalars(query.order_by(SocialAccount.created_at.desc())).all()
    return success([account.to_dict() for account in accounts])


@accounts_bp.get("/<account_id>")
@jwt_required()
def get_account(account_id: str):
    account = SocialAccountService().owned(get_jwt_identity(), account_id)
    return success(account.to_dict())


@accounts_bp.delete("/<account_id>")
@jwt_required()
def disconnect(account_id: str):
    account = SocialAccountService().disconnect(get_jwt_identity(), account_id)
    return success({"id": account.id, "status": account.status, "disconnected": True, "remote_revocation": "NOT_ATTEMPTED"})


@accounts_bp.post("/<account_id>/refresh")
@jwt_required()
def refresh(account_id: str):
    account = SocialAccountService().owned(get_jwt_identity(), account_id)
    load_connectors().get(account.platform).refresh_token(account)
    db.session.refresh(account)
    return success(account.to_dict())


@accounts_bp.post("/<account_id>/sync")
@jwt_required()
def sync(account_id: str):
    AuthService().current_user()
    account = SocialAccountService().owned(get_jwt_identity(), account_id)
    info = load_connectors().get(account.platform).get_account_info(account)
    return success({"account": account.to_dict(), "official_info": info})
