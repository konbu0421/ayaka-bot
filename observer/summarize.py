"""Daily conversation summarizer — reads SQLite, calls LLM, writes Markdown."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import aiosqlite
import httpx
import structlog

logger = structlog.get_logger(__name__)

JST = timezone(timedelta(hours=9))

_SUMMARY_SYSTEM_PROMPT = """\
あなたは会話ログの要約担当です。
与えられた会話ログを簡潔に要約してください。

# 出力形式
- 200字以内の日本語テキスト
- 箇条書き不要、一段落で
- 話題・こんぶの状態・気になる点を含める
- 宵ちゃんの口調は不要（あくまでメモとして）
"""

_SUMMARY_USER_TEMPLATE = """\
以下は {date} の会話ログです（{count} 件）。要約してください。

---
{messages}
---
"""


class DailySummarizer:
    def __init__(
        self,
        sqlite_path: str,
        ai_router_url: str,
        summaries_dir: Path,
    ) -> None:
        self._sqlite_path = sqlite_path
        self._ai_router_url = ai_router_url.rstrip("/")
        self._summaries_dir = summaries_dir

    async def run(self, target_date: date) -> dict[str, Any]:
        messages = await self._fetch_messages(target_date)

        if not messages:
            logger.info("no_messages", date=str(target_date))
            summary = "この日の会話はなかった。"
        else:
            summary = await self._call_llm(target_date, messages)

        saved_path = self._save_summary(target_date, summary, len(messages))

        return {
            "summary": summary,
            "message_count": len(messages),
            "saved_path": str(saved_path),
        }

    async def _fetch_messages(self, target_date: date) -> list[dict[str, str]]:
        start = datetime.combine(target_date, datetime.min.time()).replace(tzinfo=JST)
        end = start + timedelta(days=1)

        start_iso = start.astimezone(timezone.utc).isoformat()
        end_iso = end.astimezone(timezone.utc).isoformat()

        async with aiosqlite.connect(self._sqlite_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT m.role, m.content
                FROM messages m
                JOIN conversations c ON m.conversation_id = c.id
                WHERE c.created_at >= ? AND c.created_at < ?
                ORDER BY c.created_at, m.id
                """,
                (start_iso, end_iso),
            ) as cursor:
                rows = await cursor.fetchall()

        return [{"role": row["role"], "content": row["content"]} for row in rows]

    async def _call_llm(self, target_date: date, messages: list[dict[str, str]]) -> str:
        formatted = "\n".join(
            f"[{m['role']}] {m['content']}" for m in messages
        )
        user_content = _SUMMARY_USER_TEMPLATE.format(
            date=str(target_date),
            count=len(messages),
            messages=formatted,
        )

        payload = {
            "model": "local",
            "messages": [
                {"role": "system", "content": _SUMMARY_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "stream": False,
            "temperature": 0.3,
            "max_tokens": 300,
        }

        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                f"{self._ai_router_url}/v1/chat/completions",
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            resp.raise_for_status()
            data = resp.json()

        summary: str = data["choices"][0]["message"]["content"].strip()
        logger.info("summary_generated", date=str(target_date), length=len(summary))
        return summary

    def _save_summary(self, target_date: date, summary: str, message_count: int) -> Path:
        path = self._summaries_dir / f"{target_date}.md"
        content = f"# {target_date} の会話要約\n\n> メッセージ数: {message_count}\n\n{summary}\n"
        path.write_text(content, encoding="utf-8")
        logger.info("summary_saved", path=str(path))
        return path
