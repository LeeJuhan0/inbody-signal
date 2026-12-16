"""체성분분석기 공공 입찰·낙찰 수집 (출처: centralbid.co.kr, 나라장터 집계 사이트).
실행: python3 research/scripts/collect.py  ->  awards.csv, bids.csv
집계 사이트 HTML 파싱(기본)과 나라장터 OpenAPI(`python3 research/scripts/collect.py api [시작일] [종료일]`, .env의 DATA_GO_KR_KEY 필요) 두 경로.
ponytail: 집계 사이트 쪽은 구조가 바뀌면 깨짐. 낙찰정보 API(15129397)까지 신청되면 삭제.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "research" / "data"
import csv, html, re, subprocess, sys

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/126 Safari/537.36"
BASE = "https://centralbid.co.kr/goods/"
START, END = "2020-01-01", "2026-12-31"
# (검색 기준, 검색어)
QUERIES = [("title", "체성분"), ("title", "체지방"), ("title", "인바디"), ("winner_name", "인바디")]


def fetch(kind, field, kw, date_field):
    args = ["curl", "-s", "-m", "40", "-A", UA, "-G", BASE + kind]
    for k, v in [("date_field", date_field), ("date_start", START), ("date_end", END),
                 ("search_field", field), ("keyword", kw), ("limit", "100")]:
        args += ["--data-urlencode", f"{k}={v}"]
    return subprocess.run(args, capture_output=True, text=True).stdout


def text(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


def rows(page):
    for tr in re.findall(r"<tr data-notice-row>.*?</tr>", page, flags=re.S):
        cells = re.findall(r"<td.*?</td>", tr, flags=re.S)
        title = text(re.search(r"<strong>(.*?)</strong>", tr, flags=re.S).group(1))
        no = text(re.search(r'class="notice-number">(.*?)</div>', tr, flags=re.S).group(1))
        badges = "|".join(re.findall(r'data-full-text="([^"]+)"\s*>[^<]{1,6}</span>', cells[2]))
        yield no, title, badges, [text(c) for c in cells[3:]]


def collect(kind, date_field, header, queries):
    seen, out = set(), []
    for field, kw in queries:
        page = fetch(kind, field, kw, date_field)
        n = 0
        for no, title, badges, rest in rows(page):
            n += 1
            if no not in seen:
                seen.add(no)
                out.append([no, title, badges, *rest, f"{field}:{kw}"])
        print(f"{kind} {field}={kw}: {n}건", file=sys.stderr)
        if n >= 100:
            print("  ponytail: 100건 상한 도달, 기간을 나눠 다시 조회 필요", file=sys.stderr)
    with open(DATA / f"{kind}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(out)
    return out


# ── 나라장터 OpenAPI (data.go.kr) ─────────────────────────────────────────
# 품목번호로 입찰공고를 조회. 한 번에 7일까지만 조회 가능(넘으면 resultCode 07), 개발계정 하루 1,000회.
API = "https://apis.data.go.kr/1230000/ad/BidPublicInfoService02/getBidPblancListInfoThngPPSSrch02"
PRODUCTS = {"4218270501": "체지방측정기", "4921189001": "종합체력진단장비", "4921180901": "신장체중계"}
API_COLS = ["bidNtceNo", "bidNtceOrd", "bidNtceDt", "bidNtceNm", "ntceInsttNm", "dminsttNm", "asignBdgtAmt", "presmptPrce",
            "prdctQty", "prdctUnit", "dtilPrdctClsfcNo", "dtilPrdctClsfcNoNm", "prdctSpecNm", "ntceKindNm", "reNtceYn",
            "cntrctCnclsMthdNm", "sucsfbidMthdNm", "opengDt", "bfSpecRgstNo", "orderPlanUntyNo", "bidNtceDtlUrl"]


def api_week(key, product, start, end):
    import json, urllib.parse, urllib.request
    out, page = [], 1
    while True:
        q = urllib.parse.urlencode(dict(ServiceKey=key, type="json", numOfRows=100, pageNo=page, inqryDiv=1,
                                        inqryBgnDt=start + "0000", inqryEndDt=end + "2359", dtilPrdctClsfcNo=product))
        d = json.loads(urllib.request.urlopen(API + "?" + q, timeout=60).read().decode())
        if "response" not in d:
            raise RuntimeError(f"{start}~{end} {product}: {str(d)[:200]}")
        body = d["response"]["body"]
        out += body.get("items") or []
        if len(out) >= int(body.get("totalCount") or 0):
            return out
        page += 1


def collect_api(since="2023-01-01", until=None, path=DATA / "bids_api.csv"):
    """품목번호 2종 × 주 단위 조회 → bids_api.csv. 이미 받은 주는 건너뛴다(끊겨도 이어받기, 호출 한도 절약)."""
    import datetime as D, os, time
    key = [l.split("=", 1)[1].strip() for l in open(ROOT / ".env") if l.startswith("DATA_GO_KR_KEY=")][0]
    old = list(csv.DictReader(open(path, encoding="utf-8-sig"))) if os.path.exists(path) else []
    done = {(r["_product"], r["_week"]) for r in old}
    d, end, new = D.date.fromisoformat(since), D.date.fromisoformat(until) if until else D.date.today(), []
    try:
        while d <= end:
            e = min(d + D.timedelta(6), end)
            for prod in PRODUCTS:
                if (prod, d.isoformat()) in done:
                    continue
                items = api_week(key, prod, d.strftime("%Y%m%d"), e.strftime("%Y%m%d"))
                # 결과 0건인 주도 빈 행으로 남겨야 다음 실행에서 다시 안 부른다
                for it in items or [{}]:
                    new.append({**{c: it.get(c, "") for c in API_COLS}, "_product": prod, "_week": d.isoformat()})
                time.sleep(0.15)
            d = e + D.timedelta(1)
    finally:
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=API_COLS + ["_product", "_week"]); w.writeheader(); w.writerows(old + new)
    real = [r for r in old + new if r["bidNtceNo"]]
    print(len(real), "공고 행 /", len({r['bidNtceNo'] for r in real}), "고유 공고번호")
    return real


if __name__ == "__main__":
    if sys.argv[1:2] == ["api"]:
        assert collect_api(*sys.argv[2:4]), "API 결과 0건"
        sys.exit()
    a = collect("awards", "final_success_at",
                ["공고번호", "공고명", "구분", "낙찰업체/사업자번호", "수요기관", "낙찰금액/낙찰률", "개찰일시/최종낙찰일", "입력일", "검색어"],
                QUERIES)
    b = collect("bids", "registered_at",
                ["공고번호", "공고명", "구분", "col1", "col2", "col3", "col4", "col5", "검색어"],
                [q for q in QUERIES if q[0] == "title"])
    assert a, "낙찰 결과 0건: 사이트 구조가 바뀌었는지 확인"
    print(len(a), "awards,", len(b), "bids")
