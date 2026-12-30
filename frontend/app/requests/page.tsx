"use client";
// 온라인 접수(Owner 2026-12-23): 거래처 신청을 전 직원이 실시간으로 보고 '내가 처리'를 누르면 캘린더의 일정 등록 칸으로 이어진다.
import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { RepairStrip } from "@/components/RepairNotice";
import { AssignButton, RepairButton, RequestInfo, RequestMemo } from "@/components/ServiceRequests";
import { errMsg, Pill, useToast } from "@/components/ui";

const POLL_MS = 5000;
const KIND: Record<string, string> = { NEW: "p-warn", CLAIMED: "p-info", ACCEPTED: "p-ok", REJECTED: "p-gray" };
const TABS = [["OPEN", "처리 전"], ["ACCEPTED", "접수 완료"], ["REJECTED", "반려"], ["ALL", "전체"]];

export default function RequestsPage() {
  const toast = useToast();
  const router = useRouter();
  const [tab, setTab] = useState("OPEN");
  const [type, setType] = useState("");   // 설치 요청 / AS 요청
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState("");
  const [at, setAt] = useState("");
  const [busy, setBusy] = useState("");
  const [url, setUrl] = useState("");
  const top = useRef<number | null>(null);   // 지금까지 본 가장 큰 신청 번호 — 새 신청 알림용
  const seq = useRef(0);
  const load = useCallback(async () => {
    const my = ++seq.current;
    try {
      const x = await api.get<any>(`/api/service-requests?status=${tab}`);
      if (my !== seq.current) return;
      setD(x); setErr(""); setAt(new Date().toLocaleTimeString("ko-KR", { hour12: false }));
      if (tab !== "OPEN") return;
      const max = Math.max(0, ...x.items.map((r: any) => r.no));
      if (top.current !== null && max > top.current) {
        toast(`새 신청 ${x.items.filter((r: any) => r.no > (top.current as number)).length}건이 들어왔습니다`);
        window.dispatchEvent(new Event("lml:badges"));
      }
      top.current = Math.max(top.current || 0, max);
    } catch (e) { if (my === seq.current) setErr(errMsg(e)); }
  }, [tab]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    setUrl(location.origin + "/request");
    const tick = () => { if (document.visibilityState === "visible") load(); };
    load();
    const t = setInterval(tick, POLL_MS);
    document.addEventListener("visibilitychange", tick);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", tick); };
  }, [load]);
  const act = async (r: any, path: string, body?: any, ok?: string) => {
    setBusy(r.request_id);
    try {
      await api.post(`/api/service-requests/${r.request_id}/${path}`, body);
      window.dispatchEvent(new Event("lml:badges"));
      if (path === "claim") { router.push(`/dashboard?request=${r.request_id}`); return; }
      if (ok) toast(ok);
    } catch (e) { toast(errMsg(e), true); }
    setBusy(""); load();
  };
  const reject = (r: any) => { const reason = prompt("반려 사유(중복·장난 신청 등)"); if (reason && reason.trim().length >= 2) act(r, "reject", { reason }); };
  const copy = async () => { try { await navigator.clipboard.writeText(url); toast("주소를 복사했습니다"); } catch { toast("복사하지 못했습니다. 주소를 길게 눌러 복사하세요", true); } };
  const count = (t: string) => d?.items.filter((r: any) => r.type === t).length || 0;
  const shown = d?.items.filter((r: any) => !type || r.type === type) || [];
  const qr = `/api/service-requests/qr?url=${encodeURIComponent(url)}`;
  return <>
    <div className="head"><div><h1>온라인 접수</h1><p>거래처가 보낸 신청입니다. ‘내가 처리’를 누르면 캘린더에서 바로 일정을 등록하고, ‘직원 배정’에서 여러 직원에게 함께 맡길 수도 있습니다. 설치 요청인지 AS 요청인지는 AI가 신청 내용을 읽고 구분합니다.</p></div></div>
    {d && !d.enabled && <p className="note">온라인 신청 받기가 꺼져 있습니다. 거래처가 주소를 열면 ‘받고 있지 않습니다’로 보입니다.</p>}
    {d?.enabled && url && <details className="panel"><summary>거래처에 보낼 주소·QR·엑셀 양식</summary><div className="rq-link"><img src={qr} alt="신청 화면 QR 코드" width={160} height={160} />
      <div><a href="/request" target="_blank" rel="noreferrer">{url}</a><div className="row" style={{ gap: 8, flexWrap: "wrap" }}><button className="btn sm" onClick={copy}>주소 복사</button><a className="btn sm" href={qr} download="request-qr.svg">QR 저장</a><a className="btn sm" href="/api/public/request/form.xlsx">엑셀 신청서 받기</a></div></div></div></details>}
    <RepairStrip />
    <section className="panel"><header><div className="row" style={{ gap: 6, flexWrap: "wrap" }}>{TABS.map(([k, v]) => <button key={k} className={"btn sm" + (tab === k ? " pri" : "")} aria-pressed={tab === k} onClick={() => { if (k !== tab) { setD(null); setTab(k); } }}>{v}</button>)}</div>
      <span className="note">{err ? "갱신이 멈췄습니다. 다시 연결하는 중" : at ? `실시간 · ${at} 갱신` : ""}</span></header>
      {!!d?.items.length && <div className="row" role="group" aria-label="요청 종류" style={{ gap: 6, flexWrap: "wrap", marginBottom: 10 }}>{[["", `모든 요청 ${d.items.length}`], ["INSTALL", `설치 요청 ${count("INSTALL")}`], ["AS", `AS 요청 ${count("AS")}`]].map(([k, v]) => <button key={k} className={"btn sm" + (type === k ? " pri" : "")} aria-pressed={type === k} onClick={() => setType(k)}>{v}</button>)}</div>}
      {!d ? <p className="note">{err || "불러오는 중…"}</p> : !shown.length ? <p className="note">{type && d.items.length ? "이 종류의 신청이 없습니다." : tab === "OPEN" ? "처리할 신청이 없습니다. 새 신청이 오면 여기에 바로 나타납니다." : "해당하는 신청이 없습니다."}</p> :
        <ul className="mv-list">{shown.map((r: any) => <li key={r.request_id}><div className="rq-cq"><div className="rq-card"><div>
          <RequestInfo r={r} showType />
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <Pill kind={KIND[r.status]}>{r.status === "CLAIMED" ? `${r.mine ? "내가 맡음" : `${r.team[0]?.name}님이 맡음`}${r.team.length > 1 ? ` · ${r.team.length}명` : ""}` : r.status_label}</Pill>
            {r.status === "NEW" && <button className="btn pri" disabled={busy === r.request_id} onClick={() => act(r, "claim")}>내가 처리</button>}
            {r.status === "CLAIMED" && r.mine && <button className="btn pri" onClick={() => router.push(`/dashboard?request=${r.request_id}`)}>일정 등록</button>}
            {r.status === "CLAIMED" && r.can_handle && <button className="btn" disabled={busy === r.request_id} onClick={() => act(r, "release")}>{r.mine && r.team.length > 1 ? "나만 빠지기" : "내려놓기"}</button>}
            <AssignButton r={r} staff={d.staff} onChange={load} />
            {(r.status === "NEW" || r.status === "CLAIMED") && r.can_handle && <button className="btn" disabled={busy === r.request_id} onClick={() => reject(r)}>반려</button>}
            <RepairButton r={r} onChange={load} />
            {r.status === "REJECTED" && <><span className="note">{r.reject_reason} ({r.handled_by})</span><button className="btn sm" disabled={busy === r.request_id} onClick={() => act(r, "release")}>되살리기</button></>}
            {r.status === "ACCEPTED" && <span className="note">{r.handled_by}님 접수 · <a href="/calls">콜 접수·처리에서 보기</a></span>}
          </div></div><RequestMemo r={r} onChange={load} showType /></div></div></li>)}</ul>}
    </section>
  </>;
}
