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
  // 2026-12-09: 대화는 서버 작업(HERMES_INSTRUCT)으로 보관 — 화면을 닫거나 연결이 끊겨도 처리되고, 다른 기기에서도 이어 본다.
  const CUT = "lml-hermes-cut";   // '새 대화' 기준 시각(이 브라우저 표시용)
  const [items, setItems] = useState<any[]>([]);
  const toMsgs = (xs: any[]) => xs.flatMap((x: any) => [{ role: "user" as const, content: x.question || "" },
    ...(x.answer ? [{ role: "assistant" as const, content: x.answer, meta: `${x.masked ? `가린 항목 ${x.masked}개 · ` : ""}토큰 ${x.usage?.total_tokens ?? "?"}` }]
      : x.error ? [{ role: "assistant" as const, content: "⚠ " + x.error }]
      : ["QUEUED", "RUNNING"].includes(x.status) ? [] : [{ role: "assistant" as const, content: `⚠ 처리 실패(${x.status}) — 다시 보내 주세요` }])]);
  const load = async () => {
    try {
      const r = await api.get("/api/admin/hermes/conversation?limit=40");
      let cut = ""; try { cut = localStorage.getItem(CUT) || ""; } catch { /* 저장소 없음 */ }
      const xs = r.items.filter((x: any) => !cut || (x.created_at || "") > cut);
      setItems(xs); setMsgs(toMsgs(xs));
      const pending = xs.some((x: any) => ["QUEUED", "RUNNING"].includes(x.status));
      setBusy(pending);
      return pending;
    } catch { return false; }
  };
  useEffect(() => { load(); }, []);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {   // 처리 중인 지시가 있으면 3초마다 결과 확인(새로고침·재접속 후에도 이어짐)
    if (!busy) return;
    const t = setInterval(async () => { if (!(await load())) { tasks.reload(); st.reload(); } }, 3000);
    return () => clearInterval(t);
  }, [busy]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [msgs]);
  const newChat = () => { try { localStorage.setItem(CUT, new Date().toISOString()); } catch { /* 저장소 없음 */ } setItems([]); setMsgs([]); };
  const reload = () => { st.reload(); tasks.reload(); };

  const send = async () => {
    const q = text.trim();
    if (!q || busy) return;
    const history = items.filter((x: any) => x.answer).flatMap((x: any) => [{ role: "user", content: x.question || "" }, { role: "assistant", content: x.answer }]);
    setMsgs(m => [...m, { role: "user", content: q }]); setText(""); setBusy(true);
    try { await api.post("/api/admin/hermes/instruct", { text: q, history }); await load(); }
    catch (e) { setMsgs(m => [...m, { role: "assistant", content: "⚠ " + errMsg(e) }]); setBusy(false); }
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
        <button className="btn" style={{ marginLeft: "auto" }} onClick={newChat}>새 대화</button></div>
      <div style={{ maxHeight: 460, overflow: "auto", margin: "12px 0", display: "grid", gap: 8 }}>
        {!msgs.length && <p className="note">데이터 점검·정합성 검증·파이프라인 상태·정책 정리 등을 지시하세요. 변경이 필요하면 Hermes 는 아래 '제안 작업'에 승인 대기로만 올립니다.</p>}
        {msgs.map((m, i) => <div key={i} style={{ justifySelf: m.role === "user" ? "end" : "start", maxWidth: "85%", whiteSpace: "pre-wrap",
          padding: "8px 12px", borderRadius: 12, background: m.role === "user" ? "var(--accent-soft, #1f3a3a)" : "var(--surface-2, #2a2a2a)" }}>
          {m.content}{m.meta && <div className="note">{m.meta}</div>}</div>)}
        {busy && <div className="note">Hermes 처리 중… (화면을 닫아도 서버에서 계속 처리되고, 다시 열면 결과가 보입니다)</div>}
        <div ref={end} />
      </div>
      <textarea rows={3} style={{ width: "100%" }} value={text} onChange={e => setText(e.target.value)}
        onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
        placeholder="예: 최근 실패한 데이터 적재를 점검하고 원인과 재처리 방안을 정리해 줘 (Enter 전송, Shift+Enter 줄바꿈)" />
      <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <button className="btn primary" disabled={busy || !s?.enabled || s?.killed} onClick={send}>보내기</button>
        <span className="note">대화는 서버에 보관됩니다(Owner 전용). 전화번호·주민번호·이메일·키 형태는 저장·전송 전에 가려집니다.</span>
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
    <Cleanup onDone={() => st.reload()} />
  </div>;
}

