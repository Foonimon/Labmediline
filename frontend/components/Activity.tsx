"use client";
import { useEffect, useState } from "react";
import { api, qs } from "@/lib/api";
import { useMe } from "@/components/Shell";

const TYPE: Record<string, string> = { VISIT: "방문", REMOTE: "원격 지원", CALL: "통화", EDUCATION: "교육", SALES_CONTACT: "영업 접촉", QUOTE: "견적", DEMO: "시연", INSTALL: "설치", SETUP: "신규 거래처 세팅", INTERNAL: "내부 업무", OTHER: "기타" };
const hm = (s?: string | null) => (s ? new Date(s).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Seoul" }) : "");

/** A34 공통 업무 활동 카드: AI 가 만든 초안을 직원이 확인(확정). 확인 ≠ 독립 검수. */
export function ActivityCard({ id, initial }: { id: string; initial?: any }) {
  const [a, setA] = useState<any>(initial || null);
  const [err, setErr] = useState("");
  const me = useMe();
  useEffect(() => { if (!initial) api.get(`/api/activities/${id}`).then(setA).catch((e) => setErr(String(e?.message || e))); }, [id, initial]);
  if (err) return <div className="note">업무 활동을 불러오지 못했습니다: {err}</div>;
  if (!a) return <div className="note">업무 활동 불러오는 중…</div>;
  const canEdit = !!me && (me.role === "ADMIN" || me.user_id === a.performer_user_id) && a.confirmation_status !== "CANCELLED";
  const confirm = async () => { try { setA(await api.post(`/api/activities/${id}/confirm`)); } catch (e: any) { setErr(String(e?.message || e)); } };
  return (
    <div className="src" style={{ marginTop: 6 }}>
      <b>업무 활동 · {TYPE[a.activity_type] || a.activity_type}</b> <span className="note">{a.occurred_on}{a.start_at ? ` ${hm(a.start_at)}` : ""}{a.end_at ? `~${hm(a.end_at)}` : ""}{a.duration_min != null ? ` (${a.duration_min}분)` : ""} · {a.customer || "거래처 없음"} · {a.performer_department || "부서 미지정"}</span>
      {[["목적", a.purpose], ["내용", a.detail], ["조치", a.action], ["결과", a.result], ["후속", a.follow_up]].filter(([, v]) => v).map(([k, v]) => <div className="note" key={k}>{k}: {v}</div>)}
      <CoPerformers a={a} canEdit={canEdit} onSaved={setA} />
      <div className="row" style={{ gap: 6, marginTop: 4 }}>
        {a.confirmation_status === "DRAFT"
          ? <button className="btn sm pri" onClick={(e) => { e.stopPropagation(); confirm(); }}>내용 확인(확정)</button>
          : <span className="tag">{a.confirmation_status === "CONFIRMED" ? "직원 확인됨" : a.confirmation_status}</span>}
        <span className="note">독립 검수: {a.review_status === "PENDING_AI" ? "대기" : a.review_status === "NOT_NEEDED" ? "해당 없음(대화 원문 없음)" : a.review_status}</span>
      </div>
    </div>
  );
}


/** REC-08 (AF-07, 인터뷰 15): 공동 수행자 — 주담당자 본인·관리자가 정정. 각 참여자 개인 실적 1건, 팀은 활동 1건(서버 집계). */
function CoPerformers({ a, canEdit, onSaved }: { a: any; canEdit: boolean; onSaved: (v: any) => void }) {
  const [edit, setEdit] = useState(false);
  const [sel, setSel] = useState<any[]>(a.co_performers || []);
  const [q, setQ] = useState("");
  const [opts, setOpts] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    if (!edit) return;
    const t = setTimeout(() => api.get("/api/lookup/staff" + qs({ q, limit: 20 })).then((r) => setOpts(r.items)).catch(() => setOpts([])), 200);
    return () => clearTimeout(t);
  }, [q, edit]);
  const names = (a.co_performers || []).map((x: any) => x.name + (x.department ? `(${x.department})` : "")).join(", ");
  if (!edit) return (
    <div className="note" onClick={(e) => e.stopPropagation()}>공동 수행: {names || "없음"}
      {canEdit && <> <button className="btn sm" onClick={() => { setSel(a.co_performers || []); setEdit(true); }}>편집</button></>}</div>);
  const save = async () => {
    try { onSaved(await api.put(`/api/activities/${a.activity_id}/participants`, { co_performer_user_ids: sel.map((x) => x.user_id), note: "화면에서 공동 수행자 정정" })); setEdit(false); setMsg(""); }
    catch (e: any) { setMsg(String(e?.message || e)); }
  };
  return (
    <div className="src" onClick={(e) => e.stopPropagation()}>
      <div className="row" style={{ gap: 4, flexWrap: "wrap" }}>
        {sel.map((x) => <span className="tag" key={x.user_id}>{x.name} <button className="btn sm" aria-label={`${x.name} 빼기`} onClick={() => setSel(sel.filter((y) => y.user_id !== x.user_id))}>×</button></span>)}
        {!sel.length && <span className="note">공동 수행자 없음</span>}
      </div>
      <input className="input" placeholder="동료 이름 검색" value={q} onChange={(e) => setQ(e.target.value)} aria-label="공동 수행자 검색" />
      <div className="row" style={{ gap: 4, flexWrap: "wrap" }}>
        {opts.filter((o) => o.user_id !== a.performer_user_id && !sel.some((x) => x.user_id === o.user_id)).slice(0, 8).map((o) => (
          <button className="btn sm" key={o.user_id} onClick={() => setSel([...sel, o])}>+ {o.name}{o.department ? `(${o.department})` : ""}</button>))}
      </div>
      <div className="row" style={{ gap: 6 }}><button className="btn sm pri" onClick={save}>저장</button><button className="btn sm" onClick={() => setEdit(false)}>취소</button>
        <span className="note">참여자 각자 개인 실적 1건, 팀 실적은 활동 1건으로 집계됩니다.</span></div>
      {msg && <div className="note" style={{ color: "var(--bad)" }}>{msg}</div>}
    </div>);
}
