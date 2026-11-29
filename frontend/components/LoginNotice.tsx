"use client";
// 로그인 직후 1회 '데모 개발 현황' 안내 팝업. 이미지: public/demo-status.png (없으면 표시하지 않음).
// '오늘 하루 보지 않기'는 이 브라우저에만 저장(편의 기능, 실패해도 무해).
import { useEffect, useState } from "react";

const FLAG = "lm_show_login_notice";
const HIDE = "lm_login_notice_hidden_on";
const today = () => new Date().toISOString().slice(0, 10);

export function markLoginNotice() {
  try { sessionStorage.setItem(FLAG, "1"); } catch {}
}

export function LoginNotice() {
  const [open, setOpen] = useState(false);
  const [hideToday, setHideToday] = useState(false);
  useEffect(() => {
    try {
      if (sessionStorage.getItem(FLAG) !== "1") return;
      sessionStorage.removeItem(FLAG);
      if (localStorage.getItem(HIDE) === today()) return;
      setOpen(true);
    } catch {}
  }, []);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const close = () => {
    if (hideToday) { try { localStorage.setItem(HIDE, today()); } catch {} }
    setOpen(false);
  };
  if (!open) return null;
  return (
    <div role="dialog" aria-modal="true" aria-label="Labmediline 데모 개발 현황" onClick={close}
      style={{ position: "fixed", inset: 0, zIndex: 1000, background: "rgba(0,0,0,.55)", display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
      <div onClick={(e) => e.stopPropagation()}
        style={{ background: "var(--surface)", borderRadius: 14, maxWidth: "min(1100px, 100%)", maxHeight: "100%", overflow: "auto", boxShadow: "0 12px 48px rgba(0,0,0,.35)" }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/demo-status.png" alt="Labmediline 데모 개발 현황 — 현재 사용 가능 기능, 개발 진행 중 기능, 2027 장기 방향"
          style={{ display: "block", width: "100%", height: "auto" }} onError={() => setOpen(false)} />
        <div className="row" style={{ justifyContent: "space-between", padding: "10px 14px", gap: 8 }}>
          <label className="note" style={{ display: "flex", gap: 6, alignItems: "center" }}>
            <input type="checkbox" checked={hideToday} onChange={(e) => setHideToday(e.target.checked)} /> 오늘 하루 보지 않기
          </label>
          <button className="btn pri" onClick={close} autoFocus>닫기</button>
        </div>
      </div>
    </div>
  );
}
