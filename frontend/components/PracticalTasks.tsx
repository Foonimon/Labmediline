"use client";
import { useRef, useState } from "react";
import { api, kst, newRequestId } from "@/lib/api";
import { errMsg, useToast } from "@/components/ui";

export type PracticalTask = {
  task_id: string; title: string; kind: string; status: string; priority: string;
  description: string; due_date: string | null; planned_date: string | null;
  customer_id: string | null; result: string; follow_up: string; revision: number;
  overdue: boolean; result_provenance: string | null; completed_at: string | null;
  links: {link_id: string; kind: string; ref_id: string; verification_status: string}[];
};
export type PersonalEvent = {event_id: string; title: string; kind: string; start_date: string | null; start_time: string; status: string; customer_id: string | null; task_id: string | null};
const STATUS: Record<string,string> = {OPEN:"접수",ASSIGNED:"배정",IN_PROGRESS:"진행 중",WAITING:"확인 대기",FOLLOW_UP:"후속 조치",COMPLETED:"완료",CANCELLED:"취소"};
const STATUS_PILL: Record<string,string> = {OPEN:"p-gray",ASSIGNED:"p-info",IN_PROGRESS:"p-info",WAITING:"p-warn",FOLLOW_UP:"p-warn",COMPLETED:"p-ok",CANCELLED:"p-gray"};  // 표시 색상만
const PRIORITY: Record<string,string> = {LOW:"낮음",NORMAL:"보통",HIGH:"높음",URGENT:"긴급"};
const NEXT: Record<string,string[]> = {OPEN:["ASSIGNED","IN_PROGRESS","WAITING","CANCELLED"],ASSIGNED:["IN_PROGRESS","WAITING","CANCELLED"],IN_PROGRESS:["WAITING","FOLLOW_UP","COMPLETED","CANCELLED"],WAITING:["IN_PROGRESS","FOLLOW_UP","CANCELLED"],FOLLOW_UP:["IN_PROGRESS","WAITING","COMPLETED","CANCELLED"],COMPLETED:[],CANCELLED:[]};
const KIND: Record<string,string> = {VISIT:"방문",CONTACT:"연락",SERVICE:"장애 처리",QC_CAL:"QC·Cal",FOLLOW_UP:"후속 업무",OTHER:"기타"};

