"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { markLoginNotice } from "@/components/LoginNotice";

const ERRORS: Record<string, string> = {
  INVALID_CREDENTIALS: "이메일 또는 비밀번호가 올바르지 않습니다",
  TOO_MANY_ATTEMPTS: "로그인 실패가 반복되어 잠시 제한됩니다. 몇 분 뒤 다시 시도하세요",
  ORIGIN: "보안 확인에 실패했습니다. 이 페이지를 새로 고친 뒤 다시 로그인하세요",
};

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showDemo, setShowDemo] = useState(false);
  useEffect(() => { api.get<{ show_demo_accounts: boolean }>("/api/auth/config").then((c) => setShowDemo(c.show_demo_accounts)).catch(() => setShowDemo(false)); }, []);
  const [next, setNext] = useState("/");
  // Owner 2026-12-14: '아이디 저장' — 이 기기 브라우저에만 이메일을 기억(비밀번호는 저장하지 않음, 브라우저 비밀번호 관리자 몫)
  const [remember, setRemember] = useState(false);
  useEffect(() => {
    try { const v = localStorage.getItem("lm_saved_id"); if (v) { setEmail(v); setRemember(true); } } catch { /* 저장소 차단 브라우저 */ }
  }, []);
  useEffect(() => {   // 폼 로그인 실패 시 서버가 /login?error=코드 로 돌려보낸다
    const q = new URLSearchParams(location.search);
    const n = q.get("next"); if (n && n.startsWith("/") && !n.startsWith("//")) setNext(n);
    const code = q.get("error");
    if (code) setErr(ERRORS[code] || "로그인하지 못했습니다. 다시 시도해 주세요.");
  }, []);
  // Owner 2026-12-09/12-14: 일반 폼 제출(페이지 이동) — 브라우저(크롬·엣지·사파리·삼성 인터넷) 비밀번호 관리자가 저장을 제안한다.
  // 비밀번호는 브라우저가 암호화 보관하며 사이트는 따로 저장하지 않는다.
  const submit = () => {
    try { if (remember) localStorage.setItem("lm_saved_id", email.trim()); else localStorage.removeItem("lm_saved_id"); } catch { /* 무시 */ }
    setBusy(true); setErr(null); markLoginNotice();
  };
  return (
    <div className="login-wrap">
    <form className="login" onSubmit={submit} aria-label="로그인" method="post" action="/api/auth/login-form" autoComplete="on">
      <input type="hidden" name="next" value={next} />
      <span className="mark" aria-hidden="true" />
      <h1>Labmediline</h1>
      <p className="note" style={{ textAlign: "center", margin: 0 }}>직원별 개인 업무 에이전트 · 다른 직원의 세션은 열람할 수 없습니다.</p>
      <div className="card">
      <label htmlFor="email">이메일<input id="email" name="username" type="email" inputMode="email" className="input" autoComplete="username" autoCapitalize="none" spellCheck={false} value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
      <label htmlFor="password">비밀번호<input id="password" name="password" className="input" type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} required /></label>
      <label htmlFor="remember" style={{ display: "flex", flexDirection: "row", alignItems: "center", gap: 6, fontSize: ".85rem" }}>
        <input id="remember" type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> 아이디 저장</label>
      {err && <div className="state err" role="alert">{err}</div>}
      <button className="btn pri" type="submit" disabled={busy}>{busy ? "확인 중…" : "로그인"}</button>
      <div className="note" style={{ fontSize: ".75rem" }}>비밀번호는 로그인 후 브라우저가 &lsquo;저장할까요?&rsquo;를 물을 때 저장하면 다음부터 자동 입력됩니다(사이트는 비밀번호를 보관하지 않음).</div>
      </div>
      {showDemo && <div className="note" style={{ textAlign: "center" }}>로컬 데모(합성 데이터): admin@demo.local · staff.a@demo.local · staff.b@demo.local (직원B 는 거래처 범위 제한)</div>}
    </form>
    </div>
  );
}
