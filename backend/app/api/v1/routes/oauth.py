from __future__ import annotations

from urllib.parse import urlencode

from flask import Blueprint, current_app, redirect, request
from flask_jwt_extended import jwt_required

from app.extensions import limiter
from app.services.auth_service import AuthService
from app.services.oauth_service import OAuthService
from app.utils.errors import AppError
from app.utils.http import success

oauth_bp = Blueprint("oauth", __name__, url_prefix="/oauth")


@oauth_bp.post("/<platform>/authorize")
@jwt_required()
@limiter.limit("20/hour")
def authorize(platform: str):
    user = AuthService().current_user()
    project_id = (request.get_json(silent=True) or {}).get("project_id")
    return success({"authorization_url": OAuthService().begin(user, platform, str(project_id) if project_id else None)})


@oauth_bp.get("/<platform>/callback")
@jwt_required()
def callback(platform: str):
    frontend = current_app.config["FRONTEND_URL"]
    state = request.args.get("state", "")
    try:
        if request.args.get("error"):
            # Consume the single-use state even when the provider denied access.
            OAuthService().states.consume(
                AuthService().current_user().id,
                platform,
                state,
                OAuthService.redirect_uri(platform),
            )
            raise AppError("The provider denied authorization.", code="OAUTH_ACCESS_DENIED", status_code=400)
        code = request.args.get("code", "")
        if not code:
            raise AppError("The OAuth callback did not include an authorization code.", code="OAUTH_CODE_MISSING", status_code=400)
        accounts, project_id = OAuthService().complete(AuthService().current_user(), platform, state, code)
    except AppError as exc:
        current_app.logger.info("OAuth callback failed for %s with code %s", platform, exc.code)
        return redirect(f"{frontend}/accounts?{urlencode({'oauth': 'error', 'platform': platform, 'code': exc.code})}")
    except Exception as exc:
        current_app.logger.error("OAuth callback failed for %s: %s", platform, type(exc).__name__)
        return redirect(f"{frontend}/accounts?{urlencode({'oauth': 'error', 'platform': platform, 'code': 'OAUTH_CONNECTION_FAILED'})}")
    page = "projects" if project_id else "accounts"
    return redirect(f"{frontend}/{page}?{urlencode({'oauth': 'connected', 'platform': platform, 'count': len(accounts)})}")
