// 동일 출처 /api 프록시 → FastAPI. 쿠키(httpOnly) 인증, 변경 요청은 CSRF 헤더 필수.
export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(method: string, path: string, body?: unknown, isForm = false): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== "GET") headers["X-Requested-With"] = "labmediline";
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  const res = await fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
    cache: "no-store",
  });
  if (!res.ok) {
    let code = "ERROR";
    let message = `요청 실패 (${res.status})`;
    try {
      const j = await res.json();
      const d = j.detail;
      if (d && typeof d === "object" && !Array.isArray(d)) {
        code = d.code || code;
        message = d.message || message;
      } else if (Array.isArray(d)) {
        code = "VALIDATION";
        message = d.map((x: { msg?: string }) => x.msg).join(", ");
      }
    } catch {
      /* 본문 없음 */
    }
    if (res.status === 401 && typeof window !== "undefined" && !location.pathname.startsWith("/login")) {
      location.href = "/login?next=" + encodeURIComponent(location.pathname + location.search);
    }
    throw new ApiError(res.status, code, message);
  }
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("application/json") ? res.json() : (res.text() as unknown)) as T;
}

export const api = {
  get: <T = any>(p: string) => request<T>("GET", p),
  post: <T = any>(p: string, b?: unknown) => request<T>("POST", p, b ?? {}),
  patch: <T = any>(p: string, b: unknown) => request<T>("PATCH", p, b),
  put: <T = any>(p: string, b: unknown) => request<T>("PUT", p, b),
  del: <T = any>(p: string) => request<T>("DELETE", p),
  form: <T = any>(p: string, fd: FormData) => request<T>("POST", p, fd, true),
};

export function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const u = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") u.set(k, String(v));
  });
  const s = u.toString();
  return s ? `?${s}` : "";
}

const KST = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false });
export function kst(v?: string | null): string {
  if (!v) return "—";
  if (/^\d{4}-\d{2}-\d{2}$/.test(v)) return v; // 날짜만 (업무 일자)
  const d = new Date(v);
  return isNaN(d.getTime()) ? v : KST.format(d).replace(/\. /g, "-").replace(".", "");
}

export function newRequestId(): string {
  return "req-" + (crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2) + Date.now());
}
