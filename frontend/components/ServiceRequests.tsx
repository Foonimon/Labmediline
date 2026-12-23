"use client";
// 거래처 온라인 신청(Owner 2026-12-23): 공통 표시 + 캘린더 위 '일정 등록' 칸. 거래처·장비는 후보를 채워 주고 직원이 확인해 확정한다.
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useMe } from "./Shell";
import { CustomerPicker, DevicePicker, type CustomerSel, type DeviceSel } from "./Pickers";
import { errMsg, Pill, useApi, useToast } from "./ui";

const STATE_KIND: Record<string, string> = { STOPPED: "p-bad", PARTIAL: "p-warn", USABLE: "p-gray" };
const when = (s: string) => new Date(s).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });

export function RequestPhotos({ id, n }: { id: string; n: number }) {
  if (!n) return null;
  return <div className="rq-thumbs">{Array.from({ length: n }, (_, i) => <a key={i} href={`/api/service-requests/${id}/photos/${i}`} target="_blank" rel="noreferrer">
    <img src={`/api/service-requests/${id}/photos/${i}`} alt={`신청 사진 ${i + 1}`} loading="lazy" /></a>)}</div>;
}

export function RequestInfo({ r }: { r: any }) {
  const visits = [r.visit1, r.visit2].filter(Boolean);
  return <>
    <div className="row" style={{ gap: 8, flexWrap: "wrap" }}><b>{r.no}번 · {r.hospital}</b><Pill kind={STATE_KIND[r.device_state]}>{r.device_state_label}</Pill><Pill kind="p-info">{r.category_label}</Pill>{r.pre_visit === "필요" && <Pill kind="p-warn">사전 방문 필요</Pill>}<span className="note">{when(r.created_at)} 신청</span></div>
    <div>{r.model}{r.serial_no && ` · S/N ${r.serial_no}`}{r.error_code && ` · 에러 ${r.error_code}`}</div>
    <div style={{ whiteSpace: "pre-wrap" }}>{r.symptom}</div>
    {(r.occurred || r.tried) && <div className="note">{[r.occurred && `발생: ${r.occurred}`, r.tried && `해 본 조치: ${r.tried}`].filter(Boolean).join(" · ")}</div>}
    <div className="note">방문 희망: {visits.map((v: any, i: number) => `${i + 1}순위 ${v.date} ${v.part}`).join(" / ")}{r.visit_note && ` · ${r.visit_note}`}</div>
    <div className="note">{[r.department, r.requester].filter(Boolean).join(" ")} · <a href={`tel:${r.phone.replace(/[^0-9+]/g, "")}`}>{r.phone}</a>{r.email && ` · ${r.email}`} · {r.address}{r.location && ` (${r.location})`}</div>
    <RequestPhotos id={r.request_id} n={r.photos} />
  </>;
}

