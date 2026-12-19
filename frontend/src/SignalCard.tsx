import { type FormEvent, type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { api, query } from "./api";
import { BUDGET_STAGE, CHUNK, DEPARTMENT_SOURCE, FACILITY, LOWERED, OUTCOME, PROCUREMENT, TIER, ago, daysAgo, krw } from "./labels";
import { withExtras } from "./assemble";
import type { Comment, Page, SignalCard as Signal, SignalDetail, Similar } from "./types";
import { Avatar, Dot, messageOf, useLoad } from "./ui";

function Comments({ signalId }: { signalId: string }) {
  const { data, reload } = useLoad(() => api<{ items: Comment[]; page: Page }>("GET", `/signals/${signalId}/comments${query({ size: 50 })}`), [signalId]);
  const [content, setContent] = useState("");
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!content.trim()) return;
    try {
      await api("POST", `/signals/${signalId}/comments`, { content: content.trim() });
      setContent("");
      setError(null);
      await reload();
    } catch (reason) {
      setError(messageOf(reason));
    }
  };
  const remove = async (commentId: string) => {
    await api("DELETE", `/comments/${commentId}`).catch((reason) => setError(messageOf(reason)));
    await reload();
  };

  return (
    <>
      <div className="comment-list">
        {data?.items.length === 0 && <p className="sub">아직 댓글이 없습니다</p>}
        {data?.items.map((comment) => (
          <div className="row top" key={comment.commentId}>
            <Avatar name={comment.author.name} size={28} />
            <div className="grow" style={{ fontSize: 13 }}>
              <p>
                <strong>{comment.author.name}</strong> {comment.content}
              </p>
              <p className="caption row" style={{ gap: 10 }}>
                {ago(comment.createdAt)}
                {comment.mine && (
                  <button className="link quiet" style={{ fontSize: 12 }} onClick={() => remove(comment.commentId)}>
                    지우기
                  </button>
                )}
              </p>
            </div>
          </div>
        ))}
        {error && <p className="error">{error}</p>}
      </div>
      <form className="comment-form" onSubmit={submit}>
        <input value={content} onChange={(event) => setContent(event.target.value)} placeholder="댓글 달기" maxLength={500} aria-label="댓글" />
        <button className="link" disabled={!content.trim()}>
          게시
        </button>
      </form>
    </>
  );
}

function SimilarCases({ signalId }: { signalId: string }) {
  const { data, error } = useLoad(() => api<Similar>("GET", `/cases/similar${query({ signalId })}`), [signalId]);
  if (error) return <p className="error">{error}</p>;
  if (!data) return <p className="sub">불러오는 중입니다</p>;
  if (data.similarCases.length === 0) return <p className="sub">비슷한 과거 사례가 없습니다</p>;
  return (
    <div>
      {data.similarCases.map((item) => (
        <div className="case-row" key={item.caseId}>
          <span className="sub">{OUTCOME[item.outcome] ?? item.outcome}</span>
          <div>
            <p className="title">{item.title}</p>
            <p className="sub">
              {item.orgName} {item.publishedAt}
              {item.leadDays !== null && ` ${item.leadDays}일 뒤 공고`}
              {item.budgetKrw !== null && ` ${krw(item.budgetKrw)}`}
            </p>
          </div>
          <Link to={`/cases/${item.caseId}`}>본문 보기</Link>
        </div>
      ))}
    </div>
  );
}

function DepartmentForm({ signal, onSaved }: { signal: Signal; onSaved: () => void }) {
  const [name, setName] = useState(signal.department.name ?? "");
  const [phone, setPhone] = useState(signal.department.phone ?? "");
  const [error, setError] = useState<string | null>(null);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await api("PUT", `/signals/${signal.id}/department`, { name: name.trim(), phone: phone.trim() || null });
      onSaved();
    } catch (reason) {
      setError(messageOf(reason));
    }
  };
  return (
    <form className="stack" style={{ gap: 8, marginTop: 8 }} onSubmit={submit}>
      <input className="input" value={name} onChange={(event) => setName(event.target.value)} placeholder="부서 이름" required maxLength={100} />
      <input className="input" value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="전화번호(숫자와 -)" pattern="[0-9-]{1,20}" />
      <button className="btn small">저장</button>
      {error && <p className="error">{error}</p>}
    </form>
  );
}

