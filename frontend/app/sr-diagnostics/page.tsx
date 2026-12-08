"use client";
import Link from "next/link";
import { useState } from "react";
import { kst, qs } from "@/lib/api";
import { Empty, Guard, Pill, St, useApi } from "@/components/ui";

/** SR 진단(관리자, 읽기 전용): 업로드한 서비스 리포트 원본 → 검수 후보 건수가 왜 그렇게 되었는지, 왜 '보완 필요'인지 보여준다. 데이터를 바꾸지 않는다. */
const STATUS_OPTS = [["", "전체"], ["NEEDS_INPUT", "보완 필요"], ["VERIFIED", "검증 통과"], ["FAILED", "검증 실패"], ["APPROVED", "승인"], ["REJECTED", "반려"]];
const ORIGIN_KO: Record<string, string> = { OCR: "OCR 추출", TRANSCRIPT_PPT: "전산화본(PPT)", TABLE: "표/Excel 행", CHAT: "대화 등록" };
const FIELD_KO: Record<string, string> = { visit_date: "방문일", hospital: "병원명", model: "장비 모델", serial: "일련번호", action: "조치", symptom: "증상", customer_code: "거래처코드" };

function Bar({ label, n, max }: { label: string; n: number; max: number }) {
  return <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 44px", gap: 8, alignItems: "center", margin: "4px 0" }}>
    <div style={{ minWidth: 0 }}>
      <div style={{ fontSize: 13, overflowWrap: "anywhere" }}>{label}</div>
      <div style={{ height: 6, background: "var(--sunk)", borderRadius: 3 }}><div style={{ width: `${max ? (n / max) * 100 : 0}%`, height: 6, background: "var(--ink, #334)", borderRadius: 3 }} /></div>
    </div>
    <b style={{ textAlign: "right" }}>{n}</b>
  </div>;
}

function Cand({ c }: { c: any }) {
  const blocking = (c.findings || []).filter((f: any) => f.severity !== "MINOR");
  const minor = (c.findings || []).filter((f: any) => f.severity === "MINOR");
  return <div style={{ borderTop: "1px solid var(--line)", padding: "8px 0" }}>
    <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
      <St s={c.status} />
      <span>{c.page_no ? `${c.page_no}쪽` : c.row_no ? `${c.sheet_name || ""} ${c.row_no}행` : "문서 전체"}</span>
      <Pill>v{c.version}</Pill>
      <Pill kind="p-info">{ORIGIN_KO[c.origin] || c.origin}</Pill>
      <span className="note" title={c.lineage_id}>계보 {c.lineage_id.slice(0, 8)}</span>
      <Link href={c.review_url} style={{ marginLeft: "auto" }}>검수 화면 →</Link>
    </div>
    <div className="note" style={{ marginTop: 4, overflowWrap: "anywhere" }}>
      {Object.entries(c.values || {}).map(([k, v]) => `${FIELD_KO[k] || k}: ${v ?? "—"}`).join(" · ")}
    </div>
    <div style={{ fontSize: 13, marginTop: 4 }}>
      거래처 {c.customer.identified ? <b>식별됨{c.customer.name ? ` (${c.customer.name})` : ""}</b> : <b style={{ color: "var(--bad, #b33)" }}>미식별{c.customer.status ? ` · ${c.customer.status}` : ""}{c.customer.pending_master ? " · 기준 승인 대기" : ""}</b>}
      {" · "}장비 {c.device.identified ? <b>식별됨{c.device.serial_no ? ` (${c.device.model} ${c.device.serial_no})` : ""}</b> : <b style={{ color: "var(--bad, #b33)" }}>미식별{c.device.reason ? ` · ${c.device.reason}` : c.device.status ? ` · ${c.device.status}` : ""}</b>}
    </div>
    {(c.missing_fields.length > 0 || c.unparsed_fields.length > 0) && <div style={{ fontSize: 13 }}>
      {c.missing_fields.length > 0 && <>필수 누락: <b>{c.missing_fields.map((f: string) => FIELD_KO[f] || f).join(", ")}</b> </>}
      {c.unparsed_fields.length > 0 && <>해석 불가: <b>{c.unparsed_fields.map((f: string) => FIELD_KO[f] || f).join(", ")}</b></>}
    </div>}
    {blocking.length > 0 && <ul style={{ margin: "4px 0 0 18px", fontSize: 13 }}>
      {blocking.map((f: any, i: number) => <li key={i}><code>{f.code}</code> {f.message}</li>)}
    </ul>}
    {minor.length > 0 && <div className="note">경고: {minor.map((f: any) => f.code).join(", ")}</div>}
    {c.validation?.stale && <div className="note">최신 검증이 이전 버전 기준입니다(재검증 필요)</div>}
  </div>;
}

