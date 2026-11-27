from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CreateChannelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["provision", "register"] = "register"
    account_id: str | None = Field(default=None, max_length=64)
    inbox_id: str | None = Field(default=None, max_length=64)
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    inbox_name: str | None = Field(default=None, min_length=1, max_length=100)


class UpdateChannelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    status: Literal["active", "disabled"] | None = None
    default_agent_id: uuid.UUID | None = None
