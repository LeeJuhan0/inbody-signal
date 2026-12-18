# InBody Signal

공공 영업 담당자가 흩어진 영업 시그널(뉴스 기사)을 한곳에서 보고, 어느 것에 먼저 대응할지 정하도록 돕는 사내 서비스다.

기사를 수집해 나라장터 입찰공고와 대조하고, 지금 움직일 시점인지를 "지금 연락", "지켜보기", "보류" 세 단계로 나눈다. 단계는 발주 가능성이 아니라 시급함을 뜻하고 점수는 매기지 않는다. 대응 여부는 사람이 정한다.

만든 범위는 기사를 자동으로 모으고, 정리하고 요약하고, 비슷한 과거 사례를 찾아 주는 데까지다. 발주 가능성은 예측하지 않는다.

| 하는 일 | 내용 |
|---|---|
| 자동 수집 | 30분마다 뉴스 검색 API 로 기사를 찾고 새 주소만 분석한다. 담당자가 주소를 직접 넣을 수도 있다 |
| 정리와 요약 | 기사 한 건을 사업비, 예산 단계, 수요, 시기, 요약으로 나누고 근거 문장을 본문에서 그대로 가져온다 |
| 조달 대조 | 나라장터 입찰공고와 대조해 이미 발주된 건을 내린다 |
| 유사 사례 | 실제 결과가 확인된 과거 기사 79건 중 비슷한 것을 공고 번호, 공고일, 배정 예산, 낙찰 결과와 함께 보여 준다 |
| 영업 진행 | 담당 지정, 댓글, 단계별 진행, 결과 기록. 결과는 평가 자료로 돌아간다 |

## 구성

![시스템 아키텍처](docs/images/system-architecture.png)

| 그림 | 내용 |
|---|---|
퍼블릭 서브넷의 nginx 서버가 화면과 프록시를 맡고, 웹서버와 DB 는 프라이빗 서브넷의 앱 서버에 있다. 기사 적재는 서버 밖에서 돈다.

```
EventBridge(30분) -> 수집 람다 -> SQS -> 적재 람다(Bedrock 추출, 임베딩) -> nginx -> 앱 서버가 저장
```

| 정한 것 | 이유 |
|---|---|
| 적재를 큐와 람다로 | 서버 한 대(메모리 1GB)가 API 와 DB 를 같이 돌린다. 기사가 몰려도 큐가 동시 2건으로 속도를 맞추고 실패한 기사를 다시 준다 |
| 람다는 DB 에 직접 붙지 않음 | 저장은 nginx 를 거쳐 서버의 내부 API 가 한다. DB 포트를 어디에도 열지 않는다 |
| 요청 제한은 nginx 에서만 | 서버 코드에는 두지 않는다 |

| 더 볼 곳 | 내용 |
|---|---|
| [AWS 배포](infra/aws/README.md) | 리소스 목록, 만드는 순서, 배포, 적재가 도는지 보는 법 |
| [부하 실험](infra/loadtest/README.md) | 비동기 처리 실험, 피드 조회 실험(기사 수에 따른 한계) |
| [데이터 플로우](docs/images/data-flow.png) | 수집과 적재, 조달 대조와 피드, 영업 결과와 평가 |

## 폴더

```
app/         서비스 코드 (FastAPI). 도메인별 패키지와 core, clients
frontend/    화면 (Vite, React, TypeScript)
alembic/     스키마 마이그레이션
lambdas/     수집 람다와 적재 람다 (서버와 따로 배포)
scripts/     명령줄 진입점 (cron 이 실행)
tests/       테스트. tests/app 아래에 대상과 같은 경로
infra/       배포와 운영 설정 (aws, deploy, nginx, postgres, loadtest)
research/    서비스 전 가설 확인용 데이터와 스크립트
docs/        기획, 설계, 컨벤션 문서
.github/     CI 와 PR 틀
```

## 실행

파이썬 3.14, Poetry, Docker 가 필요하다.

```bash
poetry install
docker compose up -d                 # 로컬 PostgreSQL (pgvector), 5434 포트
poetry run alembic upgrade head
poetry run uvicorn app.main:app --reload
poetry run pytest
```

화면은 Node 가 필요하다. 개발 서버는 3000 포트에서 뜨고 `/api` 요청을 8000 포트의 API 서버로 넘긴다. `.env` 의 `ALLOWED_ORIGINS` 에 `http://localhost:3000` 이 있어야 로그인이 된다.

```bash
cd frontend
npm install
npm run dev      # http://localhost:3000
npm run build    # 타입 검사 후 dist/ 에 빌드
```

## 환경변수

값은 저장소에 두지 않는다. 운영에서는 AWS SSM Parameter Store 에 두고 서버의 시작 스크립트가 읽어 컨테이너에 넘긴다. 로컬에서는 저장소에 올리지 않는 `.env` 에 적는다.

| 이름 | 내용 |
|---|---|
| `DATABASE_URL` | PostgreSQL 주소. 로컬은 `docker-compose.yml` 의 계정과 5434 포트 |
| `DATABASE_POOL_SIZE` | DB 연결 풀 크기. 기본 5. 0 이면 풀을 쓰지 않는다(테스트) |
| `AWS_REGION` | Bedrock 리전. 기본 `ap-northeast-2` |
| `AWS_PROFILE` | 로컬에서 쓸 AWS 프로필 이름. 비우면 기본 자격 증명(서버의 역할)을 쓴다 |
| `BEDROCK_CLAUDE_MODEL` | 추출 모델 id. 기본 `global.anthropic.claude-sonnet-4-6` |
| `JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY`, `JWT_KEY_ID` | Access 토큰 서명용 RSA 키 쌍(PEM)과 키 식별자. 테스트는 실행할 때마다 새로 만든다 |
| `DOCS_ENABLED` | `true` 면 스웨거(`/docs`, `/openapi.json`)를 연다. 기본은 꺼짐. 운영에서는 넣지 않는다 |
| `ALLOWED_ORIGINS` | 쿠키를 쓰는 API(재발급, 로그아웃)를 부를 수 있는 화면 주소. 쉼표로 구분 |
| `TEST_DATABASE_URL` | 테스트용 데이터베이스 주소. 없으면 로컬 기본값을 쓴다 |
| `DATA_GO_KR_KEY` | 공공데이터포털 인증키(Decoding). 입찰공고 수집(`scripts/collect_bids.py`)이 쓴다 |
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | NAVER API HUB 뉴스 검색 키. 수집 람다(`lambdas/collect.py`)와 `scripts/collect_news.py` 가 쓴다 |
| `INTERNAL_TOKEN` | 람다가 내부 적재 API(`/api/internal`)를 부를 때 보내는 값. 비어 있으면 내부 API 는 모두 401 이다 |

## 문서

| 문서 | 내용 |
|---|---|
| [PRD](docs/PRD.md) | 문제, 사용자, 기능 요구사항, 열린 질문 |
| [API 명세](docs/API.md) | 요청과 응답, 단계 판정 규칙, 오류 코드 |
| [ERD](docs/ERD.dbml) | 테이블과 컬럼 (dbdiagram.io 형식) |
| [코드 아키텍처](docs/코드%20아키텍처.md) | 계층, 트랜잭션, 수집, 인프라, 모니터링 |
| [코드 컨벤션](docs/코드%20컨벤션.md) | 이름, 계층별 작성 규칙, 테스트 |
| [깃 컨벤션](docs/깃%20컨벤션.md) | 브랜치, 커밋, PR |

코드 컨벤션과 계층 규칙은 `tests/app/test_architecture.py` 가 검사한다. 어기면 CI 가 실패한다.
