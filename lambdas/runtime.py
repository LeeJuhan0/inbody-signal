import os
import ssl
from functools import lru_cache
from typing import Any

import boto3
import httpx2

_PARAMS = "/inbody-signal/prod"
_SECRET_NAMES = ("NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET", "INTERNAL_TOKEN")
_SERVER_ONLY = ("DATABASE_URL", "JWT_PRIVATE_KEY", "JWT_PUBLIC_KEY", "JWT_KEY_ID", "ALLOWED_ORIGINS")
_TIMEOUT_SECONDS = 60


@lru_cache
def load_settings() -> None:
    """콜드 스타트에 SSM 값을 환경변수로, 서버 전용 설정은 빈 값"""
    ssm = boto3.client("ssm")
    names = [f"{_PARAMS}/{name}" for name in _SECRET_NAMES]
    for parameter in ssm.get_parameters(Names=names, WithDecryption=True)["Parameters"]:
        os.environ[parameter["Name"].rsplit("/", 1)[1]] = parameter["Value"]
    for name in _SERVER_ONLY:
        os.environ.setdefault(name, "")
    return None


def _ssl_context() -> ssl.SSLContext:
    """공인 인증 기관과 서버 자체 서명 인증서 신뢰"""
    context = ssl.create_default_context()
    edge_cert = os.environ.get("EDGE_CERT")

    if edge_cert:
        context.load_verify_locations(cadata=edge_cert)
    return context


async def call_server(method: str, path: str, body: dict[str, Any]) -> dict[str, Any] | None:
    """nginx 를 거쳐 웹서버의 내부 적재 API 호출"""
    headers = {"X-Internal-Token": os.environ["INTERNAL_TOKEN"]}
    async with httpx2.AsyncClient(base_url=os.environ["SERVER_URL"], timeout=_TIMEOUT_SECONDS, verify=_ssl_context()) as client:
        response = await client.request(method, f"/api/internal{path}", json=body, headers=headers)
    response.raise_for_status()
    return response.json()["data"] if response.content else None
