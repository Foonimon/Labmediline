"use client";
// 지시서 §25: 콜 접수 → 거래처·장비 → 배정 → 처리 → 결과 → 서비스리포트 연결 → 후속 → 종결. 종결(업무 완료)과 해결 여부는 따로.
import { useState } from "react";
import { api } from "@/lib/api";
import { CustomerPicker, DevicePicker, type CustomerSel, type DeviceSel } from "@/components/Pickers";
import { RequestPhotos } from "@/components/ServiceRequests";
import { errMsg, Pill, useApi, useToast } from "@/components/ui";

const STAT_KIND: Record<string, string> = { OPEN: "p-warn", ASSIGNED: "p-info", IN_PROGRESS: "p-info", WAITING: "p-warn", FOLLOW_UP: "p-warn", COMPLETED: "p-ok", CANCELLED: "p-gray" };
const RES_KIND: Record<string, string> = { RESOLVED: "p-ok", WORKAROUND: "p-warn", UNRESOLVED: "p-bad", UNKNOWN: "p-gray" };
const NEXT: Record<string, string[]> = { OPEN: ["ASSIGNED", "IN_PROGRESS", "CANCELLED"], ASSIGNED: ["IN_PROGRESS", "WAITING", "CANCELLED"], IN_PROGRESS: ["WAITING", "FOLLOW_UP", "COMPLETED"],
  WAITING: ["IN_PROGRESS", "FOLLOW_UP", "COMPLETED"], FOLLOW_UP: ["IN_PROGRESS", "COMPLETED"] };

