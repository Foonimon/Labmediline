"use client";
// C16 에이전트 — 거래처 응대가 아닌 직원 본인의 내부 업무(할 일·메모·일일/주간 보고)를 돕는 AI 업무 채팅.
// 가운데 대화, 오른쪽에 내 캘린더·팀장 지시사항·TO DO. 에이전트는 제안만 하고 일정·업무를 스스로 바꾸지 않는다.
import { Markdown } from "@/components/Markdown";
import { QuestionsCard } from "@/components/QuestionsCard";
import { RepairStrip } from "@/components/RepairNotice";
import { RequestPlans } from "@/components/RequestPlans";
import SrReviewQueue from "@/components/SrReviewQueue";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, kst, newRequestId } from "@/lib/api";
import { Guard, Pill, errMsg, useApi, useToast } from "@/components/ui";
import { TaskBoard, TaskSummary, PersonalEvent } from "@/components/PracticalTasks";
import { Bubble, useHermesWait, type Msg } from "@/components/ChatBubble";
import { ReportPopupProvider } from "@/components/ReportPopup";
import { useMe } from "@/components/Shell";
import s from "./page.module.css";

type From = { name: string; role: "ADMIN" | "TEAM_LEAD" | "COLLEAGUE" | "UNKNOWN" };
type WsEvent = PersonalEvent & { customer: string | null; today: boolean; from?: From; source?: "EVENT" };
type WsTask = { task_id: string; title: string; status: string; priority: string; due_date: string | null; overdue: boolean;
  due_today: boolean; customer: string | null; kind: string; from?: From; source?: "TASK"; why?: string };
type Workspace = { today: string; calendar: WsEvent[]; todo: WsTask[]; directives: (WsTask | WsEvent)[]; directive_basis: string };

const ROLE: Record<string, string> = { ADMIN: "관리자", TEAM_LEAD: "팀장", COLLEAGUE: "동료", UNKNOWN: "미확인" };
const PRIORITY: Record<string, string> = { LOW: "낮음", NORMAL: "보통", HIGH: "높음", URGENT: "긴급" };
const TERMINAL = ["COMPLETED", "FAILED", "NEEDS_INPUT", "CANCELLED", "WAITING_MANUAL"];
const QUICK: { label: string; prompt: string }[] = [
  { label: "일일보고 작성", prompt: "오늘 일일보고 작성해줘. 내 업무 활동·실무 업무·일정 기록만 근거로 하고, 기록이 없는 부분은 없다고 알려줘." },
  { label: "주간보고 작성", prompt: "이번 주(월요일~오늘) 주간보고 작성해줘. 내 업무 활동·실무 업무·일정 기록만 근거로 하고, 기록이 없는 부분은 없다고 알려줘." },
  { label: "메모", prompt: "메모: " },
  { label: "오늘 할 일 정리", prompt: "오늘 할 일 정리해줘. 오늘 일정과 미완료 업무(기한 지난 것 먼저)를 우선순위대로 보여줘." },
];

export default function AgentPage() {
  const q = useApi<any>("/api/personal-agent");
  const h = useApi<any>("/api/personal-agent/briefings");
  const reload = () => { q.reload(); h.reload(); };
  return <ReportPopupProvider>
    <div className="head">
      <div><h1>에이전트</h1><p>개인 업무·메모·일일/주간 보고를 돕는 내부 AI 업무 채팅입니다. 거래처 응대·장비 문의는 <Link href="/chat">AI 업무 채팅</Link>에서 하세요.</p></div>
      <button className="btn" onClick={reload}>새로고침</button>
    </div>
    <RepairStrip />
    <RequestPlans />
    <ProactiveGuide />
    <TodoSummary />
    <QuestionsCard />
    <Guard q={q} what="에이전트 불러오는 중">{d => <>
      <div className={s.ws}>
        <AgentChat initialId={d.chat_session_id} />
        <aside className={s.rail} aria-label="내 일정과 할 일">
          <Alerts items={d.dot?.alerts || []} />
          <SrReviewQueue />
          <CalendarCard ws={d.workspace} />
          <DirectivesCard ws={d.workspace} />
          <TodoCard ws={d.workspace} />
        </aside>
      </div>
      <More d={d} reload={q.reload} />
    </>}</Guard>
    <details className={s.more} id="briefings"><summary>업무 브리핑 이력</summary>
      <Guard q={h}>{d => d.items.length ? d.items.map((b: any) => <Brief key={b.briefing_id} b={b} reload={reload} />) : <div className="state">생성된 브리핑 없음</div>}</Guard>
    </details>
  </ReportPopupProvider>;
}

