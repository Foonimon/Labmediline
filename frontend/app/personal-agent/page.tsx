"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, kst, newRequestId } from "@/lib/api";
import { Guard, errMsg, useApi, useToast } from "@/components/ui";
import { TaskBoard, TaskSummary, PersonalEvent } from "@/components/PracticalTasks";

export default function PersonalAgentPage(){
  const q=useApi<any>("/api/personal-agent"); const h=useApi<any>("/api/personal-agent/briefings");
  // C16 (A33-DOT-01): 상태 → 대화·알림 | 오늘 브리핑·준비 업무·진행·다음·승인 → 메모리·실행 이력·예약/설정 → 전체 업무·브리핑 이력
  return <><div className="head"><div><h1>Dot · 개인 비서</h1><p>오늘 할 일·방문 준비·알림을 한곳에서. Dot 은 제안·알림만 하고 일정·업무를 스스로 바꾸지 않습니다.</p></div><button className="btn" onClick={()=>{q.reload();h.reload();}}>새로고침</button></div><Guard q={q} what="Dot 조회 중">{d=><>
    <div className="grid g4"><div className="kpi"><span className="l">상태</span><span className="v">{d.active?"활성":"비활성"}</span><span className="s">AI {d.models?.[0]?.model||"미연결"}</span></div><div className="kpi"><span className="l">알림</span><span className="v">{d.dot.alerts.length}</span></div><div className="kpi"><span className="l">진행 중 / 다음</span><span className="v">{d.dot.in_progress.length} / {d.dot.next.length}</span></div><div className="kpi"><span className="l">다음 브리핑</span><span className="s">{d.scheduler_enabled&&d.settings.briefing_enabled?kst(d.next_scheduled_at):"예약 꺼짐"}</span></div></div>
    <div className="split">
      <div className="col">
        <PersonalChat initialId={d.chat_session_id}/>
        <section className="panel"><header><h2>알림</h2></header>{d.dot.alerts.length?d.dot.alerts.map((a:any,i:number)=><div className="src" key={i}>{a.kind==="OVERDUE"||a.kind==="URGENT"?"⚠ ":"• "}{a.href?<Link href={a.href}>{a.text}</Link>:a.text}</div>):<div className="note">새 알림 없음</div>}<ScheduleNotifications items={d.schedule_notifications || []} reload={q.reload}/></section>
      </div>
      <div className="col">
        <section className="panel"><header><h2>오늘 브리핑</h2></header>{d.last_briefing?<div className="note">{d.last_briefing.briefing_date} · {d.last_briefing.read_at?"읽음":"읽지 않음"} · 일정 {d.last_briefing.payload?.events?.length||0}건 · 미완료 업무 {d.last_briefing.payload?.tasks?.length||0}건 — 아래 브리핑 이력에서 전체 보기</div>:<div className="note">생성된 브리핑 없음</div>}<h3>오늘 일정</h3><Events items={d.today_events}/></section>
        <section className="panel"><header><h2>준비 업무 (오늘 방문)</h2></header>{d.dot.prep.length?d.dot.prep.map((v:any)=><div className="src" key={v.event_id}><b>{v.start_time||"시간 미정"} · {v.title}</b><div className="note">타 거래처 동일 모델 사례 {v.similar_cases}건 · 미완료 업무 {v.open_tasks}건</div>{v.checklist.length>0&&<ul className="note" style={{margin:"4px 0 0 16px"}}>{v.checklist.map((c:string,i:number)=><li key={i}>{c}</li>)}</ul>}<Link href={`/records`}>거래처·장비 이력</Link></div>):<div className="note">오늘 방문 일정 없음</div>}</section>
        <section className="panel"><header><h2>진행 중</h2></header>{d.dot.in_progress.length?d.dot.in_progress.map((t:any)=><div className="src" key={t.task_id}>{t.title}{t.due_date?` · ~${t.due_date}`:""}</div>):<div className="note">없음</div>}<h3>다음 할 일</h3>{d.dot.next.length?d.dot.next.map((t:any)=><div className="src" key={t.task_id}>{t.why?<span className="tag">{t.why}</span>:null} {t.title} · {t.priority}{t.due_date?` · ~${t.due_date}`:""}</div>):<div className="note">없음</div>}</section>
        <section className="panel"><header><h2>승인·검증 대기</h2></header>{d.approval.length?d.approval.map((a:any)=><div className="src" key={a.ref_id}>{a.kind==="MASTER_CHANGE"?"정보 정정":"기록 검수"} · {a.status} <Link href={a.kind==="MASTER_CHANGE"?"/changes":"/chat"}>원본 확인</Link></div>):<div className="note">대기 항목 없음</div>}{d.dot.memory.pending_notes>0&&<div className="note">팀장 승인 대기 중인 내 공용 메모 {d.dot.memory.pending_notes}건</div>}</section>
      </div>
    </div>
    <div className="split">
      <section className="panel"><header><h2>메모리 · 실행 이력</h2></header><p>활성 개인 기억 {d.memory_count}건 · 승인 대기 공용 메모 {d.dot.memory.pending_notes}건. 원문과 민감한 기억은 이 화면에서 자동 노출하지 않습니다.</p><h3>최근 실행</h3>{d.jobs.length?d.jobs.map((j:any)=><div className="src" key={j.job_id}>{j.date} · {j.status} · {j.outcome||""}</div>):<div className="note">실행 이력 없음</div>}</section>
      <section className="panel"><header><h2>예약 · 설정</h2></header><Settings key={JSON.stringify(d.settings)} initial={d.settings} reload={q.reload}/></section>
    </div>
    <ScheduleIssues items={d.schedule_issues||[]}/><h3>날짜 미정 일정</h3><Events items={d.undated_events}/><TaskSummary summary={d.summary}/><TaskBoard items={d.tasks} events={[...d.today_events,...d.undated_events]} editable reload={q.reload}/></>}</Guard><section className="panel"><header><h2>업무 브리핑 이력</h2></header><Guard q={h}>{d=>d.items.length?d.items.map((b:any)=><Brief key={b.briefing_id} b={b} reload={()=>{h.reload();q.reload();}}/>):<div className="state">생성된 브리핑 없음</div>}</Guard></section></>;
}
function Events({items}: {items:PersonalEvent[]}){return items.length?items.map(e=><div className="src" key={e.event_id}><b>{e.title}</b><div className="note">{e.start_date||"날짜 미정"} {e.start_time} · 일정 {e.status} {e.task_id?"· 실무 업무 연결됨":"· 실무 업무 미연결"}</div></div>):<div className="note">일정 없음</div>}
function Settings({initial,reload}: {initial:any;reload:()=>void}){const [s,setS]=useState(initial);const [busy,setBusy]=useState(false);const toast=useToast();return <form className="col" onSubmit={async e=>{e.preventDefault();setBusy(true);try{await api.patch("/api/personal-agent/settings",s);toast("설정 저장");reload();}catch(x){toast(errMsg(x),true);}finally{setBusy(false);}}}><label><input type="checkbox" checked={s.briefing_enabled} onChange={e=>setS({...s,briefing_enabled:e.target.checked})}/> 일일 브리핑</label><label>실행 시각 (한국시간)<input type="time" required value={s.briefing_time} onChange={e=>setS({...s,briefing_time:e.target.value})}/></label><label><input type="checkbox" checked={s.reminder_enabled} onChange={e=>setS({...s,reminder_enabled:e.target.checked})}/> 기한 초과 알림</label><label><input type="checkbox" checked={s.suggestion_enabled} onChange={e=>setS({...s,suggestion_enabled:e.target.checked})}/> 후속 조치 제안</label><button className="btn pri" disabled={busy}>저장</button><p className="note">브리핑은 서버에서 생성됩니다. 제안이 일정이나 업무 상태를 자동 변경하지 않습니다.</p></form>}
function Brief({b,reload}:{b:any;reload:()=>void}){const toast=useToast();const p=b.payload;return <article className="src col"><div className="row"><b>{b.briefing_date}</b><span className="note">{b.read_at?"읽음":"읽지 않음"} · {b.delayed?"지연 생성 · ":""}{kst(b.generated_at)}</span><span className="note">DB 기본 브리핑 · 실제 LLM 아님</span></div><h3>확정 일정</h3>{p.events.map((e:any)=><div key={e.event_id}>{e.start_time||"시간 미정"} · {e.title} · {e.status}</div>)}{p.same_start_conflicts.length>0&&<p>동일 시작 시각 일정 {p.same_start_conflicts.length}쌍 확인 필요 (일정 길이 추정 없음)</p>}<h3>미완료 업무 및 우선순위</h3>{p.tasks.map((t:any)=><div key={t.task_id}>{t.title} · {t.priority} · {t.status}{t.overdue?" · 기한 초과":""}</div>)}<h3>방문 준비 근거</h3>{p.visits.map((v:any)=><div key={v.event_id} className="src"><div>장비 {v.device_ids.length}건 · 관련 서비스리포트 {v.service_report_ids.length}건 · QC {v.qc_ids?.length||0}건 · Cal {v.cal_ids?.length||0}건 · 직원 기록 특이사항 {v.staff_note_ids?.length||0}건 · 타 거래처 동일 모델 사례 {v.similar_case_ids?.length||0}건 · 미완료 업무 {v.open_task_ids?.length||0}건</div>{v.checklist?.length>0&&<ul className="note" style={{margin:"4px 0 0 16px"}}>{v.checklist.map((c:string,i:number)=><li key={i}>{c}</li>)}</ul>}{(v.similar_report_ids||[]).map((id:string)=><div key={"s"+id}><Link href={`/reports/${id}`}>타 거래처 동일 모델 사례 리포트</Link></div>)}{v.service_report_ids.map((id:string)=><div key={id}><Link href={`/reports/${id}`}>관련 서비스리포트</Link></div>)}<Link href={`/records`}>거래처·장비 이력 확인</Link></div>)}<ScheduleIssues items={p.schedule_issues||[]} historical/><h3>제안 (미실행)</h3>{p.suggestions.map((s:any)=><div key={s.task_id}>{p.tasks.find((t:any)=>t.task_id===s.task_id)?.title||"업무"} · {s.reason}</div>)}<div className="note">검증·승인 대기 {p.approval.length}건 · 현재 권한 기준 재확인된 원본만 표시</div>{!b.read_at&&<button className="btn" onClick={async()=>{try{await api.post(`/api/personal-agent/briefings/${b.briefing_id}/read`);reload();}catch(e){toast(errMsg(e),true);}}}>읽음 처리</button>}</article>}
function PersonalChat({initialId}:{initialId:string|null}){
  const [sid,setSid]=useState(initialId);const [text,setText]=useState("");const [busy,setBusy]=useState(false);const [run,setRun]=useState<any>(null);const [error,setError]=useState("");const alive=useRef(true);const request=useRef<{key:string;text:string;choice:any;sid:string}|null>(null);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  const send=async(value:string,choice?:any)=>{if(busy||!value.trim())return;setBusy(true);setError("");try{let id=sid;if(!id){id=(await api.post("/api/personal-agent/chat")).session_id;setSid(id);}if(!id)throw Error("세션 없음");if(request.current&&(request.current.text!==value||JSON.stringify(request.current.choice)!==JSON.stringify(choice)||request.current.sid!==id))throw Error("이전 요청 결과 미확인. 기존 요청을 재시도하거나 업무 채팅에서 확인하세요.");if(!request.current)request.current={key:newRequestId(),text:value,choice,sid:id};const r=await api.post("/api/v1/agent/runs",{session_id:id,text:value,choice,request_id:request.current.key});request.current=null;setText("");for(let i=0;i<30&&alive.current;i++){const item=await api.get(`/api/v1/agent/runs/${r.run_id}`);if(!alive.current)return;setRun(item);if(["COMPLETED","FAILED","NEEDS_INPUT","CANCELLED","WAITING_MANUAL"].includes(item.status))return;await new Promise(resolve=>setTimeout(resolve,1000));}if(alive.current)setError("서버에서 계속 처리 중입니다. 업무 채팅에서 실행을 확인하세요.");}catch(e){if(alive.current)setError(errMsg(e));}finally{if(alive.current)setBusy(false);}};
  const b=run?.assistant_message?.content_blocks;return <section className="panel"><header><h2>개인 에이전트 업무 대화</h2>{sid&&<Link className="btn sm" href={`/chat?s=${sid}`}>전체 대화 열기</Link>}</header><p className="note">기존 직원 에이전트 ID·세션·하네스를 사용합니다. 이 화면의 시험 응답은 DEMO이며 외부 모델을 호출하지 않습니다.</p>{run&&<div className="src"><div className="note">실행 상태: {run.status}</div><p style={{whiteSpace:"pre-wrap"}}>{run.assistant_message?.content||""}</p>{b?.options?.map((o:any)=><button className="btn" key={o.customer_id} disabled={busy} onClick={()=>void send(o.label||"선택",{customer_id:o.customer_id,task_id:b.task?.task_id})}>{o.label}</button>)}</div>}<form className="col" onSubmit={e=>{e.preventDefault();void send(text);}}><textarea value={text} onChange={e=>setText(e.target.value)} placeholder="업무 요청을 입력하세요" required/><button className="btn pri" disabled={busy||!text.trim()}>요청 전송</button></form>{error&&<p role="alert" className="note">{error}</p>}</section>;
}

