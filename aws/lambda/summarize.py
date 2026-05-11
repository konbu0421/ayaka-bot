"""Lambda handler — summarize DynamoDB conversation items via Bedrock."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)
logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))

bedrock = boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "ap-northeast-1"))
MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-haiku-4-5-20251001-v1:0")

_SYSTEM = """\
あなたは会話ログの要約担当です。
与えられた会話ログを簡潔に要約してください。

# 出力形式
- 200字以内の日本語テキスト
- 箇条書き不要、一段落で
- 話題・こんぶの状態・気になる点を含める
"""


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    target_date: str = event["date"]
    items: list[dict[str, Any]] = event.get("items", [])

    formatted_lines: list[str] = []
    for item in items:
        raw = item.get("request_messages", {}).get("S", "[]")
        messages: list[dict[str, str]] = json.loads(raw)
        for msg in messages:
            if msg["role"] in ("user", "assistant"):
                formatted_lines.append(f"[{msg['role']}] {msg['content']}")

    formatted = "\n".join(formatted_lines) or "（内容なし）"
    user_content = f"以下は {target_date} の会話ログです（{len(items)} 件）。要約してください。\n\n---\n{formatted}\n---"

    bedrock_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "system": _SYSTEM,
        "messages": [{"role": "user", "content": [{"type": "text", "text": user_content}]}],
        "max_tokens": 400,
        "temperature": 0.3,
    }

    try:
        resp = bedrock.invoke_model(
            modelId=MODEL_ID,
            body=json.dumps(bedrock_body),
            contentType="application/json",
            accept="application/json",
        )
        data: dict[str, Any] = json.loads(resp["body"].read())
        summary: str = data["content"][0]["text"].strip()
    except ClientError as exc:
        logger.error("bedrock_error", error=str(exc))
        summary = "（要約生成に失敗しました）"

    return {"summary": summary, "message_count": len(items)}
