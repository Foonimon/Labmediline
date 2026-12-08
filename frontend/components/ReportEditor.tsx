"use client";
// Owner 2026-12-08: 서비스리포트 관리자·실무 팀장 수정. 동시 수정은 개정 번호로 막고(409), 변경 전후·사유는 감사 기록으로 남는다.
import { useState } from "react";
import { api } from "@/lib/api";
import { errMsg, useToast } from "@/components/ui";

const FIELDS: [string, string][] = [["technician", "담당 기사"], ["symptom", "증상"], ["suspected_cause", "추정 원인"], ["confirmed_cause", "확정 원인"],
  ["action", "조치"], ["outcome", "결과"], ["follow_up", "후속 조치"]];

export function ReportEditor({ report, onSaved }: { report: any; onSaved: (r: any) => void }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const init = () => Object.fromEntries([["occurred_at", (report.occurred_at || "").slice(0, 10)], ...FIELDS.map(([k]) => [k, report[k] ?? ""])]);
  const [v, setV] = useState<Record<string, string>>(init);
  const [reason, setReason] = useState("");
  if (!report?.editable) return null;
  if (!open) return <button className="btn sm" onClick={() => { setV(init()); setOpen(true); }}>리포트 수정(관리자·팀장)</button>;
  const save = async () => {
    setBusy(true);
    try {
      const body: Record<string, unknown> = { expected_revision: report.revision, reason };
      for (const [k, val] of Object.entries(v)) {
        const cur = k === "occurred_at" ? (report.occurred_at || "").slice(0, 10) : (report[k] ?? "");
        if (val !== cur) body[k] = val;
      }
      const r = await api.put(`/api/reports/${report.report_id}`, body);
      toast("수정했습니다(개정 " + r.revision + ")"); setOpen(false); onSaved(r);
    } catch (e) { toast(errMsg(e)); } finally { setBusy(false); }
  };
  return <section className="panel">
    <h3>서비스리포트 수정</h3>
    <label>방문일 <input className="input" type="date" value={v.occurred_at} onChange={e => setV({ ...v, occurred_at: e.target.value })} /></label>
    {FIELDS.map(([k, label]) => <label key={k} style={{ display: "block" }}>{label}
      <textarea rows={4} style={{ width: "100%" }} placeholder="내용이 바뀌면 줄을 나눠 한 줄에 한 가지씩" value={v[k]} onChange={e => setV({ ...v, [k]: e.target.value })} /></label>)}
    <label style={{ display: "block" }}>수정 사유(필수) <input className="input" value={reason} onChange={e => setReason(e.target.value)} placeholder="예: 조치 내용 오기 정정" /></label>
    <div className="row"><button className="btn sm pri" disabled={busy || reason.trim().length < 2} onClick={save}>{busy ? "저장 중…" : "저장"}</button>
      <button className="btn sm" onClick={() => setOpen(false)}>취소</button>
      <span className="note">변경 전후·사유는 감사 기록으로 남고, CBR 사례·공용 기억이 새 내용으로 갱신됩니다. 연결 QC/Cal 값은 자동으로 바꾸지 않습니다.</span></div>
  </section>;
}
