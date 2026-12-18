import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { useMe } from "../App";
import { ApiError, api, query } from "../api";
import { ORG_PURCHASED, PURCHASE_ROUTE, STAGE, STAGES, dateTime, krw } from "../labels";
import type { Deal, Page } from "../types";
import { Avatar, Dot, LoadState, Pager, messageOf, useLoad } from "../ui";

const toLocalInput = (iso: string | null): string => {
  if (!iso) return "";
  const date = new Date(iso);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
};

function useSave(onDone: () => void) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const save = async (method: string, path: string, body: unknown) => {
    setBusy(true);
    try {
      await api(method, path, body);
      onDone();
    } catch (reason) {
      setError(reason instanceof ApiError && reason.status === 409 ? `${reason.message} 최신 내용을 다시 불러온 뒤 수정해 주세요.` : messageOf(reason));
    } finally {
      setBusy(false);
    }
  };
  return { error, busy, save };
}

function EditForm({ deal, onDone }: { deal: Deal; onDone: () => void }) {
  const [targetProduct, setTargetProduct] = useState(deal.targetProduct ?? "");
  const [stage, setStage] = useState(deal.stage);
  const [scheduled, setScheduled] = useState(deal.meeting.scheduled);
  const [at, setAt] = useState(toLocalInput(deal.meeting.at));
  const [contact, setContact] = useState({ name: deal.contact?.name ?? "", email: deal.contact?.email ?? "", phone: deal.contact?.phone ?? "" });
  const { error, busy, save } = useSave(onDone);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void save("PATCH", `/deals/${deal.dealId}`, {
      version: deal.version,
      targetProduct: targetProduct.trim() || null,
      stage,
      meeting: { scheduled, at: scheduled && at ? new Date(at).toISOString() : null },
      contact: contact.email.trim() || contact.phone.trim() ? { name: contact.name.trim() || null, email: contact.email.trim() || null, phone: contact.phone.trim() || null } : null,
    });
  };

  return (
    <form className="sheet stack" onSubmit={submit}>
      <div className="form-grid">
        <label className="field">
          <span>타깃 제품</span>
          <input className="input" value={targetProduct} onChange={(event) => setTargetProduct(event.target.value)} maxLength={100} />
        </label>
        <label className="field">
          <span>단계</span>
          <select className="select" value={stage} onChange={(event) => setStage(event.target.value)}>
            {STAGES.filter((value) => value !== "closed").map((value) => (
              <option key={value} value={value}>
                {STAGE[value]}
              </option>
            ))}
          </select>
        </label>
        <label className="row">
          <input type="checkbox" checked={scheduled} onChange={(event) => setScheduled(event.target.checked)} />
          <span>미팅이 잡혔습니다</span>
        </label>
        <label className="field">
          <span>미팅 일시</span>
          <input className="input" type="datetime-local" value={at} onChange={(event) => setAt(event.target.value)} disabled={!scheduled} required={scheduled} />
        </label>
        <label className="field">
          <span>상대 담당자</span>
          <input className="input" value={contact.name} onChange={(event) => setContact({ ...contact, name: event.target.value })} maxLength={50} />
        </label>
        <label className="field">
          <span>전화번호</span>
          <input className="input" value={contact.phone} onChange={(event) => setContact({ ...contact, phone: event.target.value })} maxLength={30} />
        </label>
        <label className="field wide">
          <span>이메일</span>
          <input className="input" type="email" value={contact.email} onChange={(event) => setContact({ ...contact, email: event.target.value })} maxLength={200} />
        </label>
      </div>
      <p className="caption">종결은 결과 입력으로 처리합니다. 상대 담당자 연락처는 담당자와 관리자만 볼 수 있습니다.</p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="row">
        <button className="btn primary small" disabled={busy}>
          저장
        </button>
        <button type="button" className="btn small" onClick={onDone}>
          닫기
        </button>
      </div>
    </form>
  );
}

