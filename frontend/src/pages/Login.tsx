import { type FormEvent, useState } from "react";
import { login } from "../api";
import { messageOf } from "../ui";

export function Login({ onSignedIn }: { onSignedIn: () => void }) {
  const [loginId, setLoginId] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(loginId, password);
      onSignedIn();
    } catch (reason) {
      setError(messageOf(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login">
      <form onSubmit={submit}>
        <div className="stack tight" style={{ marginBottom: 18 }}>
          <h1>InBody Signal</h1>
          <p className="sub" style={{ textAlign: "center" }}>
            흩어진 영업 시그널을 한곳에서
          </p>
        </div>
        <label className="field">
          <span>아이디</span>
          <input className="input" value={loginId} onChange={(event) => setLoginId(event.target.value)} autoComplete="username" required autoFocus />
        </label>
        <label className="field">
          <span>비밀번호</span>
          <input className="input" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required />
        </label>
        <button className="btn primary" disabled={busy}>
          {busy ? "확인하는 중" : "로그인"}
        </button>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <p className="caption" style={{ textAlign: "center", borderTop: "1px solid var(--border)", paddingTop: 20, marginTop: 8 }}>
          발급받은 계정으로 로그인합니다.
          <br />
          계정이 없으면 운영자에게 문의해 주세요.
        </p>
      </form>
    </div>
  );
}
