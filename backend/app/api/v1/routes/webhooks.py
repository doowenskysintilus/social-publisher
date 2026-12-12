from __future__ import annotations

import hashlib
import hmac

from flask import Blueprint, Response, current_app, request

from app.extensions import db, limiter
from app.models import AuditLog
from app.utils.errors import AuthenticationError
from app.utils.http import success

webhooks_bp = Blueprint("webhooks", __name__, url_prefix="/webhooks")


@webhooks_bp.get("/meta")
def verify_meta():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token", "")
    challenge = request.args.get("hub.challenge", "")
    expected = current_app.config.get("META_WEBHOOK_VERIFY_TOKEN", "")
    if mode != "subscribe" or not expected or not hmac.compare_digest(token, expected) or not challenge:
        raise AuthenticationError("Meta webhook verification failed.", code="WEBHOOK_VERIFICATION_FAILED")
    return Response(challenge, status=200, mimetype="text/plain")


@webhooks_bp.post("/meta")
@limiter.limit("120/minute")
def receive_meta():
    secret = current_app.config.get("META_APP_SECRET", "")
    signature = request.headers.get("X-Hub-Signature-256", "")
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), request.get_data(), hashlib.sha256).hexdigest()
    if not secret or not signature or not hmac.compare_digest(signature, expected):
        raise AuthenticationError("Meta webhook signature validation failed.", code="WEBHOOK_SIGNATURE_INVALID")
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("entry"), list):
        raise AuthenticationError("Meta webhook payload is invalid.", code="WEBHOOK_PAYLOAD_INVALID")
    # Polling remains authoritative. Store only non-sensitive delivery metadata, not media/user payloads.
    db.session.add(
        AuditLog(
            user_id=None,
            action="webhook.meta.received",
            resource_type="meta_webhook",
            resource_id=None,
            ip_address=(request.remote_addr or "")[:64],
            user_agent=(request.user_agent.string or "")[:500],
            details={"object": str(payload.get("object", ""))[:50], "entry_count": len(payload["entry"]), "processing": "POLLING_FALLBACK"},
        )
    )
    db.session.commit()
    return success({"received": True, "processing": "POLLING_FALLBACK"})
