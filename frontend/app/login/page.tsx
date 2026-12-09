"use client";
import { useEffect, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { errMsg } from "@/components/ui";
import { markLoginNotice } from "@/components/LoginNotice";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showDemo, setShowDemo] = useState(false);
  useEffect(() => { api.get<{ show_demo_accounts: boolean }>("/api/auth/config").then((c) => setShowDemo(c.show_demo_accounts)).catch(() => setShowDemo(false)); }, []);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.post("/api/auth/login", { email, password: pw });
      // 브라우저 비밀번호 관리자에 저장 제안(Owner 2026-12-09). 비밀번호는 브라우저가 암호화 보관하며 사이트는 따로 저장하지 않는다.
      try {
        const PC = (window as any).PasswordCredential;
        if (PC && navigator.credentials) await navigator.credentials.store(new PC({ id: email, password: pw, name: email }));
      } catch { /* 지원하지 않는 브라우저(사파리 등)는 폼 제출로 저장 제안 */ }
      markLoginNotice();
      const next = new URLSearchParams(location.search).get("next") || "/";
      location.href = next.startsWith("/") ? next : "/";
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="login-wrap">
    <form className="login" onSubmit={submit} aria-label="로그인" method="post" action="/login" autoComplete="on">
      <span className="mark" aria-hidden="true" />
      <h1>Labmediline</h1>
      <p className="note" style={{ textAlign: "center", margin: 0 }}>직원별 개인 업무 에이전트 · 다른 직원의 세션은 열람할 수 없습니다.</p>
      <div className="card">
      <label htmlFor="email">이메일<input id="email" name="username" type="email" inputMode="email" className="input" autoComplete="username" autoCapitalize="none" spellCheck={false} value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
      <label htmlFor="password">비밀번호<input id="password" name="password" className="input" type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} required /></label>
      {err && <div className="state err" role="alert">{err}</div>}
      <button className="btn pri" type="submit" disabled={busy}>{busy ? "확인 중…" : "로그인"}</button>
      </div>
      {showDemo && <div className="note" style={{ textAlign: "center" }}>로컬 데모(합성 데이터): admin@demo.local · staff.a@demo.local · staff.b@demo.local (직원B 는 거래처 범위 제한)</div>}
    </form>
    </div>
  );
}
