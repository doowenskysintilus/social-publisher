from __future__ import annotations

import pytest

from app.models import Publication
from app.schemas.publication import PublicationCreateSchema
from app.services.publication_service import PublicationService
from app.utils.errors import ConflictError, ValidationError


def test_same_idempotency_key_returns_existing(user, publication_data):
    service = PublicationService()
    data = PublicationCreateSchema.model_validate(publication_data)
    first, created = service.create(user, data, "test-key-1234")
    second, created_again = service.create(user, data, "test-key-1234")
    assert created is True
    assert created_again is False
    assert first.id == second.id
    assert len(second.targets) == 1


def test_idempotency_key_cannot_change_payload(user, publication_data):
    service = PublicationService()
    data = PublicationCreateSchema.model_validate(publication_data)
    service.create(user, data, "test-key-5678")
    changed = dict(publication_data)
    changed["global_caption"] = "different"
    with pytest.raises(ConflictError):
        service.create(user, PublicationCreateSchema.model_validate(changed), "test-key-5678")


def test_idempotency_key_is_required(user, publication_data):
    with pytest.raises(ValidationError):
        PublicationService().create(user, PublicationCreateSchema.model_validate(publication_data), "bad")
