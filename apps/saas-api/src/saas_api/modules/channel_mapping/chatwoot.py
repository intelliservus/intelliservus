from __future__ import annotations

import json as jsonlib
from typing import Any, Literal

import httpx
from psycopg_pool import AsyncConnectionPool

from ...common.logging import JsonLogger
from ..outbound import (
    OutboundBlocked,
    OutboundLimited,
    OutboundRequest,
    OutboundTimeout,
    RestrictedHttpConnector,
)

ErrorKind = Literal["not_found", "unauthorized", "invalid", "transient"]


class ChatwootError(Exception):
    def __init__(self, kind: ErrorKind, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status


class ChatwootClient:
    """Chatwoot 的唯一出站通道。

    只访问 `base_url`（运营配置），不接受租户提供的地址，也不跟随重定向。
    所有请求经统一出站组件的 `platform` 档。
    """

    def __init__(
        self,
        base_url: str,
        platform_token: str,
        *,
        timeout: float = 10.0,
        max_bytes: int = 10 * 1024 * 1024,
        transport: httpx.AsyncBaseTransport | None = None,
        pool: AsyncConnectionPool | None = None,
        logger: JsonLogger | None = None,
        tenant_id: str = "",
        workspace_id: str = "",
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._tenant_id = tenant_id
        self._workspace_id = workspace_id
        self._platform_token = platform_token
        self._timeout = timeout
        self._max_bytes = max_bytes
        self._outbound = RestrictedHttpConnector(
            pool, logger or JsonLogger("channel_mapping", None), transport=transport
        )

    async def aclose(self) -> None:
        return None

    async def __aenter__(self) -> ChatwootClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    # --- Platform API ---------------------------------------------------------

    async def create_account(self, name: str) -> dict[str, Any]:
        data = await self._request("POST", "/platform/api/v1/accounts", json={"name": name})
        return _as_dict(data)

    async def list_accounts(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/platform/api/v1/accounts")
        payload = _payload(data)
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        return []

    async def find_account_by_name(self, name: str) -> dict[str, Any] | None:
        for account in await self.list_accounts():
            if account.get("name") == name:
                return account
        return None

    async def find_account_by_id(self, account_id: str) -> dict[str, Any] | None:
        for account in await self.list_accounts():
            if str(account.get("id")) == str(account_id):
                return account
        return None

    async def create_user(
        self, *, name: str, email: str, password: str
    ) -> dict[str, Any]:
        data = await self._request(
            "POST",
            "/platform/api/v1/users",
            json={"name": name, "email": email, "password": password, "confirmed": True},
        )
        return _as_dict(data)

    async def add_account_user(
        self, *, account_id: str, user_id: str, role: str = "administrator"
    ) -> dict[str, Any]:
        data = await self._request(
            "POST",
            f"/platform/api/v1/accounts/{account_id}/account_users",
            json={"user_id": user_id, "role": role},
        )
        return _as_dict(data)

    async def issue_user_token(self, user_id: str) -> str:
        data = await self._request("POST", f"/platform/api/v1/users/{user_id}/token")
        payload = _payload(data)
        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not token:
            raise ChatwootError("invalid", "platform token response has no access_token")
        return str(token)

    # --- Account API（需要用户 token） ----------------------------------------

    async def create_inbox(
        self, *, account_id: str, name: str, token: str
    ) -> dict[str, Any]:
        data = await self._request(
            "POST",
            f"/api/v1/accounts/{account_id}/inboxes",
            json={"name": name, "channel": {"type": "api"}},
            token=token,
        )
        return _as_dict(data)

    async def create_webhook(
        self,
        *,
        account_id: str,
        url: str,
        subscriptions: list[str],
        token: str,
    ) -> dict[str, Any]:
        data = await self._request(
            "POST",
            f"/api/v1/accounts/{account_id}/webhooks",
            json={"url": url, "subscriptions": subscriptions},
            token=token,
        )
        payload = _payload(data)
        webhook = payload.get("webhook") if isinstance(payload, dict) else None
        return webhook if isinstance(webhook, dict) else payload

    async def send_message(
        self, *, account_id: str, conversation_id: str, content: str, token: str
    ) -> dict[str, Any]:
        data = await self._request(
            "POST",
            f"/api/v1/accounts/{account_id}/conversations/{conversation_id}/messages",
            json={"content": content, "message_type": "outgoing", "private": False},
            token=token,
        )
        return _as_dict(data)

    async def create_private_note(
        self, *, account_id: str, conversation_id: str, content: str, token: str
    ) -> dict[str, Any]:
        data = await self._request(
            "POST",
            f"/api/v1/accounts/{account_id}/conversations/{conversation_id}/messages",
            json={"content": content, "message_type": "outgoing", "private": True},
            token=token,
        )
        return _as_dict(data)

    async def add_labels(
        self, *, account_id: str, conversation_id: str, labels: list[str], token: str
    ) -> None:
        await self._request(
            "POST",
            f"/api/v1/accounts/{account_id}/conversations/{conversation_id}/labels",
            json={"labels": labels},
            token=token,
        )

    async def remove_labels(
        self, *, account_id: str, conversation_id: str, labels: list[str], token: str
    ) -> None:
        await self._request(
            "DELETE",
            f"/api/v1/accounts/{account_id}/conversations/{conversation_id}/labels",
            json={"labels": labels},
            token=token,
        )

    async def toggle_status(
        self, *, account_id: str, conversation_id: str, status: str, token: str
    ) -> None:
        await self._request(
            "POST",
            f"/api/v1/accounts/{account_id}/conversations/{conversation_id}/toggle_status",
            json={"status": status},
            token=token,
        )

    async def assign_conversation(
        self,
        *,
        account_id: str,
        conversation_id: str,
        assignee_id: str | None,
        team_id: str | None,
        token: str,
    ) -> None:
        payload: dict[str, Any] = {}
        if assignee_id is not None:
            payload["assignee_id"] = assignee_id
        if team_id is not None:
            payload["team_id"] = team_id
        await self._request(
            "POST",
            f"/api/v1/accounts/{account_id}/conversations/{conversation_id}/assignments",
            json=payload,
            token=token,
        )

    async def list_inboxes(self, *, account_id: str, token: str) -> list[dict[str, Any]]:
        data = await self._request(
            "GET", f"/api/v1/accounts/{account_id}/inboxes", token=token
        )
        payload = _payload(data)
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        return []

    # --- 内部 -----------------------------------------------------------------

    async def _request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        headers = {"api_access_token": token or self._platform_token}
        body = None
        if json is not None:
            headers["Content-Type"] = "application/json"
            body = jsonlib.dumps(json, ensure_ascii=False).encode("utf-8")
        try:
            response = await self._outbound.send(
                OutboundRequest(
                    tenant_id=self._tenant_id,
                    workspace_id=self._workspace_id,
                    method=method,
                    url=f"{self._base_url}{path}",
                    headers=headers,
                    body=body,
                    timeout_ms=int(self._timeout * 1000),
                    max_bytes=self._max_bytes,
                    max_redirects=0,
                    module="channel_mapping",
                    profile="platform",
                )
            )
        except OutboundTimeout as exc:
            raise ChatwootError("transient", f"timeout calling {path}") from exc
        except OutboundLimited as exc:
            raise ChatwootError("transient", f"rate limited calling {path}") from exc
        except OutboundBlocked as exc:
            raise ChatwootError("invalid", f"blocked outbound call to {path}") from exc

        if response.status_code >= 400:
            raise ChatwootError(
                _kind_for(response.status_code),
                f"{method} {path} failed with {response.status_code}",
                status=response.status_code,
            )
        if not response.body:
            return {}
        try:
            return jsonlib.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ChatwootError("invalid", f"{method} {path} returned non-JSON") from exc


def _kind_for(status: int) -> ErrorKind:
    if status in (401, 403):
        return "unauthorized"
    if status == 404:
        return "not_found"
    if status == 429 or status >= 500:
        return "transient"
    return "invalid"


def _as_dict(data: Any) -> dict[str, Any]:
    payload = _payload(data)
    return payload if isinstance(payload, dict) else {}


def _payload(data: Any) -> Any:
    if isinstance(data, dict) and "payload" in data:
        return data["payload"]
    return data
