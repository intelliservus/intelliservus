from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field


class CreateKnowledgeBaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)


class PublishKnowledgeBaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_version_ids: list[uuid.UUID] | None = None
