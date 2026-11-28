"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useMe } from "@/components/Shell";
import { errMsg, useToast } from "@/components/ui";

export default function Account() {
  const me = useMe();
  const toast = useToast();
  const [f, setF] = useState({ current: "", new: "", again: "" });
  const save = async () => {
    if (f.new.length < 10) { toast("새 비밀번호는 10자 이상", true); return; }
    if (f.new !== f.again) { toast("새 비밀번호 확인이 다릅니다", true); return; }
    try { await api.post("/api/auth/password", { current: f.current, new: f.new }); toast("비밀번호를 바꿨습니다"); setTimeout(() => (location.href = "/chat"), 800); }
    catch (e) { toast(errMsg(e), true); }
  };
  return (
    <>
      <div className="head"><div><h1>내 계정</h1><p>{me.name} · {me.email} · {me.department} · {me.role === "ADMIN" ? "관리자" : "직원"}</p></div></div>
      <section className="panel" style={{ maxWidth: 520 }}><header><h2>비밀번호 변경</h2></header>
        {me.must_change_password && <div className="note mc-banner">임시 비밀번호로 로그인했습니다. 본인만 아는 비밀번호로 바꿔 주세요.</div>}
        <div style={{ display: "grid", gap: 8, marginTop: 8 }}>
          <input className="input" type="password" aria-label="현재 비밀번호" placeholder="현재(임시) 비밀번호" value={f.current} onChange={(e) => setF({ ...f, current: e.target.value })} />
          <input className="input" type="password" aria-label="새 비밀번호" placeholder="새 비밀번호(10자 이상)" value={f.new} onChange={(e) => setF({ ...f, new: e.target.value })} />
          <input className="input" type="password" aria-label="새 비밀번호 확인" placeholder="새 비밀번호 확인" value={f.again} onChange={(e) => setF({ ...f, again: e.target.value })} />
          <button className="btn primary" onClick={save} disabled={!f.current || !f.new}>변경</button>
        </div>
      </section>
    </>
  );
}
