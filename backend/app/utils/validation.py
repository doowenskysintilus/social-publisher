from __future__ import annotations

from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError as PydanticValidationError

from app.utils.errors import ValidationError

SchemaT = TypeVar("SchemaT", bound=BaseModel)


def validate_schema(schema: type[SchemaT], value: Any) -> SchemaT:
    try:
        return schema.model_validate(value)
    except PydanticValidationError as exc:
        details = {
            "fields": [
                {
                    "path": ".".join(str(part) for part in error["loc"]),
                    "message": error["msg"],
                    "type": error["type"],
                }
                for error in exc.errors(include_url=False, include_input=False)
            ]
        }
        raise ValidationError("The submitted data is invalid.", details=details) from exc