export function SignalCard({
  signal,
  onChanged,
  withComments = true,
  toolbar,
}: {
  signal: Signal;
  onChanged: () => void;
  withComments?: boolean;
  toolbar?: ReactNode;
}) {
  const [showCases, setShowCases] = useState(false);
  const [editDepartment, setEditDepartment] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const org = signal.orgName ?? "기관 미확인";

  const act = async (path: string) => {
    setBusy(true);
    try {
      await api("POST", `/signals/${signal.id}/${path}`);
      setError(null);
      onChanged();
    } catch (reason) {
      setError(messageOf(reason));
      onChanged();
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className={`card signal${withComments ? "" : " single"}`}>
      <div>
        <header className="signal-head spread">
          <div className="row">
            <Avatar name={org} size={28} />
            <strong style={{ fontSize: 13 }}>{org}</strong>
            <span className="caption">{daysAgo(signal.publishedAt)}</span>
          </div>
          <div className="row">
            {(signal.overridden || signal.loweredReason === "irrelevant") && (
              <button className="link quiet" disabled={busy} onClick={() => act("restore")}>
                {signal.overridden ? "원래 단계로" : "다시 올리기"}
              </button>
            )}
            {signal.tier !== "now" && (
              <button className="link quiet" disabled={busy} onClick={() => act("promote")}>
                지금 연락으로
              </button>
            )}
            {signal.tier !== "lowered" && (
              <button className="link quiet" disabled={busy} onClick={() => act("hold")}>
                보류
              </button>
            )}
            {signal.owner ? (
              <Link to={`/users/${signal.owner.userId}`} className="sub">
                담당 {signal.owner.name}
              </Link>
            ) : (
              <button className="link" disabled={busy} onClick={() => act("claim")}>
                담당하기
              </button>
            )}
          </div>
        </header>
        {toolbar}
        <div className="signal-body">
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <div className="stack tight">
            <h2>{signal.title}</h2>
            <p className="sub">
              {signal.publisher} {signal.publishedAt}
            </p>
          </div>
          <div className="facts">
            <div>
              <span>예산</span>
              {signal.budgetStage === null ? "미확인" : BUDGET_STAGE[signal.budgetStage]}
              {signal.budgetAmountKrw !== null && ` ${krw(signal.budgetAmountKrw)}`}
            </div>
            <div>
              <span>기관</span>
              {org}
            </div>
            <div>
              <span>수요</span>
              {signal.facilityType ? (FACILITY[signal.facilityType] ?? signal.facilityType) : "미확인"}
            </div>
            <div>
              <span>시기</span>
              {signal.expectedOpenText ?? signal.expectedOpenDate ?? "미확인"}
            </div>
          </div>
          <div className="two">
            <section className="panel stack tight">
              <p className="caption">발주 이력 확인</p>
              <strong>{PROCUREMENT[signal.procurement.status]}</strong>
              {signal.procurement.noticeTitle && (
                <p style={{ fontSize: 13 }}>
                  {signal.procurement.noticeUrl ? (
                    <a href={signal.procurement.noticeUrl} target="_blank" rel="noreferrer">
                      {signal.procurement.noticeTitle}
                    </a>
                  ) : (
                    signal.procurement.noticeTitle
                  )}{" "}
                  {signal.procurement.firstNoticeDate}
                </p>
              )}
              <p className="caption">이 기관의 체성분분석기 공고 {signal.procurement.orgNoticeCount}건. 수의계약은 확인되지 않습니다</p>
            </section>
            <section className="panel stack tight">
              <p className="caption">담당 부서</p>
              <strong>{signal.department.name ?? "미확인"}</strong>
              <p className="caption">{DEPARTMENT_SOURCE[signal.department.source]}</p>
              {signal.department.evidence && <p style={{ fontSize: 13 }}>{signal.department.evidence}</p>}
              {signal.department.phone && <p style={{ fontSize: 13 }}>{signal.department.phone}</p>}
              <div>
                <button className="link" style={{ fontSize: 12 }} onClick={() => setEditDepartment(!editDepartment)}>
                  부서 고쳐 적기
                </button>
              </div>
              {editDepartment && (
                <DepartmentForm
                  signal={signal}
                  onSaved={() => {
                    setEditDepartment(false);
                    onChanged();
                  }}
                />
              )}
            </section>
          </div>
          <div className="box stack tight">
            <div className="row wrap">
              <Dot tone={signal.tier}>{TIER[signal.tier]}</Dot>
              <strong>{signal.tierReason}</strong>
              {signal.loweredReason && <span className="sub">{LOWERED[signal.loweredReason] ?? signal.loweredReason}</span>}
            </div>
            <p className="caption">
              이 단계는 발주 가능성이 아니라 지금 움직일 시점인지를 뜻합니다.
              {signal.priceRange && ` 같은 유형 과거 공고 ${krw(signal.priceRange.minKrw)}~${krw(signal.priceRange.maxKrw)} (${signal.priceRange.caseCount}건)`}
            </p>
          </div>
          <div>
            <button className="link" onClick={() => setShowCases(!showCases)} aria-expanded={showCases}>
              비슷한 과거 사례 {showCases ? "접기" : "펼치기"} (참고용)
            </button>
            {showCases && <SimilarCases signalId={signal.id} />}
          </div>
          <dl className="chunks">
            {(Object.keys(CHUNK) as (keyof typeof signal.chunks)[]).map((slot) => (
              <div key={slot} style={{ display: "contents" }}>
                <dt>{CHUNK[slot]}</dt>
                <dd className={signal.chunks[slot] ? "" : "empty"}>{signal.chunks[slot] ?? "기사에 없음"}</dd>
              </div>
            ))}
          </dl>
        </div>
        <footer className="signal-foot">
          <a href={signal.articleUrl} target="_blank" rel="noreferrer">
            원문 보기
          </a>
          <span className="caption" style={{ marginLeft: 12, wordBreak: "break-all" }}>
            {signal.articleUrl}
          </span>
        </footer>
      </div>
      {withComments && (
        <aside className="comments">
          <div className="signal-head row">
            <strong style={{ fontSize: 13 }}>댓글 {signal.commentCount}</strong>
          </div>
          <Comments signalId={signal.id} />
        </aside>
      )}
    </article>
  );
}

export function ClusterCard({
  signal,
  onChanged,
  mergeSource,
  onMergeSource,
}: {
  signal: Signal;
  onChanged: () => void;
  mergeSource: string | null;
  onMergeSource: (signalId: string | null) => void;
}) {
  const ids = [signal.id, ...signal.duplicates.map((duplicate) => duplicate.signalId)];
  const [index, setIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const shownId = ids[index] ?? signal.id;
  const other = useLoad(
    async () => (shownId === signal.id ? null : (await withExtras([await api<SignalDetail>("GET", `/signals/${shownId}`)]))[0]),
    [shownId],
  );
  const shown = shownId === signal.id ? signal : (other.data ?? signal);

  const act = async (path: string, body?: unknown) => {
    try {
      await api("POST", path, body);
      setError(null);
      setIndex(0);
      onMergeSource(null);
      onChanged();
    } catch (reason) {
      setError(messageOf(reason));
    }
  };

  const toolbar = (
    <div className="cluster-bar spread">
      <div className="row">
        {ids.length > 1 ? (
          <>
            <span>같은 사건 기사 {ids.length}건</span>
            <button className="link" disabled={index === 0} onClick={() => setIndex(index - 1)} aria-label="이전 기사">
              이전
            </button>
            <span className="caption">
              {index + 1} / {ids.length}
            </span>
            <button className="link" disabled={index === ids.length - 1} onClick={() => setIndex(index + 1)} aria-label="다음 기사">
              다음
            </button>
          </>
        ) : (
          <span className="caption">묶인 기사 없음</span>
        )}
        {(error ?? other.error) && <span className="error">{error ?? other.error}</span>}
      </div>
      <div className="row">
        {ids.length > 1 && (
          <button className="link quiet" onClick={() => act(`/signals/${shownId}/split`)}>
            이 기사 묶음에서 빼기
          </button>
        )}
        {mergeSource === null && (
          <button className="link quiet" onClick={() => onMergeSource(signal.id)}>
            다른 기사와 묶기
          </button>
        )}
        {mergeSource !== null && ids.includes(mergeSource) && (
          <button className="link quiet" onClick={() => onMergeSource(null)}>
            묶기 취소
          </button>
        )}
        {mergeSource !== null && !ids.includes(mergeSource) && (
          <button className="link" onClick={() => act(`/signals/${mergeSource}/merge`, { targetSignalId: signal.id })}>
            여기에 묶기
          </button>
        )}
      </div>
    </div>
  );

  return (
    <SignalCard
      key={shown.id}
      signal={shown}
      toolbar={toolbar}
      onChanged={() => {
        void other.reload();
        onChanged();
      }}
    />
  );
}
