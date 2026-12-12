from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PlatformSettingsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    settings: dict[str, Any] = Field(default_factory=dict)
