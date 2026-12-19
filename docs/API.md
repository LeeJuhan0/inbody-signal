# InBody Signal API 명세서

`초안` = PRD에 없어 이 문서가 새로 정한 것. 모두 8절 협의 포인트에 올렸다. `확정(2026-12-16)` = 사용자가 그날 확정한 것.

## 1. 문서 정보

| 항목 | 내용 |
|---|---|
| 프로젝트명 | InBody Signal (인바디 영업 시그널) |
| 문서 범위 | 웹 클라이언트 → 서버 API: 인증·피드·기사·댓글·영업 건·사례·문의·프로필·관리자 대시보드. 사내 ERP가 호출할 내부 API(`/internal`)는 자리만 예약했다(4.24) |
| API 버전 | 버전 없음 — 사내 전용 API라 경로에 버전을 두지 않는다. 호환이 깨지는 변경은 프런트와 같은 배포에서 함께 바꾼다 (확정 2026-12-16) |
| Base URL | `/api` (호스트 미정 `초안`. 영업 담당자용과 관리자용 도메인이 따로다, 관리자 API 공통 1번) |
| 호출 주체 | 웹 클라이언트 |
| 인증 방식 | 아이디·비밀번호 로그인 후 JWT — 확정(2026-12-16). 구글 로그인은 쓰지 않는다. 서명용 개인키와 검증용 공개키는 모두 AWS SSM Parameter Store에 둔다. Access 토큰은 `Authorization: Bearer` 헤더, Refresh 토큰은 HttpOnly 쿠키 `초안`. 사용자와 로그인 수단을 분리한다(2.3절) |
| Content-Type | `application/json` |
| 문서 상태 | 초안 2026-12-16 — 일부 항목 확정(2026-12-16, 9절). 기술 스택·남은 열린 질문 확정 전 |
| 참조 문서 | `docs/PRD.md` |
| 최종 수정일 | 2026-12-16 |
| 작성자 | 이주한 |

## 2. 공통 규칙

### 2.1 요청 헤더

```
Authorization: Bearer {accessToken}
Content-Type: application/json
```

대상 사용자는 Access 토큰의 `sub`(내부 userId)로 식별한다. 클라가 userId를 파라미터로 보내는 쓰기 API는 없다(사칭 방지).

`/auth/*`를 뺀 모든 API는 Access 토큰이 필요하다. 토큰이 없거나 서명이 맞지 않으면 401 `UNAUTHORIZED`, 만료됐으면 401 `TOKEN_EXPIRED`를 돌려준다(4절 각 API의 오류 표에서는 생략). `TOKEN_EXPIRED`를 받은 클라는 4.23으로 Access를 다시 받아 같은 요청을 한 번 더 보낸다.

`/auth/*` 가운데 재발급(4.23)과 로그아웃(4.3)은 헤더가 아니라 Refresh 쿠키로 사용자를 식별한다. 쿠키를 쓰는 이 두 API는 SameSite=Strict 쿠키와 `Origin` 헤더 검사로 사이트 간 요청을 막는다 `초안`. 나머지 API는 Access를 헤더로 보내므로 CSRF 토큰을 두지 않는다.

허용에서 빠진 계정은 로그인(4.1)과 재발급(4.23)에서 걸러 403 `ACCOUNT_NOT_ALLOWED`를 돌려준다.

### 2.2 규칙

| 항목 | 규칙 |
|---|---|
| 목록 응답 | `data.items` + 오프셋 페이지네이션 — 확정(2026-12-16). 요청 `page`(정수, 1부터, 기본 1)·`size`(정수, 기본 20, 1~100), 응답 `data.page` 객체 `{page, size, totalItems, totalPages}`. 범위를 벗어난 `page`는 오류가 아니라 빈 `items`(200)이고, `page`·`size` 값이 범위 밖이면 400 `INVALID_REQUEST` |
| 목록 주의 | 오프셋 방식은 조회 도중 새 기사가 끼어들면 다음 페이지에서 항목이 겹치거나 빠질 수 있다. 피드는 화면에 '새 기사 N건' 버튼을 두고 사용자가 누를 때 1페이지부터 다시 읽는다. 정렬이 안정적이도록 모든 목록은 마지막 정렬 키로 id를 쓴다 |
| 정렬 | 피드는 단계 → 예상 개소일 가까운 순(없으면 뒤) → 발행일 최신순 → id. 서버 고정, 클라가 바꿀 수 없다 |
| 시간 표기 | ISO 8601 UTC(`2026-07-06T01:12:00Z`). 날짜만 있는 값은 `YYYY-MM-DD` |
| 식별자 | 시간순 UUID(v7) 문자열 — 확정(2026-12-16). 예: `019b2a4e-7c31-7d5a-9f3e-2b6c8d1e4f70`. 이 문서의 예시는 읽기 쉽게 `"214"` 같은 짧은 값으로 적었다. 형식이 UUID가 아닌 id가 경로에 오면 400 `INVALID_REQUEST`. 공고번호만 자연키다 |
| enum | 5절이 정본 |
| null 규칙 | 기사에 없는 청크는 키를 유지하고 값 null(화면은 "기사에 없음"). 지어낸 값을 넣지 않는다 |
| 개인정보 | 상대 담당자 연락처는 권한(해당 건 담당자·운영자)이 없으면 필드 자체를 null로 내리고 `contactVisible:false` |
| 응답 지연 | 기사 분석은 비동기: 접수(202) 후 상태 조회 |
| 레이트리밋 | 사용자별 분당 상한 `초안`: 기사 넣기 5건, 댓글 20개, 문의 3건. 그 사용자가 지난 60초에 저장한 행 수로 센다(따로 저장소를 두지 않는다). 초과 시 429 `RATE_LIMITED` + `Retry-After: 60` 헤더. 이와 별개로 nginx 가 기사 넣기(`POST /signals`)를 IP 기준과 `Authorization` 헤더 기준 각각 분당 5회로 제한한다 — 확정(2026-12-18). Bedrock 비용 때문이다. 요청 제한을 더 넣을 때는 서버 코드가 아니라 nginx 에 둔다 |
| traceId | 모든 응답 본문 최상위. 204는 `X-Trace-Id` 헤더 |

### 2.3 사용자·로그인 수단·토큰

사내 ERP 연동에 대비한 구조다. 1~5는 확정(2026-12-16), 6~10은 `초안`(협의 포인트 ①).

1. 사용자(`users`)와 로그인 수단(`user_identities`: provider, subject)을 분리한다. 지금 provider는 `password`(아이디·비밀번호) 하나이고, 나중에 `erp`가 같은 사용자에 추가로 연결된다. 일반 계정은 회원가입(4.2)으로 만들고 관리자 계정은 운영자가 스크립트로 만든다 — 변경(2026-12-18, 이전: 회원가입 화면 없음). 비밀번호는 argon2id 해시로만 저장한다 — 확정(2026-12-16).
2. 담당·댓글·영업 건 등 모든 기록과 이 문서의 `userId`는 내부 사용자 id다. 로그인 아이디를 사용자 키로 쓰지 않는다.
3. `users`에 사번(`employeeNo`)과 부서(`department`) 칸을 두되 ERP 연동 전에는 null이다.
4. 접근 허용 판정은 서버의 한 곳(단일 함수·모듈)에서 한다. 지금은 사용자의 사용 여부(`users.is_active`)를 보고, ERP 연동 뒤에는 그 자리에서 ERP 내부 API로 재직 여부·부서를 조회한다. 판정은 로그인(4.1)과 재발급(4.23) 때 부른다.
5. 로그인 상태는 JWT다. 서명용 개인키와 검증용 공개키를 모두 AWS SSM Parameter Store에 둔다.
6. 알고리즘은 RS256(비대칭), 헤더에 `kid`. 이유: 공개키만 받은 다른 내부 시스템(ERP 등)이 토큰을 직접 검증할 수 있다.
7. SSM 경로는 `/inbody-signal/{env}/jwt/private-key`(SecureString, 서버만 읽기 권한)와 `/inbody-signal/{env}/jwt/public-key`(String)다. 서버의 시작 스크립트가 SSM에서 읽어 환경변수(`JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY`, `JWT_KEY_ID`)로 넘기고, 앱은 환경변수만 읽는다. 키를 바꾸면 서버를 다시 띄운다. 키 값은 저장소·로그·문서에 적지 않는다. 이유: 개인키를 읽는 주체를 서버 하나로 좁히고, 앱 코드가 SSM을 몰라도 된다.
8. Access는 15분, Refresh는 14일이다. Access는 `Authorization: Bearer {accessToken}` 헤더로 보내고 브라우저 메모리에만 둔다(localStorage 금지). Refresh는 HttpOnly·Secure·SameSite=Strict 쿠키(경로 `/api/auth`)로 두고, 재발급 때마다 교체하며 서버 DB에는 해시로 저장한다. 이유: Access가 새어도 15분 안에 못 쓰게 되고, Refresh는 스크립트가 읽지 못하며 훔친 토큰의 재사용을 감지할 수 있다.
9. claims는 `sub`(내부 userId), `iat`, `exp`, `jti`이고 `kid`는 헤더에 둔다. 사번·부서·이메일은 토큰에 넣지 않는다. 이유: 개인정보이고 ERP 연동 뒤 값이 바뀐다.
10. 즉시 차단은 Refresh를 DB에서 폐기하는 것으로 한다(Access는 15분 안에 만료). ERP에서 재직 종료가 오면 그 사용자의 Refresh를 모두 폐기한다(4.24). 이유: 요청마다 서버 상태를 조회하지 않고도 15분 안에 접근이 끊긴다.
11. 사용자 `role`은 `member` \| `admin`이다. 관리자 API(`/admin/*`)는 `admin`만 부른다. 관리자 지정은 지금은 설정값 또는 DB 직접 수정으로 하고 `초안`, ERP 연동 뒤에는 ERP 권한을 따른다. 이 문서에서 "운영자"라고 적은 권한은 `role=admin`을 뜻한다 — 확정(2026-12-16, 협의 포인트 ㉕).

### 2.4 동시 수정 (낙관 락)

영업 건 수정(4.18), 결과 기록(4.19), 문의 처리(4.30)는 화면에서 읽은 뒤 저장까지 시간이 걸리는 요청이라 낙관 락을 쓴다 — 확정(2026-12-17).

1. 응답의 `version`(1부터 시작하는 정수)을 화면이 들고 있다가 수정 요청 본문에 그대로 실어 보낸다. 필수다.
2. 서버의 현재 값과 같으면 반영하고 `version`을 1 올린다. 다르면 아무것도 바꾸지 않고 409 `VERSION_CONFLICT`, `details.currentVersion`에 현재 값을 준다.
3. 화면은 409를 받으면 새로 불러와 달라진 내용을 보여 주고 다시 저장하게 한다. 자동으로 다시 보내지 않는다.
4. 담당 지정(4.11)과 토큰 재발급(4.23)처럼 읽고 바로 쓰는 요청은 `version` 없이 DB 행 잠금으로 순서를 세운다. 먼저 온 하나만 성공한다.

## 3. 공통 응답 형식

성공은 최상위 `traceId` + `data`, 실패는 `traceId` + `error{code, message, details}`.

### 3.1 목록 성공 응답

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "items": [],
    "page": { "page": 1, "size": 20, "totalItems": 37, "totalPages": 2 }
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| items | array | N | 이번 페이지의 항목. 범위를 벗어난 `page`면 빈 배열 |
| page.page | number | N | 현재 페이지(1부터) |
| page.size | number | N | 페이지 크기 |
| page.totalItems | number | N | 필터를 적용한 전체 항목 수 |
| page.totalPages | number | N | 전체 페이지 수. 항목이 없으면 0 |

목록을 돌려주는 API(4.5, 4.12, 4.16, 4.20, 4.27, 4.28, 4.32)는 모두 이 `page` 객체를 쓴다. 각 절의 필드 표에서는 `page`를 한 줄로 적는다.

### 3.2 오류 응답

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "error": {
    "code": "INVALID_REQUEST",
    "message": "주소 형식이 아닙니다.",
    "details": { "field": "url" }
  }
}
```

`details`는 없으면 null. `message`는 화면에 그대로 보여 줄 수 있는 한국어 문장이다.

## 4. API 상세 명세

JSON 예시의 피드·카드 값은 2026-07-06 조회 시점을 가정했다(정읍시 공고가 올라오기 전).

### 4.1 로그인 — `POST /auth/login`

권한: 누구나. 아이디와 비밀번호로 로그인한다. 관련 기능: SIG-01, SIG-02.

**요청 본문**

```json
{ "loginId": "hong", "password": "<비밀번호>" }
```

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| loginId | string | Y | 로그인 아이디. 1~50자 |
| password | string | Y | 비밀번호. 8~128자 |

**비즈니스 규칙**

1. 로그인 수단(`user_identities`, provider `password`)을 아이디로 찾아 비밀번호 해시(argon2id)와 대조한다.
2. 맞으면 접근 허용 판정(2.3절)을 하고, 통과하면 Refresh 쿠키를 심고 Access를 본문으로 내린다. 응답 모양은 재발급(4.23)과 같다.
3. 아이디가 없을 때와 비밀번호가 틀릴 때의 응답은 같다(어느 쪽인지 알리지 않는다).
4. 반복 시도는 nginx가 IP당 분당 10회로 제한한다 `초안`. 넘으면 429.
5. 비밀번호는 로그와 오류 응답에 남기지 않는다.
6. 관리자 계정 생성과 비밀번호 초기화는 운영자가 스크립트로 한다. 비밀번호 변경 API는 지금 만들지 않는다 `초안`.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": { "accessToken": "<JWT>", "expiresIn": 900 }
}
```

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | 필수 값 누락, 길이 오류 |
| 401 | `INVALID_CREDENTIALS` | 아이디가 없거나 비밀번호가 틀림 |
| 403 | `ACCOUNT_NOT_ALLOWED` | 사용이 중지된 계정 |

### 4.2 회원가입 — `POST /auth/signup`

권한: 누구나. 아이디, 이름, 비밀번호로 일반 계정을 만든다. 관련 기능: SIG-01.

**요청 본문**

```json
{ "loginId": "hong", "name": "홍길동", "password": "<비밀번호>" }
```

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| loginId | string | Y | 로그인 아이디. 1~50자 |
| name | string | Y | 이름. 1~50자 |
| password | string | Y | 비밀번호. 8~128자 |

**비즈니스 규칙**

1. 역할은 항상 `member`다. 관리자 계정은 운영자가 스크립트로만 만든다.
2. 가입에 승인 절차나 사내 확인은 없다 `초안`. 주소를 아는 사람은 누구나 가입할 수 있으므로 배포 전에 제한 방법을 정한다(8절 ②).
3. 가입만으로 로그인되지는 않는다. 화면이 이어서 로그인(4.1)을 부른다.
4. 반복 시도는 로그인과 같이 nginx가 IP당 분당 10회로 제한한다 `초안`.

**응답** 201

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": { "userId": "01a28364-f287-7354-a2d1-7030e907a05b" }
}
```

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | 필수 값 누락, 길이 오류 |
| 409 | `LOGIN_ID_TAKEN` | 이미 쓰는 아이디 |

구글 로그인 콜백이 있던 자리다. 구글 로그인을 쓰지 않기로 해서 지웠다(2026-12-16). 번호는 다른 절의 참조를 지키려고 비워 둔다.

### 4.3 로그아웃 — `POST /auth/logout`

권한: 로그인 사용자(Refresh 쿠키로 식별). 서버 DB의 Refresh를 폐기하고 쿠키를 지운다. 응답 204(본문 없음). 쿠키가 없거나 이미 폐기된 토큰이어도 204다. 클라는 메모리의 Access를 버린다. 이후에는 재발급이 되지 않아 다시 로그인해야 한다. 관련 기능: SIG-01.

### 4.4 내 정보 — `GET /me`

권한: 로그인 사용자. 화면 진입 시 로그인 확인용. 관련 기능: SIG-01, SIG-02.

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "userId": "7",
    "name": "홍길동",
    "email": null,
    "role": "member",
    "employeeNo": null,
    "department": null,
    "identities": [
      { "provider": "password" }
    ]
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| userId | string | N | 내부 사용자 id. 로그인 아이디가 아니다 |
| name | string | N | 이름 |
| email | string | Y | 이메일. 로그인 수단에 이메일이 있을 때만 나온다. 아이디·비밀번호 계정은 null이고 ERP 연동 뒤에 채워진다 |
| role | string | N | `member` \| `admin`(5절). `admin`이면 화면이 관리자 대시보드 메뉴를 보인다 |
| employeeNo | string | Y | 사번. ERP 연동 전에는 null |
| department | string | Y | 부서. ERP 연동 전에는 null |
| identities[].provider | string | N | 이 사용자에 연결된 로그인 수단(5절). 지금은 `password` 하나 |

오류: 401 `UNAUTHORIZED`, 401 `TOKEN_EXPIRED`.

### 4.5 피드 목록 — `GET /signals`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/signals` |
| 권한 | 로그인 사용자 모두 |
| 설명 | 단계(탭)별 기사 카드 목록과 탭별 건수 |
| 관련 기능 | SIG-04, SIG-05, SIG-31, SIG-08, SIG-09, SIG-29, SIG-30 |

**요청**

| 이름 | 위치 | 필수 | 기본 | 설명 |
|---|---|---|---|---|
| tier | query | N | `now` | `now` \| `watch` \| `lowered` |
| facilityType | query | N | 전체 | 시설 유형(5절). 하나만 |
| saved | query | N | `false` | `true`면 내가 저장한 카드만 `초안` (후순위 — Could) |
| page | query | N | 1 | 1부터 |
| size | query | N | 20 | 1~100 |

**비즈니스 규칙**

