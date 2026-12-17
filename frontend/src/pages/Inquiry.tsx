import { type FormEvent, useState } from "react";
import { api } from "../api";
import { INQUIRY_TYPE } from "../labels";
import { messageOf } from "../ui";

export function Inquiry() {
  const [type, setType] = useState("bug");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSent(false);
    try {
      await api("POST", "/inquiries", { type, title: title.trim(), content: content.trim() });
      setTitle("");
      setContent("");
      setSent(true);
    } catch (reason) {
      setError(messageOf(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <header className="page-head">
        <h1>문의하기</h1>
        <p className="sub">서비스 운영자에게 전달됩니다</p>
      </header>
      <div className="split">
        <form className="panel stack" style={{ padding: 28, gap: 18 }} onSubmit={submit}>
          <div className="field">
            <span>유형</span>
            <div className="seg">
              {Object.entries(INQUIRY_TYPE).map(([value, label]) => (
                <button type="button" key={value} className={type === value ? "active" : ""} aria-pressed={type === value} onClick={() => setType(value)}>
                  {label}
                </button>
              ))}
            </div>
          </div>
          <label className="field">
            <span>제목</span>
            <input className="input" value={title} onChange={(event) => setTitle(event.target.value)} required maxLength={200} />
          </label>
          <label className="field">
            <span>내용</span>
            <textarea className="textarea" value={content} onChange={(event) => setContent(event.target.value)} required maxLength={5000} />
          </label>
          <p className="caption">답변은 운영자가 확인한 뒤 처리합니다</p>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {sent && (
            <p className="notice" role="status">
              문의를 보냈습니다
            </p>
          )}
          <div>
            <button className="btn primary" disabled={busy}>
              보내기
            </button>
          </div>
        </form>
        <aside className="box stack">
          <h3>자주 묻는 질문</h3>
          <div className="stack tight" style={{ fontSize: 13 }}>
            <strong>단계는 어떻게 정해지나요</strong>
            <p className="mid">조달 대조 결과와 개소 예정 시점으로 정합니다. 발주 가능성 점수가 아닙니다.</p>
          </div>
          <div className="stack tight" style={{ fontSize: 13 }}>
            <strong>기사가 내려간 것으로 분류됐는데 관련이 있어요</strong>
            <p className="mid">피드의 내려간 것 탭에서 다시 올리기를 누르면 지켜보기로 돌아옵니다.</p>
          </div>
          <div className="stack tight" style={{ fontSize: 13 }}>
            <strong>결과를 잘못 기록했어요</strong>
            <p className="mid">종결된 건은 직접 고칠 수 없습니다. 이 화면으로 알려 주세요.</p>
          </div>
        </aside>
      </div>
    </>
  );
}
