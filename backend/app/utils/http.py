from __future__ import annotations

import re
from typing import Any
from uuid import uuid4

from flask import g, jsonify, request

SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


def initialize_request_id() -> None:
    supplied = request.headers.get("X-Request-ID", "")
    g.request_id = supplied if SAFE_REQUEST_ID.fullmatch(supplied) else str(uuid4())


def request_id() -> str:
    return getattr(g, "request_id", str(uuid4()))


def success(data: Any = None, status: int = 200, **meta: Any):
    payload: dict[str, Any] = {"data": data, "request_id": request_id()}
    if meta:
        payload["meta"] = meta
    return jsonify(payload), status


def error_payload(code: str, message: str, details: dict | None = None):
    payload = {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        },
        "request_id": request_id(),
    }
    return payload
