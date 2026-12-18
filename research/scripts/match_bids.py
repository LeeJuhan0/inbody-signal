"""조달 대조: 기사(signal_eval)의 기관이 체지방측정기·종합체력진단장비 공고를 냈는지 bids_api.csv에서 찾는다.
python3 research/scripts/match_bids.py  → schema.sql의 bid_notice / bid_match 구간을 다시 쓰고 결과를 출력한다."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "research" / "data"
import csv, re, sqlite3
from collections import Counter

import backfill_predicted

BEGIN, END = "-- >>> 조달 대조 (match_bids.py가 생성. 손으로 고치지 말 것)\n", "-- <<< 조달 대조\n"
DDL = """CREATE TABLE bid_notice (            -- 나라장터 OpenAPI 입찰공고 수집분(품목번호 조회)
  bid_notice_no TEXT PRIMARY KEY,      -- 공고번호-차수
  notice_date   TEXT NOT NULL,
  title         TEXT NOT NULL,
  notice_org    TEXT,                  -- 공고기관
  demand_org    TEXT,                  -- 수요기관
  product_name  TEXT,
  budget_krw    INTEGER,
  kind          TEXT                   -- 일반/변경/취소/재공고
);
CREATE TABLE bid_match (             -- 기사 ↔ 같은 기관 공고. 한 쌍에 한 행
  signal_eval_id INTEGER NOT NULL REFERENCES signal_eval(id),
  bid_notice_no  TEXT NOT NULL REFERENCES bid_notice(bid_notice_no),
  timing         TEXT NOT NULL CHECK (timing IN ('발행일 이전','발행일 이후')),
  same_facility  INTEGER NOT NULL CHECK (same_facility IN (0,1)),   -- 공고명에 기사의 시설이 보이는가(이름 비교)
  matched_on     TEXT NOT NULL,        -- 시설이 같다고 본 근거 단어(없으면 빈 문자열)
  PRIMARY KEY (signal_eval_id, bid_notice_no)
);
CREATE VIEW bid_status AS            -- 기사별 조달 대조 결과(카드에 뜨는 값)
SELECT e.id AS signal_eval_id,
  CASE WHEN sum(m.same_facility AND m.timing='발행일 이전') > 0 THEN '이미 발주됨'
       WHEN sum(m.same_facility) > 0 THEN '공고 게시됨'
       WHEN count(m.bid_notice_no) > 0 THEN '같은 기관의 다른 공고'
       ELSE '입찰공고 미확인' END AS status,
  min(CASE WHEN m.same_facility THEN n.notice_date END) AS first_notice_date,
  count(m.bid_notice_no) AS org_notice_count
