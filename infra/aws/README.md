# AWS 배포 (시연 구성)

EC2 `t3.micro` 한 대에 nginx, API, PostgreSQL, cron 을 둔다. 적재 람다, SQS, 프라이빗 서브넷, Bedrock 용 VPC 엔드포인트는 만들지 않는다(운영 규모에서 켠다).

## 한 번만: 리소스 만들기

EC2, IAM, ECR, S3, SSM 을 만들 수 있는 관리자 자격으로 저장소 루트에서 돌린다.

```bash
aws login --profile inbody-admin
AWS_PROFILE=inbody-admin infra/aws/up.sh
```

기본 VPC 에 보안그룹과 EC2, 고정 IP 를 만들고, ECR 저장소와 S3 버킷, EC2 역할을 만든다. 운영 DB 비밀번호와 JWT 키는 새로 만들어 SSM Parameter Store(`/inbody-signal/prod/`)에만 둔다. 네이버와 나라장터 키는 로컬 `.env` 에서 읽어 SSM 에 넣는다. 배포 전용 IAM 사용자(ECR 푸시, 이 EC2 에 SSM 명령 보내기만)를 만들어 그 키를 저장소 시크릿에 넣는다. 끝으로 로컬 DB 를 떠서 S3 에 올린다. 첫 배포가 빈 DB 를 보면 이 덤프를 복원해서 분석을 다시 돌리지 않는다.

## 배포

`main` 에 머지하면 `.github/workflows/cd.yml` 이 시크릿의 배포 전용 키로 이미지 둘(API, nginx 와 화면)을 ECR 에 올리고 SSM 으로 EC2 에서 `infra/deploy/deploy.sh` 를 돌린다. 22번 포트는 열지 않는다.

| 파일 | 하는 일 |
|---|---|
| `infra/deploy/deploy.sh` | SSM 에서 비밀 값을 받아 `.env` 를 쓰고, 마이그레이션 뒤 컨테이너를 올리고, cron 을 설치한다 |
| `infra/deploy/docker-compose.yml` | postgres, api, web(nginx) |
| `infra/deploy/crontab` | 뉴스 수집과 적재 30분, 통계 1시간, 평가 새벽 3시, 입찰공고 새벽 4시, 백업 새벽 4시 30분 |
| `infra/nginx/default.conf` | TLS, 화면, `/api` 프록시, 요청 제한 |

## 도메인과 인증서

도메인의 A 레코드를 서버 IP 로 건 뒤 SSM 에 두 값을 넣고 다시 배포한다. 배포가 Let's Encrypt 인증서를 받고(약관 동의 포함), 30분마다 발급과 갱신을 확인한다. `kro.kr` 은 모든 사용자가 주 50장 발급 한도를 같이 써서 한도에 걸리면 자체 서명 인증서로 뜨다가 풀리는 대로 바뀐다. 그동안은 `https://<서버 IP>` 로 연다(허용 출처에 IP 를 함께 넣어 둔다).

```bash
aws ssm put-parameter --overwrite --type SecureString --name /inbody-signal/prod/DOMAINS --value "inbodysignal.kro.kr admin.inbodysignal.kro.kr"
aws ssm put-parameter --overwrite --type SecureString --name /inbody-signal/prod/ALLOWED_ORIGINS --value "https://inbodysignal.kro.kr,https://admin.inbodysignal.kro.kr,https://<서버 IP>"
```

`admin.` 으로 시작하는 주소의 첫 화면은 관리자 화면으로 보낸다. 관리자 권한은 로그인한 계정의 역할로만 정해진다.

## 초안

- 80, 443 을 전체에 연다. 회원가입이 열려 있으니 시연이 끝나면 대역을 좁힌다.
- Prometheus, Grafana 는 메모리 1GB 에 올리지 않았다.
