from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class HandoffRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="manual", max_length=100)
    summary: dict[str, Any] | None = None


class HandoffSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timezone: str = Field(default="UTC", max_length=100)
    weekly_hours: dict[str, Any] = Field(default_factory=dict)
    holidays: list[str] = Field(default_factory=list)
    offline_message: str | None = Field(default=None, max_length=1000)
    expected_reply: str | None = Field(default=None, max_length=200)
    manual_offline: bool = False
    recovery_strategy: Literal["resume_ai", "stay_silent"] = "stay_silent"
    chatwoot_team_id: str | None = Field(default=None, max_length=100)
    chatwoot_assignee_id: str | None = Field(default=None, max_length=100)
