#!/bin/bash
# EC2 에서 root 로 돈다. CD 가 새 이미지에서 이 파일을 꺼내 실행한다: deploy.sh <이미지 저장소> <태그> <app|edge>
# app 은 프라이빗 서브넷의 앱 서버(DB, 웹서버, 예약 작업), edge 는 퍼블릭 서브넷의 nginx 서버(화면, 프록시, NAT, 인증서).
set -euo pipefail
IMAGE=$1
TAG=$2
ROLE=$3
SOURCE="docker run --rm $IMAGE:api-$TAG cat infra/deploy"
PARAMS=/inbody-signal/prod
export AWS_DEFAULT_REGION=ap-northeast-2
param() { aws ssm get-parameter --name $PARAMS/$1 --with-decryption --query Parameter.Value --output text; }

install -d -m 700 /opt/signal
cd /opt/signal
$SOURCE/docker-compose.$ROLE.yml > docker-compose.yml

if [ "$ROLE" = app ]; then
    # 비밀 값은 SSM Parameter Store 에서만 받는다. 앱은 로컬과 같은 .env 형식으로 읽는다.
    aws ssm get-parameters-by-path --path $PARAMS --with-decryption --output json | python3 -c '
import json, sys
for p in json.load(sys.stdin)["Parameters"]:
    print(p["Name"].rsplit("/", 1)[1] + "=\"" + p["Value"] + "\"")
' > app.env
    chmod 644 app.env
    printf 'IMAGE=%s\nTAG=%s\nPOSTGRES_PASSWORD=%s\nBACKUP_BUCKET=%s\n' "$IMAGE" "$TAG" "$(param POSTGRES_PASSWORD)" "$(param BACKUP_BUCKET)" > .env
    chmod 600 .env
    . ./.env

    docker compose pull -q
    docker compose up -d postgres
    until docker compose exec -T postgres pg_isready -U signal -q; do sleep 1; done

    # 빈 DB 면 올려 둔 덤프를 한 번 복원한다(서버를 옮기거나 처음 띄울 때).
    if [ "$(docker compose exec -T postgres psql -U signal -d signal -tAc "select to_regclass('alembic_version') is null")" = t ] \
        && aws s3 cp "s3://$BACKUP_BUCKET/seed/signal.dump" /tmp/seed.dump; then
        docker compose exec -T postgres pg_restore -U signal -d signal --no-owner < /tmp/seed.dump
        rm /tmp/seed.dump
    fi

    docker compose run --rm -T api alembic upgrade head
    docker compose up -d --remove-orphans
    $SOURCE/crontab.app > /etc/cron.d/signal
fi

if [ "$ROLE" = edge ]; then
    install -d -m 700 certs acme
    printf 'IMAGE=%s\nTAG=%s\nAPP_HOST=%s\n' "$IMAGE" "$TAG" "$(param APP_HOST)" > .env
    chmod 600 .env
    $SOURCE/nat.sh | bash -s "$(param PRIVATE_CIDR)"

    # 정식 인증서를 받기 전까지 자체 서명 인증서. 적재 람다가 이 인증서를 믿도록 주소를 넣어 만든다(infra/aws/README.md).
    [ -f certs/fullchain.pem ] || openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=inbody-signal" \
        -addext "subjectAltName=$(param DOMAINS | sed 's/[^ ]*/DNS:&/g; s/ /,/g')" \
        -keyout certs/privkey.pem -out certs/fullchain.pem
    chmod 644 certs/*.pem

    docker compose pull -q
    docker compose up -d --remove-orphans
    $SOURCE/crontab.edge > /etc/cron.d/signal
    $SOURCE/cert.sh > cert.sh
    bash cert.sh < /dev/null || echo "인증서 발급 실패: 기존 인증서로 계속 뜬다"
fi

docker image prune -af > /dev/null
