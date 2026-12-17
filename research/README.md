# research

서비스를 만들기 전에 가설을 확인하려고 모은 데이터와 스크립트다. 서비스 코드(`app/`)는 이 폴더를 가져오지 않는다.

```
research/
  data/          # 평가 데이터와 수집 원본
  scripts/       # 수집, 조달 대조, 평가, 분석
  screenshots/   # 평창 사례의 기사와 나라장터 화면
```

## data

| 파일 | 내용 | 만드는 스크립트 |
|---|---|---|
| `schema.sql` | 평가 데이터 79건(`signal_eval`), 청크, 조달 대조 결과, 당시 판정 | 손으로 쓴 부분과 `match_bids.py`, `backfill_predicted.py` 가 다시 쓰는 구간 |
| `bids_api.csv` | 나라장터 OpenAPI 입찰공고 | `collect.py api` |
| `bids.csv`, `awards.csv` | 집계 사이트에서 읽은 공고와 낙찰 | `collect.py` |
| `cases.csv` | 초기에 손으로 모은 사례 | 없음 |
| `embeddings_*.json` | 청크 임베딩 캐시 | `evaluate.py` |

## scripts

저장소 루트에서 실행한다. 경로는 스크립트가 스스로 찾는다.

| 순서 | 명령 | 하는 일 |
|---|---|---|
| 1 | `python3 research/scripts/collect.py api` | 입찰공고 수집. `.env` 의 `DATA_GO_KR_KEY` 필요 |
| 2 | `python3 research/scripts/match_bids.py` | 기사와 공고 대조, `schema.sql` 의 해당 구간 갱신. 끝에 `backfill_predicted.py` 를 부른다 |
| 3 | `python3 research/scripts/evaluate.py tfidf` | 유사 사례 검색 평가. 모델 이름을 주면 그 임베딩으로 평가 |
| 4 | `poetry run python -m scripts.import_research_dataset` | `schema.sql` 의 평가 데이터 79건, 청크와 임베딩, 입찰공고를 서비스 DB 로 옮긴다. 다시 돌려도 이미 있는 행은 건너뛴다 |
| 4 | `python3 research/scripts/analyze.py` | 메타데이터와 발주 여부의 상관분석 |
