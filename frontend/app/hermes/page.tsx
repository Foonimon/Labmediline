"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { errMsg, useApi, useToast } from "@/components/ui";

/** Hermes 중앙 오케스트레이터 지휘(관리자 전용, PROPOSED). 기본 꺼짐. 제안 작업은 승인 전 실행되지 않는다. */
export default function HermesConsole() {
  const toast = useToast();
  const st = useApi<any>("/api/admin/hermes/status");
  const tasks = useApi<any>("/api/admin/hermes/tasks");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<any>(null);
  const reload = () => { st.reload(); tasks.reload(); };

  const send = async () => {
    if (!text.trim()) return;
    setBusy(true);
    try { setAnswer(await api.post("/api/admin/hermes/instruct", { text })); tasks.reload(); }
    catch (e) { toast(errMsg(e)); } finally { setBusy(false); st.reload(); }
  };
  const decide = async (id: string, decision: string) => {
    try { await api.post(`/api/admin/hermes/tasks/${id}/decide`, { decision }); tasks.reload(); st.reload(); } catch (e) { toast(errMsg(e)); }
  };
  const kill = async (on: boolean) => {
    if (on && !confirm("Hermes 를 비상 중지합니다. 지시와 도구 호출이 모두 막힙니다.")) return;
    try { await api.post("/api/admin/hermes/kill", { on, reason: on ? "관리자 비상 중지" : "관리자 재개" }); st.reload(); } catch (e) { toast(errMsg(e)); }
  };
  const s = st.data;
  const label: Record<string, string> = { AWAITING_APPROVAL: "승인 대기", APPROVED: "승인됨", REJECTED: "거절", CANCELLED: "중지" };

  return <div className="page">
    <div className="page-head"><div><h1>중앙 AI (Hermes)</h1>
      <p>관리자 자연어 지시 → Hermes 가 읽기 전용 점검 도구로 상태를 보고, 변경이 필요하면 승인 대기 작업으로만 제안합니다. 승인 전에는 아무것도 실행되지 않습니다.</p></div>
      <button className="btn" onClick={reload}>새로고침</button></div>
    <div className="card" style={{ display: "flex", gap: 16, flexWrap: "wrap", alignItems: "center" }}>
      {s ? <>
        <span>연결: <b>{!s.enabled ? "꺼짐" : s.health?.reachable ? "정상" : "응답 없음"}</b></span>
        <span>회로 차단: <b>{s.circuit === "OPEN" ? "열림(차단 중)" : "닫힘"}</b></span>
        <span>비상 중지: <b>{s.killed ? "중지됨" : "아니오"}</b></span>
        <span>승인 대기: <b>{s.pending_approvals}</b></span>
        {s.health?.detail?.version && <span className="note">Hermes {s.health.detail.version}</span>}
        <span style={{ marginLeft: "auto" }}>{s.killed
          ? <button className="btn" onClick={() => kill(false)}>재개</button>
          : <button className="btn danger" onClick={() => kill(true)}>비상 중지</button>}</span>
      </> : <span className="note">상태 불러오는 중…</span>}
    </div>
    <div className="card" style={{ marginTop: 16 }}>
      <h3>지시</h3>
      <textarea rows={3} style={{ width: "100%" }} value={text} onChange={e => setText(e.target.value)}
        placeholder="예: 데이터 처리 실패와 미처리 업무를 점검하고 필요한 조치를 승인 대기로 제안해 줘" />
      <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <button className="btn primary" disabled={busy || !s?.enabled || s?.killed} onClick={send}>{busy ? "Hermes 처리 중…" : "보내기"}</button>
        <span className="note">전화번호·주민번호·이메일·키 형태는 보내기 전에 가려집니다.</span>
      </div>
      {answer && <div style={{ marginTop: 12, whiteSpace: "pre-wrap" }}>{answer.answer}
        <div className="note">{answer.masked ? `가린 항목 ${answer.masked}개 · ` : ""}토큰 {answer.usage?.total_tokens ?? "?"}</div></div>}
    </div>
    <div className="card" style={{ marginTop: 16 }}>
      <h3>제안 작업</h3>
      <div className="tbl"><table><thead><tr><th>#</th><th>제목</th><th>유형</th><th>위험</th><th>상태</th><th></th></tr></thead><tbody>
        {(tasks.data?.items || []).map((t: any) => <tr key={t.task_id}>
          <td>{t.no}</td><td>{t.title}<div className="note">{t.description}</div></td><td>{t.action_type}</td><td>{t.risk}</td>
          <td>{label[t.status] || t.status}</td>
          <td style={{ whiteSpace: "nowrap" }}>{t.status === "AWAITING_APPROVAL" && <>
            <button className="btn" onClick={() => decide(t.task_id, "APPROVE")}>승인</button>{" "}
            <button className="btn" onClick={() => decide(t.task_id, "REJECT")}>거절</button></>}
            {t.status === "APPROVED" && <button className="btn" onClick={() => decide(t.task_id, "STOP")}>중지</button>}</td>
        </tr>)}
        {!(tasks.data?.items || []).length && <tr><td colSpan={6} className="note">제안된 작업이 없습니다.</td></tr>}
      </tbody></table></div>
      <p className="note">승인은 결정 기록이며 자동 실행이 아닙니다. 실제 실행 연결은 작업 유형별로 별도 승인 후 추가합니다.</p>
    </div>
  </div>;
}
