"use client";
// 팀 대시보드: 좌측 월간 캘린더 · 우측 일정 생성/날짜 미정 목록 · 끌어다 놓기로 날짜 지정 → 담당자 지정
// Owner 2026-12-08: 날짜 미정 목록 실시간(15초·창 복귀 시·놓은 직후 갱신). 날짜 미정 일정 놓기는 서버 검증 전용 API
// (권한·동시 변경·방문 조건·기한·충돌 → 실패 시 목록으로 되돌림). 모바일은 '날짜 지정' 버튼으로 같은 API 사용.
import { useCallback, useEffect, useMemo, useState, type CSSProperties } from "react";
import { api, ApiError, kst, qs } from "@/lib/api";
import { useMe } from "@/components/Shell";
import { RequestSchedule } from "@/components/ServiceRequests";
import { errMsg, Modal, useToast } from "@/components/ui";

type Member = { member_id: string; name: string; title: string; color: string; user_id: string | null; active: boolean };
type Ev = { event_id: string; title: string; note: string; kind: string; start_date: string | null; end_date: string | null; start_time: string;
  assignee_ids: string[]; status: string; customer_id?: string | null; customer_name?: string | null; task_id?: string | null; changed_by_other?: { by: string; at: string } | null; repair_in?: boolean; request_type?: string; request_type_label?: string; fingerprint?: string };

type PlanningDraft = { duration: string; movable: boolean; confirmed: boolean };
type PlanningView = { event_id: string; kind: string; customer_id: string | null; planning: { duration_minutes: number; movable: boolean; confirmed_appointment: boolean; updated_at: string } | null; task: { task_id: string; priority: string; due_date: string | null; status: string; device_id: string | null; revision: number } | null; device_model: string | null };
const blankPlanning = (): PlanningDraft => ({duration: "", movable: false, confirmed: true});
const durationValid = (p: PlanningDraft) => /^\d+$/.test(p.duration) && Number(p.duration) >= 1 && Number(p.duration) <= 1440;
const planningBody = (p: PlanningDraft) => ({duration_minutes: Number(p.duration), movable: p.movable, confirmed_appointment: p.confirmed});

const KINDS: Record<string, string> = { VISIT: "방문", CONTACT: "연락", ETC: "기타" };
const KIND_LABEL: Record<string, string> = { ...KINDS, TASK: "할 일", MEETING: "회의", LEAVE: "휴가·부재" };  // 이전 데이터 표시용
const WD = ["일", "월", "화", "수", "목", "금", "토"];
const WEEKS = 3;
const POLL_MS = 15000;  // 날짜 미정·팀 일정 실시간 갱신 주기  // 이번 주 기준 3주
const MAX_CHIPS = 5;  // 날짜 칸에 한 번에 보이는 일정 수(초과분은 "+N개 더")
const pad = (n: number) => String(n).padStart(2, "0");
const ymd = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const parse = (s: string) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const addDays = (s: string, n: number) => { const d = parse(s); d.setDate(d.getDate() + n); return ymd(d); };
const diffDays = (a: string, b: string) => Math.round((parse(b).getTime() - parse(a).getTime()) / 86400000);

