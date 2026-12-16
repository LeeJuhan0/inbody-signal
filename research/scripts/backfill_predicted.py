"""평가 데이터 79건에 '당시 판정' 3칸을 채운다. 사용: python3 backfill_predicted.py (match_bids.py 가 끝에 부른다)"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "research" / "data"
import sqlite3
from collections import Counter
from datetime import date, timedelta

BEGIN, END = "-- >>> 당시 판정 (backfill_predicted.py가 생성. 손으로 고치지 말 것)\n", "-- <<< 당시 판정\n"
STATUS = {"이미 발주됨": "already_ordered", "공고 게시됨": "notice_posted",
          "같은 기관의 다른 공고": "other_notice_same_org", "입찰공고 미확인": "not_found"}
NOW_WINDOW_DAYS = 183  # 6개월. docs/API.md 5.1 의 설정값
DDL = """ALTER TABLE signal_eval ADD COLUMN predicted_tier TEXT CHECK (predicted_tier IN ('now','watch','lowered'));
ALTER TABLE signal_eval ADD COLUMN predicted_lowered_reason TEXT CHECK (predicted_lowered_reason IN ('irrelevant','already_ordered','post_opening'));
ALTER TABLE signal_eval ADD COLUMN procurement_status TEXT CHECK (procurement_status IN ('already_ordered','notice_posted','other_notice_same_org','not_found'));
"""


def predict(topic_type, status, published_at, expected_date):
    """docs/API.md 5.1 규칙. 기준일은 발행일, 담당자는 없다고 본다."""
    if topic_type == "기타":
        return "lowered", "irrelevant"
    if status == "already_ordered":
        return "lowered", "already_ordered"
    if topic_type == "운영·이용":
        return "lowered", "post_opening"
    if topic_type == "개소 알림" or not expected_date:
        return "watch", None
    days = (date.fromisoformat(expected_date) - date.fromisoformat(published_at)).days
    return ("now" if 0 <= days <= NOW_WINDOW_DAYS else "watch"), None


def strip(src):
    if BEGIN in src:
        src = src[:src.index(BEGIN)] + src[src.index(END) + len(END):]
    return src


def main():
    src = strip(open(DATA / "schema.sql", encoding="utf-8").read())
    con = sqlite3.connect(":memory:"); con.row_factory = sqlite3.Row; con.executescript(src)
    rows = con.execute("""select e.id, e.label, e.neg_reason, e.topic_type, e.published_at, e.expected_date, s.status
                          from signal_eval e join bid_status s on s.signal_eval_id = e.id order by e.id""").fetchall()
    out, tab = [], Counter()
    for r in rows:
        st = STATUS[r["status"]]
        tier, why = predict(r["topic_type"], st, r["published_at"], r["expected_date"])
        tab[(tier, r["label"])] += 1
        out.append(f"UPDATE signal_eval SET predicted_tier='{tier}', predicted_lowered_reason={repr(why) if why else 'NULL'}, "
                   f"procurement_status='{st}' WHERE id={r['id']};")
    open(DATA / "schema.sql", "w", encoding="utf-8").write(src.rstrip("\n") + "\n\n" + BEGIN + DDL + "\n".join(out) + "\n" + END)

    con = sqlite3.connect(":memory:"); con.executescript(open(DATA / "schema.sql", encoding="utf-8").read())
    print("\n당시 판정 × 라벨")
    for (tier, lab), n in sorted(tab.items()):
        print(f"  {tier:8s} {lab}  {n}")
    lowered, ok, missed, filled = con.execute("""select sum(predicted_tier='lowered'),
        sum(predicted_tier='lowered' and (label='무관' or neg_reason='사후기사')),
        sum(predicted_tier='lowered' and label='양성'), count(predicted_tier) from signal_eval""").fetchone()
    print(f"내려간 것 {lowered}건 중 맞음 {ok}건, 놓친 사전 기사 {missed}건, 채운 행 {filled}/{len(rows)}")
    assert filled == len(rows)
    assert predict("계획·조성", "not_found", "2026-01-01", "2026-03-01") == ("now", None)
    assert predict("계획·조성", "not_found", "2026-01-01", "2027-03-01") == ("watch", None)
    assert predict("계획·조성", "not_found", "2026-01-01", "2025-12-01") == ("watch", None)
    assert predict("운영·이용", "already_ordered", "2026-01-01", None) == ("lowered", "already_ordered")


if __name__ == "__main__":
    main()
