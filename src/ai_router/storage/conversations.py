"""ORM models and helpers for conversation / message persistence."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional, Sequence

from sqlalchemy import ForeignKey, Float, Integer, String, Text, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: uuid.uuid4().hex)
    created_at: Mapped[datetime] = mapped_column(default=_utcnow)
    model: Mapped[str] = mapped_column(String(128))
    provider: Mapped[str] = mapped_column(String(64))
    character_name: Mapped[str] = mapped_column(String(128), default="default")

    messages: Mapped[list[Message]] = relationship(
        "Message", back_populates="conversation", order_by="Message.position"
    )
    request_logs: Mapped[list[RequestLog]] = relationship(
        "RequestLog", back_populates="conversation"
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"))
    role: Mapped[str] = mapped_column(String(32))
    content: Mapped[str] = mapped_column(Text, default="")
    position: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(default=_utcnow)

    conversation: Mapped[Conversation] = relationship(
        "Conversation", back_populates="messages"
    )


class RequestLog(Base):
    __tablename__ = "request_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"))
    provider: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(128))
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(default=_utcnow)

    conversation: Mapped[Conversation] = relationship(
        "Conversation", back_populates="request_logs"
    )


async def save_conversation(
    session: AsyncSession,
    *,
    conversation_id: str,
    model: str,
    provider: str,
    character_name: str,
    messages: list[dict[str, str]],
    prompt_tokens: int,
    completion_tokens: int,
    duration_ms: float,
) -> None:
    conv = Conversation(
        id=conversation_id,
        model=model,
        provider=provider,
        character_name=character_name,
    )
    session.add(conv)

    for pos, msg in enumerate(messages):
        session.add(
            Message(
                conversation_id=conversation_id,
                role=msg["role"],
                content=msg.get("content") or "",
                position=pos,
            )
        )

    session.add(
        RequestLog(
            conversation_id=conversation_id,
            provider=provider,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            duration_ms=duration_ms,
        )
    )

    await session.commit()


async def get_stats(session: AsyncSession) -> dict[str, object]:
    from sqlalchemy import func

    total_result = await session.execute(
        select(
            func.count(RequestLog.id).label("total_requests"),
            func.coalesce(func.sum(RequestLog.prompt_tokens), 0).label("total_prompt_tokens"),
            func.coalesce(func.sum(RequestLog.completion_tokens), 0).label("total_completion_tokens"),
        )
    )
    row = total_result.one()

    today = datetime.now(timezone.utc).date()
    daily_result = await session.execute(
        select(func.count(RequestLog.id)).where(
            func.date(RequestLog.created_at) == today.isoformat()
        )
    )
    daily_count = daily_result.scalar() or 0

    return {
        "total_requests": row.total_requests,
        "total_prompt_tokens": row.total_prompt_tokens,
        "total_completion_tokens": row.total_completion_tokens,
        "daily_requests": daily_count,
        "cost_usd": 0.0,
    }
