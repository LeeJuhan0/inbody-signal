import asyncio
import json
from functools import lru_cache
from typing import Any

import boto3
from anthropic import AsyncAnthropicBedrock

from app.core.config import get_settings

_EMBEDDING_MODEL = "amazon.titan-embed-text-v2:0"
_EMBEDDING_DIMENSIONS = 1024
_MAX_OUTPUT_TOKENS = 2000


@lru_cache
def _claude() -> AsyncAnthropicBedrock:
    """Claude 호출 클라이언트 전역 싱글턴"""
    settings = get_settings()
    return AsyncAnthropicBedrock(aws_region=settings.aws_region, aws_profile=settings.aws_profile)


@lru_cache
def _runtime() -> Any:
    """임베딩 호출용 boto3 클라이언트 싱글턴"""
    settings = get_settings()
    session = boto3.Session(profile_name=settings.aws_profile, region_name=settings.aws_region)
    return session.client("bedrock-runtime")


async def extract_json(system: str, text: str, schema: dict[str, Any]) -> dict[str, Any]:
    """글 하나에서 스키마에 맞춘 값 추출"""
    message = await _claude().messages.create(
        model=get_settings().bedrock_claude_model,
        max_tokens=_MAX_OUTPUT_TOKENS,
        system=system,
        messages=[{"role": "user", "content": text}],
        output_config={"format": {"type": "json_schema", "schema": schema}},
    )
    if message.stop_reason != "end_turn":
        raise RuntimeError(f"추출이 끝나지 않음: {message.stop_reason}")
    return json.loads(next(block.text for block in message.content if block.type == "text"))


async def embed(texts: list[str]) -> list[list[float]]:
    """문장마다 1024차원 정규화 임베딩"""
    return await asyncio.to_thread(_embed_all, texts)


def _embed_all(texts: list[str]) -> list[list[float]]:
    """boto3 의 막는 호출로 한 문장씩 임베딩"""
    return [_embed_one(text) for text in texts]


def _embed_one(text: str) -> list[float]:
    """Titan 임베딩 호출 한 번"""
    body = json.dumps({"inputText": text, "dimensions": _EMBEDDING_DIMENSIONS, "normalize": True})
    response = _runtime().invoke_model(modelId=_EMBEDDING_MODEL, body=body)
    return json.loads(response["body"].read())["embedding"]