export default function SrDiagnostics() {
  const [status, setStatus] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [sup, setSup] = useState(false);
  const q = useApi<any>(`/api/admin/sr-diagnostics${qs({ status, date_from: from, date_to: to, include_superseded: sup || undefined })}`);

  return <div className="page">
    <div className="page-head"><div><h1>SR 진단</h1>
      <p>업로드한 서비스 리포트 원본이 몇 건의 검수 후보가 되었는지, 한 원본에서 여러 건이 나온 이유, '보완 필요'로 남은 이유를 보여줍니다.
        <b> 조회만 하며 데이터를 바꾸지 않습니다.</b> 처리는 각 후보의 검수 화면에서 하세요.</p></div></div>
    <div className="card" style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "end" }}>
      <label>후보 상태(표)
        <select value={status} onChange={e => setStatus(e.target.value)}>{STATUS_OPTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      </label>
      <label>업로드 시작일 <input type="date" value={from} onChange={e => setFrom(e.target.value)} /></label>
      <label>종료일 <input type="date" value={to} onChange={e => setTo(e.target.value)} /></label>
      <label style={{ display: "flex", gap: 6, alignItems: "center" }}><input type="checkbox" checked={sup} onChange={e => setSup(e.target.checked)} />대체된 이전 버전 포함</label>
    </div>
    <Guard q={q} what="진단 불러오는 중">{(d) => {
      const s = d.summary;
      const maxR = Math.max(1, ...s.needs_input_reasons.map((x: any) => x.count));
      const maxM = Math.max(1, ...s.multi_candidate_reasons.map((x: any) => x.documents));
      const per = Object.entries(s.candidates_per_document) as [string, number][];
      return <>
        <div className="card" style={{ marginTop: 12 }}>
          <h3>요약</h3>
          <p style={{ fontSize: 15 }}>원본 <b>{s.documents}</b>건 (총 <b>{s.pages}</b>쪽) → 검수 후보 <b>{s.candidates}</b>건
            {s.candidates_without_document ? ` (원본 없는 대화 등록 ${s.candidates_without_document}건 포함)` : ""}</p>
          <p className="note">후보 상태: {Object.entries(s.candidate_status).map(([k, v]) => `${k} ${v}`).join(" · ") || "—"}
            {" · "}출처: {Object.entries(s.candidates_by_origin).map(([k, v]) => `${ORIGIN_KO[k] || k} ${v}`).join(" · ") || "—"}</p>
          <p className="note">원본 상태: {Object.entries(s.document_status).map(([k, v]) => `${k} ${v}`).join(" · ") || "—"}
            {s.superseded_hidden ? ` · 숨긴 이전 버전 ${s.superseded_hidden}건` : ""}{s.discarded_hidden ? ` · 삭제 처리 ${s.discarded_hidden}건` : ""}</p>
          <p className="note">원본당 후보 수: {per.map(([k, v]) => `${k}건짜리 원본 ${v}개`).join(" · ") || "—"}</p>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))", gap: 12, marginTop: 12 }}>
          <div className="card">
            <h3>보완 필요 사유</h3>
            {s.needs_input_reasons.length ? s.needs_input_reasons.map((x: any, i: number) => <Bar key={i} label={`${x.code} ${x.label}`} n={x.count} max={maxR} />) : <Empty>보완 필요 후보 없음</Empty>}
            {s.needs_input_missing_fields.length > 0 && <p className="note">필수 누락 필드: {s.needs_input_missing_fields.map((x: any) => `${x.label} ${x.count}`).join(" · ")}</p>}
          </div>
          <div className="card">
            <h3>한 원본에서 여러 후보가 나온 이유</h3>
            {s.multi_candidate_reasons.length ? s.multi_candidate_reasons.map((x: any) => <Bar key={x.reason} label={x.label} n={x.documents} max={maxM} />) : <Empty>모든 원본이 후보 1건 이하</Empty>}
            {s.multi_candidate_documents.length > 0 && <ul style={{ margin: "6px 0 0 18px", fontSize: 13 }}>
              {s.multi_candidate_documents.map((m: any) => <li key={m.document_id} style={{ overflowWrap: "anywhere" }}>{m.code} {m.filename} · {m.page_count ?? "?"}쪽 → {m.candidates}건(계보 {m.lineages})</li>)}
            </ul>}
          </div>
          <div className="card">
            <h3>다른 원본 간 같은 장 의심</h3>
            <p className="note">파일 해시가 달라 업로드 중복 차단을 통과한 재스캔·이중 업로드 후보(같은 병원명+방문일 또는 같은 파일명).</p>
            {s.cross_document_suspects.length ? <ul style={{ margin: "0 0 0 18px", fontSize: 13 }}>
              {s.cross_document_suspects.map((g: any, i: number) => <li key={i} style={{ overflowWrap: "anywhere" }}>{g.kind === "CONTENT" ? "같은 병원·방문일" : "같은 파일명"}: {g.documents.map((x: any) => `${x.code} ${x.filename}`).join(" / ")}</li>)}
            </ul> : <Empty>없음</Empty>}
          </div>
        </div>
        <h3 style={{ marginTop: 16 }}>원본별 후보 ({d.documents.length})</h3>
        {d.documents.length === 0 && <Empty>조건에 맞는 원본이 없습니다</Empty>}
        {d.documents.map((doc: any) => <details key={doc.document_id} className="card" style={{ marginTop: 8 }} open={doc.candidate_count > 1}>
          <summary style={{ cursor: "pointer", display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
            <b>{doc.code}</b><span style={{ overflowWrap: "anywhere" }}>{doc.filename}</span>
            <St s={doc.status} />
            <span className="note">{kst(doc.uploaded_at)} · {doc.batch?.code || ""} · {doc.page_count ?? "?"}쪽 → 후보 {doc.candidate_count}건</span>
            {doc.multi_reasons.map((r: string) => <Pill key={r} kind="p-demo">{d.reason_labels[r] || r}</Pill>)}
          </summary>
          {doc.last_error && <p className="note">마지막 오류: {doc.last_error}</p>}
          {doc.candidates.length ? doc.candidates.map((c: any) => <Cand key={c.candidate_id} c={c} />) : <Empty>후보 없음(처리 전·실패 또는 필터 제외)</Empty>}
        </details>)}
        {d.candidates_without_document.length > 0 && <div className="card" style={{ marginTop: 12 }}>
          <h3>원본 없는 SR 후보(대화 등록) {d.candidates_without_document.length}건</h3>
          {d.candidates_without_document.map((c: any) => <Cand key={c.candidate_id} c={c} />)}
        </div>}
      </>;
    }}</Guard>
  </div>;
}
