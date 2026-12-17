"""이벤트 루프 실험. 모드: upstream(외부 서비스 흉내), app(시험 대상 서버), load(부하와 표 출력)"""
import asyncio
import json
import statistics
import sys
import time
import urllib.request

UPSTREAM_SECONDS = 0.2
DB_SECONDS = 0.02
RUN_SECONDS = 20


def build_upstream():
    from fastapi import FastAPI

    app = FastAPI()

    @app.get("/slow")
    async def slow() -> dict[str, bool]:
        await asyncio.sleep(UPSTREAM_SECONDS)
        return {"ok": True}

    return app


def build_app(upstream: str):
    import httpx
    from argon2 import PasswordHasher
    from fastapi import FastAPI

    app = FastAPI()
    hasher = PasswordHasher()
    client = httpx.AsyncClient(limits=httpx.Limits(max_connections=1000, max_keepalive_connections=1000))

    def similarity() -> float:
        """순수 파이썬 CPU 작업, GIL 을 놓지 않는다 (1024차원 벡터 300쌍의 코사인 유사도)"""
        a = [((i * 37) % 101) / 101 for i in range(1024)]
        total = 0.0
        for shift in range(300):
            b = a[shift:] + a[:shift]
            total += sum(x * y for x, y in zip(a, b)) / (sum(x * x for x in a) ** 0.5 * sum(y * y for y in b) ** 0.5)
        return total

    @app.get("/io/async")
    async def io_async() -> dict[str, int]:
        return {"status": (await client.get(f"{upstream}/slow")).status_code}

    @app.get("/io/threadpool")
    def io_threadpool() -> dict[str, int]:
        return {"status": urllib.request.urlopen(f"{upstream}/slow").status}

    @app.get("/io/blocking")
    async def io_blocking() -> dict[str, int]:
        return {"status": urllib.request.urlopen(f"{upstream}/slow").status}

    @app.get("/light")
    async def light() -> dict[str, bool]:
        await asyncio.sleep(DB_SECONDS)
        return {"ok": True}

    @app.get("/cpu/hash/loop")
    async def hash_loop() -> dict[str, int]:
        return {"length": len(hasher.hash("correct-horse-battery"))}

    @app.get("/cpu/hash/thread")
    async def hash_thread() -> dict[str, int]:
        return {"length": len(await asyncio.to_thread(hasher.hash, "correct-horse-battery"))}

    @app.get("/cpu/python/loop")
    async def python_loop() -> dict[str, float]:
        return {"value": similarity()}

    @app.get("/cpu/python/thread")
    async def python_thread() -> dict[str, float]:
        return {"value": await asyncio.to_thread(similarity)}

    return app


def summarize(latencies: list[float], seconds: float) -> dict[str, float]:
    ordered = sorted(latencies)
    pick = lambda q: ordered[min(len(ordered) - 1, int(len(ordered) * q))] * 1000
    return {"n": len(ordered), "rps": len(ordered) / seconds, "p50": pick(0.5), "p95": pick(0.95), "p99": pick(0.99)}


async def run(base: str, users: int, heavy_path: str | None, light_path: str, heavy_every: int) -> dict[str, dict]:
    """사용자 수만큼 동시에, 응답을 받으면 바로 다음 요청을 보낸다. heavy_every 번째 사용자는 무거운 요청만 보낸다"""
    try:
        import httpx
    except ImportError:
        import httpx2 as httpx

    results: dict[str, list[float]] = {"light": [], "heavy": []}
    deadline = time.perf_counter() + RUN_SECONDS

    async def user(index: int, client: httpx.AsyncClient) -> None:
        kind = "heavy" if heavy_path and index % heavy_every == 0 else "light"
        path = heavy_path if kind == "heavy" else light_path
        while time.perf_counter() < deadline:
            started = time.perf_counter()
            response = await client.get(base + path, timeout=120)
            assert response.status_code == 200, response.status_code
            results[kind].append(time.perf_counter() - started)

    async with httpx.AsyncClient(limits=httpx.Limits(max_connections=2000, max_keepalive_connections=2000)) as client:
        await asyncio.gather(*[user(i, client) for i in range(users)])
    return {kind: summarize(values, RUN_SECONDS) for kind, values in results.items() if values}


async def load(base: str) -> None:
    rows = []
    for users in (10, 50, 200):
        for name, path in (("async + await", "/io/async"), ("def (스레드풀 40)", "/io/threadpool"), ("async 안에서 막는 호출", "/io/blocking")):
            stats = (await run(base, users, None, path, 0))["light"]
            rows.append({"experiment": "io", "users": users, "variant": name, **stats})
            print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
    for work, label in (("hash", "argon2 해시"), ("python", "순수 파이썬 유사도")):
        for place, name in (("loop", "이벤트 루프에서 실행"), ("thread", "asyncio.to_thread")):
            stats = await run(base, 50, f"/cpu/{work}/{place}", "/light", 10)
            for kind in ("light", "heavy"):
                rows.append({"experiment": "cpu", "work": label, "variant": name, "kind": kind, **stats[kind]})
                print(json.dumps(rows[-1], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "load":
        asyncio.run(load(sys.argv[2]))
    else:
        import uvicorn

        application = build_upstream() if mode == "upstream" else build_app(sys.argv[2])
        uvicorn.run(application, host="0.0.0.0", port=8000, log_level="warning")
