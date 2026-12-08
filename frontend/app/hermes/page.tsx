"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { errMsg, useApi, useToast } from "@/components/ui";

/** Hermes 중앙 오케스트레이터 지휘(관리자 전용, PROPOSED). 기본 꺼짐. 제안 작업은 승인 전 실행되지 않는다. */
export default function HermesConsole() {
  const toast = useToast();
  const st = useApi<any>("/api/admin/hermes/status");
  const tasks = useApi<any>("/api/admin/hermes/tasks");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [msgs, setMsgs] = useState<{ role: "user" | "assistant"; content: string; meta?: string }[]>([]);
  const end = useRef<HTMLDivElement>(null);
  const KEY = "lml-hermes-chat";
  useEffect(() => { try { const v = localStorage.getItem(KEY); if (v) setMsgs(JSON.parse(v)); } catch { /* 저장소 없음 */ } }, []);
  useEffect(() => { try { localStorage.setItem(KEY, JSON.stringify(msgs.slice(-60))); } catch { /* 저장소 없음 */ } end.current?.scrollIntoView({ block: "end" }); }, [msgs]);
  const reload = () => { st.reload(); tasks.reload(); };

  const send = async () => {
    const q = text.trim();
    if (!q || busy) return;
    const history = msgs.map(({ role, content }) => ({ role, content }));
    setMsgs(m => [...m, { role: "user", content: q }]); setText(""); setBusy(true);
    try {
      // 배포·재시작으로 연결이 끊기면 요청이 끝나지 않을 수 있다 — Hermes 제한 시간(240초)+여유 뒤 끊김으로 안내(2026-12-08)
      const r: any = await Promise.race([api.post("/api/admin/hermes/instruct", { text: q, history }),
        new Promise((_, rej) => setTimeout(() => rej(new Error("응답 연결이 끊겼습니다(서버 재시작 등). 잠시 뒤 다시 보내 주세요 — Hermes 가 처리하던 제안은 아래 '제안 작업'에 생길 수 있습니다.")), 300_000))]);
      setMsgs(m => [...m, { role: "assistant", content: r.answer || "(빈 응답)", meta: `${r.masked ? `가린 항목 ${r.masked}개 · ` : ""}토큰 ${r.usage?.total_tokens ?? "?"}` }]);
      tasks.reload();
    } catch (e) { setMsgs(m => [...m, { role: "assistant", content: "⚠ " + errMsg(e) }]); }
    finally { setBusy(false); st.reload(); }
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
      <div style={{ display: "flex", alignItems: "center" }}><h3 style={{ margin: 0 }}>Hermes 1:1 대화 (Owner 전용)</h3>
        <button className="btn" style={{ marginLeft: "auto" }} onClick={() => setMsgs([])}>새 대화</button></div>
      <div style={{ maxHeight: 460, overflow: "auto", margin: "12px 0", display: "grid", gap: 8 }}>
        {!msgs.length && <p className="note">데이터 점검·정합성 검증·파이프라인 상태·정책 정리 등을 지시하세요. 변경이 필요하면 Hermes 는 아래 '제안 작업'에 승인 대기로만 올립니다.</p>}
        {msgs.map((m, i) => <div key={i} style={{ justifySelf: m.role === "user" ? "end" : "start", maxWidth: "85%", whiteSpace: "pre-wrap",
          padding: "8px 12px", borderRadius: 12, background: m.role === "user" ? "var(--accent-soft, #1f3a3a)" : "var(--surface-2, #2a2a2a)" }}>
          {m.content}{m.meta && <div className="note">{m.meta}</div>}</div>)}
        {busy && <div className="note">Hermes 처리 중…</div>}
        <div ref={end} />
      </div>
      <textarea rows={3} style={{ width: "100%" }} value={text} onChange={e => setText(e.target.value)}
        onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
        placeholder="예: 최근 실패한 데이터 적재를 점검하고 원인과 재처리 방안을 정리해 줘 (Enter 전송, Shift+Enter 줄바꿈)" />
      <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <button className="btn primary" disabled={busy || !s?.enabled || s?.killed} onClick={send}>보내기</button>
        <span className="note">대화는 이 브라우저에만 보관됩니다. 전화번호·주민번호·이메일·키 형태는 보내기 전에 가려집니다.</span>
      </div>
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
