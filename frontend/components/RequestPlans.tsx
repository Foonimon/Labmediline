"use client";
// '오늘' 화면 맨 위(Owner 2026-12-23): 내가 맡은 온라인 접수마다 지금 할 일을 먼저 알려 주고, 준비 → 처리 → 결과까지 이 자리에서 이어서 한다.
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { AssignButton, RepairButton, RequestInfo, RequestMemo } from "./ServiceRequests";
import { errMsg, Pill, useApi, useToast } from "./ui";

const STEPS = [["SCHEDULE", "일정 등록"], ["PREP", "방문 전 준비"], ["WORK", "방문·처리"], ["RESULT", "결과 기록"]];
const RES = [["RESOLVED", "해결"], ["WORKAROUND", "임시 조치"], ["UNRESOLVED", "미해결"]];
const dday = (v: any) => !v ? "" : `${v.days < 0 ? `${-v.days}일 지남` : v.days === 0 ? "오늘" : v.days === 1 ? "내일" : `${v.days}일 뒤`} · ${v.date.slice(5).replace("-", "/")}${v.time ? ` ${v.time}` : ""}`;

export function RequestPlans() {
  const q = useApi<any>("/api/service-requests/plans");
  const { reload } = q;
  const waiting = q.data?.items.some((p: any) => p.request.note.status === "WAIT");
  useEffect(() => {
    const tick = () => { if (document.visibilityState === "visible") reload(); };
    const t = setInterval(tick, waiting ? 5000 : 60000);
    document.addEventListener("visibilitychange", tick);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", tick); };
  }, [reload, waiting]);
  if (!q.data && q.error) return <p className="note">맡은 접수를 불러오지 못했습니다. <button className="btn sm" onClick={reload}>다시 불러오기</button></p>;
  if (!q.data?.items.length) return null;
  const asked = new URLSearchParams(location.search).get("request");   // 방금 일정을 등록하고 넘어온 건
  const show = q.data.items.some((p: any) => p.request.request_id === asked) ? asked : q.data.items[0].request.request_id;
  return <section className="panel" aria-label="내가 맡은 온라인 접수"><header><h2>내가 맡은 온라인 접수 {q.data.items.length}건</h2><Link href="/requests" className="btn sm">온라인 접수 보기</Link></header>
    <ul className="mv-list">{q.data.items.map((p: any) => <Plan key={p.request.request_id} p={p} first={p.request.request_id === show} jump={p.request.request_id === asked} staff={q.data.staff} reload={reload} />)}</ul></section>;
}

function Plan({ p, first, jump, staff, reload }: { p: any; first: boolean; jump: boolean; staff: any[]; reload: () => void }) {
  const toast = useToast();
  const [open, setOpen] = useState(first);
  const el = useRef<HTMLLIElement>(null);
  useEffect(() => { if (jump) el.current?.scrollIntoView({ block: "center" }); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(p.call?.result || "");
  const [res, setRes] = useState("");
  const r = p.request, c = p.call, at = STEPS.findIndex(([k]) => k === p.stage);
  const patch = async (body: any, ok: string) => {
    setBusy(true);
    try { await api.patch(`/api/calls/${c.call_id}`, { expected_revision: c.revision, ...body }); toast(ok); window.dispatchEvent(new Event("lml:badges")); }
    catch (e) { toast(errMsg(e), true); }
    setBusy(false); reload();
  };
  const ask = c && `/chat?new=1&q=${encodeURIComponent(r.type === "INSTALL"
    ? `${p.customer || r.hospital}의 "${c.title}" 건을 준비하려고 합니다. ${r.model} 매뉴얼과 과거 기록에서 설치 조건(놓을 자리·전원·급배수)과 설치 순서, 확인할 항목을 근거 번호와 함께 알려줘.`
    : `${p.customer || r.hospital}의 "${c.title}" 건을 처리하려고 합니다. ${r.model} 과거 서비스리포트와 매뉴얼에서 비슷한 사례를 찾아, 확인할 순서와 조치 방법을 근거 번호와 함께 알려줘.`)}`;
  return <li className="rq-plan" ref={el}>
    <button type="button" className="rq-plan-h" aria-expanded={open} onClick={() => setOpen(!open)}>
      <span className="row" style={{ gap: 8, flexWrap: "wrap" }}><span className={"rq-type" + (r.type === "INSTALL" ? " ins" : "")}>{r.type_label}</span><b>{r.no}번 · {p.customer || r.hospital}</b>{p.visit && <Pill kind={p.visit.days <= 0 ? "p-bad" : p.visit.days === 1 ? "p-warn" : "p-info"}>{dday(p.visit)}</Pill>}{r.repair_in && <Pill kind="p-bad">입고수리</Pill>}<span className="note">{open ? "접기" : "펼치기"}</span></span>
      <span className="rq-next"><b>지금 할 일</b> {p.next}</span>
    </button>
    <ol className="rq-steps">{STEPS.map(([k, v], i) => <li key={k} className={i < at ? "done" : i === at ? "now" : ""} aria-current={i === at ? "step" : undefined}>{v}{k === "PREP" && p.prep_left > 0 && ` (${p.prep_left}개 남음)`}</li>)}</ol>
    {open && <div className="rq-cq"><div className="rq-card"><div>
      <RequestInfo r={r} />
      <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
        {!c && <Link className="btn pri" href={`/dashboard?request=${r.request_id}`}>일정 등록</Link>}
        {c && p.stage !== "RESULT" && <button className="btn pri" disabled={busy} onClick={() => patch({ status: "IN_PROGRESS" }, "처리를 시작했습니다. 끝나면 결과를 적어 주세요")}>처리 시작</button>}
        {ask && <Link className="btn" href={ask}>AI에게 처리 방법 묻기</Link>}
        {c && <Link className="btn" href="/dashboard">캘린더</Link>}
        <AssignButton r={r} staff={staff} onChange={reload} />
        <RepairButton r={r} onChange={reload} />
      </div>
      {c && p.stage === "RESULT" && (["OPEN", "ASSIGNED"].includes(c.status) ? <button className="btn pri" disabled={busy} onClick={() => patch({ status: "IN_PROGRESS" }, "결과를 적어 주세요")}>결과 적기</button> :
        <form className="rq-result" onSubmit={(e) => { e.preventDefault(); patch({ status: "COMPLETED", result: result.trim(), resolution: res }, "결과를 저장하고 종결했습니다"); }}>
          <label>처리 결과<textarea className="input" rows={3} required maxLength={4000} value={result} onChange={(e) => setResult(e.target.value)} placeholder="확인한 원인과 한 조치(환자 정보는 적지 마세요)" /></label>
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}><select className="input" aria-label="해결 여부" required value={res} onChange={(e) => setRes(e.target.value)}><option value="">해결 여부 선택…</option>{RES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <button className="btn pri" disabled={busy || !result.trim() || !res}>결과 저장하고 종결</button></div>
          <span className="note">부품 대기·후속 업무·서비스리포트 연결은 <Link href="/calls">콜 접수·처리</Link>에서 합니다.</span>
        </form>)}
    </div><RequestMemo r={r} onChange={reload} /></div></div>}
  </li>;
}