export function TaskSummary({summary}: {summary: Record<string,number>}) {
  return <div className="grid g4">{[["total","전체 업무"],["open","미완료"],["in_progress","진행 중"],["completed","완료"],["overdue","기한 초과"],["follow_up","후속 조치"]].map(([k,label])=><div className="kpi" key={k}><span className="l">{label}</span><span className="v">{summary[k] ?? 0}</span><span className="s">실무 업무 ID 기준</span></div>)}</div>;
}
export function TaskBoard({items,events=[],reload,editable=false}: {items:PracticalTask[];events?:PersonalEvent[];reload:()=>void;editable?:boolean}) {
  const toast=useToast();
  const [filter,setFilter]=useState("OPEN");
  const [title,setTitle]=useState(""); const [kind,setKind]=useState("OTHER");
  const [desc,setDesc]=useState(""); const [priority,setPriority]=useState("NORMAL");
  const [due,setDue]=useState(""); const [planned,setPlanned]=useState("");
  const [fromEvent,setFromEvent]=useState(""); const [busy,setBusy]=useState(false);
  const pending=useRef<{signature:string;key:string}|null>(null);
  const create=async()=>{
    if(!title.trim()||busy)return;
    const e=events.find(x=>x.event_id===fromEvent);
    const body={title:title.trim(),kind,description:desc,priority,due_date:due||null,planned_date:planned||null,customer_id:e?.customer_id??null};
    const signature=JSON.stringify(body);
    if(pending.current&&pending.current.signature!==signature){toast("이전 등록 결과가 미확인입니다. 화면을 새로고침해 업무 생성 여부를 확인하세요.",true);return;}
    if(!pending.current)pending.current={signature,key:newRequestId()};
    setBusy(true);
    try {
      const t=await api.post<PracticalTask>("/api/practical/tasks",{...body,request_key:pending.current.key});
      pending.current=null;setTitle("");setDesc("");setFromEvent("");setDue("");setPlanned("");
      if(e){try{await api.post(`/api/practical/tasks/${t.task_id}/links`,{kind:"event_id",ref_id:e.event_id,expected_revision:t.revision});}catch(x){toast("업무는 등록됐지만 일정 연결 실패: "+errMsg(x),true);reload();return;}}
      toast("실무 업무를 등록했습니다.");reload();
    }catch(x){toast(errMsg(x),true);}finally{setBusy(false);}
  };
  const rows=items.filter(t=>filter==="ALL" || filter==="OVERDUE"&&t.overdue || filter==="OPEN"&&!['COMPLETED','CANCELLED'].includes(t.status) || filter===t.status);
  return <section className="panel"><header><h2>공통 실무 업무</h2><select aria-label="업무 상태 필터" value={filter} onChange={e=>setFilter(e.target.value)}><option value="OPEN">미완료 전체</option><option value="ALL">전체</option><option value="OVERDUE">기한 초과</option><option value="IN_PROGRESS">진행 중</option><option value="FOLLOW_UP">후속 조치</option><option value="COMPLETED">완료</option><option value="CANCELLED">취소</option></select></header>
    {editable&&<form className="task-form col" onSubmit={e=>{e.preventDefault();void create();}}><h3>새 실무 업무 등록</h3><label>업무 제목<input required maxLength={200} value={title} onChange={e=>setTitle(e.target.value)}/></label><div className="row"><label>유형<select value={kind} onChange={e=>setKind(e.target.value)}>{Object.entries(KIND).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label><label>우선순위<select value={priority} onChange={e=>setPriority(e.target.value)}>{Object.entries(PRIORITY).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label></div><label>설명<textarea maxLength={4000} value={desc} onChange={e=>setDesc(e.target.value)}/></label><div className="row"><label>시작 예정일<input type="date" value={planned} onChange={e=>setPlanned(e.target.value)}/></label><label>처리 기한<input type="date" value={due} onChange={e=>setDue(e.target.value)}/></label></div><label>기존 일정 연결 (선택)<select value={fromEvent} onChange={e=>setFromEvent(e.target.value)}><option value="">연결하지 않음</option>{events.filter(e=>!e.task_id).map(e=><option value={e.event_id} key={e.event_id}>{e.start_date||"날짜 미정"} {e.title}</option>)}</select></label><button type="submit" className="btn pri" disabled={busy||!title.trim()}>업무 등록</button><p className="note">조회나 일정 종료는 실무 완료로 집계되지 않습니다. 담당자는 본인으로 등록됩니다.</p></form>}
    {rows.length===0?<div className="state">해당 업무가 없습니다.</div>:rows.map(t=><TaskRow key={`${t.task_id}:${t.revision}`} task={t} events={events} editable={editable} reload={reload}/>)}
  </section>;
}
function TaskRow({task:t,events,editable,reload}: {task:PracticalTask;events:PersonalEvent[];editable:boolean;reload:()=>void}) {
  const toast=useToast(); const [status,setStatus]=useState(t.status);const [result,setResult]=useState(t.result||"");const [follow,setFollow]=useState(t.follow_up||"");
  const [busy,setBusy]=useState(false); const [eventId,setEventId]=useState("");const [history,setHistory]=useState<any[]|null>(null);
  const [due,setDue]=useState(t.due_date||""); const [priority,setPriority]=useState(t.priority);
  const terminal=['COMPLETED','CANCELLED'].includes(t.status);
  const save=async()=>{setBusy(true);try{await api.patch(`/api/practical/tasks/${t.task_id}`,{expected_revision:t.revision,status,result,follow_up:follow,due_date:due||null,priority});toast("업무 상태가 갱신됐습니다.");reload();}catch(e){toast(errMsg(e),true);}finally{setBusy(false);}};
  const link=async()=>{setBusy(true);try{await api.post(`/api/practical/tasks/${t.task_id}/links`,{expected_revision:t.revision,kind:"event_id",ref_id:eventId});reload();}catch(e){toast(errMsg(e),true);}finally{setBusy(false);}};
  return <article className={`task-card col st-${t.status}${t.overdue?" overdue":""}`}><div className="row"><b>{t.title}</b><span className={"pill "+(STATUS_PILL[t.status]||"p-gray")}>{STATUS[t.status]||t.status}</span>{t.overdue&&<span className="pill p-bad">기한 초과</span>}</div><div className="note">{KIND[t.kind]||t.kind} · {PRIORITY[t.priority]||t.priority} · 기한 {t.due_date||"없음"} · v{t.revision}</div>{t.description&&<p>{t.description}</p>}{t.result&&<p>처리 결과 (직원 보고): {t.result}</p>}{t.follow_up&&<p>후속 조치: {t.follow_up}</p>}{t.completed_at&&<div className="note">완료 기록: {kst(t.completed_at)}</div>}
    <details><summary>연결된 원본 {t.links.length}건</summary>{t.links.map(l=><div className="note" key={l.link_id}>{l.kind} · {l.verification_status} · {l.kind==="report_id"?<a href={`/reports/${l.ref_id}`}>서비스리포트 보기</a>:l.kind==="event_id"?<a href="/dashboard">일정 보기</a>:l.ref_id}</div>)}<div className="note">업무 상태와 원본 검증 상태는 독립적입니다.</div></details>
    {editable&&!terminal&&<details><summary>상태·기한·처리 결과 수정</summary><div className="col"><label>상태<select value={status} onChange={e=>setStatus(e.target.value)}>{[t.status,...(NEXT[t.status]||[])].map(s=><option key={s} value={s}>{STATUS[s]}</option>)}</select></label><label>처리 결과 (직원 보고)<textarea maxLength={4000} value={result} onChange={e=>setResult(e.target.value)}/></label><label>후속 조치<textarea maxLength={4000} value={follow} onChange={e=>setFollow(e.target.value)}/></label><div className="row"><label>기한<input type="date" value={due} onChange={e=>setDue(e.target.value)}/></label><label>우선순위<select value={priority} onChange={e=>setPriority(e.target.value)}>{Object.entries(PRIORITY).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label></div><button className="btn pri" disabled={busy||status==='COMPLETED'&&!result.trim()||status==='FOLLOW_UP'&&!follow.trim()} onClick={()=>void save()}>변경 저장</button></div></details>}
    {editable&&events.some(e=>!e.task_id&&e.customer_id===t.customer_id)&&<div className="row"><select aria-label="기존 일정 추가 연결" value={eventId} onChange={e=>setEventId(e.target.value)}><option value="">추가 방문·일정 연결</option>{events.filter(e=>!e.task_id&&e.customer_id===t.customer_id).map(e=><option key={e.event_id} value={e.event_id}>{e.title} · {e.start_date||"날짜 미정"}</option>)}</select><button className="btn" disabled={busy||!eventId} onClick={()=>void link()}>연결</button></div>}
    <button className="btn sm" onClick={async()=>{try{const h=await api.get(`/api/practical/tasks/${t.task_id}/history`);setHistory(h.items);}catch(e){toast(errMsg(e),true);}}}>변경 이력 조회</button>{history&&<div>{history.map(h=><div className="note" key={h.revision}>v{h.revision} · {kst(h.created_at)} · {STATUS[h.snapshot.status]||h.snapshot.status}</div>)}</div>}
  </article>;
}
