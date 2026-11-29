from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from saas_api.modules.channel_mapping.chatwoot import ChatwootClient, ChatwootError


def make_client(handler: Any) -> ChatwootClient:
    return ChatwootClient(
        "http://127.0.0.1:3000",
        "platform-token",
        transport=httpx.MockTransport(handler),
    )


async def test_create_account_returns_top_level_object() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["token"] = request.headers.get("api_access_token")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"id": 2, "name": "Acme"})

    async with make_client(handler) as client:
        account = await client.create_account("Acme")

    assert account == {"id": 2, "name": "Acme"}
    assert seen == {
        "path": "/platform/api/v1/accounts",
        "token": "platform-token",
        "body": {"name": "Acme"},
    }


async def test_list_accounts_reads_payload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"payload": [{"id": 1, "name": "A"}]})

    async with make_client(handler) as client:
        accounts = await client.list_accounts()

    assert accounts == [{"id": 1, "name": "A"}]


async def test_create_webhook_returns_inner_webhook() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("api_access_token") == "user-token"
        return httpx.Response(
            200,
            json={"payload": {"webhook": {"id": 1, "url": "http://x", "secret": "s3cret"}}},
        )

    async with make_client(handler) as client:
        webhook = await client.create_webhook(
            account_id="1",
            url="http://x",
            subscriptions=["message_created"],
            token="user-token",
        )

    assert webhook["secret"] == "s3cret"


async def test_issue_user_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"payload": {"access_token": "abc"}})

    async with make_client(handler) as client:
        assert await client.issue_user_token("7") == "abc"


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (404, "not_found"),
        (401, "unauthorized"),
        (422, "invalid"),
        (500, "transient"),
        (429, "transient"),
    ],
)
async def test_error_kinds(status: int, kind: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": "nope"})

    async with make_client(handler) as client:
        with pytest.raises(ChatwootError) as exc:
            await client.create_account("Acme")

    assert exc.value.kind == kind
    assert exc.value.status == status


async def test_timeout_is_transient() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("slow")

    async with make_client(handler) as client:
        with pytest.raises(ChatwootError) as exc:
            await client.create_account("Acme")

    assert exc.value.kind == "transient"


async def test_send_message_and_note_mark_private() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append({"path": request.url.path, "body": json.loads(request.content)})
        return httpx.Response(200, json={"id": 99})

    async with make_client(handler) as client:
        message = await client.send_message(
            account_id="1", conversation_id="5", content="您好", token="user-token"
        )
        note = await client.create_private_note(
            account_id="1", conversation_id="5", content="草稿", token="user-token"
        )

    assert message["id"] == 99
    assert note["id"] == 99
    assert seen[0]["path"] == "/api/v1/accounts/1/conversations/5/messages"
    assert seen[0]["body"]["message_type"] == "outgoing"
    assert seen[0]["body"]["private"] is False
    assert seen[1]["body"]["private"] is True


async def test_label_add_and_remove() -> None:
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        return httpx.Response(200, json={})

    async with make_client(handler) as client:
        await client.add_labels(
            account_id="1", conversation_id="5", labels=["ai-draft"], token="t"
        )
        await client.remove_labels(
            account_id="1", conversation_id="5", labels=["ai-draft"], token="t"
        )

    assert methods == ["POST", "DELETE"]
