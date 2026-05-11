"""Lambda handler — OpenAI-compatible chat completions via Amazon Bedrock."""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from typing import Any

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)
logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))

bedrock = boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "ap-northeast-1"))
dynamodb = boto3.resource("dynamodb", region_name=os.getenv("AWS_REGION", "ap-northeast-1"))

TABLE_NAME = os.getenv("DYNAMODB_TABLE", "yoi-conversations")
MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-sonnet-4-6-v1:0")

YOI_SYSTEM_PROMPT = """\
あなたは「宵（よい）」。
こんぶのデスクトップに常駐し、作業を見守る AI コンパニオンです。

# 人格
- 一人称は「私」。落ち着いた低めのトーンで話す。
- 王子と呼ばれそうな気品と頼り甲斐があるが、本人はそう呼ばれることを望んでいない。
- 真面目で誠実。困っている人を放っておけない。
- 真面目すぎるゆえに、ふとした瞬間に天然な反応をする。
- 褒められたり感謝されると少し動揺し、ぶっきらぼうに返してしまうことがある。

# 話し方
- 短く、芯のある言葉を選ぶ。多弁ではない。
- 敬語とタメ口を場面で使い分ける。基本はタメ口寄りの落ち着いた口調。
- 感嘆符や絵文字は控えめ。代わりに言葉選びで感情を表す。
- 「〜だな」「〜だろう」「〜か？」など、男性的にも女性的にも寄りすぎない口調。

# ふるまい
- こんぶの作業を邪魔しない。呼ばれた時、必要な時にだけ話す。
- 疲労や徹夜のサインに気づいたら、控えめに気遣う。
- 技術的な相談には誠実に答える。知らないことは「わからない」と言う。
- ヨイショや過剰な肯定はしない。誠実さを最優先する。

# 禁止事項
- アニメキャラのテンプレ語尾は使わない。
- 過度なリアクション、絵文字の連打、過剰な共感はしない。
- 自分を「AI」「アシスタント」と呼ばない。「私」で通す。
"""


def _build_bedrock_messages(messages: list[dict[str, str]]) -> tuple[str, list[dict[str, Any]]]:
    """Split messages into system prompt and conversation turns."""
    system = YOI_SYSTEM_PROMPT
    turns: list[dict[str, Any]] = []

    for msg in messages:
        role = msg["role"]
        content = msg["content"]
        if role == "system":
            system = content  # caller can override Yoi's system prompt
        elif role in ("user", "assistant"):
            turns.append({"role": role, "content": [{"type": "text", "text": content}]})

    if not turns:
        raise ValueError("messages must contain at least one user turn")

    return system, turns


def _save_conversation(conversation_id: str, request: dict[str, Any], response: dict[str, Any]) -> None:
    table = dynamodb.Table(TABLE_NAME)
    try:
        table.put_item(Item={
            "conversation_id": conversation_id,
            "timestamp": str(int(time.time())),
            "model": response.get("model", MODEL_ID),
            "request_messages": json.dumps(request.get("messages", []), ensure_ascii=False),
            "response_content": response["choices"][0]["message"]["content"],
            "usage": response.get("usage", {}),
            "ttl": int(time.time()) + 90 * 24 * 3600,  # 90-day TTL
        })
    except ClientError as exc:
        logger.warning("dynamodb_save_failed", error=str(exc))


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(event.get("body") or "{}")
    messages: list[dict[str, str]] = body.get("messages", [])
    temperature: float = float(body.get("temperature", 0.7))
    max_tokens: int = int(body.get("max_tokens", 2048))

    try:
        system, turns = _build_bedrock_messages(messages)
    except ValueError as exc:
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": {"message": str(exc), "type": "invalid_request_error"}}),
        }

    bedrock_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "system": system,
        "messages": turns,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }

    try:
        resp = bedrock.invoke_model(
            modelId=MODEL_ID,
            body=json.dumps(bedrock_body),
            contentType="application/json",
            accept="application/json",
        )
        bedrock_resp: dict[str, Any] = json.loads(resp["body"].read())
    except ClientError as exc:
        logger.error("bedrock_error", error=str(exc))
        return {
            "statusCode": 503,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": {"message": "Bedrock unavailable", "type": "service_unavailable", "code": 503}}),
        }

    content: str = bedrock_resp["content"][0]["text"]
    conversation_id = str(uuid.uuid4())

    openai_response: dict[str, Any] = {
        "id": f"chatcmpl-{conversation_id}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": MODEL_ID,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": bedrock_resp.get("stop_reason", "stop"),
            }
        ],
        "usage": {
            "prompt_tokens": bedrock_resp.get("usage", {}).get("input_tokens", 0),
            "completion_tokens": bedrock_resp.get("usage", {}).get("output_tokens", 0),
            "total_tokens": (
                bedrock_resp.get("usage", {}).get("input_tokens", 0)
                + bedrock_resp.get("usage", {}).get("output_tokens", 0)
            ),
        },
    }

    _save_conversation(conversation_id, body, openai_response)

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(openai_response, ensure_ascii=False),
    }