/** Owner 2026-12-09: 처리 실패 문서·격리 작업을 골라 'Owner 승인 삭제'(보존형 — 원본·이력은 남기고 상태만 정리). */
function Cleanup({ onDone }: { onDone: () => void }) {
  const toast = useToast();
  const q = useApi<any>("/api/admin/hermes/cleanup");
  const [sel, setSel] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const docs = q.data?.documents || [], jobs = q.data?.jobs || [];
  if (!docs.length && !jobs.length) return <div className="card" style={{ marginTop: 16 }}><h3>실패·격리 정리</h3><p className="note">정리할 실패 문서·격리 작업이 없습니다.</p></div>;
  const tg = (k: string) => setSel({ ...sel, [k]: !sel[k] });
  const picked = Object.keys(sel).filter((k) => sel[k]);
  const go = async () => {
    if (!picked.length || !confirm(`선택한 ${picked.length}건을 'Owner 승인 삭제'로 정리할까요? 원본 파일과 이력은 남고 목록에서만 빠집니다.`)) return;
    setBusy(true);
    try {
      const r = await api.post("/api/admin/hermes/cleanup", { document_ids: picked.filter((k) => k.startsWith("d:")).map((k) => k.slice(2)),
        job_ids: picked.filter((k) => k.startsWith("j:")).map((k) => k.slice(2)), note: "Hermes 화면에서 Owner 지시" });
      toast(`정리 완료 — 문서 ${r.documents.length}건 · 작업 ${r.jobs.length}건${r.skipped.length ? ` · 건너뜀 ${r.skipped.length}` : ""}`);
      setSel({}); q.reload(); onDone();
    } catch (e) { toast(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <div className="card" style={{ marginTop: 16 }}>
      <h3>실패·격리 정리 (Owner 승인 삭제)</h3>
      <p className="note">고른 항목만 정리합니다. 원본 파일·추출 내용·작업 이력은 지우지 않고 &lsquo;[Owner 승인 삭제 날짜]&rsquo; 표시를 남깁니다. 저장 공간 부족으로 실패한 문서는 볼륨 확장 후 &lsquo;재시도&rsquo;할 수 있으니 필요하면 남겨 두세요.</p>
      <div className="tbl"><table><thead><tr><th></th><th>항목</th><th>유형</th><th>오류</th></tr></thead><tbody>
        {docs.map((d: any) => <tr key={d.document_id}><td><input type="checkbox" aria-label={`${d.code} 선택`} checked={!!sel["d:" + d.document_id]} onChange={() => tg("d:" + d.document_id)} /></td>
          <td>{d.code} {d.filename}{d.pages ? <span className="note"> · {d.pages}쪽</span> : null}</td><td className="note">{d.data_type}</td>
          <td className="note">{d.storage_full ? "저장 공간 부족(K2)" : d.error || "—"}</td></tr>)}
        {jobs.map((j: any) => <tr key={j.job_id}><td><input type="checkbox" aria-label={`${j.code} 선택`} checked={!!sel["j:" + j.job_id]} onChange={() => tg("j:" + j.job_id)} /></td>
          <td>{j.code} 작업</td><td className="note">{j.kind} · {j.status}</td><td className="note">{j.error || "—"}</td></tr>)}
      </tbody></table></div>
      <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
        <button className="btn" onClick={() => setSel(Object.fromEntries([...docs.filter((d: any) => !d.storage_full).map((d: any) => ["d:" + d.document_id, true]), ...jobs.map((j: any) => ["j:" + j.job_id, true])]))}>저장 공간 부족 외 전체 선택</button>
        <button className="btn primary" disabled={busy || !picked.length} onClick={go}>{busy ? "정리 중…" : `선택 ${picked.length}건 Owner 승인 삭제`}</button>
      </div>
    </div>);
}
