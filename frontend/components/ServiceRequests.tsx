"use client";
// 거래처 온라인 신청(Owner 2026-12-23): 공통 표시 + 캘린더 위 '일정 등록' 칸. 거래처·장비는 후보를 채워 주고 직원이 확인해 확정한다.
import { useRouter } from "next/navigation";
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

/** 담당 직원 고르기(여러 명). 먼저 고른 직원이 주담당 — 이름을 다시 누르면 빠진다. */
export function StaffPick({ staff, value, onChange }: { staff: any[]; value: string[]; onChange: (v: string[]) => void }) {
  return <div className="rq-staff" role="group" aria-label="담당 직원 고르기(여러 명)">{staff.map((s) => { const i = value.indexOf(s.user_id); return <label key={s.user_id} className={i >= 0 ? "on" : ""}>
    <input type="checkbox" checked={i >= 0} onChange={() => onChange(i >= 0 ? value.filter((x) => x !== s.user_id) : [...value, s.user_id])} />{s.name}{s.department ? ` (${s.department})` : ""}{i === 0 && <b>주담당</b>}</label>; })}</div>;
}

/** 담당 직원 배정·변경 버튼. 접수 뒤에 바꾸면 콜 담당자와 방문 일정도 함께 바뀐다. */
export function AssignButton({ r, staff, onChange }: { r: any; staff: any[]; onChange: () => void }) {
  const toast = useToast();
  const [sel, setSel] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);
  if (r.status === "REJECTED" || !r.can_prep) return null;
  const now = r.team.map((p: any) => p.user_id);
  const all = [...staff, ...r.team.filter((p: any) => !staff.some((s) => s.user_id === p.user_id))];
  const save = async () => {
    setBusy(true);
    try {
      await api.post(`/api/service-requests/${r.request_id}/assign`, { user_ids: sel });
      toast(`담당 직원을 ${sel!.length}명으로 정했습니다`); setSel(null); window.dispatchEvent(new Event("lml:badges"));
    } catch (e) { toast(errMsg(e), true); }
    setBusy(false); onChange();
  };
  return <><button type="button" className="btn" aria-expanded={!!sel} onClick={() => setSel(sel ? null : now)}>{now.length ? "담당 직원 변경" : "직원 배정"}</button>
    {sel && <div className="rq-assign"><span className="note">여러 명을 고를 수 있습니다. 먼저 고른 직원이 주담당입니다.</span><StaffPick staff={all} value={sel} onChange={setSel} />
      <span className="row" style={{ gap: 8 }}><button type="button" className="btn pri" disabled={busy || !sel.length || sel.join() === now.join()} onClick={save}>{sel.length}명 배정</button><button type="button" className="btn" onClick={() => setSel(null)}>닫기</button></span></div>}</>;
}

/** 설치·AS 구분 — AI 사전 검토가 신청 내용을 읽고 정한 값. 온라인 접수 화면에서만 쓴다. */
const TypePill = ({ r }: { r: any }) => r.type ? <span className={"rq-type" + (r.type === "INSTALL" ? " ins" : "")}>{r.type_label}</span>
  : <Pill kind={r.type_state === "WAIT" ? "p-info" : "p-warn"}>{r.type_state === "WAIT" ? "AI 구분 중" : "설치·AS 확인 필요"}</Pill>;

export function RequestInfo({ r, showType }: { r: any; showType?: boolean }) {
  const visits = [r.visit1, r.visit2].filter(Boolean);
  return <>
    <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>{showType && <TypePill r={r} />}<b>{r.no}번 · {r.hospital}</b>{r.device_state_label && <Pill kind={STATE_KIND[r.device_state]}>{r.device_state_label}</Pill>}<Pill kind="p-info">{r.category_label}</Pill>{r.pre_visit === "필요" && <Pill kind="p-warn">사전 방문 필요</Pill>}{r.repair_in && <Pill kind="p-bad">입고수리</Pill>}<span className="note">{when(r.created_at)} 신청</span></div>
    <div>{r.model}{r.serial_no && ` · S/N ${r.serial_no}`}{r.error_code && ` · 에러 ${r.error_code}`}</div>
    <div style={{ whiteSpace: "pre-wrap" }}>{r.symptom}</div>
    {(r.occurred || r.tried) && <div className="note">{[r.occurred && `발생: ${r.occurred}`, r.tried && `해 본 조치: ${r.tried}`].filter(Boolean).join(" · ")}</div>}
    <div className="note">방문 희망: {visits.map((v: any, i: number) => `${i + 1}순위 ${v.date} ${v.part}`).join(" / ")}{r.visit_note && ` · ${r.visit_note}`}</div>
    <div className="note">{[r.department, r.requester].filter(Boolean).join(" ")} · <a href={`tel:${r.phone.replace(/[^0-9+]/g, "")}`}>{r.phone}</a>{r.email && ` · ${r.email}`} · {r.address}{r.location && ` (${r.location})`}</div>
    {!!r.team.length && <div>담당: <b>{r.team.map((p: any) => p.name).join(", ")}</b></div>}
    <RequestPhotos id={r.request_id} n={r.photos} />
  </>;
}

