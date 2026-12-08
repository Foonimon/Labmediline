"use client";
// Owner 2026-12-08: 대화 중 '사내 DB 저장'한 내용(공용 지식) — 모든 직원 열람·검색, 관리자·실무 팀장 수정·삭제(저장한 직원은 수정). 변경은 새 버전으로 보존.
import { useState } from "react";
import { api, kst, qs } from "@/lib/api";
import { errMsg, Guard, useApi, useToast } from "@/components/ui";
import { useMe } from "@/components/Shell";

export default function Knowledge() {
  const me = useMe();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [tick, setTick] = useState(0);
  const [edit, setEdit] = useState<{ id: string; text: string; version: number } | null>(null);
  const data = useApi<any>("/api/knowledge" + qs({ q: term, t: tick }), [term, tick]);
  const save = async () => {
    if (!edit) return;
    try { await api.put(`/api/knowledge/${edit.id}`, { content: edit.text, expected_version: edit.version }); setEdit(null); setTick(t => t + 1); toast("수정했습니다(이전 내용은 이력으로 보존)"); }
    catch (e) { toast(errMsg(e)); }
  };
  const remove = async (id: string, version: number) => {
    if (!confirm("이 항목을 삭제할까요? (이력은 보존되고 검색에서 빠집니다)")) return;
    try { await api.del(`/api/knowledge/${id}?expected_version=${version}`); setTick(t => t + 1); toast("삭제했습니다"); }
    catch (e) { toast(errMsg(e)); }
  };
  return (
    <>
      <div className="head"><div><h1>사내 지식 (대화 저장)</h1>
        <p>AI 채팅·에이전트 대화에서 &lsquo;DB 저장&rsquo;을 누르거나 &ldquo;이 내용 사내 DB에 저장해&rdquo;라고 한 내용입니다. 모든 직원의 AI 가 검색해 씁니다. 관리자·실무 팀장이 수정·삭제할 수 있고, 저장한 직원은 수정할 수 있습니다. 웹검색 내용은 별도 승인·검수 흐름으로만 저장됩니다.</p></div></div>
      <section className="panel">
        <form className="row" onSubmit={e => { e.preventDefault(); setTerm(q); }}>
          <input className="input" value={q} onChange={e => setQ(e.target.value)} placeholder="내용 검색" aria-label="내용 검색" />
          <button className="btn sm">검색</button>
        </form>
        <Guard q={data}>{(d) => d.items.length === 0 ? <div className="state">저장된 내용이 없습니다. 채팅 말풍선의 &lsquo;DB 저장&rsquo;으로 추가하세요.</div> : (
          <div className="stack">
            {d.items.map((x: any) => {
              const mine = x.saved_by_id === me?.user_id;
              const canEdit = d.can_manage || mine;
              return <div key={x.knowledge_id} className="card">
                {edit && edit.id === x.knowledge_id ? <>
                  <textarea rows={5} style={{ width: "100%" }} value={edit.text} maxLength={4000} onChange={e => setEdit({ ...edit, text: e.target.value })} aria-label="수정 내용" />
                  <div className="row"><button className="btn sm pri" disabled={edit.text.trim().length < 2} onClick={save}>저장</button><button className="btn sm" onClick={() => setEdit(null)}>취소</button></div>
                </> : <div style={{ whiteSpace: "pre-wrap" }}>{x.content}</div>}
                <div className="row note">
                  <span>저장: {x.saved_by || "—"} · 버전 {x.version} · {kst(x.updated_at)}</span>
                  {canEdit && edit?.id !== x.knowledge_id && <button className="btn sm" onClick={() => setEdit({ id: x.knowledge_id, text: x.content, version: x.version })}>수정</button>}
                  {d.can_manage && <button className="btn sm" onClick={() => remove(x.knowledge_id, x.version)}>삭제</button>}
                </div>
              </div>;
            })}
          </div>)}</Guard>
      </section>
    </>
  );
}
