#!/bin/sh
# 시험 대상 서버만 코어 1개(--cpus=1 --cpuset-cpus=0)로 묶는다. 외부 서비스 흉내는 다른 코어, 부하 발생기는 호스트에서 돈다
set -e
cd "$(dirname "$0")"
docker build -q -t eventloop-bench - <<'DOCKER'
FROM python:3.12-slim
RUN pip install -q fastapi uvicorn httpx argon2-cffi
DOCKER
docker network create bench >/dev/null 2>&1 || true
docker rm -f bench-upstream bench-app >/dev/null 2>&1 || true
RUN="docker run -d --rm --network bench -v $PWD/eventloop_bench.py:/bench.py:ro"
$RUN --name bench-upstream --cpuset-cpus=1 eventloop-bench python /bench.py upstream >/dev/null
$RUN --name bench-app --cpus=1 --cpuset-cpus=0 -p 127.0.0.1:18000:8000 eventloop-bench python /bench.py app http://bench-upstream:8000 >/dev/null
sleep 3
poetry run python eventloop_bench.py load http://127.0.0.1:18000
docker rm -f bench-upstream bench-app >/dev/null
