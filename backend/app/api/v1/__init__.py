from flask import Blueprint

from .routes.accounts import accounts_bp
from .routes.auth import auth_bp
from .routes.dashboard import dashboard_bp
from .routes.health import health_bp
from .routes.media import media_bp
from .routes.oauth import oauth_bp
from .routes.projects import projects_bp
from .routes.publications import publications_bp
from .routes.public_media import public_media_bp
from .routes.settings import settings_bp
from .routes.webhooks import webhooks_bp

api_v1 = Blueprint("api_v1", __name__, url_prefix="/api/v1")
api_v1.register_blueprint(health_bp)
api_v1.register_blueprint(auth_bp)
api_v1.register_blueprint(dashboard_bp)
api_v1.register_blueprint(accounts_bp)
api_v1.register_blueprint(media_bp)
api_v1.register_blueprint(oauth_bp)
api_v1.register_blueprint(projects_bp)
api_v1.register_blueprint(publications_bp)
api_v1.register_blueprint(public_media_bp)
api_v1.register_blueprint(settings_bp)
api_v1.register_blueprint(webhooks_bp)