/* ---------------------------------------------------------------- 대화 */
function AgentChat({ initialId }: { initialId: string | null }) {
  const toast = useToast();
  const me = useMe();
  const [sid, setSid] = useState<string | null>(initialId);
  const [items, setItems] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState("");
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const models = (me?.ai_models || []).filter(x => x.available);
  const [provider, setProvider] = useState<string>("");
  useEffect(() => { if (models.length && !models.some(x => x.provider === provider)) setProvider(models[0].provider); }, [models, provider]);
  const taRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const esRef = useRef<EventSource | null>(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; esRef.current?.close(); }; }, []);

  const scrollEnd = () => requestAnimationFrame(() => endRef.current?.scrollIntoView({ block: "end" }));
  const load = useCallback(async (id: string) => {
    const r = await api.get(`/api/sessions/${id}/messages`);
    if (!alive.current) return null;
    setItems(r.items); setLoadErr(null); scrollEnd();
    return r;
  }, []);

  const follow = useCallback((runId: string, id: string) => {
    esRef.current?.close();
    const es = new EventSource(`/api/v1/agent/runs/${runId}/events`);
    esRef.current = es;
    es.addEventListener("delta", ((e: MessageEvent) => { setLive(JSON.parse(e.data).text || ""); scrollEnd(); }) as EventListener);
    let ended = false;
    const finish = async () => {
      if (ended || !alive.current) return;
      ended = true; es.close();
      let r: any;
      try { r = await api.get(`/api/v1/agent/runs/${runId}`); } catch { ended = false; setTimeout(finish, 3000); return; }
      if (!TERMINAL.includes(r.status)) { setTimeout(() => alive.current && follow(runId, id), 1500); return; }
      await load(id).catch(() => {});
      setLive(""); setBusy(false);
      if (r.status === "FAILED") toast(`실행 실패: ${r.error_code || ""}`, true);
    };
    es.addEventListener("done", finish as EventListener);
    es.onerror = () => { es.close(); setTimeout(finish, 1200); };
  }, [load, toast]);

  useEffect(() => {
    if (!sid) return;
    load(sid).then(r => { if (r?.active_run && !TERMINAL.includes(r.active_run.status)) { setBusy(true); follow(r.active_run.run_id, sid); } })
      .catch(e => setLoadErr(errMsg(e)));
  }, [sid, load, follow]);

  const hermesWaiting = useHermesWait(items, async () => {
    if (!sid || busy) return;
    const r = await api.get(`/api/sessions/${sid}/messages`).catch(() => null);
    if (r && alive.current && r.items.length > items.length) { setItems(r.items); scrollEnd(); }
  });

  const send = async (value: string, choice?: any) => {
    const msg = value.trim();
    if (busy || !msg) return;
    setBusy(true);
    const pendingId = "pending-" + newRequestId();
    setItems(x => [...x, { message_id: pendingId, seq: 1e9, role: "user", content: msg, content_blocks: null, status: "SENDING", created_at: new Date().toISOString() }]);
    setText(""); scrollEnd();
    try {
      // 내부 업무 대화 세션 확보(없으면 생성, 기존 세션은 내부 업무로 표시) — 서버가 본인 세션만 반환
      const id = (await api.post("/api/personal-agent/chat")).session_id as string;
      if (id !== sid) setSid(id);
      const r = await api.post("/api/v1/agent/runs", { session_id: id, text: msg, choice, request_id: newRequestId(), ...(provider ? { provider } : {}) });
      setItems(x => x.map(m => m.message_id === pendingId ? { ...m, status: "COMPLETE" } : m));
      follow(r.run_id, id);
    } catch (e) {
      setItems(x => x.map(m => m.message_id === pendingId ? { ...m, status: "SEND_FAILED" } : m));
      setText(msg); setBusy(false); toast(errMsg(e), true);
    }
  };
  const prefill = (p: string) => {
    setText(p);
    requestAnimationFrame(() => { const t = taRef.current; if (t) { t.focus(); t.setSelectionRange(p.length, p.length); } });
  };

  return <section className={s.chat} aria-label="에이전트 대화">
    <header className={s.chatHead}>
      <h2>내부 업무 대화</h2>
      <Pill kind="p-info">거래처 외 · 본인 업무</Pill>
      {sid && <Link className="btn sm ghost" href={`/chat?s=${sid}`}>전체 화면으로</Link>}
    </header>
    <div className={s.msgs}>
      {loadErr && <div className="state err" role="alert">대화를 불러오지 못했습니다 — {loadErr}</div>}
      {!items.length && !loadErr && <div className={s.hello}>
        <h3>{me?.name ? `${me.name}님, ` : ""}오늘 무엇을 정리할까요?</h3>
        <p className="note">보고서는 내 업무 활동·실무 업무·일정 기록으로만 작성합니다. 기록이 없으면 없다고 알려 드립니다. 아래 버튼을 누르면 요청 문장이 입력창에 채워집니다.</p>
        <p className="note">더 나은 답을 위해 Hermes 가 이름·연락처를 가린 업무 대화를 검토합니다. 다른 직원에게는 보이지 않습니다. 답이 틀리면 그대로 말하거나 답변 아래 '문제 알리기'를 눌러 주세요.</p>
      </div>}
      {items.map(m => <Bubble key={m.message_id + m.seq} m={m} selected={false} sessionId={sid || ""} onSelect={() => {}}
        onOpen={() => { if (sid) location.href = `/chat?s=${sid}`; }} onChoice={(c, label) => void send(label, c)} />)}
      {hermesWaiting && !busy && <div className="note" role="status">Hermes 가 요청한 자료를 만들고 있습니다 — 완성되면 여기에 자동으로 표시됩니다.</div>}
      {busy && <div className="msg a" aria-live="polite">
        <div className="meta"><Pill kind="p-info">{live ? "AI 답변 작성 중" : "응답 준비 중"}</Pill></div>
        <div><Markdown text={live} idPrefix="live" /><span className="thinking" aria-hidden="true"><i /><i /><i /></span></div>
      </div>}
      <div ref={endRef} />
    </div>
    <div className={s.quick} role="group" aria-label="빠른 요청">
      {QUICK.map(x => <button key={x.label} type="button" className="chip" disabled={busy} onClick={() => prefill(x.prompt)}>{x.label}</button>)}
    </div>
    <form className={s.composer} onSubmit={e => { e.preventDefault(); void send(text); }}>
      <label htmlFor="agent-q" className="sr-only">에이전트에게 요청</label>
      <textarea id="agent-q" ref={taRef} rows={2} value={text} disabled={busy} placeholder="개인 업무·메모·보고 요청을 입력하세요 (Enter 전송, Shift+Enter 줄바꿈)"
        onChange={e => setText(e.target.value)}
        onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && !matchMedia("(pointer:coarse)").matches) { e.preventDefault(); void send(text); } }} />
      <div className={s.bar}>
        {models.length > 0 ? <select aria-label="AI 모델" value={provider} onChange={e => setProvider(e.target.value)}>
          {models.map(x => <option key={x.provider} value={x.provider}>{x.family} · {x.model}</option>)}
        </select> : <span className="note">연결된 AI 모델 없음 — 응답이 실패하면 관리자에게 확인하세요</span>}
        <button className="btn pri sm" type="submit" disabled={busy || !text.trim()}>{busy ? "처리 중…" : "보내기"}</button>
      </div>
    </form>
  </section>;
}

