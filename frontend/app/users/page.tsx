"use client";
import { useState } from "react";
import { api, kst } from "@/lib/api";
import { useMe } from "@/components/Shell";
import { errMsg, Guard, Pill, useApi, useToast } from "@/components/ui";

export default function Users() {
  const me = useMe();
  const toast = useToast();
  const [tick, setTick] = useState(0);
  const q = useApi<any>(`/api/admin/users?t=${tick}`, [tick]);
  const [f, setF] = useState({ email: "", name: "", department: "", role: "STAFF", ai_test_enabled: true });
  const [issued, setIssued] = useState<{ email: string; temp_password: string } | null>(null);
  const reload = () => setTick(tick + 1);
  const create = async () => {
    try { const r = await api.post("/api/admin/users", f); setIssued({ email: r.email, temp_password: r.temp_password }); setF({ ...f, email: "", name: "", department: "" }); reload(); }
    catch (e) { toast(errMsg(e), true); }
  };
  const patch = async (id: string, body: any) => { try { await api.patch(`/api/admin/users/${id}`, body); reload(); } catch (e) { toast(errMsg(e), true); } };
  const reset = async (u: any) => {
    if (!confirm(`${u.name}(${u.email}) 비밀번호를 재설정할까요? 기존 비밀번호는 더 이상 쓸 수 없습니다.`)) return;
    try { const r = await api.post(`/api/admin/users/${u.user_id}/reset-password`); setIssued({ email: r.email, temp_password: r.temp_password }); reload(); }
    catch (e) { toast(errMsg(e), true); }
  };
  return (
    <>
      <div className="head"><div><h1>직원 계정</h1>
        <p>팀원별 계정을 만들어 주세요(공용 계정 돌려쓰기 금지). 직원은 본인 개인 에이전트로 채팅하며, 채팅에서 장비 추가·정보 정정을 요청하면 관리자 승인 후 반영됩니다. 임시 비밀번호는 생성 직후 한 번만 보이며, 첫 로그인 후 본인이 변경합니다.</p></div></div>
      {issued && (
        <section className="panel" style={{ borderColor: "var(--warn, #b54708)" }}>
          <b>임시 비밀번호 — 지금 한 번만 표시됩니다</b>
          <div className="row" style={{ marginTop: 6 }}><span>아이디 <b className="mono">{issued.email}</b></span><span>임시 비밀번호 <b className="mono">{issued.temp_password}</b></span>
            <button className="btn sm" onClick={() => { navigator.clipboard?.writeText(`아이디: ${issued.email}\n임시 비밀번호: ${issued.temp_password}`); toast("복사했습니다"); }}>복사</button>
            <button className="btn sm" onClick={() => setIssued(null)}>닫기</button></div>
          <div className="note">본인에게 직접 전달하세요(단체 채팅방 공유 금지). 첫 로그인 후 ‘내 계정’에서 비밀번호를 바꾸도록 안내됩니다.</div>
        </section>
      )}
      <section className="panel"><header><h2>새 계정</h2></header>
        <div className="row" style={{ flexWrap: "wrap" }}>
          <input className="input" aria-label="이메일" placeholder="이메일(로그인 아이디)" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
          <input className="input" aria-label="이름" placeholder="이름" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          <input className="input" aria-label="부서" placeholder="부서(예: 기술부)" value={f.department} onChange={(e) => setF({ ...f, department: e.target.value })} />
          <select className="input" aria-label="역할" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="STAFF">직원</option>{!me.supervisor && <><option value="ADMIN">관리자</option><option value="SUPERVISOR">고객사 관리자</option></>}</select>
          <label className="tg"><input type="checkbox" checked={f.ai_test_enabled} onChange={(e) => setF({ ...f, ai_test_enabled: e.target.checked })} />AI(Gemini) 사용</label>
          <button className="btn primary" disabled={!f.email || !f.name} onClick={create}>계정 만들기</button>
        </div>
      </section>
      <section className="panel"><header><h2>계정 목록</h2></header>
        <Guard q={q}>{(d) => (
          <>
            {!d.ai.enabled && <div className="note">외부 AI 시험이 서버에서 꺼져 있습니다(TEST_AI_ENABLED·Gemini 키). 켜기 전까지 ‘AI 사용’을 켜도 DEMO 응답입니다.</div>}
            <div className="tbl"><table><thead><tr><th>이름 · 이메일</th><th>부서</th><th>역할</th><th>AI</th><th>상태</th><th>생성</th><th></th></tr></thead><tbody>
              {d.items.map((u: any) => (
                <tr key={u.user_id} style={u.active ? undefined : { opacity: 0.55 }}>
                  <td><b>{u.name}</b>{u.user_id === me.user_id && <Pill kind="p-info">본인</Pill>}<div className="note mono">{u.email}</div></td>
                  <td>{u.department || "—"}</td>
                  <td><select className="input" aria-label="역할 변경" value={u.role} disabled={u.user_id === me.user_id || (me.supervisor && u.role !== "STAFF")} title={me.supervisor ? "고객사 관리자는 관리자 권한을 줄 수 없습니다" : undefined} onChange={(e) => patch(u.user_id, { role: e.target.value })}><option value="STAFF">직원</option><option value="ADMIN">관리자</option><option value="SUPERVISOR">고객사 관리자</option></select></td>
                  <td><label className="tg"><input type="checkbox" aria-label="AI 사용" checked={u.ai_test_enabled} onChange={(e) => patch(u.user_id, { ai_test_enabled: e.target.checked })} />Gemini</label></td>
                  <td>{u.active ? <Pill kind="p-ok">사용 중</Pill> : <Pill>비활성</Pill>}{u.must_change_password && <div><Pill kind="p-warn">비밀번호 변경 대기</Pill></div>}</td>
                  <td className="note">{kst(u.created_at)}</td>
                  <td><div className="row">
                    {!(me.supervisor && u.role !== "STAFF") && <button className="btn sm" onClick={() => reset(u)}>비밀번호 재설정</button>}
                    {u.user_id !== me.user_id && !(me.supervisor && u.role !== "STAFF") && <button className="btn sm" onClick={() => patch(u.user_id, { active: !u.active })}>{u.active ? "비활성화" : "다시 사용"}</button>}
                  </div></td>
                </tr>
              ))}
            </tbody></table></div>
          </>
        )}</Guard>
      </section>
    </>
  );
}
