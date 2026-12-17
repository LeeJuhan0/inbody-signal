# AWS 배포 (시연 구성)

EC2 `t3.micro` 한 대에 nginx, API, PostgreSQL, cron 을 둔다. 적재 람다, SQS, 프라이빗 서브넷, Bedrock 용 VPC 엔드포인트는 만들지 않는다(운영 규모에서 켠다).

## 한 번만: 리소스 만들기

EC2, IAM, ECR, S3, SSM 을 만들 수 있는 관리자 자격으로 돌린다. 로컬 Bedrock 용 키(`inbody-signal` 프로필)로는 권한이 없다.

```bash
cd infra/aws
set -a; source ../../.env; set +a
export TF_VAR_naver_client_id=$NAVER_CLIENT_ID TF_VAR_naver_client_secret=$NAVER_CLIENT_SECRET TF_VAR_data_go_kr_key=$DATA_GO_KR_KEY
export TF_VAR_github_repository=$(gh repo view --json nameWithOwner -q .nameWithOwner)
terraform init
terraform apply
for name in ECR_REPOSITORY_URL EC2_INSTANCE_ID AWS_DEPLOY_ROLE_ARN; do gh variable set $name --body "$(terraform output -raw $name)"; done
```

운영 DB 비밀번호와 JWT 키는 Terraform 이 새로 만들어 SSM Parameter Store(`/inbody-signal/prod/`)에만 둔다. 상태 파일에도 남으므로 `*.tfstate` 는 커밋하지 않는다(`.gitignore`).

## 한 번만: 로컬에 쌓은 기사 옮기기

분석을 다시 돌리지 않으려고 로컬 DB 를 통째로 떠서 올린다. 첫 배포가 빈 DB 를 보면 이 덤프를 복원한다.

```bash
docker exec inbody-signal-postgres-1 pg_dump -U signal -Fc signal | aws s3 cp - s3://$(terraform output -raw bucket)/seed/signal.dump
```

## 배포

`main` 에 머지하면 `.github/workflows/cd.yml` 이 이미지 둘(API, nginx 와 화면)을 ECR 에 올리고 SSM 으로 EC2 에서 `infra/deploy/deploy.sh` 를 돌린다. 22번 포트는 열지 않는다.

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
