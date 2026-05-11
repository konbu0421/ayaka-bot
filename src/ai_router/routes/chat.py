"""POST /v1/chat/completions — OpenAI-compatible chat endpoint."""

from __future__ import annotations

import time
import uuid
from typing import AsyncIterator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ..characters import CharacterLoader
from ..observability.logging import get_logger
from ..router import AIRouter
from ..schemas.openai import ChatCompletionRequest, ChatCompletionResponse, ChatMessage
from ..storage.conversations import save_conversation
from ..storage.db import get_session

router = APIRouter()
logger = get_logger(__name__)


def _get_ai_router(request: Request) -> AIRouter:
    return request.app.state.ai_router  # type: ignore[no-any-return]


def _get_char_loader(request: Request) -> CharacterLoader:
    return request.app.state.char_loader  # type: ignore[no-any-return]


def _inject_system_prompt(
    messages: list[ChatMessage],
    char_loader: CharacterLoader,
) -> list[ChatMessage]:
    """Prepend default character system prompt when none is provided."""
    has_system = any(m.role == "system" for m in messages)
    if not has_system:
        default = char_loader.get_default()
        system_msg = ChatMessage(role="system", content=default.system_prompt)
        return [system_msg, *messages]
    return messages


@router.post("/v1/chat/completions", response_model=None)
async def chat_completions(
    body: ChatCompletionRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse | ChatCompletionResponse:
    ai_router = _get_ai_router(request)
    char_loader = _get_char_loader(request)
    provider = ai_router.get_active_provider()

    body.messages = _inject_system_prompt(body.messages, char_loader)
    conversation_id = f"conv-{uuid.uuid4().hex}"
    start_time = time.monotonic()

    logger.info(
        "chat_request",
        conversation_id=conversation_id,
        model=body.model,
        provider=provider.name,
        stream=body.stream,
        message_count=len(body.messages),
    )

    if body.stream:
        return StreamingResponse(
            _stream_sse(
                body,
                provider,
                session,
                conversation_id,
                start_time,
                char_loader,
            ),
            media_type="text/event-stream",
        )

    response = await provider.chat_complete(body)
    duration_ms = (time.monotonic() - start_time) * 1000

    messages_to_save = [{"role": m.role, "content": m.content or ""} for m in body.messages]
    if response.choices:
        msg = response.choices[0].message
        messages_to_save.append({"role": msg.role, "content": msg.content or ""})

    await save_conversation(
        session,
        conversation_id=conversation_id,
        model=body.model,
        provider=provider.name,
        character_name=char_loader.get_default().name,
        messages=messages_to_save,
        prompt_tokens=response.usage.prompt_tokens,
        completion_tokens=response.usage.completion_tokens,
        duration_ms=duration_ms,
    )

    logger.info(
        "chat_response",
        conversation_id=conversation_id,
        duration_ms=round(duration_ms, 2),
        total_tokens=response.usage.total_tokens,
    )

    return response


async def _stream_sse(
    body: ChatCompletionRequest,
    provider: object,
    session: AsyncSession,
    conversation_id: str,
    start_time: float,
    char_loader: CharacterLoader,
) -> AsyncIterator[str]:
    from ..providers.base import ProviderProtocol

    assert isinstance(provider, ProviderProtocol)

    full_content = ""
    prompt_tokens = 0
    completion_tokens = 0

    async for chunk in provider.chat_complete_stream(body):
        if chunk.choices:
            delta_content = chunk.choices[0].delta.content or ""
            full_content += delta_content
        yield f"data: {chunk.model_dump_json()}\n\n"

    yield "data: [DONE]\n\n"

    duration_ms = (time.monotonic() - start_time) * 1000
    messages_to_save = [{"role": m.role, "content": m.content or ""} for m in body.messages]
    messages_to_save.append({"role": "assistant", "content": full_content})

    await save_conversation(
        session,
        conversation_id=conversation_id,
        model=body.model,
        provider=provider.name,  # type: ignore[union-attr]
        character_name=char_loader.get_default().name,
        messages=messages_to_save,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        duration_ms=duration_ms,
    )

    logger.info(
        "chat_stream_complete",
        conversation_id=conversation_id,
        duration_ms=round(duration_ms, 2),
    )
