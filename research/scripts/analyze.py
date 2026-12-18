"""signal_eval 메타데이터와 발주 여부·낙찰금액의 상관분석. 실행: python3 analyze.py
ponytail: 표본이 수십 건이라 유의성 검정 없음. 수백 건이 되면 로지스틱 회귀로 교체.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "research" / "data"
import math, re, sqlite3

FUT = re.compile(r"예정|목표|앞두|앞둔|계획이다|완료한다|조성\s?중|신축\s?중|개관한다|개소|개원한다|설치된다|개장합니다|문을 여는|들어선다|착공|추진")
DONE = re.compile(r"완료|준공|완공|개관했다|개장했다|문을 열었다|운영 중|운영하고 있다")
MEAS = re.compile(r"체성분|체력\s?측정|체격 측정|건강\s?측정")
HEALTH = {"치유센터", "치유의숲", "건강생활지원센터", "체력인증센터", "산림치유원", "주민건강센터",
          "헬스케어센터", "병원", "읍면사무소", "보건소", "복지관"}


def pear(x, y):
    n = len(x); mx = sum(x) / n; my = sum(y) / n
    sx = math.sqrt(sum((a - mx) ** 2 for a in x)); sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return None if sx == 0 or sy == 0 else sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)


def rank(v):
    s = sorted(v)
    return [s.index(x) + (s.count(x) + 1) / 2 for x in v]


def feats(r):
    s = r["evidence_sentence"] + " " + r["article_title"]
    fut = bool(FUT.search(s))
    return {
        "사건=시설신설": int(r["event_type"] == "시설신설"),
        "미래형 표현": int(fut),
        "완료형 표현(미래형 없음)": int(bool(DONE.search(s)) and not fut),
        "사람 대상 건강시설": int((r["facility_type"] or "") in HEALTH),
        "need_level": r["need_level"],
        "budget_stage": r["budget_stage"],
        "시기 표현 있음": int(r["timeline_text"] is not None),
        "사업비 명시": int(r["budget_amount_krw"] is not None),
        "측정 단어": int(bool(MEAS.search(s))),
    }


def table(rows, title):
    y = [r["is_success"] for r in rows]
    print(f"\n== {title}: n={len(rows)}, 양성 {sum(y)} ==")
    F = [feats(r) for r in rows]; out = []
    for k in F[0]:
        x = [f[k] for f in F]
        if set(x) <= {0, 1}:
            a = [b for v, b in zip(x, y) if v]; c = [b for v, b in zip(x, y) if not v]
            d = f"있음 {sum(a)}/{len(a)}, 없음 {sum(c)}/{len(c)}"
        else:
            d = " ".join(f"{v}단계 {sum(b for w, b in zip(x, y) if w == v)}/{x.count(v)}" for v in sorted(set(x)))
        out.append((pear(x, y), k, d))
    for c, k, d in sorted(out, key=lambda t: -abs(t[0] or 0)):
        print(f"{'  n/a' if c is None else f'{c:+.2f}'}  {k:<16} {d}")


if __name__ == "__main__":
    con = sqlite3.connect(":memory:"); con.row_factory = sqlite3.Row
    con.executescript(open(DATA / "schema.sql", encoding="utf-8").read())
    R = [dict(r) for r in con.execute("select * from signal_eval")]
    assert R and any(r["is_success"] for r in R), "양성 행이 없음"
    table(R, "전체(무관 포함)")
    table([r for r in R if r["label"] != "무관"], "양성 vs 음성(무관 제외)")
    P = [r for r in R if r["label"] == "양성" and r["award_amount_krw"]]
    y = rank([r["award_amount_krw"] for r in P])
    print(f"\n== 낙찰금액 순위상관: 양성 {len(P)}건 ==")
    for k, x in [("사업비(없으면 0)", [r["budget_amount_krw"] or 0 for r in P]),
                 ("budget_stage", [r["budget_stage"] for r in P]),
                 ("need_level", [r["need_level"] for r in P]),
                 ("lead_days", [r["lead_days"] for r in P])]:
        c = pear(rank(x), y)
        print(f"{'  n/a' if c is None else f'{c:+.2f}'}  {k}")
    print("\n시설유형별 양성 낙찰금액:")
    for ft, n, avg in con.execute("select facility_type, count(*), avg(award_amount_krw) from signal_eval "
                                  "where label='양성' group by 1 order by 3 desc"):
        print(f"  {ft:<10} {n}건  평균 {0 if avg is None else avg:,.0f}원")