/* ---------------------------------------------------------------- 오른쪽 패널 */
const WD = ["일", "월", "화", "수", "목", "금", "토"];
function dayLabel(iso: string | null, today: string) {
  if (!iso) return "날짜 미정";
  const d = new Date(iso + "T00:00:00"), t = new Date(today + "T00:00:00");
  const diff = Math.round((d.getTime() - t.getTime()) / 86400000);
  const base = `${d.getMonth() + 1}/${d.getDate()} (${WD[d.getDay()]})`;
  return diff === 0 ? `오늘 · ${base}` : diff === 1 ? `내일 · ${base}` : base;
}
function FromTag({ f }: { f?: From }) {
  if (!f) return null;
  return <span className={`${s.from} ${f.role === "ADMIN" || f.role === "TEAM_LEAD" ? s.fromLead : ""}`}>{ROLE[f.role] || f.role} · {f.name}</span>;
}

function CalendarCard({ ws }: { ws: Workspace }) {
  const groups = new Map<string, WsEvent[]>();
  for (const e of ws.calendar) { const k = e.start_date || ""; groups.set(k, [...(groups.get(k) || []), e]); }
  return <section className={s.card}>
    <header><h2>내 캘린더</h2><Link href="/dashboard" className={s.more2}>전체 일정</Link></header>
    {!ws.calendar.length ? <div className={s.empty}>오늘부터 7일간 일정 없음</div> : [...groups.entries()].map(([day, evs]) =>
      <div key={day} className={day === ws.today ? s.dayToday : s.day}>
        <div className={s.dayLabel}>{dayLabel(day || null, ws.today)}</div>
        {evs.map(e => <div key={e.event_id} className={`${s.item} ${e.status === "DONE" ? s.done : ""}`}>
          <span className={s.time}>{e.start_time || "—"}</span>
          <div className={s.body}><b>{e.title}</b>
            <div className={s.sub}>{[e.customer, e.kind === "VISIT" ? "방문" : null, e.status === "DONE" ? "완료" : null].filter(Boolean).join(" · ")} <FromTag f={e.from} /></div>
          </div>
        </div>)}
      </div>)}
  </section>;
}

