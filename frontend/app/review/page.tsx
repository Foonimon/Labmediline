"use client";
import { useEffect, useState } from "react";
import { api, kst, qs } from "@/lib/api";
import { Guard, Pager, Pill, St, useApi } from "@/components/ui";

const TYPES = ["", "SERVICE_REPORT", "CUSTOMER", "EQUIPMENT", "EQUIPMENT_EVENT", "QC", "CAL", "CONSULTATION", "MANUAL"];

export default function ReviewQueue() {
  const [status, setStatus] = useState("VERIFIED,NEEDS_INPUT,FAILED");
  const [rt, setRt] = useState("");
  const [src, setSrc] = useState("");
  const [page, setPage] = useState(1);
  useEffect(() => {
    const doc = new URLSearchParams(location.search).get("doc");
    if (doc) api.get(`/api/documents/${doc}`).then((d) => { const c = d.candidates[d.candidates.length - 1]; if (c) location.replace(`/review/${c.candidate_id}`); }).catch(() => {});
  }, []);
  const q = useApi<any>("/api/candidates" + qs({ status, record_type: rt, source_type: src, page, page_size: 25 }));
  return (
    <>
      <div className="head"><div><h1>원본 비교 검수</h1><p>검증 통과·보완 필요·실패 후보 — 원본과 비교해 정정(새 버전)·승인·반려 · 실패 데이터는 삭제되지 않습니다</p></div></div>
      <section className="panel">
        <div className="row">
          <select className="input" aria-label="상태" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="VERIFIED,NEEDS_INPUT,FAILED">검수 대기 전체</option><option value="VERIFIED">검증 통과(승인 대기)</option><option value="NEEDS_INPUT">보완 필요</option><option value="FAILED">실패(치명)</option><option value="APPROVED">승인됨</option><option value="REJECTED">반려됨</option>
          </select>
          <select className="input" aria-label="기록 유형" value={rt} onChange={(e) => { setRt(e.target.value); setPage(1); }}>{TYPES.map((t) => <option key={t} value={t}>{t || "전체 유형"}</option>)}</select>
          <select className="input" aria-label="출처" value={src} onChange={(e) => { setSrc(e.target.value); setPage(1); }}>
            <option value="">전체 출처</option><option value="DOCUMENT">스캔·PDF</option><option value="EXCEL">Excel</option><option value="PDF_TABLE">PDF 표</option><option value="CHAT">채팅 업무 기록</option>
          </select>
        </div>
        <Guard q={q}>{(d) => d.total_count === 0 ? <div className="state">조건에 맞는 후보가 없습니다.</div> : (
          <>
            <div className="tbl"><table><thead><tr><th>유형 · 위치</th><th>출처</th><th>거래처</th><th>상태</th><th>검증 사례 · 실패 코드</th><th>생성</th></tr></thead><tbody>
              {d.items.map((c: any) => (
                <tr key={c.candidate_id} className="click" onClick={() => (location.href = `/review/${c.candidate_id}`)}>
                  <td>{c.record_type}<div className="note mono">{c.sheet_name ? `${c.sheet_name}!R${c.row_no}` : `v${c.version}`}</div></td>
                  <td className="note">{c.doc_filename || (c.source_type === "CHAT" ? "채팅 세션" : c.source_type)}</td>
                  <td>{c.customer_name || <Pill>미연결</Pill>}</td><td><St s={c.status} /></td>
                  <td>{c.case ? <><span className="mono note">{c.case.code}</span> {c.case.codes.map((x: string) => <Pill key={x} kind={x.startsWith("NUM-01") || x.startsWith("HAL") || x.startsWith("ENT-03") || x.startsWith("CON-0") ? "p-bad" : "p-warn"}>{x}</Pill>)}</> : "—"}</td>
                  <td className="note">{kst(c.created_at)}</td></tr>
              ))}
            </tbody></table></div>
            <Pager page={d.page} pages={d.pages} total={d.total_count} onPage={setPage} />
          </>
        )}</Guard>
      </section>
    </>
  );
}
