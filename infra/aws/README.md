# AWS 배포 (시연 구성)

EC2 `t3.micro` 두 대와 람다 둘로 돈다. 모니터링(Prometheus, Grafana)은 올리지 않았다.

```
인터넷 -> nginx 서버(퍼블릭 서브넷, 고정 IP): 화면, /api 프록시, 요청 제한, 인증서, 프라이빗 서브넷의 NAT
            -> 앱 서버(프라이빗 서브넷, 공인 IP 없음): 웹서버, PostgreSQL, 예약 작업(통계, 평가, 입찰공고, 백업)
EventBridge(30분) -> 수집 람다 -> SQS -> 적재 람다(Bedrock) -> nginx 서버 -> 앱 서버가 저장
```

람다는 VPC 밖에 있고 DB 에 붙지 않는다. DB 포트는 어디에도 열지 않았고 VPC 엔드포인트도 없다.

## 한 번만: 리소스 만들기

EC2, IAM, ECR, S3, SSM 을 만들 수 있는 관리자 자격으로 저장소 루트에서 돌린다.

```bash
aws login --profile inbody-admin
AWS_PROFILE=inbody-admin infra/aws/up.sh
```

`up.sh` 는 기본 VPC 에 보안그룹과 EC2(지금의 nginx 서버), 고정 IP 를 만들고, ECR 저장소와 S3 버킷, EC2 역할을 만든다. 운영 DB 비밀번호와 JWT 키는 새로 만들어 SSM Parameter Store(`/inbody-signal/prod/`)에만 둔다. 네이버와 나라장터 키는 로컬 `.env` 에서 읽어 SSM 에 넣는다. 배포 전용 IAM 사용자(ECR 푸시, 이 EC2 에 SSM 명령 보내기만)를 만들어 그 키를 저장소 시크릿에 넣는다. 끝으로 로컬 DB 를 떠서 S3 에 올린다. 첫 배포가 빈 DB 를 보면 이 덤프를 복원해서 분석을 다시 돌리지 않는다.

프라이빗 서브넷, 앱 서버, 큐, 람다, EventBridge 규칙은 `infra/aws/pipeline.sh` 가 만든다(`up.sh` 다음에 한 번).

| 리소스 | 이름 |
|---|---|
| 프라이빗 서브넷과 라우팅 | `inbody-signal-private` (172.31.64.0/24, 기본 경로는 nginx 서버) |
| 앱 서버와 보안 그룹 | `inbody-signal-app` (8000 을 nginx 서버의 보안 그룹에만 연다) |
| 큐와 실패 보관 큐 | `inbody-signal-articles`, `inbody-signal-articles-dlq` (3회 실패하면 넘어간다) |
| 람다 | `inbody-signal-collect`, `inbody-signal-load` (역할 `inbody-signal-lambda`) |
| EventBridge 규칙 | `inbody-signal-collect` (30분) |

## 적재가 도는지 보기

```bash
aws logs tail /aws/lambda/inbody-signal-collect --since 1h     # 찾은 기사 수와 큐에 넣은 수
aws logs tail /aws/lambda/inbody-signal-load --since 1h        # 기사별 적재와 오류
aws sqs get-queue-attributes --queue-url <실패 보관 큐 주소> --attribute-names ApproximateNumberOfMessages
```

기사별 성공 시간과 실패 사유는 관리자 화면의 "기사 적재"에도 나온다.

## 배포

`main` 에 머지하면 `.github/workflows/cd.yml` 이 시크릿의 배포 전용 키로 이미지 셋(API, nginx 와 화면, 람다)을 ECR 에 올리고 SSM 으로 앱 서버, nginx 서버 순으로 `infra/deploy/deploy.sh` 를 돌린 뒤 람다 둘의 코드를 바꾼다. 서버는 `Role` 태그(`app`, `edge`)로 찾는다. 22번 포트는 열지 않는다.

| 파일 | 하는 일 |
|---|---|
| `infra/deploy/deploy.sh` | 역할(`app`, `edge`)에 따라 SSM 에서 값을 받아 컨테이너를 올리고 cron 을 설치한다. `app` 은 마이그레이션을, `edge` 는 NAT 와 인증서를 맡는다 |
| `infra/deploy/docker-compose.app.yml`, `docker-compose.edge.yml` | 앱 서버는 postgres 와 api, nginx 서버는 web(nginx) |
| `infra/deploy/crontab.app`, `crontab.edge` | 앱 서버: 통계 1시간, 평가 새벽 3시, 입찰공고 새벽 4시, 백업 새벽 4시 30분. nginx 서버: 인증서 30분 |
| `infra/deploy/nat.sh` | nginx 서버가 프라이빗 서브넷의 나가는 길을 겸하게 한다 |
| `lambdas/` | 수집 람다, 적재 람다와 그 이미지 |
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