function DirectivesCard({ ws }: { ws: Workspace }) {
  const items = ws.directives;
  return <section className={s.card}>
    <header><h2>팀장 지시사항</h2>{items.length > 0 && <span className={s.count}>{items.length}</span>}</header>
    {!items.length ? <div className={s.empty}>다른 사람이 나에게 배정한 미완료 업무·일정 없음</div> : items.map(x => {
      const isTask = x.source === "TASK";
      const t = x as WsTask, e = x as WsEvent;
      const id = isTask ? t.task_id : e.event_id;
      return <div key={id} className={`${s.item} ${isTask && t.overdue ? s.overdue : ""}`}>
        <span className={s.kind}>{isTask ? "업무" : "일정"}</span>
        <div className={s.body}><b>{x.title}</b>
          <div className={s.sub}><FromTag f={x.from} />
            {isTask ? <> · {t.due_date ? `기한 ${t.due_date}` : "기한 없음"}{t.overdue ? " · 기한 지남" : ""} · {PRIORITY[t.priority] || t.priority}</>
              : <> · {dayLabel(e.start_date, ws.today)}{e.start_time ? ` ${e.start_time}` : ""}{e.customer ? ` · ${e.customer}` : ""}</>}
          </div>
        </div>
      </div>;
    })}
    <p className={s.hint}>지시 구분 값이 따로 없어, 다른 사람(관리자·팀장·동료)이 나에게 배정한 업무·일정을 표시합니다.</p>
  </section>;
}

function TodoCard({ ws }: { ws: Workspace }) {
  const overdue = ws.todo.filter(t => t.overdue).length;
  return <section className={s.card}>
    <header><h2>TO DO</h2>{overdue > 0 && <span className={`${s.count} ${s.countBad}`}>기한 지남 {overdue}</span>}</header>
    {!ws.todo.length ? <div className={s.empty}>미완료 업무 없음</div> : ws.todo.map(t =>
      <div key={t.task_id} className={`${s.item} ${t.overdue ? s.overdue : t.due_today ? s.dueToday : ""}`}>
        <span className={s.check} aria-hidden="true" />
        <div className={s.body}><b>{t.title}</b>
          <div className={s.sub}>{t.due_date ? (t.overdue ? `기한 지남 · ${t.due_date}` : t.due_today ? "오늘 기한" : `기한 ${t.due_date}`) : "기한 없음"}
            {" · "}{PRIORITY[t.priority] || t.priority}{t.customer ? ` · ${t.customer}` : ""} <FromTag f={t.from} /></div>
        </div>
      </div>)}
    <a href="#tasks" className={s.more2}>업무 상태 변경·새 업무 등록 ↓</a>
  </section>;
}

