import { type FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, api, query } from "../api";
import { watchPointsOf, withExtras } from "../assemble";
import { SignalCard } from "../SignalCard";
import type { Analysis, Similar, SignalCard as Card, WatchPoint } from "../types";
import { messageOf } from "../ui";

export function Submit() {
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [manual, setManual] = useState(false);
  const [signalId, setSignalId] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [card, setCard] = useState<{ signal: Card; watchPoints: WatchPoint[] } | null>(null);

  const load = (id: string) =>
    api<Analysis>("GET", `/signals/${id}/analysis`)
      .then(async (loaded) => {
        if (loaded.signal) {
          const [[signal], similar] = await Promise.all([withExtras([loaded.signal]), api<Similar>("GET", `/cases/similar${query({ signalId: id })}`)]);
          setCard({ signal, watchPoints: watchPointsOf(loaded.signal, similar.watchPoints) });
        }
        setAnalysis(loaded);
      })
      .catch((reason) => setError(messageOf(reason)));

  useEffect(() => {
    if (!signalId || (analysis && analysis.status !== "analyzing")) return;
    const timer = setTimeout(() => void load(signalId), analysis ? 2000 : 0);
    return () => clearTimeout(timer);
  }, [signalId, analysis]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setAnalysis(null);
    setCard(null);
    setSignalId(null);
    try {
      const payload = manual ? { url: url.trim(), title: title.trim(), body: body.trim() } : { url: url.trim() };
      setSignalId((await api<{ signalId: string }>("POST", "/signals", payload)).signalId);
    } catch (reason) {
      if (reason instanceof ApiError && reason.code === "SIGNAL_DUPLICATE" && typeof reason.details?.signalId === "string") {
        setError("이미 들어온 기사입니다. 기존 분석을 보여 드립니다.");
        setSignalId(reason.details.signalId);
      } else {
        if (reason instanceof ApiError && reason.code === "ARTICLE_FETCH_FAILED") setManual(true);
        setError(messageOf(reason));
      }
    } finally {
      setBusy(false);
    }
  };

  const analyzing = signalId !== null && (!analysis || analysis.status === "analyzing");

  return (
    <>
      <header className="page-head">
        <h1>기사 넣기</h1>
        <p className="sub">기사 주소를 넣으면 같은 기준으로 분석합니다</p>
      </header>
      <form className="stack" onSubmit={submit} style={{ marginBottom: 24 }}>
        <div className="row">
          <input className="input" type="url" value={url} onChange={(event) => setUrl(event.target.value)} placeholder="기사 주소를 붙여 넣으세요" required maxLength={1000} aria-label="기사 주소" />
          <button className="btn primary" disabled={busy || analyzing}>
            {analyzing ? "분석하는 중" : "분석하기"}
          </button>
        </div>
        {manual && (
          <>
            <p className="sub">주소에서 본문을 가져오지 못했습니다. 제목과 본문을 직접 붙여 넣어 주세요.</p>
            <input className="input" value={title} onChange={(event) => setTitle(event.target.value)} placeholder="기사 제목" required maxLength={300} aria-label="기사 제목" />
            <textarea className="textarea" value={body} onChange={(event) => setBody(event.target.value)} placeholder="기사 본문" required aria-label="기사 본문" />
          </>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </form>
      {analyzing && <div className="empty">기사를 분석하고 있습니다. 보통 10초 안에 끝납니다</div>}
      {analysis?.status === "failed" && (
        <div className="empty">
          <p>{analysis.error?.message ?? "분석하지 못했습니다."}</p>
          <p className="sub">같은 주소를 다시 넣으면 재분석합니다</p>
        </div>
      )}
      {analysis?.status === "done" && card && (
        <div className="split">
          <SignalCard signal={card.signal} withComments={false} onChanged={() => void load(analysis.signalId)} />
          <aside className="box stack">
            <h3>유심히 볼 부분</h3>
            {card.watchPoints.length === 0 && <p className="sub">따로 표시할 부분이 없습니다</p>}
            {card.watchPoints.map((point, index) => (
              <label className="row top" key={index} style={{ fontSize: 13 }}>
                <input type="checkbox" style={{ marginTop: 4 }} />
                <span>{point.message}</span>
              </label>
            ))}
            <Link to="/">피드에서 보기</Link>
          </aside>
        </div>
      )}
    </>
  );
}
