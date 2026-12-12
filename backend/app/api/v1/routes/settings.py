from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.schemas.auth import ApplicationSettingsSchema
from app.schemas.settings import PlatformSettingsSchema
from app.services.auth_service import AuthService
from app.services.settings_service import SettingsService
from app.utils.http import success
from app.utils.validation import validate_schema

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


@settings_bp.get("/platforms")
@jwt_required()
def platforms():
    return success(SettingsService().list(get_jwt_identity()))


@settings_bp.put("/platforms/<platform>")
@jwt_required()
def update_platform(platform: str):
    data = validate_schema(PlatformSettingsSchema, request.get_json(silent=True))
    item = SettingsService().update(get_jwt_identity(), platform, data.settings)
    return success(item.to_dict())


@settings_bp.get("/application")
@jwt_required()
def application():
    user = AuthService().current_user()
    return success({"display_name": user.display_name, "email": user.email})


@settings_bp.put("/application")
@jwt_required()
def update_application():
    data = validate_schema(ApplicationSettingsSchema, request.get_json(silent=True))
    user = AuthService().update_display_name(AuthService().current_user(), data.display_name)
    return success({"display_name": user.display_name, "email": user.email})
