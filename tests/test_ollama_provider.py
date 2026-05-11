"""Tests for OllamaProvider using httpx mock transport."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from ai_router.config import RouterConfig
from ai_router.providers.ollama import OllamaProvider
from ai_router.schemas.openai import ChatCompletionRequest, ChatMessage


def _make_provider(
    base_url: str = "http://localhost:11434",
    transport: httpx.AsyncBaseTransport | None = None,
) -> OllamaProvider:
    config = RouterConfig()
    config.providers.ollama.base_url = base_url
    config.providers.ollama.model = "test-model"
    config.providers.ollama.timeout_seconds = 10
    return OllamaProvider(config, transport=transport)


def _make_request(stream: bool = False) -> ChatCompletionRequest:
    return ChatCompletionRequest(
        model="local",
        messages=[
            ChatMessage(role="system", content="You are helpful."),
            ChatMessage(role="user", content="こんにちは"),
        ],
        stream=stream,
        temperature=0.7,
    )


def make_sync_transport(status: int, body: dict[str, Any]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)
    return httpx.MockTransport(handler)


def make_stream_transport(lines: list[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        content = "\n".join(lines).encode()
        return httpx.Response(200, content=content)
    return httpx.MockTransport(handler)


def make_tags_transport(models: list[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m} for m in models]})
        return httpx.Response(404)
    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_chat_complete_success() -> None:
    ollama_response = {
        "model": "test-model",
        "message": {"role": "assistant", "content": "こんにちは！"},
        "done": True,
        "prompt_eval_count": 12,
        "eval_count": 8,
    }
    transport = make_sync_transport(200, ollama_response)
    provider = _make_provider(transport=transport)

    result = await provider.chat_complete(_make_request())

    assert result.choices[0].message.content == "こんにちは！"
    assert result.usage.prompt_tokens == 12
    assert result.usage.completion_tokens == 8
    assert result.usage.total_tokens == 20


@pytest.mark.asyncio
async def test_chat_complete_connect_error_raises_503() -> None:
    provider = _make_provider("http://nonexistent.local:11434")

    with pytest.raises(Exception) as exc_info:
        await provider.chat_complete(_make_request())

    exc = exc_info.value
    assert hasattr(exc, "status_code")
    assert exc.status_code == 503  # type: ignore[union-attr]


@pytest.mark.asyncio
async def test_check_health_reachable() -> None:
    transport = make_tags_transport(["llama3.3-swallow-8b"])
    provider = _make_provider(transport=transport)

    reachable, latency = await provider.check_health()
    assert reachable is True
    assert latency >= 0.0


@pytest.mark.asyncio
async def test_check_health_unreachable() -> None:
    provider = _make_provider("http://nonexistent.local:11434")
    reachable, latency = await provider.check_health()
    assert reachable is False
    assert latency == 0.0


@pytest.mark.asyncio
async def test_chat_complete_stream_chunks() -> None:
    stream_lines = [
        json.dumps({"model": "test", "message": {"role": "assistant", "content": "Hello"}, "done": False}),
        json.dumps({"model": "test", "message": {"role": "assistant", "content": " World"}, "done": False}),
        json.dumps({"model": "test", "message": {"role": "assistant", "content": ""}, "done": True,
                    "prompt_eval_count": 5, "eval_count": 3}),
    ]
    transport = make_stream_transport(stream_lines)
    provider = _make_provider(transport=transport)

    chunks = []
    async for chunk in provider.chat_complete_stream(_make_request(stream=True)):
        chunks.append(chunk)

    assert len(chunks) == 3
    assert chunks[0].choices[0].delta.content == "Hello"
    assert chunks[1].choices[0].delta.content == " World"
    assert chunks[2].choices[0].finish_reason == "stop"


@pytest.mark.asyncio
async def test_chat_complete_stream_empty_lines_skipped() -> None:
    stream_lines = [
        "",
        json.dumps({"model": "test", "message": {"role": "assistant", "content": "Hi"}, "done": False}),
        "",
        json.dumps({"model": "test", "message": {"role": "assistant", "content": ""}, "done": True}),
    ]
    transport = make_stream_transport(stream_lines)
    provider = _make_provider(transport=transport)

    chunks = []
    async for chunk in provider.chat_complete_stream(_make_request(stream=True)):
        chunks.append(chunk)

    assert len(chunks) == 2
    assert chunks[0].choices[0].delta.content == "Hi"


@pytest.mark.asyncio
async def test_provider_name() -> None:
    provider = _make_provider()
    assert provider.name == "ollama"
