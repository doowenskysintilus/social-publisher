from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ProjectSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)


class ProjectAccountsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_ids: list[str] = Field(max_length=100)