1. 기사는 한 탭에만 들어간다. 판정 규칙은 5.1절.
2. 내려간 기사도 숨기지 않는다. `loweredReason`을 함께 내린다. 조달 근거는 4.39의 조달 대조 조회가 준다.
3. `counts`는 `facilityType`·`saved` 필터를 적용한 뒤의 탭별 건수다 `초안`.
4. 같은 사건을 다룬 기사는 한 묶음이고 묶음마다 카드 한 장만 내린다. 건수도 묶음 수로 센다. 묶음의 나머지 기사는 `duplicates`에 최근 발행 순으로 싣고, 화면은 4.6을 불러 카드에서 넘겨 본다.
5. 묶음의 카드로 내리는 기사는 이 순서로 고른다 `초안`: 담당자가 지정된 기사, 그다음 단계가 높은 기사(`now` > `watch` > `lowered`), 그다음 피드 정렬 순서. 묶음은 그 기사의 탭에만 나온다.
6. 묶음은 분석이 끝날 때 자동으로 만든다. 새 기사와 발행일이 앞뒤 30일 안인 분석 끝난 기사 가운데 유사도가 가장 높은 기사의 유사도가 0.6 이상이면 그 기사의 묶음에 넣는다 `초안`. 유사도는 참고 사례(4.6)와 같은 청크 임베딩으로 재되, 칸별 최대 코사인을 칸 수로 평균 내고 양방향 가운데 큰 값을 쓴다. 청크 칸이 2개뿐인 기사는 참고 사례 식(칸마다 0.2를 곱한 합)으로 최대 0.4밖에 나오지 않기 때문이다. 기준 0.6은 수집 기사 69건에서 잰 값이다(같은 사건 쌍이 모두 0.6 이상, 다른 사건 쌍의 최고가 0.58). 자동 묶음이 틀리면 사람이 4.34·4.35로 고친다.
5. 유사도·확률·점수 필드는 없다.
8. 예산·기관·수요·시기 한 줄 문구(`bant`)는 서버가 만들지 않는다 — 확정(2026-12-17). 값(`budgetStage`, `budgetAmountKrw`, `orgName`, `facilityType`, `expectedOpenText`)만 내리고 화면이 라벨을 붙인다. 값은 분석할 때마다 `signal_analysis_histories`에 한 행씩 쌓여, 화면에 보인 값을 나중에 추적할 수 있다.
9. 카드에 붙는 다른 도메인의 값(댓글 수, 청크 문장, 금액 범위, 담당자, 조달 대조, 담당 부서)은 피드가 내리지 않는다 — 확정(2026-12-18). 화면이 4.39의 묶음 조회를 기사 id로 불러 합친다. 피드는 판정, 정렬, 묶음, 건수처럼 전체 기사를 놓고 정하는 값만 맡는다. 부서를 찾는 데 쓰는 `organizationId`와 기사에 적힌 부서(`articleDepartment`)는 기사 분석 값이라 카드에 싣는다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "counts": { "now": 4, "watch": 9, "lowered": 31 },
    "items": [
      {
        "id": "214",
        "title": "이학수 정읍시장, ‘치유의 숲’ 조성 “진입 도로 개선 방안 적극 검토하라” 주문",
        "publisher": "뉴스티앤티",
        "publishedAt": "2026-07-05",
        "orgName": "전북특별자치도 정읍시",
        "facilityType": "healingForest",
        "topicType": "planning",
        "tier": "now",
        "tierReason": "개소 예정 2026-08-31(56일 남음), 담당자 없음",
        "loweredReason": null,
        "expectedOpenDate": "2026-08-31",
        "daysUntilOpen": 56,
        "expectedOpenText": "오는 8월 준공",
        "budgetStage": 1,
        "budgetAmountKrw": null,
        "organizationId": "01a28364-70df-715f-90a3-016bcb0102c8",
        "articleDepartment": null,
        "myMarks": { "liked": false, "saved": true },
        "partialErrors": [],
        "articleUrl": "https://www.newstnt.com/news/articleView.html?idxno=709024",
        "duplicates": [
          { "signalId": "306", "title": "정읍 치유의 숲 8월 준공", "publisher": "예시일보", "publishedAt": "2026-04-13" }
        ]
      }
    ],
    "page": { "page": 1, "size": 20, "totalItems": 4, "totalPages": 1 }
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| counts.now / counts.watch / counts.lowered | number | N | 탭별 건수 |
| items[].id | string | N | 기사(시그널) id |
| items[].title | string | N | 기사 제목 |
| items[].publisher | string | Y | 매체 |
| items[].publishedAt | string | N | 발행일 `YYYY-MM-DD` |
| items[].orgName | string | N | 수요 기관 |
| items[].facilityType | string | Y | 시설 유형(5절) |
| items[].topicType | string | N | 주제 유형(5절) |
| items[].tier | string | N | `now` \| `watch` \| `lowered` |
| items[].tierReason | string | N | 단계의 이유 한 줄(5.1절 문구) |
| items[].loweredReason | string | Y | `tier=lowered`일 때만 값. `irrelevant` \| `alreadyOrdered` \| `postOpening` \| `held`(담당자 보류, 4.36) |
| items[].expectedOpenDate | string | Y | 예상 개소일. 기사에 시기가 없으면 null |
| items[].daysUntilOpen | number | Y | 오늘부터 예상 개소일까지 남은 날. 지났으면 음수이고 그 기사는 `watch`에 "개소일 지남"으로 둔다(5.1절) |
| items[].expectedOpenText | string | Y | 개소 시기의 원문 표현("오는 8월 준공") |
| items[].budgetStage | number | Y | 예산 단계 0~3. 기사에서 읽지 못하면 null |
| items[].budgetAmountKrw | number | Y | 기사에 적힌 사업비(원). 없으면 null |
| items[].organizationId | string | Y | 수요 기관 id. 기관을 찾지 못했으면 null. 4.39의 담당 부서 조회에 쓴다 |
| items[].articleDepartment | object | Y | 기사 문장에서 읽은 담당 부서 `{name, evidence}`. 기사에 없으면 null. 추측한 이름을 넣지 않는다 |
| items[].myMarks.liked / saved | boolean | N | 내 관심·저장 표시. 본인에게만 보인다 `초안` (후순위 — Could) |
| items[].partialErrors | string[] | N | 불러오지 못한 부분의 필드 이름. 정상이면 빈 배열 `초안` |
| items[].articleUrl | string | N | 원문 주소 |
| items[].overridden | boolean | N | 담당자가 단계를 직접 정했으면 true(4.36, 4.37) |
| items[].duplicates[] | object[] | N | 같은 묶음의 다른 기사 `{signalId, title, publisher, publishedAt}`. 최근 발행 순. 없으면 빈 배열 |
| page.page / size / totalItems / totalPages | number | N | 페이지 정보(3.1절). `totalItems`는 요청한 `tier` 탭의 건수 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | `tier`·`facilityType`·`page`·`size` 값이 잘못됨 |

### 4.6 카드 상세(펼침) — `GET /signals/{signalId}`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/signals/{signalId}` |
| 권한 | 로그인 사용자 모두 |
| 설명 | 카드 1건 + 근거 문장·키워드. 유심히 볼 부분과 유사 사례는 4.39 |
| 관련 기능 | SIG-06, SIG-12, SIG-27, SIG-05(금액대 다시 시도) |

**비즈니스 규칙**

1. 4.5의 카드 필드를 모두 포함하고 아래 2개 필드를 더한다. 묶음의 다른 기사를 넘겨 볼 때 화면이 이 API를 부른다.
4. 분석 중인 기사(4.8의 `analyzing`)는 404로 본다. 분석에 실패한 기사도 같다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "id": "214",
    "title": "이학수 정읍시장, ‘치유의 숲’ 조성 “진입 도로 개선 방안 적극 검토하라” 주문",
    "publisher": "뉴스티앤티",
    "publishedAt": "2026-07-05",
    "orgName": "전북특별자치도 정읍시",
    "facilityType": "healingForest",
    "topicType": "planning",
    "tier": "now",
    "tierReason": "개소 예정 2026-08-31(56일 남음), 담당자 없음",
    "loweredReason": null,
    "expectedOpenDate": "2026-08-31",
    "daysUntilOpen": 56,
    "expectedOpenText": "오는 8월 준공",
    "budgetStage": 1,
    "budgetAmountKrw": null,
    "organizationId": "01a28364-70df-715f-90a3-016bcb0102c8",
    "articleDepartment": null,
    "myMarks": { "liked": false, "saved": true },
    "partialErrors": [],
    "articleUrl": "https://www.newstnt.com/news/articleView.html?idxno=709024",
    "evidenceSentence": "오는 8월 준공을 앞둔 이곳은 치유센터와 숲길, 명상 쉼터 등을 갖춘 산림 휴양 시설이다.",
    "keywords": ["정읍 치유의 숲", "시기동 아양산", "8월 준공", "치유센터"]
  }
}
```

4.5 카드와 같은 필드는 생략하고 더해진 것만 적는다.

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| evidenceSentence | string | N | 판단 근거가 된 원문 문장 |
| keywords | string[] | N | 키워드 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `SIGNAL_NOT_FOUND` | 없는 기사, 또는 아직 분석 중 |

### 4.7 기사 넣기 — `POST /signals`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | POST |
| URL | `/api/signals` |
| 권한 | 로그인 사용자 모두 |
| 설명 | 기사 주소를 받아 분석을 접수한다. 본문을 못 가져오면 제목·본문을 직접 받는다 |
| 관련 기능 | SIG-11, SIG-13 |

**요청**

```json
{
  "url": "https://www.newstnt.com/news/articleView.html?idxno=709024",
  "title": null,
  "body": null
}
```

| 이름 | 타입 | 필수 | 제약 | 설명 |
|---|---|---|---|---|
| url | string | Y | http(s) 주소, 1,000자 이하 | 기사 주소. 중복 판정 기준 |
| title | string | N | 1~300자. `body`와 함께만 | 직접 입력 제목 |
| body | string | N | 1~50,000자 `초안`. `title`과 함께만 | 직접 입력 본문. 있으면 서버가 주소를 수집하지 않는다 |

**비즈니스 규칙**

1. 이미 등록된 주소면 새 기사를 만들지 않고 409 + `details.signalId`(기존 카드).
2. 본문 수집은 접수 시점에 동기로 시도한다 `초안`. 실패하면 422 `ARTICLE_FETCH_FAILED` → 화면이 제목·본문 입력칸을 연다. 10초 안에 응답이 없거나, 2MB 를 넘거나, 읽은 본문이 200자보다 짧으면 실패로 본다. 서버는 공인 IP 로 풀리는 http(s) 주소에만 연결한다(내부 주소, 리다이렉트 4번째부터는 실패). 수집은 DB 를 읽기 전에 하므로 이미 등록된 주소도 수집을 한 번 거친 뒤 409 가 된다.
3. 접수되면 응답을 보낸 뒤 서버가 5청크·주제 유형 추출, 임베딩, 참고 사례 3건 계산을 돌린다(4.8로 상태 조회). 추출 모델은 Bedrock 의 Claude Sonnet 4.6 이다 — 확정(2026-12-17). 문장 칸은 본문에 그대로 있는 문장만 남기고(공백과 따옴표 모양 차이는 허용) 없으면 비운다. 분석을 저장하는 같은 트랜잭션에서 수집해 둔 공고와 조달 대조를 한다.
4. 분석이 끝난 기사는 피드에 바로 올라간다.
5. 분석이 `failed`로 끝난 기사의 주소는 중복으로 보지 않는다. 다시 보내면 같은 `signalId`로 재분석한다 `초안`. `analyzing`인 채 5분이 넘은 기사도 멈춘 것으로 보고 같은 방식으로 다시 받는다(4.8은 이 기사를 `failed`로 내린다) `초안`.
7. 발행일은 기사 페이지의 `article:published_time` 값을 쓴다. 없거나 직접 입력이면 모델이 본문에서 읽은 날짜를, 그것도 없으면 접수한 날(한국 시간)을 쓴다 `초안`.
6. 사용자별 분당 상한은 5건이다 `초안`. 새로 저장한 기사만 센다(중복 409, 수집 실패 422, 재분석은 세지 않는다).

**응답** 202

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": { "signalId": "214", "status": "analyzing" }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| signalId | string | N | 접수된 기사 id |
| status | string | N | 항상 `analyzing` |

중복(409) 응답 예시

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "error": {
    "code": "SIGNAL_DUPLICATE",
    "message": "이미 등록된 기사입니다.",
    "details": { "signalId": "214" }
  }
}
```

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | 주소 형식이 아님, `title`·`body` 중 하나만 옴, 길이 초과 |
| 409 | `SIGNAL_DUPLICATE` | 이미 등록된 주소. `details.signalId`에 기존 기사 |
| 422 | `ARTICLE_FETCH_FAILED` | 본문을 가져오지 못함(직접 입력 유도) |
| 429 | `RATE_LIMITED` | 분당 상한 초과 |

### 4.8 분석 상태 조회 — `GET /signals/{signalId}/analysis`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/signals/{signalId}/analysis` |
| 권한 | 로그인 사용자 모두 |
| 설명 | 기사 넣기의 진행 상태. 끝나면 카드를 함께 내린다 |
| 관련 기능 | SIG-11, SIG-12 |

**비즈니스 규칙**

1. 클라는 2초 간격으로 폴링한다 `초안`. `done`·`failed`면 멈춘다.
2. `done`이면 `signal`은 4.6 응답의 `data`와 같은 스키마다(카드 + `watchPoints` + `similarCases`).
3. `failed`면 `error`에 사유가 온다. 화면은 입력값을 남기고 4.7을 다시 호출한다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "signalId": "214",
    "status": "failed",
    "signal": null,
    "error": { "code": "ANALYSIS_FAILED", "message": "분석에 실패했습니다. 다시 시도해 주세요." }
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| signalId | string | N | 기사 id |
| status | string | N | `analyzing` \| `done` \| `failed` |
| signal | object | Y | `done`일 때만. 4.6의 `data`와 같은 스키마 |
| error.code | string | Y | `failed`일 때만 `ANALYSIS_FAILED`. 그 외에는 `error` 자체가 null |
| error.message | string | Y | 화면 표시 문장 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `SIGNAL_NOT_FOUND` | 없는 기사 |

### 4.9 무관 되돌리기 — `POST /signals/{signalId}/restore`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | POST |
| URL | `/api/signals/{signalId}/restore` |
| 권한 | 로그인 사용자 모두 `초안` |
| 설명 | 무관으로 내려간 기사를 "무관 아님"으로 표시하고 다시 판정한다 |
| 관련 기능 | SIG-24 |

**요청** 본문 없음.

**비즈니스 규칙**

1. 담당자가 정한 단계(4.36, 4.37)가 있으면 그것을 지우고 5.1절대로 다시 판정한다. 없으면 `loweredReason=irrelevant`인 기사만 대상이다 `초안`. 이미 발주됨·사후 기사는 사실 근거가 있으므로 되돌릴 수 없다(지금 연락으로 올릴 수는 있다, 4.37).
2. 되돌린 기사는 5.1절의 ① 무관 규칙만 건너뛰고 ②부터 다시 판정한다. 결과가 다시 `lowered`(이미 발주됨)일 수 있다.
3. 누가 언제 되돌렸는지 기록한다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "signalId": "305",
    "tier": "watch",
    "tierReason": "기사에 시기 없음",
    "loweredReason": null
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| signalId | string | N | 기사 id |
| tier | string | N | 다시 판정한 단계 |
| tierReason | string | N | 이유 한 줄 |
| loweredReason | string | Y | 다시 내려갔으면 그 사유 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `SIGNAL_NOT_FOUND` | 없는 기사 |
| 409 | `SIGNAL_NOT_RESTORABLE` | 무관으로 내려간 기사가 아님 |

### 4.10 담당 부서 고쳐 적기 — `PUT /signals/{signalId}/department`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | PUT |
| URL | `/api/signals/{signalId}/department` |
| 권한 | 로그인 사용자 모두 `초안` |
| 설명 | 담당자가 확인한 부서를 직접 적는다 |
| 관련 기능 | SIG-30 |

**요청**

```json
{ "name": "산림녹지과", "phone": "063-000-0000" }
```

| 이름 | 타입 | 필수 | 제약 | 설명 |
|---|---|---|---|---|
| name | string | Y | 1~50자 | 부서 이름 |
| phone | string | N | 숫자·하이픈 20자 이하 | 부서 대표 번호. 개인 이름·이메일·휴대전화는 받지 않는다 |

**비즈니스 규칙**

1. 저장하면 담당 부서 조회(4.39)의 `userInput`에 이 값이 나온다.
2. 고친 값은 기관과 시설 유형 단위로 저장되어, 같은 기관의 같은 시설 유형 기사에 다시 쓰인다 `초안`. 시설 유형이 다른 기사에는 쓰지 않는다(치유의 숲 담당 부서와 보건소 담당 부서는 다르다). 같은 기관·시설 유형에 다시 적으면 덮어쓴다.
4. 기관을 찾지 못한 기사(분석이 기관을 묶지 못함)에는 적을 수 없다 `초안`. 저장할 기관이 없다.
3. 누가 언제 고쳤는지 기록한다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": { "signalId": "214", "name": "산림녹지과", "phone": "063-000-0000" }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| signalId | string | N | 기사 id |
| name | string | N | 저장한 부서 이름 |
| phone | string | Y | 저장한 부서 대표 번호 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | `name` 없음, 길이·형식 오류 |
| 404 | `SIGNAL_NOT_FOUND` | 없는 기사 |
| 409 | `ORGANIZATION_NOT_IDENTIFIED` | 기관을 찾지 못한 기사 `초안` |

### 4.11 담당 지정(내가 맡기) — `POST /signals/{signalId}/claim`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | POST |
| URL | `/api/signals/{signalId}/claim` |
| 권한 | 로그인 사용자 모두. 담당자는 로그인 사용자로 고정 |
| 설명 | 기사를 내 담당으로 지정하고 영업 건을 만든다 |
| 관련 기능 | SIG-10, SIG-31 |

**요청** 본문 없음.

**비즈니스 규칙**

1. 기사 1건에 영업 건 1개, 담당자 1명이다. 동시에 눌러도 1명만 성공한다(DB 유일 제약으로 보장).
2. 영업 건은 첫 단계(`assigned`, 담당 지정)로 만든다.
3. `지금 연락`이던 기사는 `지켜보기`로 옮겨지고 카드에 담당자 이름이 뜬다.
4. 단계(tier)에 따른 제한은 없다. 내려간 기사도 맡을 수 있다 — 확정(2026-12-16). 이유: 규칙이 틀릴 수 있고, 담당자가 살린 건이 규칙을 고칠 근거가 된다. 담당 변경·해제 API는 없다(PRD 가정: 기사당 1건, 1명).

