"use client";
import { useEffect, useState } from "react";
import { api, kst, qs } from "@/lib/api";
import { errMsg, Guard, Pager, Pill, St, useApi, useToast } from "@/components/ui";

const TYPES = ["", "SERVICE_REPORT", "CUSTOMER", "EQUIPMENT", "EQUIPMENT_EVENT", "QC", "CAL", "CONSULTATION", "MANUAL"];

export default function ReviewQueue() {
  const [status, setStatus] = useState("VERIFIED,NEEDS_INPUT,FAILED");
  const [rt, setRt] = useState("");
  const [src, setSrc] = useState("");
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const discarded = status === "DISCARDED";
  useEffect(() => {
    const doc = new URLSearchParams(location.search).get("doc");
    if (doc) api.get(`/api/documents/${doc}`).then((d) => { const c = d.candidates[d.candidates.length - 1]; if (c) location.replace(`/review/${c.candidate_id}`); }).catch(() => {});
  }, []);
  const q = useApi<any>("/api/candidates" + qs({ status: discarded ? "" : status, discarded: discarded || undefined, record_type: rt, source_type: src, page, page_size: 25 }));
  useEffect(() => { setSel(new Set()); }, [status, rt, src]);
  const toggle = (id: string) => setSel((p) => { const n = new Set(p); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const deletable = (c: any) => ["VALIDATING", "VERIFIED", "NEEDS_INPUT", "FAILED"].includes(c.status);
  async function pickDuplicates() {
    try {
      const st = status.split(",").filter((x) => deletable({ status: x })).join(",");
      const d = await api.get<any>("/api/candidates/duplicates" + qs({ status: st, record_type: rt, source_type: src }));
      if (!d.candidate_ids.length) { toast("중복으로 보이는 후보가 없습니다 (같은 원본·같은 유형 기준)"); return; }
      setSel(new Set(d.candidate_ids));
      toast(`중복 그룹 ${d.groups}개 — 그룹별 최신 1건을 남기고 ${d.candidate_ids.length}건 선택했습니다. 확인 후 '선택 삭제'를 누르세요`);
    } catch (e) { toast(errMsg(e), true); }
  }
  async function discardSelected() {
    if (!sel.size) return;
    if (!window.confirm(`선택한 후보 ${sel.size}건을 삭제할까요?\n\n검수 목록에서 빠지며 '삭제됨' 필터에서 계속 확인할 수 있습니다.\n원본 파일·검증 이력은 보존되고, 승인·등록된 후보는 삭제되지 않습니다.`)) return;
    setBusy(true);
    try {
      const r = await api.post<any>("/api/candidates/discard", { candidate_ids: [...sel], reason: "중복·불필요 후보 삭제" });
      toast(`${r.discarded.length}건 삭제됨${r.skipped.length ? ` · ${r.skipped.length}건 제외(${r.skipped[0].message})` : ""}`, r.skipped.length > 0);
      setSel(new Set());
      q.reload();
    } catch (e) { toast(errMsg(e), true); } finally { setBusy(false); }
  }
  return (
    <>
      <div className="head"><div><h1>원본 비교 검수</h1><p>검증 통과·보완 필요·실패 후보 — 원본과 비교해 정정(새 버전)·승인·반려 · 중복 후보는 선택 삭제(원본·이력 보존, 관리자 감사 기록)</p></div></div>
      <section className="panel">
        <div className="row">
          <select className="input" aria-label="상태" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="VERIFIED,NEEDS_INPUT,FAILED">검수 대기 전체</option><option value="VERIFIED">검증 통과(승인 대기)</option><option value="NEEDS_INPUT">보완 필요</option><option value="FAILED">실패(치명)</option><option value="APPROVED">승인됨</option><option value="REJECTED">반려됨</option><option value="DISCARDED">삭제됨</option>
          </select>
          <select className="input" aria-label="기록 유형" value={rt} onChange={(e) => { setRt(e.target.value); setPage(1); }}>{TYPES.map((t) => <option key={t} value={t}>{t || "전체 유형"}</option>)}</select>
          <select className="input" aria-label="출처" value={src} onChange={(e) => { setSrc(e.target.value); setPage(1); }}>
            <option value="">전체 출처</option><option value="DOCUMENT">스캔·PDF</option><option value="EXCEL">Excel</option><option value="PDF_TABLE">PDF 표</option><option value="CHAT">채팅 업무 기록</option>
          </select>
          {!discarded && <>
            <button className="btn sm" onClick={pickDuplicates}>중복 선택</button>
            <button className="btn sm warn" disabled={!sel.size || busy} onClick={discardSelected}>선택 삭제{sel.size ? ` (${sel.size})` : ""}</button>
            {sel.size > 0 && <button className="btn sm" onClick={() => setSel(new Set())}>선택 해제</button>}
          </>}
        </div>
        <Guard q={q}>{(d) => d.total_count === 0 ? <div className="state">조건에 맞는 후보가 없습니다.</div> : (
          <>
            <div className="tbl"><table><thead><tr><th aria-label="선택">{!discarded && <input type="checkbox" aria-label="이 페이지 전체 선택"
              checked={d.items.some(deletable) && d.items.filter(deletable).every((c: any) => sel.has(c.candidate_id))}
              onChange={(e) => setSel((p) => { const n = new Set(p); d.items.filter(deletable).forEach((c: any) => (e.target.checked ? n.add(c.candidate_id) : n.delete(c.candidate_id))); return n; })} />}</th><th>유형 · 위치</th><th>출처</th><th>거래처</th><th>상태</th><th>검증 사례 · 실패 코드</th><th>{discarded ? "삭제 사유" : "생성"}</th></tr></thead><tbody>
              {d.items.map((c: any) => (
                <tr key={c.candidate_id} className="click" onClick={() => (location.href = `/review/${c.candidate_id}`)}>
                  <td onClick={(e) => e.stopPropagation()}>{!discarded && deletable(c) && <input type="checkbox" aria-label="선택" checked={sel.has(c.candidate_id)} onChange={() => toggle(c.candidate_id)} />}</td>
                  <td>{c.record_type}<div className="note mono">{c.sheet_name ? `${c.sheet_name}!R${c.row_no}` : `v${c.version}`}</div></td>
                  <td className="note">{c.doc_filename || (c.source_type === "CHAT" ? "채팅 세션" : c.source_type)}</td>
                  <td>{c.customer_name || <Pill>미연결</Pill>}</td><td><St s={c.status} /></td>
                  <td>{c.case ? <><span className="mono note">{c.case.code}</span> {c.case.codes.map((x: string) => <Pill key={x} kind={x.startsWith("NUM-01") || x.startsWith("HAL") || x.startsWith("ENT-03") || x.startsWith("CON-0") ? "p-bad" : "p-warn"}>{x}</Pill>)}</> : "—"}</td>
                  <td className="note">{discarded ? c.discard_reason : kst(c.created_at)}</td></tr>
              ))}
            </tbody></table></div>
            <Pager page={d.page} pages={d.pages} total={d.total_count} onPage={setPage} />
          </>
        )}</Guard>
      </section>
    </>
  );
}