/** 신청 카드 오른쪽 메모지: Hermes 사전 검토 — 방문 전에 먼저 처리할 일을 체크한다. */
export function RequestMemo({ r, onChange }: { r: any; onChange: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const n = r.note, open = r.status === "NEW" || r.status === "CLAIMED";
  const post = async (path: string, body?: any) => {
    setBusy(true);
    try { await api.post(`/api/service-requests/${r.request_id}/precheck${path}`, body); } catch (e) { toast(errMsg(e), true); }
    setBusy(false); onChange();
  };
  const again = open && n.status !== "WAIT" && <button className="btn sm" disabled={busy} onClick={() => post("")}>{n.status ? "다시 검토" : "AI 사전 검토"}</button>;
  if (!n.status && !open) return null;
  return <aside className="rq-memo" aria-label={`${r.no}번 선제 조치 메모`}>
    <div className="rq-memo-h"><b>선제 조치 메모</b><span>{n.status === "DONE" && "AI 사전 검토"}{again}</span></div>
    {n.status === "WAIT" && <p>Hermes가 과거 기록과 매뉴얼을 확인하고 있습니다. 끝나면 여기에 나타납니다.</p>}
    {n.status === "FAILED" && <p>사전 검토를 끝내지 못했습니다.</p>}
    {!n.status && <p>아직 사전 검토를 하지 않은 신청입니다.</p>}
    {n.status === "DONE" && n.summary && <p>{n.summary}</p>}
    <div className="rq-memo-b"><div>{!!n.actions?.length && <ul>{n.actions.map((a: any) => <li key={a.id}><label><input type="checkbox" checked={!!a.done_by} disabled={busy || !r.can_handle} onChange={(e) => post(`/${a.id}`, { done: e.target.checked })} />
      <span className={a.done_by ? "done" : ""}>{a.text}</span></label>
      <small>{a.done_by && `${a.done_by} 처리함 · `}{a.ref ? <a href={a.ref.link} target="_blank" rel="noreferrer">근거: {a.ref.label}</a> : "일반 점검(회사 자료 근거 없음)"}</small></li>)}</ul>}</div>
    {n.status === "DONE" && <div>
      {!!n.ask?.length && <div><b>전화로 물을 것</b><ul className="rq-dot">{n.ask.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></div>}
      {!!n.bring?.length && <div><b>챙길 것</b><ul className="rq-dot">{n.bring.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></div>}
      {!r.want_guide ? <small>신청자가 AI 안내를 고르지 않아 보내지 않습니다.</small> : <details><summary>신청자에게 보이는 AI 안내 {n.guide_off ? "(내림)" : n.guide.length ? `${n.guide.length}건` : "없음"}</summary>
        <ul className="rq-dot">{n.guide.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
        {n.guide_held > 0 && <p>신청자에게 알맞지 않은 내용 {n.guide_held}건은 뺐습니다.</p>}
        {!!n.guide.length && (r.can_handle || r.status === "ACCEPTED") && <button className="btn sm" disabled={busy} onClick={() => post("/guide", { on: !!n.guide_off })}>{n.guide_off ? "다시 보이기" : "안내 내리기"}</button>}</details>}
    </div>}</div>
  </aside>;
}

/** 캘린더 위 일정 등록 칸 — '/dashboard?request=…' 로 열린다. onDay: 고른 날짜로 캘린더 이동, onClose: 닫기(등록했으면 날짜). */
export function RequestSchedule({ id, onDay, onClose }: { id: string; onDay: (d: string) => void; onClose: (saved?: string) => void }) {
  const me = useMe();
  const toast = useToast();
  const { data: r, error, reload } = useApi<any>(`/api/service-requests/${id}`);
  const [cust, setCust] = useState<CustomerSel>(null);
  const [dev, setDev] = useState<DeviceSel>(null);
  const [who, setWho] = useState(me.user_id);
  const [day, setDay] = useState("");
  const [time, setTime] = useState("");
  const [busy, setBusy] = useState(false);
  const ready = useRef(false);
  const pickDay = (d: string) => { setDay(d); if (d) onDay(d); };
  useEffect(() => {
    if (!r || ready.current) return;   // 메모를 체크해 다시 불러와도 고른 값은 그대로
    ready.current = true;
    if (r.suggest?.customers.length === 1) setCust(r.suggest.customers[0]);
    if (r.suggest?.device) setDev(r.suggest.device);
    pickDay(r.visit1.date);
  }, [r]); // eslint-disable-line react-hooks/exhaustive-deps
  const send = async (visit: boolean) => {
    if (!cust) { toast("거래처를 먼저 고르세요", true); return; }
    if (visit && !day) { toast("방문일을 고르세요", true); return; }
    setBusy(true);
    try {
      const x = await api.post(`/api/service-requests/${id}/accept`, { customer_id: cust.customer_id, device_id: dev?.device_id || null, assignee_id: who, visit_date: visit ? day : null, visit_time: visit && time ? time : null });
      window.dispatchEvent(new Event("lml:badges"));
      if (visit && !x.event.assignee_ids.length) toast("일정을 등록했지만 담당자가 비어 있습니다. 팀원 명단에 이 직원 계정이 연결되지 않았습니다. 캘린더에서 담당자를 지정하세요", true);
      else toast(visit ? "방문 일정을 등록하고 콜로 접수했습니다" : "방문 없이 콜로 접수했습니다");
      onClose(visit ? day : undefined);
    } catch (e) { toast(errMsg(e), true); setBusy(false); }
  };
  const release = async () => {
    try { await api.post(`/api/service-requests/${id}/release`); window.dispatchEvent(new Event("lml:badges")); toast("다른 직원이 맡을 수 있게 내려놓았습니다"); onClose(); }
    catch (e) { toast(errMsg(e), true); }
  };
  const users = (r?.staff || []).filter((m: any) => m.user_id !== me.user_id);
  const s = r?.suggest;
  return <section className="panel" aria-label="온라인 신청 일정 등록"><header><h2>온라인 신청 일정 등록</h2><button className="btn sm" onClick={() => onClose()}>닫기</button></header>
    {error ? <p className="note">{errMsg(error)} <button className="btn sm" onClick={reload}>다시 불러오기</button></p> : !r ? <p className="note">불러오는 중…</p> : <>
      <div className="rq-cq"><div className="rq-card"><div><RequestInfo r={r} /></div><RequestMemo r={r} onChange={reload} /></div></div>
      {!r.can_handle ? <p className="note">{r.status === "ACCEPTED" ? `${r.handled_by}님이 이미 접수했습니다.` : `${r.handled_by}님이 맡은 신청입니다.`}</p> : <>
        <div className="grid g2"><CustomerPicker value={cust} onChange={setCust} /><DevicePicker value={dev} onChange={setDev} customerId={cust?.customer_id} /></div>
        <div className="note">{s?.customers.length ? <>등록 자료에서 찾은 후보({s.by}): {s.customers.map((c: any) => <button key={c.customer_id} type="button" className="btn sm" onClick={() => { setCust(c); setDev(null); }}>{c.label}</button>)} 신청 내용과 맞는지 확인하세요.</> : "등록된 거래처에서 비슷한 이름을 찾지 못했습니다. 직접 검색해 고르세요."}</div>
        <div className="row" style={{ gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
          <label>방문일<input className="input" type="date" value={day} onChange={(e) => pickDay(e.target.value)} /></label>
          <label>시간<input className="input" type="time" value={time} onChange={(e) => setTime(e.target.value)} /></label>
          <label>담당<select className="input" value={who} onChange={(e) => setWho(e.target.value)}><option value={me.user_id}>나 ({me.name})</option>{users.map((m: any) => <option key={m.user_id} value={m.user_id}>{m.name}{m.department ? ` (${m.department})` : ""}</option>)}</select></label>
          {r.visit2 && <span className="row" style={{ gap: 6 }}>{[r.visit1, r.visit2].map((v: any, i: number) => <button key={i} type="button" className="btn sm" aria-pressed={day === v.date} onClick={() => pickDay(v.date)}>{i + 1}순위 {v.date.slice(5).replace("-", "/")} {v.part}</button>)}</span>}
        </div>
        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          <button className="btn pri" disabled={busy} onClick={() => send(true)}>일정 등록</button>
          <button className="btn" disabled={busy} onClick={() => send(false)}>방문 없이 접수</button>
          {r.status === "CLAIMED" && <button className="btn" disabled={busy} onClick={release}>내려놓기</button>}
        </div></>}
    </>}
  </section>;
}
