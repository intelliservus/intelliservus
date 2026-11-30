from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CreateProviderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    kind: Literal["anthropic", "openai"]
    baseUrl: str = Field(min_length=1, max_length=500)
    apiKey: str = Field(min_length=1, max_length=500)


class CreateModelConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    providerId: uuid.UUID
    modelName: str = Field(min_length=1, max_length=200)
    temperature: float = Field(default=0.2, ge=0, le=2)
    maxTokens: int = Field(default=1024, ge=1, le=200000)