export default function Dashboard() {
  const me = useMe();
  const toast = useToast();
  const admin = me?.role === "ADMIN";
  const weekStart = (d: Date) => { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate()); x.setDate(x.getDate() - x.getDay()); return x; };
  const [month, setMonth] = useState(() => weekStart(new Date()));  // 표시 시작 주(일요일) — 이번 주부터 WEEKS 주
  const [members, setMembers] = useState<Member[]>([]);
  const [events, setEvents] = useState<Ev[]>([]);
  const [filter, setFilter] = useState<string[]>([]);
  const [edit, setEdit] = useState<Ev | null>(null);
  const [roster, setRoster] = useState("");
  const [showRoster, setShowRoster] = useState(false);
  const [overDay, setOverDay] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);  // "+N개 더"로 펼친 날짜(표시 전용)
  const blank = { title: "", customer_id: "", kind: "VISIT", note: "", start_time: "", assignee_ids: [] as string[] };
  const [form, setForm] = useState(blank);
  const [withPlanning, setWithPlanning] = useState(false);
  const [creationPlanning, setCreationPlanning] = useState<PlanningDraft>(blankPlanning);
  const [creating, setCreating] = useState(false);
  const [syncedAt, setSyncedAt] = useState<Date | null>(null);
  const [busy, setBusy] = useState<string | null>(null);  // 서버 확인 중인 날짜 미정 일정
  const [picking, setPicking] = useState<Ev | null>(null);  // 모바일·키보드용 '날짜 지정' 창
  const [lastDrop, setLastDrop] = useState<{ change_id: string; title: string; date: string } | null>(null);

  const [request, setRequest] = useState("");  // 온라인 접수에서 '내가 처리'로 넘어온 신청(?request=)
  useEffect(() => { setRequest(new URLSearchParams(location.search).get("request") || ""); }, []);
  const showDay = (d: string) => setMonth((m) => (ymd(m) <= d && d < addDays(ymd(m), WEEKS * 7) ? m : weekStart(parse(d))));
  const closeRequest = (saved?: string) => { setRequest(""); window.history.replaceState(null, "", "/dashboard"); if (saved) { showDay(saved); load(); } };

  const days = useMemo(() => {
    const first = new Date(month);
    return Array.from({ length: WEEKS * 7 }, (_, i) => { const d = new Date(first); d.setDate(first.getDate() + i); return ymd(d); });
  }, [month]);
  const load = useCallback(async () => {
    try {
      const [m, e] = await Promise.all([api.get("/api/team/members"), api.get("/api/team/events" + qs({ start: days[0], end: days[days.length - 1] }))]);
      setMembers(m.items);
      setEvents(e.items);
      setSyncedAt(new Date());
    } catch (e) { toast(errMsg(e), true); }
  }, [days]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [load]);
  useEffect(() => {  // 실시간: 15초마다 + 탭/창으로 돌아올 때 즉시(숨겨진 탭에서는 쉼)
    const tick = () => { if (document.visibilityState === "visible") load(); };
    const t = setInterval(tick, POLL_MS);
    document.addEventListener("visibilitychange", tick);
    window.addEventListener("focus", tick);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", tick); window.removeEventListener("focus", tick); };
  }, [load]);

  const active = members.filter((m) => m.active);
  const mem = (id: string) => members.find((m) => m.member_id === id);
  const color = (e: Ev) => mem(e.assignee_ids[0])?.color || "var(--line-2)";
  const visible = (e: Ev) => !filter.length || e.assignee_ids.some((a) => filter.includes(a)) || (filter.includes("none") && !e.assignee_ids.length);
  const undated = events.filter((e) => !e.start_date && visible(e));
  const onDay = (d: string) => events.filter((e) => e.start_date && visible(e) && e.start_date <= d && (e.end_date || e.start_date) >= d);
  const today = ymd(new Date());

  const patch = async (id: string, body: any, then?: (e: Ev) => void) => {
    setEvents((xs) => xs.map((x) => (x.event_id === id ? { ...x, ...body } : x)));  // 즉시 반영 후 서버 저장
    try { const r = await api.patch(`/api/team/events/${id}`, body); setEvents((xs) => xs.map((x) => (x.event_id === id ? { ...x, ...r } : x))); then?.(r); }
    catch (e) { toast(errMsg(e), true); load(); }
  };
  const create = async () => {
    if (creating) return;
    if (!form.customer_id) return toast("병원을 목록에서 선택하세요", true);
    if (withPlanning && !durationValid(creationPlanning)) return toast("소요시간은 1~1440분으로 입력하세요", true);
    setCreating(true);
    try {
      const r = await api.post("/api/team/events", { ...form, start_date: null, ...(withPlanning ? {planning: planningBody(creationPlanning)} : {}) });
      setEvents((xs) => [...xs, r]);
      setForm({ ...blank, kind: form.kind });
      setWithPlanning(false); setCreationPlanning(blankPlanning());
      toast("만들었습니다 — ‘날짜 미정’에서 캘린더 날짜로 끌어다 놓으세요");
    } catch (e) { toast(errMsg(e), true); }
    finally { setCreating(false); }
  };
  // 날짜 미정 → 날짜 지정: 화면에 먼저 놓고 서버 검증 결과로 확정, 실패하면 목록으로 되돌리고 사유 안내
  const scheduleUndated = async (e: Ev, d: string, time?: string) => {
    if (busy) return false;
    if (!e.fingerprint) { load(); toast("목록을 새로 불러왔습니다. 다시 놓아 주세요.", true); return false; }
    setBusy(e.event_id);
    setEvents((xs) => xs.map((x) => (x.event_id === e.event_id ? { ...x, start_date: d, ...(time ? { start_time: time } : {}) } : x)));
    try {
      const r = await api.post(`/api/team/events/${e.event_id}/schedule`, { start_date: d, expected_fingerprint: e.fingerprint, ...(time ? { start_time: time } : {}) });
      setEvents((xs) => xs.map((x) => (x.event_id === e.event_id ? { ...x, ...r.event } : x)));
      setLastDrop({ change_id: r.change_id, title: e.title, date: d });
      toast(`‘${e.title}’ 일정을 ${d.slice(5).replace("-", "/")}에 넣었습니다`);
      if (!r.event.assignee_ids.length) setEdit({ ...e, ...r.event });  // 담당자 없으면 바로 지정 창
      load();
      return true;
    } catch (x) {
      setEvents((xs) => xs.map((y) => (y.event_id === e.event_id ? e : y)));  // 목록으로 되돌림
      toast(errMsg(x), true);
      if (x instanceof ApiError && x.status !== 400) load();  // 다른 사람이 바꿨을 수 있으니 최신 상태로
      return false;
    } finally { setBusy(null); }
  };
  const undoDrop = async () => {
    if (!lastDrop) return;
    try { await api.post(`/api/team/events/changes/${lastDrop.change_id}/undo`); toast("되돌렸습니다 — 다시 날짜 미정입니다"); setLastDrop(null); load(); }
    catch (e) { toast(errMsg(e), true); load(); }
  };
  // 끌어다 놓기: 일정(ev:) → 날짜 지정/이동, 담당자(mem:) → 일정에 담당자 추가
  const dropDay = (d: string, dt: DataTransfer) => {
    setOverDay(null);
    const v = dt.getData("text/plain");
    if (!v.startsWith("ev:")) return;
    const e = events.find((x) => x.event_id === v.slice(3));
    if (!e) return;
    if (!e.start_date) { scheduleUndated(e, d); return; }
    const span = e.kind !== "VISIT" && e.start_date && e.end_date ? diffDays(e.start_date, e.end_date) : 0;  // 방문은 당일
    const body = { start_date: d, end_date: span ? addDays(d, span) : null };
    patch(e.event_id, body, (r) => { if (!r.assignee_ids.length) setEdit(r); });  // 담당자 없으면 바로 지정 창
  };
  const dropOnEvent = (e: Ev, dt: DataTransfer) => {
    const v = dt.getData("text/plain");
    if (!v.startsWith("mem:")) return false;
    const id = v.slice(4);
    if (!e.assignee_ids.includes(id)) patch(e.event_id, { assignee_ids: [...e.assignee_ids, id] });
    return true;
  };
  const addRoster = async () => {
    try { const r = await api.post("/api/team/members/bulk", { text: roster }); setMembers(r.items); setRoster(""); setShowRoster(false); toast(`${r.added}명 추가했습니다`); }
    catch (e) { toast(errMsg(e), true); }
  };

  // 칩: 캘린더 셀에서는 한 줄(시간·제목·담당자 색 점, 말줄임), 날짜 미정 목록에서는 두 줄. 전체 내용은 title 툴팁.
  const Chip = ({ e, compact }: { e: Ev; compact?: boolean }) => {
    const who = e.assignee_ids.map((a) => mem(a)).filter(Boolean) as Member[];
    const tip = [e.request_type_label ? `온라인 접수: ${e.request_type_label}` : "", e.repair_in ? "입고수리: 장비를 회사로 옮겨 수리하는 건" : "", `${e.start_time ? e.start_time + " " : ""}[${KIND_LABEL[e.kind] || e.kind}] ${e.title}`, who.length ? "담당: " + who.map((m) => m.name).join(", ") : "", e.note,
      e.changed_by_other ? `타인이 변경함 (${e.changed_by_other.by} · ${kst(e.changed_by_other.at)})` : ""].filter(Boolean).join("\n");
    return (
    <div className={"cal-ev" + (e.status === "DONE" ? " done" : "")} draggable title={tip}
      style={{ "--mc": color(e) } as CSSProperties}
      onDragStart={(x) => { x.dataTransfer.setData("text/plain", "ev:" + e.event_id); x.dataTransfer.effectAllowed = "move"; }}
      onDragOver={(x) => { x.preventDefault(); x.stopPropagation(); }}
      onDrop={(x) => { if (dropOnEvent(e, x.dataTransfer)) { x.preventDefault(); x.stopPropagation(); } }}
      onClick={() => setEdit(e)}>
      {e.start_time && <span className="t">{e.start_time}</span>}
      {!compact && <span className="tag">{KIND_LABEL[e.kind] || e.kind}</span>}
      {e.request_type && <span className={"rq-type sm" + (e.request_type === "INSTALL" ? " ins" : "")}>{e.request_type === "INSTALL" ? "설치" : "AS"}</span>}
      {e.repair_in && <span className="rq-tag">입고수리</span>}
      <span className="ttl">{e.title}</span>
      {compact && who.length > 0 && <span className="ppl" aria-label={"담당 " + who.map((m) => m.name).join(", ")}>{who.slice(0, 3).map((m) => <i key={m.member_id} style={{ background: m.color }} />)}</span>}
      {compact && e.changed_by_other && <span className="chg" aria-label="타인이 변경함" />}
      {!compact && (who.length > 0 || e.changed_by_other) && <span className="sub">{who.map((m) => m.name).join(", ")}{e.changed_by_other && `${who.length ? " · " : ""}타인이 변경함`}</span>}
    </div>
    );
  };

  const live = syncedAt ? `${pad(syncedAt.getHours())}:${pad(syncedAt.getMinutes())}:${pad(syncedAt.getSeconds())} 갱신` : "불러오는 중";
  const tray = (where: "side" | "top") => (
    <section className={"undated-tray " + where} aria-label="날짜 미정 일정">
      <h3 style={{ margin: 0 }}>날짜 미정 <span className="note">{undated.length}건</span>
        <span className="live" title="15초마다, 이 창으로 돌아올 때, 놓은 직후 자동 갱신"><i aria-hidden="true" />실시간 · {live}</span></h3>
      <div className="note">캘린더 날짜로 끌어다 놓거나 ‘날짜 지정’을 누르세요. 서버가 권한·충돌·방문 조건을 확인한 뒤 저장합니다.</div>
      {lastDrop && <div className="undo-bar" role="status">‘{lastDrop.title}’ → {lastDrop.date.slice(5).replace("-", "/")}
        <button type="button" className="btn sm" onClick={undoDrop}>되돌리기</button>
        <button type="button" className="cal-more" aria-label="알림 닫기" onClick={() => setLastDrop(null)}>×</button></div>}
      <div className="undated">{undated.map((e) => (
        <div key={e.event_id} className={"undated-item" + (busy === e.event_id ? " busy" : "")}>
          <Chip e={e} />
          <button type="button" className="btn sm" disabled={!!busy} aria-label={`‘${e.title}’ 날짜 지정`} onClick={() => setPicking(e)}>날짜 지정</button>
        </div>))}
        {undated.length === 0 && <div className="note">없음</div>}</div>
    </section>
  );

  return (
    <>
      <div className="head"><div><h1>캘린더</h1><p>팀 일정·할 일 공유 · 날짜 미정 일정은 실시간 목록에서 캘린더 날짜로 끌어다 놓거나 ‘날짜 지정’으로 넣은 뒤 담당자 지정 · 담당자 이름을 일정 위로 끌어다 놓아도 배정됩니다</p></div></div>
      {request && <RequestSchedule key={request} id={request} onDay={showDay} onClose={closeRequest} />}
      <div className="dash">
        <section className="panel">
          <header>
            <div className="cal-nav">
              <button className="btn sm" aria-label="이전 주" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth(), month.getDate() - 7))}>◀</button>
              <h2>{days[0].slice(5).replace("-", "/")} ~ {days[days.length - 1].slice(5).replace("-", "/")} <span className="note">({WEEKS}주)</span></h2>
              <button className="btn sm" aria-label="다음 주" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth(), month.getDate() + 7))}>▶</button>
              <button className="btn sm" onClick={() => setMonth(weekStart(new Date()))}>이번 주</button>
            </div>
          </header>
          {tray("top")}
          <div className="row mem-filter" role="group" aria-label="팀원별 일정 보기">
            <span className="note">팀원 보기</span>
            <label className="mem-ck all"><input type="checkbox" checked={!filter.length} onChange={() => setFilter([])} /> 전체</label>
            {active.map((m) => (
              <label key={m.member_id} className="mem-ck" draggable
                onDragStart={(x) => x.dataTransfer.setData("text/plain", "mem:" + m.member_id)} title="체크: 이 사람 일정만 보기 · 끌어서 일정 위에 놓기: 담당자 지정">
                <input type="checkbox" checked={filter.includes(m.member_id)}
                  onChange={() => setFilter((f) => (f.includes(m.member_id) ? f.filter((x) => x !== m.member_id) : [...f, m.member_id]))} /><i className="mdot" style={{ background: m.color }} />{m.name}{m.title && <span className="sub">{m.title}</span>}</label>))}
            {active.length === 0 && <span className="note">팀원 명단을 먼저 등록하세요(우측 아래)</span>}
          </div>
          <div className="cal-scroll"><div className="cal">
            {WD.map((w, i) => <div key={w} className={"cal-wd" + (i === 0 ? " sun" : i === 6 ? " sat" : "")}>{w}</div>)}
            {days.map((d) => {
              const dd = parse(d);
              const out = d < today;  // 지난 날짜는 흐리게
              const list = onDay(d);
              const open = expanded === d || list.length <= MAX_CHIPS;
              const shown = open ? list : list.slice(0, MAX_CHIPS - 1);
              return (
                <div key={d} className={"cal-day" + (out ? " out" : "") + (d === today ? " today" : "") + (overDay === d ? " over" : "")}
                  onDragOver={(x) => { x.preventDefault(); setOverDay(d); }} onDragLeave={() => setOverDay((o) => (o === d ? null : o))}
                  onDrop={(x) => { x.preventDefault(); dropDay(d, x.dataTransfer); }}>
                  <div className={"cal-n" + (dd.getDay() === 0 ? " sun" : dd.getDay() === 6 ? " sat" : "")}>{dd.getDate() === 1 || d === days[0] ? `${dd.getMonth() + 1}/${dd.getDate()}` : dd.getDate()}</div>
                  <div className="cal-list">{shown.map((e) => <Chip key={e.event_id} e={e} compact />)}
                    {!open && <button type="button" className="cal-more" onClick={() => setExpanded(d)} title={list.slice(MAX_CHIPS - 1).map((e) => e.title).join("\n")}>+{list.length - shown.length}개 더</button>}
                    {expanded === d && list.length > MAX_CHIPS && <button type="button" className="cal-more" onClick={() => setExpanded(null)}>접기</button>}
                  </div>
                </div>
              );
            })}
          </div></div>
        </section>

        <aside className="panel dash-side">
          {tray("side")}
          <header><h2>일정 만들기</h2></header>
          <HospitalPicker value={form.customer_id ? form.title : ""} onPick={(id, name) => setForm({ ...form, customer_id: id, title: name })} onEnterPicked={create} />
          <div className="row" style={{ flexWrap: "wrap" }}>
            {Object.entries(KINDS).map(([k, l]) => <button key={k} className={"btn sm" + (form.kind === k ? " pri" : "")} onClick={() => setForm({ ...form, kind: k })}>{l}</button>)}
          </div>
          <input className="input" type="time" aria-label="시간(선택)" title="시간(선택) — 날짜는 캘린더로 끌어다 놓아 지정" value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} />
          <textarea className="input" rows={2} aria-label="메모" placeholder="메모(선택)" value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
          <fieldset className="mem-pick"><legend className="note">담당자(선택)</legend>
            {active.map((m) => {
              const on = form.assignee_ids.includes(m.member_id);
              return <label key={m.member_id} className="mem-ck"><input type="checkbox" checked={on}
                onChange={() => setForm({ ...form, assignee_ids: on ? form.assignee_ids.filter((x) => x !== m.member_id) : [...form.assignee_ids, m.member_id] })} /><i className="mdot" style={{ background: m.color }} />{m.name}{m.title && <span className="sub">{m.title}</span>}</label>;
            })}
            {active.length === 0 && <span className="note">팀원 명단 등록 후 선택할 수 있습니다</span>}
          </fieldset>
          <label className="row"><input type="checkbox" checked={withPlanning} onChange={e => setWithPlanning(e.target.checked)} /> 업무 소요시간 및 변경 조건 입력(선택)</label>
          {withPlanning ? <PlanningFields value={creationPlanning} onChange={setCreationPlanning} prefix="신규 일정" /> : <div className="note">미입력 시 소요시간·변경 가능 여부는 미확인 상태이며 자동 재배치 대상이 아닙니다.</div>}
          <button className="btn pri" disabled={creating || (withPlanning && !durationValid(creationPlanning))} onClick={create}>추가 → 날짜 미정 목록</button>


          <h3 style={{ margin: "8px 0 0" }}>팀원 <span className="note">{active.length}명</span></h3>
          {active.length === 0 && <div className="note">담당자 명단이 비어 있습니다.{admin ? " 아래에서 등록하세요." : " 관리자에게 등록을 요청하세요."}</div>}
          {admin && (showRoster || active.length === 0 ? (
            <>
              <textarea className="input" rows={3} aria-label="팀원 명단" placeholder="이름 직급 / 이름 직급 … (슬래시·줄바꿈·쉼표로 구분)" value={roster} onChange={(e) => setRoster(e.target.value)} />
              <button className="btn" disabled={!roster.trim()} onClick={addRoster}>명단 등록</button>
            </>
          ) : <button className="btn sm" onClick={() => setShowRoster(true)}>+ 팀원 추가</button>)}
        </aside>
      </div>

      {picking && <DatePick ev={picking} min={today} busy={!!busy} onClose={() => setPicking(null)}
        onPick={async (d, t) => { const cur = events.find((x) => x.event_id === picking.event_id) || picking; if (await scheduleUndated(cur, d, t)) setPicking(null); }} />}
      {edit && <EventEditor ev={edit} members={active} onClose={() => setEdit(null)}
        onSave={async (b) => { await patch(edit.event_id, b); setEdit(null); }}
        onDelete={async () => { try { await api.del(`/api/team/events/${edit.event_id}`); setEvents((xs) => xs.filter((x) => x.event_id !== edit.event_id)); setEdit(null); } catch (e) { toast(errMsg(e), true); } }} />}
    </>
  );
}

