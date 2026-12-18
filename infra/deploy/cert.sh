#!/bin/bash
# SSM 의 DOMAINS(공백으로 구분)에 적힌 주소로 Let's Encrypt 인증서를 받거나 갱신해 nginx 에 건다. 값이 없으면 자체 서명 그대로 둔다.
set -euo pipefail
cd /opt/signal
DOMAINS=$(aws ssm get-parameter --region ap-northeast-2 --name /inbody-signal/prod/DOMAINS --with-decryption --query Parameter.Value --output text 2> /dev/null || true)
[ -n "$DOMAINS" ] || exit 0
install -d acme letsencrypt
docker run --rm -v /opt/signal/letsencrypt:/etc/letsencrypt -v /opt/signal/acme:/var/www/acme certbot/certbot certonly \
    --webroot -w /var/www/acme --agree-tos --register-unsafely-without-email -n --keep-until-expiring --expand \
    --cert-name signal $(printf -- '-d %s ' $DOMAINS)
cp -L letsencrypt/live/signal/fullchain.pem letsencrypt/live/signal/privkey.pem certs/
chmod 644 certs/*.pem
docker compose exec -T web nginx -s reload < /dev/null
