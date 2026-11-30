from __future__ import annotations

import base64
import json
from datetime import UTC, datetime

from .errors import AppError


def encode_cursor(created_at: datetime, record_id: str) -> str:
    raw = json.dumps({"t": created_at.isoformat(), "id": record_id})
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(raw: str) -> tuple[datetime, str]:
    try:
        padded = raw + "=" * (-len(raw) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        created_at = datetime.fromisoformat(str(payload["t"]))
        record_id = str(payload["id"])
    except Exception as exc:  # noqa: BLE001 - 统一转成参数错误
        raise AppError(400, "PARAM_INVALID", "invalid cursor") from exc
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    return created_at, record_id
