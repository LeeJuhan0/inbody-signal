# InBody Signal

공공 영업 담당자가 흩어진 영업 시그널(뉴스 기사)을 한곳에서 보고, 어느 것에 먼저 대응할지 정하도록 돕는 사내 서비스다.

기사를 수집해 나라장터 입찰공고와 대조하고, 지금 움직일 시점인지를 "지금 연락", "지켜보기", "보류" 세 단계로 나눈다. 단계는 발주 가능성이 아니라 시급함을 뜻하고 점수는 매기지 않는다. 대응 여부는 사람이 정한다.

## 구성

![시스템 아키텍처](docs/images/system-architecture.png)

| 그림 | 내용 |
|---|---|
| [클라우드 아키텍처](docs/images/cloud-architecture.png) | VPC, 서브넷, 보안그룹, EC2 와 람다의 배치 |
| [데이터 플로우](docs/images/data-flow.png) | 수집과 적재, 조달 대조와 피드, 영업 결과와 평가, 부하 테스트와 모니터링 |

## 폴더

```
app/         서비스 코드 (FastAPI). 도메인별 패키지와 core, clients
frontend/    화면 (Vite, React, TypeScript)
alembic/     스키마 마이그레이션
scripts/     명령줄 진입점 (cron 이 실행)
tests/       테스트. tests/app 아래에 대상과 같은 경로
infra/       배포와 운영 설정 (postgres, nginx, monitoring, loadtest)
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
| `DOCS_ENABLED` | `true` 면 스웨거(`/docs`, `/redoc`, `/openapi.json`)를 연다. 기본은 꺼짐. 운영에서는 넣지 않는다 |
| `ALLOWED_ORIGINS` | 쿠키를 쓰는 API(재발급, 로그아웃)를 부를 수 있는 화면 주소. 쉼표로 구분 |
| `TEST_DATABASE_URL` | 테스트용 데이터베이스 주소. 없으면 로컬 기본값을 쓴다 |
| `DATA_GO_KR_KEY` | 공공데이터포털 인증키(Decoding). 입찰공고 수집(`scripts/collect_bids.py`)이 쓴다 |
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | NAVER API HUB 뉴스 검색 키. 뉴스 수집(`scripts/collect_news.py`)이 쓴다 |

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