**응답** 201

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "dealId": "58",
    "signalId": "214",
    "owner": { "userId": "7", "name": "홍길동" },
    "stage": "assigned",
    "tier": "watch",
    "tierReason": "담당자 지정됨: 홍길동"
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| dealId | string | N | 만들어진 영업 건 id |
| signalId | string | N | 기사 id |
| owner.userId / owner.name | string | N | 담당자 |
| stage | string | N | 영업 단계(5절) |
| tier | string | N | 지정 뒤 기사의 단계 |
| tierReason | string | N | 이유 한 줄 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `SIGNAL_NOT_FOUND` | 없는 기사 |
| 409 | `SIGNAL_ALREADY_CLAIMED` | 이미 담당자가 있음. `details.owner`에 `{userId, name}` |

### 4.12 댓글 목록 — `GET /signals/{signalId}/comments`

권한: 로그인 사용자 모두. 작성 시각 오래된 순 `초안`, 쿼리 `page`(기본 1)·`size`(기본 20, 1~100). 삭제된 댓글은 내려가지 않는다. 관련 기능: SIG-07.

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "items": [
      {
        "commentId": "901",
        "author": { "userId": "7", "name": "홍길동" },
        "content": "8월 준공이면 장비 구매는 이달 안에 정해질 듯합니다.",
        "createdAt": "2026-07-06T01:12:00Z",
        "mine": true
      }
    ],
    "page": { "page": 1, "size": 20, "totalItems": 1, "totalPages": 1 }
  }
}
```

`mine`이 true인 댓글에만 삭제 버튼을 보인다. `page`는 3.1절과 같다. 오류: 400 `INVALID_REQUEST`(`page`·`size` 범위 밖), 404 `SIGNAL_NOT_FOUND`.

### 4.13 댓글 등록 — `POST /signals/{signalId}/comments`

권한: 로그인 사용자 모두. 작성자는 로그인 사용자. `content`는 앞뒤 공백을 뺀 1~1,000자. 응답 201, 본문은 4.12의 항목 1개와 같은 스키마(새로 고침 없이 목록에 붙인다). 관련 기능: SIG-07.

```json
{ "content": "8월 준공이면 장비 구매는 이달 안에 정해질 듯합니다." }
```

오류: 400 `INVALID_REQUEST`(빈 값·1,000자 초과), 404 `SIGNAL_NOT_FOUND`, 429 `RATE_LIMITED`. 분당 상한은 20개다 `초안`.

### 4.14 댓글 삭제 — `DELETE /comments/{commentId}`

권한: 댓글 작성자 본인만(운영자 포함 타인 불가). 응답 204. 행을 지운다(소프트 삭제 없음). 관련 기능: SIG-07.

오류: 403 `FORBIDDEN`(본인 댓글이 아님), 404 `COMMENT_NOT_FOUND`(없거나 이미 삭제됨).

### 4.15 사례 상세 — `GET /cases/{caseId}`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/cases/{caseId}` |
| 권한 | 로그인 사용자 모두 |
| 설명 | 유사 사례(평가 데이터셋 1행)의 저장된 본문과 결과 |
| 관련 기능 | SIG-28 |

**비즈니스 규칙**

1. 본문은 JSON 문자열로 내린다(파일 내려받기 없음). 출처(`publisher`)와 원문 링크를 항상 함께 내린다.
2. `highlights`의 `start`·`end`는 `body`의 문자(유니코드 코드포인트) 위치이고 `end`는 포함하지 않는다 `초안`. 요약(summary)은 원문 문장이 아니므로 강조 대상이 아니다.
3. 저장된 본문이 없으면 `body` null, `highlights` 빈 배열, `articleUrl`만 쓴다.
4. 공고가 없는 사례는 `result` null.
5. 유사도 숫자는 내리지 않는다.
6. `publisher`와 `body`는 평가 데이터 행에 저장된 값(`signal_evals.publisher`, `signal_evals.body`)을 쓰고, 비어 있으면 환류된 원 기사의 값을 쓴다 — 확정(2026-12-17). 기존 데이터셋 79건은 매체는 있고 본문은 없다. 연구 단계에서 본문을 저장하지 않았기 때문이다.
7. `notes`는 지금 "기사에서 공고까지 N일 걸렸다." 한 가지만 계산해 내린다. 사람이 적은 참고 사항을 저장하는 칸은 없다 `초안`.

**응답** 200 (예시의 `body`는 한 문장으로 줄였다)

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "caseId": "10",
    "title": "남원시 초고령화 시대 속 의료접근성 강화 발판 마련",
    "publisher": "전북중앙",
    "publishedAt": "2025-02-09",
    "orgName": "전북특별자치도 남원시",
    "facilityType": "healthLifeCenter",
    "outcome": "ordered",
    "articleUrl": "http://www.jjn.co.kr/news/articleView.html?idxno=995973",
    "body": "건강생활지원센터는 2025년 7월에 개관 및 운영을 시작할 예정이다.",
    "highlights": [
      { "slot": "timeline", "start": 0, "end": 38 }
    ],
    "result": {
      "noticeNo": "R25BK00854354-000",
      "noticeTitle": "남원시 건강생활지원센터 운영 장비 구입",
      "noticeDate": "2025-05-19",
      "budgetKrw": 57263570,
      "winnerType": "otherVendorBrandUnknown"
    },
    "notes": [
      "기사에서 공고까지 99일 걸렸다.",
      "묶음 구매 공고라 대표 품목이 신장체중계로 등록됐다. 체지방측정기 품목번호로는 조회되지 않는다."
    ]
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| caseId | string | N | 사례 id |
| title | string | N | 기사 제목 |
| publisher | string | Y | 매체(출처 표시) |
| publishedAt | string | N | 발행일 |
| orgName | string | N | 기관 |
| facilityType | string | Y | 시설 유형(5절) |
| outcome | string | N | 사례의 결과(5절) |
| articleUrl | string | N | 원문 주소 |
| body | string | Y | 저장된 본문. 없으면 null |
| highlights[].slot | string | N | `budgetAmount` \| `budgetStage` \| `need` \| `timeline` |
| highlights[].start / end | number | N | `body` 안의 위치 |
| result.noticeNo | string | Y | 공고번호-차수. `result` 자체가 null일 수 있다 |
| result.noticeTitle | string | Y | 공고명 |
| result.noticeDate | string | Y | 공고일 |
| result.budgetKrw | number | Y | 공고의 배정 예산(원) — 확정(2026-12-17) |
| result.winnerType | string | Y | 수주 결과(5절). 확인 전이면 null |
| notes | string[] | N | 참고할 점. 없으면 빈 배열 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `CASE_NOT_FOUND` | 없는 사례 |

### 4.16 영업 건 목록 — `GET /deals`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/deals` |
| 권한 | 로그인 사용자 모두(팀 전체 건을 본다) |
| 설명 | 영업 진행 목록 |
| 관련 기능 | SIG-14, SIG-16 |

**요청**

| 이름 | 위치 | 필수 | 기본 | 설명 |
|---|---|---|---|---|
| owner | query | N | `all` | `me` \| `all` |
| stage | query | N | 전체 | 영업 단계(5절) |
| status | query | N | `open` | `open`(결과 미입력) \| `closed`(결과 입력됨, `stage=closed`와 같다) \| `all` `초안` |
| page | query | N | 1 | 1부터 |
| size | query | N | 20 | 1~100 |

**비즈니스 규칙**

1. 항목은 4.17 응답의 `data`와 같은 스키마다.
2. `contact`는 해당 건의 담당자와 운영자에게만 내린다. 그 외에는 `contact:null`, `contactVisible:false`(값이 있는지조차 알 수 없다).
3. 정렬은 최근 수정순 `초안`.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "items": [
      {
        "dealId": "58",
        "signal": {
          "signalId": "214",
          "title": "이학수 정읍시장, ‘치유의 숲’ 조성 “진입 도로 개선 방안 적극 검토하라” 주문",
          "orgName": "전북특별자치도 정읍시",
          "articleUrl": "https://www.newstnt.com/news/articleView.html?idxno=709024"
        },
        "owner": { "userId": "7", "name": "홍길동" },
        "targetProduct": "체성분분석기 1대",
        "stage": "meeting",
        "meeting": { "scheduled": true, "at": "2026-07-20T05:00:00Z" },
        "contact": null,
        "contactVisible": false,
        "result": null,
        "createdAt": "2026-07-06T01:20:00Z",
        "version": 3,
        "updatedAt": "2026-07-10T02:00:00Z"
      }
    ],
    "page": { "page": 1, "size": 20, "totalItems": 1, "totalPages": 1 }
  }
}
```

항목의 필드 설명은 4.17 표와 같고 `page`는 3.1절과 같다.

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | `owner`·`stage`·`status`·`page`·`size` 값이 잘못됨 |

### 4.17 영업 건 상세 — `GET /deals/{dealId}`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/deals/{dealId}` |
| 권한 | 로그인 사용자 모두. `contact`는 담당자·운영자만 |
| 설명 | 영업 건 1건 |
| 관련 기능 | SIG-14, SIG-16 |

**응답** 200 (담당자 본인이 조회한 경우)

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "dealId": "58",
    "signal": {
      "signalId": "214",
      "title": "이학수 정읍시장, ‘치유의 숲’ 조성 “진입 도로 개선 방안 적극 검토하라” 주문",
      "orgName": "전북특별자치도 정읍시",
      "articleUrl": "https://www.newstnt.com/news/articleView.html?idxno=709024"
    },
    "owner": { "userId": "7", "name": "홍길동" },
    "targetProduct": "체성분분석기 1대",
    "stage": "meeting",
    "meeting": { "scheduled": true, "at": "2026-07-20T05:00:00Z" },
    "contact": {
      "name": "담당 주무관",
      "email": "contact@example.go.kr",
      "phone": "063-000-0000"
    },
    "contactVisible": true,
    "result": null,
    "createdAt": "2026-07-06T01:20:00Z",
    "version": 3,
    "updatedAt": "2026-07-10T02:00:00Z"
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| dealId | string | N | 영업 건 id |
| signal.signalId | string | N | 원 기사 id |
| signal.title | string | N | 원 기사 제목 |
| signal.orgName | string | N | 기관 |
| signal.articleUrl | string | N | 원문 주소 |
| owner.userId / owner.name | string | N | 담당자 |
| targetProduct | string | Y | 타깃 제품(자유 입력) |
| stage | string | N | 영업 단계(5절) |
| meeting.scheduled | boolean | N | 미팅이 잡혔는지 |
| meeting.at | string | Y | 미팅 일시 |
| contact | object | Y | 상대 담당자 `{name, email, phone}`. 권한이 없거나 미입력이면 null |
| contact.name | string | Y | 이름 |
| contact.email / contact.phone | string | Y | 둘 중 하나 이상은 값이 있다 |
| contactVisible | boolean | N | 호출자가 연락처를 볼 권한이 있는지 |
| result | object | Y | 4.19 응답의 `result`와 같은 스키마. 결과 입력 전이면 null. `result.contractAmountKrw`는 담당자 본인·관리자가 아니면 null |
| createdAt | string | N | 담당 지정 시각 |
| version | number | N | 낙관 락 버전. 수정(4.18)과 결과 기록(4.19) 요청에 그대로 실어 보낸다 |
| updatedAt | string | N | 마지막 수정 시각 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `DEAL_NOT_FOUND` | 없는 영업 건 |
| 409 | `VERSION_CONFLICT` | 읽은 뒤 다른 요청이 먼저 고침. `details.currentVersion` |

### 4.18 영업 건 수정 — `PATCH /deals/{dealId}`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | PATCH |
| URL | `/api/deals/{dealId}` |
| 권한 | 해당 건의 담당자 본인만(운영자도 불가) |
| 설명 | 타깃 제품, 단계, 미팅, 상대 연락처를 고친다 |
| 관련 기능 | SIG-15, SIG-16 |

**요청** (보낸 키만 바뀐다)

```json
{
  "version": 3,
  "targetProduct": "체성분분석기 1대",
  "stage": "meeting",
  "meeting": { "scheduled": true, "at": "2026-07-20T05:00:00Z" },
  "contact": {
    "name": "담당 주무관",
    "email": "contact@example.go.kr",
    "phone": "063-000-0000"
  }
}
```

| 이름 | 타입 | 필수 | 제약 | 설명 |
|---|---|---|---|---|
| version | number | Y | 1 이상 정수 | 4.17에서 읽은 `version`. 2.4 동시 수정 |
| targetProduct | string | N | 100자 이하 | 자유 입력 |
| stage | string | N | 5절 `dealStage` 중 `closed`를 뺀 값 | 순서 건너뛰기·되돌리기 허용 `초안`. 종결은 4.19로만 한다 `초안` |
| meeting.scheduled | boolean | N | `meeting`을 보내면 필수 | 잡힘/안 잡힘 |
| meeting.at | string | N | ISO 8601 UTC. `scheduled=true`면 필수 `초안` | 미팅 일시 |
| contact.name | string | N | 50자 이하 | 상대 담당자 이름 |
| contact.email | string | N | 이메일 형식 | `phone`과 둘 중 하나 이상 |
| contact.phone | string | N | 숫자·하이픈 20자 이하 | `email`과 둘 중 하나 이상 |

**비즈니스 규칙**

1. 담당자 본인이 아니면 403.
2. `contact`는 미팅이 잡힌 건(요청 반영 후 `meeting.scheduled=true`)에만 허용한다.
3. `contact`를 보내면 `email`·`phone` 중 하나 이상이 있어야 저장된다.
4. `meeting.scheduled`를 false로 바꾸면 저장된 `contact`를 지운다 `초안`.
5. 연락처는 로그와 평가 데이터셋에 남기지 않는다.
6. `stage`에 `closed`를 보내거나, 결과가 입력된 건(`stage=closed`)의 `stage`를 바꾸려 하면 400 `INVALID_REQUEST` `초안`. 종결은 결과 기록(4.19)으로만 된다.
7. 단계가 바뀔 때마다 변경 이력(어느 단계로, 언제)을 저장한다. 담당 지정(4.11)과 결과 기록(4.19)으로 바뀌는 단계도 같이 남긴다. 관리자 API의 단계별 진입일(4.32)과 정체 건수(4.31)가 이 이력을 쓴다.
8. `meeting.scheduled=true`면 `meeting.at`이 있어야 하고, `false`면 `at`을 보내지 않는다. 어긋나면 400 `INVALID_REQUEST` `초안`. 저장하는 값이 미팅 일시 하나라서 일시 없는 "잡힘"은 표현하지 못한다.
9. `targetProduct`와 `contact`는 `null`을 보내면 지운다. `stage`와 `meeting`의 `null`은 보내지 않은 것과 같다 `초안`.
10. 같은 단계를 다시 보내면 이력을 쌓지 않는다.
11. `version`이 현재 값과 다르면 409 `VERSION_CONFLICT`. 반영되면 응답의 `version`이 1 오른다.

**응답** 200 — 4.17과 같은 스키마(수정된 건 전체).

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | enum·형식 오류, `contact`에 `email`·`phone` 둘 다 없음 |
| 400 | `CONTACT_REQUIRES_MEETING` | 미팅이 잡히지 않은 건에 `contact`를 보냄 |
| 403 | `FORBIDDEN` | 담당자 본인이 아님 |
| 404 | `DEAL_NOT_FOUND` | 없는 영업 건 |
| 409 | `VERSION_CONFLICT` | 읽은 뒤 다른 요청이 먼저 고침. `details.currentVersion` |

### 4.19 결과 기록 — `POST /deals/{dealId}/result`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | POST |
| URL | `/api/deals/{dealId}/result` |
| 권한 | 해당 건의 담당자 본인만 |
| 설명 | 인바디 계약 성공/실패와 기관의 실제 구매 여부를 기록하고 평가 데이터셋으로 환류한다 |
| 관련 기능 | SIG-17, SIG-18 |

**요청**

```json
{
  "version": 4,
  "inbodyWon": false,
  "orgPurchased": "yes",
  "purchaseRoute": "bid",
  "bidNoticeNo": "R26BK01710909-000",
  "contractAmountKrw": null,
  "note": "낙찰 업체는 다른 곳. 납품 브랜드는 확인하지 못함."
}
```

| 이름 | 타입 | 필수 | 제약 | 설명 |
|---|---|---|---|---|
| version | number | Y | 1 이상 정수 | 4.17에서 읽은 영업 건의 `version`. 같은 결과를 두 번 누르면 둘째는 409다 |
| inbodyWon | boolean | Y | | 인바디 계약 성공 여부 |
| orgPurchased | string | Y | `yes` \| `no` \| `unknown` | 기관이 체성분 장비를 실제로 샀는지(성공 여부와 별개) |
| purchaseRoute | string | Y | 5절 `purchaseRoute` | 구매 경로 |
| bidNoticeNo | string | N | `purchaseRoute=bid`면 필수 | 나라장터 공고번호 |
| contractAmountKrw | number | N | 0 이상 정수(원). `inbodyWon=true`일 때만 | 인바디 계약 금액. 수익 집계(4.33)의 유일한 출처 |
| note | string | N | 1,000자 이하 | 메모. 상대 담당자 연락처를 적지 않는다 |

**비즈니스 규칙**

