from __future__ import annotations

import pytest

from saas_api.modules.agent_management.snapshot import (
    SnapshotError,
    checksum,
    checksum_matches,
    normalize,
)


def test_normalize_fills_defaults() -> None:
    snapshot = normalize({"instructions": "你是客服"})

    assert snapshot["schema_version"] == 1
    assert snapshot["autonomy"] == "A0"
    assert snapshot["model"]["max_tokens"] == 1024
    assert snapshot["tool_version_ids"] == []
    assert snapshot["knowledge_base_version_id"] is None


def test_normalize_is_idempotent() -> None:
    once = normalize({"instructions": "你是客服"})

    assert normalize(once) == once


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(SnapshotError):
        normalize({"instructions": "x", "mystery": True})


@pytest.mark.parametrize(
    "overrides",
    [
        {"autonomy": "A9"},
        {"model": {"temperature": 3}},
        {"model": {"max_tokens": 0}},
        {"handoff_policy": {"timeout_minutes": 0}},
        {"tool_version_ids": "not-a-list"},
    ],
)
def test_invalid_values_are_rejected(overrides: dict) -> None:
    with pytest.raises(SnapshotError):
        normalize({"instructions": "x", **overrides})


def test_checksum_is_key_order_independent() -> None:
    snapshot = normalize({"instructions": "你是客服"})
    reordered = dict(reversed(list(snapshot.items())))

    assert checksum(snapshot) == checksum(reordered)
    assert checksum_matches(snapshot, checksum(snapshot))


def test_checksum_changes_with_content() -> None:
    first = normalize({"instructions": "你是客服"})
    second = normalize({"instructions": "你是售后客服"})

    assert checksum(first) != checksum(second)
    assert not checksum_matches(first, checksum(second))