export default function CallsPage() {
  const toast = useToast();
  const [filter, setFilter] = useState("OPEN_ALL");
  const [mine, setMine] = useState(false);
  const q = useApi<any>(`/api/calls?status=${filter === "ALL" ? "" : filter}&mine=${mine}`, [filter, mine]);
  const members = useApi<any>("/api/team/members");
  const [cust, setCust] = useState<CustomerSel>(null);
  const [dev, setDev] = useState<DeviceSel>(null);
  const [f, setF] = useState({ title: "", detail: "", channel: "PHONE", category: "FAILURE", caller: "", priority: "NORMAL" });
  const [busy, setBusy] = useState(false);
  const d = q.data;
  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cust) { toast("거래처를 먼저 고르세요", true); return; }
    setBusy(true);
    try {
      await api.post("/api/calls", { ...f, customer_id: cust.customer_id, device_id: dev?.device_id || null, request_key: crypto.randomUUID() });
      toast("콜을 접수했습니다"); setF({ ...f, title: "", detail: "", caller: "" }); setDev(null); q.reload();
    } catch (er) { toast(errMsg(er), true); } finally { setBusy(false); }
  };
  const patch = async (c: any, body: any, ok: string) => {
    try { await api.patch(`/api/calls/${c.call_id}`, { expected_revision: c.revision, ...body }); toast(ok); q.reload(); }
    catch (er) { toast(errMsg(er), true); }
  };
  const users = (members.data?.items || []).filter((m: any) => m.user_id);
  const st = d?.stats;
  return <>
    <div className="head"><div><h1>콜 접수·처리</h1><p>접수 → 배정 → 처리 → 결과·해결 여부 → 서비스리포트 연결 → 종결. 종결(업무 완료)과 해결 여부는 따로 기록합니다. 외부 Slack 콜방은 그대로입니다. 거래처 온라인 신청은 <a href="/requests">온라인 접수</a>에서 맡습니다.</p></div></div>
    {st && <div className="grid g4">
      <div className="kpi"><span className="l">최근 30일 접수</span><span className="v">{st.received}</span><span className="s">취소 {st.cancelled}</span></div>
      <div className="kpi"><span className="l">처리 중(미종결)</span><span className="v">{st.open}</span><span className="s">종결 {st.completed}</span></div>
      <div className="kpi"><span className="l">해결</span><span className="v">{st.resolution.RESOLVED}</span><span className="s">임시 조치 {st.resolution.WORKAROUND} · 미해결 {st.resolution.UNRESOLVED} · 미확인 {st.resolution.UNKNOWN}</span></div>
      <div className="kpi"><span className="l">담당자별</span><span className="s">{st.by_assignee.slice(0, 4).map((b: any) => `${b.assignee} ${b.received}건(종결 ${b.completed}·해결 ${b.resolved})`).join(" · ") || "—"}</span></div>
    </div>}
    <section className="panel"><header><h2>새 콜 접수</h2></header>
      <form onSubmit={create} className="col" style={{ gap: 8 }}>
        <div className="grid g2"><CustomerPicker value={cust} onChange={setCust} /><DevicePicker value={dev} onChange={setDev} customerId={cust?.customer_id} /></div>
        <label>콜 요지<input className="input" required minLength={2} maxLength={200} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="예: 전원이 켜지지 않음" /></label>
        <label>내용<textarea className="input" rows={3} maxLength={4000} value={f.detail} onChange={(e) => setF({ ...f, detail: e.target.value })} placeholder="문의·장애 내용(환자 정보는 적지 마세요)" /></label>
        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          <label>접수 경로<select className="input" value={f.channel} onChange={(e) => setF({ ...f, channel: e.target.value })}>{Object.entries(d?.channels || { PHONE: "전화" }).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label>분류<select className="input" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{Object.entries(d?.categories || { FAILURE: "장애" }).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label>우선순위<select className="input" value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })}><option value="LOW">낮음</option><option value="NORMAL">보통</option><option value="HIGH">높음</option><option value="URGENT">긴급</option></select></label>
          <label>연락한 분<input className="input" maxLength={100} value={f.caller} onChange={(e) => setF({ ...f, caller: e.target.value })} placeholder="예: 검사실 담당" /></label>
        </div>
        <div><button className="btn pri" disabled={busy}>접수</button></div>
      </form>
    </section>
    <section className="panel"><header><h2>콜 목록</h2>
      <div className="row" style={{ gap: 8 }}>
        <select className="input" aria-label="상태 필터" value={filter} onChange={(e) => setFilter(e.target.value)}><option value="OPEN_ALL">미종결 전체</option><option value="ALL">전체(90일)</option><option value="COMPLETED">종결</option></select>
        <label className="tg"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />내 콜만</label></div></header>
      {!d ? <p className="note">{q.loading ? "불러오는 중…" : "자료 없음"}</p> : !d.items.length ? <p className="note">해당하는 콜이 없습니다.</p> :
        <div className="tbl"><table><thead><tr><th>접수</th><th>거래처·장비</th><th>요지</th><th>상태</th><th>해결 여부</th><th>담당</th><th>처리</th></tr></thead><tbody>
          {d.items.map((c: any) => <tr key={c.call_id}>
            <td className="note">{String(c.received_at).slice(5, 16).replace("T", " ")}<div>{c.channel_label} · {c.category_label}</div></td>
            <td>{c.customer}<div className="note">{c.device || "장비 미지정"}</div></td>
            <td>{c.request && <><span className={"rq-type" + (c.request.type === "INSTALL" ? " ins" : "")}>{c.request.type_label}</span> </>}{c.request?.repair_in && <><Pill kind="p-bad">입고수리</Pill> </>}{c.title}{c.request ? <details className="note" style={{ maxWidth: 320 }}><summary>신청 {c.request.no}번 내용·연락처</summary><div style={{ whiteSpace: "pre-wrap" }}>{c.detail}</div>
              <div>{[c.request.department, c.request.requester].filter(Boolean).join(" ")} · {c.request.phone} · {c.request.address}</div><RequestPhotos id={c.request.request_id} n={c.request.photos} /></details>
              : c.detail && <div className="note" style={{ maxWidth: 280 }}>{c.detail.slice(0, 120)}</div>}
              {c.result && <div className="note">결과: {c.result.slice(0, 120)}</div>}
              {c.reports.map((r: any) => <a key={r.report_id} href={r.link} className="note"> {r.code}</a>)}</td>
            <td><Pill kind={STAT_KIND[c.status] || "p-gray"}>{c.status_label}</Pill></td>
            <td><Pill kind={RES_KIND[c.resolution] || "p-gray"}>{c.resolution_label}</Pill></td>
            <td>{c.assignee || "미배정"}
              {c.can_edit && !["COMPLETED", "CANCELLED"].includes(c.status) && <select className="input" aria-label="담당 배정" value="" onChange={(e) => e.target.value && patch(c, { assignee_id: e.target.value }, "배정했습니다")}>
                <option value="">배정…</option>{users.map((m: any) => <option key={m.user_id} value={m.user_id}>{m.name}{m.title ? ` ${m.title}` : ""}</option>)}</select>}</td>
            <td style={{ minWidth: 170 }}>{c.can_edit && !["COMPLETED", "CANCELLED"].includes(c.status) ? <div className="col" style={{ gap: 4 }}>
              <select className="input" aria-label="상태 바꾸기" value="" onChange={(e) => {
                const s = e.target.value; if (!s) return;
                const result = s === "COMPLETED" ? prompt("처리 결과(종결에 필요)", c.result || "") : null;
                const follow_up = s === "FOLLOW_UP" ? prompt("후속 업무 내용", c.follow_up || "") : null;
                if ((s === "COMPLETED" && !result) || (s === "FOLLOW_UP" && !follow_up)) return;
                patch(c, { status: s, ...(result ? { result } : {}), ...(follow_up ? { follow_up } : {}) }, "상태를 바꿨습니다");
              }}><option value="">상태 바꾸기…</option>{(NEXT[c.status] || []).map((s) => <option key={s} value={s}>{d.statuses[s]}</option>)}</select>
              <select className="input" aria-label="해결 여부" value="" onChange={(e) => e.target.value && patch(c, { resolution: e.target.value }, "해결 여부를 기록했습니다")}>
                <option value="">해결 여부…</option>{Object.entries(d.resolutions).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select>
              <button className="btn sm" onClick={() => { const id = prompt("연결할 서비스리포트 ID(리포트 화면 주소의 마지막 값)"); if (id) patch(c, { report_id: id.trim().split("/").pop() }, "서비스리포트를 연결했습니다"); }}>SR 연결</button>
            </div> : c.can_edit && c.status === "COMPLETED" ? <span className="note">종결</span> : <span className="note">보기만</span>}</td>
          </tr>)}
        </tbody></table></div>}
    </section>
  </>;
}
