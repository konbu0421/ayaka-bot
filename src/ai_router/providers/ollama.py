"""Ollama provider implementation."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, AsyncIterator, Optional

import httpx
from fastapi import HTTPException

from ..config import RouterConfig
from ..schemas.openai import (
    ChatChoice,
    ChatCompletionChunk,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    DeltaMessage,
    StreamChoice,
    UsageInfo,
)


class OllamaProvider:
    def __init__(
        self,
        config: RouterConfig,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        cfg = config.providers.ollama
        self._base_url = cfg.base_url.rstrip("/")
        self._model = cfg.model
        self._timeout = cfg.timeout_seconds
        self._transport = transport

    def _make_client(self) -> httpx.AsyncClient:
        if self._transport is not None:
            return httpx.AsyncClient(transport=self._transport)
        return httpx.AsyncClient()

    @property
    def name(self) -> str:
        return "ollama"

    async def check_health(self) -> tuple[bool, float]:
        async with self._make_client() as client:
            start = time.monotonic()
            try:
                resp = await client.get(f"{self._base_url}/api/tags", timeout=5.0)
                latency = (time.monotonic() - start) * 1000
                return resp.status_code == 200, round(latency, 2)
            except Exception:
                return False, 0.0

    def _build_messages(self, messages: list[ChatMessage]) -> list[dict[str, Any]]:
        return [{"role": m.role, "content": m.content or ""} for m in messages]

    def _build_options(self, request: ChatCompletionRequest) -> dict[str, Any]:
        options: dict[str, Any] = {}
        if request.temperature is not None:
            options["temperature"] = request.temperature
        if request.top_p is not None:
            options["top_p"] = request.top_p
        if request.max_tokens is not None:
            options["num_predict"] = request.max_tokens
        return options

    async def chat_complete(
        self,
        request: ChatCompletionRequest,
    ) -> ChatCompletionResponse:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(request.messages),
            "stream": False,
        }
        options = self._build_options(request)
        if options:
            payload["options"] = options

        async with self._make_client() as client:
            try:
                resp = await client.post(
                    f"{self._base_url}/api/chat",
                    json=payload,
                    timeout=self._timeout,
                )
                resp.raise_for_status()
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                raise HTTPException(
                    status_code=503,
                    detail={
                        "error": {
                            "message": f"Ollama provider is unreachable: {exc}",
                            "type": "service_unavailable",
                            "code": 503,
                        }
                    },
                ) from exc
            except httpx.HTTPStatusError as exc:
                raise HTTPException(
                    status_code=503,
                    detail={
                        "error": {
                            "message": f"Ollama returned error {exc.response.status_code}",
                            "type": "service_unavailable",
                            "code": 503,
                        }
                    },
                ) from exc

        data = resp.json()
        content: str = data.get("message", {}).get("content", "")
        prompt_tokens: int = data.get("prompt_eval_count", 0)
        completion_tokens: int = data.get("eval_count", 0)

        return ChatCompletionResponse(
            model=request.model,
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatMessage(role="assistant", content=content),
                    finish_reason="stop",
                )
            ],
            usage=UsageInfo(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
        )

    async def chat_complete_stream(
        self,
        request: ChatCompletionRequest,
    ) -> AsyncIterator[ChatCompletionChunk]:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(request.messages),
            "stream": True,
        }
        options = self._build_options(request)
        if options:
            payload["options"] = options

        chunk_id = f"chatcmpl-{uuid.uuid4().hex}"

        async with self._make_client() as client:
            try:
                async with client.stream(
                    "POST",
                    f"{self._base_url}/api/chat",
                    json=payload,
                    timeout=self._timeout,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError:
                            continue

                        if data.get("done"):
                            yield ChatCompletionChunk(
                                id=chunk_id,
                                model=request.model,
                                choices=[
                                    StreamChoice(
                                        index=0,
                                        delta=DeltaMessage(),
                                        finish_reason="stop",
                                    )
                                ],
                            )
                        else:
                            content = data.get("message", {}).get("content", "")
                            yield ChatCompletionChunk(
                                id=chunk_id,
                                model=request.model,
                                choices=[
                                    StreamChoice(
                                        index=0,
                                        delta=DeltaMessage(content=content),
                                        finish_reason=None,
                                    )
                                ],
                            )
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                raise HTTPException(
                    status_code=503,
                    detail={
                        "error": {
                            "message": f"Ollama provider is unreachable: {exc}",
                            "type": "service_unavailable",
                            "code": 503,
                        }
                    },
                ) from exc
