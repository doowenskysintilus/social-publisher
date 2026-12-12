from __future__ import annotations

from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class HashtagsMixin(BaseModel):
    @field_validator("hashtags", check_fields=False)
    @classmethod
    def validate_hashtags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        normalized = []
        for item in value:
            tag = item.strip().lstrip("#")
            if not tag or len(tag) > 100 or any(character.isspace() for character in tag):
                raise ValueError("Each hashtag must be non-empty, at most 100 characters, and contain no whitespace.")
            if tag.casefold() not in {tag.casefold() for tag in normalized}:
                normalized.append(tag)
        return normalized


class PublicationTargetSchema(HashtagsMixin):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    social_account_id: str = Field(min_length=36, max_length=36)
    caption: str | None = Field(default=None, max_length=20000)
    title: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20000)
    hashtags: list[str] | None = Field(default=None, max_length=50)
    platform_metadata: dict[str, Any] = Field(default_factory=dict)


class PublicationCreateSchema(HashtagsMixin):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    project_id: str | None = Field(default=None, min_length=36, max_length=36)
    scheduled_at: AwareDatetime | None = None
    media_id: str | None = Field(default=None, min_length=36, max_length=36)
    global_caption: str = Field(default="", max_length=20000)
    hashtags: list[str] = Field(default_factory=list, max_length=50)
    targets: list[PublicationTargetSchema] = Field(min_length=1, max_length=20)

    @field_validator("targets")
    @classmethod
    def unique_accounts(cls, value: list[PublicationTargetSchema]) -> list[PublicationTargetSchema]:
        identities = [item.social_account_id for item in value]
        if len(set(identities)) != len(identities):
            raise ValueError("A social account can appear only once in a publication.")
        return value