// 날짜 지정(모바일·키보드): 끌어 놓기와 같은 서버 검증 API. 시간은 선택(방문 조건이 있는 병원은 필요).
function DatePick({ ev, min, busy, onClose, onPick }: { ev: Ev; min: string; busy: boolean; onClose: () => void; onPick: (d: string, t?: string) => void }) {
  const [d, setD] = useState(min);
  const [t, setT] = useState(ev.start_time || "");
  return (
    <Modal title="날짜 지정" onClose={onClose}
      extra={<button className="btn pri" disabled={!d || d < min || busy} onClick={() => onPick(d, t || undefined)}>{busy ? "확인 중…" : "이 날짜로 넣기"}</button>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div><b>{ev.title}</b> <span className="note">{KIND_LABEL[ev.kind] || ev.kind}</span></div>
        <label className="note">날짜 <input className="input" type="date" min={min} value={d} onChange={(e) => setD(e.target.value)} /></label>
        <label className="note">시간(선택) <input className="input" type="time" value={t} onChange={(e) => setT(e.target.value)} /></label>
        <div className="note">같은 담당자의 같은 날 일정·방문 제한·업무 기한에 걸리면 넣지 않고 사유를 알려 드립니다.</div>
      </div>
    </Modal>
  );
}

function EventEditor({ ev, members, onClose, onSave, onDelete }: { ev: Ev; members: Member[]; onClose: () => void; onSave: (b: any) => void; onDelete: () => void }) {
  const [f, setF] = useState({ title: ev.title, kind: ev.kind, note: ev.note, start_date: ev.start_date || "", end_date: ev.end_date || "", start_time: ev.start_time,
    assignee_ids: ev.assignee_ids, status: ev.status });
  return (
    <Modal title={ev.assignee_ids.length ? "일정 수정" : "담당자 지정"} onClose={onClose}
      extra={<div className="row"><button className="btn" onClick={() => { if (confirm("이 일정을 삭제할까요?")) onDelete(); }}>삭제</button>
        <button className="btn pri" onClick={() => onSave({ ...f, start_date: f.start_date || null, end_date: f.end_date || null })}>저장</button></div>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <HospitalPicker value={f.title} onPick={(id, name) => setF({ ...f, title: name || f.title, ...(id ? { customer_id: id } : {}) } as any)} />
        <fieldset className="mem-pick"><legend className="note">담당자</legend>
          {members.map((m) => {
            const on = f.assignee_ids.includes(m.member_id);
            return <label key={m.member_id} className="mem-ck"><input type="checkbox" checked={on}
              onChange={() => setF({ ...f, assignee_ids: on ? f.assignee_ids.filter((x) => x !== m.member_id) : [...f.assignee_ids, m.member_id] })} /><i className="mdot" style={{ background: m.color }} />{m.name}{m.title && <span className="sub">{m.title}</span>}</label>;
          })}</fieldset>
        <div className="row" style={{ flexWrap: "wrap" }}>{Object.entries(KINDS).map(([k, l]) => <button key={k} className={"btn sm" + (f.kind === k ? " pri" : "")} onClick={() => setF({ ...f, kind: k })}>{l}</button>)}</div>
        <div className="row" style={{ flexWrap: "wrap" }}>
          <label className="note">시작 <input className="input" type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></label>
          {f.kind !== "VISIT" && <label className="note">종료 <input className="input" type="date" value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} /></label>}
          <label className="note">시간 <input className="input" type="time" value={f.start_time} onChange={(e) => setF({ ...f, start_time: e.target.value })} /></label>
        </div>
        <textarea className="input" rows={3} aria-label="메모" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
        <label className="row"><input type="checkbox" checked={f.status === "DONE"} onChange={(e) => setF({ ...f, status: e.target.checked ? "DONE" : "TODO" })} /> 완료</label>
        <EventPlanningEditor key={ev.event_id} eventId={ev.event_id} />
      </div>
    </Modal>
  );
}

function PlanningFields({value, onChange, prefix}: {value: PlanningDraft; onChange: (v: PlanningDraft) => void; prefix: string}) {
  return <fieldset className="mem-pick" style={{display:"flex",flexDirection:"column",gap:8}}>
    <legend className="note">일정 계획 조건</legend>
    <label className="note">예상 업무 소요시간(분) <input className="input" aria-label={prefix+" 소요시간(분)"} type="number" min={1} max={1440} step={1} value={value.duration} onChange={e=>onChange({...value,duration:e.target.value})}/></label>
    <label className="row"><input type="checkbox" checked={value.movable} onChange={e=>onChange({...value,movable:e.target.checked})}/> 변경 가능</label>
    <label className="row"><input type="checkbox" checked={value.confirmed} onChange={e=>onChange({...value,confirmed:e.target.checked})}/> 확정 약속 / 변경 보호</label>
    <div className="note">확정 약속은 보호합니다. 변경 가능으로 표시해도 자동 이동하지 않습니다.</div>
  </fieldset>
}

function EventPlanningEditor({eventId}: {eventId:string}) {
  const toast=useToast();
  const [data,setData]=useState<PlanningView|null>(null);
  const [value,setValue]=useState<PlanningDraft>(blankPlanning);
  const [loading,setLoading]=useState(true);
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState("");
  const path="/api/schedule/events/"+eventId+"/planning";
  const read=useCallback(async()=>{
    setLoading(true);setError("");setData(null);
    try {
      const v=await api.get<PlanningView>(path);
      setData(v);
      setValue(v.planning?{duration:String(v.planning.duration_minutes),movable:v.planning.movable,confirmed:v.planning.confirmed_appointment}:blankPlanning());
    }catch(e){setError(errMsg(e));}
    finally{setLoading(false);}
  },[path]);
  useEffect(()=>{void read()},[read]);
  const save=async()=>{
    if(!data||saving||!durationValid(value))return;
    setSaving(true);
    try{
      await api.put(path,{...planningBody(value),expected_updated_at:data.planning?.updated_at??null});
      toast("일정 계획 조건을 저장했습니다");
      await read();
    }catch(e){setError(errMsg(e));}
    finally{setSaving(false);}
  };
  return <section aria-label="일정 계획 상세" className="panel" style={{padding:12,gap:8}}>
    <header><h3 style={{margin:0}}>일정 계획 및 연결 업무</h3></header>
    <div className="note">일정 날짜·담당자 저장과 별개입니다. 본인 일정만 계획 조건을 조회·수정할 수 있습니다.</div>
    {loading&&<div className="note">조회 중…</div>}
    {error&&<div role="alert" className="note">{error} <button type="button" className="btn sm" disabled={loading||saving} onClick={()=>void read()}>다시 조회</button></div>}
    {data&&<>
      <div className="note">업무 유형: {KIND_LABEL[data.kind]||data.kind}</div>
      {data.customer_id&&<div className="note">거래처 ID: {data.customer_id}</div>}
      {data.task?<div className="note">연결 업무 ID: {data.task.task_id}<br/>긴급도: {data.task.priority} · 처리 기한: {data.task.due_date||"미정"} · 상태: {data.task.status}<br/>관련 장비: {data.device_model||"미확인"}{data.task.device_id?" · "+data.task.device_id:""}<br/>업무 긴급도·기한 변경은 업무 현황에서 관리합니다.</div>:<div className="note">연결된 본인 업무 없음 또는 조회 권한 없음 — 긴급도·기한을 추정하지 않습니다.</div>}
      {!data.planning&&<div className="note">기존 소요시간 및 변경 조건 미확인</div>}
      <PlanningFields prefix="기존 일정" value={value} onChange={setValue}/>
      <button type="button" className="btn" disabled={saving||loading||!durationValid(value)} onClick={()=>void save()}>계획 조건만 저장</button>
    </>}
  </section>
}

// 병원명 자동완성: 입력 즉시 앞부분 일치 > 이름 포함 > 별칭 포함 > 초성 순으로 나열, ↑↓·Enter 선택. 목록에 있는 거래처만 선택 가능.
const CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ";
const cho = (s: string) => Array.from(s).map((c) => { const o = c.charCodeAt(0) - 0xac00; return o >= 0 && o < 11172 ? CHO[Math.floor(o / 588)] : c; }).join("");
const nk = (s: string) => (s || "").toLowerCase().replace(/[\s()\[\]*·.,_\-]/g, "");
let _custCache: any[] | null = null;

function HospitalPicker({ value, onPick, onEnterPicked }: { value: string; onPick: (id: string, name: string) => void; onEnterPicked?: () => void }) {
  const [q, setQ] = useState(value);
  const [items, setItems] = useState<any[]>(_custCache || []);
  const [open, setOpen] = useState(false);
  const [hi, setHi] = useState(0);
  useEffect(() => { setQ(value); }, [value]);
  useEffect(() => { if (!_custCache) api.get("/api/customers").then((d) => { _custCache = d.items; setItems(d.items); }).catch(() => {}); }, []);
  const hits = useMemo(() => {
    const k = nk(q);
    if (!k) return [];
    const isCho = /^[ㄱ-ㅎ]+$/.test(k);
    const scored: [number, any][] = [];
    for (const c of items) {
      const name = nk(c.canonical_name);
      const names = [name, ...(c.aliases || []).map(nk)];
      let s = -1;
      if (isCho) { if (names.some((n) => cho(n).includes(k))) s = 5; }
      else if (names.some((n) => n.replace(/^[a-z0-9]+/, "").startsWith(k) || n.startsWith(k))) s = 0;
      else if (name.includes(k)) s = 1;
      else if (names.some((n) => n.includes(k))) s = 2;
      else if (names.some((n) => cho(n).includes(cho(k)))) s = 4;
      if (s >= 0) scored.push([s * 1000 + name.length, c]);
    }
    return scored.sort((a, b) => a[0] - b[0]).slice(0, 12).map((x) => x[1]);
  }, [q, items]);
  const pick = (c: any) => { onPick(c.customer_id, c.canonical_name); setQ(c.canonical_name); setOpen(false); };
  return (
    <div className="hp">
      <input className="input" style={{ width: "100%" }} aria-label="병원명" placeholder="병원명 입력 (예: 노송, ㄴㅅ) — 목록에서 선택" value={q} autoComplete="off"
        onChange={(e) => { setQ(e.target.value); setOpen(true); setHi(0); if (value) onPick("", ""); }}
        onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (e.nativeEvent.isComposing) return;
          if (e.key === "ArrowDown") { e.preventDefault(); setHi((h) => Math.min(h + 1, hits.length - 1)); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setHi((h) => Math.max(h - 1, 0)); }
          else if (e.key === "Enter") { e.preventDefault(); if (open && hits[hi]) pick(hits[hi]); else if (value) onEnterPicked?.(); }
          else if (e.key === "Escape") setOpen(false);
        }} />
      {open && q && !value && (
        <div className="hp-list" role="listbox">
          {hits.map((c, i) => (
            <button type="button" key={c.customer_id} role="option" aria-selected={i === hi} className={"hp-opt" + (i === hi ? " on" : "")}
              onMouseDown={(e) => { e.preventDefault(); pick(c); }} onMouseEnter={() => setHi(i)}>
              <b>{c.canonical_name}</b>{c.region && <span className="note"> · {c.region}</span>}<span className="note"> · 장비 {c.device_count}</span>
            </button>))}
          {hits.length === 0 && <div className="note" style={{ padding: 8 }}>일치하는 병원이 없습니다 — 등록되지 않은 병원은 거래처·장비 이력에서 거래처 추가 요청</div>}
        </div>)}
      {value && <div className="note">선택됨: <b>{value}</b> · 다시 입력하면 변경</div>}
    </div>
  );
}
