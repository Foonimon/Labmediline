"use client";
import { useState } from "react";
import { api, qs } from "@/lib/api";
import { Guard, useApi } from "@/components/ui";
import { useMe } from "@/components/Shell";
import { ActivityCard } from "@/components/Activity";

/** 0018 (A34·A33 §11·§13): 공통 업무 활동, 공용 메모 승인(실무 팀장·관리자), 실무 팀장 지정(관리자). */
export default function Activities() {
  const me = useMe();
  const admin = me?.role === "ADMIN";
  const [mine, setMine] = useState(true);
  const [tick, setTick] = useState(0);
  const acts = useApi<any>("/api/activities" + qs({ mine, t: tick }), [mine, tick]);
  const pending = useApi<any>("/api/customer-notes/pending?t=" + tick, [tick]);
  const roles = useApi<any>(admin ? "/api/admin/practice-roles?t=" + tick : null, [admin, tick]);
  const users = useApi<any>(admin ? "/api/admin/users" : null, [admin]);
  const [pick, setPick] = useState({ user_id: "", department_scope: "", reason: "" });
  const act = async (fn: () => Promise<any>) => { try { await fn(); setTick((t) => t + 1); } catch (e: any) { alert(e?.message || e); } };
  const canReview = !pending.error;
  return (
    <>
      <div className="head"><div><h1>업무 활동</h1>
        <p>채팅에서 AI 가 정리한 업무(방문·원격·통화·교육·영업 접촉 등)를 직원이 확인하면 확정됩니다. 관리자 사전 승인은 없고, 확인은 독립 검수와 다릅니다. 시간·결과는 기록된 것만 집계합니다.</p></div>
        <label className="tg"><input type="checkbox" checked={!mine} onChange={(e) => setMine(!e.target.checked)} />팀 활동 보기(팀장·관리자)</label>
      </div>
      <section className="panel"><header><h2>{mine ? "내 활동" : "볼 수 있는 팀 활동"}</h2></header>
        <Guard q={acts}>{(d: any) => d.items.length ? d.items.map((a: any) => <ActivityCard key={a.activity_id + a.version} id={a.activity_id} initial={a} />) : <div className="state">기록된 활동 없음 — 채팅에서 “오늘 ○○병원 방문해서 …했어”처럼 말하면 AI 가 초안을 만듭니다.</div>}</Guard>
      </section>
      {canReview && <section className="panel"><header><h2>공용 메모 승인 대기</h2></header>
        <p className="note">“기억해: …”로 제안된 거래처 특이사항입니다. 승인하면 권한 있는 모든 직원에게 보입니다. 본인 제안은 승인할 수 없습니다.</p>
        <Guard q={pending}>{(d: any) => d.items.length ? d.items.map((n: any) => (
          <div className="src" key={n.note_id}><b>{n.customer}</b> · {n.content}
            <div className="note">{n.author} ({n.author_department || "부서 미지정"}) · {n.created_at.slice(0, 10)}</div>
            <div className="row" style={{ gap: 6 }}>
              <button className="btn sm pri" onClick={() => act(() => api.post(`/api/customer-notes/${n.note_id}/review`, { decision: "APPROVE" }))}>승인</button>
              <button className="btn sm" onClick={() => { const reason = prompt("반려 사유"); if (reason) act(() => api.post(`/api/customer-notes/${n.note_id}/review`, { decision: "REJECT", reason })); }}>반려</button>
            </div></div>)) : <div className="state">승인 대기 메모 없음</div>}</Guard>
      </section>}
      {admin && <section className="panel"><header><h2>실무 팀장 지정 (관리자)</h2></header>
        <p className="note">정확한 직원 계정을 골라 지정합니다(이름 자동 매핑 없음). 관리자 권한과는 별개이며, 해제하면 즉시 승인 권한이 사라집니다. 담당 부서를 비우면 전 부서 메모를 승인합니다.</p>
        <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
          <select value={pick.user_id} onChange={(e) => setPick({ ...pick, user_id: e.target.value })}>
            <option value="">직원 선택</option>
            {(users.data?.items || []).filter((u: any) => u.active).map((u: any) => <option key={u.user_id} value={u.user_id}>{u.name} · {u.email} · {u.department || "부서 미지정"}</option>)}
          </select>
          <input className="input" placeholder="담당 부서(선택)" value={pick.department_scope} onChange={(e) => setPick({ ...pick, department_scope: e.target.value })} />
          <input className="input" placeholder="지정 사유" value={pick.reason} onChange={(e) => setPick({ ...pick, reason: e.target.value })} />
          <button className="btn sm pri" disabled={!pick.user_id || pick.reason.trim().length < 2} onClick={() => act(() => api.post("/api/admin/practice-roles", pick))}>팀장 지정</button>
        </div>
        <Guard q={roles}>{(d: any) => d.items.map((r: any) => (
          <div className="src" key={r.role_id}>{r.name} · {r.email} · 담당 {r.department_scope || "전 부서"} · {r.revoked_at ? `해제 ${r.revoked_at.slice(0, 10)}` : "유효"}
            {!r.revoked_at && <button className="btn sm" style={{ marginLeft: 8 }} onClick={() => act(() => api.post(`/api/admin/practice-roles/${r.role_id}/revoke`))}>해제</button>}</div>))}</Guard>
      </section>}
    </>
  );
}
