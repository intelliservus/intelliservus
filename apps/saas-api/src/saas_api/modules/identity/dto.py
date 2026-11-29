from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IssuerConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issuer: str = Field(min_length=1, max_length=500)
    jwks_url: str = Field(min_length=1, max_length=2000)
    algorithms: list[Literal["ES256"]] = Field(default=["ES256"])


class WidgetSecretRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel_id: uuid.UUID
    secret: str = Field(min_length=1, max_length=4096)


class IdentityConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issuers: list[IssuerConfigRequest] = Field(default_factory=list, max_length=20)
    widget_secrets: list[WidgetSecretRequest] = Field(default_factory=list, max_length=20)


class EnterpriseVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: uuid.UUID
    credential: str = Field(min_length=1, max_length=20_000)
    conversation_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    channel_id: uuid.UUID | None = None
    external_contact_id: str | None = Field(default=None, max_length=200)


class WidgetVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: uuid.UUID
    channel_id: uuid.UUID
    external_contact_id: str = Field(min_length=1, max_length=200)
    identifier: str = Field(min_length=1, max_length=500)
    timestamp: int
    signature: str = Field(min_length=1, max_length=200)
    nonce: str = Field(min_length=8, max_length=100)


class EnterpriseRevokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: uuid.UUID
    credential: str = Field(min_length=1, max_length=20_000)


class T3ChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: uuid.UUID
    conversation_id: uuid.UUID


class T3VerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: uuid.UUID
    conversation_id: uuid.UUID
    code: str = Field(min_length=4, max_length=12)
