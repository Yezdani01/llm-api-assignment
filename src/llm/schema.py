from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PriorityInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text")
    @classmethod
    def require_visible_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must contain at least one non-whitespace character")
        return value


Priority = Literal["urgent", "normal", "low", "review"]


class PriorityResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    priority: Priority
    confidence: float = Field(ge=0, le=1)