FROM signal_eval e LEFT JOIN bid_match m ON m.signal_eval_id = e.id LEFT JOIN bid_notice n ON n.bid_notice_no = m.bid_notice_no
GROUP BY e.id;
"""
FAC = {"치유의숲": "치유의\\s?숲|치유센터", "산림치유원": "치유원", "건강생활지원센터": "건강생활지원", "체력인증센터": "체력인증",
       "주민건강센터": "건강센터|다목적", "헬스케어센터": "헬스케어|스마트\\s?경로당", "보건소": "보건소|보건지소", "복지관": "복지관"}
# 나라장터는 지난 공고에도 지금의 기관 이름을 준다. 이름이 바뀐 기관은 여기에 적는다.
ALIAS = {"광주광역시": "전남광주통합특별시", "전라남도": "전남광주통합특별시"}
# ponytail: 일반어 목록은 67건에서 본 것만. 기사가 늘면 기관 코드 대응표로 바꾼다.
GENERIC = set("조성 구축 개소 개관 준공 착공 건립 사업 센터 구입 구매 운영 장비 기자재 관련 예정 추진 시민 지역 건강 체력 측정".split())
norm = lambda s: re.sub(r"\s+", "", s or "")
q = lambda v: "NULL" if v in (None, "") else str(v) if isinstance(v, int) else "'" + str(v).replace("'", "''") + "'"


def same_org(article_org, n):
    names = {norm(article_org)} | {norm(article_org.replace(old, new)) for old, new in ALIAS.items()} if article_org else set()
    top = norm(article_org.split()[0]) if article_org and " " in article_org else ""   # 시·도 이름만으로는 같은 기관이 아니다
    return any(a in o or (len(o) >= 4 and o != top and o not in ALIAS.values() and o in a) for a in names if a for o in (norm(n["dminsttNm"]), norm(n["ntceInsttNm"])) if o)


def facility_hit(e, title):
    """공고명에 기사의 시설이 보이는가. 시설 유형 단어 → 기사 제목의 고유한 단어 순으로 본다."""
    m = re.search(FAC[e["facility_type"]], title) if e["facility_type"] in FAC else None
    if m:
        return m.group()
    org = norm(e["org_name"])
    if org and org in norm(title):          # 기관 자체가 시설인 경우(병원 등)
        return e["org_name"]
    for w in re.findall(r"[가-힣A-Za-z]{3,}", e["article_title"]):
        if w not in GENERIC and w not in org and w in norm(title):
            return w
    return ""


def main():
    src = backfill_predicted.strip(open(DATA / "schema.sql", encoding="utf-8").read())
    if BEGIN in src:
        src = src[:src.index(BEGIN)] + src[src.index(END) + len(END):]
    con = sqlite3.connect(":memory:"); con.row_factory = sqlite3.Row; con.executescript(src)
    arts = con.execute("select * from signal_eval order by id").fetchall()
    notices = {}
    for r in csv.DictReader(open(DATA / "bids_api.csv", encoding="utf-8-sig")):
        if r["bidNtceNo"]:
            notices.setdefault(f'{r["bidNtceNo"]}-{r["bidNtceOrd"]}', r)

    n_sql = [f"({q(k)}, {q(r['bidNtceDt'][:10])}, {q(r['bidNtceNm'])}, {q(r['ntceInsttNm'])}, {q(r['dminsttNm'])}, "
             f"{q(r['dtilPrdctClsfcNoNm'])}, {q(int(float(r['asignBdgtAmt'])) if r['asignBdgtAmt'] else None)}, {q(r['ntceKindNm'])})"
             for k, r in sorted(notices.items())]
    m_sql = []
    for e in arts:
        for k, r in sorted(notices.items()):
            if same_org(e["org_name"], r):
                hit = facility_hit(e, r["bidNtceNm"])
                timing = "발행일 이전" if r["bidNtceDt"][:10] < e["published_at"] else "발행일 이후"
                m_sql.append(f"({e['id']}, {q(k)}, {q(timing)}, {int(bool(hit))}, {q(hit) if hit else chr(39) * 2})")
    block = (BEGIN + DDL + "INSERT INTO bid_notice VALUES\n" + ",\n".join(n_sql) + ";\n"
             + ("INSERT INTO bid_match VALUES\n" + ",\n".join(m_sql) + ";\n" if m_sql else "") + END)
    open(DATA / "schema.sql", "w", encoding="utf-8").write(src.rstrip("\n") + "\n\n" + block)

    con = sqlite3.connect(":memory:"); con.row_factory = sqlite3.Row
    con.executescript(open(DATA / "schema.sql", encoding="utf-8").read())
    rows = con.execute("""select e.id, e.label, coalesce(e.neg_reason,'') r, e.org_name, e.published_at, e.bid_notice_no, s.status,
                          s.first_notice_date, s.org_notice_count from signal_eval e join bid_status s on s.signal_eval_id=e.id""").fetchall()
    print(f"공고 {len(notices)}건, 기사 {len(rows)}건, 짝 {len(m_sql)}행\n")
    tab = Counter((f"{x['label']} {x['r']}".strip(), x["status"]) for x in rows)
    for (lab, st), n in sorted(tab.items()):
        print(f"  {lab:12s} → {st:14s} {n}")
    want = {"양성": "공고 게시됨", "음성 사후기사": "이미 발주됨"}
    print("\n기대와 다른 기사:")
    for x in rows:
        w = want.get(f"{x['label']} {x['r']}".strip(), None)
        if (w and x["status"] != w) or (not w and x["status"] in ("이미 발주됨", "공고 게시됨")):
            print(f"  id {x['id']} {x['label']} {x['r']} | {x['org_name']} | 발행 {x['published_at']} | {x['status']} | 기관 공고 {x['org_notice_count']}건 | 정답 공고 {x['bid_notice_no'] or '-'}")
    # 자기 점검: 양성의 정답 공고가 '시설 같음'으로 잡혔는가
    ok = con.execute("""select count(*) from signal_eval e join bid_match m on m.signal_eval_id=e.id and m.bid_notice_no=e.bid_notice_no
                        where e.label='양성' and m.same_facility=1""").fetchone()[0]
    print(f"\n양성 {sum(x['label'] == '양성' for x in rows)}건 중 정답 공고를 같은 시설로 찾은 것: {ok}건")
    backfill_predicted.main()


if __name__ == "__main__":
    main()
