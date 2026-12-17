export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: Record<string, unknown> | null,
  ) {
    super(message);
  }
}

let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {};
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  return fetch(`/api${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

/** 재발급 요청은 한 번만 보낸다. 같은 Refresh 토큰을 두 번 쓰면 서버가 모든 토큰을 폐기한다. */
export function refresh(): Promise<boolean> {
  refreshing ??= send("POST", "/auth/token/refresh")
    .then(async (response) => {
      if (!response.ok) return false;
      accessToken = (await response.json()).data.accessToken;
      return true;
    })
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response = await send(method, path, body);
  if (response.status === 401 && !path.startsWith("/auth/") && (await refresh())) {
    response = await send(method, path, body);
  }
  if (response.status === 204) return undefined as T;
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const error = payload?.error;
    if (response.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event("signed-out"));
    throw new ApiError(response.status, error?.code ?? "UNKNOWN", error?.message ?? "요청을 처리하지 못했습니다.", error?.details ?? null);
  }
  return payload.data as T;
}

export async function login(loginId: string, password: string): Promise<void> {
  accessToken = (await api<{ accessToken: string }>("POST", "/auth/login", { loginId, password })).accessToken;
}

export async function logout(): Promise<void> {
  await send("POST", "/auth/logout").catch(() => null);
  accessToken = null;
}

export const query = (params: Record<string, string | number | null | undefined>): string => {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value !== null && value !== undefined && value !== "") search.set(key, String(value));
  const text = search.toString();
  return text ? `?${text}` : "";
};
