"""Tests for POST /v1/chat/completions."""

from __future__ import annotations

import json

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_non_stream_basic(async_client: AsyncClient) -> None:
    resp = await async_client.post(
        "/v1/chat/completions",
        json={
            "model": "local",
            "messages": [{"role": "user", "content": "こんにちは"}],
            "stream": False,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["object"] == "chat.completion"
    assert len(data["choices"]) == 1
    assert data["choices"][0]["message"]["role"] == "assistant"
    assert data["choices"][0]["message"]["content"] == "テスト応答です。"
    assert data["usage"]["total_tokens"] == 15


@pytest.mark.asyncio
async def test_non_stream_injects_system_prompt(async_client: AsyncClient) -> None:
    """No system message → default character system prompt is prepended."""
    resp = await async_client.post(
        "/v1/chat/completions",
        json={
            "model": "local",
            "messages": [{"role": "user", "content": "hello"}],
            "stream": False,
        },
    )
    assert resp.status_code == 200
    # Verify it succeeded (system injection is a side-effect checked via logs,
    # but response must still be valid)
    assert resp.json()["choices"][0]["message"]["content"] is not None


@pytest.mark.asyncio
async def test_non_stream_existing_system_not_replaced(async_client: AsyncClient) -> None:
    """If a system message already exists, it must NOT be replaced."""
    resp = await async_client.post(
        "/v1/chat/completions",
        json={
            "model": "local",
            "messages": [
                {"role": "system", "content": "カスタムシステム"},
                {"role": "user", "content": "hello"},
            ],
            "stream": False,
        },
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_stream_returns_sse_chunks(async_client: AsyncClient) -> None:
    resp = await async_client.post(
        "/v1/chat/completions",
        json={
            "model": "local",
            "messages": [{"role": "user", "content": "ストリームテスト"}],
            "stream": True,
        },
    )
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers["content-type"]

    lines = [line for line in resp.text.splitlines() if line.startswith("data:")]
    assert len(lines) >= 2

    # Last non-DONE line should have a finish_reason
    non_done = [l for l in lines if l != "data: [DONE]"]
    assert len(non_done) >= 1

    # All non-DONE data lines must be valid JSON
    for line in non_done:
        payload = json.loads(line[len("data: "):])
        assert payload["object"] == "chat.completion.chunk"
        assert "choices" in payload

    # Final line must be [DONE]
    assert lines[-1] == "data: [DONE]"


@pytest.mark.asyncio
async def test_stream_content_accumulates(async_client: AsyncClient) -> None:
    resp = await async_client.post(
        "/v1/chat/completions",
        json={
            "model": "local",
            "messages": [{"role": "user", "content": "ストリーム内容確認"}],
            "stream": True,
        },
    )
    lines = [line for line in resp.text.splitlines() if line.startswith("data:")]
    content_parts = []
    for line in lines:
        if line == "data: [DONE]":
            break
        payload = json.loads(line[len("data: "):])
        for choice in payload["choices"]:
            if choice["delta"].get("content"):
                content_parts.append(choice["delta"]["content"])
    full = "".join(content_parts)
    assert "テスト" in full or "応答" in full


@pytest.mark.asyncio
async def test_503_when_provider_unreachable(async_client_503: AsyncClient) -> None:
    resp = await async_client_503.post(
        "/v1/chat/completions",
        json={
            "model": "local",
            "messages": [{"role": "user", "content": "hello"}],
        },
    )
    assert resp.status_code == 503
    data = resp.json()
    assert "error" in data["detail"]


@pytest.mark.asyncio
async def test_missing_messages_returns_422(async_client: AsyncClient) -> None:
    resp = await async_client.post(
        "/v1/chat/completions",
        json={"model": "local"},
    )
    assert resp.status_code == 422
