import { type ReactNode, useCallback, useEffect, useState } from "react";
import { ApiError } from "./api";

export function Avatar({ name, size = 32 }: { name: string; size?: number }) {
  return (
    <span className="avatar" style={{ width: size, height: size, fontSize: size * 0.42 }} aria-hidden>
      {name.trim().slice(0, 1)}
    </span>
  );
}

const DOT_COLORS: Record<string, string> = {
  now: "var(--primary)",
  watch: "var(--dot-watch)",
  lowered: "var(--dot-lowered)",
  danger: "var(--danger)",
  success: "var(--success)",
};

export function Dot({ tone, children }: { tone: string; children: ReactNode }) {
  return (
    <span className="dot" style={{ "--dot": DOT_COLORS[tone] ?? tone } as React.CSSProperties}>
      {children}
    </span>
  );
}

export const messageOf = (error: unknown): string => (error instanceof ApiError ? error.message : "서버에 연결하지 못했습니다.");

/** 불러오기 상태를 한곳에서 다룬다. reload 로 다시 부른다. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const reload = useCallback(() => {
    setLoading(true);
    return load()
      .then((value) => {
        setData(value);
        setError(null);
      })
      .catch((reason) => setError(messageOf(reason)))
      .finally(() => setLoading(false));
  }, deps);
  useEffect(() => {
    void reload();
  }, [reload]);
  return { data, error, loading, reload, setData };
}

export function LoadState({ error, loading, empty, onRetry }: { error: string | null; loading: boolean; empty?: string | false; onRetry: () => void }) {
  if (error)
    return (
      <div className="empty">
        <p>{error}</p>
        <button className="btn small" style={{ marginTop: 12 }} onClick={onRetry}>
          다시 시도
        </button>
      </div>
    );
  if (loading) return <div className="empty">불러오는 중입니다</div>;
  if (empty) return <div className="empty">{empty}</div>;
  return null;
}

export function Pager({ page, totalPages, onChange }: { page: number; totalPages: number; onChange: (page: number) => void }) {
  if (totalPages <= 1) return null;
  return (
    <div className="row" style={{ justifyContent: "center", marginTop: 20 }}>
      <button className="btn small" disabled={page <= 1} onClick={() => onChange(page - 1)}>
        이전
      </button>
      <span className="sub">
        {page} / {totalPages}
      </span>
      <button className="btn small" disabled={page >= totalPages} onClick={() => onChange(page + 1)}>
        다음
      </button>
    </div>
  );
}
