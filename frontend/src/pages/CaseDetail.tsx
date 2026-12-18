import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import { CHUNK, OUTCOME, WINNER, krw } from "../labels";
import type { Case } from "../types";
import { LoadState, useLoad } from "../ui";

function Highlighted({ body, highlights }: { body: string; highlights: Case["highlights"] }) {
  const parts = [];
  let cursor = 0;
  for (const mark of [...highlights].sort((a, b) => a.start - b.start)) {
    if (mark.start < cursor) continue;
    parts.push(body.slice(cursor, mark.start));
    parts.push(
      <mark key={mark.start} title={CHUNK[mark.slot] ?? mark.slot}>
        {body.slice(mark.start, mark.end)}
      </mark>,
    );
    cursor = mark.end;
  }
  parts.push(body.slice(cursor));
  return <p className="body-text">{parts}</p>;
}

export function CaseDetail() {
  const { caseId } = useParams();
  const { data, error, loading, reload } = useLoad(() => api<Case>("GET", `/cases/${caseId}`), [caseId]);
  if (!data) return <LoadState error={error} loading={loading} onRetry={reload} />;

  return (
    <>
      <header className="page-head">
        <Link to="/" style={{ fontSize: 13 }}>
          피드로 돌아가기
        </Link>
        <div className="spread" style={{ marginTop: 8 }}>
          <h1 style={{ fontSize: 22 }}>{data.title}</h1>
          <a className="btn" href={data.articleUrl} target="_blank" rel="noreferrer" style={{ display: "inline-flex", alignItems: "center", color: "inherit" }}>
            원문 사이트 열기
          </a>
        </div>
        <p className="sub">
          {data.orgName} {data.publisher} {data.publishedAt} {OUTCOME[data.outcome] ?? data.outcome}
        </p>
      </header>
      <div className="split">
        <section className="panel stack">
          <h3>기사 본문</h3>
          <p className="caption">수집 시점에 저장한 본문입니다. 색칠한 문장은 판단에 쓴 부분입니다.</p>
          {data.body ? <Highlighted body={data.body} highlights={data.highlights} /> : <p className="sub">저장된 본문이 없습니다. 원문 사이트에서 확인해 주세요.</p>}
        </section>
        <div className="stack">
          <section className="panel stack tight">
            <h3>이 사례의 결과</h3>
            {data.result ? (
              <dl className="chunks" style={{ borderTop: 0, paddingTop: 8 }}>
                <dt>공고</dt>
                <dd>
                  {data.result.noticeTitle ?? "제목 없음"} ({data.result.noticeNo})
                </dd>
                <dt>공고일</dt>
                <dd>{data.result.noticeDate ?? "미확인"}</dd>
                <dt>배정 예산</dt>
                <dd>{krw(data.result.budgetKrw)}</dd>
                <dt>낙찰</dt>
                <dd>{data.result.winnerType ? (WINNER[data.result.winnerType] ?? data.result.winnerType) : "미확인"}</dd>
              </dl>
            ) : (
              <p className="sub">확인된 공고가 없습니다</p>
            )}
          </section>
          <section className="panel stack tight">
            <h3>이 사례에서 참고할 점</h3>
            {data.notes.length === 0 && <p className="sub">따로 적힌 내용이 없습니다</p>}
            {data.notes.map((note) => (
              <p key={note} style={{ fontSize: 13 }}>
                {note}
              </p>
            ))}
          </section>
        </div>
      </div>
    </>
  );
}
