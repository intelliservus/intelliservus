from __future__ import annotations

from ..support_adapter.repositories import OutboxEvent
from ..support_adapter.service import ProcessingError
from .service import HandoffService


class HandoffSyncHandler:
    def __init__(self, service: HandoffService) -> None:
        self._service = service

    async def handle(self, event: OutboxEvent) -> str:
        try:
            return await self._service.sync_handoff(event)
        except ValueError as exc:
            raise ProcessingError(str(exc), permanent=True) from exc
        except ProcessingError:
            raise
        except Exception as exc:  # 上游/网络错误按可重试处理
            raise ProcessingError(f"handoff sync failed: {exc}", permanent=False) from exc
