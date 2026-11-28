"use client";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError } from "@/lib/api";

const PILL: Record<string, string> = {
  APPROVED: "p-ok", VERIFIED: "p-info", NEEDS_INPUT: "p-warn", FAILED: "p-bad", REJECTED: "p-gray", SUPERSEDED: "p-gray", VALIDATING: "p-gray",
  DRAFT: "p-gray", SUBMITTED: "p-info", QUEUED: "p-gray", PROCESSING: "p-info", NEEDS_REVIEW: "p-warn",
  OK: "p-ok", EMPTY: "p-gray", DENIED: "p-bad", ERROR: "p-bad", AMBIGUOUS: "p-warn", BLOCKED: "p-bad", DISABLED: "p-gray",
  PASS: "p-ok", FAIL: "p-bad", CRITICAL: "p-bad", MAJOR: "p-warn", MINOR: "p-gray", UNVERIFIED: "p-gray", CONFLICT: "p-warn",
  COMPLETED: "p-ok", RUNNING: "p-info", RETRIEVING: "p-info", MODEL: "p-info", VERIFYING: "p-info", WAITING_MANUAL: "p-warn", CANCELLED: "p-gray",
  RESOLVED: "p-ok", PARTIAL: "p-warn", UNRESOLVED: "p-bad", UNKNOWN: "p-gray", RECURRED: "p-bad", NO_RECURRENCE_OBSERVED: "p-ok",
  MANUFACTURER: "p-ok", GOVERNMENT: "p-info", ACADEMIC: "p-info", OTHER: "p-gray", PROPOSED: "p-warn", APPLIED: "p-ok",
};
const LABEL: Record<string, string> = {
  APPROVED: "승인", VERIFIED: "검증 통과", NEEDS_INPUT: "보완 필요", FAILED: "실패", REJECTED: "반려", SUPERSEDED: "이전 버전", VALIDATING: "검증 중",
  DRAFT: "작성 중", SUBMITTED: "승인 대기", QUEUED: "대기", PROCESSING: "처리 중", NEEDS_REVIEW: "검수 대기", OK: "OK", EMPTY: "자료 없음",
  DENIED: "권한 없음", ERROR: "조회 오류", AMBIGUOUS: "식별 모호", BLOCKED: "차단", DISABLED: "비활성", PASS: "통과", FAIL: "실패",
  CRITICAL: "치명", MAJOR: "중대", MINOR: "경미", UNVERIFIED: "미검증", CONFLICT: "모순", COMPLETED: "완료", RUNNING: "실행 중",
  RETRIEVING: "조회 중", MODEL: "응답 생성", VERIFYING: "검증 중", WAITING_MANUAL: "수동 응답 대기", CANCELLED: "취소",
  RESOLVED: "해결", PARTIAL: "부분 해결", UNRESOLVED: "미해결", UNKNOWN: "미확인", RECURRED: "재발", NO_RECURRENCE_OBSERVED: "재발 없음(관찰 충족)",
  MANUFACTURER: "제조사", GOVERNMENT: "정부기관", ACADEMIC: "학술", OTHER: "기타", PROPOSED: "제안값", APPLIED: "반영됨",
};

export function Pill({ children, kind = "p-gray", title }: { children: ReactNode; kind?: string; title?: string }) {
  return <span className={`pill ${kind}`} title={title}>{children}</span>;
}
export function St({ s }: { s?: string | null }) {
  if (!s) return <Pill>—</Pill>;
  return <Pill kind={PILL[s] || "p-gray"} title={s}>{LABEL[s] || s}</Pill>;
}
export const SqlBadge = () => <Pill kind="p-ink" title="PostgreSQL 실제 조회·집계 결과">SQL 실제 결과</Pill>;
export const DemoBadge = () => <Pill kind="p-demo" title="FixtureProvider — 실제 AI 응답 아님">DEMO 모의 응답 · 실제 AI 아님</Pill>;
export const MockBadge = () => <Pill kind="p-mock" title="MockSearchProvider — 실제 웹 검색 미수행">MOCK · 실제 웹 검색 아님</Pill>;
export const RuleBadge = () => <Pill kind="p-info" title="규칙 엔진 처리 (실제 처리, AI 아님)">규칙 엔진</Pill>;

export function Loading({ what = "불러오는 중" }: { what?: string }) {
  return <div className="state" role="status">{what}…</div>;
}
export function ErrorBox({ error, retry }: { error: unknown; retry?: () => void }) {
  const msg = error instanceof ApiError ? `${error.message} (${error.code})` : String((error as Error)?.message || error);
  return <div className="state err" role="alert">{msg} {retry && <button className="btn sm" onClick={retry}>다시 시도</button>}</div>;
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="state">{children}</div>;
}

export function useApi<T = any>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(!!path);
  const seq = useRef(0);
  const load = useCallback(async () => {
    if (!path) return;
    const my = ++seq.current;
    setLoading(true);
    setError(null);
    try {
      const d = await api.get<T>(path);
      if (my === seq.current) setData(d);
    } catch (e) {
      if (my === seq.current) setError(e);
    } finally {
      if (my === seq.current) setLoading(false);
    }
  }, [path]);
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, ...deps]);
  return { data, error, loading, reload: load, setData };
}

export function Guard<T>({ q, children, what }: { q: { data: T | null; error: unknown; loading: boolean; reload: () => void }; children: (d: T) => ReactNode; what?: string }) {
  if (q.error) return <ErrorBox error={q.error} retry={q.reload} />;
  if (!q.data) return <Loading what={what} />;
  return <>{children(q.data)}</>;
}

export function Pager({ page, pages, total, onPage }: { page: number; pages: number; total: number; onPage: (p: number) => void }) {
  return (
    <div className="row note">
      <span>총 <b className="num">{total}</b>건 · {page}/{Math.max(pages, 1)} 페이지</span>
      <button className="btn sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>이전</button>
      <button className="btn sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>다음</button>
    </div>
  );
}

type ToastT = { msg: string; err?: boolean } | null;
const ToastCtx = createContext<(msg: string, err?: boolean) => void>(() => {});
export function ToastProvider({ children }: { children: ReactNode }) {
  const [t, setT] = useState<ToastT>(null);
  const show = useCallback((msg: string, err = false) => {
    setT({ msg, err });
    setTimeout(() => setT(null), 4000);
  }, []);
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {t && <div className={`toast ${t.err ? "err" : ""}`} role="status">{t.msg}</div>}
    </ToastCtx.Provider>
  );
}
export const useToast = () => useContext(ToastCtx);

export function errMsg(e: unknown): string {
  return e instanceof ApiError ? e.message : String((e as Error)?.message || e);
}

/** 상세 팝업 — × 버튼·Esc·바깥 클릭으로 닫힘, 열리면 닫기 버튼에 포커스, 배경 스크롤 잠금 */
export function Modal({ title, onClose, children, extra }: { title: ReactNode; onClose: () => void; children: ReactNode; extra?: ReactNode }) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    const ov = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("keydown", onKey); document.body.style.overflow = ov; prev?.focus?.(); };
  }, [onClose]);
  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={typeof title === "string" ? title : "상세"} onClick={(e) => e.stopPropagation()}>
        <header><h2>{title}</h2>{extra}
          <button ref={closeRef} className="icon-btn" aria-label="닫기" onClick={onClose}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
          </button>
        </header>
        <div className="mbody">{children}</div>
        <div className="mfoot"><button className="btn" onClick={onClose}>닫기</button></div>
      </div>
    </div>
  );
}