function Alerts({ items }: { items: any[] }) {
  if (!items.length) return null;
  return <section className={`${s.card} ${s.alerts}`}>
    <header><h2>알림</h2><span className={s.count}>{items.length}</span></header>
    {items.slice(0, 6).map((a, i) => <div key={i} className={`${s.alert} ${a.kind === "OVERDUE" || a.kind === "URGENT" ? s.alertBad : ""}`}>
      {a.href ? <Link href={a.href}>{a.text}</Link> : a.text}</div>)}
  </section>;
}

/* ---------------------------------------------------------------- 아래: 기존 업무 관리·준비·설정(접힘) */
function More({ d, reload }: { d: any; reload: () => void }) {
  return <>
    <details className={s.more} id="tasks"><summary>업무 관리 · 미완료 {d.summary?.open ?? 0}건</summary>
      <TaskSummary summary={d.summary} />
      <TaskBoard items={d.tasks} events={[...d.today_events, ...d.undated_events]} editable reload={reload} />
    </details>
    {(d.dot?.prep?.length > 0 || d.schedule_issues?.length > 0) && <details className={s.more}><summary>오늘 방문 준비 · 일정 재검토</summary>
      {d.dot.prep.map((v: any) => <div className="src" key={v.event_id}><b>{v.start_time || "시간 미정"} · {v.title}</b>
        <div className="note">타 거래처 동일 모델 사례 {v.similar_cases}건 · 미완료 업무 {v.open_tasks}건</div>
        {v.checklist.length > 0 && <ul className="note" style={{ margin: "4px 0 0 16px" }}>{v.checklist.map((c: string, i: number) => <li key={i}>{c}</li>)}</ul>}
        <Link href="/records">거래처·장비 이력</Link></div>)}
      <ScheduleIssues items={d.schedule_issues || []} />
    </details>}
    {d.schedule_notifications?.length > 0 && <details className={s.more} open><summary>일정 변경 알림 {d.schedule_notifications.length}건</summary>
      <ScheduleNotifications items={d.schedule_notifications} reload={reload} /></details>}
    <details className={s.more}><summary>승인 대기 · 메모리 · 브리핑 설정</summary>
      <div className={s.twoCol}>
        <section className="panel"><header><h2>승인·검증 대기</h2></header>
          {d.approval.length ? d.approval.map((a: any) => <div className="src" key={a.ref_id}>{a.kind === "MASTER_CHANGE" ? "정보 정정" : "기록 검수"} · {a.status} <Link href={a.kind === "MASTER_CHANGE" ? "/changes" : "/chat"}>원본 확인</Link></div>) : <div className="note">대기 항목 없음</div>}
          <p className="note">활성 개인 기억 {d.memory_count}건 · 팀장 승인 대기 공용 메모 {d.dot?.memory?.pending_notes || 0}건. 원문과 민감한 기억은 이 화면에 자동 노출하지 않습니다.</p>
          <h3>최근 브리핑 실행</h3>{d.jobs.length ? d.jobs.map((j: any) => <div className="note" key={j.job_id}>{j.date} · {j.status} · {j.outcome || ""}</div>) : <div className="note">실행 이력 없음</div>}
        </section>
        <section className="panel"><header><h2>예약 · 설정</h2><span className="note">다음 브리핑 {d.scheduler_enabled && d.settings.briefing_enabled ? kst(d.next_scheduled_at) : "예약 꺼짐"}</span></header>
          <Settings key={JSON.stringify(d.settings)} initial={d.settings} reload={reload} /></section>
      </div>
    </details>
  </>;
}

function Settings({ initial, reload }: { initial: any; reload: () => void }) {
  const [st, setSt] = useState(initial); const [busy, setBusy] = useState(false); const toast = useToast();
  return <form className="col" onSubmit={async e => { e.preventDefault(); setBusy(true); try { await api.patch("/api/personal-agent/settings", st); toast("설정 저장"); reload(); } catch (x) { toast(errMsg(x), true); } finally { setBusy(false); } }}>
    {st.briefing_policy === "ALL_STAFF"
      ? <div className="note">일일 브리핑: <b>회사 설정으로 모든 직원 켜짐</b>{st.weekdays_only ? "(평일만)" : ""} — 시각만 바꿀 수 있습니다.</div>
      : <label><input type="checkbox" checked={st.briefing_enabled} onChange={e => setSt({ ...st, briefing_enabled: e.target.checked })} /> 일일 브리핑</label>}
    <label>실행 시각 (한국시간)<input type="time" required value={st.briefing_time} onChange={e => setSt({ ...st, briefing_time: e.target.value })} /></label>
    <label><input type="checkbox" checked={st.reminder_enabled} onChange={e => setSt({ ...st, reminder_enabled: e.target.checked })} /> 기한 초과 알림</label>
    <label><input type="checkbox" checked={st.suggestion_enabled} onChange={e => setSt({ ...st, suggestion_enabled: e.target.checked })} /> 후속 조치 제안</label>
    <button className="btn pri" disabled={busy}>저장</button>
    <p className="note">브리핑은 서버에서 생성됩니다. 제안이 일정이나 업무 상태를 자동 변경하지 않습니다.</p>
  </form>;
}

