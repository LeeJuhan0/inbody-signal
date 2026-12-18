#!/bin/sh
# 피드 조회 부하 실험. 로컬 DB 를 복사해 기사 수를 늘려 가며 동시 사용자 100명으로 잰다. Bedrock 은 부르지 않는다.
# t3.micro(2 vCPU, 1GB)를 흉내 내 웹서버와 DB 를 각각 코어 1개로 묶고 메모리를 384MB, 512MB 로 제한한다.
# 사용: ./run_feed_bench.sh "110 1100 5500 22000"  (기사 수 목록)
set -e
cd "$(dirname "$0")/../.."
SIZES=${1:-"110 1100 5500 22000"}
SOURCE=inbody-signal-postgres-1
docker build -q -t inbody-signal-api:bench . > /dev/null
docker network create feedbench > /dev/null 2>&1 || true
docker rm -f feedbench-db feedbench-api > /dev/null 2>&1 || true
docker run -d --rm --name feedbench-db --network feedbench --cpus=1 --cpuset-cpus=0 --memory=512m \
    -e POSTGRES_USER=signal -e POSTGRES_PASSWORD=bench -e POSTGRES_DB=signal pgvector/pgvector:pg17 > /dev/null
until docker exec feedbench-db pg_isready -U signal -q; do sleep 1; done
sleep 2
docker exec $SOURCE pg_dump -U signal -Fc signal | docker exec -i feedbench-db pg_restore -U signal -d signal --no-owner
docker run -d --name feedbench-api --network feedbench --cpus=1 --cpuset-cpus=1 --memory=384m -p 127.0.0.1:18010:8000 \
    -v "$PWD/.env:/srv/.env:ro" -e DATABASE_URL=postgresql+psycopg://signal:bench@feedbench-db:5432/signal -e AWS_PROFILE= \
    inbody-signal-api:bench > /dev/null
until curl -s -o /dev/null http://127.0.0.1:18010/health; do sleep 1; done
sql() { docker exec -i feedbench-db psql -U signal -d signal -q -v ON_ERROR_STOP=1 "$@"; }
base=$(sql -tAc "select count(*) from signals")
copied=0
for size in $SIZES; do
    target=$(( (size + base - 1) / base - 1 ))
    if [ "$target" -gt "$copied" ]; then
        sql -v first=$((copied + 1)) -v last="$target" <<'SQL'
create temp table copies as
    select s.id as old_id, n, gen_random_uuid() as new_id
    from signals s cross join generate_series(:first, :last) n where s.article_url not like '%copy=%';
create index on copies (old_id, n);
insert into signals (id, article_url, title, publisher, published_at, body, submitted_by_id, analysis_status, created_at, updated_at, cluster_id)
    select c.new_id, s.article_url || '?copy=' || c.n, s.title, s.publisher, s.published_at, s.body, s.submitted_by_id, s.analysis_status, s.created_at, s.updated_at, md5(s.cluster_id::text || c.n)::uuid
    from copies c join signals s on s.id = c.old_id;
insert into signal_analyses (signal_id, org_name, organization_id, facility_type, topic_type, evidence_sentence, keywords, expected_open_text, expected_open_date, budget_stage, budget_amount_krw, dept_name, dept_evidence, created_at, updated_at)
    select c.new_id, a.org_name, a.organization_id, a.facility_type, a.topic_type, a.evidence_sentence, a.keywords, a.expected_open_text, a.expected_open_date, a.budget_stage, a.budget_amount_krw, a.dept_name, a.dept_evidence, a.created_at, a.updated_at
    from copies c join signal_analyses a on a.signal_id = c.old_id;
insert into signal_procurements (signal_id, status, first_notice_date, first_bid_notice_no, org_notice_count, created_at, updated_at)
    select c.new_id, p.status, p.first_notice_date, p.first_bid_notice_no, p.org_notice_count, p.created_at, p.updated_at
    from copies c join signal_procurements p on p.signal_id = c.old_id;
insert into signal_chunks (id, signal_id, slot, text, created_at, updated_at)
    select gen_random_uuid(), c.new_id, h.slot, h.text, h.created_at, h.updated_at
    from copies c join signal_chunks h on h.signal_id = c.old_id;
SQL
        copied=$target
        sql -c "vacuum analyze" > /dev/null
    fi
    poetry run python infra/loadtest/feed_bench.py http://127.0.0.1:18010 "${USERS:-100}" "${SECONDS_PER_RUN:-30}" "${THINK:-5}" 2> /dev/null \
        || { echo "기사 $size 건에서 웹서버가 응답을 멈춤. 메모리 초과로 종료: $(docker inspect feedbench-api --format '{{.State.OOMKilled}}')"; break; }
done
docker stats --no-stream --format '{{.Name}} 메모리 {{.MemUsage}}' feedbench-api feedbench-db
docker rm -f feedbench-db feedbench-api > /dev/null
