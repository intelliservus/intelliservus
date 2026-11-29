from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from saas_api.modules.handoff.hours import HandoffSettings, is_offline


def _settings(**overrides: object) -> HandoffSettings:
    values: dict[str, object] = {
        "workspace_id": "w",
        "tenant_id": "t",
        "timezone": "Asia/Shanghai",
        "weekly_hours": {"mon": [["09:00", "18:00"]]},
        "holidays": [],
        "offline_message": None,
        "expected_reply": None,
        "manual_offline": False,
        "recovery_strategy": "stay_silent",
        "chatwoot_team_id": None,
        "chatwoot_assignee_id": None,
    }
    values.update(overrides)
    return HandoffSettings(**values)  # type: ignore[arg-type]


def test_hours_are_evaluated_in_workspace_timezone() -> None:
    monday_noon = datetime(2026, 11, 30, 4, 0, tzinfo=ZoneInfo("UTC"))  # 12:00 CST
    monday_evening = datetime(2026, 11, 30, 11, 0, tzinfo=ZoneInfo("UTC"))  # 19:00 CST

    assert is_offline(_settings(), monday_noon) is False
    assert is_offline(_settings(), monday_evening) is True


def test_holidays_and_manual_override() -> None:
    monday_noon = datetime(2026, 11, 30, 4, 0, tzinfo=ZoneInfo("UTC"))

    assert is_offline(_settings(holidays=["2026-11-30"]), monday_noon) is True
    assert is_offline(_settings(manual_offline=True), monday_noon) is True


def test_missing_config_means_online() -> None:
    assert is_offline(_settings(weekly_hours={})) is False


def test_weekend_without_intervals_is_offline() -> None:
    saturday = datetime(2026, 12, 5, 4, 0, tzinfo=ZoneInfo("UTC"))

    assert is_offline(_settings(), saturday) is True