function Brief({ b, reload }: { b: any; reload: () => void }) {
  const toast = useToast(); const p = b.payload;
  return <article className="src col"><div className="row"><b>{b.briefing_date}</b><span className="note">{b.read_at ? "읽음" : "읽지 않음"} · {b.delayed ? "지연 생성 · " : ""}{kst(b.generated_at)}</span><span className="note">DB 기본 브리핑 · 실제 LLM 아님</span></div>
    {p.guide_items?.length > 0 && <div className="guide-card"><b>🔔 오늘 먼저 챙길 것</b><ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{p.guide_items.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></div>}
    <h3>확정 일정</h3>{p.events.map((e: any) => <div key={e.event_id}>{e.start_time || "시간 미정"} · {e.title} · {e.status}</div>)}
    {p.same_start_conflicts.length > 0 && <p>동일 시작 시각 일정 {p.same_start_conflicts.length}쌍 확인 필요 (일정 길이 추정 없음)</p>}
    <h3>미완료 업무 및 우선순위</h3>{p.tasks.map((t: any) => <div key={t.task_id}>{t.title} · {t.priority} · {t.status}{t.overdue ? " · 기한 초과" : ""}</div>)}
    <h3>방문 준비 근거</h3>{p.visits.map((v: any) => <div key={v.event_id} className="src"><div>장비 {v.device_ids.length}건 · 관련 서비스리포트 {v.service_report_ids.length}건 · QC {v.qc_ids?.length || 0}건 · Cal {v.cal_ids?.length || 0}건 · 직원 기록 특이사항 {v.staff_note_ids?.length || 0}건 · 타 거래처 동일 모델 사례 {v.similar_case_ids?.length || 0}건 · 미완료 업무 {v.open_task_ids?.length || 0}건</div>
      {v.checklist?.length > 0 && <ul className="note" style={{ margin: "4px 0 0 16px" }}>{v.checklist.map((c: string, i: number) => <li key={i}>{c}</li>)}</ul>}
      {(v.similar_report_ids || []).map((id: string) => <div key={"s" + id}><Link href={`/reports/${id}`}>타 거래처 동일 모델 사례 리포트</Link></div>)}
      {v.service_report_ids.map((id: string) => <div key={id}><Link href={`/reports/${id}`}>관련 서비스리포트</Link></div>)}
      <Link href="/records">거래처·장비 이력 확인</Link></div>)}
    <ScheduleIssues items={p.schedule_issues || []} historical />
    <h3>제안 (미실행)</h3>{p.suggestions.map((x: any) => <div key={x.task_id}>{p.tasks.find((t: any) => t.task_id === x.task_id)?.title || "업무"} · {x.reason}</div>)}
    <div className="note">검증·승인 대기 {p.approval.length}건 · 현재 권한 기준 재확인된 원본만 표시</div>
    {!b.read_at && <button className="btn" onClick={async () => { try { await api.post(`/api/personal-agent/briefings/${b.briefing_id}/read`); reload(); window.dispatchEvent(new Event("lml:badges")); } catch (e) { toast(errMsg(e), true); } }}>읽음 처리</button>}
  </article>;
}

function ScheduleIssues({ items, historical = false }: { items: any[]; historical?: boolean }) {
  return <section className="panel"><header><h2>{historical ? "브리핑 당시 일정 제안 (현재 범위 재확인)" : "일정 재검토 및 최적화 후보"}</h2><Link href="/dashboard" className="btn sm">일정 원본</Link></header>
    <p className="note">제안은 일정 변경이 아닙니다. 업무 소요시간·도로 이동시간 미확인 후보는 확정 일정으로 표시하지 않습니다.</p>
    {!items.length ? <div className="note">표시할 방문 조건 충돌 없음</div> : items.map(x => <article className="src col" key={x.issue_id}><b>방문 조건 확인 필요 · {x.reason}</b><span className="note">일정 ID: {x.event_id}</span>
      {x.recommendation?.plan_a && <div>기존 일정 유지: {x.recommendation.plan_a.date} {x.recommendation.plan_a.daypart === "AFTERNOON" ? "오후" : "오전"} (검토 후보)</div>}
      {x.recommendation?.plan_b ? <div>조기 방문: {x.recommendation.plan_b.date} · 기존 연락 업무 이동 검토 및 승인 필요</div> : <div className="note">적격 교체 후보 없음</div>}
      <div className="note">자동 적용 안 됨 · 근거 {x.constraint_refs?.length || 0}건</div></article>)}</section>;
}

type ScheduleSnapshot = { title: string; start_date: string | null; start_time: string; active: boolean; assignees: string[]; customer_name: string | null };
type ScheduleNotice = {
  notification_id: string; change_id: string; operation: "CREATE" | "UPDATE" | "CANCEL" | "UNDO";
  before: ScheduleSnapshot | null; after: ScheduleSnapshot | null; at: string; requester: string | null; request: string | null;
  acknowledged_at: string | null; undone: boolean; can_undo: boolean;
};

function ScheduleNotifications({ items, reload }: { items: ScheduleNotice[]; reload: () => void }) {
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const labels = { CREATE: "등록", UPDATE: "변경", CANCEL: "취소", UNDO: "원복" };
  const summary = (v: ScheduleSnapshot | null) => {
    if (!v) return "기존 일정 없음";
    if (!v.active) return "취소";
    return [v.start_date || "날짜 미정", v.start_time || "시간 미정", v.assignees.join(", ") || "담당 미지정", v.customer_name || v.title].join(" · ");
  };
  const submit = async (path: string, message: string) => {
    setBusy(true);
    try { await api.post(path); toast(message); reload(); } catch (error) { toast(errMsg(error), true); } finally { setBusy(false); }
  };
  return <div className="col">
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
  </div>;
}


/** 확인할 것 요약(Owner 2026-12-14) — 빨간 점과 같은 건수, 누르면 해당 위치로 */
function TodoSummary() {
  const b = useApi<any>("/api/me/badges");
  const x = b.data;
  if (!x || !x.total) return null;
  const go = (id: string) => { const el = document.getElementById(id); if (el) { if (el.tagName === "DETAILS") (el as HTMLDetailsElement).open = true; el.scrollIntoView({ behavior: "smooth" }); } };
  return <section className="todo-sum" aria-label="확인할 것">
    <span className="nav-badge static">{x.total}</span><b>확인할 것</b>
    {x.questions > 0 && <span className="todo-chip">❓ 답해야 할 질문 {x.questions}</span>}
    {x.briefings_unread > 0 && <button className="todo-chip" onClick={() => go("briefings")}>📋 읽지 않은 브리핑 {x.briefings_unread}</button>}
    {x.tasks_open > 0 && <button className="todo-chip" onClick={() => go("tasks")}>📌 미처리 업무 {x.tasks_open}</button>}
  </section>;
}


/** 선제 안내(v2.4 C23): 묻기 전에 오늘 먼저 챙길 일 — Gemini 가 서버 사실로 작성(불가 시 규칙 정리, 그렇게 표시). 기록은 바꾸지 않음. */
function ProactiveGuide() {
  const g = useApi<any>("/api/personal-agent/guide");
  const d = g.data;
  if (!d) return null;
  return <section className="guide-card" aria-label="오늘 먼저 챙길 것">
    <div className="row" style={{ justifyContent: "space-between" }}><b>🔔 오늘 먼저 챙길 것</b>
      <span className="note">{d.mode === "GEMINI" ? "AI 개인 비서 안내" : "규칙 정리(AI 문장 아님)"} · {d.date}</span></div>
    {d.text ? <div style={{ whiteSpace: "pre-wrap" }}>{d.text}</div> : <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{d.items.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>}
  </section>;
}
