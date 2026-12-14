"use client";
// Owner 2026-12-08 → 12-11: 서비스리포트 모든 직원 수정(거래처·장비 연결 포함). 동시 수정은 개정 번호로 막고(409), 변경 전후·사유는 감사 기록으로 남는다.
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { errMsg, useToast } from "@/components/ui";

const FIELDS: [string, string][] = [["technician", "담당 기사"], ["symptom", "증상"], ["suspected_cause", "추정 원인"], ["confirmed_cause", "확정 원인"],
  ["action", "조치"], ["outcome", "결과"], ["follow_up", "후속 조치"]];

export function ReportEditor({ report, onSaved, startOpen = false, onCancel }: { report: any; onSaved: (r: any) => void; startOpen?: boolean; onCancel?: () => void }) {
  const toast = useToast();
  const [open, setOpen] = useState(startOpen);
  const [busy, setBusy] = useState(false);
  const init = () => Object.fromEntries([["occurred_at", (report.occurred_at || "").slice(0, 10)], ...FIELDS.map(([k]) => [k, report[k] ?? ""])]);
  const [v, setV] = useState<Record<string, string>>(init);
  const [reason, setReason] = useState("");
  const [cust, setCust] = useState<{ id: string; label: string }>({ id: report?.customer_id, label: `${report?.customer_name ?? ""} (${report?.customer_region ?? ""})` });
  const [dev, setDev] = useState<string>(report?.device_id || "");
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[]>([]);
  const [devs, setDevs] = useState<any[]>([]);
  useEffect(() => {
    if (!open || q.trim().length < 1) { setHits([]); return; }
    const t = setTimeout(() => api.get<any>(`/api/lookup/customers?q=${encodeURIComponent(q.trim())}`).then(r => setHits(r.items)).catch(() => setHits([])), 250);
    return () => clearTimeout(t);
  }, [q, open]);
  useEffect(() => {
    if (!open || !cust.id) return;
    api.get<any>(`/api/lookup/devices?customer_id=${cust.id}&limit=50`).then(r => setDevs((r.items || []).filter((d: any) => d.customer_id === cust.id))).catch(() => setDevs([]));
  }, [cust.id, open]);
  if (!report?.editable) return null;
  if (!open) return <button className="btn sm" onClick={() => { setV(init()); setCust({ id: report.customer_id, label: `${report.customer_name} (${report.customer_region ?? ""})` }); setDev(report.device_id || ""); setQ(""); setOpen(true); }}>리포트 수정</button>;
  const save = async () => {
    setBusy(true);
    try {
      const body: Record<string, unknown> = { expected_revision: report.revision, reason };
      for (const [k, val] of Object.entries(v)) {
        const cur = k === "occurred_at" ? (report.occurred_at || "").slice(0, 10) : (report[k] ?? "");
        if (val !== cur) body[k] = val;
      }
      if (cust.id !== report.customer_id) body.customer_id = cust.id;
      if (dev !== (report.device_id || "")) body.device_id = dev;
      const r = await api.put(`/api/reports/${report.report_id}`, body);
      toast("수정했습니다(개정 " + r.revision + ")"); setOpen(false); onSaved(r);
    } catch (e) { toast(errMsg(e)); } finally { setBusy(false); }
  };
  return <section className={startOpen ? "" : "panel"}>
    {!startOpen && <h3>서비스리포트 수정</h3>}
    <label style={{ display: "block" }}>거래처 <b>{cust.label}</b>
      <input className="input" placeholder="다른 거래처로 바꾸려면 이름 검색" value={q} onChange={e => setQ(e.target.value)} /></label>
    {hits.length > 0 && <div className="row" style={{ flexWrap: "wrap" }}>{hits.map(h => <button key={h.customer_id} className="btn sm"
      onClick={() => { setCust({ id: h.customer_id, label: `${h.canonical_name} (${h.region ?? ""})` }); setDev(""); setQ(""); setHits([]); }}>{h.canonical_name} ({h.region})</button>)}</div>}
    <label style={{ display: "block" }}>장비 <select className="input" value={dev} onChange={e => setDev(e.target.value)}>
      <option value="">(장비 연결 안 함)</option>{devs.map(d => <option key={d.device_id} value={d.device_id}>{d.model} {d.serial_no}</option>)}</select></label>
    <label>방문일 <input className="input" type="date" value={v.occurred_at} onChange={e => setV({ ...v, occurred_at: e.target.value })} /></label>
    {FIELDS.map(([k, label]) => <label key={k} style={{ display: "block" }}>{label}
      <textarea rows={4} style={{ width: "100%" }} placeholder="내용이 바뀌면 줄을 나눠 한 줄에 한 가지씩" value={v[k]} onChange={e => setV({ ...v, [k]: e.target.value })} /></label>)}
    <label style={{ display: "block" }}>수정 사유(필수) <input className="input" value={reason} onChange={e => setReason(e.target.value)} placeholder="예: 조치 내용 오기 정정" /></label>
    <div className="row"><button className="btn sm pri" disabled={busy || reason.trim().length < 2} onClick={save}>{busy ? "저장 중…" : "저장"}</button>
      <button className="btn sm" onClick={() => { setOpen(false); onCancel?.(); }}>취소</button>
      <span className="note">변경 전후·사유는 감사 기록으로 남고, CBR 사례·공용 기억이 새 내용으로 갱신됩니다. 연결 QC/Cal 값은 자동으로 바꾸지 않습니다.</span></div>
  </section>;
}