function ScheduleIssues({items,historical=false}:{items:any[];historical?:boolean}){
  return <section className="panel"><header><h2>{historical?"브리핑 당시 일정 제안 (현재 범위 재확인)":"일정 재검토 및 최적화 후보"}</h2><Link href="/dashboard" className="btn sm">일정 원본</Link></header>
  <p className="note">제안은 일정 변경이 아닙니다. 업무 소요시간·도로 이동시간 미확인 후보는 확정 일정으로 표시하지 않습니다.</p>
  {!items.length?<div className="note">표시할 방문 조건 충돌 없음</div>:items.map(x=><article className="src col" key={x.issue_id}><b>방문 조건 확인 필요 · {x.reason}</b><span className="note">일정 ID: {x.event_id}</span>
  {x.recommendation?.plan_a&&<div>기존 일정 유지: {x.recommendation.plan_a.date} {x.recommendation.plan_a.daypart==="AFTERNOON"?"오후":"오전"} (검토 후보)</div>}
  {x.recommendation?.plan_b?<div>조기 방문: {x.recommendation.plan_b.date} · 기존 연락 업무 이동 검토 및 승인 필요</div>:<div className="note">적격 교체 후보 없음</div>}
  <div className="note">자동 적용 안 됨 · 근거 {x.constraint_refs?.length||0}건</div></article>)}</section>
}


