import { type FormEvent, useState } from "react";
import { api, login } from "../api";
import { messageOf } from "../ui";

export function Login({ onSignedIn }: { onSignedIn: () => void }) {
  const [loginId, setLoginId] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [signingUp, setSigningUp] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (signingUp) await api("POST", "/auth/signup", { loginId: loginId.trim(), name: name.trim(), password });
      await login(loginId.trim(), password);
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
        {signingUp && (
          <label className="field">
            <span>이름</span>
            <input className="input" value={name} onChange={(event) => setName(event.target.value)} autoComplete="name" required maxLength={50} />
          </label>
        )}
        <label className="field">
          <span>비밀번호{signingUp && " (8자 이상)"}</span>
          <input
            className="input"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete={signingUp ? "new-password" : "current-password"}
            minLength={signingUp ? 8 : undefined}
            required
          />
        </label>
        <button className="btn primary" disabled={busy}>
          {busy ? "확인하는 중" : signingUp ? "가입하고 시작하기" : "로그인"}
        </button>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <p className="caption" style={{ textAlign: "center", borderTop: "1px solid var(--border)", paddingTop: 20, marginTop: 8 }}>
          {signingUp ? "이미 계정이 있나요?" : "계정이 없나요?"}{" "}
          <button
            type="button"
            className="link"
            onClick={() => {
              setSigningUp(!signingUp);
              setError(null);
            }}
          >
            {signingUp ? "로그인" : "회원가입"}
          </button>
        </p>
      </form>
    </div>
  );
}