1. 어느 단계에서든 받는다 — 확정(2026-12-16). 결과를 저장하면 영업 건의 `stage`가 `closed`(종결)가 된다.
2. `purchaseRoute=bid`인데 `bidNoticeNo`가 비면 400.
3. 값의 조합이 맞아야 한다 `초안`: `inbodyWon=true`면 `orgPurchased=yes`, `orgPurchased=no`면 `purchaseRoute=none`, `orgPurchased=yes`면 `purchaseRoute≠none`.
4. 라벨은 기관의 구매 여부로 정한다(인바디 수주와 무관). `orgPurchased=yes` → `positive`(영업은 실패했어도 양성).
5. `orgPurchased=yes`면 `signal_eval`에 그 기사의 행 1개와 청크를 함께 넣는다. 수의계약·쇼핑몰 구매도 넣되 구매 경로와 라벨 출처로 구분한다(PRD 열린 질문 2·3의 가정). 구매 경로는 `signal_evals.purchase_route`, 라벨 출처는 `signal_evals.label_source`(`g2b_verified` 나라장터 확인, `deal_result` 영업 결과)에 남긴다 — 확정(2026-12-17). 기존 행은 `bid`, `g2b_verified`다.
6. `orgPurchased=no`·`unknown`이면 바로 넣지 않는다(`evalRowCreated:false`, `label:null`). 구매 없음은 관찰 종료일 뒤 운영자가 확인해 넣는다 — 확정(2026-12-16, PRD 열린 질문 12).
7. 같은 건에 다시 보내면 덮어쓴다. 평가 데이터 행은 늘지 않고, 이미 있는 행은 새 값(구매 경로, 공고번호)으로 고친다. 이때 `evalRowCreated`는 false다. `orgPurchased=yes`였던 건을 `no`·`unknown`으로 고치면 그 평가 행과 딸린 청크, 다른 기사가 그 행을 가리키던 참고 사례 연결을 지운다 — 확정(2026-12-17). 운영자가 나라장터로 확인한 행(`label_source=g2b_verified`)은 담당자의 결과 기록으로 바뀌거나 지워지지 않는다 `초안`.
8. 공고일·금액·수주 결과(`win_result`) 등 나머지 컬럼은 운영자가 공고번호로 확인해 채운다. 평가 행의 "확정 당시 판정 단계"에는 담당 지정 직전의 판정(`deals.claimed_tier`)을 넣는다 — 확정(2026-12-17). 그 칸이 생기기 전에 맡은 건은 비운다. 상대 담당자 연락처는 데이터셋으로 넘어가지 않는다.
9. `contractAmountKrw`는 선택 값이고 `inbodyWon=true`일 때만 받는다(`false`인데 보내면 400). 평가 데이터셋으로 넘기지 않는다. 담당자 본인과 관리자에게만 내리고 그 외 사용자에게는 영업 건 응답(4.16, 4.17)에서 null이다 `초안`.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "dealId": "58",
    "stage": "closed",
    "result": {
      "inbodyWon": false,
      "orgPurchased": "yes",
      "purchaseRoute": "bid",
      "bidNoticeNo": "R26BK01710909-000",
      "contractAmountKrw": null,
      "note": "낙찰 업체는 다른 곳. 납품 브랜드는 확인하지 못함.",
      "recordedAt": "2026-09-20T04:30:00Z"
    },
    "version": 5,
    "evalRowCreated": true,
    "label": "positive"
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| dealId | string | N | 영업 건 id |
| stage | string | N | 항상 `closed` |
| result.inbodyWon | boolean | N | 요청 값 |
| result.orgPurchased | string | N | 요청 값 |
| result.purchaseRoute | string | N | 요청 값 |
| result.bidNoticeNo | string | Y | 요청 값 |
| result.contractAmountKrw | number | Y | 인바디 계약 금액(원). 미입력이거나 호출자가 담당자 본인·관리자가 아니면 null |
| result.note | string | Y | 요청 값 |
| result.recordedAt | string | N | 마지막으로 기록한 시각 |
| evalRowCreated | boolean | N | 이번 요청으로 평가 데이터 행이 새로 생겼는지 |
| label | string | Y | 이 건의 평가 데이터 행에 부여된 라벨 `positive` \| `negative`. 행이 없으면 null |
| version | number | N | 기록 뒤 영업 건의 `version` |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | 필수 값 누락, enum 오류, 규칙 3의 조합 위반, `inbodyWon=false`인데 `contractAmountKrw`를 보냄 |
| 400 | `BID_NOTICE_NO_REQUIRED` | `purchaseRoute=bid`인데 `bidNoticeNo` 없음 |
| 403 | `FORBIDDEN` | 담당자 본인이 아님 |
| 404 | `DEAL_NOT_FOUND` | 없는 영업 건 |
| 409 | `VERSION_CONFLICT` | 읽은 뒤 다른 요청이 먼저 고침. `details.currentVersion` |

### 4.20 담당자 프로필 — `GET /users/{userId}`

권한: 로그인 사용자 모두(다른 담당자의 프로필도 열람). 이메일은 내리지 않는다 `초안`. `items`는 그 사람이 담당한 기사이고 쿼리 `page`(기본 1)·`size`(기본 20, 1~100)를 받는다. 관련 기능: SIG-03.

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "user": { "userId": "7", "name": "홍길동" },
    "stats": { "total": 5, "inProgress": 3, "won": 1 },
    "items": [
      {
        "signalId": "214",
        "dealId": "58",
        "title": "이학수 정읍시장, ‘치유의 숲’ 조성 “진입 도로 개선 방안 적극 검토하라” 주문",
        "orgName": "전북특별자치도 정읍시",
        "facilityType": "healingForest",
        "stage": "meeting"
      }
    ],
    "page": { "page": 1, "size": 20, "totalItems": 5, "totalPages": 1 }
  }
}
```

`stats`는 4.16과 같은 기준이다: `total` = `owner`가 이 사람인 전체 건, `inProgress` = 결과 미입력(`status=open`), `won` = `inbodyWon=true`. `page`는 3.1절과 같다. 오류: 400 `INVALID_REQUEST`(`page`·`size` 범위 밖), 404 `USER_NOT_FOUND`.

### 4.21 문의하기 — `POST /inquiries`

권한: 로그인 사용자 모두. 작성자는 로그인 사용자. 응답 201. 관련 기능: SIG-19.

```json
{
  "type": "bug",
  "title": "카드의 공고 링크가 열리지 않습니다",
  "content": "정읍시 카드에서 나라장터 링크를 누르면 빈 화면이 나옵니다."
}
```

| 이름 | 타입 | 필수 | 제약 | 설명 |
|---|---|---|---|---|
| type | string | Y | `bug` \| `suggestion` \| `other` `초안` | 문의 종류 |
| title | string | Y | 1~100자 | 제목 |
| content | string | Y | 1~2,000자 | 내용 |

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": { "inquiryId": "33", "createdAt": "2026-07-06T02:00:00Z" }
}
```

문의를 먼저 저장하고 운영자 전달은 그 뒤에 시도한다. 전달이 실패해도 201이다. 지금은 저장만 하고 전달(알림)은 하지 않는다(보류, 전달 수단 미정). 운영자는 관리자 문의함(4.28)에서 본다. 분당 상한은 3건이다 `초안`. 응답·오류 메시지 어디에도 운영자 연락처를 넣지 않는다. 오류: 400 `INVALID_REQUEST`(제목·내용이 비었거나 길이 초과), 429 `RATE_LIMITED`.

### 4.22 관심·저장 표시 (후순위 — Could) — `PUT /signals/{signalId}/marks`

권한: 로그인 사용자 모두. 표시는 로그인 사용자 본인 것만 바뀌고 본인에게만 보인다. 경로·필드 모두 `초안`. 저장한 카드 모아 보기는 4.5의 `saved=true`. 관련 기능: SIG-09.

```json
{ "liked": false, "saved": true }
```

