import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, api, query } from "../api";
import { INQUIRY_STATUS, INQUIRY_TYPE, RULE_ERROR, dateTime, krw, percent } from "../labels";
import type { Evaluation, Impact, Ingest, InquiryDetail, InquiryItem, Overview, Page, Ratio, Reps, RuleErrors } from "../types";
import { Dot, LoadState, Pager, messageOf, useLoad } from "../ui";

type Range = { from: string; to: string };
const isoDate = (date: Date): string => new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
const days = (value: number | null): string => (value === null ? "없음" : `${value}일`);
const ratio = (value: Ratio): string => `${percent(value.value)} (${value.count} / ${value.total})`;

function Bar({ label, value, max, text }: { label: string; value: number | null; max: number; text: string }) {
  return (
    <div className="bar-row">
      <span>{label}</span>
      <div className="bar" role="img" aria-label={`${label} ${text}`}>
        <i style={{ width: `${max > 0 && value !== null ? Math.min(100, (value / max) * 100) : 0}%` }} />
      </div>
      <span>{text}</span>
    </div>
  );
}

function Dashboard({ range }: { range: Range }) {
  const period = query(range);
  const { data, error, loading, reload } = useLoad(
    () =>
      Promise.all([
        api<Overview>("GET", `/admin/overview${period}`),
        api<Reps>("GET", `/admin/reps${period}`),
        api<Impact>("GET", `/admin/impact${period}`),
        api<Evaluation>("GET", `/admin/evaluation${period}`),
        api<RuleErrors>("GET", `/admin/evaluation/errors${query({ ...range, size: 10 })}`),
        api<Ingest>("GET", "/admin/ingest"),
      ]),
    [period],
  );
  if (!data) return <LoadState error={error} loading={loading} onRetry={reload} />;
  const [overview, reps, impact, evaluation, errors, ingest] = data;
  const maxDays = Math.max(1, ...reps.rows.flatMap((row) => [row.medianDaysToClaim ?? 0, row.medianDaysToClose ?? 0]));
  const run = evaluation.similarity.runs[0];
  const monthMax = Math.max(1, ...impact.revenue.byMonth.map((month) => month.contractAmountKrw));

  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="stats">
        <div className="stat">
          <span className="sub">수집 기사</span>
          <strong>{overview.collectedCount}건</strong>
        </div>
        <div className="stat">
          <span className="sub">지금 연락</span>
          <strong>{overview.tierCounts.now}건</strong>
          <span className="caption">
            지켜보기 {overview.tierCounts.watch}, 보류 {overview.tierCounts.lowered}
          </span>
        </div>
        <div className="stat">
          <span className="sub">보류 기사의 정확도</span>
          <strong>{percent(evaluation.ruleFilter.loweredPrecision.value)}</strong>
          <span className="caption">
            {evaluation.ruleFilter.loweredPrecision.count} / {evaluation.ruleFilter.loweredPrecision.total}
          </span>
        </div>
        <div className="stat">
          <span className="sub">기록된 계약 금액</span>
          <strong>{krw(overview.contractAmountKrw)}</strong>
          <span className="caption">
            담당 {overview.claimedCount}건, 종결 {overview.closedCount}건, 수주 {overview.wonCount}건
          </span>
        </div>
      </div>
      <p className="caption">{overview.statsUpdatedAt ? `집계 기준 ${dateTime(overview.statsUpdatedAt)}` : "아직 집계가 돌지 않았습니다"}</p>
      <div className="split">
        <section className="panel stack">
          <h2>담당자별 처리 기간</h2>
          {reps.rows.length === 0 && <p className="sub">기간 안에 담당한 건이 없습니다</p>}
          {reps.rows.map((row) => (
            <div className="stack tight" key={row.userId}>
              <strong>{row.name}</strong>
              <div className="bars">
                <Bar label="담당 지정까지" value={row.medianDaysToClaim} max={maxDays} text={days(row.medianDaysToClaim)} />
                <Bar label="종결까지" value={row.medianDaysToClose} max={maxDays} text={days(row.medianDaysToClose)} />
              </div>
            </div>
          ))}
          <p className="caption">값은 중앙값입니다. {reps.staleDays}일 넘게 멈춘 건은 담당자 현황에서 봅니다.</p>
        </section>
        <div className="stack" style={{ gap: 20 }}>
          <section className="panel stack">
            <h2>판정 품질</h2>
            <p className="caption">
              평가 사례 {evaluation.sampleSize}건 기준{evaluation.lowSample && ". 표본이 적어 참고용입니다"}
            </p>
            <dl className="chunks" style={{ borderTop: 0, paddingTop: 0, gridTemplateColumns: "1fr auto" }}>
              <dt>보류 기사의 정확도</dt>
              <dd>{ratio(evaluation.ruleFilter.loweredPrecision)}</dd>
              <dt>발주 사례의 공고 포착</dt>
              <dd>{ratio(evaluation.ruleFilter.procurementMatch.positiveFound)}</dd>
              <dt>사후 기사를 이미 발주됨으로 잡은 비율</dt>
              <dd>{ratio(evaluation.ruleFilter.procurementMatch.postOpeningAlreadyOrdered)}</dd>
              <dt>놓친 사전 기사</dt>
              <dd>{evaluation.ruleFilter.missedPreArticles.count}건</dd>
              <dt>다시 올린 횟수</dt>
              <dd>{evaluation.ruleFilter.restoreCount}회</dd>
              <dt>자동으로 묶인 기사</dt>
              <dd>{evaluation.clustering.autoCount}건</dd>
              <dt>사람이 묶음에서 뺀 횟수(잘못 묶음)</dt>
              <dd>{evaluation.clustering.splitCount}회</dd>
              <dt>사람이 직접 묶은 횟수(놓침)</dt>
              <dd>{evaluation.clustering.mergeCount}회</dd>
              <dt>참고 사례 검색 정확도</dt>
              <dd>{run ? `${percent(run.accuracy)} (학습 ${run.nTrain}, 시험 ${run.nTest})` : "평가 전"}</dd>
            </dl>
            <p className="caption">
              데이터셋 {evaluation.dataset.total}건: 발주 {evaluation.dataset.byLabel.positive}, 미발주 {evaluation.dataset.byLabel.negative}, 무관 {evaluation.dataset.byLabel.irrelevant}. 영업 결과로 추가된 행 {evaluation.dataset.fedBackRows}건
            </p>
          </section>
          <section className="panel stack">
            <h2>기사 적재</h2>
            <p className="caption">최근 {ingest.windowHours}시간 기준. 뉴스 수집은 30분마다 돕니다</p>
            <dl className="chunks" style={{ borderTop: 0, paddingTop: 0, gridTemplateColumns: "1fr auto" }}>
              <dt>적재한 기사</dt>
              <dd>{ingest.succeededCount}건</dd>
              <dt>30분당 평균</dt>
              <dd>{ingest.perHalfHour}건</dd>
              <dt>한 건에 걸린 시간(평균)</dt>
              <dd>{ingest.avgLatencyMs === null ? "기록 없음" : `${(ingest.avgLatencyMs / 1000).toFixed(1)}초`}</dd>
              <dt>실패한 채 남은 기사</dt>
              <dd>{ingest.failures.length}건</dd>
            </dl>
            <h3>최근 적재</h3>
            {ingest.recent.length === 0 && <p className="caption">아직 기록이 없습니다</p>}
            {ingest.recent.map((row) => (
              <p key={row.signalId} className="caption">
                {dateTime(row.finishedAt)}, {row.latencyMs === null ? "" : `${(row.latencyMs / 1000).toFixed(1)}초, `}
                {row.title}
              </p>
            ))}
            <h3>실패한 기사</h3>
            {ingest.failures.length === 0 && <p className="caption">실패한 기사가 없습니다</p>}
            {ingest.failures.map((row) => (
              <p key={row.signalId} className="caption">
                {dateTime(row.failedAt)}, {row.reason ?? "사유 기록 없음"}, {row.attemptCount}번 시도,{" "}
                <a href={row.articleUrl} target="_blank" rel="noreferrer">
                  {row.title}
                </a>
              </p>
            ))}
          </section>
          <section className="panel stack">
            <h2>효과 지표</h2>
            <dl className="chunks" style={{ borderTop: 0, paddingTop: 0, gridTemplateColumns: "1fr auto" }}>
              <dt>공고보다 앞선 일수(중앙값)</dt>
              <dd>{days(impact.leadTime.medianLeadDays)}</dd>
              <dt>공고 전에 담당한 건</dt>
              <dd>{ratio(impact.leadTime.dealsBeforeNotice)}</dd>
              <dt>절약 시간(추정)</dt>
              <dd>약 {Math.round(impact.screening.estimatedMinutesSaved / 60)}시간</dd>
              <dt>기록된 계약 금액</dt>
              <dd>{krw(impact.revenue.contractAmountKrw)}</dd>
            </dl>
            <p className="caption">
              절약 시간은 보류 기사 {impact.screening.loweredCount}건에 기사당 {impact.screening.assumptions.minutesPerArticle}분을 곱한 가정값입니다. 계약 금액은 서비스가 만든 매출이 아니라 담당자가 기록한 값입니다.
            </p>
            <div className="bars">
              {impact.revenue.byMonth.map((month) => (
                <Bar key={month.month} label={month.month} value={month.contractAmountKrw} max={monthMax} text={krw(month.contractAmountKrw)} />
              ))}
            </div>
          </section>
        </div>
      </div>
      <section className="panel stack">
        <h2>판정이 어긋난 사례</h2>
        {errors.items.length === 0 ? (
          <p className="sub">어긋난 사례가 없습니다</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>종류</th>
                <th>사례</th>
                <th>기대</th>
                <th>실제</th>
                <th>이유</th>
              </tr>
            </thead>
            <tbody>
              {errors.items.map((item) => (
                <tr key={`${item.errorType}-${item.caseId}`}>
                  <td>{RULE_ERROR[item.errorType] ?? item.errorType}</td>
                  <td>
                    <Link to={`/cases/${item.caseId}`}>{item.title}</Link>
                  </td>
                  <td>{item.expected}</td>
                  <td>{item.actual}</td>
                  <td>{item.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}

function InquiryPanel({ inquiryId, onChanged }: { inquiryId: string; onChanged: () => void }) {
  const { data, error, loading, reload } = useLoad(() => api<InquiryDetail>("GET", `/admin/inquiries/${inquiryId}`), [inquiryId]);
  const [note, setNote] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  if (!data) return <LoadState error={error} loading={loading} onRetry={reload} />;

  const save = async (event: FormEvent, status: InquiryDetail["status"]) => {
    event.preventDefault();
    try {
      await api("PATCH", `/admin/inquiries/${inquiryId}`, { version: data.version, status, adminNote: (note ?? data.adminNote ?? "").trim() || null });
      setSaveError(null);
      setNote(null);
      await reload();
      onChanged();
    } catch (reason) {
      setSaveError(reason instanceof ApiError && reason.status === 409 ? `${reason.message} 다시 불러옵니다.` : messageOf(reason));
      if (reason instanceof ApiError && reason.status === 409) await reload();
    }
  };

  return (
    <form className="panel stack" onSubmit={(event) => save(event, "answered")}>
      <div className="spread">
        <h2>{data.title}</h2>
        <Dot tone={data.status === "open" ? "now" : "lowered"}>{INQUIRY_STATUS[data.status]}</Dot>
      </div>
      <p className="sub">
        {INQUIRY_TYPE[data.type]} {data.author.name} {dateTime(data.createdAt)}
      </p>
      <p className="body-text" style={{ lineHeight: 1.6 }}>
        {data.content}
      </p>
      <label className="field">
        <span>처리 메모</span>
        <textarea className="textarea" style={{ minHeight: 90 }} value={note ?? data.adminNote ?? ""} onChange={(event) => setNote(event.target.value)} maxLength={2000} />
      </label>
      {data.answeredBy && data.answeredAt && (
        <p className="caption">
          {data.answeredBy.name} {dateTime(data.answeredAt)} 처리
        </p>
      )}
      {saveError && (
        <p className="error" role="alert">
          {saveError}
        </p>
      )}
      <div className="row">
        <button className="btn primary small">처리됨으로 저장</button>
        {data.status === "answered" && (
          <button type="button" className="btn small" onClick={(event) => save(event, "open")}>
            미처리로 되돌리기
          </button>
        )}
      </div>
    </form>
  );
}

function Inquiries() {
  const [status, setStatus] = useState("open");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const { data, error, loading, reload } = useLoad(() => api<{ items: InquiryItem[]; page: Page }>("GET", `/admin/inquiries${query({ status, page, size: 20 })}`), [status, page]);

  return (
    <div className="split">
      <section className="panel stack">
        <div className="spread">
          <h2>문의함</h2>
          <select
            className="select"
            style={{ width: 140 }}
            value={status}
            aria-label="상태"
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
          >
            <option value="open">미처리</option>
            <option value="answered">처리됨</option>
            <option value="">전체</option>
          </select>
        </div>
        {data && data.items.length > 0 && (
          <table className="table">
            <thead>
              <tr>
                <th>유형</th>
                <th>제목</th>
                <th>보낸 사람</th>
                <th>받은 날</th>
                <th>상태</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((item) => (
                <tr key={item.inquiryId} className="clickable" onClick={() => setSelected(item.inquiryId)} aria-selected={selected === item.inquiryId}>
                  <td>{INQUIRY_TYPE[item.type]}</td>
                  <td>
                    <button className="link" style={{ color: "inherit", textAlign: "left" }}>
                      {item.title}
                    </button>
                  </td>
                  <td>{item.authorName}</td>
                  <td>{item.createdAt.slice(0, 10)}</td>
                  <td>
                    <Dot tone={item.status === "open" ? "now" : "lowered"}>{INQUIRY_STATUS[item.status]}</Dot>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <LoadState error={error} loading={loading && !data} empty={data?.items.length === 0 && "해당하는 문의가 없습니다"} onRetry={reload} />
        {data && <Pager page={data.page.page} totalPages={data.page.totalPages} onChange={setPage} />}
      </section>
      {selected ? <InquiryPanel key={selected} inquiryId={selected} onChanged={reload} /> : <div className="box sub">문의를 고르면 내용이 여기에 보입니다</div>}
    </div>
  );
}

function RepsTable({ range }: { range: Range }) {
  const { data, error, loading, reload } = useLoad(() => api<Reps>("GET", `/admin/reps${query(range)}`), [range.from, range.to]);
  if (!data) return <LoadState error={error} loading={loading} onRetry={reload} />;
  const maxLead = Math.max(1, ...data.rows.map((row) => row.medianLeadDays ?? 0));
  return (
    <section className="panel stack">
      <h2>담당자 현황</h2>
      {data.rows.length === 0 ? (
        <p className="sub">기간 안에 담당한 건이 없습니다</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>담당자</th>
              <th>담당 건</th>
              <th>진행 중</th>
              <th>종결</th>
              <th>성사</th>
              <th>담당 지정까지</th>
              <th>종결까지</th>
              <th>선행 일수</th>
              <th>{data.staleDays}일 정체</th>
              <th>계약 금액</th>
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row) => (
              <tr key={row.userId}>
                <td>
                  <Link to={`/users/${row.userId}`}>
                    <strong>{row.name}</strong>
                  </Link>
                </td>
                <td>{row.claimedCount}</td>
                <td>{row.openCount}</td>
                <td>{row.closedCount}</td>
                <td>{row.wonCount}</td>
                <td>{days(row.medianDaysToClaim)}</td>
                <td>{days(row.medianDaysToClose)}</td>
                <td>
                  <div className="row">
                    <span style={{ width: 44 }}>{days(row.medianLeadDays)}</span>
                    <div className="bar" style={{ width: 80 }}>
                      <i style={{ width: `${((row.medianLeadDays ?? 0) / maxLead) * 100}%` }} />
                    </div>
                  </div>
                </td>
                <td>{row.staleCount > 0 ? <Dot tone="danger">{row.staleCount}</Dot> : 0}</td>
                <td>{krw(row.contractAmountKrw)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="caption">담당 지정까지는 기사 게시일부터 담당 지정일까지, 종결까지는 담당 지정일부터 종결일까지의 중앙값입니다. 선행 일수는 담당 지정일이 공고일보다 며칠 앞섰는지입니다.</p>
    </section>
  );
}

export function Admin() {
  const [tab, setTab] = useState<"dashboard" | "inquiries" | "reps">("dashboard");
  const [range, setRange] = useState<Range>(() => {
    const today = new Date();
    return { from: isoDate(new Date(today.getTime() - 89 * 86_400_000)), to: isoDate(today) };
  });

  return (
    <>
      <header className="page-head spread">
        <div>
          <h1>관리자</h1>
          <p className="sub">판정과 영업 성과를 봅니다. 모든 수치는 분모와 함께 표시합니다</p>
        </div>
        {tab !== "inquiries" && (
          <div className="row">
            <input className="input" type="date" value={range.from} max={range.to} onChange={(event) => event.target.value && setRange({ ...range, from: event.target.value })} aria-label="시작일" />
            <input className="input" type="date" value={range.to} min={range.from} onChange={(event) => event.target.value && setRange({ ...range, to: event.target.value })} aria-label="종료일" />
          </div>
        )}
      </header>
      <div className="tabs" role="tablist">
        {(
          [
            ["dashboard", "대시보드"],
            ["inquiries", "문의함"],
            ["reps", "담당자 현황"],
          ] as const
        ).map(([value, label]) => (
          <button key={value} role="tab" aria-selected={tab === value} className={tab === value ? "active" : ""} onClick={() => setTab(value)}>
            {label}
          </button>
        ))}
      </div>
      {tab === "dashboard" && <Dashboard range={range} />}
      {tab === "inquiries" && <Inquiries />}
      {tab === "reps" && <RepsTable range={range} />}
    </>
  );
}
