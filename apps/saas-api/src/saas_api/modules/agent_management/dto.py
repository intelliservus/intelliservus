from __future__ import annotations

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class ModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str | None = None
    name: str | None = None
    temperature: Annotated[float, Field(ge=0, le=2)] = 0.2
    max_tokens: Annotated[int, Field(gt=0)] = 1024


class HandoffPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timeout_minutes: Annotated[int, Field(ge=1, le=1440)] = 30
    offline_message: str | None = None


class CreateAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)


class UpdateAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instructions: str | None = Field(default=None, min_length=1, max_length=20_000)
    sop: str | None = None
    model: ModelConfig | None = None
    autonomy: Literal["A0", "A1", "A2"] | None = None
    handoff_policy: HandoffPolicy | None = None
    status: Literal["active", "archived"] | None = None
    knowledge_base_version_id: uuid.UUID | None = None
    tool_version_ids: list[uuid.UUID] | None = None


class VersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: uuid.UUID