function ResultForm({ deal, onDone }: { deal: Deal; onDone: () => void }) {
  const [inbodyWon, setInbodyWon] = useState(false);
  const [orgPurchased, setOrgPurchased] = useState("unknown");
  const [purchaseRoute, setPurchaseRoute] = useState("unknown");
  const [bidNoticeNo, setBidNoticeNo] = useState("");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const { error, busy, save } = useSave(onDone);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void save("POST", `/deals/${deal.dealId}/result`, {
      version: deal.version,
      inbodyWon,
      orgPurchased,
      purchaseRoute,
      bidNoticeNo: bidNoticeNo.trim() || null,
      contractAmountKrw: amount ? Number(amount) : null,
      note: note.trim() || null,
    });
  };

  return (
    <form className="sheet stack" onSubmit={submit}>
      <div className="form-grid">
        <label className="field">
          <span>기관이 구매했나요</span>
          <select className="select" value={orgPurchased} onChange={(event) => setOrgPurchased(event.target.value)}>
            {Object.entries(ORG_PURCHASED).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>구매 경로</span>
          <select className="select" value={purchaseRoute} onChange={(event) => setPurchaseRoute(event.target.value)}>
            {Object.entries(PURCHASE_ROUTE).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="row">
          <input type="checkbox" checked={inbodyWon} onChange={(event) => setInbodyWon(event.target.checked)} />
          <span>인바디가 수주했습니다</span>
        </label>
        <label className="field">
          <span>계약 금액(원)</span>
          <input className="input" type="number" min={0} value={amount} onChange={(event) => setAmount(event.target.value)} />
        </label>
        <label className="field">
          <span>입찰공고 번호</span>
          <input className="input" value={bidNoticeNo} onChange={(event) => setBidNoticeNo(event.target.value)} maxLength={40} />
        </label>
        <label className="field">
          <span>메모</span>
          <input className="input" value={note} onChange={(event) => setNote(event.target.value)} maxLength={500} />
        </label>
      </div>
      <p className="caption">결과를 기록하면 이 건은 종결되고, 기사와 함께 평가 데이터셋에 들어가 다음 판단의 근거가 됩니다.</p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="row">
        <button className="btn primary small" disabled={busy}>
          결과 기록
        </button>
        <button type="button" className="btn small" onClick={onDone}>
          닫기
        </button>
      </div>
    </form>
  );
}

function DealRow({ deal, onChanged }: { deal: Deal; onChanged: () => void }) {
  const me = useMe();
  const [open, setOpen] = useState<"edit" | "result" | null>(null);
  const reached = STAGES.indexOf(deal.stage as (typeof STAGES)[number]);
  const closed = deal.stage === "closed";
  const editable = !closed && deal.owner.userId === me.userId;
  const done = () => {
    setOpen(null);
    onChanged();
  };

  return (
    <article className="deal">
      <div className="stack tight">
        <h3>{deal.signal.title}</h3>
        <p className="sub">{deal.signal.orgName ?? "기관 미확인"}</p>
        <a href={deal.signal.articleUrl} target="_blank" rel="noreferrer" style={{ fontSize: 13 }}>
          원문 보기
        </a>
      </div>
      <Link to={`/users/${deal.owner.userId}`} className="row" style={{ color: "inherit" }}>
        <Avatar name={deal.owner.name} size={28} />
        <span className="stack tight" style={{ gap: 0 }}>
          <strong>{deal.owner.name}</strong>
          <span className="caption">담당</span>
        </span>
      </Link>
      <div className="stack tight">
        <span className="caption">타깃 제품</span>
        <strong>{deal.targetProduct ?? "미정"}</strong>
      </div>
      <div className="stack tight" style={{ fontSize: 13 }}>
        <span className="caption">미팅</span>
        <strong>{deal.meeting.scheduled && deal.meeting.at ? `${dateTime(deal.meeting.at)} 잡힘` : "아직 없음"}</strong>
        <span className="caption" style={{ marginTop: 6 }}>
          상대 담당자
        </span>
        {deal.contactVisible ? (
          <span>{[deal.contact?.name, deal.contact?.phone, deal.contact?.email].filter(Boolean).join(" ") || "미입력"}</span>
        ) : (
          <span className="sub">담당자와 관리자만 볼 수 있습니다</span>
        )}
      </div>
      <div>
        <div className="steps" aria-label={`현재 단계 ${STAGE[deal.stage]}`}>
          {STAGES.map((stage, index) => (
            <div key={stage} className={index <= reached ? "done" : ""}>
              {STAGE[stage]}
            </div>
          ))}
        </div>
        <div className="row wrap">
          <Dot tone={closed ? "lowered" : "now"}>{STAGE[deal.stage]}</Dot>
          {editable && (
            <>
              <button className="btn small" onClick={() => setOpen(open === "edit" ? null : "edit")}>
                수정
              </button>
              <button className="btn small" onClick={() => setOpen(open === "result" ? null : "result")}>
                결과 입력
              </button>
            </>
          )}
        </div>
        {deal.result && (
          <p className="caption" style={{ marginTop: 8 }}>
            {deal.result.inbodyWon ? "인바디 수주" : "수주 못 함"}, 기관 구매 {ORG_PURCHASED[deal.result.orgPurchased]}, {PURCHASE_ROUTE[deal.result.purchaseRoute] ?? deal.result.purchaseRoute}
            {deal.result.contractAmountKrw !== null && `, ${krw(deal.result.contractAmountKrw)}`}
            {deal.result.bidNoticeNo && ` (공고 ${deal.result.bidNoticeNo})`}
          </p>
        )}
      </div>
      {open === "edit" && <EditForm deal={deal} onDone={done} />}
      {open === "result" && <ResultForm deal={deal} onDone={done} />}
    </article>
  );
}

export function Deals() {
  const [owner, setOwner] = useState("me");
  const [status, setStatus] = useState("open");
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useLoad(() => api<{ items: Deal[]; page: Page }>("GET", `/deals${query({ owner, status, page, size: 20 })}`), [owner, status, page]);
  const seg = (value: string, current: string, set: (value: string) => void, label: string) => (
    <button
      key={value}
      className={current === value ? "active" : ""}
      aria-pressed={current === value}
      onClick={() => {
        set(value);
        setPage(1);
      }}
    >
      {label}
    </button>
  );

  return (
    <>
      <header className="page-head">
        <h1>영업 진행</h1>
        <p className="sub">담당이 정해진 기사를 단계별로 관리하고, 어느 단계에서든 결과를 입력해 건을 닫을 수 있습니다</p>
      </header>
      <div className="row wrap" style={{ marginBottom: 20, gap: 24 }}>
        <div className="seg">
          {seg("me", owner, setOwner, "내 건")}
          {seg("all", owner, setOwner, "전체")}
        </div>
        <div className="seg">
          {seg("open", status, setStatus, "진행 중")}
          {seg("closed", status, setStatus, "종결")}
          {seg("all", status, setStatus, "모두")}
        </div>
      </div>
      {data?.items.map((deal) => <DealRow key={`${deal.dealId}-${deal.version}`} deal={deal} onChanged={reload} />)}
      <LoadState error={error} loading={loading && !data} empty={data?.items.length === 0 && "해당하는 영업 건이 없습니다. 피드에서 기사를 담당해 보세요"} onRetry={reload} />
      {data && <Pager page={data.page.page} totalPages={data.page.totalPages} onChange={setPage} />}
    </>
  );
}
