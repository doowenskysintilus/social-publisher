from __future__ import annotations

from flask import Blueprint, current_app, request
from flask_jwt_extended import (
    create_access_token,
    get_csrf_token,
    get_jwt,
    jwt_required,
    set_access_cookies,
    unset_jwt_cookies,
)

from app.extensions import limiter
from app.schemas.auth import LoginSchema, RegisterSchema
from app.services.auth_service import AuthService
from app.utils.http import success
from app.utils.validation import validate_schema

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _session_response(user, status: int = 200):
    token = create_access_token(identity=str(user.id))
    # Tokens carry no CSRF claim when protection is disabled (tests).
    csrf = get_csrf_token(token) if current_app.config["JWT_COOKIE_CSRF_PROTECT"] else None
    response, status_code = success({"user": user.to_dict(), "csrf_token": csrf}, status)
    set_access_cookies(response, token)
    return response, status_code


@auth_bp.post("/register")
@limiter.limit("10/hour")
def register():
    user = AuthService().register(validate_schema(RegisterSchema, request.get_json(silent=True)))
    return _session_response(user, 201)


@auth_bp.post("/login")
@limiter.limit("5/minute")
def login():
    user = AuthService().login(validate_schema(LoginSchema, request.get_json(silent=True)))
    return _session_response(user)


@auth_bp.get("/me")
@jwt_required()
def me():
    return success(AuthService().current_user().to_dict())


@auth_bp.get("/csrf")
@jwt_required()
def csrf():
    return success({"csrf_token": get_jwt().get("csrf")})


@auth_bp.post("/logout")
@jwt_required()
def logout():
    response, status = success({"logged_out": True})
    unset_jwt_cookies(response)
    return response, status
