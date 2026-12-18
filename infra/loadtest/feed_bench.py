"""피드 화면 부하: 사용자마다 피드 1회와 도메인별 조회 6회를 부르고 생각하는 시간만큼 쉰다."""

import asyncio
import random
import re
import statistics
import sys
import time
from pathlib import Path

import httpx2

_ENV = Path(__file__).resolve().parents[2] / ".env"
_TIERS = ("now", "watch", "watch", "lowered", "lowered")


def _percentile(values: list[float], percent: int) -> float:
    """정렬한 값의 백분위"""
    return sorted(values)[min(len(values) - 1, len(values) * percent // 100)]


async def _user(client: httpx2.AsyncClient, until: float, think: float, feed: list[float], page: list[float], errors: list[int]) -> None:
    """한 사용자가 피드 화면을 반복해 여는 흐름"""
    await asyncio.sleep(random.uniform(0, think))
    while time.monotonic() < until:
        started = time.monotonic()
        response = await client.get("/api/signals", params={"tier": random.choice(_TIERS), "size": 10})

        if response.status_code != 200:
            errors.append(response.status_code)
            continue

        items = response.json()["data"]["items"]
        feed.append(time.monotonic() - started)
        ids = [("signalIds", item["id"]) for item in items]
        types = [("facilityTypes", item["facilityType"]) for item in items if item["facilityType"]]
        keys = [("keys", f"{item['organizationId']}:{item['facilityType'] or ''}") for item in items if item["organizationId"]]
        calls = [("/api/comments/counts", ids), ("/api/cases/chunks", ids), ("/api/deals/owners", ids), ("/api/bids/procurements", ids)]
        calls += [("/api/cases/price-ranges", types)] if types else []
        calls += [("/api/organizations/departments", keys)] if keys else []
        extras = await asyncio.gather(*(client.get(path, params=params) for path, params in calls)) if ids else []
        errors.extend(extra.status_code for extra in extras if extra.status_code != 200)
        page.append(time.monotonic() - started)
        await asyncio.sleep(random.uniform(think / 2, think * 1.5))


async def main(base_url: str, users: int, seconds: int, think: float) -> None:
    """로그인 한 번 뒤 사용자 수만큼 동시에 돌리고 한 줄로 요약"""
    env = dict(re.findall(r"^(QA_ADMIN_\w+)=(.*)$", _ENV.read_text(), re.M))
    limits = httpx2.Limits(max_connections=users * 6)
    async with httpx2.AsyncClient(base_url=base_url, timeout=60, limits=limits) as client:
        login = await client.post("/api/auth/login", json={"loginId": env["QA_ADMIN_LOGIN"], "password": env["QA_ADMIN_PASSWORD"]})
        client.headers["Authorization"] = f"Bearer {login.json()['data']['accessToken']}"
        counts = (await client.get("/api/signals")).json()["data"]["counts"]
        feed: list[float] = []
        page: list[float] = []
        errors: list[int] = []
        until = time.monotonic() + seconds
        await asyncio.gather(*(_user(client, until, think, feed, page, errors) for _ in range(users)))
    ms = lambda values, percent: f"{_percentile(values, percent) * 1000:,.0f}ms"  # noqa: E731
    sys.stdout.write(
        f"묶음 {sum(counts.values()):>6,} 사용자 {users} 생각 {think}s | 화면 {len(page) / seconds:5.1f}/s | "
        f"피드 p50 {ms(feed, 50)} p95 {ms(feed, 95)} | 화면 전체 p50 {ms(page, 50)} p95 {ms(page, 95)} "
        f"평균 {statistics.mean(page) * 1000:,.0f}ms | 오류 {len(errors)}\n"
    )


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])))
