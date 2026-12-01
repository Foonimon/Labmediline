"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, kst, newRequestId } from "@/lib/api";
import { errMsg, useToast } from "@/components/ui";
import type { PracticalTask } from "@/components/PracticalTasks";

// 업무 현황 · 내 실무 업무를 숫자 카드 대신 할 일 목록(줄글)으로 보여준다 (Owner 요청 2026-12-01).
// 완료 체크: 서버는 완료 후 재개(COMPLETED→다른 상태)를 허용하지 않으므로, 체크 즉시 목록에서 숨기고
// UNDO_MS 동안 '실행 취소'를 받은 뒤에 기존 PATCH API(개정 이력·감사 기록 그대로)로 확정한다.
export type TodoTask = PracticalTask & { customer_name?: string | null; assigned_by?: string | null };

const UNDO_MS = 5000;
const STATUS: Record<string, string> = { OPEN: "접수", ASSIGNED: "배정", IN_PROGRESS: "진행 중", WAITING: "확인 대기", FOLLOW_UP: "후속 조치", COMPLETED: "완료", CANCELLED: "취소" };
const DONE_RESULT = "업무 현황 할 일 목록에서 완료 체크";
const TERMINAL = ["COMPLETED", "CANCELLED"];

function todayKst(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
}
function dayDiff(a: string, b: string): number {
  return Math.round((Date.parse(a + "T00:00:00Z") - Date.parse(b + "T00:00:00Z")) / 86400000);
}
// 0 기한 지남 · 1 오늘 마감 · 2 예정 · 3 기한 없음
function bucket(t: TodoTask, today: string): number {
  if (!t.due_date) return 3;
  const d = dayDiff(t.due_date, today);
  return d < 0 ? 0 : d === 0 ? 1 : 2;
}
function dueLabel(t: TodoTask, today: string): string | null {
  if (!t.due_date) return null;
  const d = dayDiff(t.due_date, today);
  const md = `${Number(t.due_date.slice(5, 7))}/${Number(t.due_date.slice(8, 10))}`;
  if (d < 0) return `${md}까지였음 · ${-d}일 지남`;
  if (d === 0) return "오늘 마감";
  if (d === 1) return `내일 마감 (${md})`;
  return `${md}까지 · D-${d}`;
}

type Pending = { task: TodoTask; timer: ReturnType<typeof setTimeout> };