/** 입고수리 체크 버튼 — 누르면 신청자 상태 화면과 모든 직원 화면에 안내된다. 다시 누르면 취소. */
export function RepairButton({ r, onChange }: { r: any; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  if (r.status === "REJECTED" || (!r.repair_in && !r.can_prep)) return null;
  const on = !!r.repair_in;
  const set = async () => {
    if (!confirm(on ? "입고수리 표시를 취소할까요? 신청자 화면의 안내도 함께 내려갑니다." : "입고수리로 표시할까요? 신청자의 신청 상태 화면과 모든 직원 화면에 바로 안내됩니다.")) return;
    setBusy(true);
    try { await api.post(`/api/service-requests/${r.request_id}/repair-in`, { on: !on }); toast(on ? "입고수리 표시를 취소했습니다" : "입고수리로 표시하고 신청자·직원 화면에 안내했습니다"); window.dispatchEvent(new Event("lml:badges")); }
    catch (e) { toast(errMsg(e), true); }
    setBusy(false); onChange();
  };
  const text = () => `온라인 신청 ${r.no}번 장비는 입고수리가 필요합니다. 장비를 저희 회사로 옮겨서 수리하는 방식이며, 옮기는 방법과 날짜는 담당 직원이 연락드려 함께 정합니다. 연락 전에는 장비를 먼저 보내지 말아 주세요. 신청 상태: ${location.origin}/request/status#${r.request_id}`;
  const copy = async () => { try { await navigator.clipboard.writeText(text()); toast("신청자에게 보낼 문구를 복사했습니다"); } catch { toast("복사하지 못했습니다", true); } };
  const phone = r.phone.replace(/[^0-9+]/g, "");
  return <>
    <button type="button" className={"btn rq-repair" + (on ? " on" : "")} aria-pressed={on} disabled={busy || !r.can_prep} onClick={set}><span aria-hidden="true">{on ? "☑" : "☐"}</span> 입고수리</button>
    {on && <div className="rq-repair-n"><b>입고수리 건입니다.</b> {r.repair_in.by && `${r.repair_in.by}님이 ${when(r.repair_in.at)}에 표시했습니다. `}신청자의 신청 상태 화면에 안내 중입니다. 신청자가 화면을 닫았을 수 있으니 문자나 메신저로도 알려 주세요.
      <span className="row" style={{ gap: 8, flexWrap: "wrap" }}><button type="button" className="btn sm" onClick={copy}>안내 문구 복사</button>{phone.length >= 8 && <button type="button" className="btn sm" onClick={() => { location.href = `sms:${phone}?&body=${encodeURIComponent(text())}`; }}>문자 앱으로 보내기</button>}</span></div>}
  </>;
}

/** 신청 카드 오른쪽 메모지: Hermes 사전 검토 — 방문 전에 먼저 처리할 일을 체크한다. */
export function RequestMemo({ r, onChange, showType }: { r: any; onChange: () => void; showType?: boolean }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const n = r.note, open = r.status !== "REJECTED" && r.can_prep;
  const post = async (path: string, body?: any) => {
    setBusy(true);
    try { await api.post(`/api/service-requests/${r.request_id}/precheck${path}`, body); } catch (e) { toast(errMsg(e), true); }
    setBusy(false); onChange();
  };
  const again = open && n.status !== "WAIT" && <button className="btn sm" disabled={busy} onClick={() => post("")}>{n.status ? "다시 검토" : "AI 사전 검토"}</button>;
  if (!n.status && !open) return null;
  return <aside className="rq-memo" aria-label={`${r.no}번 선제 조치 메모`}>
    <div className="rq-memo-h"><b>선제 조치 메모</b><span>{n.status === "DONE" && "AI 사전 검토"}{again}</span></div>
    {showType && r.type && <p><b>{r.type_label}</b>{n.type_reason && `: ${n.type_reason}`}</p>}
    {n.status === "WAIT" && <p>Hermes가 과거 기록과 매뉴얼을 확인하고 있습니다. 끝나면 여기에 나타납니다.</p>}
    {n.status === "FAILED" && <p>사전 검토를 끝내지 못했습니다.</p>}
    {!n.status && <p>아직 사전 검토를 하지 않은 신청입니다.</p>}
    {n.status === "DONE" && n.summary && <p>{n.summary}</p>}
    <div className="rq-memo-b"><div>{!!n.actions?.length && <ul>{n.actions.map((a: any) => <li key={a.id}><label><input type="checkbox" checked={!!a.done_by} disabled={busy || !r.can_prep} onChange={(e) => post(`/${a.id}`, { done: e.target.checked })} />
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
  const router = useRouter();
  const toast = useToast();
  const { data: r, error, reload } = useApi<any>(`/api/service-requests/${id}`);
  const [cust, setCust] = useState<CustomerSel>(null);
  const [dev, setDev] = useState<DeviceSel>(null);
  const [who, setWho] = useState<string[]>([me.user_id]);   // 첫 번째 = 주담당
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
    if (r.team.length) setWho(r.team.map((p: any) => p.user_id));
    pickDay(r.visit1.date);
  }, [r]); // eslint-disable-line react-hooks/exhaustive-deps
  const send = async (visit: boolean) => {
    if (!cust) { toast("거래처를 먼저 고르세요", true); return; }
    if (!who.length) { toast("담당 직원을 1명 이상 고르세요", true); return; }
    if (visit && !day) { toast("방문일을 고르세요", true); return; }
    setBusy(true);
    try {
      const x = await api.post(`/api/service-requests/${id}/accept`, { customer_id: cust.customer_id, device_id: dev?.device_id || null, assignee_ids: who, visit_date: visit ? day : null, visit_time: visit && time ? time : null });
      window.dispatchEvent(new Event("lml:badges"));
      if (x.unlinked.length) toast(`일정을 등록했지만 ${x.unlinked.join(", ")}님은 일정 담당자에 넣지 못했습니다. 팀원 명단에 계정이 연결되지 않았습니다. 캘린더에서 담당자를 지정하세요`, true);
      else toast(visit ? "방문 일정을 등록했습니다. 이어서 할 일을 확인하세요" : "방문 없이 콜로 접수했습니다");
      if (who.includes(me.user_id)) router.push(`/personal-agent?request=${id}`);   // 내가 처리하는 건은 바로 진행 안내로
      else onClose(visit ? day : undefined);
    } catch (e) { toast(errMsg(e), true); setBusy(false); }
  };
  const release = async () => {
    try { await api.post(`/api/service-requests/${id}/release`); window.dispatchEvent(new Event("lml:badges")); toast("다른 직원이 맡을 수 있게 내려놓았습니다"); onClose(); }
    catch (e) { toast(errMsg(e), true); }
  };
  const users = [...(r?.staff || [])].sort((a: any, b: any) => Number(b.user_id === me.user_id) - Number(a.user_id === me.user_id));   // 나를 맨 앞에
  const s = r?.suggest;
  return <section className="panel" aria-label="온라인 신청 일정 등록"><header><h2>온라인 신청 일정 등록</h2><button className="btn sm" onClick={() => onClose()}>닫기</button></header>
    {error ? <p className="note">{errMsg(error)} <button className="btn sm" onClick={reload}>다시 불러오기</button></p> : !r ? <p className="note">불러오는 중…</p> : <>
      <div className="rq-cq"><div className="rq-card"><div><RequestInfo r={r} /></div><RequestMemo r={r} onChange={reload} /></div></div>
      {!r.can_handle ? <p className="note">{r.status === "ACCEPTED" ? `${r.handled_by}님이 이미 접수했습니다.` : `${r.handled_by}님이 맡은 신청입니다.`}</p> : <>
        <div className="grid g2"><CustomerPicker value={cust} onChange={setCust} /><DevicePicker value={dev} onChange={setDev} customerId={cust?.customer_id} /></div>
        <div className="note">{s?.customers.length ? <>등록 자료에서 찾은 후보({s.by}): {s.customers.map((c: any) => <button key={c.customer_id} type="button" className="btn sm" onClick={() => { setCust(c); setDev(null); }}>{c.label}</button>)} 신청 내용과 맞는지 확인하세요.</> : "등록된 거래처에서 비슷한 이름을 찾지 못했습니다. 직접 검색해 고르세요."}</div>
        <div><span className="note">담당 직원 — 여러 명을 고를 수 있습니다. 먼저 고른 직원이 주담당입니다.</span><StaffPick staff={users} value={who} onChange={setWho} /></div>
        <div className="row" style={{ gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
          <label>방문일<input className="input" type="date" value={day} onChange={(e) => pickDay(e.target.value)} /></label>
          <label>시간<input className="input" type="time" value={time} onChange={(e) => setTime(e.target.value)} /></label>
          {r.visit2 && <span className="row" style={{ gap: 6 }}>{[r.visit1, r.visit2].map((v: any, i: number) => <button key={i} type="button" className="btn sm" aria-pressed={day === v.date} onClick={() => pickDay(v.date)}>{i + 1}순위 {v.date.slice(5).replace("-", "/")} {v.part}</button>)}</span>}
        </div>
        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          <button className="btn pri" disabled={busy} onClick={() => send(true)}>일정 등록</button>
          <button className="btn" disabled={busy} onClick={() => send(false)}>방문 없이 접수</button>
          <RepairButton r={r} onChange={reload} />
          {r.status === "CLAIMED" && <button className="btn" disabled={busy} onClick={release}>내려놓기</button>}
        </div></>}
    </>}
  </section>;
}