두 키 모두 선택이며 보낸 키만 바뀐다. 응답 200.

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": { "signalId": "214", "liked": false, "saved": true }
}
```

오류: 400 `INVALID_REQUEST`(boolean이 아님), 404 `SIGNAL_NOT_FOUND`.

### 4.23 Access 토큰 재발급 — `POST /auth/token/refresh`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | POST |
| URL | `/api/auth/token/refresh` |
| 권한 | Refresh 쿠키를 가진 사용자 |
| 설명 | Refresh 쿠키로 새 Access 토큰을 받는다. 화면을 새로 열었을 때와 Access 만료 때 부른다 |
| 관련 기능 | SIG-01, SIG-02 |

**요청** 본문 없음(Refresh 쿠키).

**비즈니스 규칙** (모두 `초안`, 2.3절)

1. Refresh는 쓸 때마다 새것으로 교체해 쿠키로 다시 심는다. 이전 것은 폐기한다.
2. 이미 교체된 Refresh가 다시 오면 탈취로 보고 그 사용자의 Refresh를 모두 폐기한다.
3. 재발급 때 접근 허용 판정(2.3절)을 다시 한다. 허용에서 빠진 계정이면 Refresh를 폐기하고 403.
4. 쿠키를 쓰는 API라 `Origin` 헤더를 검사한다. 헤더가 있는데 허용 목록(환경변수 `ALLOWED_ORIGINS`, 쉼표로 구분)에 없으면 403 `FORBIDDEN`이고 Refresh는 건드리지 않는다. 헤더가 없는 요청(브라우저가 아닌 클라)은 통과시킨다.
5. Access는 응답 본문으로만 내린다. 클라는 메모리에만 둔다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "accessToken": "<JWT>",
    "expiresIn": 900
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| accessToken | string | N | Access 토큰(JWT, RS256) |
| expiresIn | number | N | Access의 남은 수명(초). 15분이면 900 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 401 | `REFRESH_TOKEN_INVALID` | Refresh 쿠키가 없음, 만료·폐기됨, 재사용이 감지됨. 클라는 로그인 화면으로 보낸다 |
| 403 | `ACCOUNT_NOT_ALLOWED` | 허용에서 빠진 계정 |
| 403 | `FORBIDDEN` | 허용하지 않은 출처(`Origin`)에서 온 요청 |

### 4.24 내부 API (예약, 미구현) — `/internal`

사내 ERP가 호출할 API의 자리다. 화면용 API(`/api`)와 경로를 분리하고 서비스 간 인증을 쓴다 — 확정(2026-12-16). **지금은 만들지 않는다.** ERP 사양을 모르므로 경로·스키마는 정하지 않고 예상 용도만 적는다.

| 예상 용도 | 내용 |
|---|---|
| 사용자 동기화 | ERP의 사번·부서·재직 여부를 내부 사용자에 반영한다 |
| 재직 종료 시 리프레시 토큰 폐기 | ERP에서 재직 종료·권한 회수가 오면 그 사용자의 Refresh를 모두 폐기한다 |

적재 람다가 부르는 내부 API는 4.40에 따로 있다.

### 관리자 API 공통 (4.25~4.33)

1. 경로는 `/api/admin/*`이고 `role`이 `admin`인 사용자만 부른다. 아니면 403 `ADMIN_ONLY`(아래 각 API의 오류 표에서는 생략). 관리자 API는 관리자 도메인(`admin.signal.example.com`, 이름 미정)으로만 받는다 — 확정(2026-12-16). 영업 담당자용 도메인에서 `/api/admin/*`을 부르면 nginx가 404를 낸다. 같은 FastAPI 서버가 받고, 관리자 도메인은 운영자 IP만 허용한다(초안). 로그인(`/api/auth/*`)은 두 도메인 모두에서 되고 Refresh 쿠키는 도메인마다 따로다.
2. 집계 API(4.25, 4.26, 4.27, 4.31, 4.33)는 쿼리 `from`·`to`(`YYYY-MM-DD`, 양 끝 포함)를 받는다. 둘 다 없으면 4.25·4.31·4.33은 오늘까지 최근 90일이고, 판정 품질(4.26, 4.27)은 **기본값이 달라 오늘로부터 1년 전 ~ 오늘**이다. 형식이 틀리거나 `from`이 `to`보다 늦으면 400 `INVALID_REQUEST`. 응답의 `period`에 실제로 쓴 기간을 싣는다.
3. 기간이 무엇의 날짜인지 — 확정(2026-12-16): 기사는 피드에 올라온 날, 담당 지정은 지정한 날, 종결·계약은 결과 기록일. 일이 일어난 날에 센다(8번).
4. 판정 품질(4.26, 4.27)은 최근 1년 누적으로 본다 — 확정(2026-12-16). 기준일은 결과 확정일(`confirmedAt`, 평가 데이터셋의 `signal_eval.confirmed_at`)이다 — 확정(2026-12-16). 확정일은 세 경우에 찍힌다: 영업 결과를 기록할 때(결과 기록일, 4.19), "구매 없음"으로 끝난 건을 관찰 종료일 뒤 운영자가 확인할 때(확인한 날), 운영자가 라벨을 직접 확정할 때(확정한 날). 기존 79건의 확정일은 일괄 2026-12-16이라 첫 1년 동안은 79건이 모두 창 안에 들어온다. 응답에 표본 수 `sampleSize`를 싣고, 30건 미만이면 `lowSample:true`다(30은 `초안`).
5. 비율·중앙값은 분모(대상 건)가 0이면 null이다. 0으로 내리지 않는다.
6. 공고일은 조달 대조가 찾은 같은 시설 공고 중 가장 이른 공고일(`procurement.firstNoticeDate`)이다 — 확정(2026-12-16).
8. 건수와 금액 합계(4.25, 4.31, 4.33)는 일별 통계 표(`daily_signal_stats`, `daily_user_stats`)를 더해서 낸다 — 확정(2026-12-16). 통계는 한 시간마다 최근 7일을 다시 계산하므로 최대 한 시간 늦다. 응답에 `statsUpdatedAt`(마지막 집계 시각)을 싣는다. 통계는 일이 일어난 날에 센다: 담당 지정은 지정한 날, 종결·계약은 결과를 기록한 날. 그래서 4.31의 건수는 "기간 안에 담당 지정된 건 묶음"이 아니라 "기간 안에 일어난 일"이다 — 확정(2026-12-16). 단계별 기사 수는 피드에 올라온 당시의 판정이다. 당시 판정을 따로 저장하지 않으므로 집계할 때 이렇게 낸다 `초안`: 담당자가 맡은 기사는 담당 지정 직전의 판정(`deals.claimed_tier`), 나머지는 올라온 날을 오늘로 놓고 다시 판정한 값. 피드에 올라온 날은 기사 행이 만들어진 날(한국 시간)이다 `초안`. 종결·계약은 결과를 처음 기록한 날에 세고, 나중에 결과를 고쳐도 날짜는 옮기지 않는다 `초안`. 7일보다 오래된 날을 다시 계산하려면 집계 스크립트에 `--days`를 준다. 중앙값과 30일 정체 건수는 통계 표가 아니라 영업 건에서 직접 낸다.
7. 4.25, 4.31, 4.32, 4.33의 예시 값은 출시 전이라 가상의 값이다. 4.26, 4.27의 예시는 2026-12-16 데이터셋의 실제 값이다. 기본 기간(확정일 2025-12-17 ~ 2026-12-16)에 79건이 모두 들어온다.

### 4.25 관리자: 대시보드 머리 숫자 — `GET /admin/overview`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/admin/overview` |
| 권한 | 관리자(`role=admin`) |
| 설명 | 대시보드 맨 위에 놓는 숫자 |
| 관련 기능 | SIG-32, SIG-33, SIG-34, SIG-35 |

**요청**

| 이름 | 위치 | 필수 | 기본 | 설명 |
|---|---|---|---|---|
| from | query | N | 오늘 − 89일 | 기간 시작 `YYYY-MM-DD` |
| to | query | N | 오늘 | 기간 끝 `YYYY-MM-DD` |

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "period": { "from": "2026-07-01", "to": "2026-09-28" },
    "statsUpdatedAt": "2026-09-28T03:00:00Z",
    "collectedCount": 44,
    "tierCounts": { "now": 4, "watch": 9, "lowered": 31 },
    "claimedCount": 6,
    "closedCount": 2,
    "openInquiryCount": 3,
    "wonCount": 1,
    "contractAmountKrw": 47000000
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| period.from / period.to | string | N | 실제로 쓴 기간 |
| collectedCount | number | N | 기간 안에 피드에 올라온 기사 수(수집 + 직접 넣기, 분석이 끝난 것) |
| statsUpdatedAt | string | Y | 일별 통계를 마지막으로 집계한 시각. 한 번도 집계하지 않았으면 null |
| tierCounts.now / watch / lowered | number | N | 위 기사를 피드에 올라온 당시의 판정으로 나눈 건수(공통 규칙 8). 합은 `collectedCount`와 같다 |
| claimedCount | number | N | 기간 안에 담당 지정된 영업 건 수 |
| closedCount | number | N | 기간 안에 결과가 기록되어 종결된 영업 건 수 |
| openInquiryCount | number | N | 조회 시점에 `status=open`인 문의 수. 기간과 무관하다 |
| wonCount | number | N | 기간 안에 종결된 건 중 `inbodyWon=true`인 건수 |
| contractAmountKrw | number | N | 위 성사 건의 `contractAmountKrw` 합(원). 금액을 넣지 않은 건은 빠진다. 서비스가 만든 수익이 아니라 서비스에 기록된 계약 금액이다 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | `from`·`to` 형식 오류, `from`이 `to`보다 늦음 |

### 4.26 관리자: 판정 품질 지표 — `GET /admin/evaluation`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/admin/evaluation` |
| 권한 | 관리자(`role=admin`) |
| 설명 | 서비스 판정(규칙)의 품질, 유사도 평가 결과, 평가 데이터셋 현황 |
| 관련 기능 | SIG-32 |

**요청**

| 이름 | 위치 | 필수 | 기본 | 설명 |
|---|---|---|---|---|
| from | query | N | 오늘로부터 1년 전 | 기간 시작 `YYYY-MM-DD` |
| to | query | N | 오늘 | 기간 끝 `YYYY-MM-DD` |

**비즈니스 규칙**

1. `ruleFilter`는 서비스 판정의 품질이다. 기간 안에 결과가 확정된 기사(평가 데이터셋에 라벨이 있는 기사)에 5.1절 규칙을 적용해 계산한다. 기준일은 결과 확정일이다(공통 규칙 4). `dataset`도 같은 기간의 건수다.
2. `similarity`는 참고 사례 조회에 쓰는 유사도의 평가다. **서비스 판정(tier)에는 쓰지 않는다.** 화면에도 이 문구를 함께 보인다. 출처는 `sim_eval` 테이블과 평가 스크립트 결과이고, 기간과 무관하게 전체 데이터셋 기준이다.
3. `similarity.runs`는 최근 실행부터 최대 10건이다 `초안`.
4. `sampleSize`가 30 미만이면 `lowSample:true`다 `초안`. 화면은 비율 옆에 "표본이 적음"을 함께 보인다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "period": { "from": "2025-12-17", "to": "2026-12-16" },
    "sampleSize": 79,
    "lowSample": false,
    "ruleFilter": {
      "loweredPrecision": { "value": 0.909, "count": 40, "total": 44 },
      "missedPreArticles": { "count": 1, "caseIds": ["71"] },
      "procurementMatch": {
        "positiveFound": { "value": 1.0, "count": 23, "total": 23 },
        "postOpeningAlreadyOrdered": { "value": 0.875, "count": 21, "total": 24 }
      },
      "restoreCount": 0,
      "topicTypeByLabel": [
        { "topicType": "planning", "positive": 20, "negative": 12, "irrelevant": 0 },
        { "topicType": "opening", "positive": 2, "negative": 9, "irrelevant": 3 },
        { "topicType": "operating", "positive": 0, "negative": 9, "irrelevant": 0 },
        { "topicType": "other", "positive": 1, "negative": 6, "irrelevant": 17 }
      ]
    },
    "clustering": { "autoCount": 73, "mergeCount": 2, "splitCount": 1 },
    "similarity": {
      "preArticleAuc": 0.44,
      "runs": [
        {
          "evaluatedAt": "2026-12-16",
          "embeddingModel": "amazon.titan-embed-text-v2:0",
          "nTrain": 55,
          "nTest": 24,
          "accuracy": 0.531,
          "positivePrecision": 0.359,
          "positiveRecall": 0.396,
          "irrelevantRecall": null
        }
      ]
    },
    "dataset": {
      "total": 79,
      "byLabel": { "positive": 23, "negative": 36, "irrelevant": 20 },
      "negativeByReason": { "postOpening": 24, "noNotice": 10, "itemMismatch": 2 },
      "fedBackRows": 0
    }
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| period.from / period.to | string | N | 실제로 쓴 기간 |
| sampleSize | number | N | 결과 확정일이 기간 안에 드는 기사 수(`ruleFilter` 지표의 대상) |
| lowSample | boolean | N | `sampleSize`가 30 미만이면 true(30은 `초안`). 비율을 그대로 믿기 어렵다는 표시 |
| ruleFilter.loweredPrecision.value | number | Y | 분자 `count` ÷ 분모 `total`. 분모가 0이면 null |
| ruleFilter.loweredPrecision.count | number | N | 분자: 내려간 기사 중 라벨이 무관이거나 음성·사후기사인 건수(이미 발주 포함) `초안` |
| ruleFilter.loweredPrecision.total | number | N | 분모: 규칙으로 내려간 기사 수 |
| ruleFilter.missedPreArticles.count | number | N | 라벨이 양성인데 내려간 건수 |
| ruleFilter.missedPreArticles.caseIds | string[] | N | 그 평가 데이터 행(사례)의 id. 4.15로 열어 본다. 기존 데이터셋 행은 피드의 기사가 아니라서 기사 id가 없다 `초안`. 없으면 빈 배열 |
| ruleFilter.procurementMatch.positiveFound.value | number | Y | 분자 `count`(양성 중 같은 시설 공고를 찾은 건수) ÷ 분모 `total`(양성 건수). 분모가 0이면 null |
| ruleFilter.procurementMatch.positiveFound.count / total | number | N | 위 분자·분모 |
| ruleFilter.procurementMatch.postOpeningAlreadyOrdered.value | number | Y | 분자 `count`(음성·사후기사 중 조달 대조가 "이미 발주됨"인 건수) ÷ 분모 `total`(음성·사후기사 건수). 분모가 0이면 null |
| ruleFilter.procurementMatch.postOpeningAlreadyOrdered.count / total | number | N | 위 분자·분모 |
| ruleFilter.restoreCount | number | N | 기간 안에 담당자가 무관을 되돌린(4.9) 건수. 규칙 오판의 대리 지표다 |
| ruleFilter.topicTypeByLabel[].topicType | string | N | 주제 유형(5절) |
| ruleFilter.topicTypeByLabel[].positive / negative / irrelevant | number | N | 그 주제 유형의 라벨별 건수(교차표) |
| clustering.autoCount | number | N | 기간 안에 자동으로 기존 묶음에 들어간 기사 수 |
| clustering.mergeCount | number | N | 기간 안에 사람이 묶은 횟수(4.34). 자동 묶기가 놓친 건의 대리 지표다 |
| clustering.splitCount | number | N | 기간 안에 사람이 묶음에서 뺀 횟수(4.35). 자동 묶기가 잘못 묶은 건의 대리 지표다 |
| similarity.preArticleAuc | number | Y | (지금은 항상 null이다. 값을 저장하는 곳이 없어 평가 스크립트를 만들 때 정한다 `초안`) 성공 유사도로 양성과 음성·발주없음을 가르는 구분력(AUC). 0.5가 무작위다. 계산한 적이 없으면 null. 기간과 무관하게 전체 데이터셋 기준이다. **서비스 판정에는 쓰지 않는다** |
| similarity.runs[].evaluatedAt | string | N | 평가 실행일. `runs`는 기간과 무관하게 전체 데이터셋 기준이다 |
| similarity.runs[].embeddingModel | string | N | 임베딩 모델 이름 |
| similarity.runs[].nTrain / nTest | number | N | 학습·평가 기사 수 |
| similarity.runs[].accuracy | number | N | 3분류에서 맞힌 평가 기사 수 ÷ 평가 기사 수(200회 분할 평균) |
| similarity.runs[].positivePrecision | number | Y | 양성으로 예측한 것 중 실제 양성 수 ÷ 양성으로 예측한 수. 분모가 0이면 null |
| similarity.runs[].positiveRecall | number | Y | 실제 양성 중 양성으로 예측한 수 ÷ 실제 양성 수. 분모가 0이면 null |
| similarity.runs[].irrelevantRecall | number | Y | 실제 무관 중 무관으로 예측한 수 ÷ 실제 무관 수. 그 실행에 기록이 없으면 null |
| dataset.total | number | N | 기간 안의 평가 데이터셋 행 수(`sampleSize`와 같다) |
| dataset.byLabel.positive / negative / irrelevant | number | N | 라벨별 건수 |
| dataset.negativeByReason.postOpening / noNotice / itemMismatch | number | N | 음성의 사유별 건수(5절 `negReason`) |
| dataset.fedBackRows | number | N | 그중 영업 결과 기록(4.19)으로 환류된 행 수 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | `from`·`to` 형식 오류, `from`이 `to`보다 늦음 |

### 4.27 관리자: 규칙이 틀린 기사 목록 — `GET /admin/evaluation/errors`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/admin/evaluation/errors` |
| 권한 | 관리자(`role=admin`) |
| 설명 | 기간 안에 결과가 확정된 기사 중 규칙의 판정이 틀린 것. 규칙을 고칠 때 본다 |
| 관련 기능 | SIG-32 |

**요청**

| 이름 | 위치 | 필수 | 기본 | 설명 |
|---|---|---|---|---|
| from | query | N | 오늘로부터 1년 전 | 기간 시작 `YYYY-MM-DD` |
| to | query | N | 오늘 | 기간 끝 `YYYY-MM-DD` |
| page | query | N | 1 | 1부터 |
| size | query | N | 20 | 1~100 |

**비즈니스 규칙**

1. 오판 유형은 5절 `errorType` 3종이다 `초안`. 한 기사가 두 유형에 걸리면 두 줄로 나온다.
2. 정렬은 오판 유형(`missedPreArticle` 먼저) → 발행일 최신순 → id.
3. 기간과 표본은 4.26과 같은 기준이다(기본 최근 1년, 기준일은 결과 확정일).

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "period": { "from": "2025-12-17", "to": "2026-12-16" },
    "sampleSize": 79,
    "lowSample": false,
    "items": [
      {
        "errorType": "missedPreArticle",
        "caseId": "71",
        "title": "부안군 '제15회 행안면민의 날' 성료",
        "label": "positive",
        "expected": "내려가지 않음(지금 연락 또는 지켜보기)",
        "actual": "내려감: 무관",
        "reason": "주제 유형이 기타로 분류됐다. 실제로는 발주가 확인된 기사다."
      }
    ],
    "page": { "page": 1, "size": 20, "totalItems": 8, "totalPages": 1 }
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| period.from / period.to | string | N | 실제로 쓴 기간 |
| sampleSize | number | N | 결과 확정일이 기간 안에 드는 기사 수(오판을 찾은 대상) |
| lowSample | boolean | N | `sampleSize`가 30 미만이면 true(30은 `초안`) |
| items[].errorType | string | N | 오판 유형(5절) |
| items[].caseId | string | N | 평가 데이터 행(사례) id. 4.15로 열어 본다 `초안` |
| items[].title | string | N | 기사 제목 |
| items[].label | string | N | 확정된 라벨(5절) |
| items[].expected | string | N | 라벨대로라면 나왔어야 할 판정(화면 표시 문장) |
| items[].actual | string | N | 규칙이 실제로 낸 판정(화면 표시 문장) |
| items[].reason | string | N | 틀린 까닭 한 줄(어느 규칙에 걸렸는지) |
| page.page / size / totalItems / totalPages | number | N | 페이지 정보(3.1절) |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | `from`·`to`·`page`·`size` 값이 잘못됨 |

### 4.28 관리자: 문의 목록 — `GET /admin/inquiries`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/admin/inquiries` |
| 권한 | 관리자(`role=admin`) |
| 설명 | 4.21로 들어온 문의 목록 |
| 관련 기능 | SIG-33 |

**요청**

| 이름 | 위치 | 필수 | 기본 | 설명 |
|---|---|---|---|---|
| status | query | N | `open` | `open` \| `answered` \| `all` |
| type | query | N | 전체 | 문의 종류(5절 `inquiry.type`) |
| page | query | N | 1 | 1부터 |
| size | query | N | 20 | 1~100 |

정렬은 작성 시각 최신순 → id. 목록에는 내용(`content`)과 이메일을 싣지 않는다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "items": [
      {
        "inquiryId": "33",
        "type": "bug",
        "title": "카드의 공고 링크가 열리지 않습니다",
        "authorName": "홍길동",
        "createdAt": "2026-07-06T02:00:00Z",
        "status": "open"
      }
    ],
    "page": { "page": 1, "size": 20, "totalItems": 3, "totalPages": 1 }
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| items[].inquiryId | string | N | 문의 id |
| items[].type | string | N | 문의 종류(5절) |
| items[].title | string | N | 제목 |
| items[].authorName | string | N | 문의자 이름 |
| items[].createdAt | string | N | 작성 시각 |
| items[].status | string | N | `open` \| `answered`(5절) |
| page.page / size / totalItems / totalPages | number | N | 페이지 정보(3.1절) |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | `status`·`type`·`page`·`size` 값이 잘못됨 |

### 4.29 관리자: 문의 상세 — `GET /admin/inquiries/{inquiryId}`

권한: 관리자(`role=admin`). 문의 1건의 내용과 처리 기록. 문의자 이메일은 내리지 않는다. 로그인이 아이디·비밀번호라 사용자 표에 이메일이 없다 `초안`. 관련 기능: SIG-33.

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "inquiryId": "33",
    "type": "bug",
    "title": "카드의 공고 링크가 열리지 않습니다",
    "content": "정읍시 카드에서 나라장터 링크를 누르면 빈 화면이 나옵니다.",
    "author": { "userId": "7", "name": "홍길동" },
    "createdAt": "2026-07-06T02:00:00Z",
    "status": "open",
    "adminNote": null,
    "answeredAt": null,
    "answeredBy": null,
    "version": 1
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| inquiryId | string | N | 문의 id |
| type | string | N | 문의 종류(5절) |
| title | string | N | 제목 |
| content | string | N | 내용 |
| author.userId / author.name | string | N | 문의자 |
| createdAt | string | N | 작성 시각 |
| status | string | N | `open` \| `answered`(5절) |
| adminNote | string | Y | 내부 메모. 문의자에게 보이지 않는다 |
| answeredAt | string | Y | `answered`로 바꾼 시각. `open`이면 null |
| answeredBy | object | Y | 바꾼 관리자 `{userId, name}`. `open`이면 null |
| version | number | N | 낙관 락 버전. 4.30 요청에 그대로 실어 보낸다. 목록(4.28)의 각 줄에도 있다 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `INQUIRY_NOT_FOUND` | 없는 문의 |

### 4.30 관리자: 문의 상태·내부 메모 수정 — `PATCH /admin/inquiries/{inquiryId}`

권한: 관리자(`role=admin`). 보낸 키만 바뀐다. 응답 200, 본문은 4.29와 같은 스키마(수정된 문의 전체). 관련 기능: SIG-33.

```json
{ "version": 1, "status": "answered", "adminNote": "나라장터 링크 형식이 바뀐 것을 확인하고 고쳤다." }
```

| 이름 | 타입 | 필수 | 제약 | 설명 |
|---|---|---|---|---|
| version | number | Y | 1 이상 정수 | 4.28·4.29에서 읽은 `version`. 2.4 동시 수정 |
| status | string | N | `open` \| `answered` | 처리 상태. `answered`에서 `open`으로 되돌릴 수 있다 `초안` |
| adminNote | string | N | 1,000자 이하. null이면 지운다 | 내부 메모 |

**비즈니스 규칙**

1. `answered`로 바꾸면 `answeredAt`·`answeredBy`를 남기고, `open`으로 되돌리면 둘 다 null로 지운다.
2. 문의자에게 답장 메일을 보내지 않는다 `초안`. 답은 관리자가 따로 전한다.
3. 두 키가 모두 없으면 400.
4. 관리자 둘이 같은 문의를 열어 놓고 처리하면 먼저 온 요청만 반영되고 나머지는 409 `VERSION_CONFLICT`.

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | enum 오류, `adminNote` 길이 초과, 바꿀 키가 없음 |
| 404 | `INQUIRY_NOT_FOUND` | 없는 문의 |
| 409 | `VERSION_CONFLICT` | 읽은 뒤 다른 관리자가 먼저 고침. `details.currentVersion` |

### 4.31 관리자: 담당자별 처리 현황 — `GET /admin/reps`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/admin/reps` |
| 권한 | 관리자(`role=admin`) |
| 설명 | 담당자 한 사람이 한 줄인 처리 현황 표 |
| 관련 기능 | SIG-34 |

**요청**

| 이름 | 위치 | 필수 | 기본 | 설명 |
|---|---|---|---|---|
| from | query | N | 오늘 − 89일 | 기간 시작 `YYYY-MM-DD` |
| to | query | N | 오늘 | 기간 끝 `YYYY-MM-DD` |

**비즈니스 규칙**

1. 건수와 금액(`claimedCount`, `closedCount`, `wonCount`, `contractAmountKrw`)은 기간 안에 일어난 일을 센다 — 확정(2026-12-16). 담당 지정은 지정한 날, 종결·계약은 결과를 기록한 날이고 `daily_user_stats`를 더해서 낸다. 중앙값은 기간 안에 담당 지정된 영업 건에서, `openCount`와 `staleCount`는 조회 시점의 영업 건에서 직접 낸다.
2. 담당 건이 하나도 없는 사용자는 줄에 나오지 않는다.
3. 담당자 수가 적어 페이지 없이 전부 내린다 `초안`. 정렬은 `claimedCount` 많은 순 → userId.
4. 날 수는 한국 시간 날짜끼리 뺀다. 같은 날 맡고 같은 날 종결하면 0이다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "period": { "from": "2026-07-01", "to": "2026-09-28" },
    "statsUpdatedAt": "2026-09-28T03:00:00Z",
    "staleDays": 30,
    "rows": [
      {
        "userId": "7",
        "name": "홍길동",
        "claimedCount": 4,
        "openCount": 2,
        "closedCount": 2,
        "wonCount": 1,
        "medianDaysToClaim": 1.5,
        "medianDaysToClose": 58.0,
        "medianLeadDays": 39.5,
        "staleCount": 1,
        "contractAmountKrw": 47000000
      },
      {
        "userId": "9",
        "name": "김영희",
        "claimedCount": 2,
        "openCount": 2,
        "closedCount": 0,
        "wonCount": 0,
        "medianDaysToClaim": 2.0,
        "medianDaysToClose": null,
        "medianLeadDays": -5.0,
        "staleCount": 0,
        "contractAmountKrw": 0
      }
    ]
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| period.from / period.to | string | N | 실제로 쓴 기간 |
| staleDays | number | N | `staleCount`에 쓴 기준 일수. 설정값, 기본 30 `초안` |
| rows[].userId / rows[].name | string | N | 담당자 |
| rows[].claimedCount | number | N | 기간 안에 이 사람이 담당 지정한 영업 건 수 |
| rows[].openCount | number | N | 조회 시점에 이 사람이 맡고 있고 결과가 아직 없는 건수(기간과 무관, 규칙 1) |
| rows[].closedCount | number | N | 기간 안에 이 사람이 결과를 기록해 종결한 건수 |
| rows[].wonCount | number | N | 기간 안에 종결한 건 중 `inbodyWon=true`인 건수 |
| rows[].medianDaysToClaim | number | Y | 기사가 피드에 올라온 날부터 담당 지정일까지 날 수의 중앙값. 대상 건이 0이면 null |
| rows[].medianDaysToClose | number | Y | 담당 지정일부터 종결일까지 날 수의 중앙값. 종결된 건만 센다. 종결된 건이 0이면 null |
| rows[].medianLeadDays | number | Y | 나라장터 공고일 − 담당 지정일의 중앙값. 양수면 공고보다 먼저 움직였다. 공고가 확인된 건만 센다. 그런 건이 0이면 null |
| rows[].staleCount | number | N | 종결되지 않았고 마지막 단계 변경(없으면 담당 지정) 뒤 `staleDays`일이 넘은 건수. 조회 시점 기준 |
| rows[].contractAmountKrw | number | N | 성사 건의 `contractAmountKrw` 합(원). 금액을 넣지 않은 건은 빠진다. 서비스에 기록된 계약 금액이다 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | `from`·`to` 형식 오류, `from`이 `to`보다 늦음 |

### 4.32 관리자: 한 담당자의 건별 타임라인 — `GET /admin/reps/{userId}/deals`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/admin/reps/{userId}/deals` |
| 권한 | 관리자(`role=admin`) |
| 설명 | 담당자 한 사람의 영업 건을 단계별 진입일과 함께 본다 |
| 관련 기능 | SIG-34 |

**요청**

| 이름 | 위치 | 필수 | 기본 | 설명 |
|---|---|---|---|---|
| page | query | N | 1 | 1부터 |
| size | query | N | 20 | 1~100 |

**비즈니스 규칙**

1. 그 사람이 담당한 건 전체다(기간 없음). 정렬은 담당 지정 최신순 → id.
2. `stageDates`는 단계 변경 이력(4.18 규칙 7)에서 그 단계에 처음 들어간 날이다. 건너뛴 단계는 null.
3. 상대 담당자 연락처는 싣지 않는다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "user": { "userId": "7", "name": "홍길동" },
    "items": [
      {
        "dealId": "58",
        "signalTitle": "이학수 정읍시장, ‘치유의 숲’ 조성 “진입 도로 개선 방안 적극 검토하라” 주문",
        "orgName": "전북특별자치도 정읍시",
        "publishedAt": "2026-07-05",
        "claimedAt": "2026-07-06T01:20:00Z",
        "stageDates": {
          "assigned": "2026-07-06",
          "contacted": "2026-07-08",
          "meeting": "2026-07-10",
          "quoted": "2026-07-24",
          "awaitingOrder": "2026-08-01",
          "closed": "2026-09-20"
        },
        "closedAt": "2026-09-20T04:30:00Z",
        "noticeDate": "2026-09-02",
        "leadDays": 58,
        "result": { "inbodyWon": false, "orgPurchased": "yes", "purchaseRoute": "bid" },
        "contractAmountKrw": null
      }
    ],
    "page": { "page": 1, "size": 20, "totalItems": 4, "totalPages": 1 }
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| user.userId / user.name | string | N | 담당자 |
| items[].dealId | string | N | 영업 건 id |
| items[].signalTitle | string | N | 원 기사 제목 |
| items[].orgName | string | N | 기관 |
| items[].publishedAt | string | N | 기사 발행일 |
| items[].claimedAt | string | N | 담당 지정 시각 |
| items[].stageDates.assigned / contacted / meeting / quoted / awaitingOrder / closed | string | Y | 그 단계에 처음 들어간 날 `YYYY-MM-DD`. 들어간 적이 없으면 null. `assigned`는 항상 값이 있다 |
| items[].closedAt | string | Y | 결과를 기록한 시각. 종결 전이면 null |
| items[].noticeDate | string | Y | 나라장터 공고일. 공고가 확인되지 않았으면 null |
| items[].leadDays | number | Y | 공고일 − 담당 지정일(날 수). 양수면 공고보다 먼저 움직였다. 공고일이 없으면 null |
| items[].result | object | Y | 결과 요약 `{inbodyWon, orgPurchased, purchaseRoute}`(4.19). 종결 전이면 null |
| items[].contractAmountKrw | number | Y | 인바디 계약 금액(원). 성사가 아니거나 넣지 않았으면 null |
| page.page / size / totalItems / totalPages | number | N | 페이지 정보(3.1절) |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | `page`·`size` 값이 잘못됨 |
| 404 | `USER_NOT_FOUND` | 없는 사용자 |

### 4.33 관리자: 효과 지표 — `GET /admin/impact`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | GET |
| URL | `/api/admin/impact` |
| 권한 | 관리자(`role=admin`) |
| 설명 | 공고보다 얼마나 먼저 움직였는지, 선별로 줄인 확인 시간의 추정, 기록된 계약 금액 |
| 관련 기능 | SIG-35 |

**요청**

| 이름 | 위치 | 필수 | 기본 | 설명 |
|---|---|---|---|---|
| from | query | N | 오늘 − 89일 | 기간 시작 `YYYY-MM-DD` |
| to | query | N | 오늘 | 기간 끝 `YYYY-MM-DD` |

**비즈니스 규칙**

1. **절약 시간은 측정값이 아니라 가정에 기반한 추정이다.** `minutesPerArticle`(기사 1건을 사람이 확인하는 데 드는 분)은 설정값이고 기본 10분은 근거 없는 `초안`이다. 응답에 계산식과 가정값을 함께 싣고, 화면도 둘을 같이 보인다.
2. **`revenue`는 서비스가 만든 수익이 아니라 서비스에 기록된 계약 금액이다.** 이 서비스로 처음 알게 된 건인지는 구분하지 못한다.
3. 계약 금액의 출처는 결과 기록(4.19)의 `contractAmountKrw`뿐이다. 금액을 넣지 않은 성사 건은 `wonCount`에는 들어가고 합계에서는 빠진다.

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "period": { "from": "2026-07-01", "to": "2026-09-28" },
    "statsUpdatedAt": "2026-09-28T03:00:00Z",
    "leadTime": {
      "medianLeadDays": 21.0,
      "dealsBeforeNotice": { "value": 0.667, "count": 2, "total": 3 }
    },
    "screening": {
      "loweredCount": 31,
      "estimatedMinutesSaved": 310,
      "formula": "loweredCount × minutesPerArticle",
      "assumptions": { "minutesPerArticle": 10 }
    },
    "revenue": {
      "wonCount": 1,
      "contractAmountKrw": 47000000,
      "byFacilityType": [
        { "facilityType": "healingForest", "wonCount": 1, "contractAmountKrw": 47000000 }
      ],
      "byMonth": [
        { "month": "2026-09", "wonCount": 1, "contractAmountKrw": 47000000 }
      ]
    }
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| period.from / period.to | string | N | 실제로 쓴 기간 |
| leadTime.medianLeadDays | number | Y | 나라장터 공고일 − 담당 지정일의 중앙값. 대상은 기간 안에 담당 지정됐고 공고가 확인된 건. 그런 건이 0이면 null |
| leadTime.dealsBeforeNotice.value | number | Y | 분자 `count` ÷ 분모 `total`. 분모가 0이면 null |
| leadTime.dealsBeforeNotice.count | number | N | 분자: 공고일보다 먼저 담당 지정된 건수 |
| leadTime.dealsBeforeNotice.total | number | N | 분모: 기간 안에 담당 지정됐고 공고가 확인된 건수 |
| screening.loweredCount | number | N | 기간 안에 피드에 올라온 기사 중 규칙이 내려 보낸(`lowered`) 기사 수 |
| screening.estimatedMinutesSaved | number | N | `loweredCount` × `assumptions.minutesPerArticle`(분). **측정값이 아니라 가정에 기반한 추정이다** |
| screening.formula | string | N | 위 값을 구한 계산식 |
| screening.assumptions.minutesPerArticle | number | N | 기사 1건을 사람이 확인하는 데 든다고 가정한 분. 설정값, 기본 10은 근거 없는 `초안` |
| revenue.wonCount | number | N | 기간 안에 종결된 건 중 `inbodyWon=true`인 건수 |
| revenue.contractAmountKrw | number | N | 위 건의 `contractAmountKrw` 합(원). **서비스가 만든 수익이 아니라 서비스에 기록된 계약 금액이다.** 이 서비스로 처음 알게 된 건인지는 구분하지 못한다 |
| revenue.byFacilityType[].facilityType | string | N | 시설 유형(5절). 성사 건이 있는 유형만 |
| revenue.byFacilityType[].wonCount / contractAmountKrw | number | N | 그 유형의 성사 건수와 금액 합 |
| revenue.byMonth[].month | string | N | 결과를 기록한 달 `YYYY-MM`. 성사 건이 있는 달만 |
| revenue.byMonth[].wonCount / contractAmountKrw | number | N | 그 달의 성사 건수와 금액 합 |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 400 | `INVALID_REQUEST` | `from`·`to` 형식 오류, `from`이 `to`보다 늦음 |

### 4.36 담당자 보류 — `POST /signals/{signalId}/hold`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | POST |
| URL | `/api/signals/{signalId}/hold` |
| 권한 | 로그인 사용자 모두 `초안` |
| 설명 | 지금 연락이나 지켜보기에 있는 기사를 담당자가 보류 탭으로 내린다 |
| 관련 기능 | SIG-37 |

**요청** 본문 없음.

**비즈니스 규칙**

1. 담당자가 정한 단계는 5.1절 규칙보다 먼저 본다. 기사마다 하나만 두고, 보류(이 API)와 올리기(4.37) 중 나중에 한 것이 남는다.
2. 보류한 기사는 `tier`가 `lowered`, `loweredReason`이 `held`, 이유가 "담당자 보류: 이름"이다.
3. 담당자가 지정된 기사도 옮길 수 있고 영업 건은 그대로 남는다 `초안`.
4. 묶음(4.5)의 한 기사를 옮기면 그 기사가 묶음의 카드가 되어 묶음 전체가 그 탭으로 간다.
5. 되돌리기(4.9)로 규칙의 판정으로 돌아간다. 누가 언제 옮겼는지 기록하고 사유는 받지 않는다 `초안`.
6. 관리자 통계(4.25~4.27)는 규칙의 판정만 세므로 담당자가 정한 단계는 반영하지 않는다.
7. 카드의 `overridden`이 true면 담당자가 정한 단계다.

**응답** 200. 4.9와 같은 모양이다.

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `SIGNAL_NOT_FOUND` | 없는 기사 |
| 409 | `SIGNAL_ALREADY_IN_TIER` | 이미 보류 탭에 있는 기사 |

### 4.37 지금 연락으로 올리기 — `POST /signals/{signalId}/promote`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | POST |
| URL | `/api/signals/{signalId}/promote` |
| 권한 | 로그인 사용자 모두 `초안` |
| 설명 | 지켜보기나 보류에 있는 기사를 담당자가 지금 연락으로 올린다 |
| 관련 기능 | SIG-37 |

**요청** 본문 없음.

**비즈니스 규칙**

1. 4.36의 규칙 1, 3~7과 같다.
2. 올린 기사는 `tier`가 `now`, `loweredReason`이 null, 이유가 "담당자가 올림: 이름"이다.
3. 이미 발주됨이나 사후 기사로 보류된 기사도 올릴 수 있다 `초안`. 판단은 사람이 한다.

**응답** 200. 4.9와 같은 모양이다.

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `SIGNAL_NOT_FOUND` | 없는 기사 |
| 409 | `SIGNAL_ALREADY_IN_TIER` | 이미 지금 연락에 있는 기사 |

### 4.34 기사 묶기 — `POST /signals/{signalId}/merge`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | POST |
| URL | `/api/signals/{signalId}/merge` |
| 권한 | 로그인 사용자 모두 `초안` |
| 설명 | 같은 사건을 다룬 기사끼리 한 묶음으로 합친다 |
| 관련 기능 | SIG-36 |

**요청**

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| targetSignalId | string | Y | 합칠 상대 기사 id |

**비즈니스 규칙**

1. `signalId`가 든 묶음의 기사 전부를 `targetSignalId`의 묶음으로 옮긴다. 카드 두 장을 합치면 양쪽에 묶여 있던 기사가 모두 한 묶음이 된다.
2. 사람이 묶은 것은 자동 묶기가 다시 풀지 않는다. 자동 묶기는 새로 분석한 기사 한 건에만 적용한다.
3. 자동으로 묶인 것, 사람이 묶은 것, 사람이 뺀 것을 한 건씩 기록한다(`signal_cluster_edits`: 기사, 사용자, 경로, 시각). 사람이 고친 횟수가 자동 묶기의 품질 지표다(4.26 `clustering`).

**응답** 200

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "signalId": "305",
    "duplicates": [
      { "signalId": "306", "title": "정읍 치유의 숲 8월 준공", "publisher": "예시일보", "publishedAt": "2026-04-13" }
    ]
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| signalId | string | N | 기사 id |
| duplicates[] | object[] | N | 합친 뒤 같은 묶음의 다른 기사(4.5와 같은 모양) |

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `SIGNAL_NOT_FOUND` | 두 기사 중 하나가 없음 |
| 409 | `SIGNAL_ALREADY_CLUSTERED` | 이미 같은 묶음(자기 자신 포함) |

### 4.35 묶음에서 빼기 — `POST /signals/{signalId}/split`

**기본 정보**

| 항목 | 값 |
|---|---|
| Method | POST |
| URL | `/api/signals/{signalId}/split` |
| 권한 | 로그인 사용자 모두 `초안` |
| 설명 | 잘못 묶인 기사 한 건을 묶음에서 뺀다 |
| 관련 기능 | SIG-36 |

**요청** 본문 없음.

**비즈니스 규칙**

1. 그 기사 한 건만 혼자인 새 묶음이 되고 나머지는 그대로 묶여 있다.
2. 뺀 기사는 다시 자동으로 묶이지 않는다. 다만 나중에 들어온 새 기사가 이 기사와 가장 비슷하면 이 기사의 묶음에 들어온다.

**응답** 200. 4.34와 같은 모양이고 `duplicates`는 빈 배열이다.

**오류 응답**

| HTTP | code | 상황 |
|---|---|---|
| 404 | `SIGNAL_NOT_FOUND` | 없는 기사 |
| 409 | `SIGNAL_NOT_CLUSTERED` | 다른 기사와 묶이지 않은 기사 |

### 운영 작업은 HTTP API로 만들지 않는다

뉴스 수집(SIG-20), 규칙 필터(SIG-21), 5청크·주제 유형 추출(SIG-22), 임베딩·유사 사례 계산(SIG-23), 나라장터 공고 수집·조달 대조(SIG-25, SIG-29의 수집 부분), 평가 재실행(SIG-26), 기관명 대응표 수정, 계정 생성·사용 중지는 화면이 없는 내부 배치·스크립트·설정으로 처리한다. 관리자 API(4.25~4.33)는 조회와 문의 처리만 하고 이 작업들을 실행하지 않는다. 이 작업들의 결과는 위 조회 API의 응답(`tier`, `chunks`, `procurement`, `similarCases` 등)으로만 드러난다.

### 4.38 관리자: 기사 적재 현황 — `GET /admin/ingest`

기사 분석(적재)이 돌았는지, 얼마나 걸렸는지, 실패한 기사가 남았는지 본다. 관리자만 호출한다(403 `ADMIN_ONLY`).

```json
{
  "traceId": "0d6f3c2a9b7e4f1a8c5d2e3f4a5b6c7d",
  "data": {
    "windowHours": 24,
    "succeededCount": 11,
    "perHalfHour": 0.23,
    "avgLatencyMs": 9400,
    "failures": [
      { "signalId": "0197a1b2-0000-7000-8000-000000000001", "title": "○○군 치유의 숲 조성 착수", "articleUrl": "https://news.example.com/1", "reason": "ThrottlingException", "attemptCount": 2, "failedAt": "2026-12-18T03:30:12Z" }
    ],
    "recent": [
      { "signalId": "0197a1b2-0000-7000-8000-000000000002", "title": "○○시 보건지소 신축 국비 확보", "latencyMs": 8700, "finishedAt": "2026-12-18T04:00:09Z" }
    ]
  }
}
```

1. 기사 한 건을 분석할 때마다 `signal_ingests` 에 시도 횟수, 걸린 시간(성공), 실패 사유(예외 이름)를 남긴다. 다시 시도하면 횟수를 올리고 마지막 결과로 덮어쓴다.
2. `failures` 는 지금 분석 상태가 `failed` 인 기사다(최근 20건 `초안`). 큐를 두지 않은 시연 구성에서 실패 보관 큐를 대신한다. 다시 넣으면(4.7) 재분석되고 성공하면 목록에서 빠진다.
3. `succeededCount`, `perHalfHour`, `avgLatencyMs` 는 최근 24시간에 성공한 적재 기준이다 `초안`. `perHalfHour` 는 건수를 48로 나눈 값이다.
4. `recent` 는 최근에 성공한 2건이다 `초안`.
5. 이 기록을 두기 전에 적재한 기사와, 원문 수집 단계에서 실패해 기사로 저장되지 않은 주소는 나오지 않는다.

### 4.39 카드 부가 정보 묶음 조회

피드 카드에 붙는 값 가운데 다른 도메인이 가진 것은 그 도메인의 API가 준다. 화면은 피드(4.5)가 준 기사 id로 아래를 한꺼번에 부르고 합쳐서 카드를 그린다. 모두 로그인 사용자면 부를 수 있고, 페이지 없이 `data.items`만 내린다. 같은 이름의 값을 여러 번 적어 묶음을 보낸다(`?signalIds=a&signalIds=b`). 한 번에 1~50개이고, 없거나 형식이 틀리면 400 `INVALID_REQUEST`다.

| Method | Path | 도메인 | 요청 | `items[]` |
|---|---|---|---|---|
| GET | `/comments/counts` | comments | `signalIds` | `{signalId, count}`. 요청한 기사마다 한 줄, 댓글이 없으면 0 |
| GET | `/cases/chunks` | cases | `signalIds` | `{signalId, chunks}`. 요청한 기사마다 한 줄. `chunks`는 `budgetAmount`·`budgetStage`·`need`·`timeline`·`summary`이고 원문 문장 그대로, 기사에 없으면 null |
| GET | `/cases/price-ranges` | cases | `facilityTypes` | `{facilityType, minKrw, maxKrw, caseCount}`. 사례가 있는 시설 유형만 |
| GET | `/deals/owners` | deals | `signalIds` | `{signalId, owner: {userId, name}}`. 담당자가 있는 기사만 |
| GET | `/bids/procurements` | bids | `signalIds` | `{signalId, status, firstNoticeDate, noticeTitle, noticeUrl, orgNoticeCount}`. 조달 대조가 있는 기사만. 없는 기사는 화면이 `notFound`로 본다 |
| GET | `/bids/notices` | bids | `noticeNos` | `{noticeNo, title, noticeUrl}`. 수집된 공고만 |
| GET | `/organizations/departments` | organizations | `keys` | `{organizationId, facilityType, userInput, pastNotice}`. 요청한 키마다 한 줄. 두 값은 `{name, phone, noticeNo}` 또는 null |

기사 한 건의 유사 사례와 유심히 볼 부분은 `GET /cases/similar?signalId=`가 준다(cases).

```json
{
  "traceId": "01JF4T8Q2M7X9K3B5N6P0R1S2V",
  "data": {
    "similarCases": [
      {
        "caseId": "13",
        "title": "청주 '옥화 치유의 숲' 내달 준공…명상공간 등 갖춰",
        "orgName": "충청북도 청주시",
        "publishedAt": "2025-05-27",
        "outcome": "ordered",
        "noticeDate": "2025-06-13",
        "leadDays": 17,
        "budgetKrw": 47000000
      }
    ],
    "watchPoints": [
      { "type": "emptyChunk", "slot": "budgetAmount", "message": "사업비가 기사에 없습니다. 기관에 확인하세요." }
    ]
  }
}
```

| 필드 | 타입 | Null | 설명 |
|---|---|---|---|
| similarCases[].caseId | string | N | 사례 id(4.15로 이동) |
| similarCases[].title / orgName / publishedAt | string | N | 사례 기사 제목, 기관, 발행일 |
| similarCases[].outcome | string | N | 사례의 결과(5절) |
| similarCases[].noticeDate | string | Y | 공고일 |
| similarCases[].leadDays | number | Y | 기사에서 공고까지 걸린 날 수 |
| similarCases[].budgetKrw | number | Y | 공고의 배정 예산(원). 낙찰 금액은 수집하지 않는다 — 확정(2026-12-17) |
| watchPoints[].type | string | N | `emptyChunk` \| `negativeNeighbor` |
| watchPoints[].slot | string | Y | `emptyChunk`일 때 빈 칸 이름(`chunks`의 키) |
| watchPoints[].message | string | N | 화면에 보여 줄 문장 |

**비즈니스 규칙**

1. `similarCases`는 유사도 높은 순 최대 3건이다. **유사도 숫자는 응답에 넣지 않는다.**
2. `watchPoints`는 빈 청크 칸마다 1건(`emptyChunk`), 가장 비슷한 사례가 음성이면 그 사례 제목과 사유(`negativeNeighbor`) 순이다. 빈 칸은 `budgetAmount`·`budgetStage`·`need`·`timeline` 네 칸만 본다(요약 제외). 음성 이웃 문장은 `가장 비슷한 사례 "제목"의 결과는 사후 기사입니다.` 꼴이다 `초안`. 무관 판정("주제 유형이 기타")은 피드의 판정이라 화면이 카드의 `loweredReason`이 `irrelevant`일 때 맨 뒤에 붙인다.
3. `priceRange`는 같은 시설 유형의 과거 공고 금액 범위다 — 확정(2026-12-17). 평가 데이터(`signal_evals`)에서 시설 유형이 같고 공고번호가 있는 건을 찾아, 그 공고(`bid_notices`)의 배정 예산으로 최소·최대·건수를 낸다. 예산이 없는 공고는 세지 않는다. 사례가 없는 시설 유형은 내리지 않고 화면이 금액 범위 없음으로 본다. `partialErrors`는 아직 내리지 않는다(보류).
4. 담당 부서의 `keys`는 `기관id:시설유형` 꼴이다(`organizationId`와 `facilityType`은 4.5 카드의 값, 시설 유형이 없으면 `기관id:`). 담당자 입력과 과거 공고는 같은 기관의 것만 보고, 시설 유형이 같은 줄이 공통 줄보다 먼저다 — 확정(2026-12-17).
5. 화면은 담당 부서를 담당자 입력(`userInput`), 기사 문장(카드의 `articleDepartment`), 과거 공고(`pastNotice`) 순으로 처음 있는 것을 쓴다 — 확정(2026-12-17). 담당자가 고친 값의 신뢰도가 가장 높다. 셋 다 없으면 "부서 미확인"이다. 과거 공고를 쓸 때는 `noticeNo`로 `/bids/notices`를 불러 공고명과 링크를 근거로 보인다. 개인 이름과 이메일은 내리지 않는다.
6. `noticeUrl`은 공고를 수집할 때 나라장터 API가 준 상세 주소(`bid_notices.notice_url`)다 — 확정(2026-12-17). 서버가 주소를 조립하지 않는다.
7. 없는 기사 id는 오류가 아니다. 값이 없는 것으로 답한다.
8. 묶음 조회 하나가 실패하면 화면은 카드 목록을 그리지 않고 다시 시도를 보인다 `초안`.

### 4.40 내부 적재 API — `/internal/articles`

수집 람다와 적재 람다만 부른다. 화면은 쓰지 않는다. nginx를 거쳐 들어오고(분당 60회 제한 `초안`), `X-Internal-Token` 헤더가 서버의 값(SSM `INTERNAL_TOKEN`)과 같아야 한다. 없거나 다르면 401 `UNAUTHORIZED`다. 사용자 토큰으로는 부를 수 없다.

| Method | Path | 요청 | 응답 |
|---|---|---|---|
| POST | `/internal/articles/new-urls` | `{urls}` (최대 600개) | 200 `{urls}`. 아직 저장하지 않은 주소만 |
| POST | `/internal/articles` | `{url}` | 200 `{signalId, title, body, publishedAt, publishedAtKnown}`. 이미 있는 기사거나 원문 수집에 실패하면 `signalId`가 null이고 람다는 그 메시지를 끝낸다 |
| PUT | `/internal/articles/{signalId}/analysis` | `{raw, vectors, publishedAtKnown, latencyMs}` | 204. 분석 값, 청크, 참고 사례, 묶음을 저장하고 조달 대조를 한다 |
| PUT | `/internal/articles/{signalId}/failure` | `{reason}` (100자) | 204. 분석 실패와 사유를 기록한다(4.38에 나온다) |

1. `raw`는 모델 출력 원본이고 `vectors`는 칸별 청크의 임베딩(1024차원, 최대 5개)이다. 서버가 `raw`를 본문과 대조해 다시 정리하므로(본문에 없는 문장은 비운다, 4.7과 같은 규칙) 람다가 보낸 값을 그대로 믿지 않는다. 정리한 청크 수와 임베딩 수가 다르면 400 `INVALID_REQUEST`다.
2. 실패했거나 5분 넘게 분석 중인 기사는 다시 접수된다(4.7과 같은 규칙). SQS가 다시 준 메시지가 이 경로로 재시도된다.
3. `latencyMs`는 람다가 잰 추출과 임베딩 시간이다.

## 5. 판정·enum 계약

### 5.1 tier·loweredReason 결정 규칙

**tier는 발주 가능성이 아니라 지금 움직일 시점인지를 뜻한다.** 가능성은 현재 데이터로 예측할 수 없어 확률·점수 필드를 두지 않는다. 위에서부터 차례로 보고 처음 맞는 줄을 쓴다.

| # | 조건 | tier | loweredReason | 카드에 뜨는 문구(tierReason 예) |
|---|---|---|---|---|
| ① | 주제 유형이 기타(되돌린 기사는 건너뜀) | `lowered` | `irrelevant` | 무관: 주제 유형이 기타 |
| ② | 같은 기관·같은 시설의 공고가 기사 발행일 이전에 있음 | `lowered` | `alreadyOrdered` | 이미 발주됨: 공고 2026-09-02 |
| ③ | 주제 유형이 운영·이용 | `lowered` | `postOpening` | 사후 기사: 운영/이용 |
| ④ | 담당자가 있음 | `watch` | null | 담당자 지정됨: 홍길동 |
| ⑤ | 주제 유형이 개소 알림 | `watch` | null | 개소 직후: 개소 알림 기사 |
| ⑥ | 예상 개소일이 지남 | `watch` | null | 개소일 지남: 예상 개소일 2026-05-31 |
| ⑦ | 예상 개소일까지 6개월 이내 | `now` | null | 개소 예정 2026-08-31(56일 남음), 담당자 없음 |
| ⑧ | 예상 개소일이 6개월보다 멂 | `watch` | null | 개소 예정까지 6개월 넘게 남음 |
| ⑨ | 기사에 시기가 없음 | `watch` | null | 기사에 시기 없음 |

- 기준값 6개월은 설정값이다(배포 없이 변경) — 확정(2026-12-16). "6개월 이내"는 오늘에 6개월을 더한 날짜까지(그날 포함)이고, 없는 날짜는 그 달 말일로 맞춘다. 오늘은 한국 시간 기준이다.
- 문구에는 가운데 점을 쓰지 않는다. 개소 시기는 날짜로 적는다("8월 말" 같은 표현을 서버가 만들지 않는다).
- `lowered`에는 반드시 사유가 붙고, `alreadyOrdered`면 `procurement`에 공고명·공고일·링크가 함께 내려간다.
- 개소 알림 기사는 내려 보내지 않고 `watch`에 두고 문구에 "개소 직후"를 적는다. 사후 기사 규칙 ③은 운영·이용만 해당한다. 단 조달 대조가 "이미 발주됨"이면 ②로 내려간다 — 확정(2026-12-16, PRD 열린 질문 26).
- 예상 개소일이 지난 기사(`daysUntilOpen` 음수)는 내려 보내지 않고 `watch`에 두고 문구에 "개소일 지남"을 적는다 — 확정(2026-12-16).
- ④가 ⑤·⑥보다 앞이라 담당자가 있는 기사의 문구는 "담당자 지정됨"이다 `초안`. 이때도 화면은 `topicType=opening`, `daysUntilOpen<0`으로 "개소 직후"·"개소일 지남"을 표시할 수 있다.
- 발행 뒤 새 공고가 수집되면 `procurement.status`만 `noticePosted`로 바뀌고 tier는 그대로다.

### 5.2 enum

| enum | 값 | 화면 표기 | 비고 |
|---|---|---|---|
| tier | `now` | 지금 연락 | |
| | `watch` | 지켜보기 | |
| | `lowered` | 보류 | 숨기지 않는다 |
| loweredReason | `irrelevant` | 무관 | 4.9로 되돌릴 수 있다 |
| | `alreadyOrdered` | 이미 발주됨 | |
| | `postOpening` | 사후 기사 | 주제 유형이 운영·이용 |
| topicType | `planning` | 계획·조성 | |
| | `opening` | 개소 알림 | 내려가지 않는다. `watch`에 "개소 직후" |
| | `operating` | 운영·이용 | |
| | `other` | 기타 | |
| procurement.status | `alreadyOrdered` | 이미 발주됨 | 같은 시설 공고가 발행일 이전 |
| | `noticePosted` | 공고 게시됨 | 같은 시설 공고가 발행일 이후 |
| | `otherNoticeSameOrg` | 같은 기관의 다른 공고 | 순서를 바꾸지 않는다 |
| | `notFound` | 입찰공고 미확인 | **발주 없음이 아니다.** 수의계약·쇼핑몰 구매는 확인하지 못한다 |
| department.source | `article` | 기사 문장 | |
| | `pastNotice` | 과거 공고 | |
| | `userInput` | 담당자 입력 | |
| | `unknown` | 부서 미확인 | |
| facilityType `초안` | `healingForest` | 치유의숲 | 목록은 현재 데이터셋 값 기준. 확정 필요 |
| | `forestHealingCenter` | 산림치유원 | |
| | `healthLifeCenter` | 건강생활지원센터 | |
| | `residentHealthCenter` | 주민건강센터 | |
| | `fitnessCertCenter` | 체력인증센터 | |
| | `publicHealthCenter` | 보건소 | |
| | `healthcareCenter` | 헬스케어센터 | |
| | `welfareCenter` | 복지관 | |
| | `hospital` | 병원 | |
| | `university` | 대학 | |
| | `other` | 기타 | |
| dealStage | `assigned` | 담당 지정 | 6단계 — 확정(2026-12-16). 담당 지정(4.11) 때의 첫 단계 |
| | `contacted` | 접촉 | |
| | `meeting` | 미팅 | |
| | `quoted` | 제안·견적 | |
| | `awaitingOrder` | 발주 대기 | 공공 영업은 견적 뒤 공고를 기다리는 기간이 길어 둔다 |
| | `closed` | 종결 | 결과가 성공·실패로 갈리므로 마지막은 "종결". 결과 기록(4.19)으로만 된다 |
| orgPurchased | `yes` / `no` / `unknown` | 구매함 / 구매 없음 / 모름 | |
| purchaseRoute | `bid` | 입찰 | `bidNoticeNo` 필수 |
| | `privateContract` | 수의계약 | |
| | `mall` | 쇼핑몰 | |
| | `none` | 구매 없음 | |
| | `unknown` | 모름 | |
| outcome | `ordered` | 발주됨 | 라벨 양성 |
| | `postOpening` | 사후 기사 | 음성·사후기사 |
| | `noNotice` | 공고 미확인 | 음성·발주없음 |
| | `itemMismatch` `초안` | 품목 불일치 | 음성·품목불일치 |
| | `irrelevant` `초안` | 무관 | 라벨 무관 |
| winnerType `초안` | `inbody` | 인바디 계열 | `win_result` 인바디계열 |
| | `otherBrandConfirmed` | 타 브랜드 확정 | 타브랜드확정 |
| | `otherVendorBrandUnknown` | 타 업체(브랜드 미상) | 타업체_브랜드미상 |
| | `failedBid` | 유찰 | 유찰 |
| label | `positive` / `negative` / `irrelevant` | 양성 / 음성 / 무관 | 4.19 응답은 `positive`·`negative`만. `irrelevant`는 관리자 API(4.26, 4.27) |
| negReason | `postOpening` / `noNotice` / `itemMismatch` | 사후기사 / 발주없음 / 품목불일치 | 음성의 사유(4.26 `dataset`) |
| role | `member` | 영업 담당자 | |
| | `admin` | 관리자 | `/admin/*`를 부를 수 있다. 이 문서의 "운영자" 권한 — 확정(2026-12-16) |
| identity.provider | `password` | 아이디·비밀번호 로그인 | 지금은 이것 하나 |
| | `erp` | 사내 ERP | 예약. ERP 연동 뒤 같은 사용자에 추가로 연결된다 |
| inquiry.type `초안` | `bug` / `suggestion` / `other` | 오류 / 제안 / 기타 | |
| inquiry.status `초안` | `open` / `answered` | 미처리 / 처리함 | 4.21로 만들면 `open` |
| errorType `초안` | `missedPreArticle` | 놓친 사전 기사 | 양성인데 내려감 |
| | `wronglyKept` | 잘못 남긴 기사 | 무관·사후 기사인데 내려가지 않음 |
| | `procurementMiss` | 발주 이력 확인 누락 | 양성인데 공고를 못 찾음, 또는 사후 기사인데 "이미 발주됨"을 못 찾음 |

### 5.3 표기 변환

DB 저장값은 영문 snake_case(`already_ordered`, `post_opening` 등, `docs/ERD.dbml`의 enum)이고 API는 camelCase 영문(`alreadyOrdered`)이다. 변환은 표현 계층(응답 직렬화)에서만 하고 저장값은 바꾸지 않는다. 한글 표기는 화면이 5.2절 표대로 붙인다.

## 6. API 목록

| Method | Path | 설명 |
|---|---|---|
| POST | `/auth/login` | 아이디·비밀번호 로그인, Refresh 쿠키와 Access 발급 |
| POST | `/auth/signup` | 회원가입(일반 계정) |
| POST | `/auth/logout` | 로그아웃(Refresh 폐기) |
| GET | `/me` | 내 정보·로그인 확인 |
| GET | `/signals` | 피드 카드 목록 + 탭별 건수 |
| GET | `/signals/{signalId}` | 카드 상세(근거 문장·키워드) |
| GET | `/comments/counts` | 기사별 댓글 수 묶음 조회(4.39) |
| GET | `/cases/chunks` | 기사별 청크 문장 묶음 조회(4.39) |
| GET | `/cases/price-ranges` | 시설 유형별 금액 범위(4.39) |
| GET | `/cases/similar` | 기사의 유사 사례와 유심히 볼 부분(4.39) |
| GET | `/deals/owners` | 기사별 담당자 묶음 조회(4.39) |
| GET | `/bids/procurements` | 기사별 조달 대조 묶음 조회(4.39) |
| GET | `/bids/notices` | 공고 번호로 공고 조회(4.39) |
| GET | `/organizations/departments` | 기관·시설 유형별 담당 부서(4.39) |
| POST | `/signals` | 기사 넣기(분석 접수) |
| GET | `/signals/{signalId}/analysis` | 분석 상태 조회 |
| POST | `/signals/{signalId}/restore` | 무관 되돌리기 |
| PUT | `/signals/{signalId}/department` | 담당 부서 고쳐 적기 |
| POST | `/signals/{signalId}/hold` | 담당자 보류 |
| POST | `/signals/{signalId}/promote` | 지금 연락으로 올리기 |
| POST | `/signals/{signalId}/merge` | 같은 사건 기사 묶기 |
| POST | `/signals/{signalId}/split` | 묶음에서 기사 빼기 |
| POST | `/signals/{signalId}/claim` | 담당 지정(영업 건 생성) |
| GET | `/signals/{signalId}/comments` | 댓글 목록 |
| POST | `/signals/{signalId}/comments` | 댓글 등록 |
| DELETE | `/comments/{commentId}` | 댓글 삭제(본인) |
| GET | `/cases/{caseId}` | 사례 상세(본문·결과) |
| GET | `/deals` | 영업 건 목록 |
| GET | `/deals/{dealId}` | 영업 건 상세 |
| PATCH | `/deals/{dealId}` | 영업 건 수정(담당자) |
| POST | `/deals/{dealId}/result` | 결과 기록·평가 데이터 환류 |
| GET | `/users/{userId}` | 담당자 프로필 |
| POST | `/inquiries` | 문의하기 |
| PUT | `/signals/{signalId}/marks` | 관심·저장 표시 |
| POST | `/auth/token/refresh` | Access 토큰 재발급 |
| GET | `/admin/overview` | 관리자: 대시보드 머리 숫자 |
| GET | `/admin/evaluation` | 관리자: 판정 품질 지표 |
| GET | `/admin/evaluation/errors` | 관리자: 규칙이 틀린 기사 목록 |
| GET | `/admin/inquiries` | 관리자: 문의 목록 |
| GET | `/admin/inquiries/{inquiryId}` | 관리자: 문의 상세 |
| PATCH | `/admin/inquiries/{inquiryId}` | 관리자: 문의 상태·내부 메모 수정 |
| GET | `/admin/reps` | 관리자: 담당자별 처리 현황 |
| GET | `/admin/reps/{userId}/deals` | 관리자: 한 담당자의 건별 타임라인 |
| GET | `/admin/impact` | 관리자: 효과 지표 |

예약: ERP가 호출할 내부 API(`/internal`, 4.24)는 아직 만들지 않아 이 목록에 넣지 않았다.

## 7. 에러 코드

| code | HTTP | 상황 |
|---|---|---|
| `INVALID_REQUEST` | 400 | 형식·필수 값·enum·길이 오류. `details.field`에 문제 필드 |
| `CONTACT_REQUIRES_MEETING` | 400 | 미팅이 잡히지 않은 건에 상대 연락처를 보냄 |
| `BID_NOTICE_NO_REQUIRED` | 400 | 구매 경로가 입찰인데 공고번호 없음 |
| `UNAUTHORIZED` | 401 | Access 토큰 없음·서명 불일치 |
| `TOKEN_EXPIRED` | 401 | Access 토큰 만료. 클라는 4.23으로 재발급받아 다시 보낸다 |
| `INVALID_CREDENTIALS` | 401 | 아이디가 없거나 비밀번호가 틀림(4.1) |
| `REFRESH_TOKEN_INVALID` | 401 | Refresh 토큰 없음·만료·폐기·재사용 감지(4.23). 다시 로그인해야 한다 |
| `FORBIDDEN` | 403 | 권한 없음(본인 댓글·본인 담당 건이 아님) |
| `ADMIN_ONLY` | 403 | `role`이 `admin`이 아닌 사용자가 `/admin/*`를 부름 |
| `ACCOUNT_NOT_ALLOWED` | 403 | 접근 허용 판정에서 걸린 계정(4.1, 4.23) |
| `SIGNAL_NOT_FOUND` | 404 | 없는 기사 |
| `COMMENT_NOT_FOUND` | 404 | 없는 댓글 |
| `CASE_NOT_FOUND` | 404 | 없는 사례 |
| `DEAL_NOT_FOUND` | 404 | 없는 영업 건 |
| `USER_NOT_FOUND` | 404 | 없는 사용자 |
| `INQUIRY_NOT_FOUND` | 404 | 없는 문의 |
| `SIGNAL_ALREADY_CLAIMED` | 409 | 이미 담당자가 있는 기사 |
| `VERSION_CONFLICT` | 409 | 읽은 뒤 다른 요청이 먼저 고친 영업 건·문의. `details.currentVersion`(2.4 동시 수정) |
| `SIGNAL_DUPLICATE` | 409 | 이미 등록된 기사 주소. `details.signalId` |
| `SIGNAL_NOT_RESTORABLE` | 409 | 무관으로 내려간 기사가 아님 |
| `SIGNAL_ALREADY_IN_TIER` | 409 | 이미 그 탭에 있는 기사를 옮김(4.36, 4.37) |
| `SIGNAL_ALREADY_CLUSTERED` | 409 | 이미 같은 묶음인 기사를 묶음(4.34) |
| `SIGNAL_NOT_CLUSTERED` | 409 | 묶이지 않은 기사를 묶음에서 뺌(4.35) |
| `ORGANIZATION_NOT_IDENTIFIED` | 409 | 기관을 찾지 못한 기사에 부서를 적음(4.10) `초안` |
| `ARTICLE_FETCH_FAILED` | 422 | 기사 본문 수집 실패 |
| `RATE_LIMITED` | 429 | 분당 상한 초과. `Retry-After` 헤더 |
| `INTERNAL_ERROR` | 500 | 서버 오류 |
| `ANALYSIS_FAILED` | 200(본문) | 4.8의 `data.error.code`. HTTP 오류가 아니라 분석 작업의 실패 상태 |

## 8. 협의 포인트

| # | 항목 | 내용 |
|---|---|---|
| ① | 인증 방식 | JWT를 쓰고 서명용 개인키·검증용 공개키를 AWS SSM Parameter Store에 두는 것, 사용자와 로그인 수단을 분리하는 것은 확정(2026-12-16). 남은 초안(2.3절 6~10, PRD 열린 질문 30): RS256과 `kid`, SSM 경로 이름과 다시 읽는 주기, Access 15분·Refresh 14일, Refresh 쿠키의 교체·해시 저장·경로 제한, claims 범위, Refresh 폐기로 차단(최대 15분 지연), 콜백 뒤 프런트가 4.23을 부르는 흐름, 쿠키를 쓰는 재발급·로그아웃의 `Origin` 검사 |
| ② | 접근 허용 범위 | 회사 도메인 vs 초대 이메일 목록(PRD 열린 질문 1). 판정을 한 곳에서 하는 것은 확정(2026-12-16). 허용되지 않은 계정의 콜백 처리(로그인 화면으로 리다이렉트 + `error` 파라미터)는 초안. 허용에서 빠진 계정을 재발급 때 403으로 거르고 이미 받은 Access는 만료까지 두는 것도 초안 |
| ③ | 식별자 형식 | 정수 id vs ULID. 문서는 문자열로만 표기했다. 사례(`caseId`)는 `signal_eval.id`를 그대로 쓸지 포함 |
| ④ | 영업 단계 enum | 확정(2026-12-16): 6단계(`assigned`~`closed`, PRD 열린 질문 8). 결과는 어느 단계에서든 입력할 수 있고 저장하면 `closed`가 된다. 남은 초안: 단계 건너뛰기·되돌리기 허용, `PATCH`로는 `closed`를 못 넣고 종결된 건의 단계를 못 바꾸는 것(4.18 규칙 6) |
| ⑤ | 기사 분석 비동기 방식 | 폴링(초안, 2초) vs SSE. 본문 수집을 접수 시점에 동기로 해서 422를 바로 주는 것, 실패한 기사를 같은 id로 재분석하는 것도 초안 |
| ⑥ | 본문 전체 저장·제공의 저작권 | `GET /cases/{caseId}`의 `body`. PRD 열린 질문 20. 안 되면 `body` 대신 발췌 문장 배열로 바꾼다 |
| ⑦ | 공고 담당자 연락처 제공 범위 | `department.phone`은 부서 대표 번호만, 이름·이메일은 공고 링크(`sourceUrl`)로 대신(PRD 열린 질문 22의 가정). `PUT /department`에 개인 연락처를 못 넣게 한 것도 같은 가정 |
| ⑧ | `지금 연락` 기준 6개월 | 확정(2026-12-16): 예상 개소일까지 6개월 이내, 설정값(PRD 열린 질문 25). 예상 개소일이 지난 기사(`daysUntilOpen` 음수)는 `watch`에 "개소일 지남"으로 둔다 |
| ⑨ | 개소 알림 기사의 tier | 확정(2026-12-16): `watch`에 두고 "개소 직후" 표시(PRD 열린 질문 26). 사후 기사 규칙은 운영·이용만 해당하고, 이미 발주됐으면 내려간다. 남은 초안: 담당자가 있으면 문구가 "담당자 지정됨"이 되는 순서(5.1절 ④가 ⑤·⑥보다 앞) |
| ⑩ | 결과 재입력 시 평가 데이터 갱신 규칙 | 초안: 행 수는 그대로, 기존 행을 새 값으로 고침. `yes` → `no`로 바뀌면 행을 지울지 운영자 확인 대상으로 둘지 미정. "구매 없음"을 바로 넣지 않고 관찰 종료일 뒤 운영자 확인 후 반영하는 것은 확정(2026-12-16, PRD 열린 질문 12). `unknown`을 같이 다루는 것, 수의계약·쇼핑몰 양성 처리와 컬럼 추가(열린 질문 2·3)는 가정 |
| ⑪ | 결과 값의 조합 규칙 | `inbodyWon`·`orgPurchased`·`purchaseRoute`의 허용 조합(4.19 규칙 3)은 초안. `win_result`(타브랜드확정/브랜드미상/유찰)를 담당자가 입력할지 운영자가 채울지도 미정 |
| ⑫ | 무관 되돌리기 범위·권한 | 초안: `irrelevant`만 되돌릴 수 있고 로그인 사용자 누구나 가능. 이미 발주됨·사후 기사 판정이 틀렸을 때 고치는 경로는 없다(운영자가 DB로) |
| ⑬ | 담당 지정 범위 | 확정(2026-12-16): 내려간 기사도 맡을 수 있다. 규칙이 틀릴 수 있고, 담당자가 살린 건이 규칙을 고칠 근거가 된다. 담당 변경·해제 API는 없다(PRD 열린 질문 11, 가정) |
| ⑭ | 관심·저장 API (후순위 — Could) | `PUT /signals/{signalId}/marks`, 카드의 `myMarks`, 피드의 `saved=true`는 모두 초안. 관심과 저장이 다른 기능인지부터 미확정(PRD 열린 질문 18) |
| ⑮ | 카드 부분 실패 표현 | 과거 공고 금액을 못 불러올 때 `priceRange:null` + `partialErrors`로 알리고 `GET /signals/{signalId}`로 다시 시도(초안). 별도 엔드포인트로 뺄지 |
| ⑯ | 담당 부서 추가 필드 | `department.sourceUrl`, `referenceDeptTypes`(같은 시설 유형의 발주 부서 종류)는 SIG-30 수용 기준을 채우려고 더한 초안 |
| ⑰ | facilityType 목록 | 현재 데이터셋의 값으로 만든 초안. 저장값이 자유 문자열이라 목록·영문 표기 확정 필요 |
| ⑱ | 유사 사례 outcome | PRD는 발주됨/사후 기사/공고 미확인 3종만 적었다. 데이터셋에는 품목불일치·무관 사례도 있어 `itemMismatch`·`irrelevant`를 더했다(초안). 무관 사례도 참고 사례에 포함한다 — 확정(2026-12-17) |
| ⑲ | 영업 건 목록 `status` | `open`/`closed`/`all`(기본 `open`)은 초안. 프로필 숫자와 영업 진행 화면 건수를 같은 기준으로 맞추려고 넣었다 |
| ⑳ | 연락처 처리 | 미팅을 "안 잡힘"으로 바꾸면 저장된 연락처를 지우는 것은 초안. 열람 범위(담당자·운영자)와 종결 후 1년 삭제는 PRD 열린 질문 10 |
| ㉑ | 제약 값 | 목록 페이지네이션은 확정(2026-12-16): 오프셋 통일(`page`·`size`, 기본 20, 1~100). 길이 상한(댓글 외), 레이트리밋 수치, 댓글 정렬(오래된 순), 프로필에서 이메일 비공개, 문의 `type`은 모두 초안 |
| ㉒ | 사내 ERP 연동 | ERP가 제공하는 방식이 통합 로그인(OIDC/SAML)인지 직원 조회 API인지(PRD 열린 질문 27). 지금 계정과 ERP 계정을 무엇으로 짝지을지(사번으로 추정, 열린 질문 28). 연동 뒤에도 아이디·비밀번호 로그인을 남길지(열린 질문 29). 내부 API(`/internal`, 4.24)의 경로·스키마·서비스 간 인증 방식은 ERP 사양을 안 뒤 정한다 |
| ㉓ | 공개키 전달 방법 | 다른 내부 시스템(ERP 등)이 토큰을 검증할 공개키를 어떻게 받는가: SSM 읽기 권한 부여 vs `/internal/jwks` 제공(PRD 열린 질문 31) |
| ㉔ | API 버저닝 | 확정(2026-12-16): 화면용 API(`/api`)는 버전을 두지 않는다. 단 ERP 등 다른 내부 시스템이 호출하게 될 `/internal`은 우리 프런트와 배포 주기가 다르므로 연동 시점에 버전 필요 여부를 다시 정한다 |
| ㉕ | 관리자 권한 | 확정(2026-12-16): `role`은 `member`/`admin` 하나로 합치고 기존 "운영자" 권한은 `admin`으로 본다. 관리자를 누구로 할지(PRD 열린 질문 34), 지정을 설정값·DB 직접 수정으로 하는 것도 초안. ERP 연동 뒤에는 ERP 권한을 따른다 |
| ㉖ | 집계 기간의 기준 | `from`·`to`가 무엇의 날짜인지(기사는 피드에 올라온 날, 영업 건은 담당 지정일, 종결·계약은 결과 기록일)는 초안. 판정 품질(4.26, 4.27)의 기간은 확정(2026-12-16): 최근 1년 누적(`from`·`to` 기본값이 오늘로부터 1년 전 ~ 오늘). 기준일도 확정(2026-12-16): 결과 확정일(`confirmedAt`, `signal_eval.confirmed_at`, PRD 열린 질문 36). 기존 79건의 확정일은 일괄 2026-12-16이라 첫 1년 동안은 79건이 모두 창 안에 들어온다. `lowSample` 기준 30건은 초안. 담당자별 현황(4.31)은 담당자 수가 적어 페이지 없이 전부 내린다(초안) |
| ㉗ | 절약 시간 추정 | `estimatedMinutesSaved`는 측정값이 아니라 가정에 기반한 추정이다. `minutesPerArticle` 기본 10분은 근거 없는 초안(PRD 열린 질문 32). 내려간 기사를 담당자가 실제로 안 읽었는지는 확인하지 못한다. 화면에 가정값과 계산식을 함께 보여야 한다 |
| ㉘ | 정체 기준 30일 | `staleCount`의 30일은 초안(PRD 열린 질문 33). 발주 대기 단계는 원래 오래 머무는 단계라 단계별 기준이 필요할 수 있다 |
| ㉙ | 문의 처리 범위 | 문의자에게 답장 메일을 보내는 기능은 넣지 않았다(초안). 상태는 `open`/`answered` 둘뿐이고 되돌릴 수 있게 했다. 문의자 이메일은 내리지 않는다(사용자 표에 이메일이 없다) |
| ㉚ | 계약 금액 | `contractAmountKrw`를 담당자가 선택 입력하게 한 것, 담당자 본인·관리자만 보게 한 것은 초안(PRD 열린 질문 35). 수익 지표는 이 서비스로 처음 알게 된 건인지 구분하지 못한다. 서비스가 만든 수익이 아니라 서비스에 기록된 계약 금액이다 |
| ㉛ | 판정 품질 지표의 정의 | `loweredPrecision`의 "맞음"을 라벨 무관 또는 음성·사후기사로 본 것(품목불일치·발주없음은 틀림으로 셈), 오판 유형 3종, `runs` 최근 10건은 초안. 선행 일수의 기준 공고일을 `procurement.firstNoticeDate`(조달 대조가 찾은 같은 시설의 가장 이른 공고일)로 하는 것은 확정(2026-12-16) |

## 9. 변경 이력

| 일자 | 내용 | 작성자 |
|---|---|---|
| 2026-12-16 | 초안 | 이주한 |
| 2026-12-16 | 영업 6단계·결과 입력 시점·개소 알림/개소일 지남 처리 확정, 인증을 사용자-로그인 수단 분리 구조로 개정(ERP 연동 대비) | 이주한 |
| 2026-12-16 | 인증을 JWT로 변경(키는 AWS SSM Parameter Store), Access 토큰 재발급 API 추가, CSRF 토큰 삭제, 목록 페이지네이션 오프셋 통일, 버저닝 제거 | 이주한 |
| 2026-12-16 | 관리자 대시보드 API 9개 추가(4.25~4.33), `role`을 `member`/`admin`으로 변경, 결과 기록에 `contractAmountKrw` 추가, 단계 변경 이력 저장 규칙 추가. 역할 `member`/`admin` 확정, 판정 품질 API를 최근 1년 누적으로 변경(`period`·`sampleSize`·`lowSample` 추가), 선행 일수의 기준 공고일 확정. 판정 품질 API의 기간 기준일을 결과 확정일(`confirmedAt`)로 확정하고 예시 값을 79건 기준으로 되돌림 | 이주한 |
| 2026-12-17 | 영업 건 수정·결과 기록·문의 처리에 낙관 락(`version`, 409 `VERSION_CONFLICT`) 추가 | 이주한 |
| 2026-12-17 | 기사 넣기(4.7)·분석 상태 조회(4.8) 구현에 맞춰 주소 길이 1,000자, 수집 실패 조건, 멈춘 분석 재접수, 발행일 정하는 순서 추가. 추출 모델 Claude Sonnet 4.6 확정 | 이주한 |
| 2026-12-17 | 기사 넣기(4.7)의 분석 끝에 조달 대조를 붙임 | 이주한 |
| 2026-12-17 | 사용자별 분당 상한 적용: 기사 넣기 5, 댓글 20, 문의 3(초안) | 이주한 |
| 2026-12-18 | 중복 기사 묶음 추가: 피드 카드 `duplicates`, 기사 묶기(4.34), 묶음에서 빼기(4.35), 자동 묶기 기준(초안) | 이주한 |
| 2026-12-18 | 회원가입(4.2) 추가. 일반 계정만 만들고 관리자 계정은 스크립트 유지 | 이주한 |
| 2026-12-18 | 탭 이름 "내려간 것"을 "보류"로 변경(API 값 `lowered`는 유지), 담당자 보류(4.36)와 `loweredReason` `held` 추가, 다시 올리기(4.9) 대상에 `held` 추가 | 이주한 |
| 2026-12-18 | 지금 연락으로 올리기(4.37) 추가, 보류와 함께 "담당자가 정한 단계"로 통합, 카드에 `overridden` 추가, 오류 코드 `SIGNAL_NOT_HOLDABLE`을 `SIGNAL_ALREADY_IN_TIER`로 변경 | 이주한 |
| 2026-12-18 | 묶기와 빼기 기록(`signal_cluster_edits`)과 판정 품질의 `clustering` 추가. 기사 넣기에 nginx 분당 5회 제한(IP, 토큰 각각) | 이주한 |
| 2026-12-18 | 관리자 적재 현황 `GET /admin/ingest` 추가(`signal_ingests`) | 이주한 |
| 2026-12-18 | 피드 카드를 도메인별로 나눔: 카드(4.5, 4.6)에서 `chunks`·`procurement`·`department`·`priceRange`·`owner`·`commentCount`·`watchPoints`·`similarCases`를 빼고 `organizationId`·`articleDepartment`를 추가, 묶음 조회 8개(4.39) 추가, 부서 고쳐 적기(4.10) 응답을 `{signalId, name, phone}`으로 변경. 운영에서 스웨거를 끔 | 이주한 |
| 2026-12-18 | 내부 적재 API(4.40) 추가: 수집 람다와 적재 람다가 nginx를 거쳐 부른다. 기사 넣기(4.7)의 중복 확인을 원문 수집보다 앞으로 옮김 | 이주한 |
