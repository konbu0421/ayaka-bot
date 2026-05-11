"""Shared fixtures for all tests."""

from __future__ import annotations

import json
from typing import Any, AsyncIterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_router.characters import Character, CharacterLoader
from ai_router.config import RouterConfig
from ai_router.main import app
from ai_router.providers.base import ProviderProtocol
from ai_router.router import AIRouter
from ai_router.schemas.openai import (
    ChatChoice,
    ChatCompletionChunk,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    DeltaMessage,
    StreamChoice,
    UsageInfo,
)
from ai_router.storage.db import Base, get_session, init_db


# ── In-memory SQLite for tests ──────────────────────────────────────────────

@pytest.fixture(scope="function")
async def db_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        from ai_router.storage.conversations import Conversation, Message, RequestLog  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        yield session

    await engine.dispose()


# ── Mock provider ────────────────────────────────────────────────────────────

MOCK_RESPONSE = ChatCompletionResponse(
    model="local",
    choices=[
        ChatChoice(
            index=0,
            message=ChatMessage(role="assistant", content="テスト応答です。"),
            finish_reason="stop",
        )
    ],
    usage=UsageInfo(prompt_tokens=10, completion_tokens=5, total_tokens=15),
)

MOCK_CHUNKS = [
    ChatCompletionChunk(
        model="local",
        choices=[StreamChoice(index=0, delta=DeltaMessage(content="テスト"), finish_reason=None)],
    ),
    ChatCompletionChunk(
        model="local",
        choices=[StreamChoice(index=0, delta=DeltaMessage(content="応答"), finish_reason=None)],
    ),
    ChatCompletionChunk(
        model="local",
        choices=[StreamChoice(index=0, delta=DeltaMessage(), finish_reason="stop")],
    ),
]


class MockProvider:
    @property
    def name(self) -> str:
        return "mock"

    async def check_health(self) -> tuple[bool, float]:
        return True, 1.0

    async def chat_complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        return MOCK_RESPONSE

    async def chat_complete_stream(  # type: ignore[override]
        self, request: ChatCompletionRequest
    ) -> AsyncIterator[ChatCompletionChunk]:
        for chunk in MOCK_CHUNKS:
            yield chunk


class UnreachableProvider:
    @property
    def name(self) -> str:
        return "unreachable"

    async def check_health(self) -> tuple[bool, float]:
        return False, 0.0

    async def chat_complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=503,
            detail={"error": {"message": "Provider unreachable", "type": "service_unavailable", "code": 503}},
        )

    async def chat_complete_stream(  # type: ignore[override]
        self, request: ChatCompletionRequest
    ) -> AsyncIterator[ChatCompletionChunk]:
        from fastapi import HTTPException
        # Raise on first iteration
        if True:
            raise HTTPException(
                status_code=503,
                detail={"error": {"message": "Provider unreachable", "type": "service_unavailable", "code": 503}},
            )
        yield  # type: ignore[misc]  # makes this an async generator


# ── RouterConfig for tests ──────────────────────────────────────────────────

@pytest.fixture
def test_config(tmp_path: Any) -> RouterConfig:
    config = RouterConfig()
    config.storage.sqlite_path = str(tmp_path / "test.db")
    config.characters.default = "./config/characters/default.yaml"
    return config


# ── FastAPI async test client ────────────────────────────────────────────────

@pytest_asyncio.fixture
async def async_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        from ai_router.storage.conversations import Conversation, Message, RequestLog  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)

    mock_ai_router = MagicMock(spec=AIRouter)
    mock_ai_router.get_active_provider.return_value = MockProvider()
    mock_ai_router.get_all_providers.return_value = {"mock": MockProvider()}
    mock_ai_router.active_provider_name = "mock"

    default_char = Character(
        name="default",
        display_name="アシスタント",
        system_prompt="テスト用システムプロンプトです。",
    )
    mock_char_loader = MagicMock(spec=CharacterLoader)
    mock_char_loader.get_default.return_value = default_char

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    app.state.ai_router = mock_ai_router
    app.state.char_loader = mock_char_loader

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest_asyncio.fixture
async def async_client_503(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """Client that uses an unreachable provider to trigger 503 errors."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        from ai_router.storage.conversations import Conversation, Message, RequestLog  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)

    mock_ai_router = MagicMock(spec=AIRouter)
    mock_ai_router.get_active_provider.return_value = UnreachableProvider()
    mock_ai_router.get_all_providers.return_value = {"unreachable": UnreachableProvider()}
    mock_ai_router.active_provider_name = "unreachable"

    default_char = Character(
        name="default",
        display_name="アシスタント",
        system_prompt="テスト用システムプロンプトです。",
    )
    mock_char_loader = MagicMock(spec=CharacterLoader)
    mock_char_loader.get_default.return_value = default_char

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    app.state.ai_router = mock_ai_router
    app.state.char_loader = mock_char_loader

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()
    await engine.dispose()
