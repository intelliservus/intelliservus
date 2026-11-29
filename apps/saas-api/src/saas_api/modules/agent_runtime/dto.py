from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ConfirmDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str | None = Field(default=None, min_length=1, max_length=20_000)


class RejectDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500)
