from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.repositories.dashboard import DashboardRepository
from app.utils.http import success

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/dashboard")
@jwt_required()
def dashboard():
    return success(DashboardRepository().snapshot(get_jwt_identity(), request.args.get("project_id")))
