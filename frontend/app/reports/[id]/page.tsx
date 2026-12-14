"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { ReportPdfButtons } from "@/components/ReportPdfMail";
import { SourceViewer } from "@/components/SourceViewer";
import { useMe } from "@/components/Shell";
import { Guard, Pill, SqlBadge, useApi } from "@/components/ui";
import { kst } from "@/lib/api";
import { ReportEditor } from "@/components/ReportEditor";

export default function ReportDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const me = useMe();
  const q = useApi<any>(`/api/reports/${id}`);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState(false);
  const srcPage = q.data?.source_page;
  useEffect(() => { if (srcPage) setPage(srcPage); }, [srcPage]);   // 원본 뷰어는 이 리포트의 원본 쪽부터
  return (
    <Guard q={q} what="리포트 불러오는 중">{(r) => (
      <>
        <div className="head"><div><h1>{r.code} · {r.customer_name}</h1><p>{r.occurred_at} · {r.device_model ? `${r.device_model} ${r.serial_no}` : "장비 미확정"} · {r.approved_at ? `승인 ${kst(r.approved_at)}` : "직원 직접 등록"} · 정본 rev {r.revision}</p></div>
          <div className="row"><SqlBadge /><ReportPdfButtons reportId={r.report_id} code={r.code} /><Link className="btn" href="/reports">목록</Link></div></div>
        {r.direct_registration && <div className="note">직원 직접 등록 리포트 — 사내 DB 에 바로 반영됨(모든 직원 수정 가능)</div>}
        <div className="split">
          <section className="panel"><header><h2>승인 기록</h2>{r.outcome_verification === "STAFF_REPORTED" ? <Pill kind="p-warn">결과: 직원 보고</Pill> : <Pill kind="p-ink">결과: 원본 문서 기재</Pill>}
            {r.editable && !editing && <button className="btn sm pri" onClick={() => setEditing(true)}>수정</button>}</header>
            {editing ? <ReportEditor report={r} startOpen onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); q.reload(); }} /> : <div className="tbl"><table><tbody>
              {[["증상", r.symptom], ["추정 원인", r.suspected_cause], ["확정 원인", r.confirmed_cause], ["조치", r.action], ["결과", r.outcome], ["담당자", r.technician], ["후속 조치", r.follow_up]].map(([k, v]) => (
                <tr key={k}><th style={{ width: 100 }}>{k}</th><td>{v || <span className="muted">미기재</span>}</td></tr>
              ))}
            </tbody></table></div>}
            {r.qc_cal_not_resynced && <div className="note" style={{ color: "var(--bad)" }}>이 리포트는 정본 개정(rev {r.revision})되었습니다. 아래 QC·Calibration 행은 자동으로 다시 맞추지 않으니 원본과 다시 확인하세요.</div>}
            {r.qc.length > 0 && (<><h3>QC (원본 그대로)</h3><div className="tbl"><table><thead><tr><th>측정일</th><th>항목</th><th>Level</th><th>Lot</th><th className="r">값</th><th>단위</th><th>위치</th></tr></thead><tbody>
              {r.qc.map((x: any) => <tr key={x.qc_id}><td className="num">{x.measured_at}</td><td>{x.analyte}</td><td>{x.level || "—"}</td><td className="mono">{x.lot || "—"}</td><td className="r">{x.value_raw}</td><td>{x.unit || "—"}</td><td className="note">p.{x.page_no} · 행 {x.source_row}</td></tr>)}
            </tbody></table></div></>)}
            {r.qc.length === 0 && <div className="note">이 리포트에는 QC 수치가 기재되지 않았습니다 (QC 데이터를 생성하지 않음).</div>}
            {r.cal.length > 0 && (<><h3>Calibration</h3><div className="tbl"><table><thead><tr><th>수행일</th><th>항목</th><th>Lot</th><th>결과</th></tr></thead><tbody>
              {r.cal.map((x: any) => <tr key={x.cal_id}><td className="num">{x.performed_at}</td><td>{x.analyte}</td><td className="mono">{x.lot || "—"}</td><td>{x.result}</td></tr>)}
            </tbody></table></div></>)}
          </section>
          <section className="panel"><header><h2>원본 출처</h2></header>
            {r.source.type === "DOCUMENT" ? (
              <>
                <div className="note">{r.source.filename} · SHA-256 <span className="mono">{r.source.sha256.slice(0, 16)}…</span>{r.source_sheet && ` · ${r.source_sheet}!R${r.source_row}`}</div>
                {r.source_sheet ? <div className="state">Excel 원본 행: 시트 “{r.source_sheet}” {r.source_row}행 {me.role === "ADMIN" && <Link href={`/integration/${r.source.document_id}`}>파일 상세에서 행 보기</Link>}</div> :
                  <SourceViewer documentId={r.source.document_id} pageCount={r.source.page_count || 1} page={page} onPage={setPage} admin={me.role === "ADMIN"} />}
              </>
            ) : <div className="state">채팅 세션에서 직원이 제출한 기록입니다 (원본 대화 보존 · 결과는 직원 보고).</div>}
          </section>
        </div>
      </>
    )}</Guard>
  );
}
