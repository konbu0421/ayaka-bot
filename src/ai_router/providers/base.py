"""Provider Protocol — the abstraction all LLM backends must implement.

Adding a new provider (e.g. anthropic.py, bedrock.py) only requires
implementing this Protocol; no other code needs to change.
"""

from __future__ import annotations

from typing import AsyncIterator, Protocol, runtime_checkable

from ..schemas.openai import (
    ChatCompletionChunk,
    ChatCompletionRequest,
    ChatCompletionResponse,
)


@runtime_checkable
class ProviderProtocol(Protocol):
    @property
    def name(self) -> str:
        """Unique identifier for this provider (e.g. 'ollama', 'anthropic')."""
        ...

    async def check_health(self) -> tuple[bool, float]:
        """Return (reachable, latency_ms). Latency is 0.0 when unreachable."""
        ...

    async def chat_complete(
        self,
        request: ChatCompletionRequest,
    ) -> ChatCompletionResponse:
        """Non-streaming chat completion. Raises HTTPException(503) if unreachable."""
        ...

    async def chat_complete_stream(
        self,
        request: ChatCompletionRequest,
    ) -> AsyncIterator[ChatCompletionChunk]:
        """Streaming chat completion as an async generator of chunks."""
        ...
