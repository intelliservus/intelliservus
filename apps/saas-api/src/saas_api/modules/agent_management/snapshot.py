from __future__ import annotations

import copy
import hashlib
import json
from typing import Any

SCHEMA_VERSION = 1

AUTONOMY_LEVELS = ("A0", "A1", "A2")

DEFAULT_SNAPSHOT: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "instructions": "",
    "sop": None,
    "model": {"provider": None, "name": None, "temperature": 0.2, "max_tokens": 1024},
    "autonomy": "A0",
    "handoff_policy": {"timeout_minutes": 30, "offline_message": None},
    "knowledge_base_version_id": None,
    "tool_version_ids": [],
    "identity_policy_version": None,
    "evaluation_report_id": None,
}

KNOWN_KEYS = frozenset(DEFAULT_SNAPSHOT)


class SnapshotError(ValueError):
    """草稿或快照不符合约定结构。"""


def default_snapshot() -> dict[str, Any]:
    return copy.deepcopy(DEFAULT_SNAPSHOT)


def normalize(raw: dict[str, Any]) -> dict[str, Any]:
    """补齐默认值并校验；未知字段直接拒绝，避免静默丢配置。"""
    unknown = set(raw) - KNOWN_KEYS
    if unknown:
        raise SnapshotError(f"unknown snapshot fields: {', '.join(sorted(unknown))}")

    snapshot = default_snapshot()
    for key, value in raw.items():
        if value is None and key in ("model", "handoff_policy"):
            continue
        snapshot[key] = copy.deepcopy(value)

    snapshot["schema_version"] = SCHEMA_VERSION
    _validate(snapshot)
    return snapshot


def checksum(snapshot: dict[str, Any]) -> str:
    canonical = json.dumps(
        snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def checksum_matches(snapshot: dict[str, Any], expected: str) -> bool:
    return checksum(snapshot) == expected


def _validate(snapshot: dict[str, Any]) -> None:
    if not isinstance(snapshot.get("instructions"), str):
        raise SnapshotError("instructions must be a string")
    if snapshot.get("sop") is not None and not isinstance(snapshot["sop"], str):
        raise SnapshotError("sop must be a string or null")

    if snapshot.get("autonomy") not in AUTONOMY_LEVELS:
        raise SnapshotError("autonomy must be one of A0, A1, A2")

    model = snapshot.get("model")
    if not isinstance(model, dict):
        raise SnapshotError("model must be an object")
    for key in ("provider", "name"):
        if model.get(key) is not None and not isinstance(model.get(key), str):
            raise SnapshotError(f"model.{key} must be a string or null")
    temperature = model.get("temperature")
    if not isinstance(temperature, int | float) or not 0 <= float(temperature) <= 2:
        raise SnapshotError("model.temperature must be between 0 and 2")
    max_tokens = model.get("max_tokens")
    if not isinstance(max_tokens, int) or max_tokens <= 0:
        raise SnapshotError("model.max_tokens must be a positive integer")

    handoff = snapshot.get("handoff_policy")
    if not isinstance(handoff, dict):
        raise SnapshotError("handoff_policy must be an object")
    timeout = handoff.get("timeout_minutes")
    if not isinstance(timeout, int) or not 1 <= timeout <= 1440:
        raise SnapshotError("handoff_policy.timeout_minutes must be between 1 and 1440")
    if handoff.get("offline_message") is not None and not isinstance(
        handoff["offline_message"], str
    ):
        raise SnapshotError("handoff_policy.offline_message must be a string or null")

    tool_version_ids = snapshot.get("tool_version_ids")
    if not isinstance(tool_version_ids, list) or not all(
        isinstance(item, str) for item in tool_version_ids
    ):
        raise SnapshotError("tool_version_ids must be a list of strings")
