"use client";
/** 나에게 온 질문·협조 요청(Owner 2026-12-14) — Hermes·동료가 보낸 질문을 먼저 보여 주고 바로 답한다.
 *  사내 DB 에는 답만 저장(대화 원문은 공유되지 않음). 채팅에서 AI 에게 말로 답해도 같은 곳에 저장된다. */
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { errMsg, useToast } from "@/components/ui";

type Q = { task_id: string; question: string; context?: string; asked_by?: string; asked_at?: string; ref?: string | null; link?: string | null };

export function QuestionsCard() {
  const toast = useToast();
  const [items, setItems] = useState<Q[]>([]);
  const [open, setOpen] = useState(true);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const load = () => api.get<{ items: Q[] }>("/api/questions/mine").then((r) => setItems(r.items)).catch(() => setItems([]));
  useEffect(() => { load(); const t = setInterval(load, 60_000); return () => clearInterval(t); }, []);
  if (!items.length) return null;
  const send = async (id: string, quick?: string) => {
    const a = (quick || draft[id] || "").trim();
    if (!a) return;
    setBusy(id);
    try { await api.post(`/api/questions/${id}/answer`, { answer: a }); toast("답을 보냈습니다(사내 DB 에는 답만 저장)"); setDraft((d) => ({ ...d, [id]: "" })); load(); window.dispatchEvent(new Event("lml:badges")); }
    catch (e) { toast(errMsg(e)); } finally { setBusy(null); }
  };
  return (
    <section className="q-card" aria-label="나에게 온 질문">
      <button type="button" className="q-head" onClick={() => setOpen(!open)}>❓ 답해야 할 질문·협조 요청 {items.length}건 {open ? "▾" : "▸"}</button>
      {open && items.map((q) => (
        <div key={q.task_id} className="q-item">
          <div className="q-text"><b>{q.question}</b></div>
          {q.context && <div className="note" style={{ whiteSpace: "pre-wrap" }}>{q.context}</div>}
          {q.link && (q.ref || "").startsWith("assign:") ? <div className="row" style={{ gap: 6 }}>
            <Link className="btn sm" href={q.link}>캘린더에서 배정</Link>
            <button className="btn sm" disabled={busy === q.task_id} onClick={() => send(q.task_id, "확인했어요(배정은 캘린더에서)")}>확인했어요</button>
          </div> : q.link && <div className="row" style={{ gap: 6 }}>
            <Link className="btn sm" href={q.link}>리포트 열어 고치기</Link>
            <button className="btn sm" disabled={busy === q.task_id} onClick={() => send(q.task_id, "수정했어요")}>수정했어요</button>
            <button className="btn sm" disabled={busy === q.task_id} onClick={() => send(q.task_id, "확인해 보니 맞게 적혀 있어요")}>맞게 적혀 있어요</button>
          </div>}
          <div className="note">보낸 사람 {q.asked_by || "-"}{q.asked_at ? ` · ${q.asked_at.slice(0, 16).replace("T", " ")}` : ""}</div>
          <div className="row" style={{ gap: 6 }}>
            <input className="input" style={{ flex: 1 }} placeholder="답 입력(채팅에서 AI 에게 말로 답해도 됩니다)" value={draft[q.task_id] || ""}
              onChange={(e) => setDraft((d) => ({ ...d, [q.task_id]: e.target.value }))} onKeyDown={(e) => { if (e.key === "Enter" && !e.nativeEvent.isComposing) send(q.task_id); }} />
            <button className="btn sm pri" disabled={busy === q.task_id || !(draft[q.task_id] || "").trim()} onClick={() => send(q.task_id)}>답하기</button>
          </div>
        </div>))}
    </section>
  );
}
