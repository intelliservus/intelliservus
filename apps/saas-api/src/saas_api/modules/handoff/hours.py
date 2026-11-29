from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


@dataclass(frozen=True)
class HandoffSettings:
    workspace_id: str
    tenant_id: str
    timezone: str
    weekly_hours: dict[str, Any]
    holidays: list[str]
    offline_message: str | None
    expected_reply: str | None
    manual_offline: bool
    recovery_strategy: str
    chatwoot_team_id: str | None
    chatwoot_assignee_id: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "workspaceId": self.workspace_id,
            "timezone": self.timezone,
            "weeklyHours": self.weekly_hours,
            "holidays": self.holidays,
            "offlineMessage": self.offline_message,
            "expectedReply": self.expected_reply,
            "manualOffline": self.manual_offline,
            "recoveryStrategy": self.recovery_strategy,
            "chatwootTeamId": self.chatwoot_team_id,
            "chatwootAssigneeId": self.chatwoot_assignee_id,
        }


def is_offline(settings: HandoffSettings, now: datetime | None = None) -> bool:
    """未配置工作时段时视为 7×24 在线。"""
    if settings.manual_offline:
        return True
    if not settings.weekly_hours:
        return False
    current = now or datetime.now(UTC)
    try:
        local = current.astimezone(ZoneInfo(settings.timezone))
    except (ZoneInfoNotFoundError, ValueError):
        local = current.astimezone(UTC)
    if local.date().isoformat() in set(settings.holidays):
        return True
    intervals = settings.weekly_hours.get(DAY_KEYS[local.weekday()])
    if not isinstance(intervals, list):
        return True
    minute = local.hour * 60 + local.minute
    for interval in intervals:
        if not isinstance(interval, list) or len(interval) != 2:
            continue
        start = _minutes(interval[0])
        end = _minutes(interval[1])
        if start is None or end is None:
            continue
        if start <= minute < end:
            return False
    return True


def _minutes(value: Any) -> int | None:
    if not isinstance(value, str) or ":" not in value:
        return None
    try:
        hour, minute = value.split(":", 1)
        return int(hour) * 60 + int(minute)
    except ValueError:
        return None
