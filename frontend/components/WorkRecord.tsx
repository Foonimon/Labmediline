"use client";
import { DirectSourcePanel } from "./DirectSourcePanel";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, kst } from "@/lib/api";
import { errMsg, Pill, St, useToast } from "./ui";

const FS: Record<string, [string, string]> = {
  CONFIRMED: ["p-ok", "원문 확인"], SYSTEM_IDENTIFIED: ["p-ink", "DB 식별"], STAFF_EDITED: ["p-info", "직원 수정"], UNCONFIRMED: ["p-gray", "미확인"],
};

export function WorkRecordPanel({ sessionId, version }: { sessionId: string; version: number }) {
  const [rec, setRec] = useState<any>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const load = () => api.get(`/api/sessions/${sessionId}/work-record`).then((d) => { setRec(d.record); setEdits({}); }).catch((e) => toast(errMsg(e), true));
  useEffect(() => { load(); setResult(null); }, [sessionId, version]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!rec) return <div className="state">대화가 시작되면 업무 정보가 자동으로 구조화됩니다. 확인되지 않은 항목은 ‘미확인’으로 표시됩니다.</div>;
  const editable = ["DRAFT", "NEEDS_INPUT", "FAILED"].includes(rec.status);
  const save = async () => {
    setBusy(true);
    try {
      await api.patch(`/api/sessions/${sessionId}/work-record`, { edits, expected_version: rec.version });
      toast("수정 저장됨 (직원 수정 필드는 자동 추출이 덮어쓰지 않습니다)");
      await load();
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  const submit = async () => {
    setBusy(true);
    try {
      const r = await api.post(`/api/sessions/${sessionId}/work-record/submit?direct=true`);
      setResult(r);
      setRec(r.record);
      toast(r.candidate_status==="REGISTERED"?"직원 직접 등록 완료 · 총괄 AI 검수 대기":r.candidate_status==="VERIFIED"?"기본 검증 통과 · 등록 조건 확인":"제출됨 — 규칙 검증에서 보완 항목이 있습니다");
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  };
  return (
    <div className="col">
      <div className="row"><Pill kind={rec.status==="REGISTERED"?"p-ok":"p-warn"}>{rec.status==="REGISTERED"?"실제 DB 등록 · AI 검수 대기":"Staging · 미등록"}</Pill><St s={rec.status} /><span className="note">추출기 {rec.extractor}{rec.extractor_is_mock ? " (모의)" : " (실제 규칙 처리)"} · v{rec.version} · {rec.schema_version}</span></div>
      <div className="tbl wr"><table><tbody>
        <tr><td>업무 유형</td><td colSpan={2}><span className="tag">{rec.data.record_type}</span> <span className="note">결과 검증: {rec.data.outcome_verification === "STAFF_REPORTED" ? "직원 보고(시스템 검증 아님)" : "미검증"}</span></td></tr>
        {rec.field_order.map((k: string) => {
          const f = rec.data[k] || {};
          const [kind, label] = FS[f.status] || FS.UNCONFIRMED;
          const val = edits[k] ?? f.value ?? "";
          return (
            <tr key={k}>
              <td><label htmlFor={`wr-${k}`}>{rec.field_labels[k]}</label></td>
              <td><input id={`wr-${k}`} value={val} placeholder="미확인" disabled={!editable} onChange={(e) => setEdits({ ...edits, [k]: e.target.value })} />
                {f.note && <div className="note">{f.note}</div>}</td>
              <td><Pill kind={edits[k] !== undefined ? "p-info" : kind}>{edits[k] !== undefined ? "수정 중" : label}</Pill></td>
            </tr>
          );
        })}
      </tbody></table></div>
      <div className="note">원본 대화(Raw Data)는 메시지 {rec.data.raw_message_ids?.length || 0}건으로 별도 보존 · 갱신 이력 {rec.revisions.length}회 · {kst(rec.updated_at)}</div>
      {editable ? (
        <div className="row">
          <button className="btn" disabled={busy || Object.keys(edits).length === 0} onClick={save}>수정 저장</button>
          <button className="btn pri" disabled={busy || Object.keys(edits).length > 0} onClick={submit} title={Object.keys(edits).length ? "수정 저장 후 제출하세요" : ""}>업무 기록 제출</button>
          <span className="note">서비스 업무는 기본 검증 통과 시 직접 등록 · 독립 AI 검수 및 확정 통계는 별도</span>
        </div>
      ) : <div className="note">{rec.status === "REGISTERED" ? "실제 DB 등록 완료. 독립 AI 검수 대기 중입니다." : rec.status === "APPROVED" ? "승인되어 정본에 반영되었습니다." : "제출된 기록입니다. 등록 상태와 검증 결과를 확인하세요."}</div>}
      {(result || rec.validation) && ((v) => (
        <div className="src" style={{ borderColor: v.candidate_status === "VERIFIED" || v.candidate_status === "APPROVED" ? "var(--ok)" : "var(--warn)" }}>
          <div className="row"><b>검증 {v.case_code}</b><St s={v.candidate_status} /></div>
          {v.items.map((i: any, n: number) => <div key={n} className="note"><Pill kind={i.severity === "CRITICAL" ? "p-bad" : i.severity === "MAJOR" ? "p-warn" : "p-gray"}>{i.code}</Pill> {i.message}</div>)}
          {v.items.length === 0 && <div className="note">차단 항목 없음 — {v.candidate_status === "REGISTERED" ? "직원 등록 완료 · AI 검수 대기" : v.candidate_status === "APPROVED" ? "승인 완료" : "기본 검증 결과 확인"}</div>}
        </div>
      ))(result || rec.validation)}
      {rec.status==="SUBMITTED"&&rec.data.record_type==="SERVICE_EVENT"&&<DirectSourcePanel sessionId={sessionId} onRegistered={load}/>}
      {rec.revisions.length > 0 && (
        <details><summary className="note">갱신 이력</summary>
          {rec.revisions.map((r: any) => <div key={r.version} className="note">v{r.version} · {r.actor} · {(r.changed_fields || []).join(", ") || "—"} · {kst(r.created_at)}</div>)}
        </details>
      )}
      <div className="note">구조는 JSON Schema(work-record-schema-1.0)로 검증됩니다 — 5단계 Claude Structured Output 도 같은 스키마를 사용합니다. <Link href="/settings">설정에서 보기</Link></div>
    </div>
  );
}