export function MyTodoList({ items, reload }: { items: TodoTask[]; reload: () => void }) {
  const toast = useToast();
  const today = todayKst();
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [leaving, setLeaving] = useState<Set<string>>(new Set());
  const [undo, setUndo] = useState<TodoTask[]>([]);
  const pending = useRef(new Map<string, Pending>());
  const [title, setTitle] = useState(""); const [due, setDue] = useState(""); const [busy, setBusy] = useState(false);
  const addKey = useRef<{ signature: string; key: string } | null>(null);

  const setOf = (fn: (s: Set<string>) => void) => (prev: Set<string>) => { const n = new Set(prev); fn(n); return n; };

  // 확정: 진행 중/후속 조치가 아니면 기존 전이 규칙대로 '진행 중'을 거쳐 완료로 바꾼다.
  const commit = async (task: TodoTask) => {
    pending.current.delete(task.task_id);
    setUndo(u => u.filter(x => x.task_id !== task.task_id));
    try {
      let t: PracticalTask = task;
      if (!["IN_PROGRESS", "FOLLOW_UP"].includes(t.status))
        t = await api.patch<PracticalTask>(`/api/practical/tasks/${t.task_id}`, { expected_revision: t.revision, status: "IN_PROGRESS" });
      await api.patch(`/api/practical/tasks/${t.task_id}`, { expected_revision: t.revision, status: "COMPLETED", result: (t.result || "").trim() || DONE_RESULT });
    } catch (e) {
      setHidden(setOf(s => s.delete(task.task_id)));
      toast(`'${task.title}' 완료 처리 실패: ${errMsg(e)}`, true);
    } finally {
      if (pending.current.size === 0) reload();
    }
  };

  const check = (task: TodoTask) => {
    if (pending.current.has(task.task_id)) return;
    setLeaving(setOf(s => s.add(task.task_id)));
    setTimeout(() => {
      setLeaving(setOf(s => s.delete(task.task_id)));
      setHidden(setOf(s => s.add(task.task_id)));
    }, 260);
    setUndo(u => [...u.filter(x => x.task_id !== task.task_id), task]);
    pending.current.set(task.task_id, { task, timer: setTimeout(() => void commit(task), UNDO_MS) });
  };

  const revert = (id: string) => {
    const p = pending.current.get(id);
    if (!p) return;
    clearTimeout(p.timer);
    pending.current.delete(id);
    setUndo(u => u.filter(x => x.task_id !== id));
    setLeaving(setOf(s => s.delete(id)));
    setHidden(setOf(s => s.delete(id)));
  };

  // 화면을 떠나면 대기 중인 완료 체크를 바로 확정한다(실행 취소 시간 생략).
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (pending.current.size) e.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    const map = pending.current;
    return () => {
      window.removeEventListener("beforeunload", warn);
      map.forEach(p => { clearTimeout(p.timer); void commit(p.task); });
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const add = async () => {
    const body = { title: title.trim(), due_date: due || null };
    if (!body.title || busy) return;
    const signature = JSON.stringify(body);
    if (addKey.current && addKey.current.signature !== signature) { toast("이전 등록 결과가 미확인입니다. 새로고침해 등록 여부를 확인하세요.", true); return; }
    if (!addKey.current) addKey.current = { signature, key: newRequestId() };
    setBusy(true);
    try {
      await api.post("/api/practical/tasks", { ...body, request_key: addKey.current.key });
      addKey.current = null; setTitle(""); setDue(""); reload();
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };

  const open = items.filter(t => !TERMINAL.includes(t.status) && !hidden.has(t.task_id))
    .map((t, i) => ({ t, i, b: bucket(t, today) }))
    .sort((x, y) => x.b - y.b || (x.t.due_date && y.t.due_date ? x.t.due_date.localeCompare(y.t.due_date) : 0) || x.i - y.i)
    .map(x => x.t);
  const done = items.filter(t => t.status === "COMPLETED")
    .sort((a, b) => (b.completed_at || "").localeCompare(a.completed_at || ""));
  const overdue = open.filter(t => bucket(t, today) === 0).length;
  const dueToday = open.filter(t => bucket(t, today) === 1).length;

  return <section className="todo-wrap">
    <style>{CSS}</style>
    <form className="todo-add" onSubmit={e => { e.preventDefault(); void add(); }}>
      <input className="input todo-add-text" aria-label="할 일 추가" placeholder="할 일 추가 — 예: 내일 오전 장비 점검 결과 정리" maxLength={200} value={title} onChange={e => setTitle(e.target.value)} />
      <input className="input" aria-label="마감일" type="date" value={due} onChange={e => setDue(e.target.value)} />
      <button type="submit" className="btn pri" disabled={busy || !title.trim()}>추가</button>
    </form>

    <p className="todo-sum">
      {open.length === 0 ? "남은 일이 없습니다." : <>남은 일 <b>{open.length}건</b>
        {overdue > 0 && <> · <span className="todo-bad">기한 지남 {overdue}건</span></>}
        {dueToday > 0 && <> · 오늘 마감 {dueToday}건</>}</>}
    </p>

    {open.length > 0 && <ul className="todo-list">
      {open.map(t => {
        const b = bucket(t, today); const due = dueLabel(t, today);
        return <li key={t.task_id} className={`todo-item${b === 0 ? " is-over" : ""}${leaving.has(t.task_id) ? " is-leaving" : ""}`}>
          <input type="checkbox" className="todo-check" aria-label={`'${t.title}' 완료`} checked={leaving.has(t.task_id)} onChange={() => check(t)} />
          <div className="todo-body">
            <div className="todo-title">{t.title}</div>
            <div className="todo-meta">
              {due && <span className={b === 0 ? "todo-bad" : b === 1 ? "todo-today" : undefined}>{due}</span>}
              {t.customer_name && <span>{t.customer_name}</span>}
              <span>{STATUS[t.status] || t.status}</span>
              {t.assigned_by && <span>{t.assigned_by} 님 지시</span>}
            </div>
          </div>
        </li>;
      })}
    </ul>}

    {done.length > 0 && <details className="todo-done">
      <summary>완료한 업무 보기 ({done.length}건)</summary>
      <ul>{done.map(t => <li key={t.task_id}><s>{t.title}</s>{t.completed_at && <span className="todo-meta"> · {kst(t.completed_at)} 완료</span>}</li>)}</ul>
    </details>}

    <p className="note">체크하면 완료로 기록되고 목록에서 사라집니다. 처리 결과·후속 조치를 자세히 남기려면 <Link href="/personal-agent">내 업무 관리</Link>에서 수정하세요.</p>

    {undo.length > 0 && <div className="todo-undo" role="status">
      {undo.map(t => <div key={t.task_id} className="todo-undo-row">
        <span>‘{t.title}’ 완료 처리</span>
        <button type="button" onClick={() => revert(t.task_id)}>실행 취소</button>
      </div>)}
    </div>}
  </section>;
}

const CSS = `
.todo-wrap{margin-top:4px}
.todo-add{display:flex;gap:8px;align-items:center;margin-bottom:10px;flex-wrap:wrap}
.todo-add-text{flex:1 1 260px;min-width:0}
.todo-add input[type=date]{flex:0 0 auto}
.todo-sum{margin:6px 0 8px;color:var(--muted,#5e5d59)}
.todo-sum b{color:var(--fg,#141413)}
.todo-bad{color:var(--bad,#b53333);font-weight:600}
.todo-today{color:var(--warn,#a0620e);font-weight:600}
.todo-list{list-style:none;margin:0;padding:0;border-top:1px solid var(--line,#e8e6dc)}
.todo-item{display:flex;gap:12px;align-items:flex-start;padding:12px 4px;border-bottom:1px solid var(--line,#e8e6dc);
  max-height:200px;overflow:hidden;transition:opacity .25s ease,transform .25s ease,max-height .25s ease,padding .25s ease}
.todo-item.is-over{background:var(--bad-soft,#f6e0dd);border-radius:6px}
.todo-item.is-leaving{opacity:0;transform:translateX(16px);max-height:0;padding-top:0;padding-bottom:0}
.todo-check{width:18px;height:18px;margin-top:3px;flex:0 0 auto;cursor:pointer;accent-color:var(--ok,#4c7a34)}
.todo-body{min-width:0;flex:1}
.todo-title{font-size:15px;line-height:1.5;color:var(--fg,#141413);overflow-wrap:anywhere}
.todo-meta{font-size:12.5px;color:var(--muted,#5e5d59);margin-top:2px}
.todo-meta>span+span::before{content:" · "}
.todo-done{margin:12px 0 4px}
.todo-done summary{cursor:pointer;color:var(--muted,#5e5d59)}
.todo-done ul{list-style:none;padding:6px 0 0 4px;margin:0}
.todo-done li{padding:4px 0;color:var(--faint,#87867f)}
.todo-undo{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:60;display:flex;flex-direction:column;gap:6px;max-width:calc(100vw - 32px)}
.todo-undo-row{display:flex;gap:14px;align-items:center;background:var(--fg,#141413);color:var(--bg,#faf9f5);padding:10px 14px;border-radius:10px;box-shadow:0 4px 24px rgba(0,0,0,.18);font-size:14px}
.todo-undo-row span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:60vw}
.todo-undo-row button{background:none;border:0;color:var(--ink-2,#e48a6c);font-weight:700;cursor:pointer;padding:0;white-space:nowrap}
@media (prefers-reduced-motion:reduce){.todo-item{transition:none}}
`;
