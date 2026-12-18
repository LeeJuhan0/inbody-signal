#!/bin/bash
# EC2 에서 root 로 돈다. CD 가 새 이미지에서 이 파일을 꺼내 실행한다: deploy.sh <이미지 저장소> <태그>
set -euo pipefail
IMAGE=$1
TAG=$2
SOURCE="docker run --rm $IMAGE:api-$TAG cat infra/deploy"
PARAMS=/inbody-signal/prod
export AWS_DEFAULT_REGION=ap-northeast-2

install -d -m 700 /opt/signal /opt/signal/certs /opt/signal/acme
cd /opt/signal
$SOURCE/docker-compose.yml > docker-compose.yml

# 비밀 값은 SSM Parameter Store 에서만 받는다. 앱은 로컬과 같은 .env 형식으로 읽는다.
aws ssm get-parameters-by-path --path $PARAMS --with-decryption --output json | python3 -c '
import json, sys
for p in json.load(sys.stdin)["Parameters"]:
    print(p["Name"].rsplit("/", 1)[1] + "=\"" + p["Value"] + "\"")
' > app.env
chmod 644 app.env
param() { aws ssm get-parameter --name $PARAMS/$1 --with-decryption --query Parameter.Value --output text; }
printf 'IMAGE=%s\nTAG=%s\nPOSTGRES_PASSWORD=%s\nBACKUP_BUCKET=%s\n' "$IMAGE" "$TAG" "$(param POSTGRES_PASSWORD)" "$(param BACKUP_BUCKET)" > .env
chmod 600 .env
. ./.env

# 초안: 도메인이 정해지기 전까지 자체 서명 인증서. 도메인이 생기면 certbot 인증서를 같은 자리에 둔다.
[ -f certs/fullchain.pem ] || openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=inbody-signal" \
    -keyout certs/privkey.pem -out certs/fullchain.pem
chmod 644 certs/*.pem

docker compose pull -q
docker compose up -d postgres
until docker compose exec -T postgres pg_isready -U signal -q; do sleep 1; done

# 빈 DB 면 로컬에서 올려 둔 덤프를 한 번 복원한다(분석을 다시 돌리지 않으려고).
if [ "$(docker compose exec -T postgres psql -U signal -d signal -tAc "select to_regclass('alembic_version') is null")" = t ] \
    && aws s3 cp "s3://$BACKUP_BUCKET/seed/signal.dump" /tmp/seed.dump; then
    docker compose exec -T postgres pg_restore -U signal -d signal --no-owner < /tmp/seed.dump
    rm /tmp/seed.dump
fi

docker compose run --rm -T api alembic upgrade head
docker compose up -d --remove-orphans
$SOURCE/crontab > /etc/cron.d/signal
$SOURCE/cert.sh > cert.sh
bash cert.sh < /dev/null || echo "인증서 발급 실패: 기존 인증서로 계속 뜬다"
docker image prune -af > /dev/null