type ScheduleSnapshot = {
  title: string;
  start_date: string | null;
  start_time: string;
  active: boolean;
  assignees: string[];
  customer_name: string | null;
};
type ScheduleNotice = {
  notification_id: string;
  change_id: string;
  operation: "CREATE" | "UPDATE" | "CANCEL" | "UNDO";
  before: ScheduleSnapshot | null;
  after: ScheduleSnapshot | null;
  at: string;
  requester: string | null;
  request: string | null;
  acknowledged_at: string | null;
  undone: boolean;
  can_undo: boolean;
};

function ScheduleNotifications({items, reload}: {items: ScheduleNotice[]; reload: () => void}) {
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  if (!items.length) return null;
  const labels = {CREATE:"등록", UPDATE:"변경", CANCEL:"취소", UNDO:"원복"};
  const summary = (value: ScheduleSnapshot | null) => {
    if (!value) return "기존 일정 없음";
    if (!value.active) return "취소";
    return [value.start_date || "날짜 미정", value.start_time || "시간 미정",
      value.assignees.join(", ") || "담당 미지정", value.customer_name || value.title].join(" · ");
  };
  const submit = async (path: string, message: string) => {
    setBusy(true);
    try {
      await api.post(path);
      toast(message);
      reload();
    } catch (error) {
      toast(errMsg(error), true);
    } finally {
      setBusy(false);
    }
  };
  return <section className="panel">
    <header><h2>일정 변경 알림</h2></header>
    {items.map(item => <article className="src col" key={item.notification_id}>
      <b>{labels[item.operation]} · {item.requester || "요청자 미확인"}</b>
      <span className="note">{kst(item.at)}{item.undone ? " · 되돌림" : ""}{item.acknowledged_at ? " · 확인됨" : ""}</span>
      <div>{summary(item.before)} → {summary(item.after)}</div>
      {item.request && <q>{item.request}</q>}
      <div className="row">
        {!item.acknowledged_at && <button className="btn sm" disabled={busy} onClick={() =>
          void submit(`/api/personal-agent/schedule-notifications/${item.notification_id}/acknowledge`, "알림을 확인했습니다.")}>확인</button>}
        {item.can_undo && <button className="btn sm" disabled={busy} onClick={() =>
          void submit(`/api/team/events/changes/${item.change_id}/undo`, "일정 변경을 되돌렸습니다.")}>되돌리기</button>}
      </div>
    </article>)}
  </section>;
}
