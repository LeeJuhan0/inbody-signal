# AWS 배포 (시연 구성)

EC2 `t3.micro` 한 대에 nginx, API, PostgreSQL, cron 을 둔다. 적재 람다, SQS, 프라이빗 서브넷, Bedrock 용 VPC 엔드포인트는 만들지 않는다(운영 규모에서 켠다).

## 한 번만: 시크릿 넣기

저장소 시크릿에 키를 넣는다. 값은 명령이 물어볼 때 입력한다(채팅, 커밋, 셸 기록에 남기지 않는다).

```bash
for name in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY NAVER_CLIENT_ID NAVER_CLIENT_SECRET DATA_GO_KR_KEY; do gh secret set $name; done
```

AWS 키는 EC2, IAM, ECR, S3, SSM 을 만들 수 있어야 한다. 로컬 Bedrock 용 키로는 권한이 없다.

## 한 번만: 리소스 만들기

```bash
gh workflow run infra
```

`infra/aws/up.sh` 가 기본 VPC 에 보안그룹과 EC2, 고정 IP 를 만들고, ECR 저장소와 S3 버킷, EC2 역할을 만든다. 운영 DB 비밀번호와 JWT 키는 새로 만들어 SSM Parameter Store(`/inbody-signal/prod/`)에만 둔다. 네이버와 나라장터 키는 시크릿에서 SSM 으로 옮긴다. 로컬의 Bedrock 용 사용자에게 버킷의 `seed/` 쓰기 권한을 준다.

## 한 번만: 로컬에 쌓은 기사 옮기기

첫 배포가 빈 DB 를 보면 이 덤프를 복원해서 분석을 다시 돌리지 않는다. 첫 `main` 머지 전에 올린다.

```bash
docker exec inbody-signal-postgres-1 pg_dump -U signal -Fc signal | AWS_PROFILE=inbody-signal aws s3 cp - s3://inbody-signal-<계정 번호>/seed/signal.dump
```

## 배포

`main` 에 머지하면 `.github/workflows/cd.yml` 이 같은 시크릿의 키로 이미지 둘(API, nginx 와 화면)을 ECR 에 올리고 SSM 으로 EC2 에서 `infra/deploy/deploy.sh` 를 돌린다. 22번 포트는 열지 않는다.

| 파일 | 하는 일 |
|---|---|
| `infra/deploy/deploy.sh` | SSM 에서 비밀 값을 받아 `.env` 를 쓰고, 마이그레이션 뒤 컨테이너를 올리고, cron 을 설치한다 |
| `infra/deploy/docker-compose.yml` | postgres, api, web(nginx) |
| `infra/deploy/crontab` | 뉴스 수집과 적재 30분, 통계 1시간, 평가 새벽 3시, 입찰공고 새벽 4시, 백업 새벽 4시 30분 |
| `infra/nginx/default.conf` | TLS, 화면, `/api` 프록시, 요청 제한 |

## 초안

- 도메인이 없어 자체 서명 인증서를 쓴다. 브라우저 경고가 뜬다.
- 80, 443 을 전체에 연다(`allowed_cidrs`). 회원가입이 열려 있으니 시연이 끝나면 대역을 좁힌다.
- Prometheus, Grafana 는 메모리 1GB 에 올리지 않았다.
